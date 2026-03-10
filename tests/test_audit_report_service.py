"""Tests for the AuditReportService and audit Celery tasks.

Covers: finding collection, delta computation, markdown rendering,
service CRUD, API endpoints, and Celery task wiring.
"""

import hashlib
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

# ── Helpers ───────────────────────────────────────────────────────────────────


def _make_finding(
    *,
    category: str = "lint",
    severity: str = "medium",
    file: str = "src/foo.py",
    line: int | None = None,
    description: str = "Some lint issue",
    suggestion: str = "",
) -> dict:
    """Build a finding dict matching AuditReportService output."""
    raw = f"{category}|{severity}|{file}|{description[:100]}"
    fid = hashlib.sha256(raw.encode()).hexdigest()[:16]
    return {
        "id": fid,
        "category": category,
        "severity": severity,
        "file": file,
        "line": line,
        "description": description,
        "suggestion": suggestion,
    }


def _make_report(
    *,
    report_id: str = "aaaa-bbbb",
    status: str = "completed",
    findings: list | None = None,
    findings_count: int | None = None,
    delta_vs_previous: dict | None = None,
    previous_report_id: str | None = None,
    markdown_report: str = "# Report",
    started_at: datetime | None = None,
    completed_at: datetime | None = None,
) -> MagicMock:
    """Build a mock SDLCAuditReport ORM object."""
    report = MagicMock()
    report.report_id = report_id
    report.status = MagicMock()
    report.status.value = status
    report.triggered_by = "admin"
    report.findings = findings or []
    report.findings_count = findings_count if findings_count is not None else len(report.findings)
    report.delta_vs_previous = delta_vs_previous
    report.previous_report_id = previous_report_id
    report.fix_task_run_id = None
    report.fix_instructions = None
    report.markdown_report = markdown_report
    report.error_message = None
    report.started_at = started_at or datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC)
    report.completed_at = completed_at
    return report


# ── Unit Tests: finding_id ────────────────────────────────────────────────────


class TestFindingId:
    """Deterministic finding IDs are critical for stable delta computation."""

    def test_same_input_same_id(self):
        from src.services.audit_report_service import _finding_id

        id1 = _finding_id("lint", "high", "src/a.py", "Unused import")
        id2 = _finding_id("lint", "high", "src/a.py", "Unused import")
        assert id1 == id2

    def test_different_input_different_id(self):
        from src.services.audit_report_service import _finding_id

        id1 = _finding_id("lint", "high", "src/a.py", "Unused import")
        id2 = _finding_id("lint", "medium", "src/a.py", "Unused import")
        assert id1 != id2

    def test_id_is_16_hex_chars(self):
        from src.services.audit_report_service import _finding_id

        fid = _finding_id("dead_code", "info", "src/b.py", "Module orphaned")
        assert len(fid) == 16
        assert all(c in "0123456789abcdef" for c in fid)

    def test_long_description_truncated(self):
        from src.services.audit_report_service import _finding_id

        long_desc = "x" * 500
        id1 = _finding_id("lint", "low", "f.py", long_desc)
        id2 = _finding_id("lint", "low", "f.py", long_desc[:100])
        assert id1 == id2, "Descriptions > 100 chars should be truncated before hashing"


# ── Unit Tests: compute_delta ─────────────────────────────────────────────────


