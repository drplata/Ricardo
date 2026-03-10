"""
Investment Strategy Database Models

Comprehensive database models for storing and managing investment strategies
with full categorization, metrics, and historical performance tracking.
"""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Any


def utc_now():
    """Return current UTC time (timezone-aware). Use instead of datetime.utcnow()."""
    return datetime.now(UTC)


from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Table,
    Text,
)
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.orm import relationship

from src.database.connection import JSONB as JSON
from src.database.connection import Base


class StrategyCategory(StrEnum):
    """Main strategy categories."""

    VALUE = "value"
    GROWTH = "growth"
    MOMENTUM = "momentum"
    INCOME = "income"
    QUALITY = "quality"
    VOLATILITY = "volatility"
    ARBITRAGE = "arbitrage"
    MACRO = "macro"
    QUANTITATIVE = "quantitative"
    EVENT_DRIVEN = "event_driven"
    ALTERNATIVE = "alternative"
    MULTI_FACTOR = "multi_factor"
    SECTOR = "sector"
    THEMATIC = "thematic"
    ESG = "esg"
    CRYPTO = "crypto"


class RiskLevel(StrEnum):
    """Strategy risk levels."""

    VERY_LOW = "very_low"
    LOW = "low"
    MODERATE = "moderate"
    HIGH = "high"
    VERY_HIGH = "very_high"


class TimeHorizon(StrEnum):
    """Investment time horizons."""

    INTRADAY = "intraday"
    SHORT_TERM = "short_term"  # Days to weeks
    MEDIUM_TERM = "medium_term"  # Weeks to months
    LONG_TERM = "long_term"  # Months to years
    MULTI_YEAR = "multi_year"  # Years to decades


class MarketCondition(StrEnum):
    """Market conditions where strategy performs best."""

    BULL = "bull"
    BEAR = "bear"
    SIDEWAYS = "sideways"
    HIGH_VOLATILITY = "high_volatility"
    LOW_VOLATILITY = "low_volatility"
    ALL_CONDITIONS = "all_conditions"


class MarketRegion(StrEnum):
    """Geographic market regions for stock filtering."""

    US = "us"  # United States (NYSE, NASDAQ)
    EUROPE = "europe"  # European markets (LSE, Euronext, XETRA)
    ASIA = "asia"  # Asian markets (TSE, HKEX, SSE)
    EMERGING = "emerging"  # Emerging markets
    GLOBAL = "global"  # All markets combined


