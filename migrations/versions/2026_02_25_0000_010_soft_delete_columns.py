"""010 — Add soft-delete columns to orders and investments (DB-009)

Revision ID: 010_soft_delete_columns
Revises: 009_v7_broker_rebalancing
Create Date: 2026-02-25 00:00:00.000000

Schema changes:
- ALTER orders: ADD is_deleted (BOOLEAN DEFAULT false), deleted_at (TIMESTAMP)
- ALTER investments: ADD is_deleted (BOOLEAN DEFAULT false), deleted_at (TIMESTAMP)
- CREATE indexes: ix_orders_is_deleted, ix_investments_is_deleted

Fixes Sentry issue 94972810:
  ProgrammingError: column orders.is_deleted does not exist
  The Order and Investment SQLAlchemy models defined is_deleted / deleted_at
  columns (DB-009 soft delete pattern), but no migration had been created
  to add them to the actual database tables.
"""

from alembic import op
import sqlalchemy as sa

# revision identifiers
revision = "010_soft_delete_columns"
down_revision = "009_v7_broker_rebalancing"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # ── orders table ─────────────────────────────────────────────────────
    op.add_column(
        "orders",
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "orders",
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_orders_is_deleted", "orders", ["is_deleted"])

    # ── investments table ────────────────────────────────────────────────
    op.add_column(
        "investments",
        sa.Column("is_deleted", sa.Boolean(), nullable=False, server_default=sa.text("false")),
    )
    op.add_column(
        "investments",
        sa.Column("deleted_at", sa.DateTime(), nullable=True),
    )
    op.create_index("ix_investments_is_deleted", "investments", ["is_deleted"])


def downgrade() -> None:
    op.drop_index("ix_investments_is_deleted", table_name="investments")
    op.drop_column("investments", "deleted_at")
    op.drop_column("investments", "is_deleted")

    op.drop_index("ix_orders_is_deleted", table_name="orders")
    op.drop_column("orders", "deleted_at")
    op.drop_column("orders", "is_deleted")