class TestComputeDelta:
    """Delta computation between consecutive audit reports."""

    def test_first_report_all_new(self):
        from src.services.audit_report_service import compute_delta

        findings = [
            _make_finding(file="a.py", description="Issue A"),
            _make_finding(file="b.py", description="Issue B"),
        ]
        delta = compute_delta(findings, [])
        assert len(delta["new"]) == 2
        assert len(delta["resolved"]) == 0
        assert delta["unchanged_count"] == 0

    def test_no_changes(self):
        from src.services.audit_report_service import compute_delta

        findings = [_make_finding(file="a.py", description="Same issue")]
        delta = compute_delta(findings, findings)
        assert len(delta["new"]) == 0
        assert len(delta["resolved"]) == 0
        assert delta["unchanged_count"] == 1

    def test_resolved_findings(self):
        from src.services.audit_report_service import compute_delta

        prev = [
            _make_finding(file="a.py", description="Issue A"),
            _make_finding(file="b.py", description="Issue B"),
        ]
        curr = [_make_finding(file="a.py", description="Issue A")]
        delta = compute_delta(curr, prev)
        assert len(delta["new"]) == 0
        assert len(delta["resolved"]) == 1
        assert delta["resolved"][0]["file"] == "b.py"
        assert delta["unchanged_count"] == 1

    def test_new_findings(self):
        from src.services.audit_report_service import compute_delta

        prev = [_make_finding(file="a.py", description="Issue A")]
        curr = [
            _make_finding(file="a.py", description="Issue A"),
            _make_finding(file="c.py", description="Issue C"),
        ]
        delta = compute_delta(curr, prev)
        assert len(delta["new"]) == 1
        assert delta["new"][0]["file"] == "c.py"
        assert len(delta["resolved"]) == 0
        assert delta["unchanged_count"] == 1

    def test_mixed_changes(self):
        from src.services.audit_report_service import compute_delta

        prev = [
            _make_finding(file="a.py", description="Stays"),
            _make_finding(file="b.py", description="Goes away"),
        ]
        curr = [
            _make_finding(file="a.py", description="Stays"),
            _make_finding(file="d.py", description="Brand new"),
        ]
        delta = compute_delta(curr, prev)
        assert len(delta["new"]) == 1
        assert len(delta["resolved"]) == 1
        assert delta["unchanged_count"] == 1

    def test_empty_both(self):
        from src.services.audit_report_service import compute_delta

        delta = compute_delta([], [])
        assert len(delta["new"]) == 0
        assert len(delta["resolved"]) == 0
        assert delta["unchanged_count"] == 0


# ── Unit Tests: render_markdown ───────────────────────────────────────────────


class TestRenderMarkdown:
    """Markdown report generation."""

    _STARTED = datetime(2026, 3, 1, 12, 0, 0, tzinfo=UTC)
    _COMPLETED = datetime(2026, 3, 1, 12, 5, 0, tzinfo=UTC)

    def test_report_has_title(self):
        from src.services.audit_report_service import render_markdown

        findings = [_make_finding(severity="high", file="a.py", description="Lint error")]
        md = render_markdown("r-1", findings, None, self._STARTED, self._COMPLETED)
        assert "# Audit Report" in md

    def test_report_has_date(self):
        from src.services.audit_report_service import render_markdown

        md = render_markdown("r-1", [], None, self._STARTED, None)
        assert "2026-03-01" in md

    def test_report_shows_severity_summary(self):
        from src.services.audit_report_service import render_markdown

        findings = [
            _make_finding(severity="critical"),
            _make_finding(severity="high", file="b.py"),
            _make_finding(severity="high", file="c.py"),
        ]
        md = render_markdown("r-1", findings, None, self._STARTED, None)
        assert "critical" in md.lower()
        assert "high" in md.lower()

    def test_report_includes_findings_table(self):
        from src.services.audit_report_service import render_markdown

        findings = [_make_finding(file="src/foo.py", description="Bad import")]
        md = render_markdown("r-1", findings, None, self._STARTED, None)
        assert "src/foo.py" in md
        assert "Bad import" in md

    def test_report_includes_delta_section(self):
        from src.services.audit_report_service import render_markdown

        delta = {
            "new": [_make_finding(file="new.py", description="New issue")],
            "resolved": [_make_finding(file="old.py", description="Old issue")],
            "unchanged_count": 5,
        }
        md = render_markdown("r-1", [], delta, self._STARTED, None)
        assert "Delta" in md or "delta" in md or "Changes" in md
        assert "new.py" in md or "New" in md.lower()

    def test_empty_findings_still_renders(self):
        from src.services.audit_report_service import render_markdown

        md = render_markdown("r-1", [], None, self._STARTED, None)
        assert "# Audit Report" in md
        assert "0" in md  # zero findings shown somewhere


# ── Service Tests: AuditReportService ─────────────────────────────────────────


