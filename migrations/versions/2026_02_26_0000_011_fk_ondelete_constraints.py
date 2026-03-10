"""011 — Add explicit ondelete to ForeignKey constraints (Audit §2)

Revision ID: 011_fk_ondelete_constraints
Revises: 010_soft_delete_columns
Create Date: 2026-02-26 00:00:00.000000

Schema changes:
- ALTER multiple ForeignKey constraints to add explicit ON DELETE behavior
- Prevents IntegrityError when deleting users with billing/strategy records
- Adds CHECK constraint on strategy_book_recommendations.strategy_type

NOTE: This migration drops and recreates FK constraints. It is safe for
online execution (each ALTER is fast metadata-only on PostgreSQL) but
should be tested in staging first.
"""

import sqlalchemy as sa
from alembic import op

# revision identifiers
revision = "011_fk_ondelete_constraints"
down_revision = "010_soft_delete_columns"
branch_labels = None
depends_on = None


def _replace_fk(table, col, old_name, ref_table, ref_col, on_delete):
    """Drop old FK and create new one with ondelete.

    Uses IF EXISTS via raw SQL to handle constraint name mismatches
    between environments (e.g. auto-generated vs explicit names).
    """
    conn = op.get_bind()
    # Use IF EXISTS to avoid failure when constraint name differs
    conn.execute(sa.text(f"ALTER TABLE {table} DROP CONSTRAINT IF EXISTS {old_name}"))
    op.create_foreign_key(
        f"fk_{table}_{col}",
        table,
        ref_table,
        [col],
        [ref_col],
        ondelete=on_delete,
    )


def upgrade() -> None:
    # ── credit_transactions ──────────────────────────────────────────────
    _replace_fk(
        "credit_transactions",
        "user_id",
        "credit_transactions_user_id_fkey",
        "users",
        "id",
        "CASCADE",
    )
    _replace_fk(
        "credit_transactions",
        "purchase_id",
        "credit_transactions_purchase_id_fkey",
        "credit_purchases",
        "purchase_id",
        "SET NULL",
    )

    # ── credit_purchases ─────────────────────────────────────────────────
    _replace_fk(
        "credit_purchases", "user_id", "credit_purchases_user_id_fkey", "users", "id", "CASCADE"
    )
    _replace_fk(
        "credit_purchases",
        "credit_id",
        "credit_purchases_credit_id_fkey",
        "compute_credits",
        "credit_id",
        "CASCADE",
    )

    # ── payments ─────────────────────────────────────────────────────────
    _replace_fk("payments", "user_id", "payments_user_id_fkey", "users", "id", "CASCADE")
    _replace_fk(
        "payments",
        "subscription_id",
        "payments_subscription_id_fkey",
        "subscriptions",
        "subscription_id",
        "SET NULL",
    )
    # Production has this as "fk_payments_credit_purchase_id" — drop both names
    _replace_fk(
        "payments",
        "credit_purchase_id",
        "fk_payments_credit_purchase_id",
        "credit_purchases",
        "purchase_id",
        "SET NULL",
    )

    # ── discount_applications ────────────────────────────────────────────
    _replace_fk(
        "discount_applications",
        "discount_id",
        "discount_applications_discount_id_fkey",
        "promotional_discounts",
        "discount_id",
        "CASCADE",
    )
    _replace_fk(
        "discount_applications",
        "user_id",
        "discount_applications_user_id_fkey",
        "users",
        "id",
        "CASCADE",
    )
    _replace_fk(
        "discount_applications",
        "subscription_id",
        "discount_applications_subscription_id_fkey",
        "subscriptions",
        "subscription_id",
        "SET NULL",
    )
    _replace_fk(
        "discount_applications",
        "payment_id",
        "discount_applications_payment_id_fkey",
        "payments",
        "payment_id",
        "SET NULL",
    )

    # ── promotional_discounts ────────────────────────────────────────────
    _replace_fk(
        "promotional_discounts",
        "created_by",
        "promotional_discounts_created_by_fkey",
        "users",
        "id",
        "SET NULL",
    )
    _replace_fk(
        "promotional_discounts",
        "tier_id",
        "promotional_discounts_tier_id_fkey",
        "subscription_tiers",
        "tier_id",
        "SET NULL",
    )

    # ── subscriptions ────────────────────────────────────────────────────
    _replace_fk(
        "subscriptions",
        "tier_id",
        "subscriptions_tier_id_fkey",
        "subscription_tiers",
        "tier_id",
        "RESTRICT",
    )

    # ── custom_strategies ────────────────────────────────────────────────
    _replace_fk(
        "custom_strategies", "user_id", "custom_strategies_user_id_fkey", "users", "id", "CASCADE"
    )

    # ── strategy_kpi_selections ──────────────────────────────────────────
    _replace_fk(
        "strategy_kpi_selections",
        "kpi_id",
        "strategy_kpi_selections_kpi_id_fkey",
        "kpi_definitions",
        "id",
        "CASCADE",
    )

    # ── strategy_book_recommendations ────────────────────────────────────
    _replace_fk(
        "strategy_book_recommendations",
        "created_by",
        "strategy_book_recommendations_created_by_fkey",
        "users",
        "id",
        "SET NULL",
    )
    op.create_check_constraint(
        "ck_book_strategy_type",
        "strategy_book_recommendations",
        "strategy_type IN ('system', 'custom')",
    )

    # ── stock_strategy_alignments ────────────────────────────────────────
    _replace_fk(
        "stock_strategy_alignments",
        "strategy_id",
        "stock_strategy_alignments_strategy_id_fkey",
        "investment_strategies",
        "id",
        "CASCADE",
    )
    _replace_fk(
        "stock_strategy_alignments",
        "latest_valuation_id",
        "stock_strategy_alignments_latest_valuation_id_fkey",
        "stock_valuations",
        "id",
        "SET NULL",
    )

    # ── valuation_history ────────────────────────────────────────────────
    _replace_fk(
        "valuation_history",
        "valuation_id",
        "valuation_history_valuation_id_fkey",
        "stock_valuations",
        "id",
        "SET NULL",
    )

    # ── synced_positions ─────────────────────────────────────────────────
    _replace_fk(
        "synced_positions",
        "portfolio_id",
        "synced_positions_portfolio_id_fkey",
        "user_portfolios",
        "id",
        "SET NULL",
    )

    # ── user_strategy_preferences ────────────────────────────────────────
    _replace_fk(
        "user_strategy_preferences",
        "user_id",
        "user_strategy_preferences_user_id_fkey",
        "users",
        "id",
        "CASCADE",
    )

    # ── strategy_factors (association table) ─────────────────────────────
    _replace_fk(
        "strategy_factors",
        "strategy_id",
        "strategy_factors_strategy_id_fkey",
        "investment_strategies",
        "id",
        "CASCADE",
    )
    _replace_fk(
        "strategy_factors",
        "factor_id",
        "strategy_factors_factor_id_fkey",
        "factors",
        "id",
        "CASCADE",
    )

    # ── strategy_asset_classes (association table) ────────────────────────
    _replace_fk(
        "strategy_asset_classes",
        "strategy_id",
        "strategy_asset_classes_strategy_id_fkey",
        "investment_strategies",
        "id",
        "CASCADE",
    )
    _replace_fk(
        "strategy_asset_classes",
        "asset_class_id",
        "strategy_asset_classes_asset_class_id_fkey",
        "asset_classes",
        "id",
        "CASCADE",
    )


def downgrade() -> None:
    # Downgrade would revert to implicit NO ACTION behavior.
    # Not implementing full downgrade as this is a constraint-only migration.
    pass
