"""
User Alert ORM Models

Stores user-defined price, percentage-change, volume-spike and news-keyword
alerts.  Two tables:

- ``user_alerts``        — the alert definition created by the user.
- ``alert_trigger_logs`` — immutable log of every time an alert fired.
"""

import enum
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import Boolean, Column, DateTime, ForeignKey, Index, Integer, Numeric, String, Text
from sqlalchemy import Enum as SQLEnum

from src.database.connection import JSONB as JSON
from src.database.connection import Base


def utc_now() -> datetime:
    """Return current UTC time (timezone-aware). Use instead of datetime.utcnow()."""
    return datetime.now(UTC)


# =============================================================================
# ENUMS
# =============================================================================


class AlertType(enum.StrEnum):
    """Supported alert trigger conditions."""

    # Price-based alerts
    PRICE_ABOVE = "price_above"
    PRICE_BELOW = "price_below"
    PCT_CHANGE = "pct_change"

    # Keyword / volume alerts
    NEWS_KEYWORD = "news_keyword"
    VOLUME_SPIKE = "volume_spike"

    # Technical indicator alerts
    RSI_ABOVE = "rsi_above"
    RSI_BELOW = "rsi_below"
    MACD_CROSSOVER = "macd_crossover"
    SMA_CROSS_ABOVE = "sma_cross_above"
    SMA_CROSS_BELOW = "sma_cross_below"
    BOLLINGER_UPPER = "bollinger_upper"
    BOLLINGER_LOWER = "bollinger_lower"


class AlertStatus(enum.StrEnum):
    """Lifecycle state of an alert."""

    ACTIVE = "active"
    TRIGGERED = "triggered"
    PAUSED = "paused"
    EXPIRED = "expired"


class AlertDelivery(enum.StrEnum):
    """Where to deliver the alert notification."""

    IN_APP = "in_app"
    EMAIL = "email"
    BOTH = "both"


# =============================================================================
# MODELS
# =============================================================================


class UserAlert(Base):
    """
    A user-defined alert on a specific ticker.

    Supports price thresholds, percentage change, volume spikes, and
    news-keyword matching.  Status transitions:
      ACTIVE → TRIGGERED (one-shot) or stays ACTIVE (recurring)
      ACTIVE → PAUSED    (user paused)
      ACTIVE → EXPIRED   (expires_at passed)
    """

    __tablename__ = "user_alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ticker = Column(String(20), nullable=False, index=True)
    alert_type = Column(SQLEnum(AlertType), nullable=False)
    threshold = Column(Numeric(18, 6), nullable=True)
    keyword = Column(String(255), nullable=True)
    delivery = Column(SQLEnum(AlertDelivery), default=AlertDelivery.IN_APP, nullable=False)
    status = Column(SQLEnum(AlertStatus), default=AlertStatus.ACTIVE, nullable=False, index=True)
    note = Column(Text, nullable=True)
    expires_at = Column(DateTime(timezone=True), nullable=True)
    triggered_at = Column(DateTime(timezone=True), nullable=True)
    triggered_value = Column(Numeric(18, 6), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    __table_args__ = (
        Index("ix_user_alerts_user_status", "user_id", "status"),
        Index("ix_user_alerts_ticker_status", "ticker", "status"),
        {"extend_existing": True},
    )

    def __repr__(self) -> str:
        return (
            f"<UserAlert(id={self.id}, user={self.user_id}, "
            f"ticker={self.ticker}, type={self.alert_type}, status={self.status})>"
        )

    def to_dict(self) -> dict[str, Any]:
        """Serialise to a JSON-safe dict."""
        return {
            "id": self.id,
            "user_id": self.user_id,
            "ticker": self.ticker,
            "alert_type": self.alert_type.value if self.alert_type else None,
            "threshold": float(self.threshold) if self.threshold is not None else None,
            "keyword": self.keyword,
            "delivery": self.delivery.value if self.delivery else None,
            "status": self.status.value if self.status else None,
            "note": self.note,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "triggered_at": self.triggered_at.isoformat() if self.triggered_at else None,
            "triggered_value": (
                float(self.triggered_value) if self.triggered_value is not None else None
            ),
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "updated_at": self.updated_at.isoformat() if self.updated_at else None,
        }


class AlertTriggerLog(Base):
    """
    Immutable record of every alert fire event.

    Written once when an alert condition is satisfied; never mutated.
    The ``delivered`` flag is updated asynchronously after the notification
    delivery attempt completes.
    """

    __tablename__ = "alert_trigger_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    alert_id = Column(
        Integer,
        ForeignKey("user_alerts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    ticker = Column(String(20), nullable=False)
    trigger_value = Column(Numeric(18, 6), nullable=True)
    trigger_metadata = Column("metadata", JSON, nullable=True)
    delivered = Column(Boolean, default=False, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)

    __table_args__ = ({"extend_existing": True},)

    def __repr__(self) -> str:
        return (
            f"<AlertTriggerLog(id={self.id}, alert_id={self.alert_id}, "
            f"ticker={self.ticker}, delivered={self.delivered})>"
        )