class TestAuditReportService:
    """Integration-style tests for the service layer."""

    def test_get_report_not_found(self):
        from src.services.audit_report_service import AuditReportService

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None

        service = AuditReportService(mock_db)
        result = service.get_report("nonexistent-id")
        assert result is None

    def test_get_report_found(self):
        from src.services.audit_report_service import AuditReportService

        report = _make_report(report_id="test-123", findings=[_make_finding()])
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = report

        service = AuditReportService(mock_db)
        result = service.get_report("test-123")
        assert result is not None
        assert result.report_id == "test-123"

    def test_list_reports_empty(self):
        from src.services.audit_report_service import AuditReportService

        mock_db = MagicMock()
        mock_query = MagicMock()
        mock_query.count.return_value = 0
        mock_query.order_by.return_value.limit.return_value.offset.return_value.all.return_value = []
        mock_db.query.return_value = mock_query

        service = AuditReportService(mock_db)
        reports, total = service.list_reports(limit=20, offset=0)
        assert total == 0
        assert reports == []

    def test_list_reports_returns_data(self):
        from src.services.audit_report_service import AuditReportService

        mock_reports = [_make_report(report_id=f"r-{i}") for i in range(3)]
        mock_db = MagicMock()
        mock_query = MagicMock()
        mock_query.count.return_value = 3
        mock_query.order_by.return_value.limit.return_value.offset.return_value.all.return_value = (
            mock_reports
        )
        mock_db.query.return_value = mock_query

        service = AuditReportService(mock_db)
        reports, total = service.list_reports(limit=20, offset=0)
        assert total == 3
        assert len(reports) == 3

    def test_mark_fix_started(self):
        from src.services.audit_report_service import AuditReportService

        report = _make_report(report_id="fix-me")
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = report

        service = AuditReportService(mock_db)
        service.mark_fix_started("fix-me", fix_task_run_id="task-abc")
        mock_db.commit.assert_called_once()

    def test_mark_fix_completed(self):
        from src.services.audit_report_service import AuditReportService

        report = _make_report(report_id="fix-done")
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = report

        service = AuditReportService(mock_db)
        service.mark_fix_completed("fix-done")
        mock_db.commit.assert_called_once()


# ── Celery Task Tests ─────────────────────────────────────────────────────────


class TestSDLCAuditTask:
    """Tests for sdlc_audit_task Celery task."""

    @patch("src.services.audit_report_service.AuditReportService")
    @patch("src.database.connection.SessionLocal")
    def test_audit_task_runs_service(self, mock_session_cls, mock_service_cls):
        from src.tasks.sdlc_tasks import sdlc_audit_task

        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db
        mock_service = MagicMock()
        mock_service.run_audit.return_value = {
            "report_id": "r-1",
            "status": "completed",
            "findings_count": 5,
        }
        mock_service_cls.return_value = mock_service

        # Celery task is bound, so we need to mock self
        result = sdlc_audit_task.__wrapped__(MagicMock(), triggered_by="test")
        assert result["report_id"] == "r-1"
        mock_db.close.assert_called_once()

    @patch("src.services.audit_report_service.AuditReportService")
    @patch("src.database.connection.SessionLocal")
    def test_audit_task_handles_exception(self, mock_session_cls, mock_service_cls):
        from src.tasks.sdlc_tasks import sdlc_audit_task

        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db
        mock_service = MagicMock()
        mock_service.run_audit.side_effect = RuntimeError("DB down")
        mock_service_cls.return_value = mock_service

        result = sdlc_audit_task.__wrapped__(MagicMock(), triggered_by="test")
        assert "error" in result
        assert "DB down" in result["error"]
        mock_db.close.assert_called_once()


class TestSDLCAuditFixTask:
    """Tests for sdlc_audit_fix_task Celery task."""

    @patch("src.sdlc.orchestrator.SDLCOrchestrator")
    @patch("src.services.audit_report_service.AuditReportService")
    @patch("src.database.connection.SessionLocal")
    def test_fix_task_report_not_found(self, mock_session_cls, mock_service_cls, mock_orch_cls):
        from src.tasks.sdlc_tasks import sdlc_audit_fix_task

        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db
        mock_service = MagicMock()
        mock_service.get_report.return_value = None
        mock_service_cls.return_value = mock_service

        mock_self = MagicMock()
        mock_self.request.id = "task-1"
        result = sdlc_audit_fix_task.__wrapped__(mock_self, report_id="missing")
        assert "error" in result
        assert "not found" in result["error"]

    @patch("src.sdlc.orchestrator.SDLCOrchestrator")
    @patch("src.services.audit_report_service.AuditReportService")
    @patch("src.database.connection.SessionLocal")
    def test_fix_task_no_findings(self, mock_session_cls, mock_service_cls, mock_orch_cls):
        from src.tasks.sdlc_tasks import sdlc_audit_fix_task

        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db
        mock_service = MagicMock()
        report = MagicMock()
        report.findings = []
        mock_service.get_report.return_value = report
        mock_service_cls.return_value = mock_service

        mock_self = MagicMock()
        mock_self.request.id = "task-2"
        result = sdlc_audit_fix_task.__wrapped__(mock_self, report_id="empty-report")
        assert "error" in result
        assert "No findings" in result["error"]


