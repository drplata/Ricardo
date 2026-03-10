"""Tests for src/tasks/analysis_tasks – Celery analysis tasks (0% → ~80%)."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest

from src.tasks.analysis_tasks import (
    batch_analyze_portfolio,
    generate_report,
    refresh_strategy_alignments,
    run_full_analysis,
)

# ── Helpers ──────────────────────────────────────────────────────────────────


@pytest.fixture
def mock_task_tracker():
    with patch("src.tasks.analysis_tasks.task_tracker") as tracker:
        yield tracker


@pytest.fixture
def mock_session():
    """Mock SessionLocal to return a fake DB session."""
    mock_db = MagicMock()
    with patch("src.database.connection.SessionLocal", return_value=mock_db):
        yield mock_db


# ── run_full_analysis ────────────────────────────────────────────────────────


class TestRunFullAnalysis:
    @patch("src.database.connection.SessionLocal")
    @patch("src.services.analysis_service.AnalysisService")
    def test_success(self, mock_analysis_cls, mock_session_factory, mock_task_tracker):
        mock_db = MagicMock()
        mock_session_factory.return_value = mock_db

        mock_service = MagicMock()
        mock_service.run_comprehensive_analysis.return_value = {"score": 85}
        mock_analysis_cls.return_value = mock_service

        result = run_full_analysis(
            user_id="user-1",
            ticker="AAPL",
            analysis_depth="standard",
        )

        assert result["ticker"] == "AAPL"
        assert result["analysis_depth"] == "standard"
        assert result["result"]["score"] == 85
        assert "completed_at" in result
        mock_db.close.assert_called_once()

    @patch("src.database.connection.SessionLocal")
    @patch("src.services.analysis_service.AnalysisService")
    def test_failure_retries(self, mock_analysis_cls, mock_session_factory, mock_task_tracker):
        mock_db = MagicMock()
        mock_session_factory.return_value = mock_db
        mock_analysis_cls.side_effect = RuntimeError("API down")

        with pytest.raises(Exception):
            run_full_analysis(user_id="u", ticker="FAIL")

        mock_task_tracker.update_status.assert_any_call(
            mock_task_tracker.update_status.call_args_list[0][0][0],
            "STARTED",
        )


# ── batch_analyze_portfolio ──────────────────────────────────────────────────


class TestBatchAnalyzePortfolio:
    def test_queues_per_ticker(self, mock_task_tracker):
        with patch.object(run_full_analysis, "delay", return_value=MagicMock(task_id="t1")):
            result = batch_analyze_portfolio(
                user_id="u1",
                portfolio_id="p1",
                tickers=["AAPL", "MSFT", "GOOG"],
            )

        assert result["tickers_queued"] == 3
        assert result["errors"] == []
        assert result["portfolio_id"] == "p1"

    def test_captures_errors(self, mock_task_tracker):
        with patch.object(run_full_analysis, "delay", side_effect=RuntimeError("queue full")):
            result = batch_analyze_portfolio(
                user_id="u1",
                portfolio_id="p1",
                tickers=["AAPL"],
            )

        assert result["tickers_queued"] == 0
        assert len(result["errors"]) == 1
        assert result["errors"][0]["ticker"] == "AAPL"


# ── refresh_strategy_alignments ──────────────────────────────────────────────


class TestRefreshAlignments:
    @patch(
        "scripts.refresh_alignments.refresh_all_alignments",
        create=True,
        return_value={"updated": 500},
    )
    def test_success(self, mock_refresh, mock_task_tracker):
        result = refresh_strategy_alignments()

        assert result["updated"] == 500
        mock_task_tracker.update_status.assert_called()

    @patch(
        "scripts.refresh_alignments.refresh_all_alignments",
        create=True,
        side_effect=RuntimeError("DB down"),
    )
    def test_failure(self, mock_refresh, mock_task_tracker):
        with pytest.raises(RuntimeError):
            refresh_strategy_alignments()


# ── generate_report ──────────────────────────────────────────────────────────


class TestGenerateReport:
    @patch("src.utils.exports.generate_report", create=True, return_value=b"PDF-DATA")
    def test_success(self, mock_gen, mock_task_tracker):
        result = generate_report(
            user_id="u1",
            report_type="portfolio_summary",
            portfolio_id="p1",
            format="pdf",
        )

        assert result["report_type"] == "portfolio_summary"
        assert result["format"] == "pdf"
        assert "download_url" in result
        assert "generated_at" in result

    @patch(
        "src.utils.exports.generate_report",
        create=True,
        side_effect=RuntimeError("Template not found"),
    )
    def test_failure(self, mock_gen, mock_task_tracker):
        with pytest.raises(RuntimeError):
            generate_report(user_id="u1", report_type="bad")
