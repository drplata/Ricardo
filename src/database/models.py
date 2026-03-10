"""
Database Models for Robo-Advisor

Defines SQLAlchemy ORM models for:
- Users (with full authentication support)
- Portfolios
- Investments/Holdings
- Analysis Results
- Watchlists

Note: All datetime defaults use timezone-aware UTC (Python 3.12+ compatible).
"""

import enum
import re
from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    Column,
    Date,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.orm import relationship, validates

from .connection import JSONB as JSON
from .connection import Base


def utc_now():
    """Return current UTC time (timezone-aware). Use instead of datetime.utcnow()."""
    return datetime.now(UTC)


class RiskTolerance(enum.Enum):
    """User risk tolerance levels."""

    CONSERVATIVE = "conservative"
    MODERATE = "moderate"
    AGGRESSIVE = "aggressive"


class Jurisdiction(enum.Enum):
    """
    Tax/regulatory jurisdictions.
    Determines which features and regulations apply to users.
    """

    US = "us"  # United States - SEC, wash sale rules, PDT
    UK = "uk"  # United Kingdom - FCA, ISA allowances, bed & breakfast
    EU = "eu"  # European Union - MiFID II, no PDT
    CA = "ca"  # Canada - IIROC, TFSA/RRSP
    AU = "au"  # Australia - ASIC, franking credits
    CH = "ch"  # Switzerland - FINMA
    SG = "sg"  # Singapore - MAS
    HK = "hk"  # Hong Kong - SFC
    OTHER = "other"  # Other jurisdictions


class InvestmentGoalType(enum.Enum):
    """User investment goal types for planning."""

    WEALTH_BUILDING = "wealth_building"
    RETIREMENT = "retirement"
    FIRE = "fire"  # Financial Independence, Retire Early
    INCOME = "income"  # Dividend/income focused
    EDUCATION = "education"  # Education savings (529, etc.)
    HOME_PURCHASE = "home_purchase"
    EMERGENCY_FUND = "emergency_fund"
    CUSTOM = "custom"


class DividendPreference(enum.Enum):
    """How to handle dividends."""

    REINVEST = "reinvest"  # DRIP - Dividend Reinvestment Plan
    CASH = "cash"  # Cash payout
    HYBRID = "hybrid"  # User-defined threshold


class AnalysisType(enum.Enum):
    """Types of analysis performed."""

    FUNDAMENTAL = "fundamental"
    TECHNICAL = "technical"
    SENTIMENT = "sentiment"
    FULL = "full"


