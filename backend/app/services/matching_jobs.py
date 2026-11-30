"""Persist matching task state independently of SQS delivery."""

from sqlalchemy import func, update
from sqlalchemy.dialects.postgresql import insert

from ..database import SessionLocal
from ..models import MatchingRun, MatchingTask


def register_task(job_id, payload, *, user_id=None, food_item_id=None):
    with SessionLocal.begin() as session:
        session.execute(
            insert(MatchingTask)
            .values(
                id=job_id,
                payload=payload,
                user_id=user_id,
                food_item_id=food_item_id,
                status="queued",
            )
            .on_conflict_do_nothing(index_elements=["id"])
        )

        task = session.get(MatchingTask, job_id)

        # Web submissions cannot reuse another user's task ID.
        # Existing tasks without an owner cannot be claimed.
        if user_id is not None and task.user_id != user_id:
            raise ValueError("This job ID is not available.")

        if food_item_id is not None and task.food_item_id != food_item_id:
            raise ValueError("This job ID belongs to a different food item.")

        if task.payload != payload:
            raise ValueError(
                "This job ID is already associated with different input."
            )


def set_task_status(job_id, status, error_message=None):
    with SessionLocal.begin() as session:
        # Saved results take precedence over an error from a duplicate worker.
        if session.get(MatchingRun, job_id) is not None:
            status = "succeeded"
            error_message = None

        statement = update(MatchingTask).where(
            MatchingTask.id == job_id,
            MatchingTask.status != "succeeded",
        )

        # A delayed submission response must not reset a running task.
        if status in {"queued", "submission_unknown"}:
            statement = statement.where(
                MatchingTask.status.in_(
                    ["queued", "submission_unknown"]
                )
            )

        session.execute(
            statement.values(
                status=status,
                error_message=error_message,
                updated_at=func.now(),
            )
        )


def get_task_status(job_id):
    with SessionLocal() as session:
        task = session.get(MatchingTask, job_id)

        if task is None:
            return None

        completed = session.get(MatchingRun, job_id) is not None

        return {
            "job_id": task.id,
            "status": "succeeded" if completed else task.status,
            "error_message": None if completed else task.error_message,
            "run_id": task.id if completed else None,
            "created_at": task.created_at,
            "updated_at": task.updated_at,
        }


def get_task_payload(job_id):
    with SessionLocal() as session:
        task = session.get(MatchingTask, job_id)
        return dict(task.payload) if task is not None else None


def queue_pantry_rematches(recall_version):
    """Queue one task per saved item and input/data version."""
    import hashlib
    import json
    import logging
    from uuid import NAMESPACE_URL, uuid5

    from sqlalchemy import select

    from ..models import FoodItem
    from ..task_queue import submit_matching_job

    logger = logging.getLogger(__name__)

    # Copy values before closing the database session.
    with SessionLocal() as session:
        items = [
            {
                "id": item.id,
                "user_id": item.user_id,
                "product_name": item.product_name,
                "brand": item.brand,
                "package_size": item.package_size,
                "lot_code": item.lot_code,
            }
            for item in session.scalars(
                select(FoodItem).order_by(FoodItem.id)
            ).all()
        ]

    counts = {
        "submitted": 0,
        "already_started_or_finished": 0,
        "missing_product_name": 0,
    }

    for item in items:
        food = {}

        for field in ("product_name", "brand", "package_size", "lot_code"):
            value = item[field]
            food[field] = str(value).strip() if value is not None else None
            food[field] = food[field] or None

        if not food["product_name"]:
            counts["missing_product_name"] += 1
            continue

        input_hash = hashlib.sha256(
            json.dumps(
                food,
                sort_keys=True,
                ensure_ascii=False,
                separators=(",", ":"),
            ).encode("utf-8")
        ).hexdigest()

        # The same item, owner, food snapshot and recall version reuse one ID.
        job_id = uuid5(
            NAMESPACE_URL,
            (
                f"ee547:pantry-rematch:v1:{recall_version}:"
                f"{item['user_id']}:{item['id']}:{input_hash}"
            ),
        ).hex

        # Keep the payload compatible with the existing matching worker.
        payload = {
            "food_item": food,
            "top_k": 5,
            "limit": None,
        }

        register_task(
            job_id,
            payload,
            user_id=item["user_id"],
            food_item_id=item["id"],
        )

        current = get_task_status(job_id)

        if current["status"] not in {"queued", "submission_unknown"}:
            counts["already_started_or_finished"] += 1
            continue

        try:
            submit_matching_job(
                food,
                top_k=5,
                limit=None,
                job_id=job_id,
            )
        except Exception:
            set_task_status(
                job_id,
                "submission_unknown",
                "Could not confirm queue submission.",
            )
            # Leave the ingestion message unacknowledged so it can retry.
            raise RuntimeError(
                f"Could not confirm rematching submission for item {item['id']}."
            ) from None

        set_task_status(job_id, "queued")
        counts["submitted"] += 1

        logger.info(
            "Queued pantry rematch: item=%s job=%s",
            item["id"],
            job_id,
        )

    return counts