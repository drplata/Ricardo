"""Add composite indexes for common query patterns.

Revision ID: 028_composite_indexes
Revises: 027_fk_indexes_tz_fix
Create Date: 2026-03-24 00:01:00.000000
"""

from alembic import op

# revision identifiers
revision = "028_composite_indexes"
down_revision = "027_fk_indexes_tz_fix"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Subscription user+status for quick active-subscription lookup
    op.create_index(
        "ix_subscriptions_user_status",
        "subscriptions",
        ["user_id", "status"],
    )

    # Credit transaction user+type+date for dashboard filtering
    op.create_index(
        "ix_credit_transactions_user_type_date",
        "credit_transactions",
        ["user_id", "transaction_type", "created_at"],
    )

    # Investment portfolio+ticker+soft-delete for active holdings filter
    op.create_index(
        "ix_investment_portfolio_ticker_deleted",
        "investments",
        ["portfolio_id", "ticker", "is_deleted"],
    )

    # Paper trading order account+ticker+status for ticker-specific queries
    op.create_index(
        "ix_paper_order_account_ticker_status",
        "paper_trading_orders",
        ["account_id", "ticker", "status"],
    )

    # Rebalance action user+status+date for audit log filtering
    op.create_index(
        "ix_rebalance_action_user_status_date",
        "rebalance_actions",
        ["user_id", "status", "created_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_rebalance_action_user_status_date", table_name="rebalance_actions")
    op.drop_index("ix_paper_order_account_ticker_status", table_name="paper_trading_orders")
    op.drop_index("ix_investment_portfolio_ticker_deleted", table_name="investments")
    op.drop_index("ix_credit_transactions_user_type_date", table_name="credit_transactions")
    op.drop_index("ix_subscriptions_user_status", table_name="subscriptions")
