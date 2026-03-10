"""Add dispute and payment type fields to payments table

Revision ID: add_payment_dispute_fields
Revises:
Create Date: 2026-02-02

This migration adds:
- payment_type field for distinguishing subscription vs credit purchase payments
- credit_purchase_id foreign key
- dispute tracking fields for Stripe disputes
"""

from alembic import op
import sqlalchemy as sa


# revision identifiers, used by Alembic.
revision = "add_payment_dispute_fields"
down_revision = "003_user_jurisdiction"  # Previous migration in chain
branch_labels = None
depends_on = None


def upgrade():
    """Add new columns to payments table."""
    # Add payment_type column
    op.add_column("payments", sa.Column("payment_type", sa.String(50), nullable=True))
    op.execute("UPDATE payments SET payment_type = 'subscription' WHERE payment_type IS NULL")

    # Add credit_purchase_id foreign key
    op.add_column("payments", sa.Column("credit_purchase_id", sa.Integer(), nullable=True))
    op.create_foreign_key(
        "fk_payments_credit_purchase_id",
        "payments",
        "credit_purchases",
        ["credit_purchase_id"],
        ["purchase_id"],
    )

    # Add dispute tracking columns
    op.add_column("payments", sa.Column("dispute_id", sa.String(255), nullable=True))
    op.add_column("payments", sa.Column("dispute_status", sa.String(50), nullable=True))
    op.add_column("payments", sa.Column("dispute_reason", sa.String(100), nullable=True))
    op.add_column("payments", sa.Column("dispute_created_at", sa.DateTime(), nullable=True))
    op.add_column("payments", sa.Column("dispute_evidence_due_by", sa.DateTime(), nullable=True))

    # Create indexes
    op.create_index("ix_payments_credit_purchase_id", "payments", ["credit_purchase_id"])
    op.create_index("ix_payments_payment_type", "payments", ["payment_type"])
    op.create_index("ix_payments_dispute_id", "payments", ["dispute_id"])


def downgrade():
    """Remove the added columns."""
    # Drop indexes
    op.drop_index("ix_payments_dispute_id", table_name="payments")
    op.drop_index("ix_payments_payment_type", table_name="payments")
    op.drop_index("ix_payments_credit_purchase_id", table_name="payments")

    # Drop foreign key
    op.drop_constraint("fk_payments_credit_purchase_id", "payments", type_="foreignkey")

    # Drop columns
    op.drop_column("payments", "dispute_evidence_due_by")
    op.drop_column("payments", "dispute_created_at")
    op.drop_column("payments", "dispute_reason")
    op.drop_column("payments", "dispute_status")
    op.drop_column("payments", "dispute_id")
    op.drop_column("payments", "credit_purchase_id")
    op.drop_column("payments", "payment_type")
