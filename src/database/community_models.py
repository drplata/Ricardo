"""
Community Investing & Competitive Gap Models (Phase L)

Models for:
- Strategy ratings & reviews (L.2.3)
- Strategy performance snapshots (L.2.1)
- Dividend reinvestment configuration (L.3.1)
- Recurring investments (L.3.2)
"""

from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    UniqueConstraint,
)
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.orm import relationship

from src.database.connection import Base


def utc_now():
    return datetime.now(UTC)


# =========================================================================== #
#  Enums                                                                       #
# =========================================================================== #


class RecurringFrequency(StrEnum):
    WEEKLY = "weekly"
    BIWEEKLY = "biweekly"
    MONTHLY = "monthly"


class DRIPMode(StrEnum):
    SAME_POSITION = "same_position"  # reinvest into the same stock
    STRATEGY_ALLOCATION = "strategy_allocation"  # spread across strategy weights


class LeaderboardPeriod(StrEnum):
    ONE_MONTH = "1M"
    THREE_MONTHS = "3M"
    SIX_MONTHS = "6M"
    ONE_YEAR = "1Y"
    ALL_TIME = "ALL"


# =========================================================================== #
#  Strategy Rating & Reviews  (L.2.3)                                          #
# =========================================================================== #


class StrategyRating(Base):
    """User rating + optional review for a community strategy."""

    __tablename__ = "strategy_ratings"

    id = Column(Integer, primary_key=True, autoincrement=True)
    strategy_id = Column(
        Integer,
        ForeignKey("custom_strategies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    stars = Column(Integer, nullable=False)  # 1–5
    review_text = Column(String(500), nullable=True)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    # Relationships
    strategy = relationship("CustomStrategy", backref="ratings")
    user = relationship("User")

    __table_args__ = (
        UniqueConstraint("strategy_id", "user_id", name="uq_strategy_rating_user"),
        CheckConstraint("stars >= 1 AND stars <= 5", name="ck_stars_range"),
    )


# =========================================================================== #
#  Strategy Performance Snapshots  (L.2.1)                                     #
# =========================================================================== #


class StrategyPerformanceSnapshot(Base):
    """Daily performance snapshot for published community strategies.

    Tracks paper-trading returns since the strategy was published.
    Updated by a scheduled job that simulates returns based on
    the strategy's KPI-aligned stock picks.
    """

    __tablename__ = "strategy_performance_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    strategy_id = Column(
        Integer,
        ForeignKey("custom_strategies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    snapshot_date = Column(Date, nullable=False)
    cumulative_return_pct = Column(Float, nullable=False, default=0.0)
    daily_return_pct = Column(Float, nullable=True)
    sharpe_ratio = Column(Float, nullable=True)
    max_drawdown_pct = Column(Float, nullable=True)
    portfolio_value = Column(Numeric(14, 4), nullable=True)  # normalised to $10,000 start
    holdings_count = Column(Integer, nullable=True)
    created_at = Column(DateTime, default=utc_now)

    strategy = relationship("CustomStrategy", backref="performance_snapshots")

    __table_args__ = (
        UniqueConstraint("strategy_id", "snapshot_date", name="uq_strategy_perf_date"),
        Index("idx_strategy_perf_lookup", "strategy_id", "snapshot_date"),
    )


# =========================================================================== #
#  Dividend Reinvestment Configuration  (L.3.1)                                #
# =========================================================================== #


class DividendReinvestmentConfig(Base):
    """Per-portfolio DRIP configuration."""

    __tablename__ = "dividend_reinvestment_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    portfolio_id = Column(
        Integer,
        ForeignKey("user_portfolios.id", ondelete="CASCADE"),
        nullable=False,
    )
    is_enabled = Column(Boolean, default=True)
    mode = Column(
        SQLEnum(DRIPMode, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        default=DRIPMode.SAME_POSITION,
    )
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    __table_args__ = (UniqueConstraint("user_id", "portfolio_id", name="uq_drip_user_portfolio"),)


class DividendEvent(Base):
    """Detected dividend payout from broker sync."""

    __tablename__ = "dividend_events"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    portfolio_id = Column(
        Integer,
        ForeignKey("user_portfolios.id", ondelete="CASCADE"),
        nullable=False,
    )
    ticker = Column(String(20), nullable=False)
    amount = Column(Numeric(14, 4), nullable=False)  # total dividend amount received
    shares_held = Column(Float, nullable=True)
    ex_date = Column(Date, nullable=True)
    pay_date = Column(Date, nullable=True)
    reinvested = Column(Boolean, default=False)
    reinvestment_order_id = Column(String(50), nullable=True)
    detected_at = Column(DateTime, default=utc_now)

    __table_args__ = (Index("idx_dividend_user_portfolio", "user_id", "portfolio_id"),)


# =========================================================================== #
#  Recurring Investments  (L.3.2)                                              #
# =========================================================================== #


class RecurringInvestment(Base):
    """Scheduled automatic investment configuration."""

    __tablename__ = "recurring_investments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    portfolio_id = Column(
        Integer,
        ForeignKey("user_portfolios.id", ondelete="CASCADE"),
        nullable=False,
    )
    strategy_id = Column(Integer, nullable=True)  # optional custom strategy
    amount = Column(Numeric(14, 4), nullable=False)  # investment amount per period
    frequency = Column(
        SQLEnum(RecurringFrequency, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    is_active = Column(Boolean, default=True)
    next_execution_date = Column(Date, nullable=False)
    last_executed_at = Column(DateTime, nullable=True)
    total_invested = Column(Numeric(14, 4), default=0.0)
    execution_count = Column(Integer, default=0)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    __table_args__ = (
        CheckConstraint("amount > 0", name="ck_recurring_amount_positive"),
        Index("idx_recurring_user", "user_id", "is_active"),
        Index("idx_recurring_next_exec", "next_execution_date", "is_active"),
    )


# =========================================================================== #
#  Strategy Clone Tracking  (L.2.2 extension)                                  #
# =========================================================================== #


class StrategyClone(Base):
    """Tracks which community strategy was cloned by whom."""

    __tablename__ = "strategy_clones"

    id = Column(Integer, primary_key=True, autoincrement=True)
    original_strategy_id = Column(
        Integer,
        ForeignKey("custom_strategies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    cloned_strategy_id = Column(
        Integer,
        ForeignKey("custom_strategies.id", ondelete="CASCADE"),
        nullable=False,
    )
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    created_at = Column(DateTime, default=utc_now)


# =========================================================================== #
#  Cash Sweep Configuration  (L.3.3)                                           #
# =========================================================================== #


class CashSweepConfig(Base):
    """Per-portfolio sweep of uninvested cash into a target vehicle."""

    __tablename__ = "cash_sweep_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
    )
    portfolio_id = Column(
        Integer,
        ForeignKey("user_portfolios.id", ondelete="CASCADE"),
        nullable=False,
    )
    is_enabled = Column(Boolean, default=False)
    sweep_target = Column(String(30), nullable=False, default="money_market")
    min_cash_balance = Column(Numeric(14, 4), default=100.0)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    __table_args__ = (
        UniqueConstraint("user_id", "portfolio_id", name="uq_cash_sweep_user_portfolio"),
    )