# Association table for strategy-factor relationships
strategy_factors = Table(
    "strategy_factors",
    Base.metadata,
    Column(
        "strategy_id",
        Integer,
        ForeignKey("investment_strategies.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("factor_id", Integer, ForeignKey("factors.id", ondelete="CASCADE"), primary_key=True),
    Column("factor_weight", Float, default=1.0),
    Column("factor_direction", String(10), default="long"),  # long, short, neutral
)

# Association table for strategy-asset class relationships
strategy_asset_classes = Table(
    "strategy_asset_classes",
    Base.metadata,
    Column(
        "strategy_id",
        Integer,
        ForeignKey("investment_strategies.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column(
        "asset_class_id",
        Integer,
        ForeignKey("asset_classes.id", ondelete="CASCADE"),
        primary_key=True,
    ),
    Column("allocation_weight", Float, default=1.0),
)


class InvestmentStrategy(Base):
    """
    Core investment strategy model.

    Stores comprehensive strategy definitions including rules,
    parameters, historical performance, and metadata.
    """

    __tablename__ = "investment_strategies"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Basic Information
    name = Column(String(200), unique=True, nullable=False, index=True)
    slug = Column(String(200), unique=True, nullable=False, index=True)
    description = Column(Text)
    detailed_description = Column(Text)

    # Classification
    category = Column(SQLEnum(StrategyCategory), nullable=False, index=True)
    sub_category = Column(String(100))
    risk_level = Column(SQLEnum(RiskLevel), nullable=False, index=True)
    time_horizon = Column(SQLEnum(TimeHorizon), nullable=False)

    # Market Conditions
    best_market_condition = Column(SQLEnum(MarketCondition), default=MarketCondition.ALL_CONDITIONS)
    worst_market_condition = Column(SQLEnum(MarketCondition))

    # Strategy Rules (JSON format for flexibility)
    entry_rules = Column(JSON)  # Conditions to enter position
    exit_rules = Column(JSON)  # Conditions to exit position
    position_sizing_rules = Column(JSON)  # How to size positions
    rebalancing_rules = Column(JSON)  # When and how to rebalance

    # Screening Criteria
    screening_criteria = Column(JSON)  # Stock selection criteria
    universe = Column(String(50), default="sp500")  # Stock universe
    sector_focus = Column(JSON)  # Specific sectors to focus on
    sector_exclusions = Column(JSON)  # Sectors to exclude

    # Configurable Parameters (Phase J.1)
    # Schema: { "param_name": { "type": "range|select|boolean",
    #   "default": val, "min": val, "max": val, "step": val,
    #   "options": [...], "description": "..." } }
    parameters = Column(JSON)  # Tunable strategy parameters

    # Performance Metrics (Historical)
    expected_annual_return = Column(Float)
    expected_volatility = Column(Float)
    expected_sharpe_ratio = Column(Float)
    expected_sortino_ratio = Column(Float)
    expected_max_drawdown = Column(Float)
    win_rate = Column(Float)  # Percentage of winning trades
    profit_factor = Column(Float)  # Gross profit / Gross loss

    # Backtested Performance
    backtest_start_date = Column(DateTime)
    backtest_end_date = Column(DateTime)
    backtest_cagr = Column(Float)
    backtest_sharpe = Column(Float)
    backtest_max_drawdown = Column(Float)
    backtest_total_trades = Column(Integer)

    # Costs & Constraints
    typical_turnover = Column(Float)  # Annual turnover rate
    estimated_transaction_costs = Column(Float)  # Percentage
    minimum_capital = Column(Numeric(16, 2), default=10000)
    maximum_positions = Column(Integer, default=20)
    minimum_positions = Column(Integer, default=5)

    # Technical Requirements
    data_requirements = Column(JSON)  # Required data feeds
    computation_complexity = Column(String(20))  # low, medium, high
    rebalancing_frequency = Column(String(50))  # daily, weekly, monthly, quarterly

    # Suitability
    suitable_for_beginners = Column(Boolean, default=False)
    requires_active_management = Column(Boolean, default=False)
    tax_efficient = Column(Boolean, default=True)

    # Origin / History (§15.5)
    origin_paragraph = Column(Text, nullable=True)

    # Dynamic Performance (calculated from aligned stocks)
    dynamic_expected_return = Column(
        Float
    )  # Calculated from aligned stocks' historical performance
    last_return_calculated_at = Column(DateTime)  # When dynamic return was last calculated

    # Metadata
    author = Column(String(100))
    source = Column(String(200))  # Academic paper, practitioner, etc.
    version = Column(String(20), default="1.0")
    is_active = Column(Boolean, default=True, index=True)
    is_verified = Column(Boolean, default=False)
    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    # Market Region (v8.0 — regional threshold support)
    region = Column(SQLEnum(MarketRegion), default=MarketRegion.US, nullable=False, index=True)

    # Relationships
    factors = relationship("Factor", secondary=strategy_factors, back_populates="strategies")
    asset_classes = relationship(
        "AssetClass", secondary=strategy_asset_classes, back_populates="strategies"
    )
    performance_records = relationship(
        "StrategyPerformance", back_populates="strategy", cascade="all, delete-orphan"
    )
    backtests = relationship(
        "StrategyBacktest", back_populates="strategy", cascade="all, delete-orphan"
    )
    parameter_presets = relationship(
        "StrategyParameterPreset", back_populates="strategy", cascade="all, delete-orphan"
    )
    regional_thresholds = relationship(
        "StrategyRegionalThreshold", back_populates="strategy", cascade="all, delete-orphan"
    )

    # Indexes
    __table_args__ = (
        Index("idx_strategy_category_risk", "category", "risk_level"),
        Index("idx_strategy_active_category", "is_active", "category"),
    )

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return {
            "id": self.id,
            "name": self.name,
            "slug": self.slug,
            "description": self.description,
            "category": self.category.value if self.category else None,
            "sub_category": self.sub_category,
            "risk_level": self.risk_level.value if self.risk_level else None,
            "time_horizon": self.time_horizon.value if self.time_horizon else None,
            "expected_annual_return": self.expected_annual_return,
            "dynamic_expected_return": self.dynamic_expected_return,
            "expected_volatility": self.expected_volatility,
            "expected_sharpe_ratio": self.expected_sharpe_ratio,
            "screening_criteria": self.screening_criteria,
            "parameters": self.parameters,
            "entry_rules": self.entry_rules,
            "exit_rules": self.exit_rules,
        }

    def get_effective_parameters(self, overrides: dict[str, Any] | None = None) -> dict[str, Any]:
        """Return parameter defaults merged with optional overrides.

        For each parameter defined in ``self.parameters``, this extracts the
        ``default`` value and then overlays any matching keys from *overrides*.
        Validation is intentionally relaxed here — the caller (e.g. backtest
        endpoint) may choose to clamp or reject out-of-range values.
        """
        params = self.parameters or {}
        defaults = {k: v.get("default") for k, v in params.items() if isinstance(v, dict)}
        if overrides:
            for k, v in overrides.items():
                if k in defaults:
                    defaults[k] = v
        return defaults


class StrategyRegionalThreshold(Base):
    """
    Per-region screening threshold overrides for a strategy.

    When present, these override the strategy's base ``screening_criteria``
    for the given region.  ``None`` fields inherit from the strategy default.
    """

    __tablename__ = "strategy_regional_thresholds"

    id = Column(Integer, primary_key=True, autoincrement=True)
    strategy_id = Column(
        Integer,
        ForeignKey("investment_strategies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    region = Column(SQLEnum(MarketRegion), nullable=False)

    # Screening threshold overrides (nullable = inherit strategy default)
    pe_ratio_max = Column(Float, nullable=True)
    pe_ratio_min = Column(Float, nullable=True)
    pb_ratio_max = Column(Float, nullable=True)
    pb_ratio_min = Column(Float, nullable=True)
    dividend_yield_min = Column(Float, nullable=True)
    roe_min = Column(Float, nullable=True)
    debt_equity_max = Column(Float, nullable=True)
    current_ratio_min = Column(Float, nullable=True)
    market_cap_min = Column(Numeric(16, 2), nullable=True)
    revenue_growth_min = Column(Float, nullable=True)
    operating_margin_min = Column(Float, nullable=True)
    extra_criteria = Column(JSON, nullable=True)

    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    # Relationships
    strategy = relationship("InvestmentStrategy", back_populates="regional_thresholds")

    __table_args__ = (
        Index("idx_regional_threshold_strategy_region", "strategy_id", "region", unique=True),
    )

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary, omitting None fields."""
        result: dict[str, Any] = {
            "id": self.id,
            "strategy_id": self.strategy_id,
            "region": self.region.value if self.region else None,
        }
        for col in (
            "pe_ratio_max",
            "pe_ratio_min",
            "pb_ratio_max",
            "pb_ratio_min",
            "dividend_yield_min",
            "roe_min",
            "debt_equity_max",
            "current_ratio_min",
            "market_cap_min",
            "revenue_growth_min",
            "operating_margin_min",
        ):
            val = getattr(self, col, None)
            if val is not None:
                result[col] = val
        if self.extra_criteria:
            result["extra_criteria"] = self.extra_criteria
        return result


class Factor(Base):
    """
    Investment factors (Fama-French, momentum, quality, etc.).
    """

    __tablename__ = "factors"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), unique=True, nullable=False)
    code = Column(String(20), unique=True, nullable=False)  # MKT, SMB, HML, etc.
    description = Column(Text)
    category = Column(String(50))  # risk, style, macro

    # Factor characteristics
    long_description = Column(Text)
    academic_source = Column(String(200))
    typical_premium = Column(Float)  # Historical average premium
    typical_volatility = Column(Float)

    # Calculation method
    calculation_method = Column(Text)
    data_requirements = Column(JSON)

    is_active = Column(Boolean, default=True)
    created_at = Column(DateTime, default=utc_now)

    # Relationships
    strategies = relationship(
        "InvestmentStrategy", secondary=strategy_factors, back_populates="factors"
    )


class AssetClass(Base):
    """
    Asset class definitions.
    """

    __tablename__ = "asset_classes"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), unique=True, nullable=False)
    code = Column(String(20), unique=True, nullable=False)
    description = Column(Text)
    parent_class = Column(String(50))  # For hierarchical classification

    # Characteristics
    typical_return = Column(Float)
    typical_volatility = Column(Float)
    liquidity_level = Column(String(20))  # high, medium, low

    is_active = Column(Boolean, default=True)

    # Relationships
    strategies = relationship(
        "InvestmentStrategy", secondary=strategy_asset_classes, back_populates="asset_classes"
    )


class StrategyPerformance(Base):
    """
    Track actual strategy performance over time.
    """

    __tablename__ = "strategy_performance"

    id = Column(Integer, primary_key=True, autoincrement=True)
    strategy_id = Column(
        Integer, ForeignKey("investment_strategies.id", ondelete="CASCADE"), nullable=False
    )

    # Time period
    period_start = Column(DateTime, nullable=False)
    period_end = Column(DateTime, nullable=False)
    period_type = Column(String(20))  # daily, weekly, monthly, quarterly, yearly

    # Performance metrics
    return_pct = Column(Float)
    benchmark_return_pct = Column(Float)
    alpha = Column(Float)
    beta = Column(Float)
    sharpe_ratio = Column(Float)
    sortino_ratio = Column(Float)
    max_drawdown = Column(Float)
    volatility = Column(Float)

    # Trade statistics
    num_trades = Column(Integer)
    win_rate = Column(Float)
    avg_win = Column(Float)
    avg_loss = Column(Float)

    created_at = Column(DateTime, default=utc_now)

    # Relationships
    strategy = relationship("InvestmentStrategy", back_populates="performance_records")

    __table_args__ = (Index("idx_perf_strategy_period", "strategy_id", "period_start"),)


class StrategyBacktest(Base):
    """
    Store backtest results for strategies.
    """

    __tablename__ = "strategy_backtests"

    id = Column(Integer, primary_key=True, autoincrement=True)
    strategy_id = Column(
        Integer, ForeignKey("investment_strategies.id", ondelete="CASCADE"), nullable=False
    )

    # Backtest parameters
    start_date = Column(DateTime, nullable=False)
    end_date = Column(DateTime, nullable=False)
    initial_capital = Column(Numeric(16, 2), default=100000)
    benchmark = Column(String(20), default="SPY")

    # Results
    final_value = Column(Numeric(16, 2))
    total_return = Column(Float)
    cagr = Column(Float)
    sharpe_ratio = Column(Float)
    sortino_ratio = Column(Float)
    calmar_ratio = Column(Float)
    max_drawdown = Column(Float)
    max_drawdown_duration = Column(Integer)  # Days

    # Trade statistics
    total_trades = Column(Integer)
    winning_trades = Column(Integer)
    losing_trades = Column(Integer)
    win_rate = Column(Float)
    profit_factor = Column(Float)
    avg_trade_return = Column(Float)
    avg_win = Column(Float)
    avg_loss = Column(Float)

    # Risk metrics
    var_95 = Column(Float)
    cvar_95 = Column(Float)
    beta = Column(Float)
    alpha = Column(Float)

    # Detailed results (JSON)
    equity_curve = Column(JSON)  # List of (date, value) tuples
    monthly_returns = Column(JSON)  # Monthly return series
    drawdown_series = Column(JSON)  # Drawdown over time
    trade_log = Column(JSON)  # Individual trade records

    created_at = Column(DateTime, default=utc_now)

    # Relationships
    strategy = relationship("InvestmentStrategy", back_populates="backtests")


class StrategyParameterPreset(Base):
    """
    Named parameter presets for strategies (e.g. "Aggressive", "Conservative").

    Each preset stores a complete set of parameter overrides that users can
    pick from, instead of tuning individual sliders. Strategies can have
    one default preset (is_default=True) and multiple user- or admin-defined
    alternatives.
    """

    __tablename__ = "strategy_parameter_presets"

    id = Column(Integer, primary_key=True, autoincrement=True)
    strategy_id = Column(
        Integer,
        ForeignKey("investment_strategies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    name = Column(String(100), nullable=False)  # e.g. "Conservative", "Aggressive"
    description = Column(Text)
    parameter_values = Column(JSON, nullable=False)  # Full override dict
    is_default = Column(Boolean, default=False, nullable=False)

    # Optional: who created the preset (NULL = system/seed)
    created_by_user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    # Relationships
    strategy = relationship("InvestmentStrategy", back_populates="parameter_presets")

    __table_args__ = (Index("idx_preset_strategy_default", "strategy_id", "is_default"),)

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "strategy_id": self.strategy_id,
            "name": self.name,
            "description": self.description,
            "parameter_values": self.parameter_values,
            "is_default": self.is_default,
            "created_by_user_id": self.created_by_user_id,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class UserStrategyPreference(Base):
    """
    Store user preferences for strategy matching.
    """

    __tablename__ = "user_strategy_preferences"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False)

    # Investment profile
    risk_tolerance = Column(Integer)  # 1-10
    investment_horizon = Column(SQLEnum(TimeHorizon))
    investment_goal = Column(String(100))  # growth, income, preservation, etc.

    # Preferences
    preferred_categories = Column(JSON)  # List of StrategyCategory
    excluded_categories = Column(JSON)
    preferred_sectors = Column(JSON)
    excluded_sectors = Column(JSON)

    # Constraints
    min_diversification = Column(Integer)  # Minimum number of holdings
    max_single_position = Column(Float)  # Maximum single position size
    tax_sensitivity = Column(String(20))  # low, medium, high
    esg_preference = Column(Boolean, default=False)

    # Capital
    available_capital = Column(Numeric(16, 2))

    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)


class StrategySignal(Base):
    """
    Store real-time strategy signals.
    """

    __tablename__ = "strategy_signals"

    id = Column(Integer, primary_key=True, autoincrement=True)
    strategy_id = Column(
        Integer, ForeignKey("investment_strategies.id", ondelete="CASCADE"), nullable=False
    )

    signal_date = Column(DateTime, nullable=False, index=True)
    ticker = Column(String(10), nullable=False, index=True)
    signal_type = Column(String(20))  # buy, sell, hold, close
    signal_strength = Column(Float)  # -1 to 1

    # Entry details
    suggested_entry_price = Column(Numeric(14, 4))
    suggested_stop_loss = Column(Numeric(14, 4))
    suggested_take_profit = Column(Numeric(14, 4))
    position_size_pct = Column(Float)

    # Reasoning
    signal_reasons = Column(JSON)  # List of reasons for signal
    confidence = Column(Float)  # 0-100

    # Status
    is_active = Column(Boolean, default=True)
    expiry_date = Column(DateTime)

    created_at = Column(DateTime, default=utc_now)

    __table_args__ = (
        Index("idx_signal_strategy_date", "strategy_id", "signal_date"),
        Index("idx_signal_ticker_active", "ticker", "is_active"),
    )


# =============================================================================
# USER STRATEGY SUBSCRIPTIONS (§15.1 / Issue 5)
# =============================================================================


class UserStrategySubscription(Base):
    """Tracks which strategies a user has subscribed to."""

    __tablename__ = "user_strategy_subscriptions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    strategy_id = Column(
        Integer,
        ForeignKey("investment_strategies.id", ondelete="CASCADE"),
        nullable=False,
    )
    capital_allocation = Column(Numeric(16, 2), nullable=True)
    subscribed_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    is_active = Column(Boolean, default=True, nullable=False)
    notes = Column(Text, nullable=True)

    # Relationships
    strategy = relationship("InvestmentStrategy")

    __table_args__ = (
        Index("idx_user_strategy_sub_user", "user_id"),
        Index("idx_user_strategy_sub_strategy", "strategy_id"),
    )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "user_id": self.user_id,
            "strategy_id": self.strategy_id,
            "strategy_name": self.strategy.name if self.strategy else None,
            "strategy_slug": self.strategy.slug if self.strategy else None,
            "capital_allocation": float(self.capital_allocation)
            if self.capital_allocation is not None
            else None,
            "subscribed_at": self.subscribed_at.isoformat() if self.subscribed_at else None,
            "is_active": self.is_active,
        }


# =============================================================================
# STRATEGY RESOURCE LINKS (§15.5 / Issue 12)
# =============================================================================


class StrategyResourceLink(Base):
    """External resource links for a strategy (articles, videos, papers)."""

    __tablename__ = "strategy_resource_links"

    id = Column(Integer, primary_key=True, autoincrement=True)
    strategy_id = Column(
        Integer,
        ForeignKey("investment_strategies.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    title = Column(String(200), nullable=False)
    url = Column(String(500), nullable=False)
    description = Column(Text, nullable=True)
    link_type = Column(String(50), default="article", nullable=False)
    display_order = Column(Integer, default=0, nullable=False)
    created_at = Column(DateTime, default=utc_now, nullable=False)

    # Relationship
    strategy = relationship("InvestmentStrategy")
