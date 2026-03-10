"""Phase L: community investing & competitive gaps

- Add columns to custom_strategies: published_at, copied_from_id,
  view_count, copy_count, avg_rating, rating_count
- Create strategy_ratings table
- Create strategy_performance_snapshots table
- Create dividend_reinvestment_configs table
- Create dividend_events table
- Create recurring_investments table

Revision ID: 013
Revises: 012
"""

from alembic import op
import sqlalchemy as sa

revision = "013"
down_revision = "012_strategy_parameters"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── New columns on custom_strategies ──────────────────────────────────
    op.add_column(
        "custom_strategies",
        sa.Column("published_at", sa.DateTime, nullable=True),
    )
    op.add_column(
        "custom_strategies",
        sa.Column(
            "copied_from_id",
            sa.Integer,
            sa.ForeignKey("custom_strategies.id", ondelete="SET NULL"),
            nullable=True,
        ),
    )
    op.add_column(
        "custom_strategies",
        sa.Column("view_count", sa.Integer, server_default="0", nullable=False),
    )
    op.add_column(
        "custom_strategies",
        sa.Column("copy_count", sa.Integer, server_default="0", nullable=False),
    )
    op.add_column(
        "custom_strategies",
        sa.Column("avg_rating", sa.Float, nullable=True),
    )
    op.add_column(
        "custom_strategies",
        sa.Column("rating_count", sa.Integer, server_default="0", nullable=False),
    )

    # ── strategy_ratings ──────────────────────────────────────────────────
    op.create_table(
        "strategy_ratings",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "strategy_id",
            sa.Integer,
            sa.ForeignKey("custom_strategies.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "user_id",
            sa.Integer,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("stars", sa.Integer, nullable=False),
        sa.Column("review_text", sa.String(500), nullable=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        sa.UniqueConstraint("strategy_id", "user_id", name="uq_strategy_rating_user"),
        sa.CheckConstraint("stars >= 1 AND stars <= 5", name="ck_stars_range"),
    )

    # ── strategy_performance_snapshots ────────────────────────────────────
    op.create_table(
        "strategy_performance_snapshots",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "strategy_id",
            sa.Integer,
            sa.ForeignKey("custom_strategies.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column("snapshot_date", sa.Date, nullable=False),
        sa.Column("cumulative_return_pct", sa.Float, nullable=False, server_default="0"),
        sa.Column("daily_return_pct", sa.Float, nullable=True),
        sa.Column("sharpe_ratio", sa.Float, nullable=True),
        sa.Column("max_drawdown_pct", sa.Float, nullable=True),
        sa.Column("portfolio_value", sa.Float, nullable=True),
        sa.Column("holdings_count", sa.Integer, nullable=True),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.UniqueConstraint("strategy_id", "snapshot_date", name="uq_strategy_perf_date"),
        sa.Index("idx_strategy_perf_lookup", "strategy_id", "snapshot_date"),
    )

    # ── dividend_reinvestment_configs ─────────────────────────────────────
    op.create_table(
        "dividend_reinvestment_configs",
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
        sa.Column("is_enabled", sa.Boolean, server_default="true"),
        sa.Column(
            "mode",
            sa.Enum("same_position", "strategy_allocation", name="drip_mode"),
            nullable=False,
            server_default="same_position",
        ),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        sa.UniqueConstraint("user_id", "portfolio_id", name="uq_drip_user_portfolio"),
    )

    # ── dividend_events ───────────────────────────────────────────────────
    op.create_table(
        "dividend_events",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "portfolio_id",
            sa.Integer,
            sa.ForeignKey("user_portfolios.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("ticker", sa.String(20), nullable=False),
        sa.Column("amount", sa.Float, nullable=False),
        sa.Column("shares_held", sa.Float, nullable=True),
        sa.Column("ex_date", sa.Date, nullable=True),
        sa.Column("pay_date", sa.Date, nullable=True),
        sa.Column("reinvested", sa.Boolean, server_default="false"),
        sa.Column("reinvestment_order_id", sa.String(50), nullable=True),
        sa.Column("detected_at", sa.DateTime, server_default=sa.func.now()),
        sa.Index("idx_dividend_user_portfolio", "user_id", "portfolio_id"),
    )

    # ── recurring_investments ─────────────────────────────────────────────
    op.create_table(
        "recurring_investments",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "user_id",
            sa.Integer,
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
            index=True,
        ),
        sa.Column(
            "portfolio_id",
            sa.Integer,
            sa.ForeignKey("user_portfolios.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("strategy_id", sa.Integer, nullable=True),
        sa.Column("amount", sa.Float, nullable=False),
        sa.Column(
            "frequency",
            sa.Enum("weekly", "biweekly", "monthly", name="recurring_frequency"),
            nullable=False,
        ),
        sa.Column("is_active", sa.Boolean, server_default="true"),
        sa.Column("next_execution_date", sa.Date, nullable=False),
        sa.Column("last_executed_at", sa.DateTime, nullable=True),
        sa.Column("total_invested", sa.Float, server_default="0"),
        sa.Column("execution_count", sa.Integer, server_default="0"),
        sa.Column("created_at", sa.DateTime, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime, server_default=sa.func.now()),
        sa.CheckConstraint("amount > 0", name="ck_recurring_amount_positive"),
        sa.Index("idx_recurring_user", "user_id", "is_active"),
        sa.Index("idx_recurring_next_exec", "next_execution_date", "is_active"),
    )


def downgrade() -> None:
    op.drop_table("recurring_investments")
    op.drop_table("dividend_events")
    op.drop_table("dividend_reinvestment_configs")
    op.drop_table("strategy_performance_snapshots")
    op.drop_table("strategy_ratings")

    op.drop_column("custom_strategies", "rating_count")
    op.drop_column("custom_strategies", "avg_rating")
    op.drop_column("custom_strategies", "copy_count")
    op.drop_column("custom_strategies", "view_count")
    op.drop_column("custom_strategies", "copied_from_id")
    op.drop_column("custom_strategies", "published_at")

    # Drop created enums
    sa.Enum(name="drip_mode").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="recurring_frequency").drop(op.get_bind(), checkfirst=True)
