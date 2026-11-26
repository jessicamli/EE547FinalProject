"""Read saved matching results.

Local development version: authentication and ownership checks
will be added when user accounts and food items are integrated.
"""

from fastapi import APIRouter, Depends, HTTPException, Path
from sqlalchemy import select
from sqlalchemy.orm import Session

from datetime import datetime, timezone
from typing import Literal

from pydantic import BaseModel, Field

from ..database import get_db
from ..models import MatchingRun, RecallMatch


router = APIRouter(
    prefix="/matching-runs",
    tags=["Matching results"],
)


@router.get("/{run_id}/matches")
def get_matching_results(
    run_id: str = Path(pattern=r"^[0-9a-f]{32}$"),
    db: Session = Depends(get_db),
):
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

    record.result_snapshot = updated_result

    db.commit()

    return {
        "match_id": record.id,
        "run_id": record.run_id,
        "review_status": updated_result["review_status"],
        "review_note": updated_result["review_note"],
        "reviewed_at": updated_result["reviewed_at"],
    }