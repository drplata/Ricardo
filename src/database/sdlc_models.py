"""
SDLC Database Models

Five new tables for the SDLC agentic control plane:

    sdlc_memories       — persistent knowledge base with FTS
    sdlc_task_runs      — orchestration run audit trail
    sdlc_agent_runs     — per-agent invocation log with self-assessment
    sdlc_patterns       — recurring pattern alerts
    sdlc_agent_configs  — evolving agent system prompts

All SDLC tables are prefixed with "sdlc_" to avoid any collision with
existing application tables.
"""

import enum
from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.orm import relationship

from src.database.connection import JSONB as JSON
from src.database.connection import Base


def _utc_now():
    return datetime.now(UTC)


# =============================================================================
# ENUMS
# =============================================================================


class SDLCMemoryType(enum.Enum):
    ARCHITECTURAL_DECISION = "architectural_decision"
    BUG_FIX = "bug_fix"
    CODE_REVIEW = "code_review"
    DEPLOYMENT_OUTCOME = "deployment_outcome"
    SECURITY_FINDING = "security_finding"
    COMPLIANCE_FINDING = "compliance_finding"
    PERFORMANCE_IMPROVEMENT = "performance_improvement"


class SDLCTriggerSource(enum.Enum):
    GITHUB = "github"
    SENTRY = "sentry"
    CLI = "cli"
    SCHEDULED = "scheduled"
    AUDIT = "audit"


class SDLCDeployDecision(enum.Enum):
    APPROVED = "approved"
    HOLD = "hold"
    ABORTED = "aborted"
    ROLLED_BACK = "rolled_back"
    DRY_RUN = "dry_run"


class SDLCPatternType(enum.Enum):
    RECURRING_BUG = "recurring_bug"
    DEPLOYMENT_RISK = "deployment_risk"
    TEST_GAP = "test_gap"
    SECURITY_SMELL = "security_smell"
    COMPLIANCE_GAP = "compliance_gap"
    PERFORMANCE_ANTIPATTERN = "performance_antipattern"


class SDLCSeverity(enum.Enum):
    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


def _enum(enum_class: type, name: str) -> SQLEnum:
    """SQLAlchemy 2.x requires values_callable so it uses enum VALUES (lowercase)
    not member NAMES (uppercase) when storing to a PostgreSQL native enum type."""
    return SQLEnum(
        enum_class,
        name=name,
        create_type=False,
        values_callable=lambda x: [e.value for e in x],
    )


# =============================================================================
# TABLE: sdlc_memories
# =============================================================================


