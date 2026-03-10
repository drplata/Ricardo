"""Tests for src/services/report_service – enums, ReportConfig, ReportJob,
formatters, data gatherers, and ReportService."""

from __future__ import annotations

import json
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import pytest

from src.services.report_service import (
    BaseReportFormatter,
    ExcelReportFormatter,
    HTMLReportFormatter,
    JSONReportFormatter,
    PDFReportFormatter,
    ReportConfig,
    ReportDataGatherer,
    ReportFormat,
    ReportJob,
    ReportService,
    ReportType,
    get_report_service,
)

# ═══════════════════════════════════════════════════════════════════════
# Fixtures
# ═══════════════════════════════════════════════════════════════════════

SAMPLE_PORTFOLIO_DATA = {
    "user_id": "1",
    "generated_at": "2026-02-24T12:00:00+00:00",
    "portfolios": [
        {
            "portfolio_id": "10",
            "name": "Growth Portfolio",
            "total_value": 50000.00,
            "total_cost": 40000.00,
            "total_gain": 10000.00,
            "total_gain_pct": 25.00,
            "positions": [
                {
                    "symbol": "AAPL",
                    "company_name": "Apple Inc",
                    "shares": 50.0,
                    "current_price": 180.00,
                    "market_value": 9000.00,
                    "cost_basis": 7500.00,
                    "gain": 1500.00,
                    "gain_pct": 20.00,
                    "weight": 18.00,
                    "purchase_date": "2024-06-15",
                },
                {
                    "symbol": "MSFT",
                    "company_name": "Microsoft Corp",
                    "shares": 30.0,
                    "current_price": 410.00,
                    "market_value": 12300.00,
                    "cost_basis": 10000.00,
                    "gain": 2300.00,
                    "gain_pct": 23.00,
                    "weight": 24.60,
                    "purchase_date": "2024-03-01",
                },
            ],
        },
    ],
}

SAMPLE_PERFORMANCE_DATA = {
    "period": {
        "start": "2025-01-01T00:00:00+00:00",
        "end": "2026-01-01T00:00:00+00:00",
    },
    "returns": {
        "total_return": 12.50,
        "annualized_return": 12.50,
        "ytd_return": 8.30,
        "total_cost": 40000.0,
        "total_value": 45000.0,
        "net_gain": 5000.0,
    },
    "risk_metrics": {
        "sharpe_ratio": 1.45,
        "volatility": 18.20,
        "max_drawdown": -12.50,
    },
    "portfolios_included": 1,
}

SAMPLE_TAX_DATA = {
    "tax_year": 2025,
    "total_sell_proceeds": 15000.00,
    "transaction_count": 2,
    "transactions": [
        {
            "date": "2025-06-15",
            "symbol": "TSLA",
            "action": "sell",
            "shares": 10.0,
            "proceeds": 8500.00,
            "order_id": 101,
            "is_paper": False,
        },
        {
            "date": "2025-09-20",
            "symbol": "NVDA",
            "action": "sell",
            "shares": 5.0,
            "proceeds": 6500.00,
            "order_id": 102,
            "is_paper": True,
        },
    ],
    "realized_gains": {"short_term": 3000, "long_term": 5000, "total": 8000},
    "realized_losses": {"short_term": 500, "long_term": 200, "total": 700},
    "dividends": {"qualified": 1200, "ordinary": 400, "total": 1600},
    "net_gain": 7300,
    "note": "Cost basis calculation requires purchase records.",
}

SAMPLE_TRADING_DATA = {
    "period": {"start": "2025-01-01T00:00:00", "end": "2026-01-01T00:00:00"},
    "summary": {
        "total_trades": 25,
        "buy_trades": 15,
        "sell_trades": 10,
        "total_volume": 120000.00,
        "total_fees": 49.99,
    },
    "trades": [
        {
            "date": "2025-12-01",
            "symbol": "AAPL",
            "side": "buy",
            "quantity": 10,
            "price": 175.00,
            "total": 1750.00,
            "fees": 1.99,
            "status": "filled",
            "is_paper": False,
            "order_type": "market",
        },
        {
            "date": "2025-12-15",
            "symbol": "MSFT",
            "side": "sell",
            "quantity": 5,
            "price": 400.00,
            "total": 2000.00,
            "fees": 1.99,
            "status": "filled",
            "is_paper": True,
            "order_type": "limit",
        },
    ],
}


@pytest.fixture()
def html_cfg():
    return ReportConfig(report_type=ReportType.PORTFOLIO_SUMMARY, format=ReportFormat.HTML)


@pytest.fixture()
def json_cfg():
    return ReportConfig(report_type=ReportType.PORTFOLIO_SUMMARY, format=ReportFormat.JSON)


@pytest.fixture()
def pdf_cfg():
    return ReportConfig(report_type=ReportType.PORTFOLIO_SUMMARY, format=ReportFormat.PDF)


@pytest.fixture()
def excel_cfg():
    return ReportConfig(report_type=ReportType.PORTFOLIO_SUMMARY, format=ReportFormat.EXCEL)


@pytest.fixture()
def service():
    return ReportService()


# ═══════════════════════════════════════════════════════════════════════
# ReportType enum
# ═══════════════════════════════════════════════════════════════════════


