"""Unified position model — extend investments table, add portfolio classification

Adds new columns to the `investments` table to support all 4 portfolio creation paths:
  - source tracking (manual, strategy, rl_model, custom, broker_sync)
  - position direction (long/short)
  - cost averaging and P&L tracking
  - portfolio weight tracking for rebalancing
  - strategy linkage (signal-aware rebalancing)
  - RL model linkage
  - broker sync linkage
  - paper/live flag (agnostic)

Also adds `is_default` and `portfolio_type` to `user_portfolios` for portfolio classification.

Revision ID: 040_unified_positions
Revises: 039_sdlc_audit_reports
Create Date: 2026-03-02

"""

import sqlalchemy as sa
from alembic import op

# revision identifiers
revision = "040_unified_positions"
down_revision = "039_sdlc_audit_reports"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── Create enums ─────────────────────────────────────────────────────────
    # Using COMMIT/BEGIN pattern for PostgreSQL enum creation outside transactions
    op.execute("COMMIT")

    op.execute(
        "DO $$ BEGIN "
        "CREATE TYPE positionsource AS ENUM "
        "('manual', 'strategy', 'rl_model', 'custom', 'broker_sync'); "
        "EXCEPTION WHEN duplicate_object THEN NULL; "
        "END $$"
    )

    op.execute(
        "DO $$ BEGIN "
        "CREATE TYPE portfoliotype AS ENUM "
        "('standard', 'default', 'bundled', 'rl_managed'); "
        "EXCEPTION WHEN duplicate_object THEN NULL; "
        "END $$"
    )

    op.execute("BEGIN")

    # ── Extend investments table ─────────────────────────────────────────────

    # Source tracking
    op.add_column(
        "investments",
        sa.Column(
            "source",
            sa.Enum(
                "manual",
                "strategy",
                "rl_model",
                "custom",
                "broker_sync",
                name="positionsource",
                create_constraint=False,
            ),
            nullable=False,
            server_default="manual",
        ),
    )

    # Position direction
    op.add_column(
        "investments",
        sa.Column("side", sa.String(5), nullable=False, server_default="long"),
    )

    # Cost averaging
    op.add_column(
        "investments",
        sa.Column("avg_cost", sa.Numeric(14, 4), nullable=True),
    )
    op.add_column(
        "investments",
        sa.Column("cost_basis", sa.Numeric(14, 2), nullable=True),
    )

    # P&L tracking
    op.add_column(
        "investments",
        sa.Column("realized_pnl", sa.Numeric(14, 2), nullable=True),
    )
    op.add_column(
        "investments",
        sa.Column("unrealized_pnl", sa.Numeric(14, 2), nullable=True),
    )

    # Portfolio weight tracking
    op.add_column(
        "investments",
        sa.Column("weight", sa.Float, nullable=True),
    )
    op.add_column(
        "investments",
        sa.Column("target_weight", sa.Float, nullable=True),
    )

    # Strategy linkage (Path 1 & 3)
    op.add_column(
        "investments",
        sa.Column(
            "strategy_id",
            sa.Integer,
            sa.ForeignKey("investment_strategies.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )

    # RL model linkage (Path 2)
    op.add_column(
        "investments",
        sa.Column("rl_model_id", sa.String(100), nullable=True),
    )

    # Broker linkage
    op.add_column(
        "investments",
        sa.Column(
            "broker_connection_id",
            sa.Integer,
            sa.ForeignKey("broker_connections.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "investments",
        sa.Column("broker_position_id", sa.String(255), nullable=True),
    )

    # Paper/live flag
    op.add_column(
        "investments",
        sa.Column("is_paper", sa.Boolean, nullable=False, server_default="true"),
    )

    # Indexes for the new columns
    op.create_index("ix_investment_user_active", "investments", ["portfolio_id", "is_deleted"])
    op.create_index("ix_investment_source", "investments", ["portfolio_id", "source"])
    op.create_index("ix_investment_strategy_id", "investments", ["strategy_id"])

    # ── Extend user_portfolios table ─────────────────────────────────────────

    op.add_column(
        "user_portfolios",
        sa.Column("is_default", sa.Boolean, nullable=False, server_default="false"),
    )

    op.add_column(
        "user_portfolios",
        sa.Column(
            "portfolio_type",
            sa.Enum(
                "standard",
                "default",
                "bundled",
                "rl_managed",
                name="portfoliotype",
                create_constraint=False,
            ),
            nullable=False,
            server_default="standard",
        ),
    )


def downgrade() -> None:
    # ── Revert user_portfolios ───────────────────────────────────────────────
    op.drop_column("user_portfolios", "portfolio_type")
    op.drop_column("user_portfolios", "is_default")

    # ── Revert investments ───────────────────────────────────────────────────
    op.drop_index("ix_investment_strategy_id", table_name="investments")
    op.drop_index("ix_investment_source", table_name="investments")
    op.drop_index("ix_investment_user_active", table_name="investments")

    op.drop_column("investments", "is_paper")
    op.drop_column("investments", "broker_position_id")
    op.drop_column("investments", "broker_connection_id")
    op.drop_column("investments", "rl_model_id")
    op.drop_column("investments", "strategy_id")
    op.drop_column("investments", "target_weight")
    op.drop_column("investments", "weight")
    op.drop_column("investments", "unrealized_pnl")
    op.drop_column("investments", "realized_pnl")
    op.drop_column("investments", "cost_basis")
    op.drop_column("investments", "avg_cost")
    op.drop_column("investments", "side")
    op.drop_column("investments", "source")

    # ── Drop enums ───────────────────────────────────────────────────────────
    op.execute("COMMIT")
    op.execute("DROP TYPE IF EXISTS portfoliotype")
    op.execute("DROP TYPE IF EXISTS positionsource")
    op.execute("BEGIN")
