"""009 v7.0 — Broker Rebalancing (synced_positions, rebalance_preferences, rebalance_actions)

Revision ID: 009_v7_broker_rebalancing
Revises: 008_phase3
Create Date: 2026-02-22 00:00:00.000000

Schema changes:
- ALTER broker_connections: ADD brokerage_authorization_id, last_webhook_at, webhook_error_count
- CREATE synced_positions
- CREATE rebalance_preferences
- CREATE rebalance_actions
- CREATE enums: rebalancemode, rebalancefrequency, unsuitableaction
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

# revision identifiers
revision = "009_v7_broker_rebalancing"
down_revision = "008_phase3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── New Enums ────────────────────────────────────────────────────────

    rebalance_mode = postgresql.ENUM(
        "manual", "semi_auto", "full_auto",
        name="rebalancemode", create_type=False,
    )
    rebalance_mode.create(op.get_bind(), checkfirst=True)

    rebalance_frequency = postgresql.ENUM(
        "daily", "weekly", "monthly", "off",
        name="rebalancefrequency", create_type=False,
    )
    rebalance_frequency.create(op.get_bind(), checkfirst=True)

    unsuitable_action = postgresql.ENUM(
        "ask", "auto_substitute", "sell_to_cash",
        name="unsuitableaction", create_type=False,
    )
    unsuitable_action.create(op.get_bind(), checkfirst=True)

    # ── ALTER broker_connections ──────────────────────────────────────────

    op.add_column(
        "broker_connections",
        sa.Column("brokerage_authorization_id", sa.String(255), nullable=True),
    )
    op.add_column(
        "broker_connections",
        sa.Column("last_webhook_at", sa.DateTime(), nullable=True),
    )
    op.add_column(
        "broker_connections",
        sa.Column("webhook_error_count", sa.Integer(), nullable=False, server_default="0"),
    )

    # ── synced_positions ─────────────────────────────────────────────────

    op.create_table(
        "synced_positions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "connection_id",
            sa.Integer(),
            sa.ForeignKey("broker_connections.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("account_id", sa.String(255), nullable=True),
        sa.Column("symbol", sa.String(30), nullable=False),
        sa.Column("symbol_type", sa.String(20), nullable=True),
        sa.Column("quantity", sa.Numeric(18, 8), nullable=False, server_default="0"),
        sa.Column("avg_cost", sa.Numeric(14, 4), nullable=True),
        sa.Column("current_price", sa.Numeric(14, 4), nullable=True),
        sa.Column("market_value", sa.Numeric(16, 2), nullable=True),
        sa.Column("currency", sa.String(10), nullable=True, server_default="USD"),
        # Option fields
        sa.Column("option_type", sa.String(10), nullable=True),
        sa.Column("strike_price", sa.Numeric(14, 4), nullable=True),
        sa.Column("expiry_date", sa.Date(), nullable=True),
        # Tracking
        sa.Column("portfolio_id", sa.Integer(), sa.ForeignKey("user_portfolios.id"), nullable=True),
        sa.Column("strategy_id", sa.Integer(), nullable=True),
        sa.Column("is_tracked", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("last_synced_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "connection_id", "account_id", "symbol", name="uq_synced_pos_conn_acct_sym"
        ),
    )
    op.create_index("ix_synced_positions_user_id", "synced_positions", ["user_id"])
    op.create_index("ix_synced_positions_symbol", "synced_positions", ["symbol"])
    op.create_index("ix_synced_pos_user", "synced_positions", ["user_id"])

    # ── rebalance_preferences ────────────────────────────────────────────

    op.create_table(
        "rebalance_preferences",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "portfolio_id",
            sa.Integer(),
            sa.ForeignKey("user_portfolios.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("mode", rebalance_mode, nullable=False, server_default="manual"),
        sa.Column("frequency", rebalance_frequency, nullable=False, server_default="weekly"),
        sa.Column("drift_threshold", sa.Float(), nullable=False, server_default="0.05"),
        sa.Column("unsuitable_action", unsuitable_action, nullable=False, server_default="ask"),
        sa.Column(
            "event_triggers",
            postgresql.JSON(astext_type=sa.Text()),
            nullable=True,
            server_default='{"news_signals": true, "earnings": true, "sentiment": true}',
        ),
        sa.Column("max_trade_size", sa.Numeric(14, 2), nullable=True),
        sa.Column(
            "excluded_sectors",
            postgresql.JSON(astext_type=sa.Text()),
            nullable=True,
            server_default="[]",
        ),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("last_rebalance_at", sa.DateTime(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("updated_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.PrimaryKeyConstraint("id"),
        sa.CheckConstraint(
            "drift_threshold >= 0.01 AND drift_threshold <= 0.20",
            name="ck_drift_threshold_range",
        ),
    )
    op.create_index("ix_rebal_prefs_user", "rebalance_preferences", ["user_id"])

    # ── rebalance_actions ────────────────────────────────────────────────

    op.create_table(
        "rebalance_actions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "portfolio_id",
            sa.Integer(),
            sa.ForeignKey("user_portfolios.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("trigger_type", sa.String(50), nullable=False),
        sa.Column("trigger_detail", postgresql.JSON(astext_type=sa.Text()), nullable=True),
        sa.Column("mode_used", rebalance_mode, nullable=False),
        sa.Column("action_type", sa.String(50), nullable=False),
        sa.Column("old_ticker", sa.String(30), nullable=True),
        sa.Column("new_ticker", sa.String(30), nullable=True),
        sa.Column("old_weight", sa.Float(), nullable=True),
        sa.Column("new_weight", sa.Float(), nullable=True),
        sa.Column("drift_amount", sa.Float(), nullable=True),
        sa.Column("shares_traded", sa.Numeric(14, 6), nullable=True),
        sa.Column("trade_value", sa.Numeric(14, 2), nullable=True),
        sa.Column("order_id", sa.String(255), nullable=True),
        sa.Column("status", sa.String(30), nullable=False, server_default="planned"),
        sa.Column("reason", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(), nullable=False, server_default=sa.text("now()")),
        sa.Column("completed_at", sa.DateTime(), nullable=True),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_rebal_actions_user", "rebalance_actions", ["user_id"])
    op.create_index("ix_rebal_actions_portfolio", "rebalance_actions", ["portfolio_id"])
    op.create_index("ix_rebal_actions_status", "rebalance_actions", ["status"])


def downgrade() -> None:
    # Drop tables in reverse order
    op.drop_table("rebalance_actions")
    op.drop_table("rebalance_preferences")
    op.drop_table("synced_positions")

    # Drop added columns
    op.drop_column("broker_connections", "webhook_error_count")
    op.drop_column("broker_connections", "last_webhook_at")
    op.drop_column("broker_connections", "brokerage_authorization_id")

    # Drop enums
    sa.Enum(name="unsuitableaction").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="rebalancefrequency").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="rebalancemode").drop(op.get_bind(), checkfirst=True)