class TestReportType:
    def test_values(self):
        assert ReportType.PORTFOLIO_SUMMARY == "portfolio_summary"
        assert ReportType.PERFORMANCE == "performance"
        assert ReportType.TAX_REPORT == "tax_report"
        assert ReportType.TRADING_ACTIVITY == "trading_activity"
        assert ReportType.HOLDINGS == "holdings"
        assert ReportType.ANALYSIS == "analysis"
        assert ReportType.RISK == "risk"

    def test_count(self):
        assert len(ReportType) == 7


# ═══════════════════════════════════════════════════════════════════════
# ReportFormat enum
# ═══════════════════════════════════════════════════════════════════════


class TestReportFormat:
    def test_values(self):
        assert ReportFormat.PDF == "pdf"
        assert ReportFormat.HTML == "html"
        assert ReportFormat.EXCEL == "excel"
        assert ReportFormat.JSON == "json"

    def test_count(self):
        assert len(ReportFormat) == 4


# ═══════════════════════════════════════════════════════════════════════
# ReportConfig
# ═══════════════════════════════════════════════════════════════════════


class TestReportConfig:
    def test_defaults(self):
        cfg = ReportConfig(report_type=ReportType.PERFORMANCE)
        assert cfg.report_type == ReportType.PERFORMANCE
        assert cfg.format == ReportFormat.PDF
        assert cfg.include_charts is True
        assert cfg.include_details is True
        assert cfg.start_date is not None
        assert cfg.end_date is not None

    def test_post_init_dates(self):
        cfg = ReportConfig(report_type=ReportType.TAX_REPORT)
        diff = abs((datetime.now(UTC) - cfg.end_date).total_seconds())
        assert diff < 5
        span = (cfg.end_date - cfg.start_date).days
        assert span == 365

    def test_custom_dates(self):
        start = datetime(2024, 1, 1, tzinfo=UTC)
        end = datetime(2024, 6, 30, tzinfo=UTC)
        cfg = ReportConfig(
            report_type=ReportType.HOLDINGS,
            start_date=start,
            end_date=end,
        )
        assert cfg.start_date == start
        assert cfg.end_date == end

    def test_custom_format(self):
        cfg = ReportConfig(
            report_type=ReportType.ANALYSIS,
            format=ReportFormat.HTML,
            include_charts=False,
        )
        assert cfg.format == ReportFormat.HTML
        assert cfg.include_charts is False


# ═══════════════════════════════════════════════════════════════════════
# ReportJob
# ═══════════════════════════════════════════════════════════════════════


class TestReportJob:
    def test_creation(self):
        cfg = ReportConfig(report_type=ReportType.PERFORMANCE)
        job = ReportJob(job_id="rj_1", user_id="u1", config=cfg)
        assert job.status == "pending"
        assert job.completed_at is None
        assert job.error is None

    def test_to_dict(self):
        cfg = ReportConfig(report_type=ReportType.TAX_REPORT, format=ReportFormat.EXCEL)
        job = ReportJob(job_id="rj_2", user_id="u2", config=cfg, status="completed", file_size=2048)
        d = job.to_dict()
        assert d["job_id"] == "rj_2"
        assert d["report_type"] == "tax_report"
        assert d["format"] == "excel"
        assert d["status"] == "completed"
        assert d["file_size"] == 2048

    def test_to_dict_none_completed(self):
        cfg = ReportConfig(report_type=ReportType.RISK)
        job = ReportJob(job_id="rj_3", user_id="u3", config=cfg)
        d = job.to_dict()
        assert d["completed_at"] is None
        assert d["error"] is None

    def test_to_dict_with_completed_at(self):
        cfg = ReportConfig(report_type=ReportType.PERFORMANCE)
        now = datetime.now(UTC)
        job = ReportJob(
            job_id="rj_4",
            user_id="u4",
            config=cfg,
            status="completed",
            completed_at=now,
        )
        d = job.to_dict()
        assert d["completed_at"] == now.isoformat()

    def test_to_dict_with_error(self):
        cfg = ReportConfig(report_type=ReportType.HOLDINGS)
        job = ReportJob(
            job_id="rj_5",
            user_id="u5",
            config=cfg,
            status="failed",
            error="Something broke",
        )
        d = job.to_dict()
        assert d["status"] == "failed"
        assert d["error"] == "Something broke"


# ═══════════════════════════════════════════════════════════════════════
# BaseReportFormatter
# ═══════════════════════════════════════════════════════════════════════


class TestBaseReportFormatter:
    def test_not_implemented(self, html_cfg):
        with pytest.raises(NotImplementedError):
            BaseReportFormatter().format({}, html_cfg)


# ═══════════════════════════════════════════════════════════════════════
# HTMLReportFormatter
# ═══════════════════════════════════════════════════════════════════════


