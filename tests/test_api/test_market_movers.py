"""Tests for src/api/routes/market_movers.py — Market Movers & Sector Performance.

Covers: cache helpers, sanitisation functions, market-aware TTL, and endpoint behaviour.
"""

import threading
import zoneinfo
from datetime import datetime
from unittest.mock import patch

from src.api.routes.market_movers import (
    _HEATMAP_TTL_TRADING,
    _cache,
    _heatmap_ttl,
    _is_market_open,
    _sanitise_movers,
    _sanitise_sectors,
    _seconds_until_next_open,
)
from src.core.memory_cache import TTLCache

_ET = zoneinfo.ZoneInfo("America/New_York")

# ============================================================================
# TTLCache.make_key
# ============================================================================


class TestCacheKey:
    def test_basic_key(self):
        key = TTLCache.make_key("market_movers", endpoint="all")
        assert "market_movers" in key
        assert "endpoint=all" in key

    def test_sectors_key(self):
        key = TTLCache.make_key("market_movers", endpoint="sectors")
        assert "endpoint=sectors" in key


# ============================================================================
# _cache.get / _cache.set (TTLCache)
# ============================================================================


class TestCache:
    def setup_method(self):
        """Clear cache before each test."""
        _cache.clear()

    def test_set_and_get(self):
        _cache.set("test_key", {"data": True})
        result = _cache.get("test_key")
        assert result == {"data": True}

    def test_returns_none_for_missing_key(self):
        assert _cache.get("nonexistent") is None

    def test_expired_entry_returns_none(self):
        _cache.set("expired", "old", ttl=1)
        import time

        time.sleep(1.1)
        assert _cache.get("expired") is None

    def test_thread_safety(self):
        """Concurrent read/write should not raise."""
        errors = []

        def writer():
            try:
                for i in range(50):
                    _cache.set(f"thread_key_{i}", i)
            except Exception as e:
                errors.append(e)

        def reader():
            try:
                for i in range(50):
                    _cache.get(f"thread_key_{i}")
            except Exception as e:
                errors.append(e)

        threads = [threading.Thread(target=writer), threading.Thread(target=reader)]
        for t in threads:
            t.start()
        for t in threads:
            t.join(timeout=5)
        assert len(errors) == 0


# ============================================================================
# _sanitise_movers
# ============================================================================


class TestSanitiseMovers:
    def test_basic_mover(self):
        movers = [
            {
                "symbol": "AAPL",
                "name": "Apple Inc.",
                "price": 150.25,
                "change": 3.50,
                "changesPercentage": 2.38,
            }
        ]
        result = _sanitise_movers(movers)
        assert len(result) == 1
        assert result[0]["symbol"] == "AAPL"
        assert result[0]["name"] == "Apple Inc."
        assert result[0]["price"] == 150.25
        assert result[0]["change"] == 3.50
        assert result[0]["changesPercentage"] == 2.38

    def test_none_values_default_to_zero(self):
        movers = [{"symbol": "X", "price": None, "change": None, "changesPercentage": None}]
        result = _sanitise_movers(movers)
        assert result[0]["price"] == 0.0
        assert result[0]["change"] == 0.0
        assert result[0]["changesPercentage"] == 0.0

    def test_string_values_default_to_zero(self):
        movers = [{"symbol": "X", "price": "invalid", "change": "bad", "changesPercentage": "nope"}]
        result = _sanitise_movers(movers)
        assert result[0]["price"] == 0.0
        assert result[0]["change"] == 0.0

    def test_inf_values_become_zero(self):
        movers = [
            {
                "symbol": "X",
                "price": float("inf"),
                "change": float("-inf"),
                "changesPercentage": float("nan"),
            }
        ]
        result = _sanitise_movers(movers)
        assert result[0]["price"] == 0.0
        assert result[0]["change"] == 0.0
        assert result[0]["changesPercentage"] == 0.0

    def test_nan_values_become_zero(self):
        movers = [{"symbol": "X", "price": float("nan"), "change": 0, "changesPercentage": 0}]
        result = _sanitise_movers(movers)
        assert result[0]["price"] == 0.0

    def test_missing_fields_use_defaults(self):
        movers = [{}]
        result = _sanitise_movers(movers)
        assert result[0]["symbol"] == ""
        assert result[0]["name"] == ""
        assert result[0]["price"] == 0.0

    def test_companyName_fallback(self):
        movers = [{"symbol": "TSLA", "companyName": "Tesla Inc"}]
        result = _sanitise_movers(movers)
        assert result[0]["name"] == "Tesla Inc"

    def test_name_takes_priority_over_companyName(self):
        movers = [{"symbol": "TSLA", "name": "Tesla", "companyName": "Tesla Inc"}]
        result = _sanitise_movers(movers)
        assert result[0]["name"] == "Tesla"

    def test_rounds_to_two_decimals(self):
        movers = [
            {"symbol": "X", "price": 123.456789, "change": 0.1234, "changesPercentage": 5.5555}
        ]
        result = _sanitise_movers(movers)
        assert result[0]["price"] == 123.46
        assert result[0]["change"] == 0.12
        assert result[0]["changesPercentage"] == 5.56

    def test_empty_list(self):
        assert _sanitise_movers([]) == []

    def test_multiple_movers(self):
        movers = [
            {"symbol": "A", "price": 100},
            {"symbol": "B", "price": 200},
            {"symbol": "C", "price": 300},
        ]
        result = _sanitise_movers(movers)
        assert len(result) == 3
        assert [r["symbol"] for r in result] == ["A", "B", "C"]


