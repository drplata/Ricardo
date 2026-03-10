"""Coverage tests for src/api/routes/reports.py — schemas + helpers."""

from datetime import datetime
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from src.api.routes.reports import (
    _issue_refund,
    _parse_iso_date,
    _parse_report_format,
    _parse_report_type,
)
from src.api.schemas.misc_schemas import CreateReportRequest, ReportJobResponse

# ============================================================================
# Schemas
# ============================================================================


class TestCreateReportRequest:
    def test_defaults(self):
        r = CreateReportRequest(report_type="portfolio_summary")
        assert r.format == "html"
        assert r.include_charts is True
        assert r.include_details is True
        assert r.portfolio_id is None
        assert r.start_date is None
        assert r.end_date is None

    def test_all_fields(self):
        r = CreateReportRequest(
            report_type="tax_report",
            format="pdf",
            portfolio_id="123",
            start_date="2025-01-01",
            end_date="2025-12-31",
            include_charts=False,
            include_details=False,
        )
        assert r.format == "pdf"
        assert r.include_charts is False


class TestReportJobResponse:
    def test_minimal(self):
        r = ReportJobResponse(
            job_id="abc123",
            report_type="portfolio_summary",
            format="html",
            status="completed",
            created_at="2026-01-01T00:00:00",
        )
        assert r.completed_at is None
        assert r.file_size is None
        assert r.error is None

    def test_full(self):
        r = ReportJobResponse(
            job_id="abc123",
            report_type="performance",
            format="pdf",
            status="completed",
            created_at="2026-01-01T00:00:00",
            completed_at="2026-01-01T00:01:00",
            file_size=1024,
            error=None,
        )
        assert r.file_size == 1024


# ============================================================================
# _parse_report_type
# ============================================================================


class TestParseReportType:
    def test_valid(self):
        result = _parse_report_type("portfolio_summary")
        assert result.value == "portfolio_summary"

    def test_invalid(self):
        with pytest.raises(HTTPException) as exc_info:
            _parse_report_type("nonexistent_type")
        assert exc_info.value.status_code == 400
        assert "Invalid report_type" in exc_info.value.detail


# ============================================================================
# _parse_report_format
# ============================================================================


class TestParseReportFormat:
    def test_valid_html(self):
        result = _parse_report_format("html")
        assert result.value == "html"

    def test_valid_json(self):
        result = _parse_report_format("json")
        assert result.value == "json"

    def test_invalid(self):
        with pytest.raises(HTTPException) as exc_info:
            _parse_report_format("docx")
        assert exc_info.value.status_code == 400
        assert "Invalid format" in exc_info.value.detail


# ============================================================================
# _parse_iso_date
# ============================================================================


class TestParseIsoDate:
    def test_valid_date(self):
        result = _parse_iso_date("2026-01-15", "start_date")
        assert isinstance(result, datetime)
        assert result.year == 2026
        assert result.month == 1
        assert result.day == 15

    def test_valid_datetime_with_z(self):
        result = _parse_iso_date("2026-06-01T12:00:00Z", "end_date")
        assert isinstance(result, datetime)

    def test_invalid(self):
        with pytest.raises(HTTPException) as exc_info:
            _parse_iso_date("not-a-date", "start_date")
        assert exc_info.value.status_code == 400
        assert "start_date" in exc_info.value.detail


# ============================================================================
# _issue_refund
# ============================================================================


class TestIssueRefund:
    @patch("src.services.billing_service.BillingService")
    def test_successful_refund(self, MockBilling):
        db = MagicMock()
        instance = MockBilling.return_value
        result = MagicMock()
        result.success = True
        result.credits_deducted = 2.0
        instance.refund_credits.return_value = result

        # Should not raise
        _issue_refund(1, "report_generation", "report_generation_failed", db)
        instance.refund_credits.assert_called_once_with(
            1, "report_generation", "report_generation_failed"
        )

    @patch("src.services.billing_service.BillingService")
    def test_failed_refund(self, MockBilling):
        db = MagicMock()
        instance = MockBilling.return_value
        result = MagicMock()
        result.success = False
        instance.refund_credits.return_value = result

        # Should not raise even when refund fails
        _issue_refund(1, "report_generation", "failed", db)

    @patch("src.services.billing_service.BillingService", side_effect=Exception("boom"))
    def test_exception_during_refund(self, MockBilling):
        db = MagicMock()
        # Should not raise — errors are caught and logged
        _issue_refund(1, "report_generation", "error", db)
