"""Create robo-advisor profile and regime snapshot tables.

Revision ID: 035_robo_advisor_tables
Revises: 034_indicator_alert_types
Create Date: 2026-03-28 00:00:01.000000
"""

import sqlalchemy as sa
from alembic import op

# revision identifiers
revision = "035_robo_advisor_tables"
down_revision = "034_indicator_alert_types"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── robo_advisor_profiles ───────────────────────────────────────────
    op.create_table(
        "robo_advisor_profiles",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column("risk_scale", sa.Float(), nullable=False, server_default="1.0"),
        sa.Column(
            "rebalance_frequency",
            sa.String(20),
            nullable=False,
            server_default="monthly",
        ),
        sa.Column("drift_threshold", sa.Float(), nullable=False, server_default="0.05"),
        sa.Column("auto_rebalance", sa.Boolean(), nullable=False, server_default="false"),
        sa.Column("asset_constraints", sa.JSON(), nullable=True),
        sa.Column("excluded_symbols", sa.JSON(), nullable=True),
        sa.Column("benchmark_symbol", sa.String(20), nullable=False, server_default="SPY"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_robo_profile_user", "robo_advisor_profiles", ["user_id"])

    # ── regime_snapshots ────────────────────────────────────────────────
    op.create_table(
        "regime_snapshots",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer(),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "portfolio_id",
            sa.Integer(),
            sa.ForeignKey("user_portfolios.id", ondelete="SET NULL"),
            nullable=True,
        ),
        # Regime detection
        sa.Column("regime", sa.String(30), nullable=False),
        sa.Column("probability", sa.Float(), nullable=False),
        sa.Column("risk_adjustment", sa.Float(), nullable=False),
        # Regime metrics
        sa.Column("avg_return", sa.Float(), nullable=True),
        sa.Column("volatility", sa.Float(), nullable=True),
        sa.Column("sharpe_ratio", sa.Float(), nullable=True),
        sa.Column("max_drawdown", sa.Float(), nullable=True),
        # Transition forecast
        sa.Column("likely_next_regime", sa.String(30), nullable=True),
        sa.Column("transition_probability", sa.Float(), nullable=True),
        # Allocation
        sa.Column("raw_allocation", sa.JSON(), nullable=True),
        sa.Column("adjusted_allocation", sa.JSON(), nullable=True),
        # Context
        sa.Column("benchmark_symbol", sa.String(20), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column(
            "detected_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )
    op.create_index("ix_regime_snap_user", "regime_snapshots", ["user_id"])
    op.create_index("ix_regime_snap_portfolio", "regime_snapshots", ["portfolio_id"])
    op.create_index("ix_regime_snap_user_date", "regime_snapshots", ["user_id", "detected_at"])


def downgrade() -> None:
    op.drop_table("regime_snapshots")
    op.drop_table("robo_advisor_profiles")
