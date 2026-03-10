"""Add sdlc_audit_reports table and sdlcauditstatus enum, extend sdlctriggersource with 'audit'

Revision ID: 039_sdlc_audit_reports
Revises: 038_ai_company_descriptions
Create Date: 2026-03-01

"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

# revision identifiers
revision = "039_sdlc_audit_reports"
down_revision = "038_ai_company_descriptions"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # -- 1. Extend sdlctriggersource enum with 'audit' --
    op.execute("COMMIT")
    op.execute("ALTER TYPE sdlctriggersource ADD VALUE IF NOT EXISTS 'audit'")
    op.execute("BEGIN")

    # -- 2. Create sdlcauditstatus enum --
    sdlcauditstatus = postgresql.ENUM(
        "running",
        "completed",
        "failed",
        "fix_in_progress",
        "fix_completed",
        name="sdlcauditstatus",
        create_type=False,
    )
    op.execute(
        "CREATE TYPE sdlcauditstatus AS ENUM "
        "('running', 'completed', 'failed', 'fix_in_progress', 'fix_completed')"
    )

    # -- 3. Create sdlc_audit_reports table --
    op.create_table(
        "sdlc_audit_reports",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("report_id", sa.String(36), nullable=False),
        sa.Column(
            "status",
            sdlcauditstatus,
            nullable=False,
            server_default="running",
        ),
        sa.Column("triggered_by", sa.String(100), nullable=True),
        sa.Column(
            "findings",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=False,
            server_default="[]",
        ),
        sa.Column("findings_count", sa.Integer(), nullable=False, server_default="0"),
        sa.Column(
            "delta_vs_previous",
            postgresql.JSONB(astext_type=sa.Text()),
            nullable=True,
        ),
        sa.Column("previous_report_id", sa.String(36), nullable=True),
        sa.Column("fix_task_run_id", sa.String(36), nullable=True),
        sa.Column("fix_instructions", sa.Text(), nullable=True),
        sa.Column("markdown_report", sa.Text(), nullable=True),
        sa.Column("error_message", sa.Text(), nullable=True),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("report_id"),
    )

    # -- 4. Create indexes --
    op.create_index(
        "ix_sdlc_audit_reports_report_id",
        "sdlc_audit_reports",
        ["report_id"],
    )
    op.create_index(
        "ix_sdlc_audit_reports_started",
        "sdlc_audit_reports",
        ["started_at"],
    )
    op.create_index(
        "ix_sdlc_audit_reports_status",
        "sdlc_audit_reports",
        ["status"],
    )


def downgrade() -> None:
    op.drop_table("sdlc_audit_reports")
    op.execute("DROP TYPE IF EXISTS sdlcauditstatus")
    # Note: Cannot remove 'audit' from sdlctriggersource enum in PostgreSQL
    # (ALTER TYPE ... REMOVE VALUE is not supported). Leave it — harmless.
