"""
Broker Integration Database Models (§3 SnapTrade Broker Integration + v7.0)

Models for broker connections, paper trading accounts, positions, orders,
synced positions, rebalance preferences, and rebalance action audit log.
"""

from datetime import UTC, datetime
from decimal import Decimal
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
    Text,
    UniqueConstraint,
)
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.orm import relationship

from src.database.connection import JSONB as JSON
from src.database.connection import Base


def utc_now():
    return datetime.now(UTC)


# ── Enums ────────────────────────────────────────────────────────────────────


class BrokerProvider(StrEnum):
    SNAPTRADE = "snaptrade"
    ALPACA_DIRECT = "alpaca_direct"  # deprecated — kept for DB row compatibility
    PAPER = "paper"


class ConnectionStatus(StrEnum):
    CONNECTED = "connected"
    DISCONNECTED = "disconnected"
    ERROR = "error"
    PENDING = "pending"


class PaperOrderSide(StrEnum):
    BUY = "buy"
    SELL = "sell"


class PaperOrderType(StrEnum):
    MARKET = "market"
    LIMIT = "limit"


class PaperOrderStatus(StrEnum):
    PENDING = "pending"
    FILLED = "filled"
    CANCELLED = "cancelled"
    REJECTED = "rejected"


class RebalanceMode(StrEnum):
    MANUAL = "manual"
    SEMI_AUTO = "semi_auto"
    FULL_AUTO = "full_auto"


class RebalanceFrequency(StrEnum):
    DAILY = "daily"
    WEEKLY = "weekly"
    MONTHLY = "monthly"
    OFF = "off"


class UnsuitableAction(StrEnum):
    ASK = "ask"
    AUTO_SUBSTITUTE = "auto_substitute"
    SELL_TO_CASH = "sell_to_cash"


# ── Models ───────────────────────────────────────────────────────────────────


class BrokerConnection(Base):
    __tablename__ = "broker_connections"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    provider = Column(
        SQLEnum(BrokerProvider, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    provider_user_id = Column(String(255), nullable=True)  # SnapTrade userId
    provider_user_secret = Column(Text, nullable=True)  # SnapTrade userSecret (Fernet encrypted)
    brokerage_name = Column(String(100), nullable=True)  # e.g. "Fidelity", "Interactive Brokers"
    brokerage_authorization_id = Column(String(255), nullable=True)  # From CONNECTION_ADDED webhook
    account_id = Column(String(255), nullable=True)  # External account ID
    is_active = Column(Boolean, default=True, nullable=False)
    is_primary = Column(Boolean, default=False, nullable=False)
    connection_status = Column(
        SQLEnum(ConnectionStatus, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        default=ConnectionStatus.PENDING,
    )
    last_sync_at = Column(DateTime(timezone=True), nullable=True)
    last_webhook_at = Column(DateTime(timezone=True), nullable=True)
    webhook_error_count = Column(Integer, default=0, nullable=False)
    error_message = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    # Relationships
    user = relationship("User", backref="broker_connections")
    synced_positions = relationship(
        "SyncedPosition", back_populates="connection", cascade="all, delete-orphan"
    )

    __table_args__ = (
        Index("ix_broker_conn_user_provider", "user_id", "provider"),
        {"extend_existing": True},
    )


class PaperTradingAccount(Base):
    __tablename__ = "paper_trading_accounts"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    balance = Column(Numeric(14, 2), nullable=False, default=Decimal("100000.00"))
    initial_balance = Column(Numeric(14, 2), nullable=False, default=Decimal("100000.00"))
    currency = Column(String(10), nullable=False, default="USD")
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    # Relationships
    user = relationship("User", backref="paper_trading_account")
    positions = relationship(
        "PaperTradingPosition", back_populates="account", cascade="all, delete-orphan"
    )
    orders = relationship(
        "PaperTradingOrder", back_populates="account", cascade="all, delete-orphan"
    )

    __table_args__ = (CheckConstraint("balance >= 0", name="ck_paper_balance_positive"),)


class PaperTradingPosition(Base):
    __tablename__ = "paper_trading_positions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    account_id = Column(
        Integer,
        ForeignKey("paper_trading_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ticker = Column(String(20), nullable=False, index=True)
    shares = Column(Numeric(14, 6), nullable=False, default=Decimal("0"))
    avg_cost = Column(Numeric(14, 4), nullable=False, default=Decimal("0"))
    opened_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    # Relationships
    account = relationship("PaperTradingAccount", back_populates="positions")

    __table_args__ = (
        UniqueConstraint("account_id", "ticker", name="uq_paper_position_account_ticker"),
        CheckConstraint("shares >= 0", name="ck_paper_shares_positive"),
    )


class PaperTradingOrder(Base):
    __tablename__ = "paper_trading_orders"

    id = Column(Integer, primary_key=True, autoincrement=True)
    account_id = Column(
        Integer,
        ForeignKey("paper_trading_accounts.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    ticker = Column(String(20), nullable=False, index=True)
    side = Column(
        SQLEnum(PaperOrderSide, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    order_type = Column(
        SQLEnum(PaperOrderType, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    quantity = Column(Numeric(14, 6), nullable=False)
    limit_price = Column(Numeric(14, 4), nullable=True)
    filled_price = Column(Numeric(14, 4), nullable=True)
    status = Column(
        SQLEnum(PaperOrderStatus, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        default=PaperOrderStatus.PENDING,
    )
    submitted_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    filled_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    account = relationship("PaperTradingAccount", back_populates="orders")

    __table_args__ = (
        CheckConstraint("quantity > 0", name="ck_paper_order_qty_positive"),
        Index("ix_paper_order_account_status", "account_id", "status"),
    )


# ── v7.0 Models ─────────────────────────────────────────────────────────────


class SyncedPosition(Base):
    """Positions synced from connected broker accounts."""

    __tablename__ = "synced_positions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    connection_id = Column(
        Integer, ForeignKey("broker_connections.id", ondelete="CASCADE"), nullable=False, index=True
    )
    account_id = Column(String(255), nullable=True)  # SnapTrade account ID
    symbol = Column(String(30), nullable=False, index=True)
    symbol_type = Column(String(20), nullable=True)  # cs, et, crypto, option, bnd
    quantity = Column(Numeric(18, 8), nullable=False, default=Decimal("0"))
    avg_cost = Column(Numeric(14, 4), nullable=True)
    current_price = Column(Numeric(14, 4), nullable=True)
    market_value = Column(Numeric(16, 2), nullable=True)
    currency = Column(String(10), default="USD")
    # Option-specific
    option_type = Column(String(10), nullable=True)  # call, put
    strike_price = Column(Numeric(14, 4), nullable=True)
    expiry_date = Column(Date, nullable=True)
    # Tracking
    portfolio_id = Column(
        Integer, ForeignKey("user_portfolios.id", ondelete="SET NULL"), nullable=True, index=True
    )
    strategy_id = Column(Integer, nullable=True)
    is_tracked = Column(Boolean, default=False, nullable=False)
    last_synced_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    # Relationships
    connection = relationship("BrokerConnection", back_populates="synced_positions")
    user = relationship("User", backref="synced_positions")

    __table_args__ = (
        UniqueConstraint(
            "connection_id", "account_id", "symbol", name="uq_synced_pos_conn_acct_sym"
        ),
        Index("ix_synced_pos_user", "user_id"),
        {"extend_existing": True},
    )


class RebalancePreferences(Base):
    """Per-portfolio rebalancing preferences."""

    __tablename__ = "rebalance_preferences"

    id = Column(Integer, primary_key=True, autoincrement=True)
    portfolio_id = Column(
        Integer,
        ForeignKey("user_portfolios.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
        index=True,
    )
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    mode = Column(
        SQLEnum(RebalanceMode, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        default=RebalanceMode.MANUAL,
    )
    frequency = Column(
        SQLEnum(RebalanceFrequency, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        default=RebalanceFrequency.WEEKLY,
    )
    drift_threshold = Column(Float, default=0.05, nullable=False)  # 5%
    unsuitable_action = Column(
        SQLEnum(UnsuitableAction, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        default=UnsuitableAction.ASK,
    )
    event_triggers = Column(
        JSON,
        default=lambda: {"news_signals": True, "earnings": True, "sentiment": True},
    )
    max_trade_size = Column(Numeric(14, 2), nullable=True)  # Max $ per trade, null = no limit
    excluded_sectors = Column(JSON, default=list)
    is_active = Column(Boolean, default=True, nullable=False)
    last_rebalance_at = Column(DateTime(timezone=True), nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now, nullable=False)

    # Relationships
    user = relationship("User", backref="rebalance_preferences")

    __table_args__ = (
        Index("ix_rebal_prefs_user", "user_id"),
        CheckConstraint(
            "drift_threshold >= 0.01 AND drift_threshold <= 0.20",
            name="ck_drift_threshold_range",
        ),
        {"extend_existing": True},
    )


class RebalanceAction(Base):
    """Audit log for all rebalancing actions."""

    __tablename__ = "rebalance_actions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    portfolio_id = Column(
        Integer, ForeignKey("user_portfolios.id", ondelete="SET NULL"), nullable=True, index=True
    )
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    trigger_type = Column(
        String(50), nullable=False
    )  # scheduled, event_news, event_earnings, manual
    trigger_detail = Column(JSON, nullable=True)
    mode_used = Column(
        SQLEnum(RebalanceMode, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
    )
    action_type = Column(
        String(50), nullable=False
    )  # resize, substitute, close_to_cash, add_position
    old_ticker = Column(String(30), nullable=True)
    new_ticker = Column(String(30), nullable=True)
    old_weight = Column(Float, nullable=True)
    new_weight = Column(Float, nullable=True)
    drift_amount = Column(Float, nullable=True)
    shares_traded = Column(Numeric(14, 6), nullable=True)
    trade_value = Column(Numeric(14, 2), nullable=True)
    order_id = Column(String(255), nullable=True)  # Broker order ID
    status = Column(String(30), nullable=False, default="planned")
    reason = Column(Text, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    user = relationship("User", backref="rebalance_actions")

    __table_args__ = (
        Index("ix_rebal_actions_user", "user_id"),
        Index("ix_rebal_actions_portfolio", "portfolio_id"),
        Index("ix_rebal_actions_status", "status"),
        {"extend_existing": True},
    )