class User(Base):
    """
    User account model with full authentication support.

    Security features:
    - Argon2id password hashing
    - TOTP-based 2FA
    - Role-based access control
    - Account lockout protection
    - Audit trail support
    """

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, autoincrement=True)
    username = Column(String(50), unique=True, nullable=False, index=True)
    email = Column(String(100), unique=True, nullable=False, index=True)

    # Authentication
    password_hash = Column(String(255), nullable=False)  # Argon2id hash
    password_changed_at = Column(DateTime(timezone=True), nullable=True)

    # Role-based access control
    role = Column(String(50), default="user", nullable=False, index=True)
    # Roles: guest, user, premium_user, analyst, admin, super_admin

    # Account status
    is_active = Column(Boolean, default=True, nullable=False)
    is_verified = Column(Boolean, default=False, nullable=False)  # Email verified

    # Email verification
    email_verified = Column(Boolean, default=False)
    email_verification_token = Column(String(64), nullable=True)  # SHA-256 hash of token (DP-005)
    email_verification_sent_at = Column(DateTime(timezone=True), nullable=True)

    # Two-Factor Authentication (TOTP)
    # NOTE: Secrets are encrypted at application level via src.utils.crypto (DP-004).
    # Columns are VARCHAR(256) to accommodate Fernet-encrypted payloads.
    totp_enabled = Column(Boolean, default=False)
    totp_secret = Column(String(256), nullable=True)  # Fernet-encrypted Base32 secret
    totp_secret_pending = Column(String(256), nullable=True)  # Encrypted during setup
    totp_backup_codes = Column(JSON, nullable=True)  # One-time backup codes
    totp_enabled_at = Column(DateTime(timezone=True), nullable=True)

    # Security tracking
    failed_login_attempts = Column(Integer, default=0)
    locked_until = Column(DateTime(timezone=True), nullable=True)
    last_login = Column(DateTime(timezone=True), nullable=True)
    last_login_ip = Column(String(45), nullable=True)  # IPv6 compatible

    # Password reset
    password_reset_token = Column(String(64), nullable=True)  # SHA-256 hash of token (DP-005)
    password_reset_expires = Column(DateTime(timezone=True), nullable=True)

    # User preferences
    risk_tolerance = Column(SQLEnum(RiskTolerance), default=RiskTolerance.MODERATE)
    default_capital = Column(Numeric(14, 4), default=10000.0)

    # Risk questionnaire (computed from 5-question assessment, range 5-21)
    risk_score = Column(Integer, nullable=True)
    risk_profile_completed_at = Column(DateTime(timezone=True), nullable=True)

    # Profile
    first_name = Column(String(50), nullable=True)
    last_name = Column(String(50), nullable=True)
    phone = Column(String(20), nullable=True)
    timezone = Column(String(50), default="UTC")

    # Jurisdiction & Compliance (v5.0)
    country_code = Column(
        String(2), nullable=True, index=True
    )  # ISO 3166-1 alpha-2 (e.g., "US", "GB")
    jurisdiction = Column(SQLEnum(Jurisdiction), default=Jurisdiction.US, index=True)
    tax_residency = Column(String(2), nullable=True)  # May differ from country_code
    accepted_terms_version = Column(String(20), nullable=True)  # e.g., "2026.02.01"
    accepted_terms_at = Column(DateTime(timezone=True), nullable=True)
    kyc_status = Column(String(20), default="pending")  # pending, verified, rejected
    kyc_verified_at = Column(DateTime(timezone=True), nullable=True)

    # Investment Preferences (v5.0 Enhanced)
    investment_goal = Column(
        SQLEnum(InvestmentGoalType), default=InvestmentGoalType.WEALTH_BUILDING
    )
    target_retirement_date = Column(Date, nullable=True)  # For retirement/FIRE goals
    esg_preference = Column(Boolean, default=False)  # ESG/Sustainability filter
    esg_excluded_sectors = Column(JSON, nullable=True)  # ["oil_gas", "weapons", "tobacco", ...]
    dividend_preference = Column(SQLEnum(DividendPreference), default=DividendPreference.REINVEST)

    # Trading Mode (v5.0)
    trading_mode = Column(String(10), default="paper")  # 'paper' or 'live'
    trading_mode_confirmed_at = Column(
        DateTime(timezone=True), nullable=True
    )  # When user last confirmed live mode

    # Stripe integration (for payments)
    stripe_customer_id = Column(String(255), unique=True, nullable=True, index=True)

    # Dashboard Preferences (v8.0 — widget grid layout & panel config)
    dashboard_layout = Column(JSON, nullable=True)

    # Timestamps
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    # Relationships
    portfolios = relationship(
        "UserPortfolio", back_populates="user", cascade="all, delete-orphan", lazy="selectin"
    )
    watchlists = relationship("Watchlist", back_populates="user", cascade="all, delete-orphan")
    # Analysis results retained for audit trail — no cascade delete.
    analysis_history = relationship("AnalysisResult", back_populates="user", passive_deletes=True)

    # Billing relationships — NO cascade delete.
    # Financial records must be retained for compliance (PCI-DSS, tax, GDPR
    # lawful-retention).  Use soft-delete on User instead of hard-delete.
    subscription = relationship(
        "Subscription",
        back_populates="user",
        uselist=False,
        passive_deletes=True,
    )
    compute_credits = relationship(
        "ComputeCredit",
        back_populates="user",
        uselist=False,
        passive_deletes=True,
    )
    payments = relationship("Payment", back_populates="user", passive_deletes=True)
    credit_purchases = relationship("CreditPurchase", back_populates="user", passive_deletes=True)
    credit_transactions = relationship(
        "CreditTransaction", back_populates="user", passive_deletes=True
    )
    discount_applications = relationship(
        "DiscountApplication", back_populates="user", passive_deletes=True
    )

    __table_args__ = (
        Index("ix_user_role", "role"),
        Index("ix_user_active_verified", "is_active", "is_verified"),
    )

    @validates("email")
    def validate_email(self, key, value):
        if value and not re.match(r"^[^@\s]+@[^@\s]+\.[^@\s]+$", value):
            raise ValueError(f"Invalid email format: {value}")
        return value.lower() if value else value

    @validates("username")
    def validate_username(self, key, value):
        if value and len(value) < 3:
            raise ValueError("Username must be at least 3 characters")
        return value

    def __repr__(self):
        return f"<User(id={self.id}, username='{self.username}', role='{self.role}')>"

    @property
    def is_admin(self) -> bool:
        """Check if user has admin privileges."""
        return self.role in ("admin", "super_admin")

    @property
    def is_super_admin(self) -> bool:
        """Check if user is super admin."""
        return self.role == "super_admin"

    @property
    def display_name(self) -> str:
        """Get display name (full name or username)."""
        if self.first_name and self.last_name:
            return f"{self.first_name} {self.last_name}"
        elif self.first_name:
            return self.first_name
        return self.username

    @property
    def is_locked(self) -> bool:
        """Check if account is locked."""
        if self.locked_until:
            return utc_now() < self.locked_until
        return False

    def can_login(self) -> tuple[bool, str]:
        """Check if user can log in and return reason if not."""
        if not self.is_active:
            return False, "Account is disabled"
        if self.is_locked:
            return False, "Account is temporarily locked"
        if not self.email_verified:
            return False, "Email not verified"
        return True, ""


class PortfolioType(enum.Enum):
    """Distinguishes how a portfolio was created and how it behaves."""

    STANDARD = "standard"  # Path 1/3: strategy-driven or custom strategy
    DEFAULT = "default"  # Path 4: auto-created "All Positions" bucket
    BUNDLED = "bundled"  # Path 4: user bundled positions from default
    RL_MANAGED = "rl_managed"  # Path 2: managed by an RL model


class UserPortfolio(Base):
    """User portfolio model."""

    __tablename__ = "user_portfolios"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    portfolio_name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)

    # Portfolio capital and performance
    capital = Column(Numeric(precision=15, scale=2), nullable=True)  # Initial capital
    current_value = Column(Numeric(precision=15, scale=2), nullable=True)  # Current portfolio value
    total_return = Column(Numeric(precision=15, scale=2), default=0)  # Total return amount
    positions = Column(JSON, nullable=True)  # LEGACY — being migrated to investments table

    # Portfolio settings
    target_allocation = Column(JSON, nullable=True)  # {"AAPL": 0.2, "MSFT": 0.3, ...}
    risk_tolerance = Column(SQLEnum(RiskTolerance), nullable=True)
    rebalance_threshold = Column(Float, default=0.05)  # 5% drift threshold

    # ── Portfolio classification (Phase 0) ───────────────────────────────────

    # Whether this is the user's implicit "All Positions" portfolio (max 1 per user)
    is_default = Column(Boolean, default=False, nullable=False, server_default="false")

    # How this portfolio was created — determines behaviour and UI presentation
    portfolio_type = Column(
        SQLEnum(
            PortfolioType,
            name="portfoliotype",
            create_constraint=False,
            values_callable=lambda e: [v.value for v in e],
        ),
        nullable=False,
        default=PortfolioType.STANDARD,
        server_default="standard",
    )

    # ── End classification fields ────────────────────────────────────────────

    # Status
    is_active = Column(Boolean, default=True)

    # Timestamps
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    # Relationships
    user = relationship("User", back_populates="portfolios")
    investments = relationship(
        "Investment", back_populates="portfolio", cascade="all, delete-orphan", lazy="selectin"
    )

    __table_args__ = (
        UniqueConstraint("user_id", "portfolio_name", name="uq_user_portfolio_name"),
        Index("ix_portfolio_user_active", "user_id", "is_active"),
    )

    # Alias for API compatibility
    @property
    def name(self):
        return self.portfolio_name

    @name.setter
    def name(self, value):
        self.portfolio_name = value

    def __repr__(self):
        return f"<UserPortfolio(id={self.id}, name='{self.portfolio_name}')>"

    @property
    def total_value(self) -> float:
        """Calculate total portfolio value."""
        return sum(inv.current_value for inv in self.investments if inv.current_value)

    @property
    def total_cost(self) -> float:
        """Calculate total cost basis."""
        return sum(inv.quantity * inv.purchase_price for inv in self.investments)