class TestHTMLReportFormatter:
    def test_format_returns_bytes(self, html_cfg):
        fmt = HTMLReportFormatter()
        result = fmt.format(SAMPLE_PORTFOLIO_DATA, html_cfg)
        assert isinstance(result, bytes)

    def test_html_contains_title(self, html_cfg):
        fmt = HTMLReportFormatter()
        result = fmt.format(SAMPLE_PORTFOLIO_DATA, html_cfg).decode("utf-8")
        assert "Portfolio Summary Report" in result

    def test_html_contains_portfolio_name(self, html_cfg):
        fmt = HTMLReportFormatter()
        result = fmt.format(SAMPLE_PORTFOLIO_DATA, html_cfg).decode("utf-8")
        assert "Growth Portfolio" in result

    def test_html_contains_positions(self, html_cfg):
        fmt = HTMLReportFormatter()
        result = fmt.format(SAMPLE_PORTFOLIO_DATA, html_cfg).decode("utf-8")
        assert "AAPL" in result
        assert "MSFT" in result

    def test_html_contains_footer(self, html_cfg):
        fmt = HTMLReportFormatter()
        result = fmt.format(SAMPLE_PORTFOLIO_DATA, html_cfg).decode("utf-8")
        assert "Strategy Investor" in result

    def test_html_doctype(self, html_cfg):
        fmt = HTMLReportFormatter()
        result = fmt.format(SAMPLE_PORTFOLIO_DATA, html_cfg).decode("utf-8")
        assert result.startswith("<!DOCTYPE html>")

    def test_format_performance(self):
        cfg = ReportConfig(report_type=ReportType.PERFORMANCE, format=ReportFormat.HTML)
        fmt = HTMLReportFormatter()
        result = fmt.format(SAMPLE_PERFORMANCE_DATA, cfg).decode("utf-8")
        assert "Performance Report" in result
        assert "Total Return" in result
        assert "Sharpe Ratio" in result

    def test_format_tax_report(self):
        cfg = ReportConfig(report_type=ReportType.TAX_REPORT, format=ReportFormat.HTML)
        fmt = HTMLReportFormatter()
        result = fmt.format(SAMPLE_TAX_DATA, cfg).decode("utf-8")
        assert "Tax Report" in result
        assert "Tax Year 2025" in result
        assert "Dividends" in result

    def test_format_trading_activity(self):
        cfg = ReportConfig(report_type=ReportType.TRADING_ACTIVITY, format=ReportFormat.HTML)
        fmt = HTMLReportFormatter()
        result = fmt.format(SAMPLE_TRADING_DATA, cfg).decode("utf-8")
        assert "Trading Activity Report" in result
        assert "Total Trades" in result
        assert "AAPL" in result

    def test_format_unknown_type_fallback(self):
        cfg = ReportConfig(report_type=ReportType.HOLDINGS, format=ReportFormat.HTML)
        fmt = HTMLReportFormatter()
        result = fmt.format({"some": "data"}, cfg).decode("utf-8")
        assert "Holdings Report" in result
        # Falls through to the <pre> fallback
        assert "<pre>" in result

    def test_get_title_all_types(self):
        fmt = HTMLReportFormatter()
        for rt in ReportType:
            title = fmt._get_title(rt)
            assert isinstance(title, str)
            assert len(title) > 0

    def test_negative_gain_class(self):
        data = {
            "portfolios": [
                {
                    "name": "Loss Portfolio",
                    "total_value": 8000.00,
                    "total_cost": 10000.00,
                    "total_gain": -2000.00,
                    "total_gain_pct": -20.00,
                    "positions": [
                        {
                            "symbol": "GME",
                            "shares": 50,
                            "current_price": 20.00,
                            "market_value": 1000.00,
                            "cost_basis": 5000.00,
                            "gain": -4000.00,
                            "gain_pct": -80.00,
                            "weight": 12.50,
                        }
                    ],
                }
            ]
        }
        cfg = ReportConfig(report_type=ReportType.PORTFOLIO_SUMMARY, format=ReportFormat.HTML)
        result = HTMLReportFormatter().format(data, cfg).decode("utf-8")
        assert "negative" in result  # CSS class for negative gains

    def test_empty_portfolios(self):
        data = {"portfolios": []}
        cfg = ReportConfig(report_type=ReportType.PORTFOLIO_SUMMARY, format=ReportFormat.HTML)
        result = HTMLReportFormatter().format(data, cfg).decode("utf-8")
        assert "Portfolio Summary Report" in result

    def test_trading_activity_empty_trades(self):
        data = {"summary": {"total_trades": 0, "total_volume": 0, "total_fees": 0}, "trades": []}
        cfg = ReportConfig(report_type=ReportType.TRADING_ACTIVITY, format=ReportFormat.HTML)
        result = HTMLReportFormatter().format(data, cfg).decode("utf-8")
        assert "Trading Activity Report" in result


# ═══════════════════════════════════════════════════════════════════════
# JSONReportFormatter
# ═══════════════════════════════════════════════════════════════════════


class TestJSONReportFormatter:
    def test_format_returns_bytes(self, json_cfg):
        fmt = JSONReportFormatter()
        result = fmt.format(SAMPLE_PORTFOLIO_DATA, json_cfg)
        assert isinstance(result, bytes)

    def test_format_valid_json(self, json_cfg):
        fmt = JSONReportFormatter()
        result = fmt.format(SAMPLE_PORTFOLIO_DATA, json_cfg)
        parsed = json.loads(result)
        assert "report_type" in parsed
        assert parsed["report_type"] == "portfolio_summary"
        assert "data" in parsed
        assert "generated_at" in parsed

    def test_format_includes_period(self, json_cfg):
        fmt = JSONReportFormatter()
        result = json.loads(fmt.format(SAMPLE_PORTFOLIO_DATA, json_cfg))
        assert "period" in result
        assert "start" in result["period"]
        assert "end" in result["period"]


# ═══════════════════════════════════════════════════════════════════════
# PDFReportFormatter
# ═══════════════════════════════════════════════════════════════════════


