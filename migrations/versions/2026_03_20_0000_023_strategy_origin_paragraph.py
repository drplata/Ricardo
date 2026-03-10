"""023 — Add origin_paragraph to investment_strategies

Adds the origin_paragraph TEXT column to investment_strategies.
This column stores the intellectual heritage / origin history
for each strategy (displayed on the strategy detail page).

Revision ID: 023_origin_paragraph
Revises: 022_user_alerts
Create Date: 2026-02-20
"""

import sqlalchemy as sa
from alembic import op

revision = "023_origin_paragraph"
down_revision = "022_user_alerts"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "investment_strategies",
        sa.Column("origin_paragraph", sa.Text(), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("investment_strategies", "origin_paragraph")
