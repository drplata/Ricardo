"""
AI Operations & Learning Database Models

Provides persistent storage for:
- Detected incidents and anomalies
- Performance metrics tracking
- Code quality issues
- Feature recommendations
- Model optimization suggestions
- Comprehensive analysis reports
- Impact tracking for implemented changes
"""

import enum
from datetime import UTC, datetime
from typing import Any


def utc_now():
    """Return current UTC time (timezone-aware). Use instead of datetime.utcnow()."""
    return datetime.now(UTC)


from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    Index,
    Integer,
    Numeric,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy import Enum as SQLEnum

from src.database.connection import JSONB as JSON
from src.database.connection import Base


class IncidentSeverity(enum.StrEnum):
    """Incident severity levels"""

    CRITICAL = "critical"
    HIGH = "high"
    MEDIUM = "medium"
    LOW = "low"
    INFO = "info"


class RecommendationType(enum.StrEnum):
    """Types of recommendations"""

    CODE_REFACTOR = "code_refactor"
    MODEL_TUNING = "model_tuning"
    FEATURE_DEVELOPMENT = "feature_development"
    BUG_FIX = "bug_fix"
    PERFORMANCE_OPTIMIZATION = "performance_optimization"
    SECURITY_IMPROVEMENT = "security_improvement"
    UX_IMPROVEMENT = "ux_improvement"
    PROMPT_ENGINEERING = "prompt_engineering"


class AnalysisStatus(enum.StrEnum):
    """Status of analysis tasks"""

    PENDING = "pending"
    RUNNING = "running"
    COMPLETED = "completed"
    FAILED = "failed"


# =============================================================================
# INCIDENT TRACKING
# =============================================================================


class OperationIncident(Base):
    """
    Detected incidents and anomalies in app operations.

    Tracks issues like:
    - API errors and timeouts
    - Model prediction failures
    - Trading anomalies
    - Security concerns
    """

    __tablename__ = "operation_incidents"
    __table_args__ = (
        Index("ix_operation_incidents_severity", "severity"),
        Index("ix_operation_incidents_detected_at", "detected_at"),
        Index("ix_operation_incidents_resolved", "is_resolved"),
        Index("ix_operation_incidents_type", "incident_type"),
        {"extend_existing": True},
    )

    incident_id = Column(Integer, primary_key=True, autoincrement=True)

    # Identification
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    severity = Column(SQLEnum(IncidentSeverity), default=IncidentSeverity.INFO, nullable=False)
    incident_type = Column(
        String(100), nullable=False
    )  # 'api_error', 'model_drift', 'anomaly', 'security'

    # Context
    affected_resource = Column(String(255), nullable=True)  # User ID, Trade ID, Model name
    affected_component = Column(String(100), nullable=True)  # 'trading', 'analysis', 'auth', etc
    error_code = Column(String(50), nullable=True)

    # Evidence
    log_entries = Column(JSON, default=list)  # Associated log snippets
    stack_trace = Column(Text, nullable=True)
    metrics = Column(JSON, default=dict)  # Relevant metrics at time of incident

    # Resolution
    is_resolved = Column(Boolean, default=False)
    resolution = Column(Text, nullable=True)
    resolved_at = Column(DateTime, nullable=True)
    resolved_by = Column(String(100), nullable=True)

    # AI Analysis
    ai_analysis = Column(Text, nullable=True)  # Claude's detailed analysis
    ai_suggested_fix = Column(Text, nullable=True)
    root_cause = Column(Text, nullable=True)

    # Source tracking
    detected_by = Column(String(100), nullable=False, default="system")
    detected_at = Column(DateTime, default=utc_now, nullable=False)

    # Recurrence tracking
    occurrence_count = Column(Integer, default=1)
    first_seen_at = Column(DateTime, default=utc_now)
    last_seen_at = Column(DateTime, default=utc_now)

    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    def __repr__(self):
        return f"<OperationIncident(id={self.incident_id}, severity={self.severity.value}, title='{self.title[:30]}...')>"

    def to_dict(self) -> dict[str, Any]:
        return {
            "incident_id": self.incident_id,
            "title": self.title,
            "description": self.description,
            "severity": self.severity.value,
            "incident_type": self.incident_type,
            "affected_resource": self.affected_resource,
            "is_resolved": self.is_resolved,
            "ai_analysis": self.ai_analysis,
            "detected_at": self.detected_at.isoformat() if self.detected_at else None,
            "occurrence_count": self.occurrence_count,
        }


