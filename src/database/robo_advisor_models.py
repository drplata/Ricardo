"""
Robo-Advisor Database Models (Phase K.7)

ORM models for the adaptive robo-advisor system:
- RoboAdvisorProfile: Per-user configuration and preferences
- RegimeSnapshot: Historical regime detection records for audit trail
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
    """Return current UTC time (timezone-aware)."""
    return datetime.now(UTC)


class RoboAdvisorProfile(Base):
    """
    Per-user robo-advisor configuration.

    Stores the user's robo-advisor preferences including:
    - Risk scaling factor (how much to dampen/amplify regime allocations)
    - Rebalance frequency and drift threshold
    - Asset-class constraints (min/max bounds per class)
    - Auto-rebalance toggle
    """

    __tablename__ = "robo_advisor_profiles"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )

    # ── Risk Scaling ────────────────────────────────────────────────────
    # Multiplier applied to regime-recommended equity weight.
    # 0.5 = conservative (halves equity exposure), 1.0 = neutral,
    # 1.5 = aggressive (50% more equity).  Clamped to [0.2, 2.0].
    risk_scale = Column(Float, default=1.0, nullable=False)

    # ── Rebalancing Preferences ─────────────────────────────────────────
    rebalance_frequency = Column(
        String(20), default="monthly", nullable=False
    )  # daily, weekly, monthly, quarterly
    drift_threshold = Column(Float, default=0.05, nullable=False)  # 5% drift triggers rebalance
    auto_rebalance = Column(Boolean, default=False, nullable=False)

    # ── Asset-Class Constraints (JSON) ──────────────────────────────────
    # Example: {"equities": {"min": 0.20, "max": 0.80}, "bonds": {...}}
    # NULL means no constraints — use regime defaults directly.
    asset_constraints = Column(JSON, nullable=True)

    # ── Excluded Tickers ────────────────────────────────────────────────
    # JSON array of symbols the user never wants held (e.g. ["BA", "XOM"])
    excluded_symbols = Column(JSON, nullable=True)

    # ── Benchmark ───────────────────────────────────────────────────────
    benchmark_symbol = Column(String(20), default="SPY", nullable=False)

    # ── Timestamps ──────────────────────────────────────────────────────
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    # ── Relationships ───────────────────────────────────────────────────
    user = relationship("User", backref="robo_advisor_profile", uselist=False)

    __table_args__ = (Index("ix_robo_profile_user", "user_id"),)

    def __repr__(self) -> str:
        return (
            f"<RoboAdvisorProfile user_id={self.user_id} "
            f"risk_scale={self.risk_scale} auto={self.auto_rebalance}>"
        )


class RegimeSnapshot(Base):
    """
    Point-in-time record of a detected market regime.

    Stored each time the robo-advisor runs regime detection for a user so
    that allocation decisions are fully auditable.  The ``allocation``
    column stores the *adjusted* allocation (after risk scaling and
    constraint enforcement), not the raw regime recommendation.
    """

    __tablename__ = "regime_snapshots"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    portfolio_id = Column(
        Integer,
        ForeignKey("user_portfolios.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # ── Regime Detection Results ────────────────────────────────────────
    regime = Column(String(30), nullable=False)  # MarketRegime enum value
    probability = Column(Float, nullable=False)
    risk_adjustment = Column(Float, nullable=False)

    # ── Regime Metrics ──────────────────────────────────────────────────
    avg_return = Column(Float, nullable=True)
    volatility = Column(Float, nullable=True)
    sharpe_ratio = Column(Float, nullable=True)
    max_drawdown = Column(Float, nullable=True)

    # ── Transition Forecast ─────────────────────────────────────────────
    likely_next_regime = Column(String(30), nullable=True)
    transition_probability = Column(Float, nullable=True)

    # ── Allocation Decision ─────────────────────────────────────────────
    # The final allocation sent to the user, after risk_scale and
    # constraint clamping.
    raw_allocation = Column(JSON, nullable=True)  # Regime default
    adjusted_allocation = Column(JSON, nullable=True)  # After user prefs

    # ── Context ─────────────────────────────────────────────────────────
    benchmark_symbol = Column(String(20), nullable=True)
    notes = Column(Text, nullable=True)

    # ── Timestamps ──────────────────────────────────────────────────────
    detected_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)

    __table_args__ = (Index("ix_regime_snap_user_date", "user_id", "detected_at"),)

    def __repr__(self) -> str:
        return f"<RegimeSnapshot regime={self.regime} user_id={self.user_id} at={self.detected_at}>"