class TestPDFReportFormatter:
    def test_format_returns_bytes(self, pdf_cfg):
        fmt = PDFReportFormatter()
        result = fmt.format(SAMPLE_PORTFOLIO_DATA, pdf_cfg)
        assert isinstance(result, bytes)

    def test_format_produces_real_pdf(self, pdf_cfg):
        """Real PDFs start with the %PDF- magic header."""
        fmt = PDFReportFormatter()
        result = fmt.format(SAMPLE_PORTFOLIO_DATA, pdf_cfg)
        assert result[:5] == b"%PDF-"

    def test_format_nonzero_length(self, pdf_cfg):
        fmt = PDFReportFormatter()
        result = fmt.format(SAMPLE_PORTFOLIO_DATA, pdf_cfg)
        assert len(result) > 500  # Real PDF should be several KB

    def test_format_performance(self):
        cfg = ReportConfig(report_type=ReportType.PERFORMANCE, format=ReportFormat.PDF)
        fmt = PDFReportFormatter()
        result = fmt.format(SAMPLE_PERFORMANCE_DATA, cfg)
        assert result[:5] == b"%PDF-"

    def test_format_tax_report(self):
        cfg = ReportConfig(report_type=ReportType.TAX_REPORT, format=ReportFormat.PDF)
        fmt = PDFReportFormatter()
        result = fmt.format(SAMPLE_TAX_DATA, cfg)
        assert result[:5] == b"%PDF-"

    def test_format_trading_activity(self):
        cfg = ReportConfig(report_type=ReportType.TRADING_ACTIVITY, format=ReportFormat.PDF)
        fmt = PDFReportFormatter()
        result = fmt.format(SAMPLE_TRADING_DATA, cfg)
        assert result[:5] == b"%PDF-"

    def test_format_unknown_type_fallback(self):
        """Unknown report types fall back to portfolio_summary layout."""
        cfg = ReportConfig(report_type=ReportType.HOLDINGS, format=ReportFormat.PDF)
        fmt = PDFReportFormatter()
        result = fmt.format(SAMPLE_PORTFOLIO_DATA, cfg)
        assert result[:5] == b"%PDF-"

    def test_format_empty_data(self, pdf_cfg):
        """Even empty data should produce a valid PDF (title + footer)."""
        fmt = PDFReportFormatter()
        result = fmt.format({}, pdf_cfg)
        assert result[:5] == b"%PDF-"

    def test_format_negative_gains(self):
        """Negative gains should render without error."""
        data = {
            "portfolios": [
                {
                    "name": "Loss Portfolio",
                    "total_value": 8000.00,
                    "total_gain": -2000.00,
                    "total_gain_pct": -20.00,
                    "positions": [
                        {
                            "symbol": "GME",
                            "shares": 50,
                            "current_price": 20.00,
                            "market_value": 1000.00,
                            "cost_basis": 5000.00,
                            "gain": -4000.00,
                            "gain_pct": -80.00,
                            "weight": 12.50,
                        }
                    ],
                }
            ]
        }
        cfg = ReportConfig(report_type=ReportType.PORTFOLIO_SUMMARY, format=ReportFormat.PDF)
        result = PDFReportFormatter().format(data, cfg)
        assert result[:5] == b"%PDF-"


# ═══════════════════════════════════════════════════════════════════════
# ExcelReportFormatter
# ═══════════════════════════════════════════════════════════════════════


class TestExcelReportFormatter:
    def test_format_returns_bytes(self, excel_cfg):
        fmt = ExcelReportFormatter()
        result = fmt.format(SAMPLE_PORTFOLIO_DATA, excel_cfg)
        assert isinstance(result, bytes)
        assert len(result) > 0

    def test_format_is_valid_xlsx(self, excel_cfg):
        """XLSX files start with PK (ZIP signature)."""
        fmt = ExcelReportFormatter()
        result = fmt.format(SAMPLE_PORTFOLIO_DATA, excel_cfg)
        assert result[:2] == b"PK"  # ZIP/XLSX magic bytes

    def test_portfolio_summary_content(self, excel_cfg):
        import io

        from openpyxl import load_workbook

        fmt = ExcelReportFormatter()
        result = fmt.format(SAMPLE_PORTFOLIO_DATA, excel_cfg)
        wb = load_workbook(io.BytesIO(result))
        ws = wb.active
        assert ws.title == "Portfolio Summary"
        # Check title cell
        assert ws.cell(row=1, column=1).value == "Portfolio Summary Report"
        # Check portfolio name appears
        found = False
        for row in ws.iter_rows(min_row=1, max_row=20, values_only=True):
            if row[0] == "Growth Portfolio":
                found = True
                break
        assert found, "Portfolio name 'Growth Portfolio' not found in worksheet"

    def test_performance_report(self):
        import io

        from openpyxl import load_workbook

        cfg = ReportConfig(report_type=ReportType.PERFORMANCE, format=ReportFormat.EXCEL)
        fmt = ExcelReportFormatter()
        result = fmt.format(SAMPLE_PERFORMANCE_DATA, cfg)
        wb = load_workbook(io.BytesIO(result))
        ws = wb.active
        assert ws.cell(row=1, column=1).value == "Performance Report"

    def test_tax_report(self):
        import io

        from openpyxl import load_workbook

        cfg = ReportConfig(report_type=ReportType.TAX_REPORT, format=ReportFormat.EXCEL)
        fmt = ExcelReportFormatter()
        result = fmt.format(SAMPLE_TAX_DATA, cfg)
        wb = load_workbook(io.BytesIO(result))
        ws = wb.active
        assert "Tax Report" in str(ws.cell(row=1, column=1).value)

    def test_trading_activity_report(self):
        import io

        from openpyxl import load_workbook

        cfg = ReportConfig(report_type=ReportType.TRADING_ACTIVITY, format=ReportFormat.EXCEL)
        fmt = ExcelReportFormatter()
        result = fmt.format(SAMPLE_TRADING_DATA, cfg)
        wb = load_workbook(io.BytesIO(result))
        ws = wb.active
        assert ws.cell(row=1, column=1).value == "Trading Activity Report"

    def test_generic_fallback(self):
        import io

        from openpyxl import load_workbook

        cfg = ReportConfig(report_type=ReportType.HOLDINGS, format=ReportFormat.EXCEL)
        fmt = ExcelReportFormatter()
        result = fmt.format({"key1": "value1", "key2": [1, 2, 3]}, cfg)
        wb = load_workbook(io.BytesIO(result))
        ws = wb.active
        assert ws.cell(row=1, column=1).value == "Report"

    def test_write_header_row(self):
        from openpyxl import Workbook
        from openpyxl.styles import Font, PatternFill

        fmt = ExcelReportFormatter()
        wb = Workbook()
        ws = wb.active
        hfont = Font(bold=True)
        hfill = PatternFill(start_color="F8F9FA", end_color="F8F9FA", fill_type="solid")
        fmt._write_header_row(ws, 1, ["A", "B", "C"], hfont, hfill)
        assert ws.cell(row=1, column=1).value == "A"
        assert ws.cell(row=1, column=2).value == "B"
        assert ws.cell(row=1, column=3).value == "C"

    def test_portfolio_summary_positions(self):
        import io

        from openpyxl import load_workbook

        cfg = ReportConfig(report_type=ReportType.PORTFOLIO_SUMMARY, format=ReportFormat.EXCEL)
        fmt = ExcelReportFormatter()
        result = fmt.format(SAMPLE_PORTFOLIO_DATA, cfg)
        wb = load_workbook(io.BytesIO(result))
        ws = wb.active
        # Search for AAPL in the worksheet
        found_aapl = False
        for row in ws.iter_rows(min_row=1, max_row=30, values_only=True):
            if row[0] == "AAPL":
                found_aapl = True
                break
        assert found_aapl, "AAPL position not found in Excel output"

    def test_empty_portfolios_excel(self, excel_cfg):
        fmt = ExcelReportFormatter()
        data = {"generated_at": "2026-01-01", "portfolios": []}
        result = fmt.format(data, excel_cfg)
        assert isinstance(result, bytes)
        assert len(result) > 0


