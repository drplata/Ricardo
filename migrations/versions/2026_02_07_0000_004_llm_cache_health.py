"""Add LLM response cache and provider health log tables

Revision ID: 004_llm_cache_health
Revises: 003_user_jurisdiction
Create Date: 2026-02-07

New tables:
- llm_response_cache: Cached LLM responses with TTL-based expiry
- llm_provider_health_logs: Provider success/failure tracking
"""

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql


# revision identifiers
revision = "004_llm_cache_health"
down_revision = "003_user_jurisdiction"
branch_labels = None
depends_on = None


def upgrade() -> None:
    """Create LLM response cache and provider health tables."""

    # =========================================================================
    # LLM Response Cache
    # =========================================================================
    op.create_table(
        "llm_response_cache",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        # Cache keys
        sa.Column("prompt_hash", sa.String(64), nullable=False, index=True),
        sa.Column("feature_type", sa.String(50), nullable=False, index=True),
        sa.Column("context_hash", sa.String(64), nullable=True),
        # Original prompt (truncated for debugging)
        sa.Column("prompt_text", sa.Text(), nullable=True),
        # Response data
        sa.Column("response_text", sa.Text(), nullable=False),
        sa.Column("response_structured", sa.JSON(), nullable=True),
        # Provider info
        sa.Column("provider_used", sa.String(20), nullable=False),
        sa.Column("model_used", sa.String(50), nullable=False),
        # Performance metrics
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        sa.Column("prompt_tokens", sa.Integer(), nullable=True),
        sa.Column("completion_tokens", sa.Integer(), nullable=True),
        sa.Column("total_tokens", sa.Integer(), nullable=True),
        sa.Column("estimated_cost_usd", sa.Float(), nullable=True),
        # Cache metadata
        sa.Column("hit_count", sa.Integer(), default=0, server_default="0"),
        sa.Column("cache_ttl_seconds", sa.Integer(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False, index=True),
        sa.Column("last_accessed_at", sa.DateTime(timezone=True), nullable=True),
        # Timestamps
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )

    # Composite index for cache lookups
    op.create_index(
        "ix_llm_cache_lookup",
        "llm_response_cache",
        ["prompt_hash", "feature_type", "context_hash"],
        unique=False,
    )

    # =========================================================================
    # LLM Provider Health Logs
    # =========================================================================
    op.create_table(
        "llm_provider_health_logs",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=True),
        # Provider info
        sa.Column("provider_name", sa.String(20), nullable=False, index=True),
        sa.Column("model", sa.String(50), nullable=True),
        # Result
        sa.Column("is_success", sa.Boolean(), nullable=False),
        sa.Column("latency_ms", sa.Integer(), nullable=True),
        # Error details (only on failure)
        sa.Column("error_type", sa.String(100), nullable=True),
        sa.Column("error_message", sa.String(500), nullable=True),
        # Token usage
        sa.Column("tokens_used", sa.Integer(), nullable=True),
        # Timestamp
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            server_default=sa.func.now(),
            nullable=False,
            index=True,
        ),
    )

    # Index for recent-failures queries (provider health dashboard)
    op.create_index(
        "ix_health_provider_time",
        "llm_provider_health_logs",
        ["provider_name", "created_at"],
        unique=False,
    )


def downgrade() -> None:
    """Remove LLM cache and health tables."""
    op.drop_index("ix_health_provider_time", table_name="llm_provider_health_logs")
    op.drop_table("llm_provider_health_logs")

    op.drop_index("ix_llm_cache_lookup", table_name="llm_response_cache")
    op.drop_table("llm_response_cache")
