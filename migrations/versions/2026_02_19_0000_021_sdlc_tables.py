"""021 — SDLC agentic system tables

Adds five new tables for the autonomous SDLC control plane:
    - sdlc_memories       : persistent knowledge base with PostgreSQL FTS
    - sdlc_task_runs      : orchestration run audit trail
    - sdlc_agent_runs     : per-agent invocation log (includes self-assessment JSONB)
    - sdlc_patterns       : recurring pattern alerts
    - sdlc_agent_configs  : evolving agent system prompts

PostgreSQL-specific features:
    - GIN index on sdlc_memories.keywords (TSVECTOR) for full-text search
    - PostgreSQL trigger: sdlc_memories_keywords_update maintains the tsvector
      column automatically on INSERT and UPDATE
    - All enums created explicitly before table creation for clean downgrade

Revision ID: 021_sdlc_tables
Revises: 020_gdpr_float_to_numeric
Create Date: 2026-02-19 00:00:00.000000
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "021_sdlc_tables"
down_revision = "020_gdpr_float_to_numeric"
branch_labels = None
depends_on = None


# =============================================================================
# ENUM HELPERS
# =============================================================================

_ENUMS = [
    (
        "sdlcmemorytype",
        [
            "architectural_decision",
            "bug_fix",
            "code_review",
            "deployment_outcome",
            "security_finding",
            "compliance_finding",
            "performance_improvement",
        ],
    ),
    ("sdlctriggersource", ["github", "sentry", "cli", "scheduled"]),
    ("sdlcdeploydecision", ["approved", "hold", "aborted", "rolled_back", "dry_run"]),
    (
        "sdlcpatterntype",
        [
            "recurring_bug",
            "deployment_risk",
            "test_gap",
            "security_smell",
            "compliance_gap",
            "performance_antipattern",
        ],
    ),
    ("sdlcseverity", ["critical", "high", "medium", "low", "info"]),
]


def _create_enums():
    conn = op.get_bind()
    for name, values in _ENUMS:
        exists = conn.execute(
            sa.text("SELECT 1 FROM pg_type WHERE typname = :n"), {"n": name}
        ).scalar()
        if not exists:
            quoted = ", ".join(f"'{v}'" for v in values)
            conn.execute(sa.text(f"CREATE TYPE {name} AS ENUM ({quoted})"))


def _drop_enums():
    conn = op.get_bind()
    for name, _ in reversed(_ENUMS):
        conn.execute(sa.text(f"DROP TYPE IF EXISTS {name}"))


# =============================================================================
# UPGRADE
# =============================================================================


def upgrade() -> None:
    _create_enums()

    # ------------------------------------------------------------------
    # sdlc_memories
    # ------------------------------------------------------------------
    op.create_table(
        "sdlc_memories",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "memory_type", postgresql.ENUM(name="sdlcmemorytype", create_type=False), nullable=False
        ),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("content", sa.Text, nullable=False),
        sa.Column("tags", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("keywords_raw", sa.Text, nullable=True),
        sa.Column("pattern_count", sa.Integer, nullable=False, server_default="1"),
        sa.Column("is_pattern_alert", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("relevance_score", sa.Numeric(5, 4), nullable=False, server_default="1.0"),
        sa.Column("source_agent", sa.String(50), nullable=True),
        sa.Column("source_run_id", sa.String(36), nullable=True),
        sa.Column("is_deleted", sa.Boolean, nullable=False, server_default="false"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    # Add TSVECTOR keywords column (PostgreSQL-specific)
    op.execute("ALTER TABLE sdlc_memories ADD COLUMN keywords TSVECTOR")
    op.create_index("ix_sdlc_memories_memory_type", "sdlc_memories", ["memory_type"])
    op.create_index("ix_sdlc_memories_is_pattern_alert", "sdlc_memories", ["is_pattern_alert"])
    op.create_index("ix_sdlc_memories_is_deleted", "sdlc_memories", ["is_deleted"])
    op.create_index("ix_sdlc_memories_source_run_id", "sdlc_memories", ["source_run_id"])
    op.create_index(
        "ix_sdlc_memories_relevance", "sdlc_memories", ["relevance_score", "is_deleted"]
    )
    op.create_index("ix_sdlc_memories_type_tags", "sdlc_memories", ["memory_type", "is_deleted"])
    # GIN index for full-text search
    op.execute("CREATE INDEX ix_sdlc_memories_keywords_gin ON sdlc_memories USING GIN (keywords)")
    # PostgreSQL trigger: auto-update keywords TSVECTOR on INSERT/UPDATE
    op.execute("""
        CREATE OR REPLACE FUNCTION sdlc_memories_keywords_trigger()
        RETURNS trigger AS $$
        BEGIN
            NEW.keywords := to_tsvector('english',
                coalesce(NEW.title, '') || ' ' ||
                coalesce(NEW.keywords_raw, '') || ' ' ||
                coalesce(NEW.content, '')
            );
            RETURN NEW;
        END;
        $$ LANGUAGE plpgsql;
    """)
    op.execute("""
        CREATE TRIGGER sdlc_memories_keywords_update
        BEFORE INSERT OR UPDATE ON sdlc_memories
        FOR EACH ROW EXECUTE FUNCTION sdlc_memories_keywords_trigger();
    """)

    # ------------------------------------------------------------------
    # sdlc_task_runs
    # ------------------------------------------------------------------
    op.create_table(
        "sdlc_task_runs",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("run_id", sa.String(36), nullable=False, unique=True),
        sa.Column(
            "trigger_source",
            postgresql.ENUM(name="sdlctriggersource", create_type=False),
            nullable=False,
        ),
        sa.Column("trigger_payload", postgresql.JSONB, nullable=True),
        sa.Column("task_description", sa.Text, nullable=True),
        sa.Column("opus_plan", postgresql.JSONB, nullable=True),
        sa.Column("final_outcome", postgresql.JSONB, nullable=True),
        sa.Column(
            "deploy_decision",
            postgresql.ENUM(name="sdlcdeploydecision", create_type=False),
            nullable=True,
        ),
        sa.Column("git_branch", sa.String(255), nullable=True),
        sa.Column("git_commit_sha", sa.String(40), nullable=True),
        sa.Column("total_tokens_used", sa.Integer, nullable=True),
        sa.Column("total_cost_usd", sa.Numeric(14, 4), nullable=True),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_sdlc_task_runs_run_id", "sdlc_task_runs", ["run_id"])
    op.create_index("ix_sdlc_task_runs_started", "sdlc_task_runs", ["started_at"])

    # ------------------------------------------------------------------
    # sdlc_agent_runs
    # ------------------------------------------------------------------
    op.create_table(
        "sdlc_agent_runs",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "task_run_id",
            sa.Integer,
            sa.ForeignKey("sdlc_task_runs.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("agent_name", sa.String(50), nullable=False),
        sa.Column("model_used", sa.String(50), nullable=False),
        sa.Column("invocation_number", sa.Integer, nullable=False, server_default="1"),
        sa.Column("input_tokens", sa.Integer, nullable=True),
        sa.Column("output_tokens", sa.Integer, nullable=True),
        sa.Column("cost_usd", sa.Numeric(14, 6), nullable=True),
        sa.Column("memories_injected", postgresql.JSONB, nullable=True),
        sa.Column("self_assessment", postgresql.JSONB, nullable=True),
        sa.Column("tools_called", postgresql.JSONB, nullable=True),
        sa.Column("full_prompt", sa.Text, nullable=True),
        sa.Column("full_output", sa.Text, nullable=True),
        sa.Column("success", sa.Boolean, nullable=False, server_default="true"),
        sa.Column("error_message", sa.Text, nullable=True),
        sa.Column(
            "started_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
    )
    op.create_index("ix_sdlc_agent_runs_task_run_id", "sdlc_agent_runs", ["task_run_id"])
    op.create_index("ix_sdlc_agent_runs_agent_name", "sdlc_agent_runs", ["agent_name"])
    op.create_index(
        "ix_sdlc_agent_runs_agent_success", "sdlc_agent_runs", ["agent_name", "success"]
    )
    op.create_index("ix_sdlc_agent_runs_started", "sdlc_agent_runs", ["started_at"])

    # ------------------------------------------------------------------
    # sdlc_patterns
    # ------------------------------------------------------------------
    op.create_table(
        "sdlc_patterns",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column(
            "pattern_type",
            postgresql.ENUM(name="sdlcpatterntype", create_type=False),
            nullable=False,
        ),
        sa.Column("title", sa.String(255), nullable=False),
        sa.Column("description", sa.Text, nullable=True),
        sa.Column(
            "severity",
            postgresql.ENUM(name="sdlcseverity", create_type=False),
            nullable=False,
            server_default=sa.text("'medium'"),
        ),
        sa.Column("occurrence_count", sa.Integer, nullable=False, server_default="1"),
        sa.Column("source_memory_ids", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("tags", postgresql.JSONB, nullable=False, server_default="[]"),
        sa.Column("is_resolved", sa.Boolean, nullable=False, server_default="false"),
        sa.Column("resolved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("resolved_by_run_id", sa.String(36), nullable=True),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_sdlc_patterns_pattern_type", "sdlc_patterns", ["pattern_type"])
    op.create_index("ix_sdlc_patterns_is_resolved", "sdlc_patterns", ["is_resolved"])
    op.create_index("ix_sdlc_patterns_active", "sdlc_patterns", ["is_resolved", "severity"])

    # ------------------------------------------------------------------
    # sdlc_agent_configs
    # ------------------------------------------------------------------
    op.create_table(
        "sdlc_agent_configs",
        sa.Column("id", sa.Integer, primary_key=True, autoincrement=True),
        sa.Column("agent_name", sa.String(50), nullable=False, unique=True),
        sa.Column("system_prompt", sa.Text, nullable=False),
        sa.Column("version", sa.Integer, nullable=False, server_default="1"),
        sa.Column("improvement_rationale", sa.Text, nullable=True),
        sa.Column("avg_quality_score_before", sa.Numeric(4, 2), nullable=True),
        sa.Column("avg_quality_score_after", sa.Numeric(4, 2), nullable=True),
        sa.Column(
            "updated_by_run_id",
            sa.String(36),
            sa.ForeignKey("sdlc_task_runs.run_id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.text("now()"),
        ),
    )
    op.create_index("ix_sdlc_agent_configs_agent_name", "sdlc_agent_configs", ["agent_name"])


# =============================================================================
# DOWNGRADE
# =============================================================================


def downgrade() -> None:
    # Drop trigger and function first
    op.execute("DROP TRIGGER IF EXISTS sdlc_memories_keywords_update ON sdlc_memories")
    op.execute("DROP FUNCTION IF EXISTS sdlc_memories_keywords_trigger()")

    op.drop_table("sdlc_agent_configs")
    op.drop_table("sdlc_patterns")
    op.drop_table("sdlc_agent_runs")
    op.drop_table("sdlc_task_runs")
    op.drop_table("sdlc_memories")

    _drop_enums()