# ═══════════════════════════════════════════════════════════════════════
# ReportService
# ═══════════════════════════════════════════════════════════════════════


class TestReportService:
    def test_create_report_job(self, service):
        cfg = ReportConfig(report_type=ReportType.PERFORMANCE)
        job = service.create_report_job("u1", cfg)
        assert job.job_id is not None
        assert job.user_id == "u1"
        assert job.status == "pending"

    def test_create_report_job_stored(self, service):
        cfg = ReportConfig(report_type=ReportType.PERFORMANCE)
        job = service.create_report_job("u1", cfg)
        assert service.get_job(job.job_id) is job

    def test_get_job_not_found(self, service):
        assert service.get_job("nonexistent") is None

    def test_generate_report_html(self, service):
        cfg = ReportConfig(report_type=ReportType.PORTFOLIO_SUMMARY, format=ReportFormat.HTML)
        mock_db = MagicMock()
        with patch.object(
            service._data_gatherer,
            "get_portfolio_summary",
            return_value=SAMPLE_PORTFOLIO_DATA,
        ):
            content = service.generate_report("1", cfg, db=mock_db)
        assert isinstance(content, bytes)
        assert b"Portfolio Summary Report" in content

    def test_generate_report_json(self, service):
        cfg = ReportConfig(report_type=ReportType.PORTFOLIO_SUMMARY, format=ReportFormat.JSON)
        mock_db = MagicMock()
        with patch.object(
            service._data_gatherer,
            "get_portfolio_summary",
            return_value=SAMPLE_PORTFOLIO_DATA,
        ):
            content = service.generate_report("1", cfg, db=mock_db)
        parsed = json.loads(content)
        assert parsed["report_type"] == "portfolio_summary"

    def test_generate_report_pdf(self, service):
        cfg = ReportConfig(report_type=ReportType.PORTFOLIO_SUMMARY, format=ReportFormat.PDF)
        mock_db = MagicMock()
        with patch.object(
            service._data_gatherer,
            "get_portfolio_summary",
            return_value=SAMPLE_PORTFOLIO_DATA,
        ):
            content = service.generate_report("1", cfg, db=mock_db)
        assert content[:5] == b"%PDF-"

    def test_generate_report_excel(self, service):
        cfg = ReportConfig(report_type=ReportType.PORTFOLIO_SUMMARY, format=ReportFormat.EXCEL)
        mock_db = MagicMock()
        with patch.object(
            service._data_gatherer,
            "get_portfolio_summary",
            return_value=SAMPLE_PORTFOLIO_DATA,
        ):
            content = service.generate_report("1", cfg, db=mock_db)
        assert content[:2] == b"PK"

    def test_generate_report_no_db_raises(self, service):
        cfg = ReportConfig(report_type=ReportType.PORTFOLIO_SUMMARY)
        with pytest.raises(ValueError, match="Database session is required"):
            service.generate_report("1", cfg, db=None)

    def test_process_job_success(self, service):
        cfg = ReportConfig(report_type=ReportType.PORTFOLIO_SUMMARY, format=ReportFormat.HTML)
        job = service.create_report_job("1", cfg)
        mock_db = MagicMock()
        with patch.object(
            service._data_gatherer,
            "get_portfolio_summary",
            return_value=SAMPLE_PORTFOLIO_DATA,
        ):
            content = service.process_job(job.job_id, db=mock_db)
        assert content is not None
        assert job.status == "completed"
        assert job.completed_at is not None
        assert job.file_size == len(content)

    def test_process_job_failure(self, service):
        cfg = ReportConfig(report_type=ReportType.PORTFOLIO_SUMMARY, format=ReportFormat.HTML)
        job = service.create_report_job("1", cfg)
        with patch.object(
            service._data_gatherer,
            "get_portfolio_summary",
            side_effect=RuntimeError("DB down"),
        ):
            content = service.process_job(job.job_id, db=MagicMock())
        assert content is None
        assert job.status == "failed"
        assert "DB down" in job.error

    def test_process_job_not_found(self, service):
        assert service.process_job("nonexistent") is None

    def test_formatters_initialized(self, service):
        assert ReportFormat.HTML in service._formatters
        assert ReportFormat.JSON in service._formatters
        assert ReportFormat.PDF in service._formatters
        assert ReportFormat.EXCEL in service._formatters