class PositionSource(enum.Enum):
    """How this position was created — tracks which of the 4 portfolio paths originated it."""

    MANUAL = "manual"  # Path 4: user bought directly
    STRATEGY = "strategy"  # Path 1: strategy-driven allocation
    RL_MODEL = "rl_model"  # Path 2: RL optimizer placed this
    CUSTOM = "custom"  # Path 3: user-defined strategy
    BROKER_SYNC = "broker_sync"  # Synced from live broker (SnapTrade)


class Investment(Base):
    """
    Unified position model — the single source of truth for all portfolio holdings.

    Replaces the legacy JSON blob in UserPortfolio.positions with a proper relational
    table. Each row represents one position (long or short) in a portfolio. Positions
    are agnostic of paper vs live trading — the `is_paper` flag tracks execution venue
    while keeping the data model unified.

    Supports all 4 portfolio creation paths:
      - Path 1 (Strategy-Driven): source='strategy', strategy_id set
      - Path 2 (RL-Optimized): source='rl_model', rl_model_id set
      - Path 3 (Custom Strategy): source='custom', strategy_id set
      - Path 4 (Manual): source='manual'
    """

    __tablename__ = "investments"

    id = Column(Integer, primary_key=True, autoincrement=True)
    portfolio_id = Column(
        Integer, ForeignKey("user_portfolios.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Stock info
    ticker = Column(String(10), nullable=False, index=True)
    company_name = Column(String(200), nullable=True)

    # Position details
    quantity = Column(Numeric(18, 8), nullable=False)  # DB-001: precise fractional shares
    purchase_price = Column(Numeric(12, 2), nullable=False)  # DB-001: USD amount
    purchase_date = Column(Date, nullable=False)

    # Current state (updated periodically)
    current_price = Column(Numeric(12, 2), nullable=True)  # DB-001: USD amount
    current_value = Column(Numeric(14, 2), nullable=True)  # DB-001: USD amount
    last_updated = Column(DateTime(timezone=True), nullable=True)

    # ── Unified position fields (Phase 0) ────────────────────────────────────

    # Source tracking — which portfolio creation path originated this position
    source = Column(
        SQLEnum(
            PositionSource,
            name="positionsource",
            create_constraint=False,
            values_callable=lambda e: [v.value for v in e],
        ),
        nullable=False,
        default=PositionSource.MANUAL,
        server_default="manual",
    )

    # Position direction
    side = Column(String(5), nullable=False, default="long", server_default="long")

    # Cost averaging
    avg_cost = Column(Numeric(14, 4), nullable=True)  # Weighted average cost per share
    cost_basis = Column(Numeric(14, 2), nullable=True)  # Total cost = quantity * avg_cost

    # P&L tracking
    realized_pnl = Column(Numeric(14, 2), nullable=True)  # Closed portion P&L
    unrealized_pnl = Column(Numeric(14, 2), nullable=True)  # Open portion P&L (cached)

    # Portfolio weight tracking (for rebalancing)
    weight = Column(Float, nullable=True)  # Current % of portfolio value
    target_weight = Column(Float, nullable=True)  # Target % from strategy allocation

    # Strategy linkage (Path 1 & 3 — signal-aware rebalancing)
    strategy_id = Column(
        Integer,
        ForeignKey("investment_strategies.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    # RL model linkage (Path 2 — RL-optimized)
    rl_model_id = Column(String(100), nullable=True)

    # Broker linkage (live positions synced from SnapTrade)
    broker_connection_id = Column(
        Integer,
        ForeignKey("broker_connections.id", ondelete="SET NULL"),
        nullable=True,
    )
    broker_position_id = Column(String(255), nullable=True)  # External position ID

    # Paper vs live — agnostic tracking
    is_paper = Column(Boolean, default=True, nullable=False, server_default="true")

    # ── End unified position fields ──────────────────────────────────────────

    # Notes
    notes = Column(Text, nullable=True)

    # Soft delete (DB-009)
    is_deleted = Column(Boolean, default=False, index=True)
    deleted_at = Column(DateTime(timezone=True), nullable=True)

    # Timestamps
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    # Relationships
    portfolio = relationship("UserPortfolio", back_populates="investments")
    strategy = relationship("InvestmentStrategy", foreign_keys=[strategy_id], lazy="selectin")

    __table_args__ = (
        Index("ix_investment_portfolio_ticker", "portfolio_id", "ticker"),
        Index("ix_investment_user_active", "portfolio_id", "is_deleted"),
        Index("ix_investment_source", "portfolio_id", "source"),
    )

    @validates("ticker")
    def validate_ticker(self, key, value):
        if value:
            return value.upper().strip()
        return value

    @validates("quantity")
    def validate_quantity(self, key, value):
        if value is not None and value < 0:
            raise ValueError("Investment quantity cannot be negative")
        return value

    @validates("side")
    def validate_side(self, key, value):
        if value and value not in ("long", "short"):
            raise ValueError("Position side must be 'long' or 'short'")
        return value

    def __repr__(self):
        return f"<Investment(ticker='{self.ticker}', qty={self.quantity})>"

    @property
    def gain_loss(self) -> float | None:
        """Calculate unrealized gain/loss."""
        if self.current_price:
            return (self.current_price - self.purchase_price) * self.quantity
        return None

    @property
    def gain_loss_percent(self) -> float | None:
        """Calculate unrealized gain/loss percentage."""
        if self.current_price and self.purchase_price > 0:
            return (self.current_price - self.purchase_price) / self.purchase_price
        return None


class Watchlist(Base):
    """User watchlist model."""

    __tablename__ = "watchlists"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )

    name = Column(String(100), nullable=False)
    description = Column(Text, nullable=True)

    # Timestamps
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    # Relationships
    user = relationship("User", back_populates="watchlists")
    stocks = relationship(
        "WatchlistStock", back_populates="watchlist", cascade="all, delete-orphan"
    )

    def __repr__(self):
        return f"<Watchlist(id={self.id}, name='{self.name}')>"


class WatchlistStock(Base):
    """Stock in a watchlist."""

    __tablename__ = "watchlist_stocks"

    id = Column(Integer, primary_key=True, autoincrement=True)
    watchlist_id = Column(
        Integer, ForeignKey("watchlists.id", ondelete="CASCADE"), nullable=False, index=True
    )

    ticker = Column(String(10), nullable=False, index=True)
    company_name = Column(String(200), nullable=True)

    # Alert settings
    target_price_high = Column(Numeric(12, 2), nullable=True)  # DB-001: USD amount
    target_price_low = Column(Numeric(12, 2), nullable=True)  # DB-001: USD amount
    notes = Column(Text, nullable=True)

    # Timestamps
    added_at = Column(DateTime(timezone=True), default=utc_now)

    # Relationships
    watchlist = relationship("Watchlist", back_populates="stocks")

    __table_args__ = (UniqueConstraint("watchlist_id", "ticker", name="uq_watchlist_ticker"),)


class AnalysisResult(Base):
    """Stored analysis results."""

    __tablename__ = "analysis_results"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)

    # Analysis metadata
    ticker = Column(String(10), nullable=False, index=True)
    analysis_type = Column(SQLEnum(AnalysisType), nullable=False, index=True)

    # Full analysis result (JSON)
    result_data = Column(JSON, nullable=False)

    # Summary fields for quick queries
    verdict = Column(String(20), nullable=True)  # BUY, SELL, HOLD
    confidence = Column(Float, nullable=True)
    target_price = Column(Numeric(14, 4), nullable=True)
    current_price = Column(Numeric(14, 4), nullable=True)

    # Timestamps
    analyzed_at = Column(DateTime(timezone=True), default=utc_now, index=True)

    # Relationships
    user = relationship("User", back_populates="analysis_history")

    __table_args__ = (
        Index("ix_analysis_ticker_date", "ticker", "analyzed_at"),
        Index(
            "ix_analysis_user_ticker_date", "user_id", "ticker", "analyzed_at"
        ),  # Composite for user queries
        Index("ix_analysis_verdict_confidence", "verdict", "confidence"),  # For filtering by signal
    )

    def __repr__(self):
        return f"<AnalysisResult(ticker='{self.ticker}', verdict='{self.verdict}')>"


class StockData(Base):
    """Cached stock data for quick access."""

    __tablename__ = "stock_data"

    id = Column(Integer, primary_key=True, autoincrement=True)
    ticker = Column(String(10), nullable=False, unique=True, index=True)

    # Company info
    company_name = Column(String(200), nullable=True)
    sector = Column(String(100), nullable=True)
    industry = Column(String(100), nullable=True)

    # Current data
    current_price = Column(Numeric(14, 4), nullable=True)
    market_cap = Column(Numeric(18, 2), nullable=True)
    pe_ratio = Column(Float, nullable=True)
    dividend_yield = Column(Float, nullable=True)

    # Fundamentals snapshot (JSON)
    fundamentals = Column(JSON, nullable=True)

    # Last update
    last_updated = Column(DateTime(timezone=True), default=utc_now)

    def __repr__(self):
        return f"<StockData(ticker='{self.ticker}')>"


class SystemConfig(Base):
    """System configuration storage."""

    __tablename__ = "system_config"

    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String(100), unique=True, nullable=False)
    value = Column(Text, nullable=True)
    description = Column(Text, nullable=True)

    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    def __repr__(self):
        return f"<SystemConfig(key='{self.key}')>"


class AlignmentStrength(enum.Enum):
    """How well a stock aligns with a strategy."""

    STRONG = "strong"  # 80-100% match
    MODERATE = "moderate"  # 60-79% match
    LOOSE = "loose"  # 40-59% match
    WEAK = "weak"  # Below 40%


class StockValuation(Base):
    """
    Detailed stock valuation (fundamental, technical, sentiment).

    Created when user requests full analysis on a ticker.
    Updates the linked high-level alignment when saved.
    """

    __tablename__ = "stock_valuations"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Stock identification
    ticker = Column(String(10), nullable=False, index=True)
    company_name = Column(String(200))
    sector = Column(String(100))
    industry = Column(String(100))

    # === FUNDAMENTAL ANALYSIS ===
    # Valuation models
    dcf_value = Column(Numeric(14, 4))
    ddm_value = Column(Numeric(14, 4))
    comparable_value = Column(Numeric(14, 4))
    residual_income_value = Column(Numeric(14, 4))

    # Composite valuation
    intrinsic_value = Column(Numeric(14, 4))
    current_price = Column(Numeric(14, 4))
    upside_potential = Column(Float)

    # Key ratios
    pe_ratio = Column(Float)
    pb_ratio = Column(Float)
    ps_ratio = Column(Float)
    peg_ratio = Column(Float)
    ev_ebitda = Column(Float)

    # Profitability
    roe = Column(Float)
    roa = Column(Float)
    roic = Column(Float)
    gross_margin = Column(Float)
    operating_margin = Column(Float)
    net_margin = Column(Float)

    # Growth metrics
    revenue_growth = Column(Float)
    earnings_growth = Column(Float)
    fcf_growth = Column(Float)

    # Financial health
    current_ratio = Column(Float)
    quick_ratio = Column(Float)
    debt_to_equity = Column(Float)
    interest_coverage = Column(Float)

    # Dividends
    dividend_yield = Column(Float)
    payout_ratio = Column(Float)
    dividend_growth_5yr = Column(Float)

    fundamental_score = Column(Float)
    fundamental_verdict = Column(String(20))
    fundamental_confidence = Column(Float)
    fundamental_data = Column(JSON)

    # === TECHNICAL ANALYSIS ===
    sma_20 = Column(Numeric(14, 4))
    sma_50 = Column(Numeric(14, 4))
    sma_200 = Column(Numeric(14, 4))
    ema_12 = Column(Numeric(14, 4))
    ema_26 = Column(Numeric(14, 4))

    rsi_14 = Column(Float)
    macd = Column(Float)
    macd_signal = Column(Float)
    macd_histogram = Column(Float)
    stochastic_k = Column(Float)
    stochastic_d = Column(Float)

    bollinger_upper = Column(Numeric(14, 4))
    bollinger_lower = Column(Numeric(14, 4))
    atr_14 = Column(Numeric(14, 4))

    volume_sma_20 = Column(Float)
    obv = Column(Float)

    support_level = Column(Numeric(14, 4))
    resistance_level = Column(Numeric(14, 4))

    technical_signal = Column(String(20))
    technical_score = Column(Float)
    technical_confidence = Column(Float)
    technical_data = Column(JSON)

    # === SENTIMENT ANALYSIS ===
    news_sentiment = Column(Float)
    social_sentiment = Column(Float)
    analyst_sentiment = Column(Float)

    positive_mentions = Column(Integer)
    negative_mentions = Column(Integer)
    neutral_mentions = Column(Integer)

    recent_headlines = Column(JSON)
    news_volume = Column(Integer)

    analyst_buy = Column(Integer)
    analyst_hold = Column(Integer)
    analyst_sell = Column(Integer)
    price_target_mean = Column(Numeric(14, 4))
    price_target_high = Column(Numeric(14, 4))
    price_target_low = Column(Numeric(14, 4))

    sentiment_score = Column(Float)
    sentiment_verdict = Column(String(20))
    sentiment_data = Column(JSON)

    panic_detected = Column(Boolean, default=False)
    fear_greed_index = Column(Float)

    # === COMPOSITE ANALYSIS ===
    overall_score = Column(Float)
    overall_verdict = Column(String(20))
    overall_confidence = Column(Float)

    action = Column(String(20))
    target_price = Column(Numeric(14, 4))
    stop_loss_price = Column(Numeric(14, 4))

    # Risk assessment
    volatility = Column(Float)
    beta = Column(Float)
    var_95 = Column(Float)
    max_drawdown = Column(Float)

    # Analysis metadata
    analyzed_at = Column(DateTime(timezone=True), default=utc_now, index=True)
    analyzed_by_user_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )  # DB-006
    analysis_duration_ms = Column(Integer)
    data_freshness = Column(String(20))

    expires_at = Column(DateTime(timezone=True))
    is_stale = Column(Boolean, default=False)

    created_at = Column(DateTime(timezone=True), default=utc_now)

    # Relationships
    analyzed_by = relationship("User")

    __table_args__ = (
        Index("idx_valuation_ticker_date", "ticker", "analyzed_at"),
        Index("idx_valuation_verdict", "overall_verdict"),
    )

    def __repr__(self):
        return f"<StockValuation(ticker='{self.ticker}', verdict='{self.overall_verdict}')>"

    def to_dict(self):
        """Convert to dictionary."""
        return {
            "id": self.id,
            "ticker": self.ticker,
            "company_name": self.company_name,
            "sector": self.sector,
            "intrinsic_value": self.intrinsic_value,
            "current_price": self.current_price,
            "upside_potential": self.upside_potential,
            "overall_score": self.overall_score,
            "overall_verdict": self.overall_verdict,
            "overall_confidence": self.overall_confidence,
            "fundamental_score": self.fundamental_score,
            "technical_score": self.technical_score,
            "sentiment_score": self.sentiment_score,
            "action": self.action,
            "target_price": self.target_price,
            "analyzed_at": self.analyzed_at.isoformat() if self.analyzed_at else None,
        }


