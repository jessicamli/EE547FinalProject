"""Access checks shared by matching APIs."""

from fastapi import HTTPException
from sqlalchemy import select

from ..models import MatchingTask


def require_task_access(db, job_id, user):
    task = db.scalar(
        select(MatchingTask).where(MatchingTask.id == job_id)
    )

    if task is None:
        raise HTTPException(
            status_code=404,
            detail="Matching task not found.",
        )

    if user.role != "admin" and task.user_id != user.id:
        raise HTTPException(
            status_code=404,
            detail="Matching task not found.",
        )

    return task