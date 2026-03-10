"""Add per-provider model selection columns to ai_provider_config.

Revision ID: 037_llm_model_selection
Revises: 036_index_constituents_cache
Create Date: 2026-03-01
"""

import sqlalchemy as sa
from alembic import op

# revision identifiers
revision = "037_llm_model_selection"
down_revision = "036_index_constituents_cache"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column(
        "ai_provider_config",
        sa.Column("gemini_model", sa.String(100), nullable=True),
    )
    op.add_column(
        "ai_provider_config",
        sa.Column("claude_model", sa.String(100), nullable=True),
    )
    op.add_column(
        "ai_provider_config",
        sa.Column("grok_model", sa.String(100), nullable=True),
    )


def downgrade() -> None:
    op.drop_column("ai_provider_config", "grok_model")
    op.drop_column("ai_provider_config", "claude_model")
    op.drop_column("ai_provider_config", "gemini_model")