class StockStrategyAlignment(Base):
    """
    High-level stock-to-strategy alignment.

    Populated by weekly batch analysis. Updated when detailed
    valuations are run for a stock.
    """

    __tablename__ = "stock_strategy_alignments"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Stock identification
    ticker = Column(String(10), nullable=False, index=True)
    company_name = Column(String(200))
    sector = Column(String(100))
    industry = Column(String(100))

    # Strategy linkage
    strategy_id = Column(
        Integer, ForeignKey("investment_strategies.id", ondelete="CASCADE"), nullable=False
    )

    # Alignment metrics
    alignment_score = Column(Float)
    alignment_strength = Column(SQLEnum(AlignmentStrength))

    # Screening criteria match details
    criteria_matches = Column(JSON)
    criteria_values = Column(JSON)
    criteria_met_count = Column(Integer)
    criteria_total_count = Column(Integer)

    # Quick reference metrics
    current_price = Column(Numeric(14, 4))
    pe_ratio = Column(Float)
    pb_ratio = Column(Float)
    dividend_yield = Column(Float)
    market_cap = Column(Numeric(18, 2))

    # Analysis metadata
    last_screened_at = Column(DateTime(timezone=True))
    last_detailed_at = Column(DateTime(timezone=True))
    screening_source = Column(String(20))

    # Link to detailed valuation
    latest_valuation_id = Column(
        Integer, ForeignKey("stock_valuations.id", ondelete="SET NULL"), nullable=True, index=True
    )

    is_active = Column(Boolean, default=True)

    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    # Relationships
    strategy = relationship("InvestmentStrategy")
    latest_valuation = relationship("StockValuation", foreign_keys=[latest_valuation_id])

    __table_args__ = (
        UniqueConstraint("ticker", "strategy_id", name="uq_ticker_strategy"),
        Index("idx_alignment_strategy_score", "strategy_id", "alignment_score"),
        Index("idx_alignment_ticker", "ticker"),
        Index("idx_alignment_strength", "alignment_strength"),
    )

    def __repr__(self):
        return f"<StockStrategyAlignment(ticker='{self.ticker}', strategy_id={self.strategy_id}, score={self.alignment_score})>"

    def to_dict(self):
        """Convert to dictionary."""
        return {
            "id": self.id,
            "ticker": self.ticker,
            "company_name": self.company_name,
            "sector": self.sector,
            "strategy_id": self.strategy_id,
            "alignment_score": self.alignment_score,
            "alignment_strength": self.alignment_strength.value
            if self.alignment_strength
            else None,
            "criteria_matches": self.criteria_matches,
            "criteria_values": self.criteria_values,
            "current_price": self.current_price,
            "pe_ratio": self.pe_ratio,
            "dividend_yield": self.dividend_yield,
            "market_cap": self.market_cap,
            "last_screened_at": self.last_screened_at.isoformat()
            if self.last_screened_at
            else None,
            "last_detailed_at": self.last_detailed_at.isoformat()
            if self.last_detailed_at
            else None,
            "has_detailed_valuation": self.latest_valuation_id is not None,
        }