# ═══════════════════════════════════════════════════════════════════════
# ReportService._gather_data routing
# ═══════════════════════════════════════════════════════════════════════


class TestGatherDataRouting:
    """Test that _gather_data routes to the correct gatherer method for each report type."""

    def test_portfolio_summary_route(self, service):
        cfg = ReportConfig(report_type=ReportType.PORTFOLIO_SUMMARY)
        mock_db = MagicMock()
        with patch.object(
            service._data_gatherer, "get_portfolio_summary", return_value={"ok": True}
        ) as m:
            result = service._gather_data("1", cfg, db=mock_db)
        m.assert_called_once()
        assert result == {"ok": True}

    def test_performance_route(self, service):
        cfg = ReportConfig(report_type=ReportType.PERFORMANCE)
        mock_db = MagicMock()
        with patch.object(
            service._data_gatherer, "get_performance_data", return_value={"perf": True}
        ) as m:
            result = service._gather_data("1", cfg, db=mock_db)
        m.assert_called_once()
        assert result == {"perf": True}

    def test_tax_report_route(self, service):
        cfg = ReportConfig(report_type=ReportType.TAX_REPORT)
        mock_db = MagicMock()
        with patch.object(service._data_gatherer, "get_tax_data", return_value={"tax": True}) as m:
            result = service._gather_data("1", cfg, db=mock_db)
        m.assert_called_once()
        assert result == {"tax": True}

    def test_trading_activity_route(self, service):
        cfg = ReportConfig(report_type=ReportType.TRADING_ACTIVITY)
        mock_db = MagicMock()
        with patch.object(
            service._data_gatherer, "get_trading_activity", return_value={"trades": True}
        ) as m:
            result = service._gather_data("1", cfg, db=mock_db)
        m.assert_called_once()
        assert result == {"trades": True}

    def test_holdings_routes_to_portfolio_summary(self, service):
        cfg = ReportConfig(report_type=ReportType.HOLDINGS)
        mock_db = MagicMock()
        with patch.object(
            service._data_gatherer, "get_portfolio_summary", return_value={"hold": True}
        ) as m:
            result = service._gather_data("1", cfg, db=mock_db)
        m.assert_called_once()
        assert result == {"hold": True}

    def test_risk_routes_to_portfolio_summary(self, service):
        cfg = ReportConfig(report_type=ReportType.RISK)
        mock_db = MagicMock()
        with patch.object(
            service._data_gatherer, "get_portfolio_summary", return_value={"risk": True}
        ) as m:
            service._gather_data("1", cfg, db=mock_db)
        m.assert_called_once()

    def test_analysis_routes_to_portfolio_summary(self, service):
        cfg = ReportConfig(report_type=ReportType.ANALYSIS)
        mock_db = MagicMock()
        with patch.object(
            service._data_gatherer, "get_portfolio_summary", return_value={"analysis": True}
        ) as m:
            service._gather_data("1", cfg, db=mock_db)
        m.assert_called_once()


# ═══════════════════════════════════════════════════════════════════════
# ReportDataGatherer (mocked DB)
# ═══════════════════════════════════════════════════════════════════════


