"""Phase L extensions: strategy clone tracking + cash sweep ledger

Adds:
- strategy_clones table — tracks which strategy was cloned by whom
- cash_sweep_configs table — per-portfolio sweep of uninvested cash (L.3.3)

Revision ID: 016
Revises: 015
"""

import sqlalchemy as sa
from alembic import op

revision = "016"
down_revision = "015"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── strategy_clones ───────────────────────────────────────────────────
    op.create_table(
        "strategy_clones",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "original_strategy_id",
            sa.Integer,
            sa.ForeignKey("custom_strategies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "cloned_strategy_id",
            sa.Integer,
            sa.ForeignKey("custom_strategies.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Integer,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
    )
    op.create_index("ix_strategy_clones_original", "strategy_clones", ["original_strategy_id"])
    op.create_index("ix_strategy_clones_user", "strategy_clones", ["user_id"])

    # ── cash_sweep_configs ────────────────────────────────────────────────
    op.create_table(
        "cash_sweep_configs",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "portfolio_id",
            sa.Integer,
            sa.ForeignKey("user_portfolios.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("is_enabled", sa.Boolean, server_default="false"),
        sa.Column(
            "sweep_target",
            sa.String(30),
            nullable=False,
            server_default="money_market",
        ),
        sa.Column("min_cash_balance", sa.Float, server_default="100"),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "portfolio_id", name="uq_cash_sweep_user_portfolio"),
    )


def downgrade() -> None:
    op.drop_table("cash_sweep_configs")
    op.drop_table("strategy_clones")
