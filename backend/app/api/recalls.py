"""Browse and search recall records already stored in PostgreSQL."""

from fastapi import APIRouter, Depends, HTTPException, Path, Query
from sqlalchemy import or_, select
from sqlalchemy.orm import Session

from ..database import get_db
from ..models import Recall


router = APIRouter(prefix="/recalls", tags=["Recalls"])


def recall_info(record):
    return {
        "id": record.id,
        "recall_number": record.recall_number,
        "product_description": record.product_description,
        "recalling_firm": record.recalling_firm,
        "reason_for_recall": record.reason_for_recall,
        "classification": record.classification,
        "status": record.status,
        "report_date": record.report_date,
        "recall_initiation_date": record.recall_initiation_date,
        "code_info": record.code_info,
        "distribution_pattern": record.distribution_pattern,
        "source": record.source,
    }


@router.get("")
def list_recalls(
    q: str = Query(default="", max_length=200),
    limit: int = Query(default=20, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    db: Session = Depends(get_db),
):
    statement = select(Recall)
    term = q.strip()

    if term:
        statement = statement.where(
            or_(
                Recall.product_description.icontains(term, autoescape=True),
                Recall.recalling_firm.icontains(term, autoescape=True),
                Recall.recall_number.icontains(term, autoescape=True),
                Recall.reason_for_recall.icontains(term, autoescape=True),
            )
        )

    records = db.scalars(
        statement
        .order_by(Recall.report_date.desc().nullslast(), Recall.id.desc())
        .offset(offset)
        .limit(limit + 1)
    ).all()

    return {
        "items": [recall_info(record) for record in records[:limit]],
        "limit": limit,
        "offset": offset,
        "has_more": len(records) > limit,
    }


@router.get("/{recall_id}")
def get_recall(
    recall_id: int = Path(gt=0),
    db: Session = Depends(get_db),
):
    record = db.get(Recall, recall_id)

    if record is None:
        raise HTTPException(status_code=404, detail="Recall not found.")

    return recall_info(record)