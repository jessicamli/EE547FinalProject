"""Read matching results and manage consumer feedback and admin reviews."""

from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from datetime import datetime, timezone
from typing import Literal

from fastapi import Query
from sqlalchemy import or_

from pydantic import BaseModel, Field

from ..database import get_db
from ..models import MatchingRun, RecallMatch
from ..auth import get_current_user, require_admin
from ..models import User
from ..services.matching_access import require_task_access


router = APIRouter(
    prefix="/matching-runs",
    tags=["Matching results"],
)


@router.get("/{run_id}/matches")
def get_matching_results(
    run_id: str = Path(pattern=r"^[0-9a-f]{32}$"),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    require_task_access(db, run_id, user)
    run = db.get(MatchingRun, run_id)

    if run is None:
        raise HTTPException(
            status_code=404,
            detail="Matching run not found.",
        )

    statement = (
        select(RecallMatch)
        .where(RecallMatch.run_id == run_id)
        .order_by(RecallMatch.rank.asc())
    )

    records = db.execute(statement).scalars().all()

    matches = []

    for record in records:
        result = dict(record.result_snapshot)
        result["match_id"] = record.id
        matches.append(result)

    return {
        "run_id": run.id,
        "viewer_role": user.role,
        "created_at": run.created_at,
        "food_item": run.food_snapshot,
        "model": run.model_name,
        "matching_method": run.matching_method,
        "search_scope": run.search_scope,
        "match_count": len(matches),
        "matches": matches,
    }

class ReviewRequest(BaseModel):
    review_status: Literal[
        "needs_review",
        "confirmed",
        "rejected",
    ]
    review_note: str = Field(default="", max_length=2000)


@router.patch("/{run_id}/matches/{match_id}/review")
def update_match_review(
    payload: ReviewRequest,
    run_id: str = Path(pattern=r"^[0-9a-f]{32}$"),
    match_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    note = payload.review_note.strip()

    if payload.review_status != "needs_review" and not note:
        raise HTTPException(
            status_code=422,
            detail="Please explain why this candidate is confirmed or rejected.",
        )

    statement = (
        select(RecallMatch)
        .where(
            RecallMatch.id == match_id,
            RecallMatch.run_id == run_id,
        )
        .with_for_update()
    )

    record = db.execute(statement).scalar_one_or_none()

    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Matching candidate not found.",
        )

    updated_result = dict(record.result_snapshot)
    updated_result["review_status"] = payload.review_status
    updated_result["review_note"] = note
    updated_result["reviewed_at"] = datetime.now(timezone.utc).isoformat()
    updated_result["reviewed_by"] = user.id

    record.result_snapshot = updated_result

    db.commit()

    return {
        "match_id": record.id,
        "run_id": record.run_id,
        "review_status": updated_result["review_status"],
        "review_note": updated_result["review_note"],
        "reviewed_at": updated_result["reviewed_at"],
    }

class FeedbackRequest(BaseModel):
    feedback_status: Literal[
        "possible_match",
        "not_match",
        "unsure",
    ]
    feedback_note: str = Field(min_length=1, max_length=2000)


@router.patch("/{run_id}/matches/{match_id}/feedback")
def update_consumer_feedback(
    payload: FeedbackRequest,
    run_id: str = Path(pattern=r"^[0-9a-f]{32}$"),
    match_id: int = Path(gt=0),
    db: Session = Depends(get_db),
    user: User = Depends(get_current_user),
):
    task = require_task_access(db, run_id, user)

    # Only the owner submits consumer feedback.
    if task.user_id != user.id:
        raise HTTPException(
            status_code=403,
            detail="Only the task owner can submit consumer feedback.",
        )

    note = payload.feedback_note.strip()

    if not note:
        raise HTTPException(
            status_code=422,
            detail="Please explain your feedback.",
        )

    record = db.scalar(
        select(RecallMatch)
        .where(
            RecallMatch.id == match_id,
            RecallMatch.run_id == run_id,
        )
        .with_for_update()
    )

    if record is None:
        raise HTTPException(
            status_code=404,
            detail="Matching candidate not found.",
        )

    feedback = {
        "status": payload.feedback_status,
        "note": note,
        "submitted_by": user.id,
        "submitted_at": datetime.now(timezone.utc).isoformat(),
    }

    updated_result = dict(record.result_snapshot)
    updated_result["consumer_feedback"] = feedback
    record.result_snapshot = updated_result

    db.commit()

    return {
        "match_id": record.id,
        "run_id": record.run_id,
        "consumer_feedback": feedback,
    }

@router.get("/admin/feedback")
def list_consumer_feedback(
    view: Literal["pending", "all"] = Query(default="pending"),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
    user: User = Depends(require_admin),
):
    snapshot = RecallMatch.result_snapshot
    submitted_at = snapshot["consumer_feedback"]["submitted_at"].astext
    reviewed_at = snapshot["reviewed_at"].astext

    statement = (
        select(RecallMatch, MatchingRun)
        .join(MatchingRun, RecallMatch.run_id == MatchingRun.id)
        .where(submitted_at.is_not(None))
    )

    if view == "pending":
        statement = statement.where(
            or_(
                reviewed_at.is_(None),
                submitted_at > reviewed_at,
                snapshot["review_status"].astext == "needs_review",
            )
        )

    records = db.execute(
        statement
        .order_by(submitted_at.desc(), RecallMatch.id.desc())
        .offset(offset)
        .limit(limit + 1)
    ).all()

    items = []

    for match, run in records[:limit]:
        result = dict(match.result_snapshot)

        items.append({
            "match_id": match.id,
            "run_id": run.id,
            "food_item": run.food_snapshot,
            "recall_number": result.get("recall_number"),
            "product_description": result.get("product_description"),
            "consumer_feedback": result.get("consumer_feedback"),
            "review_status": result.get("review_status", "needs_review"),
            "review_note": result.get("review_note", ""),
            "reviewed_at": result.get("reviewed_at"),
        })

    return {
        "items": items,
        "has_more": len(records) > limit,
    }