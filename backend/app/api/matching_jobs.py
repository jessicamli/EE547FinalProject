"""Local development APIs for submitting and checking matching jobs."""

import logging
"""APIs for submitting and checking matching jobs."""

import logging

from fastapi import APIRouter, Depends, HTTPException, Path
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from ..auth import get_current_user
from ..database import get_db
from ..models import User
from ..services.matching_access import require_task_access
from ..services.matching_jobs import (
    get_task_payload,
    get_task_status,
    register_task,
    set_task_status,
)
from ..task_queue import submit_matching_job


logger = logging.getLogger(__name__)

router = APIRouter(
    prefix="/matching-jobs",
    tags=["Matching jobs"],
)


class MatchingRequest(BaseModel):
    job_id: str = Field(pattern=r"^[0-9a-f]{32}$")
    product_name: str = Field(min_length=1, max_length=500)
    brand: str | None = Field(default=None, max_length=300)
    package_size: str | None = Field(default=None, max_length=200)
    lot_code: str | None = Field(default=None, max_length=300)


def dispatch_task(job_id, payload):
    try:
        submit_matching_job(
            payload["food_item"],
            top_k=payload["top_k"],
            limit=payload["limit"],
            job_id=job_id,
        )
    except Exception:
        logger.exception("SQS submission could not be confirmed.")
        set_task_status(
            job_id,
            "submission_unknown",
            "Queue submission could not be confirmed. "
            "Retry submission using the same job ID.",
        )
    else:
        set_task_status(job_id, "queued")

    return get_task_status(job_id)


@router.post("", status_code=202)
def create_matching_job(
    body: MatchingRequest,
    user: User = Depends(get_current_user),
):
    if not body.product_name.strip():
        raise HTTPException(
            status_code=422,
            detail="Product name cannot be blank.",
        )

    food_item = {
        "product_name": body.product_name.strip(),
        "brand": (body.brand or "").strip() or None,
        "package_size": (body.package_size or "").strip() or None,
        "lot_code": (body.lot_code or "").strip() or None,
    }

    payload = {
        "food_item": food_item,
        "top_k": 5,
        "limit": None,
    }

    try:
        register_task(body.job_id, payload, user_id=user.id)
    except ValueError as error:
        raise HTTPException(status_code=409, detail=str(error))

    current = get_task_status(body.job_id)

    if current["status"] not in {"queued", "submission_unknown"}:
        return current

    return dispatch_task(body.job_id, payload)


@router.get("/{job_id}")
def read_matching_job(
    job_id: str = Path(pattern=r"^[0-9a-f]{32}$"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    require_task_access(db, job_id, user)
    task = get_task_status(job_id)

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Matching job not found.",
        )

    return task


@router.post("/{job_id}/retry-submission", status_code=202)
def retry_submission(
    job_id: str = Path(pattern=r"^[0-9a-f]{32}$"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    require_task_access(db, job_id, user)
    task = get_task_status(job_id)

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Matching job not found.",
        )

    if task["status"] not in {"queued", "submission_unknown"}:
        return task

    return dispatch_task(job_id, get_task_payload(job_id))