class TestReportDataGatherer:
    """Test the data gatherer with mocked DB sessions."""

    def _make_mock_investment(
        self,
        ticker="AAPL",
        quantity=10,
        purchase_price=150.0,
        current_value=1800.0,
        current_price=180.0,
        company_name="Apple",
        is_deleted=False,
        purchase_date=None,
    ):
        inv = MagicMock()
        inv.ticker = ticker
        inv.quantity = quantity
        inv.purchase_price = purchase_price
        inv.current_value = current_value
        inv.current_price = current_price
        inv.company_name = company_name
        inv.is_deleted = is_deleted
        inv.purchase_date = purchase_date or datetime(2024, 6, 15).date()
        return inv

    def _make_mock_portfolio(self, pid=1, name="Test Portfolio", investments=None):
        port = MagicMock()
        port.id = pid
        port.portfolio_name = name
        port.is_active = True
        port.investments = investments or []
        return port

    def test_get_portfolio_summary_empty(self):
        gatherer = ReportDataGatherer()
        db = MagicMock()
        query_mock = MagicMock()
        query_mock.options.return_value = query_mock
        query_mock.filter.return_value = query_mock
        query_mock.all.return_value = []
        db.query.return_value = query_mock

        result = gatherer.get_portfolio_summary("1", db)
        assert result["user_id"] == "1"
        assert result["portfolios"] == []

    def test_get_portfolio_summary_with_data(self):
        gatherer = ReportDataGatherer()
        inv1 = self._make_mock_investment(
            ticker="AAPL", quantity=10, purchase_price=150.0, current_value=1800.0
        )
        inv2 = self._make_mock_investment(
            ticker="MSFT", quantity=5, purchase_price=300.0, current_value=2050.0
        )
        port = self._make_mock_portfolio(investments=[inv1, inv2])

        db = MagicMock()
        query_mock = MagicMock()
        query_mock.options.return_value = query_mock
        query_mock.filter.return_value = query_mock
        query_mock.all.return_value = [port]
        db.query.return_value = query_mock

        result = gatherer.get_portfolio_summary("1", db)
        assert len(result["portfolios"]) == 1
        p = result["portfolios"][0]
        assert p["name"] == "Test Portfolio"
        assert len(p["positions"]) == 2
        assert p["total_value"] == 3850.0  # 1800 + 2050

    def test_get_portfolio_summary_filters_deleted(self):
        gatherer = ReportDataGatherer()
        inv_active = self._make_mock_investment(ticker="AAPL", is_deleted=False)
        inv_deleted = self._make_mock_investment(ticker="GME", is_deleted=True)
        port = self._make_mock_portfolio(investments=[inv_active, inv_deleted])

        db = MagicMock()
        query_mock = MagicMock()
        query_mock.options.return_value = query_mock
        query_mock.filter.return_value = query_mock
        query_mock.all.return_value = [port]
        db.query.return_value = query_mock

        result = gatherer.get_portfolio_summary("1", db)
        positions = result["portfolios"][0]["positions"]
        assert len(positions) == 1
        assert positions[0]["symbol"] == "AAPL"

    def test_get_portfolio_summary_with_portfolio_id(self):
        gatherer = ReportDataGatherer()
        db = MagicMock()
        query_mock = MagicMock()
        query_mock.options.return_value = query_mock
        query_mock.filter.return_value = query_mock
        query_mock.all.return_value = []
        db.query.return_value = query_mock

        gatherer.get_portfolio_summary("1", db, portfolio_id="5")
        # filter should be called multiple times (user_id + is_active + portfolio_id)
        assert query_mock.filter.call_count >= 2

    def test_get_portfolio_summary_invalid_portfolio_id(self):
        """Invalid portfolio_id should be silently ignored (logged warning)."""
        gatherer = ReportDataGatherer()
        db = MagicMock()
        query_mock = MagicMock()
        query_mock.options.return_value = query_mock
        query_mock.filter.return_value = query_mock
        query_mock.all.return_value = []
        db.query.return_value = query_mock

        # Should not raise
        result = gatherer.get_portfolio_summary("1", db, portfolio_id="not-a-number")
        assert result["portfolios"] == []

    def test_get_portfolio_summary_zero_cost(self):
        """Test zero cost basis doesn't cause division by zero."""
        gatherer = ReportDataGatherer()
        inv = self._make_mock_investment(
            ticker="FREE",
            quantity=0,
            purchase_price=0,
            current_value=0,
            current_price=0,
        )
        port = self._make_mock_portfolio(investments=[inv])

        db = MagicMock()
        query_mock = MagicMock()
        query_mock.options.return_value = query_mock
        query_mock.filter.return_value = query_mock
        query_mock.all.return_value = [port]
        db.query.return_value = query_mock

        result = gatherer.get_portfolio_summary("1", db)
        p = result["portfolios"][0]
        assert p["total_gain_pct"] == 0.0
        assert p["positions"][0]["gain_pct"] == 0.0
        assert p["positions"][0]["weight"] == 0.0

    def test_get_performance_data(self):
        gatherer = ReportDataGatherer()
        db = MagicMock()
        # Mock portfolio query
        port_query = MagicMock()
        port_query.filter.return_value = port_query
        port_mock = MagicMock()
        port_mock.id = 1
        port_query.all.return_value = [port_mock]
        # Mock investment query
        inv_query = MagicMock()
        inv_query.filter.return_value = inv_query
        inv_query.one_or_none.return_value = (40000.0, 45000.0)
        db.query.side_effect = [port_query, inv_query]

        result = gatherer.get_performance_data("1", db)
        assert "returns" in result
        assert result["returns"]["total_return"] == 12.5
        assert result["portfolios_included"] == 1

    def test_get_performance_data_empty(self):
        gatherer = ReportDataGatherer()
        db = MagicMock()
        port_query = MagicMock()
        port_query.filter.return_value = port_query
        port_query.all.return_value = []
        db.query.return_value = port_query

        result = gatherer.get_performance_data("1", db)
        assert result["returns"]["total_return"] == 0.0
        assert result["portfolios_included"] == 0

    def test_get_performance_data_with_dates(self):
        gatherer = ReportDataGatherer()
        db = MagicMock()
        port_query = MagicMock()
        port_query.filter.return_value = port_query
        port_mock = MagicMock()
        port_mock.id = 1
        port_query.all.return_value = [port_mock]
        inv_query = MagicMock()
        inv_query.filter.return_value = inv_query
        inv_query.one_or_none.return_value = (10000.0, 12000.0)
        db.query.side_effect = [port_query, inv_query]

        start = datetime(2025, 1, 1, tzinfo=UTC)
        end = datetime(2025, 12, 31, tzinfo=UTC)
        result = gatherer.get_performance_data("1", db, start_date=start, end_date=end)
        assert result["returns"]["total_return"] == 20.0

    def test_get_performance_data_with_portfolio_id(self):
        gatherer = ReportDataGatherer()
        db = MagicMock()
        port_query = MagicMock()
        port_query.filter.return_value = port_query
        port_query.all.return_value = []
        db.query.return_value = port_query

        result = gatherer.get_performance_data("1", db, portfolio_id="5")
        assert result["portfolios_included"] == 0

    def test_get_performance_data_invalid_portfolio_id(self):
        gatherer = ReportDataGatherer()
        db = MagicMock()
        port_query = MagicMock()
        port_query.filter.return_value = port_query
        port_query.all.return_value = []
        db.query.return_value = port_query

        # Should not raise, silently ignored
        result = gatherer.get_performance_data("1", db, portfolio_id="abc")
        assert result["portfolios_included"] == 0

    def test_get_tax_data(self):
        gatherer = ReportDataGatherer()
        db = MagicMock()
        order_mock = MagicMock()
        order_mock.filled_quantity = 10
        order_mock.filled_price = 150.0
        order_mock.executed_at = datetime(2025, 6, 15, tzinfo=UTC)
        order_mock.symbol = "AAPL"
        order_mock.id = 101
        order_mock.is_paper = False

        query_mock = MagicMock()
        query_mock.filter.return_value = query_mock
        query_mock.order_by.return_value = query_mock
        query_mock.all.return_value = [order_mock]
        db.query.return_value = query_mock

        result = gatherer.get_tax_data("1", db, 2025)
        assert result["tax_year"] == 2025
        assert result["transaction_count"] == 1
        assert result["total_sell_proceeds"] == 1500.0
        assert result["transactions"][0]["symbol"] == "AAPL"

    def test_get_tax_data_empty(self):
        gatherer = ReportDataGatherer()
        db = MagicMock()
        query_mock = MagicMock()
        query_mock.filter.return_value = query_mock
        query_mock.order_by.return_value = query_mock
        query_mock.all.return_value = []
        db.query.return_value = query_mock

        result = gatherer.get_tax_data("1", db, 2025)
        assert result["total_sell_proceeds"] == 0.0
        assert result["transaction_count"] == 0

    def test_get_trading_activity(self):
        gatherer = ReportDataGatherer()
        db = MagicMock()

        buy_order = MagicMock()
        buy_order.side = MagicMock()
        buy_order.side.value = "buy"
        buy_order.status = MagicMock()
        buy_order.status.value = "filled"
        buy_order.filled_quantity = 10
        buy_order.filled_price = 150.0
        buy_order.limit_price = 149.0
        buy_order.quantity = 10
        buy_order.created_at = datetime(2025, 12, 1, tzinfo=UTC)
        buy_order.symbol = "AAPL"
        buy_order.is_paper = False
        buy_order.order_type = MagicMock()
        buy_order.order_type.value = "market"
        # Make side comparison work: OrderSide.buy == order.side
        from src.database.models import OrderSide, OrderStatus

        buy_order.side = OrderSide.buy
        buy_order.status = OrderStatus.filled

        query_mock = MagicMock()
        query_mock.filter.return_value = query_mock
        query_mock.order_by.return_value = query_mock
        query_mock.limit.return_value = query_mock
        query_mock.all.return_value = [buy_order]
        db.query.return_value = query_mock

        result = gatherer.get_trading_activity("1", db)
        assert result["summary"]["total_trades"] == 1
        assert result["summary"]["buy_trades"] == 1
        assert result["summary"]["sell_trades"] == 0
        assert len(result["trades"]) == 1

    def test_get_trading_activity_with_dates(self):
        gatherer = ReportDataGatherer()
        db = MagicMock()
        query_mock = MagicMock()
        query_mock.filter.return_value = query_mock
        query_mock.order_by.return_value = query_mock
        query_mock.limit.return_value = query_mock
        query_mock.all.return_value = []
        db.query.return_value = query_mock

        start = datetime(2025, 1, 1, tzinfo=UTC)
        end = datetime(2025, 12, 31, tzinfo=UTC)
        result = gatherer.get_trading_activity("1", db, start_date=start, end_date=end)
        assert result["summary"]["total_trades"] == 0

    def test_get_portfolio_summary_none_values(self):
        """Test with None quantity/prices (edge case)."""
        gatherer = ReportDataGatherer()
        inv = self._make_mock_investment()
        inv.quantity = None
        inv.purchase_price = None
        inv.current_value = None
        inv.current_price = None
        inv.purchase_date = None
        port = self._make_mock_portfolio(investments=[inv])

        db = MagicMock()
        query_mock = MagicMock()
        query_mock.options.return_value = query_mock
        query_mock.filter.return_value = query_mock
        query_mock.all.return_value = [port]
        db.query.return_value = query_mock

        result = gatherer.get_portfolio_summary("1", db)
        pos = result["portfolios"][0]["positions"][0]
        assert pos["shares"] == 0.0
        assert pos["current_price"] == 0.0
        assert pos["purchase_date"] is None


# ═══════════════════════════════════════════════════════════════════════
# get_report_service singleton
# ═══════════════════════════════════════════════════════════════════════


class TestGetReportService:
    def test_returns_report_service(self):
        svc = get_report_service()
        assert isinstance(svc, ReportService)

    def test_returns_same_instance(self):
        svc1 = get_report_service()
        svc2 = get_report_service()
        assert svc1 is svc2