class ValuationHistory(Base):
    """
    Historical record of valuations for trend analysis.
    """

    __tablename__ = "valuation_history"

    id = Column(Integer, primary_key=True, autoincrement=True)
    valuation_id = Column(
        Integer, ForeignKey("stock_valuations.id", ondelete="SET NULL"), index=True
    )
    ticker = Column(String(10), nullable=False, index=True)

    intrinsic_value = Column(Numeric(14, 4))
    current_price = Column(Numeric(14, 4))
    overall_score = Column(Float)
    overall_verdict = Column(String(20))

    recorded_at = Column(DateTime(timezone=True), default=utc_now, index=True)

    __table_args__ = (Index("idx_history_ticker_date", "ticker", "recorded_at"),)

    def __repr__(self):
        return f"<ValuationHistory(ticker='{self.ticker}', recorded_at='{self.recorded_at}')>"


# ==========================================
# ADMIN & AUDIT MODELS
# ==========================================


class AuditEventType(enum.Enum):
    """Types of audit events."""

    LOGIN_SUCCESS = "login_success"
    LOGIN_FAILED = "login_failed"
    LOGOUT = "logout"
    REGISTRATION = "registration"
    PASSWORD_CHANGE = "password_change"
    PASSWORD_RESET_REQUEST = "password_reset_request"
    PASSWORD_RESET_COMPLETE = "password_reset_complete"
    TOTP_ENABLED = "totp_enabled"
    TOTP_DISABLED = "totp_disabled"
    TOTP_VERIFIED = "totp_verified"
    TOTP_FAILED = "totp_failed"
    ACCOUNT_LOCKED = "account_locked"
    ACCOUNT_UNLOCKED = "account_unlocked"
    ACCOUNT_DISABLED = "account_disabled"
    ACCOUNT_ENABLED = "account_enabled"
    ROLE_CHANGED = "role_changed"
    EMAIL_VERIFIED = "email_verified"
    PROFILE_UPDATED = "profile_updated"
    PORTFOLIO_CREATED = "portfolio_created"
    PORTFOLIO_DELETED = "portfolio_deleted"
    TRADE_EXECUTED = "trade_executed"
    SETTINGS_CHANGED = "settings_changed"
    SUPER_ADMIN_CREATED = "super_admin_created"
    API_KEY_CREATED = "api_key_created"
    API_KEY_REVOKED = "api_key_revoked"
    SESSION_EXPIRED = "session_expired"
    SESSION_REVOKED = "session_revoked"
    CONSENT_GIVEN = "consent_given"
    CONSENT_WITHDRAWN = "consent_withdrawn"


