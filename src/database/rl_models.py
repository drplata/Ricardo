"""
RL Model Database Models (Phase 3)

ORM model for reinforcement learning portfolio optimization models.
Tracks model configuration, training status, results metrics, and deployment.
"""

from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy import Enum as SQLEnum

from src.database.connection import JSONB as JSON
from src.database.connection import Base


def utc_now():
    """Return current UTC time (timezone-aware)."""
    return datetime.now(UTC)


def _enum(enum_class: type, name: str) -> SQLEnum:
    """SQLAlchemy 2.x requires values_callable so it uses enum VALUES (lowercase)
    not member NAMES (uppercase) when storing to a PostgreSQL native enum type."""
    return SQLEnum(
        enum_class,
        name=name,
        create_type=False,
        values_callable=lambda x: [e.value for e in x],
    )


# =============================================================================
# ENUMS
# =============================================================================


class RLModelStatus(StrEnum):
    """Status of an RL model through its lifecycle."""

    PENDING = "pending"  # Created, waiting for training to start
    TRAINING = "training"  # Training in progress
    VALIDATING = "validating"  # Training done, running validation
    READY = "ready"  # Training complete, model usable
    DEPLOYED = "deployed"  # Model is actively managing a portfolio
    FAILED = "failed"  # Training failed
    ARCHIVED = "archived"  # Soft-deleted / retired


# =============================================================================
# ORM MODEL
# =============================================================================


class RLModel(Base):
    """
    Reinforcement learning portfolio optimization model.

    Stores configuration, training progress, evaluation metrics, and
    deployment state for RL models trained via RLTrainingService.

    Lifecycle: pending → training → validating → ready → deployed
                                                      → archived
               pending → training → failed
    """

    __tablename__ = "rl_models"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)
    status = Column(
        _enum(RLModelStatus, "rlmodelstatus"),
        nullable=False,
        default=RLModelStatus.PENDING,
        server_default="pending",
    )

    # ── Configuration (stored as JSON) ────────────────────────────────────
    symbols = Column(JSON, nullable=False)  # ["AAPL", "MSFT", ...]
    reward_config = Column(
        JSON, server_default="{}", nullable=False
    )  # {sharpe: 0.4, sortino: 0.3, ...}
    training_params = Column(
        JSON, server_default="{}", nullable=False
    )  # {total_timesteps, learning_rate, lookback, ...}

    # ── Results (populated after training) ────────────────────────────────
    train_metrics = Column(JSON, nullable=True)  # EvalMetrics dict
    val_metrics = Column(JSON, nullable=True)
    test_metrics = Column(JSON, nullable=True)
    model_path = Column(String(500), nullable=True)

    # ── Deployment ────────────────────────────────────────────────────────
    deployed_portfolio_id = Column(
        Integer,
        ForeignKey("user_portfolios.id", ondelete="SET NULL"),
        nullable=True,
    )

    # ── Training progress ─────────────────────────────────────────────────
    celery_task_id = Column(String(255), nullable=True)
    progress_pct = Column(Integer, default=0, server_default="0")
    error_message = Column(Text, nullable=True)

    # ── Timestamps ────────────────────────────────────────────────────────
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)
    trained_at = Column(DateTime(timezone=True), nullable=True)
    deployed_at = Column(DateTime(timezone=True), nullable=True)

    # ── Soft delete ───────────────────────────────────────────────────────
    is_deleted = Column(Boolean, default=False, nullable=False, server_default="false")

    # ── Indexes ───────────────────────────────────────────────────────────
    __table_args__ = (
        Index("ix_rl_models_user_id", "user_id"),
        Index("ix_rl_models_status", "status"),
        Index("ix_rl_models_created_at", "created_at"),
    )

    def __repr__(self) -> str:
        return (
            f"<RLModel(id={self.id}, name='{self.name}', "
            f"status={self.status}, user_id={self.user_id})>"
        )