class SDLCMemory(Base):
    """
    Persistent knowledge base for the SDLC system.

    Retrieval composite score:
        (fts_rank × 0.5) + (tag_overlap_count × 0.3) + (relevance_score × 0.2)

    keywords (TSVECTOR) is maintained by a PostgreSQL trigger defined in
    the Alembic migration (migration 014).

    relevance_score decays weekly: score × 0.95 for memories older than 30 days.
    Soft-deleted when score drops below 0.10.
    """

    __tablename__ = "sdlc_memories"

    id = Column(Integer, primary_key=True, autoincrement=True)
    memory_type = Column(
        _enum(SDLCMemoryType, "sdlcmemorytype"),
        nullable=False,
        index=True,
    )
    title = Column(String(255), nullable=False)
    content = Column(Text, nullable=False)
    tags = Column(JSON, nullable=False, default=list)  # list[str]
    keywords_raw = Column(Text, nullable=True)  # raw text for tsvector generation
    # keywords TSVECTOR column is maintained by DB trigger; not mapped here to avoid
    # SQLAlchemy type confusion. The retriever queries it via raw text() expressions.
    pattern_count = Column(Integer, nullable=False, default=1)
    is_pattern_alert = Column(Boolean, nullable=False, default=False, index=True)
    relevance_score = Column(
        Numeric(5, 4), nullable=False, default=1.0
    )  # 1.0 = fully relevant, decays to 0.0
    source_agent = Column(String(50), nullable=True)  # which agent created this memory
    source_run_id = Column(String(36), nullable=True, index=True)  # sdlc_task_runs.run_id
    is_deleted = Column(Boolean, nullable=False, default=False, index=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at = Column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    __table_args__ = (
        Index("ix_sdlc_memories_relevance", "relevance_score", "is_deleted"),
        Index("ix_sdlc_memories_type_tags", "memory_type", "is_deleted"),
    )

    def __repr__(self) -> str:
        return f"<SDLCMemory id={self.id} type={self.memory_type} title={self.title!r}>"


# =============================================================================
# TABLE: sdlc_task_runs
# =============================================================================


class SDLCTaskRun(Base):
    """
    One row per orchestration pipeline run (regardless of outcome).
    run_id is a UUID4 string — the primary correlation identifier for a run.
    """

    __tablename__ = "sdlc_task_runs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    run_id = Column(String(36), nullable=False, unique=True, index=True)  # UUID4
    trigger_source = Column(
        _enum(SDLCTriggerSource, "sdlctriggersource"),
        nullable=False,
    )
    trigger_payload = Column(JSON, nullable=True)  # raw webhook/CLI payload
    task_description = Column(Text, nullable=True)  # human-readable task
    opus_plan = Column(JSON, nullable=True)  # TaskPlan dict from orchestrator
    final_outcome = Column(JSON, nullable=True)  # outcome summary
    deploy_decision = Column(
        _enum(SDLCDeployDecision, "sdlcdeploydecision"),
        nullable=True,
    )
    git_branch = Column(String(255), nullable=True)
    git_commit_sha = Column(String(40), nullable=True)
    total_tokens_used = Column(Integer, nullable=True)
    total_cost_usd = Column(Numeric(14, 4), nullable=True)
    error_message = Column(Text, nullable=True)  # if aborted with error
    started_at = Column(DateTime(timezone=True), nullable=False, default=_utc_now)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    agent_runs = relationship(
        "SDLCAgentRun", back_populates="task_run", cascade="all, delete-orphan"
    )

    __table_args__ = (Index("ix_sdlc_task_runs_started", "started_at"),)

    def __repr__(self) -> str:
        return f"<SDLCTaskRun run_id={self.run_id} decision={self.deploy_decision}>"


# =============================================================================
# TABLE: sdlc_agent_runs
# =============================================================================


class SDLCAgentRun(Base):
    """
    One row per agent invocation within a task run.
    Includes the full prompt, full output, and the self-assessment JSON.
    """

    __tablename__ = "sdlc_agent_runs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    task_run_id = Column(
        Integer, ForeignKey("sdlc_task_runs.id", ondelete="CASCADE"), nullable=False, index=True
    )
    agent_name = Column(String(50), nullable=False, index=True)
    model_used = Column(String(50), nullable=False)
    invocation_number = Column(Integer, nullable=False, default=1)  # 1 = first, 2 = retry
    input_tokens = Column(Integer, nullable=True)
    output_tokens = Column(Integer, nullable=True)
    cost_usd = Column(Numeric(14, 6), nullable=True)
    memories_injected = Column(JSON, nullable=True)  # list of memory IDs used
    self_assessment = Column(
        JSON, nullable=True
    )  # {goal_achieved, quality_score, improvements, missed_edge_cases}
    tools_called = Column(JSON, nullable=True)  # list of tool names called
    full_prompt = Column(Text, nullable=True)  # truncated at 50K chars for storage
    full_output = Column(Text, nullable=True)  # truncated at 50K chars
    success = Column(Boolean, nullable=False, default=True)
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=False, default=_utc_now)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    # Relationships
    task_run = relationship("SDLCTaskRun", back_populates="agent_runs")

    __table_args__ = (
        Index("ix_sdlc_agent_runs_agent_success", "agent_name", "success"),
        Index("ix_sdlc_agent_runs_started", "started_at"),
    )

    def __repr__(self) -> str:
        score = (self.self_assessment or {}).get("quality_score", "?")
        return f"<SDLCAgentRun agent={self.agent_name} score={score}>"


# =============================================================================
# TABLE: sdlc_patterns
# =============================================================================


class SDLCPattern(Base):
    """
    Recurring pattern alerts.

    Created when >= SDLC_MEMORY_PATTERN_THRESHOLD (default 3) memories
    share the same memory_type and tag overlap within 90 days.
    """

    __tablename__ = "sdlc_patterns"

    id = Column(Integer, primary_key=True, autoincrement=True)
    pattern_type = Column(
        _enum(SDLCPatternType, "sdlcpatterntype"),
        nullable=False,
        index=True,
    )
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=True)
    severity = Column(
        _enum(SDLCSeverity, "sdlcseverity"),
        nullable=False,
        default=SDLCSeverity.MEDIUM,
    )
    occurrence_count = Column(Integer, nullable=False, default=1)
    source_memory_ids = Column(JSON, nullable=False, default=list)  # list[int]
    tags = Column(JSON, nullable=False, default=list)  # shared tags that triggered alert
    is_resolved = Column(Boolean, nullable=False, default=False, index=True)
    resolved_at = Column(DateTime(timezone=True), nullable=True)
    resolved_by_run_id = Column(String(36), nullable=True)
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at = Column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    __table_args__ = (Index("ix_sdlc_patterns_active", "is_resolved", "severity"),)

    def __repr__(self) -> str:
        return (
            f"<SDLCPattern type={self.pattern_type} severity={self.severity} "
            f"occurrences={self.occurrence_count}>"
        )


