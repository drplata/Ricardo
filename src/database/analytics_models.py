"""
Analytics Database Models (§9 Advanced Analytics)

Models for chart state persistence and support/resistance caching.
"""

from datetime import UTC, datetime

from sqlalchemy import (
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
)
from sqlalchemy.orm import relationship

from src.database.connection import JSONB as JSON
from src.database.connection import Base


def utc_now():
    return datetime.now(UTC)


class ChartState(Base):
    """Saved chart configuration per user per ticker."""

    __tablename__ = "chart_states"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    ticker = Column(String(20), nullable=False)
    timeframe = Column(String(10), nullable=False, default="1D")
    chart_type = Column(
        String(20), nullable=False, default="candlestick"
    )  # candlestick, ohlc, line, area
    indicators = Column(JSON, nullable=True)  # [{name, params, visible}]
    drawings = Column(JSON, nullable=True)  # [{type, points, style}]
    layout = Column(String(20), nullable=True, default="single")  # single, 2x1, 2x2
    created_at = Column(DateTime, default=utc_now, nullable=False)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)

    # Relationships
    user = relationship("User", backref="chart_states")

    __table_args__ = (Index("ix_chart_state_user_ticker", "user_id", "ticker", unique=True),)


class SupportResistanceCache(Base):
    """Cached support/resistance computation results."""

    __tablename__ = "support_resistance_cache"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ticker = Column(String(20), nullable=False, index=True)
    period = Column(String(10), nullable=False)  # 1M, 3M, 6M, 1Y, 2Y
    method = Column(String(30), nullable=False)  # pivot_cluster, volume_profile, fractal
    resistance_levels = Column(JSON, nullable=True)  # [{price, strength}]
    support_levels = Column(JSON, nullable=True)  # [{price, strength}]
    current_position = Column(String(30), nullable=True)  # near_support, near_resistance, mid_range
    computed_at = Column(DateTime, default=utc_now, nullable=False)
    expires_at = Column(DateTime, nullable=False)

    __table_args__ = (Index("ix_sr_cache_ticker_period_method", "ticker", "period", "method"),)


class IndexConstituentsCache(Base):
    """Persistent cache for index constituent lists (S&P 500, NASDAQ 100, Dow Jones).

    Index membership changes only during quarterly rebalances, so a stale
    cached list is almost always valid.  The heatmap endpoint writes through
    on every successful FMP fetch and falls back to this table when FMP is
    unavailable.
    """

    __tablename__ = "index_constituents_cache"

    id = Column(Integer, primary_key=True, autoincrement=True)
    index_name = Column(String(30), nullable=False, unique=True)
    constituents = Column(JSON, nullable=False)
    stock_count = Column(Integer, nullable=False, default=0)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now, nullable=False)
