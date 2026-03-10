"""GDPR + Float→Numeric batch: signal FK ondelete, remaining monetary columns.

Changes:
  1. community_signals.leader_user_id  — add ON DELETE CASCADE
  2. signal_follows.follower_user_id   — add ON DELETE CASCADE
  3. 19 monetary Float columns → Numeric(14,4) or Numeric(10,6) (costs in USD)

Revision ID: 020_gdpr_float_to_numeric
Revises: 019_idempotency_user_nullable
Create Date: 2026-02-18

"""

from alembic import op
import sqlalchemy as sa

revision = "020_gdpr_float_to_numeric"
down_revision = "019_idempotency_user_nullable"
branch_labels = None
depends_on = None


# ---- helpers ----

def _replace_fk(table: str, column: str, ref: str, old_ondelete: str | None, new_ondelete: str):
    """Drop an FK and recreate with a new ondelete rule."""
    # Naming convention: fk_<table>_<column>_<ref_table>
    fk_name = f"fk_{table}_{column}_{ref.split('.')[0]}"
    op.drop_constraint(fk_name, table, type_="foreignkey")
    op.create_foreign_key(fk_name, table, ref.split(".")[0], [column], [ref.split(".")[1]], ondelete=new_ondelete)


def _to_numeric(table: str, column: str, precision: int = 14, scale: int = 4):
    """Alter a Float column to Numeric(precision, scale)."""
    op.alter_column(
        table,
        column,
        existing_type=sa.Float(),
        type_=sa.Numeric(precision=precision, scale=scale),
        existing_nullable=True,
        postgresql_using=f"{column}::numeric({precision},{scale})",
    )


def _to_float(table: str, column: str):
    """Revert a Numeric column back to Float."""
    op.alter_column(
        table,
        column,
        existing_type=sa.Numeric(),
        type_=sa.Float(),
        existing_nullable=True,
        postgresql_using=f"{column}::double precision",
    )


def upgrade() -> None:
    # ---- 1. Signal FK ondelete CASCADE ----
    # community_signals.leader_user_id
    op.drop_constraint(
        None, "community_signals", type_="foreignkey",
    )
    op.create_foreign_key(
        "fk_community_signals_leader_user_id_users",
        "community_signals", "users",
        ["leader_user_id"], ["id"],
        ondelete="CASCADE",
    )
    # signal_follows.follower_user_id
    op.drop_constraint(
        None, "signal_follows", type_="foreignkey",
    )
    op.create_foreign_key(
        "fk_signal_follows_follower_user_id_users",
        "signal_follows", "users",
        ["follower_user_id"], ["id"],
        ondelete="CASCADE",
    )

    # ---- 2. Float → Numeric for monetary columns ----
    # users
    op.alter_column(
        "users", "default_capital",
        existing_type=sa.Float(),
        type_=sa.Numeric(precision=14, scale=4),
        existing_nullable=True,
        postgresql_using="default_capital::numeric(14,4)",
    )

    # strategy_performance_snapshots
    _to_numeric("strategy_performance_snapshots", "portfolio_value")

    # dividend_events
    op.alter_column(
        "dividend_events", "amount",
        existing_type=sa.Float(),
        type_=sa.Numeric(precision=14, scale=4),
        existing_nullable=False,
        postgresql_using="amount::numeric(14,4)",
    )

    # recurring_investments
    op.alter_column(
        "recurring_investments", "amount",
        existing_type=sa.Float(),
        type_=sa.Numeric(precision=14, scale=4),
        existing_nullable=False,
        postgresql_using="amount::numeric(14,4)",
    )
    _to_numeric("recurring_investments", "total_invested")

    # cash_sweep_configs
    _to_numeric("cash_sweep_configs", "min_cash_balance")

    # ops_kpi_snapshots
    _to_numeric("ops_kpi_snapshots", "avg_profit")
    _to_numeric("ops_kpi_snapshots", "avg_loss")
    _to_numeric("ops_kpi_snapshots", "total_pnl")

    # feature_recommendations
    _to_numeric("feature_recommendations", "estimated_roi")
    _to_numeric("feature_recommendations", "estimated_dev_cost")
    _to_numeric("feature_recommendations", "actual_roi")

    # ai_analysis_reports
    _to_numeric("ai_analysis_reports", "total_roi_generated")

    # recommendation_impact
    _to_numeric("recommendation_impact", "estimated_cost")
    _to_numeric("recommendation_impact", "estimated_value")
    _to_numeric("recommendation_impact", "actual_roi")

    # ai_responses
    _to_numeric("ai_responses", "estimated_cost_usd", precision=10, scale=6)

    # llm_response_cache
    _to_numeric("llm_response_cache", "estimated_cost_usd", precision=10, scale=6)

    # signal_follows
    _to_numeric("signal_follows", "execution_price")


def downgrade() -> None:
    # ---- Revert FK to no ondelete ----
    op.drop_constraint(
        "fk_community_signals_leader_user_id_users",
        "community_signals", type_="foreignkey",
    )
    op.create_foreign_key(
        None, "community_signals", "users",
        ["leader_user_id"], ["id"],
    )
    op.drop_constraint(
        "fk_signal_follows_follower_user_id_users",
        "signal_follows", type_="foreignkey",
    )
    op.create_foreign_key(
        None, "signal_follows", "users",
        ["follower_user_id"], ["id"],
    )

    # ---- Revert Numeric → Float ----
    op.alter_column(
        "users", "default_capital",
        existing_type=sa.Numeric(),
        type_=sa.Float(),
        existing_nullable=True,
        postgresql_using="default_capital::double precision",
    )
    _to_float("strategy_performance_snapshots", "portfolio_value")

    op.alter_column(
        "dividend_events", "amount",
        existing_type=sa.Numeric(),
        type_=sa.Float(),
        existing_nullable=False,
        postgresql_using="amount::double precision",
    )
    op.alter_column(
        "recurring_investments", "amount",
        existing_type=sa.Numeric(),
        type_=sa.Float(),
        existing_nullable=False,
        postgresql_using="amount::double precision",
    )
    _to_float("recurring_investments", "total_invested")
    _to_float("cash_sweep_configs", "min_cash_balance")
    _to_float("ops_kpi_snapshots", "avg_profit")
    _to_float("ops_kpi_snapshots", "avg_loss")
    _to_float("ops_kpi_snapshots", "total_pnl")
    _to_float("feature_recommendations", "estimated_roi")
    _to_float("feature_recommendations", "estimated_dev_cost")
    _to_float("feature_recommendations", "actual_roi")
    _to_float("ai_analysis_reports", "total_roi_generated")
    _to_float("recommendation_impact", "estimated_cost")
    _to_float("recommendation_impact", "estimated_value")
    _to_float("recommendation_impact", "actual_roi")
    _to_float("ai_responses", "estimated_cost_usd")
    _to_float("llm_response_cache", "estimated_cost_usd")
    _to_float("signal_follows", "execution_price")