# ============================================================================
# _sanitise_sectors
# ============================================================================


class TestSanitiseSectors:
    def test_basic_sector(self):
        sectors = [{"sector": "Technology", "changesPercentage": 1.5}]
        result = _sanitise_sectors(sectors)
        assert len(result) == 1
        assert result[0]["sector"] == "Technology"
        assert result[0]["changesPercentage"] == 1.5

    def test_string_percentage_with_percent_sign(self):
        sectors = [{"sector": "Health Care", "changesPercentage": "2.34%"}]
        result = _sanitise_sectors(sectors)
        assert result[0]["changesPercentage"] == 2.34

    def test_string_percentage_without_percent_sign(self):
        sectors = [{"sector": "Energy", "changesPercentage": "-0.5"}]
        result = _sanitise_sectors(sectors)
        assert result[0]["changesPercentage"] == -0.5

    def test_invalid_percentage(self):
        sectors = [{"sector": "X", "changesPercentage": "N/A"}]
        result = _sanitise_sectors(sectors)
        assert result[0]["changesPercentage"] == 0.0

    def test_nan_percentage(self):
        sectors = [{"sector": "X", "changesPercentage": float("nan")}]
        result = _sanitise_sectors(sectors)
        assert result[0]["changesPercentage"] == 0.0

    def test_inf_percentage(self):
        sectors = [{"sector": "X", "changesPercentage": float("inf")}]
        result = _sanitise_sectors(sectors)
        assert result[0]["changesPercentage"] == 0.0

    def test_name_field_fallback(self):
        sectors = [{"name": "Real Estate", "changesPercentage": 0.1}]
        result = _sanitise_sectors(sectors)
        assert result[0]["sector"] == "Real Estate"

    def test_sector_takes_priority_over_name(self):
        sectors = [{"sector": "Tech", "name": "Technology", "changesPercentage": 0}]
        result = _sanitise_sectors(sectors)
        assert result[0]["sector"] == "Tech"

    def test_unknown_default(self):
        sectors = [{"changesPercentage": 0}]
        result = _sanitise_sectors(sectors)
        assert result[0]["sector"] == "Unknown"

    def test_empty_list(self):
        assert _sanitise_sectors([]) == []

    def test_rounds_to_two_decimals(self):
        sectors = [{"sector": "X", "changesPercentage": 1.23456}]
        result = _sanitise_sectors(sectors)
        assert result[0]["changesPercentage"] == 1.23

    def test_multiple_sectors(self):
        sectors = [
            {"sector": "Tech", "changesPercentage": 1.0},
            {"sector": "Energy", "changesPercentage": -0.5},
            {"sector": "Health", "changesPercentage": 0.3},
        ]
        result = _sanitise_sectors(sectors)
        assert len(result) == 3


# ============================================================================
# Market-hours-aware heatmap cache TTL
# ============================================================================


class TestIsMarketOpen:
    """Test _is_market_open() for various times/days."""

    def test_weekday_midday_is_open(self):
        now = datetime(2026, 3, 4, 12, 0, tzinfo=_ET)
        assert _is_market_open(now) is True

    def test_weekday_at_open(self):
        now = datetime(2026, 3, 2, 9, 30, tzinfo=_ET)
        assert _is_market_open(now) is True

    def test_weekday_just_before_close(self):
        now = datetime(2026, 2, 27, 15, 59, tzinfo=_ET)
        assert _is_market_open(now) is True

    def test_weekday_at_close(self):
        now = datetime(2026, 2, 27, 16, 0, tzinfo=_ET)
        assert _is_market_open(now) is False

    def test_weekday_before_open(self):
        now = datetime(2026, 3, 3, 9, 29, tzinfo=_ET)
        assert _is_market_open(now) is False

    def test_weekday_evening(self):
        now = datetime(2026, 3, 4, 20, 0, tzinfo=_ET)
        assert _is_market_open(now) is False

    def test_saturday(self):
        now = datetime(2026, 2, 28, 12, 0, tzinfo=_ET)
        assert _is_market_open(now) is False

    def test_sunday(self):
        now = datetime(2026, 3, 1, 12, 0, tzinfo=_ET)
        assert _is_market_open(now) is False