class AuditLog(Base):
    """
    Persistent audit log for security and compliance tracking.

    Captures all security-relevant events including:
    - Authentication attempts (success/failure)
    - Authorization changes (role changes)
    - User account modifications
    - Portfolio and trading actions
    - System configuration changes
    """

    __tablename__ = "audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Event details
    event_type = Column(String(50), nullable=False, index=True)
    event_category = Column(
        String(30), default="security", index=True
    )  # security, user, trading, system

    # Actor information
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    username = Column(String(50), nullable=True)  # Preserved even if user deleted

    # Target information (for admin actions on other users)
    target_user_id = Column(
        Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True
    )
    target_username = Column(String(50), nullable=True)

    # Request context
    ip_address = Column(String(45), nullable=True)  # IPv6 compatible
    user_agent = Column(String(500), nullable=True)
    request_id = Column(String(36), nullable=True)  # UUID for request correlation

    # Outcome
    success = Column(Boolean, default=True, index=True)
    error_message = Column(String(500), nullable=True)

    # Additional details (JSON for flexibility)
    details = Column(JSON, nullable=True)  # {"old_role": "user", "new_role": "admin"}

    # Resource affected
    resource_type = Column(String(50), nullable=True)  # user, portfolio, trade, setting
    resource_id = Column(String(50), nullable=True)

    # Timestamps
    timestamp = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)

    # Relationships
    user = relationship("User", foreign_keys=[user_id], backref="audit_entries")
    target_user = relationship("User", foreign_keys=[target_user_id])

    __table_args__ = (
        Index("idx_audit_event_time", "event_type", "timestamp"),
        Index("idx_audit_user_time", "user_id", "timestamp"),
        Index("idx_audit_category_time", "event_category", "timestamp"),
        Index("idx_audit_success_time", "success", "timestamp"),
        Index("idx_audit_ip", "ip_address"),
    )

    def __repr__(self):
        return f"<AuditLog(id={self.id}, event='{self.event_type}', user='{self.username}')>"

    def to_dict(self):
        """Convert to dictionary for API responses."""
        return {
            "id": self.id,
            "event_type": self.event_type,
            "event_category": self.event_category,
            "user_id": self.user_id,
            "username": self.username,
            "target_user_id": self.target_user_id,
            "target_username": self.target_username,
            "ip_address": self.ip_address,
            "user_agent": self.user_agent,
            "success": self.success,
            "error_message": self.error_message,
            "details": self.details,
            "resource_type": self.resource_type,
            "resource_id": self.resource_id,
            "timestamp": self.timestamp.isoformat() if self.timestamp else None,
        }