# =============================================================================
# PERFORMANCE METRICS
# =============================================================================


class PerformanceMetric(Base):
    """
    Aggregated performance metrics for tracking model and system health.

    Collected daily/weekly for trend analysis and drift detection.
    """

    __tablename__ = "performance_metrics"
    __table_args__ = (
        Index("ix_performance_metrics_date", "metric_date"),
        Index("ix_performance_metrics_type", "metric_type"),
        Index("ix_performance_metrics_asset", "asset_ticker"),
        UniqueConstraint(
            "metric_date", "metric_type", "asset_ticker", name="uq_performance_metric"
        ),
        {"extend_existing": True},
    )

    metric_id = Column(Integer, primary_key=True, autoincrement=True)

    # Time and scope
    metric_date = Column(DateTime, nullable=False)
    metric_type = Column(String(50), nullable=False)  # 'daily', 'weekly', 'monthly'
    asset_ticker = Column(String(10), nullable=True)  # NULL = portfolio-wide
    strategy_name = Column(String(100), nullable=True)

    # Model performance
    model_accuracy = Column(Float, nullable=True)
    model_precision = Column(Float, nullable=True)
    model_recall = Column(Float, nullable=True)
    model_f1_score = Column(Float, nullable=True)
    predictions_made = Column(Integer, default=0)
    correct_predictions = Column(Integer, default=0)

    # Trading performance
    trades_executed = Column(Integer, default=0)
    winning_trades = Column(Integer, default=0)
    losing_trades = Column(Integer, default=0)
    win_rate = Column(Float, nullable=True)
    avg_profit = Column(Numeric(14, 4), nullable=True)
    avg_loss = Column(Numeric(14, 4), nullable=True)
    profit_factor = Column(Float, nullable=True)  # Gross profit / Gross loss
    sharpe_ratio = Column(Float, nullable=True)
    max_drawdown = Column(Float, nullable=True)
    total_pnl = Column(Numeric(14, 4), nullable=True)

    # System performance
    api_calls = Column(Integer, default=0)
    api_errors = Column(Integer, default=0)
    api_avg_latency_ms = Column(Float, nullable=True)
    api_p95_latency_ms = Column(Float, nullable=True)

    # Model drift detection
    has_drift = Column(Boolean, default=False)
    drift_score = Column(Float, nullable=True)  # 0-1, higher = more drift
    drift_details = Column(JSON, default=dict)

    # Market context
    market_condition = Column(String(50), nullable=True)  # 'bull', 'bear', 'sideways', 'volatile'
    vix_level = Column(Float, nullable=True)
    market_return = Column(Float, nullable=True)

    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    def __repr__(self):
        return f"<PerformanceMetric(date={self.metric_date.date()}, type={self.metric_type}, accuracy={self.model_accuracy})>"

    def to_dict(self) -> dict[str, Any]:
        return {
            "metric_date": self.metric_date.isoformat() if self.metric_date else None,
            "metric_type": self.metric_type,
            "model_accuracy": self.model_accuracy,
            "win_rate": self.win_rate,
            "trades_executed": self.trades_executed,
            "total_pnl": self.total_pnl,
            "has_drift": self.has_drift,
            "market_condition": self.market_condition,
        }


# =============================================================================
# CODE QUALITY
# =============================================================================


