# Digital pantry: save, list, and remove the logged-in user's food items
# Every endpoint uses get_current_user, so users only ever see their own items

import logging
from uuid import uuid4 

from fastapi import APIRouter, Depends, HTTPException, Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from ..auth import get_current_user
from ..database import get_db
from ..models import FoodItem, User, MatchingTask, MatchingRun
from ..schemas import FoodItemCreate, FoodItemUpdate
from ..services.lookup import ProductLookupError, clean_barcode, get_barcode_type
from ..services.matching_jobs import get_task_status, register_task, set_task_status
from ..task_queue import submit_matching_job
 
logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/food-items",
    tags=["Food items"],
)

def _standard_barcode(barcode):
    """Validate the barcode and return it as 13 digits.

    A UPC-A (12 digits) is the same product as the EAN-13 with a leading 0,
    so saving both forms the same way stops the same product being added twice.
    """

    barcode = clean_barcode(barcode)
    try:
        barcode_type = get_barcode_type(barcode)
    except ProductLookupError as error:
        raise HTTPException(status_code=error.status_code, detail=error.message)

    if barcode_type == "UPC-A":
        return "0" + barcode
    
    return barcode

def _empty_to_none(value):
    """Save blank text as NULL so "missing" always looks the same."""
    
    if value is None:
        return None
    value = value.strip()
    
    return value or None

def _item_info(item):
    """Turn a database row into JSON for the frontend."""
    
    return {
        "id": item.id,
        "barcode": item.barcode,
        "product_name": item.product_name,
        "brand": item.brand,
        "package_size": item.package_size,
        "lot_code": item.lot_code,
        "best_by_date": item.best_by_date.isoformat() if item.best_by_date else None,
        "created_at": item.created_at.isoformat() if item.created_at else None,
    }


def _matching_snapshot(item):
    """The food-item fields the matching worker uses (same format as matching_jobs.py)."""
 
    return {
        "product_name": item.product_name,
        "brand": item.brand,
        "package_size": item.package_size,
        "lot_code": item.lot_code,
    }
 
 
def _queue_matching(item):
    """Queue a recall matching job for one saved item.
 
    Returns the job status (job_id, status, ...) for the frontend, or None if
    the item has no product name (matching needs a name to compare).
    A queue problem never stops the item from being saved.
    """
 
    # Step 1: matching can't run without a product name
    food = _matching_snapshot(item)
    if not food["product_name"]:
        return None
 
    # Step 2: record the task in PostgreSQL first, linked to its owner and item,
    # so "View saved matches" can find it (same format as Chenyueyi's matching jobs)
    job_id = uuid4().hex
    payload = {"food_item": food, "top_k": 5, "limit": None}
 
    try:
        register_task(job_id, payload, user_id=item.user_id, food_item_id=item.id)
    except Exception:
        logger.exception("Could not record matching task for food item %s.", item.id)
        return None
 
    # Step 3: send the job to SQS for the matching worker
    try:
        submit_matching_job(food, top_k=5, limit=None, job_id=job_id)
    except Exception:
        # e.g. SQS settings missing; the user can resend it from the job status panel
        logger.exception("SQS submission could not be confirmed for food item %s.", item.id)
        set_task_status(
            job_id,
            "submission_unknown",
            "Queue submission could not be confirmed. Retry submission using the same job ID.",
        )
    else:
        set_task_status(job_id, "queued")
 
    return get_task_status(job_id)

# List the current user's pantry, newest first
@router.get("")
def list_food_items(
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    items = db.scalars(
        select(FoodItem)
        .where(FoodItem.user_id == user.id)  # only this user's items
        .order_by(FoodItem.created_at.desc())
    ).all()
    return [_item_info(item) for item in items]


# Add a product to the current user's pantry
@router.post("", status_code=201)
def add_food_item(
    body: FoodItemCreate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Validate & standardize barcode
    barcode = _standard_barcode(body.barcode)

    # One entry per product
    existing = db.scalar(
        select(FoodItem).where(
            FoodItem.user_id == user.id,
            FoodItem.barcode == barcode,
        )
    )
    if existing:
        raise HTTPException(status_code=409, detail="This product is already in your pantry.")

    # Save item
    item = FoodItem(
        user_id=user.id,
        barcode=barcode,
        product_name=_empty_to_none(body.product_name),
        brand=_empty_to_none(body.brand),
        package_size=_empty_to_none(body.package_size),
    )
    db.add(item)
    db.commit()
    db.refresh(item)

    # Check the new item against recalls right away
    # (returns 201 with the item and its matching job, as in the proposal)
    result = _item_info(item)
    result["matching_job"] = _queue_matching(item)
    return result
 
# Edit a saved item (e.g. add the lot code from the package) and re-check recalls
@router.patch("/{item_id}")
def update_food_item(
    item_id: int,
    body: FoodItemUpdate,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    # Step 1: find the item. 404 (not 403) for someone else's item
    item = db.get(FoodItem, item_id)
    if item is None or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Food item not found.")
 
    # Step 2: matching needs a product name, so it can't be blank
    product_name = _empty_to_none(body.product_name)
    if product_name is None:
        raise HTTPException(status_code=400, detail="Product name cannot be blank.")
 
    # Step 3: remember the matching fields before the edit
    before = _matching_snapshot(item)
 
    # Step 4: save the new values (blank text is saved as NULL)
    item.product_name = product_name
    item.brand = _empty_to_none(body.brand)
    item.package_size = _empty_to_none(body.package_size)
    item.lot_code = _empty_to_none(body.lot_code)
    item.best_by_date = body.best_by_date
    db.commit()
    db.refresh(item)
 
    # Step 5: re-check recalls only if a field used for matching changed
    # (best-by date is not used for matching, so changing only it doesn't re-run)
    result = _item_info(item)
    if _matching_snapshot(item) != before:
        result["matching_job"] = _queue_matching(item)
    else:
        result["matching_job"] = None
    return result


# Remove one item from the current user's pantry
@router.delete("/{item_id}", status_code=204)
def delete_food_item(
    item_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.get(FoodItem, item_id)

    if item is None or item.user_id != user.id:
        raise HTTPException(status_code=404, detail="Food item not found.")

    db.delete(item)
    db.commit()

    # 204 = done
    return Response(status_code=204)

@router.get("/{item_id}/matching-job")
def get_food_item_matching_job(
    item_id: int,
    user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    item = db.get(FoodItem, item_id)

    if item is None or item.user_id != user.id:
        raise HTTPException(
            status_code=404,
            detail="Food item not found.",
        )

    task = db.scalar(
        select(MatchingTask)
        .where(
            MatchingTask.food_item_id == item.id,
            MatchingTask.user_id == user.id,
        )
        .order_by(
            MatchingTask.created_at.desc(),
            MatchingTask.id.desc(),
        )
        .limit(1)
    )

    if task is None:
        return {
            "food_item_id": item.id,
            "job": None,
        }

    completed = db.get(MatchingRun, task.id) is not None

    return {
        "food_item_id": item.id,
        "job": {
            "job_id": task.id,
            "status": "succeeded" if completed else task.status,
            "run_id": task.id if completed else None,
            "error_message": None if completed else task.error_message,
            "created_at": task.created_at,
        },
    }
