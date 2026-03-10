"""026 — Add CRYPTO to strategycategory enum

Adds the 'crypto' value to the PostgreSQL strategycategory enum so
that crypto-focused investment strategies can be stored and queried.

Revision ID: 026_add_crypto_strategy_category
Revises: 025_api_cost_tracking
Create Date: 2026-02-20
"""

from alembic import op

revision = "026_add_crypto_strategy_category"
down_revision = "025_api_cost_tracking"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # PostgreSQL requires explicit ALTER TYPE to add enum values.
    # IF NOT EXISTS prevents failures on re-run.
    op.execute("ALTER TYPE strategycategory ADD VALUE IF NOT EXISTS 'crypto'")


def downgrade() -> None:
    # PostgreSQL does not support removing enum values directly.
    # A full enum recreation would be needed, which is destructive.
    # Leaving as no-op; the extra value is harmless.
    pass
