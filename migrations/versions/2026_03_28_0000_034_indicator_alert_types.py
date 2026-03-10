"""Add technical indicator alert types to alerttype enum.

Revision ID: 034_indicator_alert_types
Revises: 033_sdlc_token_budget
Create Date: 2026-03-28 00:00:00.000000
"""

from alembic import op

# revision identifiers
revision = "034_indicator_alert_types"
down_revision = "033_sdlc_token_budget"
branch_labels = None
depends_on = None

# New enum values for technical indicator alerts
_NEW_VALUES = [
    "rsi_above",
    "rsi_below",
    "macd_crossover",
    "sma_cross_above",
    "sma_cross_below",
    "bollinger_upper",
    "bollinger_lower",
]


def upgrade() -> None:
    # ALTER TYPE ... ADD VALUE cannot run inside a transaction in PostgreSQL.
    # Alembic wraps each migration in a transaction, so we must commit
    # the current transaction first, add the values, then start a new one.
    op.execute("COMMIT")
    for value in _NEW_VALUES:
        op.execute(f"ALTER TYPE alerttype ADD VALUE IF NOT EXISTS '{value}'")
    # Re-open a transaction so Alembic's post-migration bookkeeping works.
    op.execute("BEGIN")


def downgrade() -> None:
    # PostgreSQL does not support removing values from an existing enum type.
    # A full downgrade would require:
    #   1. Rename the old type
    #   2. Create a new type without the new values
    #   3. ALTER COLUMN ... TYPE new_type USING ...
    #   4. DROP the old type
    # This is destructive and rarely needed, so we leave it as a no-op.
    pass