class CodeIssue(Base):
    """
    Code quality issues and refactoring opportunities.

    Detected through static analysis and AI review.
    """

    __tablename__ = "code_issues"
    __table_args__ = (
        Index("ix_code_issues_priority", "priority"),
        Index("ix_code_issues_fixed", "is_fixed"),
        Index("ix_code_issues_type", "issue_type"),
        {"extend_existing": True},
    )

    issue_id = Column(Integer, primary_key=True, autoincrement=True)

    # Classification
    issue_type = Column(
        String(100), nullable=False
    )  # 'code_smell', 'performance', 'security', 'design'
    severity = Column(SQLEnum(IncidentSeverity), default=IncidentSeverity.MEDIUM)
    priority = Column(Integer, default=5)  # 1-10, higher = more important
    category = Column(
        String(100), nullable=True
    )  # 'duplicate_code', 'long_method', 'n+1_query', etc

    # Location
    file_path = Column(String(500), nullable=False)
    function_name = Column(String(255), nullable=True)
    class_name = Column(String(255), nullable=True)
    line_start = Column(Integer, nullable=True)
    line_end = Column(Integer, nullable=True)

    # Description
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    code_snippet = Column(Text, nullable=True)

    # AI suggestions
    suggested_fix = Column(Text, nullable=False)
    suggested_code = Column(Text, nullable=True)  # Actual code suggestion
    estimated_impact = Column(String(100), nullable=True)  # 'high', 'medium', 'low'
    estimated_effort_hours = Column(Float, nullable=True)

    # Metrics
    complexity_before = Column(Integer, nullable=True)  # Cyclomatic complexity
    complexity_after = Column(Integer, nullable=True)  # Expected after fix

    # Resolution
    is_fixed = Column(Boolean, default=False)
    fixed_in_commit = Column(String(100), nullable=True)
    fixed_at = Column(DateTime, nullable=True)
    fixed_by = Column(String(100), nullable=True)

    # Detection
    detected_by = Column(String(100), nullable=False, default="ai_analyzer")
    detected_at = Column(DateTime, default=utc_now)

    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    def __repr__(self):
        return f"<CodeIssue(id={self.issue_id}, file={self.file_path.split('/')[-1]}, priority={self.priority})>"

    def to_dict(self) -> dict[str, Any]:
        return {
            "issue_id": self.issue_id,
            "title": self.title,
            "issue_type": self.issue_type,
            "severity": self.severity.value,
            "priority": self.priority,
            "file_path": self.file_path,
            "function_name": self.function_name,
            "suggested_fix": self.suggested_fix,
            "estimated_effort_hours": self.estimated_effort_hours,
            "is_fixed": self.is_fixed,
        }


# =============================================================================
# FEATURE RECOMMENDATIONS
# =============================================================================


class FeatureRecommendation(Base):
    """
    AI-generated feature recommendations based on usage patterns and feedback.
    """

    __tablename__ = "feature_recommendations"
    __table_args__ = (
        Index("ix_feature_recommendations_priority", "priority_score"),
        Index("ix_feature_recommendations_status", "status"),
        {"extend_existing": True},
    )

    recommendation_id = Column(Integer, primary_key=True, autoincrement=True)

    # Details
    title = Column(String(255), nullable=False)
    description = Column(Text, nullable=False)
    business_case = Column(Text, nullable=True)
    user_story = Column(Text, nullable=True)  # "As a user, I want to..."

    # Classification
    category = Column(String(100), nullable=True)  # 'trading', 'analysis', 'ui', 'reporting'
    target_persona = Column(String(100), nullable=True)  # 'beginner', 'professional', 'admin'

    # Prioritization
    priority_score = Column(Float, default=5.0)  # 0-10
    estimated_roi = Column(Numeric(14, 4), nullable=True)  # Expected revenue impact
    estimated_effort_days = Column(Float, nullable=True)
    estimated_dev_cost = Column(Numeric(14, 4), nullable=True)
    rice_score = Column(Float, nullable=True)  # Reach * Impact * Confidence / Effort

    # Evidence
    user_requests_count = Column(Integer, default=0)
    usage_gap_evidence = Column(Text, nullable=True)
    competitor_has_feature = Column(Boolean, default=False)
    competitor_analysis = Column(Text, nullable=True)

    # Success criteria
    success_metrics = Column(JSON, default=list)  # KPIs to measure success
    acceptance_criteria = Column(JSON, default=list)

    # Status
    status = Column(
        String(50), default="proposed"
    )  # 'proposed', 'approved', 'in_progress', 'implemented', 'rejected'
    rejection_reason = Column(Text, nullable=True)

    # Implementation
    implemented_in_sprint = Column(String(100), nullable=True)
    implementation_notes = Column(Text, nullable=True)
    implemented_at = Column(DateTime, nullable=True)

    # Post-implementation
    actual_roi = Column(Numeric(14, 4), nullable=True)
    user_satisfaction = Column(Float, nullable=True)  # 1-5 rating
    adoption_rate = Column(Float, nullable=True)  # % of users using feature

    # Source
    recommended_by = Column(String(100), nullable=False, default="ai_analyzer")
    recommended_at = Column(DateTime, default=utc_now)

    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    def __repr__(self):
        return f"<FeatureRecommendation(id={self.recommendation_id}, title='{self.title[:30]}...', score={self.priority_score})>"

    @property
    def is_implemented(self) -> bool:
        return self.status == "implemented"

    def to_dict(self) -> dict[str, Any]:
        return {
            "recommendation_id": self.recommendation_id,
            "title": self.title,
            "description": self.description,
            "category": self.category,
            "priority_score": self.priority_score,
            "estimated_roi": self.estimated_roi,
            "estimated_effort_days": self.estimated_effort_days,
            "status": self.status,
            "user_requests_count": self.user_requests_count,
        }