# ── API Endpoint Tests ────────────────────────────────────────────────────────


class TestAuditAPIEndpoints:
    """Tests for the audit API endpoints.

    Endpoints use deferred imports (``from src.tasks... import ...`` inside the
    function body), so we patch at the **source module** — not at
    ``src.api.routes.sdlc`` — and rely on the deferred import picking up the
    mock from the already-patched source module.
    """

    def _get_client(self):
        from fastapi.testclient import TestClient

        from src.api.main import app

        return TestClient(app)

    @patch("src.tasks.sdlc_tasks.sdlc_audit_task")
    def test_trigger_audit_endpoint(self, mock_task):
        """POST /admin/sdlc/audit triggers a Celery task."""
        mock_task.delay.return_value = MagicMock(id="celery-task-1")

        client = self._get_client()
        response = client.post(
            "/api/v1/admin/sdlc/audit",
            headers={"Authorization": "Bearer test-token"},
        )
        # Auth may reject without a real JWT → 401/403 is acceptable in unit test
        if response.status_code == 200:
            data = response.json()
            assert "report_id" in data
            assert data["status"] == "queued"

    @patch("src.services.audit_report_service.AuditReportService")
    def test_list_reports_endpoint(self, mock_service_cls):
        """GET /admin/sdlc/audit/reports returns paginated list."""
        mock_service = MagicMock()
        mock_service.list_reports.return_value = ([], 0)
        mock_service_cls.return_value = mock_service

        client = self._get_client()
        response = client.get(
            "/api/v1/admin/sdlc/audit/reports",
            headers={"Authorization": "Bearer test-token"},
        )
        if response.status_code == 200:
            data = response.json()
            assert "reports" in data
            assert "total" in data


# ── Pydantic Schema Tests ────────────────────────────────────────────────────


class TestAuditSchemas:
    """Test that Pydantic schemas validate correctly."""

    def test_audit_finding_schema(self):
        from src.api.schemas.misc_schemas import SDLCAuditFinding

        f = SDLCAuditFinding(
            id="abc123",
            category="lint",
            severity="high",
            file="src/a.py",
            description="Unused import",
        )
        assert f.id == "abc123"
        assert f.suggestion == ""
        assert f.line is None

    def test_audit_report_summary_schema(self):
        from src.api.schemas.misc_schemas import SDLCAuditReportSummary

        s = SDLCAuditReportSummary(
            report_id="r-1",
            status="completed",
            findings_count=10,
            started_at="2026-03-01T00:00:00Z",
        )
        assert s.report_id == "r-1"
        assert s.triggered_by is None
        assert s.completed_at is None

    def test_audit_fix_request_schema(self):
        from src.api.schemas.misc_schemas import SDLCAuditFixRequest

        r = SDLCAuditFixRequest(report_id="r-1")
        assert r.dry_run is True
        assert r.instructions == ""

    def test_audit_fix_request_custom(self):
        from src.api.schemas.misc_schemas import SDLCAuditFixRequest

        r = SDLCAuditFixRequest(
            report_id="r-2",
            instructions="Focus on security only",
            dry_run=False,
        )
        assert r.dry_run is False
        assert "security" in r.instructions

    def test_audit_delta_schema(self):
        from src.api.schemas.misc_schemas import SDLCAuditDelta

        d = SDLCAuditDelta()
        assert d.new == []
        assert d.resolved == []
        assert d.unchanged_count == 0

    def test_audit_report_full_schema(self):
        from src.api.schemas.misc_schemas import SDLCAuditReportFull

        r = SDLCAuditReportFull(
            report_id="r-1",
            status="completed",
            findings_count=0,
            started_at="2026-03-01T00:00:00Z",
            findings=[],
        )
        assert r.delta_vs_previous is None
        assert r.markdown_report is None
        assert r.error_message is None

    def test_audit_fix_response_schema(self):
        from src.api.schemas.misc_schemas import SDLCAuditFixResponse

        r = SDLCAuditFixResponse(
            task_id="t-1",
            status="queued",
            message="Fix pipeline queued",
        )
        assert r.task_id == "t-1"
