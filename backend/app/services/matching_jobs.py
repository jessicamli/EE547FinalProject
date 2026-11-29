"""Persist matching task state independently of SQS delivery."""

from sqlalchemy import func, update
from sqlalchemy.dialects.postgresql import insert

from ..database import SessionLocal
from ..models import MatchingRun, MatchingTask


def register_task(job_id, payload, *, user_id=None):
    with SessionLocal.begin() as session:
        session.execute(
            insert(MatchingTask)
            .values(
                id=job_id,
                payload=payload,
                user_id=user_id,
                status="queued",
            )
            .on_conflict_do_nothing(index_elements=["id"])
        )

        task = session.get(MatchingTask, job_id)

        # Web submissions cannot reuse another user's task ID.
        # Existing tasks without an owner cannot be claimed.
        if user_id is not None and task.user_id != user_id:
            raise ValueError("This job ID is not available.")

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