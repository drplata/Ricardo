"""025 — API cost tracking table

Creates the api_cost_tracking table for recording per-call cost
records across all external API providers (data, AI, broker).
Used by the Admin Cost Dashboard to display spending trends.

Revision ID: 025_api_cost_tracking
Revises: 024_signal_distribution_tables
Create Date: 2026-02-20
"""

import sqlalchemy as sa
from alembic import op

revision = "025_api_cost_tracking"
down_revision = "024_signal_distribution_tables"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "api_cost_tracking",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        sa.Column(
            "provider",
            sa.String(50),
            nullable=False,
            comment="fmp | polygon | tiingo | yfinance | gemini | claude | grok | sdlc | snaptrade",
        ),
        sa.Column(
            "call_type",
            sa.String(100),
            nullable=False,
            comment="Endpoint path or model name",
        ),
        sa.Column("tokens_in", sa.Integer(), nullable=True),
        sa.Column("tokens_out", sa.Integer(), nullable=True),
        sa.Column("calls", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("estimated_cost_usd", sa.Numeric(10, 6), nullable=True),
        sa.Column(
            "recorded_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_api_cost_tracking_provider", "api_cost_tracking", ["provider"])
    op.create_index("ix_api_cost_tracking_recorded_at", "api_cost_tracking", ["recorded_at"])
    op.create_index(
        "ix_api_cost_tracking_provider_recorded",
        "api_cost_tracking",
        ["provider", "recorded_at"],
    )


def downgrade() -> None:
    op.drop_table("api_cost_tracking")
