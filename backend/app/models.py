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

    user_id = Column(
        Integer,
        ForeignKey("users.id"),
        nullable=True,
        index=True,
    )
    food_item_id = Column(
        Integer,
        ForeignKey("food_items.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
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

# Following section is for users, login sessions, and pantry items
class User(Base):
    """One account. role is "consumer" (default) or "admin"."""
    
    __tablename__ = "users"
    id = Column(Integer, primary_key=True)
    email = Column(Text, nullable=False, unique=True)
    password_hash = Column(Text, nullable=False) # Only store hash (not actual password!)
    role = Column(Text, nullable=False, default="consumer") # Registration always creates consumers; admins are set in the database

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

class UserSession(Base):
    """A logged-in browser. The browser's cookie holds the matching token."""

    __tablename__ = "sessions"
    id = Column(Integer, primary_key=True)
 
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"), # Deleting a user also deletes their sessions
        nullable=False,
        index=True,
    )

    # SHA-256 hash of the cookie token (so a database leak can't be used to log in)
    token_hash = Column(Text, nullable=False, unique=True)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )
    expires_at = Column(DateTime(timezone=True), nullable=False)


class FoodItem(Base):
    """One product in one user's digital pantry."""

    __tablename__ = "food_items"
    id = Column(Integer, primary_key=True)

    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    barcode = Column(Text, nullable=False)
    product_name = Column(Text)
    brand = Column(Text)
    package_size = Column(Text)

    # Empty when saved; asked for later only if a recall match needs them
    lot_code = Column(Text)
    best_by_date = Column(Date)

    created_at = Column(
        DateTime(timezone=True),
        nullable=False,
        server_default=func.now(),
    )

    # Each user can have each product only once
    __table_args__ = (
        UniqueConstraint(
            "user_id",
            "barcode",
            name="uq_food_items_user_barcode",
        ),
    )