# =============================================================================
# MODEL OPTIMIZATION
# =============================================================================


class ModelOptimization(Base):
    """
    ML model optimization recommendations and tracking.
    """

    __tablename__ = "model_optimizations"
    __table_args__ = (
        Index("ix_model_optimizations_model", "model_name"),
        Index("ix_model_optimizations_status", "status"),
        {"extend_existing": True},
    )

    optimization_id = Column(Integer, primary_key=True, autoincrement=True)

    # Model identification
    model_name = Column(String(100), nullable=False)  # 'price_predictor', 'sentiment_analyzer', etc
    model_version = Column(String(50), nullable=True)

    # Optimization type
    optimization_type = Column(
        String(100), nullable=False
    )  # 'hyperparameter', 'feature_engineering', 'architecture'

    # Current state
    current_config = Column(JSON, nullable=False)  # Hyperparameters or features
    current_metrics = Column(JSON, nullable=True)  # Performance metrics

    # Recommendation
    recommended_config = Column(JSON, nullable=False)
    expected_improvement = Column(Float, nullable=True)  # Expected metric improvement %
    confidence_level = Column(Float, nullable=True)  # 0-1, AI confidence in recommendation

    # Rationale
    rationale = Column(Text, nullable=False)
    analysis_details = Column(JSON, default=dict)  # Detailed analysis data

    # Status
    status = Column(
        String(50), default="proposed"
    )  # 'proposed', 'testing', 'applied', 'rejected', 'rolled_back'

    # Application tracking
    applied_at = Column(DateTime, nullable=True)
    applied_by = Column(String(100), nullable=True)

    # Results
    actual_improvement = Column(Float, nullable=True)
    post_application_metrics = Column(JSON, nullable=True)
    validation_notes = Column(Text, nullable=True)

    # Rollback
    rolled_back_at = Column(DateTime, nullable=True)
    rollback_reason = Column(Text, nullable=True)

    # Source
    recommended_by = Column(String(100), nullable=False, default="ai_optimizer")
    recommended_at = Column(DateTime, default=utc_now)

    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    def __repr__(self):
        return f"<ModelOptimization(model={self.model_name}, type={self.optimization_type}, status={self.status})>"

    @property
    def is_applied(self) -> bool:
        return self.status == "applied"

    def to_dict(self) -> dict[str, Any]:
        return {
            "optimization_id": self.optimization_id,
            "model_name": self.model_name,
            "optimization_type": self.optimization_type,
            "expected_improvement": self.expected_improvement,
            "status": self.status,
            "actual_improvement": self.actual_improvement,
            "rationale": self.rationale,
        }


# =============================================================================
# ANALYSIS REPORTS
# =============================================================================


