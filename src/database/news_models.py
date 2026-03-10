"""
News Signal Database Models (§10 Stock News & AI Signal Discovery)

Models for AI signal caching and user news alerts.
"""

from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
)
from sqlalchemy.orm import relationship

from src.database.connection import JSONB as JSON
from src.database.connection import Base


def utc_now():
    return datetime.now(UTC)


class NewsSignalCache(Base):
    """Cached AI-generated news signal per ticker."""

    __tablename__ = "news_signal_cache"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ticker = Column(String(20), nullable=False, index=True)
    signal = Column(String(20), nullable=False)  # strong_buy, buy, hold, sell, strong_sell
    confidence = Column(Float, nullable=False, default=0.0)
    reasoning = Column(Text, nullable=True)
    key_factors = Column(JSON, nullable=True)  # [{factor, impact, emoji}]
    article_count = Column(Integer, nullable=False, default=0)
    sentiment_comparison = Column(
        JSON, nullable=True
    )  # {news_signal, sentiment_score, aligned, divergence_details}
    created_at = Column(DateTime, default=utc_now, nullable=False, index=True)
    expires_at = Column(DateTime, nullable=False)

    __table_args__ = (Index("ix_news_signal_ticker_created", "ticker", "created_at"),)


class NewsAlert(Base):
    """User subscription for news alert on a ticker."""

    __tablename__ = "news_alerts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ticker = Column(String(20), nullable=False, index=True)
    alert_type = Column(
        String(30), nullable=False, default="strong_signal"
    )  # strong_signal, divergence, any_signal
    is_active = Column(Boolean, default=True, nullable=False)
    last_triggered_at = Column(DateTime, nullable=True)
    created_at = Column(DateTime, default=utc_now, nullable=False)

    # Relationships
    user = relationship("User", backref="news_alerts")

    __table_args__ = (Index("ix_news_alert_user_ticker", "user_id", "ticker"),)
