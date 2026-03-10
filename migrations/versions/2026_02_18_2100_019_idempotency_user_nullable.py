"""Fix idempotency_keys.user_id nullable for unauthenticated requests.

The middleware hashes the Authorization header as a fallback user identifier,
but this can't be stored as a FK to users.id.  Making the column nullable
allows idempotent protection for unauthenticated endpoints (webhooks, etc.).

Revision ID: 019_idempotency_user_nullable
Revises: 018_jsonb_numeric
Create Date: 2026-02-18

"""

from alembic import op
import sqlalchemy as sa

revision = "019_idempotency_user_nullable"
down_revision = "018_jsonb_numeric"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.alter_column(
        "idempotency_keys",
        "user_id",
        existing_type=sa.Integer(),
        nullable=True,
    )


def downgrade() -> None:
    # Delete rows with NULL user_id before making non-nullable
    op.execute("DELETE FROM idempotency_keys WHERE user_id IS NULL")
    op.alter_column(
        "idempotency_keys",
        "user_id",
        existing_type=sa.Integer(),
        nullable=False,
    )
