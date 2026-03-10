"""Create persistent cache table for index constituents.

Index membership (S&P 500, NASDAQ 100, Dow Jones) changes only during
quarterly rebalances.  Caching the full constituent list in PostgreSQL
lets the heatmap endpoint survive transient FMP outages without any
user-visible impact.

Revision ID: 036_index_constituents_cache
Revises: 035_robo_advisor_tables
Create Date: 2026-03-28 00:00:02.000000
"""

import sqlalchemy as sa
from alembic import op

# revision identifiers
revision = "036_index_constituents_cache"
down_revision = "035_robo_advisor_tables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "index_constituents_cache",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "index_name",
            sa.String(30),
            nullable=False,
            unique=True,
            comment="sp500, nasdaq, dowjones",
        ),
        sa.Column(
            "constituents",
            sa.JSON(),
            nullable=False,
            comment="Full constituent list from FMP",
        ),
        sa.Column("stock_count", sa.Integer(), nullable=False, default=0),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
        ),
    )


def downgrade() -> None:
    op.drop_table("index_constituents_cache")
