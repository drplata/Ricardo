"""Add ai_company_descriptions table and COMPANY_DESCRIPTION AIRequestType

Revision ID: 038_ai_company_descriptions
Revises: 037_llm_model_selection
Create Date: 2026-03-01

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers
revision = "038_ai_company_descriptions"
down_revision = "037_llm_model_selection"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # -- 1. Extend the airequesttype enum with COMPANY_DESCRIPTION --
    # PostgreSQL requires COMMIT before ALTER TYPE ... ADD VALUE
    op.execute("COMMIT")
    op.execute("ALTER TYPE airequesttype ADD VALUE IF NOT EXISTS 'company_description'")
    op.execute("BEGIN")

    # -- 2. Create ai_company_descriptions table --
    op.create_table(
        "ai_company_descriptions",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("ticker", sa.String(20), nullable=False),
        sa.Column("company_name", sa.String(255), nullable=True),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("source_data", postgresql.JSONB(astext_type=sa.Text()), nullable=True),
        sa.Column("ai_provider", sa.String(20), nullable=False),
        sa.Column("model_used", sa.String(100), nullable=False),
        sa.Column("prompt_tokens", sa.Integer(), nullable=True),
        sa.Column("completion_tokens", sa.Integer(), nullable=True),
        sa.Column("estimated_cost_usd", sa.Numeric(precision=10, scale=6), nullable=True),
        sa.Column("hit_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "generated_at",
            sa.DateTime(timezone=True),
            server_default=sa.text("now()"),
            nullable=False,
        ),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )

    # Indexes
    op.create_index(
        "ix_ai_company_descriptions_ticker",
        "ai_company_descriptions",
        ["ticker"],
        unique=True,
    )
    op.create_index(
        "ix_ai_company_descriptions_expires_at",
        "ai_company_descriptions",
        ["expires_at"],
    )
    op.create_index(
        "ix_company_desc_ticker_expires",
        "ai_company_descriptions",
        ["ticker", "expires_at"],
    )


def downgrade() -> None:
    op.drop_index("ix_company_desc_ticker_expires", table_name="ai_company_descriptions")
    op.drop_index("ix_ai_company_descriptions_expires_at", table_name="ai_company_descriptions")
    op.drop_index("ix_ai_company_descriptions_ticker", table_name="ai_company_descriptions")
    op.drop_table("ai_company_descriptions")
    # Note: PostgreSQL does not support removing enum values in downgrade
