"""Tests for ai_ops_service – pure-logic helpers (no DB, no Claude)."""

from datetime import datetime, timedelta
from unittest.mock import MagicMock

from src.services.ai_ops_service import (
    AnalysisContext,
    HealthScores,
)

# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


class TestAnalysisContext:
    def test_defaults(self):
        ctx = AnalysisContext(
            time_period="weekly",
            start_date=datetime(2025, 1, 1),
            end_date=datetime(2025, 1, 7),
        )
        assert ctx.incidents == []
        assert ctx.metrics == []
        assert ctx.trading_data == {}


class TestHealthScores:
    def test_to_dict(self):
        h = HealthScores(overall=90.0, operational=95.0, model=85.0, code=80.0)
        d = h.to_dict()
        assert d["overall"] == 90.0
        assert d["code"] == 80.0


# ---------------------------------------------------------------------------
# AIOperationsService – testable helpers
# ---------------------------------------------------------------------------


class TestAIOpsServiceHelpers:
    """Test helper methods that don't require DB or Claude."""

    def _make_svc(self):
        """Create service with mocked DB."""
        from src.services.ai_ops_service import AIOperationsService

        mock_db = MagicMock()
        svc = AIOperationsService(db=mock_db)
        return svc

    # -- _parse_log_line --
    def test_parse_log_line_standard(self):
        svc = self._make_svc()
        line = "2025-01-29 12:30:45,123 - ERROR - src.api.routes - Something broke"
        entry = svc._parse_log_line(line)
        assert entry is not None
        assert entry["level"] == "ERROR"
        assert entry["module"] == "src.api.routes"
        assert "Something broke" in entry["message"]

    def test_parse_log_line_iso(self):
        svc = self._make_svc()
        line = "2025-01-29T12:30:45 [WARNING] Some warning message"
        entry = svc._parse_log_line(line)
        assert entry is not None
        assert entry["level"] == "WARNING"

    def test_parse_log_line_invalid(self):
        svc = self._make_svc()
        assert svc._parse_log_line("random text") is None

    # -- _extract_endpoint --
    def test_extract_endpoint(self):
        svc = self._make_svc()
        assert svc._extract_endpoint("GET /api/v1/users returned 500") == "/api/v1/users"

    def test_extract_endpoint_unknown(self):
        svc = self._make_svc()
        assert svc._extract_endpoint("no endpoint here") == "unknown"

    # -- _extract_exception_type --
    def test_extract_exception_type(self):
        svc = self._make_svc()
        assert svc._extract_exception_type("ValueError: bad input") == "ValueError"

    def test_extract_exception_type_unknown(self):
        svc = self._make_svc()
        assert svc._extract_exception_type("just a message") == "UnknownError"

    # -- _extract_operation_name --
    def test_extract_operation_name(self):
        svc = self._make_svc()
        assert svc._extract_operation_name("analysis_run took 6000ms") == "analysis_run"

    def test_extract_operation_name_unknown(self):
        svc = self._make_svc()
        assert svc._extract_operation_name("some message") == "unknown_operation"

    # -- _detect_api_errors --
    def test_detect_api_errors(self):
        svc = self._make_svc()
        entries = [
            {
                "level": "ERROR",
                "message": "GET /api/v1/test returned 500 error",
                "timestamp": datetime.now(),
            },
            {
                "level": "ERROR",
                "message": "GET /api/v1/test returned 500 error",
                "timestamp": datetime.now(),
            },
            {"level": "INFO", "message": "OK", "timestamp": datetime.now()},
        ]
        errors = svc._detect_api_errors(entries)
        assert len(errors) == 1
        assert errors[0]["count"] == 2

    # -- _detect_exceptions --
    def test_detect_exceptions(self):
        svc = self._make_svc()
        entries = [
            {
                "level": "ERROR",
                "message": "ValueError exception occurred",
                "raw": "tb",
                "timestamp": datetime.now(),
            },
            {"level": "INFO", "message": "all good", "timestamp": datetime.now()},
        ]
        excs = svc._detect_exceptions(entries)
        assert len(excs) == 1
        assert excs[0]["type"] == "ValueError"

    # -- _detect_slow_operations --
    def test_detect_slow_operations(self):
        svc = self._make_svc()
        entries = [
            {"message": "full_analysis took 8000ms to complete", "timestamp": datetime.now()},
            {"message": "quick_op took 100ms", "timestamp": datetime.now()},
            {"message": "big_op took 10 seconds", "timestamp": datetime.now()},
        ]
        slow = svc._detect_slow_operations(entries)
        assert len(slow) == 2  # 8000ms and 10s

    # -- _calculate_health_scores --
    def test_health_scores_perfect(self):
        svc = self._make_svc()
        h = svc._calculate_health_scores([], [], [])
        assert h.operational == 100.0
        assert h.code == 100.0
        assert h.model == 75.0  # default

    def test_health_scores_with_incidents(self):
        svc = self._make_svc()
        from src.database.ops_models import IncidentSeverity

        inc_crit = MagicMock(severity=IncidentSeverity.CRITICAL)
        inc_high = MagicMock(severity=IncidentSeverity.HIGH)
        h = svc._calculate_health_scores([inc_crit, inc_high], [], [])
        assert h.operational == 60.0  # 100 - 25 - 15

    def test_health_scores_with_metrics(self):
        svc = self._make_svc()
        metrics = [{"model_accuracy": 0.9}, {"model_accuracy": 0.8}]
        h = svc._calculate_health_scores([], [], metrics)
        assert h.model == 85.0  # avg(0.9, 0.8) * 100

    def test_health_scores_code_issues(self):
        svc = self._make_svc()
        from src.database.ops_models import IncidentSeverity

        issue = MagicMock(severity=IncidentSeverity.MEDIUM)
        h = svc._calculate_health_scores([], [issue], [])
        assert h.code == 97.0  # 100 - 3

    # -- _generate_basic_summary --
    def test_basic_summary_healthy(self):
        svc = self._make_svc()
        ctx = AnalysisContext("weekly", datetime.now(), datetime.now())
        health = HealthScores(90, 95, 85, 90)
        summary = svc._generate_basic_summary(ctx, health)
        assert "healthy" in summary

    def test_basic_summary_attention(self):
        svc = self._make_svc()
        ctx = AnalysisContext("daily", datetime.now(), datetime.now())
        health = HealthScores(65, 70, 60, 65)
        summary = svc._generate_basic_summary(ctx, health)
        assert "needs attention" in summary

    def test_basic_summary_critical(self):
        svc = self._make_svc()
        ctx = AnalysisContext("daily", datetime.now(), datetime.now())
        health = HealthScores(40, 30, 50, 40)
        summary = svc._generate_basic_summary(ctx, health)
        assert "immediate action" in summary

    # -- _extract_key_insights --
    def test_key_insights_no_issues(self):
        svc = self._make_svc()
        ctx = AnalysisContext("weekly", datetime.now(), datetime.now())
        insights = svc._extract_key_insights(ctx)
        assert any("No critical" in i for i in insights)

    def test_key_insights_critical(self):
        svc = self._make_svc()
        ctx = AnalysisContext("weekly", datetime.now(), datetime.now())
        ctx.incidents = [{"severity": "critical"}, {"severity": "low"}]
        insights = svc._extract_key_insights(ctx)
        assert any("1 critical" in i for i in insights)

    def test_key_insights_security(self):
        svc = self._make_svc()
        ctx = AnalysisContext("weekly", datetime.now(), datetime.now())
        ctx.code_issues = [{"issue_type": "security"}]
        insights = svc._extract_key_insights(ctx)
        assert any("security" in i for i in insights)

    # -- _get_app_context --
    def test_app_context(self):
        svc = self._make_svc()
        ctx = svc._get_app_context()
        assert ctx["app_type"] == "Robo-advisor investment platform"
        assert len(ctx["features"]) > 0

    # -- _get_trading_summary --
    def test_trading_summary(self):
        svc = self._make_svc()
        now = datetime.now()
        s = svc._get_trading_summary(now - timedelta(days=7), now)
        assert "period_start" in s
        assert s["trades_executed"] == 0

    # -- _analyze_file (code quality) --
    def test_analyze_file_long_function(self, tmp_path):
        svc = self._make_svc()
        svc._project_root = tmp_path
        code = "def long_func():\n" + "    pass\n" * 60
        f = tmp_path / "src" / "test.py"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(code)
        issues = svc._analyze_file(f)
        assert any("Long function" in i.title for i in issues)

    def test_analyze_file_todo(self, tmp_path):
        svc = self._make_svc()
        svc._project_root = tmp_path
        code = "# TODO: fix this later\nx = 1\n"
        f = tmp_path / "src" / "test.py"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(code)
        issues = svc._analyze_file(f)
        assert any("TODO" in i.title for i in issues)

    def test_analyze_file_hardcoded_cred(self, tmp_path):
        svc = self._make_svc()
        svc._project_root = tmp_path
        code = "password = 'secret123'\n"
        f = tmp_path / "src" / "test.py"
        f.parent.mkdir(parents=True, exist_ok=True)
        f.write_text(code)
        issues = svc._analyze_file(f)
        assert any("password" in i.title.lower() for i in issues)