class SystemSetting(Base):
    """
    System-wide configuration settings stored in database.

    Allows runtime configuration without code changes.
    """

    __tablename__ = "system_settings"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Setting identification
    key = Column(String(100), unique=True, nullable=False, index=True)
    category = Column(String(50), default="general", index=True)  # general, security, trading, ui

    # Value storage
    value = Column(Text, nullable=True)
    value_type = Column(String(20), default="string")  # string, int, float, bool, json

    # Metadata
    description = Column(String(500), nullable=True)
    is_sensitive = Column(Boolean, default=False)  # Hide from logs
    is_editable = Column(Boolean, default=True)  # Can be changed via UI

    # Audit
    last_modified_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    # Timestamps
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    # Relationships
    modifier = relationship("User")

    def __repr__(self):
        return (
            f"<SystemSetting(key='{self.key}', value='{self.value[:50] if self.value else None}')>"
        )

    def get_typed_value(self):
        """Get value converted to correct type."""
        if self.value is None:
            return None

        if self.value_type == "int":
            return int(self.value)
        elif self.value_type == "float":
            return float(self.value)
        elif self.value_type == "bool":
            return self.value.lower() in ("true", "1", "yes")
        elif self.value_type == "json":
            import json

            return json.loads(self.value)
        return self.value


class UserSession(Base):
    """
    Active user sessions for session management and security.

    Enables:
    - Multiple concurrent sessions
    - Session invalidation
    - Session activity tracking
    """

    __tablename__ = "user_sessions"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Session identification
    session_id = Column(String(64), unique=True, nullable=False, index=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Device/browser info
    user_agent = Column(String(500), nullable=True)
    ip_address = Column(String(45), nullable=True)
    device_type = Column(String(50), nullable=True)  # desktop, mobile, tablet
    browser = Column(String(100), nullable=True)
    os = Column(String(100), nullable=True)

    # Session state
    is_active = Column(Boolean, default=True, index=True)
    is_remembered = Column(Boolean, default=False)  # "Remember me" was checked

    # Activity tracking
    last_activity = Column(DateTime(timezone=True), default=utc_now)
    activity_count = Column(Integer, default=0)

    # Timestamps
    created_at = Column(DateTime(timezone=True), default=utc_now)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    revoked_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    user = relationship("User", backref="sessions")

    __table_args__ = (
        Index("idx_session_user_active", "user_id", "is_active"),
        Index("idx_session_expires", "expires_at"),
    )

    def __repr__(self):
        return f"<UserSession(id={self.id}, user_id={self.user_id}, active={self.is_active})>"

    @property
    def is_expired(self) -> bool:
        """Check if session has expired."""
        return utc_now() > self.expires_at

    @property
    def is_valid(self) -> bool:
        """Check if session is valid (active and not expired)."""
        return self.is_active and not self.is_expired


class LoginAttempt(Base):
    """
    Track login attempts for security monitoring.

    Used for:
    - Rate limiting
    - Suspicious activity detection
    - Compliance reporting
    """

    __tablename__ = "login_attempts"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Identification
    username = Column(String(50), nullable=False, index=True)
    ip_address = Column(String(45), nullable=True, index=True)
    user_agent = Column(String(500), nullable=True)

    # Attempt details
    success = Column(Boolean, nullable=False, index=True)
    failure_reason = Column(String(100), nullable=True)  # wrong_password, locked, disabled, etc.

    # Timestamps
    attempted_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)

    __table_args__ = (
        Index("idx_login_ip_time", "ip_address", "attempted_at"),
        Index("idx_login_user_time", "username", "attempted_at"),
        Index("idx_login_success_time", "success", "attempted_at"),
    )

    def __repr__(self):
        return f"<LoginAttempt(username='{self.username}', success={self.success})>"


# =============================================================================
# ORDER MODELS (Trading)
# =============================================================================


class OrderSide(enum.Enum):
    """Order side (buy/sell)."""

    buy = "buy"
    sell = "sell"


class OrderType(enum.Enum):
    """Order type."""

    market = "market"
    limit = "limit"
    stop = "stop"
    stop_limit = "stop_limit"


class OrderStatus(enum.Enum):
    """Order status."""

    pending = "pending"
    open = "open"
    partial = "partial"
    filled = "filled"
    cancelled = "cancelled"
    rejected = "rejected"
    expired = "expired"


