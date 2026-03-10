"""Tests for src/database/ops_models – enums and ORM model definitions."""

from __future__ import annotations

from src.database.ops_models import (
    AnalysisStatus,
    IncidentSeverity,
    OperationIncident,
    RecommendationType,
)

# ── Enums ────────────────────────────────────────────────────


class TestIncidentSeverity:
    def test_values(self):
        assert IncidentSeverity.CRITICAL == "critical"
        assert IncidentSeverity.HIGH == "high"
        assert IncidentSeverity.MEDIUM == "medium"
        assert IncidentSeverity.LOW == "low"
        assert IncidentSeverity.INFO == "info"

    def test_count(self):
        assert len(IncidentSeverity) == 5


class TestRecommendationType:
    def test_values(self):
        assert RecommendationType.CODE_REFACTOR == "code_refactor"
        assert RecommendationType.MODEL_TUNING == "model_tuning"
        assert RecommendationType.FEATURE_DEVELOPMENT == "feature_development"
        assert RecommendationType.BUG_FIX == "bug_fix"
        assert RecommendationType.PERFORMANCE_OPTIMIZATION == "performance_optimization"
        assert RecommendationType.SECURITY_IMPROVEMENT == "security_improvement"
        assert RecommendationType.UX_IMPROVEMENT == "ux_improvement"
        assert RecommendationType.PROMPT_ENGINEERING == "prompt_engineering"

    def test_count(self):
        assert len(RecommendationType) == 8


class TestAnalysisStatus:
    def test_values(self):
        assert AnalysisStatus.PENDING == "pending"
        assert AnalysisStatus.RUNNING == "running"
        assert AnalysisStatus.COMPLETED == "completed"
        assert AnalysisStatus.FAILED == "failed"

    def test_count(self):
        assert len(AnalysisStatus) == 4


# ── OperationIncident ORM model ──────────────────────────────


class TestOperationIncident:
    def test_table_name(self):
        assert OperationIncident.__tablename__ == "operation_incidents"

    def test_has_columns(self):
        cols = {c.name for c in OperationIncident.__table__.columns}
        assert "incident_id" in cols
        assert "title" in cols
        assert "description" in cols
        assert "severity" in cols
        assert "incident_type" in cols
        assert "is_resolved" in cols
        assert "ai_analysis" in cols
        assert "occurrence_count" in cols

    def test_primary_key(self):
        pk = [c.name for c in OperationIncident.__table__.primary_key.columns]
        assert "incident_id" in pk
