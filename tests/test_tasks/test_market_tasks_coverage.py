"""
Coverage tests for src/tasks/market_tasks.py — task function bodies.

These tasks use @celery_task(bind=True) which injects a MockTask as `self`
when Celery is unavailable, so the functions already run synchronously.
We mock the external dependencies (yfinance, websocket service, etc.).
"""

from unittest.mock import MagicMock, patch

import pytest

try:
    from src.tasks.market_tasks import (
        fetch_earnings_calendar,
        fetch_market_data,
        fetch_news,
        refresh_fundamental_cache,
        update_active_quotes,
        update_market_status,
        validate_universe,
    )

    HAS_TASKS = True
except ImportError:
    HAS_TASKS = False

pytestmark = pytest.mark.skipif(not HAS_TASKS, reason="Tasks not importable")


# ---------------------------------------------------------------------------
# update_active_quotes
# ---------------------------------------------------------------------------


class TestUpdateActiveQuotes:
    @patch("src.services.websocket_service.get_websocket_service")
    def test_no_symbols(self, mock_ws_service):
        mock_manager = MagicMock()
        mock_manager.get_subscribed_symbols.return_value = []
        mock_service = MagicMock()
        mock_service.manager = mock_manager
        mock_ws_service.return_value = mock_service

        result = update_active_quotes()
        assert result["symbols_updated"] == 0

    @patch("src.services.websocket_service.get_websocket_service")
    def test_with_symbols(self, mock_ws_service):
        mock_manager = MagicMock()
        mock_manager.get_subscribed_symbols.return_value = ["AAPL", "MSFT", "GOOGL"]
        mock_service = MagicMock()
        mock_service.manager = mock_manager
        mock_ws_service.return_value = mock_service

        result = update_active_quotes()
        assert result["symbols_updated"] == 3
        assert "updated_at" in result

    @patch("src.services.websocket_service.get_websocket_service")
    def test_exception(self, mock_ws_service):
        mock_ws_service.side_effect = Exception("ws fail")
        with pytest.raises(Exception, match="ws fail"):
            update_active_quotes()


# ---------------------------------------------------------------------------
# fetch_market_data
# ---------------------------------------------------------------------------


class TestFetchMarketData:
    @patch("yfinance.Ticker")
    def test_success(self, mock_ticker_cls):
        import pandas as pd

        mock_ticker = MagicMock()
        mock_hist = pd.DataFrame(
            {"Close": [150.0, 151.0, 152.0]},
            index=pd.date_range("2025-01-01", periods=3),
        )
        mock_ticker.history.return_value = mock_hist
        mock_ticker_cls.return_value = mock_ticker

        result = fetch_market_data("AAPL", period="1d", interval="1m")
        assert result["symbol"] == "AAPL"
        assert result["data_points"] == 3

    @patch("yfinance.Ticker")
    def test_empty_data(self, mock_ticker_cls):
        import pandas as pd

        mock_ticker = MagicMock()
        mock_ticker.history.return_value = pd.DataFrame()
        mock_ticker_cls.return_value = mock_ticker

        result = fetch_market_data("INVALID")
        assert result["data"] is None

    @patch("yfinance.Ticker")
    def test_exception_retries(self, mock_ticker_cls):
        mock_ticker_cls.side_effect = Exception("API error")

        with pytest.raises(Exception):
            fetch_market_data("AAPL")


# ---------------------------------------------------------------------------
# refresh_fundamental_cache
# ---------------------------------------------------------------------------


class TestRefreshFundamentalCache:
    @patch("src.tasks.market_tasks.task_tracker")
    def test_success(self, mock_tracker):
        mock_refresh = MagicMock(return_value={"refreshed": 100})
        mock_module = MagicMock()
        mock_module.refresh_cache = mock_refresh
        with patch.dict("sys.modules", {"scripts.refresh_fundamental_cache": mock_module}):
            result = refresh_fundamental_cache()
            assert result == {"refreshed": 100}

    @patch("src.tasks.market_tasks.task_tracker")
    def test_exception(self, mock_tracker):
        mock_module = MagicMock()
        mock_module.refresh_cache.side_effect = Exception("fail")
        with patch.dict("sys.modules", {"scripts.refresh_fundamental_cache": mock_module}):
            with pytest.raises(Exception):
                refresh_fundamental_cache()


# ---------------------------------------------------------------------------
# fetch_news
# ---------------------------------------------------------------------------


class TestFetchNews:
    def test_with_symbols(self):
        result = fetch_news(symbols=["AAPL", "MSFT"], limit=10)
        assert result["news_count"] == 0
        assert result["symbols"] == ["AAPL", "MSFT"]

    def test_no_symbols(self):
        result = fetch_news()
        assert result["news_count"] == 0
        assert "fetched_at" in result


# ---------------------------------------------------------------------------
# update_market_status
# ---------------------------------------------------------------------------


class TestUpdateMarketStatus:
    def test_market_status_returns_dict(self):
        result = update_market_status()
        assert "us_market" in result
        assert "is_open" in result["us_market"]
        assert "updated_at" in result

    def test_market_status_has_boolean(self):
        result = update_market_status()
        assert isinstance(result["us_market"]["is_open"], bool)


# ---------------------------------------------------------------------------
# validate_universe
# ---------------------------------------------------------------------------


class TestValidateUniverse:
    @patch("src.tasks.market_tasks.task_tracker")
    def test_success(self, mock_tracker):
        mock_module = MagicMock()
        mock_module.validate_universe_file.return_value = {"valid": 500, "invalid": 3}
        with patch.dict("sys.modules", {"scripts.validate_universe": mock_module}):
            result = validate_universe("sp500")
            assert result == {"valid": 500, "invalid": 3}


# ---------------------------------------------------------------------------
# fetch_earnings_calendar
# ---------------------------------------------------------------------------


class TestFetchEarningsCalendar:
    def test_returns_empty(self):
        result = fetch_earnings_calendar(days_ahead=7)
        assert result["earnings_count"] == 0
        assert result["days_ahead"] == 7
        assert "fetched_at" in result