class AIAnalysisReport(Base):
    """
    Comprehensive analysis reports generated periodically.
    """

    __tablename__ = "ai_analysis_reports"
    __table_args__ = (
        Index("ix_ai_analysis_reports_date", "report_date"),
        Index("ix_ai_analysis_reports_period", "period"),
        {"extend_existing": True},
    )

    report_id = Column(Integer, primary_key=True, autoincrement=True)

    # Timing
    report_date = Column(DateTime, nullable=False)
    period = Column(String(50), nullable=False)  # 'daily', 'weekly', 'monthly'
    period_start = Column(DateTime, nullable=False)
    period_end = Column(DateTime, nullable=False)

    # Health scores (0-100)
    overall_health_score = Column(Float, nullable=False)
    operational_health = Column(Float, nullable=False)
    model_health = Column(Float, nullable=False)
    code_health = Column(Float, nullable=False)
    user_satisfaction_score = Column(Float, nullable=True)

    # Summary
    executive_summary = Column(Text, nullable=False)
    key_achievements = Column(JSON, default=list)
    critical_findings = Column(JSON, default=list)
    key_insights = Column(JSON, default=list)

    # Metrics
    incidents_detected = Column(Integer, default=0)
    incidents_resolved = Column(Integer, default=0)
    critical_incidents = Column(Integer, default=0)
    code_issues_found = Column(Integer, default=0)
    code_issues_fixed = Column(Integer, default=0)
    features_recommended = Column(Integer, default=0)
    optimizations_suggested = Column(Integer, default=0)

    # Performance trends
    model_accuracy_trend = Column(Float, nullable=True)  # % change from previous period
    win_rate_trend = Column(Float, nullable=True)
    api_error_rate_trend = Column(Float, nullable=True)

    # Recommendations
    top_recommendations = Column(JSON, default=list)  # Prioritized action items
    quick_wins = Column(JSON, default=list)  # Easy improvements
    strategic_initiatives = Column(JSON, default=list)  # Long-term improvements

    # Impact of previous recommendations
    recommendations_implemented = Column(Integer, default=0)
    implementation_impact_summary = Column(Text, nullable=True)
    total_roi_generated = Column(Numeric(14, 4), nullable=True)

    # Generation metadata
    generation_time_seconds = Column(Float, nullable=True)
    tokens_used = Column(Integer, nullable=True)
    llm_model_used = Column(String(100), nullable=True)

    created_at = Column(DateTime, default=utc_now)

    def __repr__(self):
        return f"<AIAnalysisReport(date={self.report_date.date()}, period={self.period}, health={self.overall_health_score:.0f})>"

    def to_dict(self) -> dict[str, Any]:
        return {
            "report_id": self.report_id,
            "report_date": self.report_date.isoformat() if self.report_date else None,
            "period": self.period,
            "overall_health_score": self.overall_health_score,
            "executive_summary": self.executive_summary,
            "critical_findings": self.critical_findings,
            "top_recommendations": self.top_recommendations,
            "incidents_detected": self.incidents_detected,
        }


# =============================================================================
# IMPACT TRACKING
# =============================================================================


class RecommendationImpact(Base):
    """
    Track the impact of implemented recommendations to improve future suggestions.
    """

    __tablename__ = "recommendation_impact"
    __table_args__ = (
        Index("ix_recommendation_impact_date", "implementation_date"),
        Index("ix_recommendation_impact_type", "recommendation_type"),
        {"extend_existing": True},
    )

    impact_id = Column(Integer, primary_key=True, autoincrement=True)

    # Reference
    recommendation_type = Column(SQLEnum(RecommendationType), nullable=False)
    recommendation_id = Column(Integer, nullable=True)  # Links to specific table
    recommendation_title = Column(String(255), nullable=False)

    # Implementation
    implementation_date = Column(DateTime, nullable=False)
    implemented_by = Column(String(100), nullable=True)

    # Before metrics
    metric_name = Column(String(100), nullable=False)
    baseline_value = Column(Float, nullable=False)
    baseline_date = Column(DateTime, nullable=False)

    # After metrics
    post_value = Column(Float, nullable=True)
    post_date = Column(DateTime, nullable=True)

    # Impact calculation
    absolute_change = Column(Float, nullable=True)
    percentage_change = Column(Float, nullable=True)
    impact_assessment = Column(String(50), nullable=True)  # 'positive', 'neutral', 'negative'

    # ROI
    estimated_cost = Column(Numeric(14, 4), nullable=True)  # Development cost
    estimated_value = Column(Numeric(14, 4), nullable=True)  # Value generated
    actual_roi = Column(Numeric(14, 4), nullable=True)

    # Learning
    success_factors = Column(JSON, default=list)  # What made this successful
    failure_factors = Column(JSON, default=list)  # What could be improved
    lessons_learned = Column(Text, nullable=True)

    notes = Column(Text, nullable=True)

    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    def __repr__(self):
        return f"<RecommendationImpact(type={self.recommendation_type.value}, change={self.percentage_change}%)>"