# =============================================================================
# TABLE: sdlc_agent_configs
# =============================================================================


class SDLCAgentConfig(Base):
    """
    Evolving agent system prompts.

    Opus updates these weekly based on self-assessment data.
    Agents load their prompt from here; fallback to hardcoded default
    if no DB record exists for that agent_name.
    """

    __tablename__ = "sdlc_agent_configs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    agent_name = Column(String(50), nullable=False, unique=True, index=True)
    system_prompt = Column(Text, nullable=False)
    token_budget = Column(
        Integer, nullable=True
    )  # Per-agent context token limit; NULL → uses global default
    version = Column(Integer, nullable=False, default=1)
    improvement_rationale = Column(Text, nullable=True)  # Opus explanation for the update
    avg_quality_score_before = Column(Numeric(4, 2), nullable=True)
    avg_quality_score_after = Column(Numeric(4, 2), nullable=True)
    updated_by_run_id = Column(
        String(36),
        ForeignKey("sdlc_task_runs.run_id", ondelete="SET NULL"),
        nullable=True,
    )
    created_at = Column(DateTime(timezone=True), nullable=False, default=_utc_now)
    updated_at = Column(
        DateTime(timezone=True), nullable=False, default=_utc_now, onupdate=_utc_now
    )

    def __repr__(self) -> str:
        return f"<SDLCAgentConfig agent={self.agent_name} version={self.version}>"


# =============================================================================
# ENUM: SDLCAuditStatus
# =============================================================================


class SDLCAuditStatus(enum.Enum):
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"
    FIX_IN_PROGRESS = "fix_in_progress"
    FIX_COMPLETED = "fix_completed"


# =============================================================================
# TABLE: sdlc_audit_reports
# =============================================================================


class SDLCAuditReport(Base):
    """
    Persisted audit report with findings and delta comparison.

    Each row represents one full codebase audit run. Findings are stored as a
    JSON list of {id, category, severity, file, line, description, suggestion}
    dicts. The finding ``id`` is a deterministic SHA-256 hash of
    (category + severity + file + description[:100]) to enable stable delta
    computation between consecutive runs.

    ``delta_vs_previous`` is computed at generation time and stored as:
        {"new": [...], "resolved": [...], "unchanged_count": int}
    """

    __tablename__ = "sdlc_audit_reports"

    id = Column(Integer, primary_key=True, autoincrement=True)
    report_id = Column(String(36), nullable=False, unique=True, index=True)  # UUID4
    status = Column(
        _enum(SDLCAuditStatus, "sdlcauditstatus"),
        nullable=False,
        default=SDLCAuditStatus.RUNNING,
    )
    triggered_by = Column(String(100), nullable=True)  # admin email or "scheduled"
    findings = Column(JSON, nullable=False, default=list)  # list[AuditFinding dicts]
    findings_count = Column(Integer, nullable=False, default=0)
    delta_vs_previous = Column(
        JSON, nullable=True
    )  # {new: [...], resolved: [...], unchanged_count: int}
    previous_report_id = Column(String(36), nullable=True)  # link to prior report
    fix_task_run_id = Column(
        String(36), nullable=True
    )  # sdlc_task_runs.run_id if fix was triggered
    fix_instructions = Column(Text, nullable=True)  # admin's custom instructions for fix
    markdown_report = Column(Text, nullable=True)  # full rendered markdown report
    error_message = Column(Text, nullable=True)
    started_at = Column(DateTime(timezone=True), nullable=False, default=_utc_now)
    completed_at = Column(DateTime(timezone=True), nullable=True)

    __table_args__ = (
        Index("ix_sdlc_audit_reports_started", "started_at"),
        Index("ix_sdlc_audit_reports_status", "status"),
    )

    def __repr__(self) -> str:
        return (
            f"<SDLCAuditReport report_id={self.report_id} status={self.status} "
            f"findings={self.findings_count}>"
        )
