"""Tests for src/agents/earnings_monitor – EarningsEvent, EarningsMonitorAgent."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

from src.agents.earnings_monitor import EarningsEvent, EarningsMonitorAgent


class TestEarningsEvent:
    def test_creation(self):
        e = EarningsEvent(
            ticker="AAPL",
            earnings_date=datetime(2025, 1, 28, tzinfo=UTC),
            fiscal_year=2025,
            fiscal_quarter="Q1",
        )
        assert e.ticker == "AAPL"
        assert e.fiscal_year == 2025

    def test_with_estimates(self):
        e = EarningsEvent(
            ticker="MSFT",
            earnings_date=datetime(2025, 2, 1, tzinfo=UTC),
            fiscal_year=2025,
            fiscal_quarter="Q2",
            eps_estimated=2.50,
            revenue_estimated=50e9,
        )
        assert e.eps_estimated == 2.50

    def test_reported(self):
        e = EarningsEvent(
            ticker="GOOGL",
            earnings_date=datetime(2025, 1, 20, tzinfo=UTC),
            fiscal_year=2024,
            fiscal_quarter="Q4",
            eps_estimated=1.50,
            eps_actual=1.65,
            has_reported=True,
        )
        assert e.has_reported is True
        assert e.eps_actual == 1.65

    def test_defaults(self):
        e = EarningsEvent(
            ticker="X",
            earnings_date=datetime.now(UTC),
            fiscal_year=2025,
            fiscal_quarter="Q1",
        )
        assert e.eps_estimated is None
        assert e.has_reported is False


class TestEarningsMonitorAgent:
    def test_creation(self):
        with patch("src.agents.earnings_monitor.get_fmp_client") as mock_fmp:
            mock_fmp.return_value = MagicMock(is_available=True)
            with patch("src.agents.earnings_monitor.get_fundamental_cache_service") as mock_cache:
                mock_cache.return_value = MagicMock()
                ema = EarningsMonitorAgent()
                assert ema is not None

    def test_stop(self):
        with patch("src.agents.earnings_monitor.get_fmp_client") as mock_fmp:
            mock_fmp.return_value = MagicMock(is_available=True)
            with patch("src.agents.earnings_monitor.get_fundamental_cache_service") as mock_cache:
                mock_cache.return_value = MagicMock()
                ema = EarningsMonitorAgent()
                ema.stop()
