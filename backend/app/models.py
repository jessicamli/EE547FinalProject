"""Database models for recall records."""

from sqlalchemy import (
    Column,
    Date,
    DateTime,
    Integer,
    Text,
    func,
)
from sqlalchemy.dialects.postgresql import JSONB

from .database import Base
from sqlalchemy import Float, ForeignKey, UniqueConstraint


class Recall(Base):
    __tablename__ = "recalls"

    id = Column(Integer, primary_key=True)

    recall_number = Column(Text, nullable=False, unique=True)
    event_id = Column(Text, index=True)

    source = Column(Text, nullable=False)
    product_type = Column(Text)
    product_description = Column(Text)
    recalling_firm = Column(Text)
    reason_for_recall = Column(Text)

    classification = Column(Text)
    status = Column(Text, index=True)
    distribution_pattern = Column(Text)
    product_quantity = Column(Text)

    code_info = Column(Text)
    more_code_info = Column(Text)

    city = Column(Text)
    state = Column(Text)
    country = Column(Text)

    report_date = Column(Date)
    recall_initiation_date = Column(Date)
    center_classification_date = Column(Date)
    termination_date = Column(Date)

    raw_data = Column(JSONB, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

class MatchingRun(Base):
    """One matching execution and its input snapshot."""

    __tablename__ = "matching_runs"

    id = Column(Text, primary_key=True)

    food_snapshot = Column(JSONB, nullable=False)
    model_name = Column(Text, nullable=False)
    matching_method = Column(Text, nullable=False)
    search_scope = Column(JSONB, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )


class RecallMatch(Base):
    """A ranked candidate produced by one matching execution."""

    __tablename__ = "recall_matches"

    id = Column(Integer, primary_key=True)

    run_id = Column(
        Text,
        ForeignKey("matching_runs.id"),
        nullable=False,
        index=True,
    )
    recall_id = Column(
        Integer,
        ForeignKey("recalls.id"),
        nullable=False,
        index=True,
    )

    rank = Column(Integer, nullable=False)
    similarity_score = Column(Float, nullable=False)
    ranking_score = Column(Float, nullable=False)

    # Preserve evidence and the recall details shown at matching time.
    result_snapshot = Column(JSONB, nullable=False)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    __table_args__ = (
        UniqueConstraint(
            "run_id",
            "recall_id",
            name="uq_recall_matches_run_recall",
        ),
    )

class MatchingTask(Base):
    __tablename__ = "matching_tasks"

    id = Column(Text, primary_key=True)
    payload = Column(JSONB, nullable=False)
    status = Column(Text, nullable=False, default="queued")
    error_message = Column(Text, nullable=True)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    updated_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )