"""008 Phase 3 — Broker Integration, Analytics, News Signals

Revision ID: 008_phase3
Revises: 007_custom_strategies
Create Date: 2026-02-18 00:00:00.000000

Creates tables:
- broker_connections
- paper_trading_accounts
- paper_trading_positions
- paper_trading_orders
- chart_states
- support_resistance_cache
- news_signal_cache
- news_alerts
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers
revision = "008_phase3"
down_revision = "007_custom_strategies"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── §3 Broker Integration ────────────────────────────────────────────

    # Enums
    broker_provider = postgresql.ENUM(
        "snaptrade", "alpaca_direct", "paper", name="brokerprovider", create_type=False
    )
    broker_provider.create(op.get_bind(), checkfirst=True)

    connection_status = postgresql.ENUM(
        "connected", "disconnected", "error", "pending", name="connectionstatus", create_type=False
    )
    connection_status.create(op.get_bind(), checkfirst=True)

    paper_order_side = postgresql.ENUM("buy", "sell", name="paperorderside", create_type=False)
    paper_order_side.create(op.get_bind(), checkfirst=True)

    paper_order_type = postgresql.ENUM("market", "limit", name="paperordertype", create_type=False)
    paper_order_type.create(op.get_bind(), checkfirst=True)

    paper_order_status = postgresql.ENUM(
        "pending", "filled", "cancelled", "rejected", name="paperorderstatus", create_type=False
    )
    paper_order_status.create(op.get_bind(), checkfirst=True)

    # broker_connections
    op.create_table(
        "broker_connections",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("provider", broker_provider, nullable=False),
        sa.Column("provider_user_id", sa.String(255), nullable=True),
        sa.Column("provider_user_secret", sa.Text(), nullable=True),
        sa.Column("brokerage_name", sa.String(100), nullable=True),
        sa.Column("account_id", sa.String(255), nullable=True),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("is_primary", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("connection_status", connection_status, nullable=False, server_default="pending"),
        sa.Column("last_sync_at", sa.DateTime(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_broker_connections_user_id", "broker_connections", ["user_id"])
    op.create_index("ix_broker_conn_user_provider", "broker_connections", ["user_id", "provider"])

    # paper_trading_accounts
    op.create_table(
        "paper_trading_accounts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("balance", sa.Numeric(14, 2), nullable=False, server_default="100000.00"),
        sa.Column("initial_balance", sa.Numeric(14, 2), nullable=False, server_default="100000.00"),
        sa.Column("currency", sa.String(10), nullable=False, server_default="USD"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", name="uq_paper_account_user"),
        sa.CheckConstraint("balance >= 0", name="ck_paper_balance_positive"),
    )
    op.create_index("ix_paper_trading_accounts_user_id", "paper_trading_accounts", ["user_id"])

    # paper_trading_positions
    op.create_table(
        "paper_trading_positions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "account_id",
            sa.Integer(),
            sa.ForeignKey("paper_trading_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ticker", sa.String(20), nullable=False),
        sa.Column("shares", sa.Numeric(14, 6), nullable=False, server_default="0"),
        sa.Column("avg_cost", sa.Numeric(14, 4), nullable=False, server_default="0"),
        sa.Column("opened_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("account_id", "ticker", name="uq_paper_position_account_ticker"),
        sa.CheckConstraint("shares >= 0", name="ck_paper_shares_positive"),
    )
    op.create_index("ix_paper_trading_positions_ticker", "paper_trading_positions", ["ticker"])

    # paper_trading_orders
    op.create_table(
        "paper_trading_orders",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "account_id",
            sa.Integer(),
            sa.ForeignKey("paper_trading_accounts.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ticker", sa.String(20), nullable=False),
        sa.Column("side", paper_order_side, nullable=False),
        sa.Column("order_type", paper_order_type, nullable=False),
        sa.Column("quantity", sa.Numeric(14, 6), nullable=False),
        sa.Column("limit_price", sa.Numeric(14, 4), nullable=True),
        sa.Column("filled_price", sa.Numeric(14, 4), nullable=True),
        sa.Column("status", paper_order_status, nullable=False, server_default="pending"),
        sa.Column("submitted_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("filled_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint("quantity > 0", name="ck_paper_order_qty_positive"),
    )
    op.create_index("ix_paper_trading_orders_ticker", "paper_trading_orders", ["ticker"])
    op.create_index(
        "ix_paper_order_account_status", "paper_trading_orders", ["account_id", "status"]
    )

    # ── §9 Advanced Analytics ────────────────────────────────────────────

    # chart_states
    op.create_table(
        "chart_states",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("ticker", sa.String(20), nullable=False),
        sa.Column("timeframe", sa.String(10), nullable=False, server_default="1D"),
        sa.Column("chart_type", sa.String(20), nullable=False, server_default="candlestick"),
        sa.Column("indicators", postgresql.JSON(), nullable=True),
        sa.Column("drawings", postgresql.JSON(), nullable=True),
        sa.Column("layout", sa.String(20), nullable=True, server_default="single"),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index(
        "ix_chart_state_user_ticker", "chart_states", ["user_id", "ticker"], unique=True
    )

    # support_resistance_cache
    op.create_table(
        "support_resistance_cache",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("ticker", sa.String(20), nullable=False),
        sa.Column("period", sa.String(10), nullable=False),
        sa.Column("method", sa.String(30), nullable=False),
        sa.Column("resistance_levels", postgresql.JSON(), nullable=True),
        sa.Column("support_levels", postgresql.JSON(), nullable=True),
        sa.Column("current_position", sa.String(30), nullable=True),
        sa.Column("computed_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_support_resistance_cache_ticker", "support_resistance_cache", ["ticker"])
    op.create_index(
        "ix_sr_cache_ticker_period_method",
        "support_resistance_cache",
        ["ticker", "period", "method"],
    )

    # ── §10 Stock News & AI Signal ───────────────────────────────────────

    # news_signal_cache
    op.create_table(
        "news_signal_cache",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("ticker", sa.String(20), nullable=False),
        sa.Column("signal", sa.String(20), nullable=False),
        sa.Column("confidence", sa.Float(), nullable=False, server_default="0"),
        sa.Column("reasoning", sa.Text(), nullable=True),
        sa.Column("key_factors", postgresql.JSON(), nullable=True),
        sa.Column("article_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("sentiment_comparison", postgresql.JSON(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("expires_at", sa.DateTime(), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_news_signal_cache_ticker", "news_signal_cache", ["ticker"])
    op.create_index("ix_news_signal_ticker_created", "news_signal_cache", ["ticker", "created_at"])

    # news_alerts
    op.create_table(
        "news_alerts",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "user_id", sa.Integer(), sa.ForeignKey("users.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("ticker", sa.String(20), nullable=False),
        sa.Column("alert_type", sa.String(30), nullable=False, server_default="strong_signal"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("last_triggered_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_news_alerts_user_id", "news_alerts", ["user_id"])
    op.create_index("ix_news_alerts_ticker", "news_alerts", ["ticker"])
    op.create_index("ix_news_alert_user_ticker", "news_alerts", ["user_id", "ticker"])


def downgrade() -> None:
    # §10
    op.drop_table("news_alerts")
    op.drop_table("news_signal_cache")

    # §9
    op.drop_table("support_resistance_cache")
    op.drop_table("chart_states")

    # §3
    op.drop_table("paper_trading_orders")
    op.drop_table("paper_trading_positions")
    op.drop_table("paper_trading_accounts")
    op.drop_table("broker_connections")

    # Enums
    for enum_name in [
        "paperorderstatus",
        "paperordertype",
        "paperorderside",
        "connectionstatus",
        "brokerprovider",
    ]:
        postgresql.ENUM(name=enum_name).drop(op.get_bind(), checkfirst=True)