class Order(Base):
    """
    Trading order model.

    Tracks both paper and live orders.
    """

    __tablename__ = "orders"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )

    # Order details
    symbol = Column(String(10), nullable=False, index=True)
    side = Column(SQLEnum(OrderSide), nullable=False)
    order_type = Column(SQLEnum(OrderType), nullable=False)
    quantity = Column(Numeric(18, 8), nullable=False)  # DB-001: precise fractional shares
    limit_price = Column(Numeric(12, 2), nullable=True)  # DB-001: USD amount
    stop_price = Column(Numeric(12, 2), nullable=True)  # DB-001: USD amount
    time_in_force = Column(String(10), default="day")  # day, gtc, ioc, fok

    # Execution details
    status = Column(SQLEnum(OrderStatus), default=OrderStatus.pending, index=True)
    filled_quantity = Column(Numeric(18, 8), default=0)  # DB-001: precise fractional shares
    filled_price = Column(Numeric(12, 2), nullable=True)  # DB-001: USD amount

    # Paper vs Live
    is_paper = Column(Boolean, default=True, index=True)
    extended_hours = Column(Boolean, default=False)

    # Broker integration
    broker_order_id = Column(String(100), nullable=True, index=True)
    client_order_id = Column(String(50), nullable=True)

    # Soft delete (DB-009)
    is_deleted = Column(Boolean, default=False, index=True)
    deleted_at = Column(DateTime(timezone=True), nullable=True)

    # Timestamps
    created_at = Column(DateTime(timezone=True), default=utc_now, index=True)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)
    executed_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    user = relationship("User", backref="orders")

    __table_args__ = (
        Index("idx_order_user_status", "user_id", "status"),
        Index("idx_order_symbol_created", "symbol", "created_at"),
    )

    def __repr__(self):
        return f"<Order(id={self.id}, symbol='{self.symbol}', side={self.side.value}, status={self.status.value})>"


# Alias for backward compatibility
Portfolio = UserPortfolio


class AiExplanation(Base):
    """
    Cached AI-generated explanations for financial concepts (DB-004).

    Replaces the raw CREATE TABLE IF NOT EXISTS DDL that was in analysis routes.
    """

    __tablename__ = "ai_explanations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    concept_key = Column(String(20), unique=True, nullable=False, index=True)
    concept_name = Column(String(200), nullable=False)
    explanation = Column(Text, nullable=False)
    explanation_simple = Column(Text, nullable=True)
    category = Column(String(50), default="general")
    query_count = Column(Integer, default=1)

    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    __table_args__ = ({"extend_existing": True},)

    def __repr__(self):
        return f"<AiExplanation(concept='{self.concept_name}')>"


# =============================================================================
# WEBHOOK EVENT PERSISTENCE (Audit #4)
# =============================================================================


class WebhookEventLog(Base):
    """
    Persistent webhook event storage.

    Replaces the in-memory list that was lost on restart.
    Stores all incoming webhook events (Stripe, SnapTrade) for
    audit trail and replay capability.
    """

    __tablename__ = "webhook_event_log"

    id = Column(Integer, primary_key=True, autoincrement=True)
    source = Column(String(50), nullable=False, index=True)  # stripe, snaptrade
    event_type = Column(String(100), nullable=False, index=True)
    event_id = Column(String(255), nullable=True, unique=True)  # External event ID for dedup
    payload = Column(JSON, nullable=False)
    received_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)
    processed = Column(Boolean, default=False, nullable=False, index=True)
    processed_at = Column(DateTime(timezone=True), nullable=True)
    error = Column(Text, nullable=True)
    retry_count = Column(Integer, default=0)

    __table_args__ = (
        Index("idx_webhook_source_type", "source", "event_type"),
        Index("idx_webhook_unprocessed", "processed", "received_at"),
        {"extend_existing": True},
    )

    def __repr__(self):
        return f"<WebhookEventLog(id={self.id}, source='{self.source}', type='{self.event_type}', processed={self.processed})>"


# =============================================================================
# IDEMPOTENCY KEY STORAGE (Audit #5)
# =============================================================================


class IdempotencyKey(Base):
    """
    Stores idempotency keys to prevent duplicate POST operations.

    When a client sends a POST with an Idempotency-Key header,
    the response is cached here. Subsequent requests with the
    same key return the cached response without re-executing.
    """

    __tablename__ = "idempotency_keys"

    id = Column(Integer, primary_key=True, autoincrement=True)
    key = Column(String(255), nullable=False, unique=True, index=True)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True, index=True)
    request_path = Column(String(500), nullable=False)
    request_method = Column(String(10), nullable=False, default="POST")
    response_status = Column(Integer, nullable=True)
    response_body = Column(JSON, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False)

    # Relationships
    user = relationship("User", backref="idempotency_keys")

    __table_args__ = (
        Index("idx_idempotency_user_key", "user_id", "key"),
        Index("idx_idempotency_expires", "expires_at"),
        {"extend_existing": True},
    )

    def __repr__(self):
        return f"<IdempotencyKey(key='{self.key}', path='{self.request_path}')>"


# =============================================================================
# DEAD LETTER QUEUE (Audit #6)
# =============================================================================


class DeadLetterEntry(Base):
    """
    Dead letter queue for failed background tasks.

    When a Celery task exhausts all retries, the failure is
    persisted here for manual review and replay.
    """

    __tablename__ = "dead_letter_queue"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_name = Column(String(255), nullable=False, index=True)
    task_id = Column(String(255), nullable=False, unique=True)
    args = Column(JSON, nullable=True)
    kwargs = Column(JSON, nullable=True)
    exception_type = Column(String(255), nullable=True)
    exception_message = Column(Text, nullable=True)
    traceback = Column(Text, nullable=True)
    failed_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)
    retried = Column(Boolean, default=False, index=True)
    retried_at = Column(DateTime(timezone=True), nullable=True)
    resolved_by = Column(String(255), nullable=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("idx_dlq_task_failed", "task_name", "failed_at"),
        Index("idx_dlq_unresolved", "retried", "failed_at"),
        {"extend_existing": True},
    )

    def __repr__(self):
        return f"<DeadLetterEntry(task='{self.task_name}', id='{self.task_id}', retried={self.retried})>"
