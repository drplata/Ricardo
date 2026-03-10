"""033: add token_budget column to sdlc_agent_configs

Fixes Sentry STRATEGY-INVESTOR-API-9T — the ORM model defines
``token_budget INTEGER`` but migration 021 never created the column.
Every ``db.query(SDLCAgentConfig).all()`` crashes with:

    ProgrammingError: column sdlc_agent_configs.token_budget does not exist

Uses IF NOT EXISTS via raw SQL for safety.

Revision ID: 033_sdlc_token_budget
Revises: 032_login_attempts
Create Date: 2026-03-27
"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "033_sdlc_token_budget"
down_revision: str | None = "032_login_attempts"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    conn = op.get_bind()
    # Check if column already exists (safe for production)
    exists = conn.execute(
        sa.text(
            "SELECT 1 FROM information_schema.columns "
            "WHERE table_name = 'sdlc_agent_configs' AND column_name = 'token_budget'"
        )
    ).scalar()
    if not exists:
        op.add_column(
            "sdlc_agent_configs",
            sa.Column("token_budget", sa.Integer, nullable=True),
        )


def downgrade() -> None:
    op.drop_column("sdlc_agent_configs", "token_budget")