# =============================================================================
# ANALYSIS TASKS
# =============================================================================


class AnalysisTask(Base):
    """
    Track scheduled and running analysis tasks.
    """

    __tablename__ = "analysis_tasks"
    __table_args__ = (
        Index("ix_analysis_tasks_status", "status"),
        Index("ix_analysis_tasks_type", "task_type"),
        {"extend_existing": True},
    )

    task_id = Column(Integer, primary_key=True, autoincrement=True)

    # Task details
    task_type = Column(
        String(100), nullable=False
    )  # 'full_analysis', 'incident_scan', 'code_review', etc
    description = Column(String(500), nullable=True)

    # Status
    status = Column(SQLEnum(AnalysisStatus), default=AnalysisStatus.PENDING)
    progress = Column(Float, default=0.0)  # 0-100%
    current_step = Column(String(255), nullable=True)

    # Timing
    scheduled_at = Column(DateTime, default=utc_now)
    started_at = Column(DateTime, nullable=True)
    completed_at = Column(DateTime, nullable=True)

    # Results
    results_summary = Column(JSON, default=dict)
    error_message = Column(Text, nullable=True)

    # Resources
    tokens_used = Column(Integer, default=0)
    api_calls_made = Column(Integer, default=0)

    # Triggered by
    triggered_by = Column(String(100), nullable=True)  # 'scheduler', 'admin', 'webhook'

    created_at = Column(DateTime, default=utc_now)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)

    def __repr__(self):
        return f"<AnalysisTask(type={self.task_type}, status={self.status.value})>"


# =============================================================================
# IN-APP NOTIFICATIONS
# =============================================================================


class AppNotification(Base):
    """
    In-app popup notifications for admin users.

    Supports real-time notification display in the admin panel.
    """

    __tablename__ = "app_notifications"
    __table_args__ = (
        Index("ix_app_notifications_user", "user_id"),
        Index("ix_app_notifications_type", "notification_type"),
        Index("ix_app_notifications_read", "is_read"),
        Index("ix_app_notifications_created", "created_at"),
        {"extend_existing": True},
    )

    notification_id = Column(Integer, primary_key=True, autoincrement=True)

    # Content
    title = Column(String(255), nullable=False)
    message = Column(Text, nullable=False)
    notification_type = Column(String(50), nullable=False)  # incident_critical, weekly_summary, etc
    priority = Column(String(20), default="medium")  # low, medium, high, critical

    # Target
    user_id = Column(Integer, nullable=True)  # NULL = all admins

    # Actions
    link = Column(String(500), nullable=True)  # Link to relevant page
    action_text = Column(String(100), nullable=True)  # Button text
    action_url = Column(String(500), nullable=True)  # Button URL

    # Status
    is_read = Column(Boolean, default=False)
    read_at = Column(DateTime, nullable=True)
    is_dismissed = Column(Boolean, default=False)
    dismissed_at = Column(DateTime, nullable=True)

    # Metadata
    extra_data = Column(JSON, default=dict)

    # Related entities
    incident_id = Column(Integer, nullable=True)
    report_id = Column(Integer, nullable=True)

    created_at = Column(DateTime, default=utc_now)
    expires_at = Column(DateTime, nullable=True)  # Auto-dismiss after this time

    @property
    def id(self):
        return self.notification_id

    def __repr__(self):
        return f"<AppNotification(id={self.notification_id}, type={self.notification_type}, read={self.is_read})>"

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.notification_id,
            "title": self.title,
            "message": self.message,
            "type": self.notification_type,
            "priority": self.priority,
            "link": self.link,
            "is_read": self.is_read,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


# =============================================================================
# SCHEDULER SETTINGS (Persisted)
# =============================================================================


class SchedulerSettings(Base):
    """
    Persist scheduler settings across restarts.
    """

    __tablename__ = "scheduler_settings"
    __table_args__ = {"extend_existing": True}

    setting_id = Column(Integer, primary_key=True, autoincrement=True)
    setting_key = Column(String(100), unique=True, nullable=False)
    setting_value = Column(JSON, nullable=True)
    updated_at = Column(DateTime, default=utc_now, onupdate=utc_now)
    updated_by = Column(String(100), nullable=True)

    def __repr__(self):
        return f"<SchedulerSettings(key={self.setting_key})>"