class TestSecondsUntilNextOpen:
    """Test _seconds_until_next_open() calculations."""

    def test_friday_after_close(self):
        now = datetime(2026, 2, 27, 16, 1, tzinfo=_ET)
        secs = _seconds_until_next_open(now)
        hours = secs / 3600
        assert 65 < hours < 66

    def test_saturday_morning(self):
        now = datetime(2026, 2, 28, 10, 0, tzinfo=_ET)
        secs = _seconds_until_next_open(now)
        hours = secs / 3600
        assert 47 < hours < 48

    def test_sunday_evening(self):
        now = datetime(2026, 3, 1, 20, 0, tzinfo=_ET)
        secs = _seconds_until_next_open(now)
        hours = secs / 3600
        assert 13 < hours < 14

    def test_weekday_evening(self):
        now = datetime(2026, 3, 4, 18, 0, tzinfo=_ET)
        secs = _seconds_until_next_open(now)
        hours = secs / 3600
        assert 15 < hours < 16

    def test_weekday_early_morning(self):
        now = datetime(2026, 3, 3, 6, 0, tzinfo=_ET)
        secs = _seconds_until_next_open(now)
        hours = secs / 3600
        assert 3 < hours < 4

    def test_floor_at_trading_ttl(self):
        now = datetime(2026, 3, 3, 9, 25, tzinfo=_ET)
        secs = _seconds_until_next_open(now)
        assert secs == _HEATMAP_TTL_TRADING


class TestHeatmapTTL:
    """Test _heatmap_ttl() returns correct TTL for market context."""

    def test_during_trading_returns_15_min(self):
        now = datetime(2026, 3, 4, 12, 0, tzinfo=_ET)
        assert _heatmap_ttl(now) == 900

    def test_after_close_returns_until_next_open(self):
        now = datetime(2026, 2, 27, 16, 1, tzinfo=_ET)
        ttl = _heatmap_ttl(now)
        assert ttl > 60 * 60 * 60

    def test_weekend_returns_until_monday(self):
        now = datetime(2026, 2, 28, 12, 0, tzinfo=_ET)
        ttl = _heatmap_ttl(now)
        assert ttl > 3600

    def test_pre_market_returns_until_open(self):
        now = datetime(2026, 3, 3, 7, 0, tzinfo=_ET)
        ttl = _heatmap_ttl(now)
        assert 8000 < ttl < 10000


# ============================================================================
# Endpoint integration tests (via TestClient)
# ============================================================================


class TestMarketMoversEndpoints:
    """Test endpoint handlers via mocking the FMP client."""

    def setup_method(self):
        _cache.clear()

    def _make_app(self):
        """Create a test FastAPI app with auth dependency overridden."""
        from fastapi import FastAPI

        from src.api.dependencies import get_current_user
        from src.api.routes.market_movers import router

        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_current_user] = lambda: {"user_id": 1}
        return app

    @patch("src.api.routes.market_movers._fmp")
    def test_get_market_movers_success(self, mock_fmp):
        from fastapi.testclient import TestClient

        app = self._make_app()
        mock_fmp.get_market_movers.return_value = {
            "gainers": [
                {
                    "symbol": "AAPL",
                    "name": "Apple",
                    "price": 150,
                    "change": 5,
                    "changesPercentage": 3.4,
                }
            ],
            "losers": [
                {
                    "symbol": "MSFT",
                    "name": "Microsoft",
                    "price": 300,
                    "change": -2,
                    "changesPercentage": -0.7,
                }
            ],
            "actives": [],
        }

        client = TestClient(app)
        resp = client.get("/market-movers/all")
        assert resp.status_code == 200
        data = resp.json()
        assert "gainers" in data
        assert "losers" in data
        assert "actives" in data
        assert len(data["gainers"]) == 1
        assert data["gainers"][0]["symbol"] == "AAPL"

    @patch("src.api.routes.market_movers._fmp")
    def test_get_market_movers_cached(self, mock_fmp):
        from fastapi.testclient import TestClient

        app = self._make_app()
        mock_fmp.get_market_movers.return_value = {
            "gainers": [],
            "losers": [],
            "actives": [],
        }

        client = TestClient(app)
        client.get("/market-movers/all")
        client.get("/market-movers/all")
        assert mock_fmp.get_market_movers.call_count == 1

    @patch("src.api.routes.market_movers._fmp")
    def test_get_market_movers_error(self, mock_fmp):
        from fastapi.testclient import TestClient

        app = self._make_app()
        mock_fmp.get_market_movers.side_effect = RuntimeError("API down")

        client = TestClient(app)
        resp = client.get("/market-movers/all")
        assert resp.status_code == 500

    @patch("src.api.routes.market_movers._fmp")
    def test_get_sector_performance_success(self, mock_fmp):
        from fastapi.testclient import TestClient

        app = self._make_app()
        mock_fmp.get_sector_performance.return_value = [
            {"sector": "Technology", "changesPercentage": 1.5},
            {"sector": "Energy", "changesPercentage": -0.3},
        ]

        client = TestClient(app)
        resp = client.get("/market-movers/sectors")
        assert resp.status_code == 200
        data = resp.json()
        assert "sectors" in data
        assert data["count"] == 2
        assert data["sectors"][0]["sector"] == "Technology"

    @patch("src.api.routes.market_movers._fmp")
    def test_get_sector_performance_error(self, mock_fmp):
        from fastapi.testclient import TestClient

        app = self._make_app()
        mock_fmp.get_sector_performance.side_effect = Exception("fail")

        client = TestClient(app)
        resp = client.get("/market-movers/sectors")
        assert resp.status_code == 500
