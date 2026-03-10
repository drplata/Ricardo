"""Tests for src/api/routes/calendars.py — Financial Calendars.

Covers: cache helpers, sanitisation functions, and endpoint behaviour.
"""

import threading
from unittest.mock import patch

from src.api.routes.calendars import (
    _cache,
    _safe_float,
    _safe_str,
    _sanitise_dividends,
    _sanitise_earnings,
    _sanitise_economic,
    _sanitise_ipo,
)
from src.core.memory_cache import TTLCache

# ============================================================================
# TTLCache.make_key
# ============================================================================


class TestCacheKey:
    def test_basic_key(self):
        key = TTLCache.make_key("earnings")
        assert key == "earnings"

    def test_key_with_params(self):
        result = TTLCache.make_key("earnings", from_date="2026-01-01", to_date="2026-01-31")
        assert "from_date=2026-01-01" in result
        assert "to_date=2026-01-31" in result

    def test_none_params_excluded(self):
        result = TTLCache.make_key("earnings", from_date=None, symbol="AAPL")
        assert "from_date" not in result
        assert "symbol=AAPL" in result

    def test_params_sorted_alphabetically(self):
        result = TTLCache.make_key("earnings", to_date="2026-12-31", from_date="2026-01-01")
        idx_from = result.index("from_date")
        idx_to = result.index("to_date")
        assert idx_from < idx_to  # alphabetical order


# ============================================================================
# _cache.get / _cache.set (TTLCache)
# ============================================================================


class TestCache:
    def setup_method(self):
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
# _safe_float / _safe_str
# ============================================================================


class TestSafeHelpers:
    def test_safe_float_normal(self):
        assert _safe_float(1.5) == 1.5

    def test_safe_float_none(self):
        assert _safe_float(None) == 0.0

    def test_safe_float_string(self):
        assert _safe_float("3.14") == 3.14

    def test_safe_float_invalid_string(self):
        assert _safe_float("N/A") == 0.0

    def test_safe_float_nan(self):
        assert _safe_float(float("nan")) == 0.0

    def test_safe_float_inf(self):
        assert _safe_float(float("inf")) == 0.0

    def test_safe_float_negative_inf(self):
        assert _safe_float(float("-inf")) == 0.0

    def test_safe_float_rounds(self):
        assert _safe_float(1.23456) == 1.23

    def test_safe_float_custom_default(self):
        assert _safe_float(None, default=99.0) == 99.0

    def test_safe_str_normal(self):
        assert _safe_str("hello") == "hello"

    def test_safe_str_none(self):
        assert _safe_str(None) == ""

    def test_safe_str_strips_whitespace(self):
        assert _safe_str("  hello  ") == "hello"

    def test_safe_str_custom_default(self):
        assert _safe_str(None, default="—") == "—"

    def test_safe_str_numeric(self):
        assert _safe_str(42) == "42"


# ============================================================================
# _sanitise_earnings
# ============================================================================


class TestSanitiseEarnings:
    def test_basic(self):
        entries = [
            {
                "date": "2026-03-15",
                "symbol": "AAPL",
                "eps": 2.10,
                "epsEstimated": 2.05,
                "revenue": 94000000000,
                "revenueEstimated": 93000000000,
                "time": "bmo",
                "fiscalDateEnding": "2026-03-31",
            }
        ]
        result = _sanitise_earnings(entries)
        assert len(result) == 1
        assert result[0]["symbol"] == "AAPL"
        assert result[0]["date"] == "2026-03-15"
        assert result[0]["time"] == "bmo"

    def test_missing_fields(self):
        result = _sanitise_earnings([{}])
        assert result[0]["symbol"] == ""
        assert result[0]["date"] == ""
        assert result[0]["eps"] == 0.0
        assert result[0]["time"] == "—"

    def test_none_values(self):
        entries = [{"symbol": "X", "eps": None, "epsEstimated": None}]
        result = _sanitise_earnings(entries)
        assert result[0]["eps"] == 0.0
        assert result[0]["epsEstimated"] == 0.0

    def test_empty_list(self):
        assert _sanitise_earnings([]) == []

    def test_multiple_entries(self):
        entries = [
            {"symbol": "AAPL", "date": "2026-03-15"},
            {"symbol": "MSFT", "date": "2026-03-16"},
        ]
        result = _sanitise_earnings(entries)
        assert len(result) == 2
        assert result[0]["symbol"] == "AAPL"
        assert result[1]["symbol"] == "MSFT"


# ============================================================================
# _sanitise_dividends
# ============================================================================


class TestSanitiseDividends:
    def test_basic(self):
        entries = [
            {
                "date": "2026-03-15",
                "symbol": "AAPL",
                "label": "March 2026",
                "dividend": 0.25,
                "adjDividend": 0.25,
                "recordDate": "2026-03-16",
                "paymentDate": "2026-03-30",
                "declarationDate": "2026-03-01",
            }
        ]
        result = _sanitise_dividends(entries)
        assert len(result) == 1
        assert result[0]["symbol"] == "AAPL"
        assert result[0]["dividend"] == 0.25

    def test_missing_fields(self):
        result = _sanitise_dividends([{}])
        assert result[0]["symbol"] == ""
        assert result[0]["dividend"] == 0.0
        assert result[0]["recordDate"] == ""

    def test_empty_list(self):
        assert _sanitise_dividends([]) == []


# ============================================================================
# _sanitise_ipo
# ============================================================================


class TestSanitiseIPO:
    def test_basic(self):
        entries = [
            {
                "date": "2026-04-01",
                "company": "NewCo Inc.",
                "symbol": "NEWC",
                "exchange": "NASDAQ",
                "actions": "expected",
                "priceRange": "$20-$25",
                "shares": 10000000,
                "marketCap": 250000000,
            }
        ]
        result = _sanitise_ipo(entries)
        assert len(result) == 1
        assert result[0]["company"] == "NewCo Inc."
        assert result[0]["symbol"] == "NEWC"
        assert result[0]["exchange"] == "NASDAQ"
        assert result[0]["priceRange"] == "$20-$25"

    def test_missing_fields(self):
        result = _sanitise_ipo([{}])
        assert result[0]["company"] == ""
        assert result[0]["symbol"] == ""
        assert result[0]["shares"] == 0.0

    def test_empty_list(self):
        assert _sanitise_ipo([]) == []


# ============================================================================
# _sanitise_economic
# ============================================================================


class TestSanitiseEconomic:
    def test_basic(self):
        entries = [
            {
                "date": "2026-03-20",
                "event": "FOMC Meeting",
                "country": "US",
                "actual": 5.25,
                "previous": 5.0,
                "consensus": 5.25,
                "impact": "High",
            }
        ]
        result = _sanitise_economic(entries)
        assert len(result) == 1
        assert result[0]["event"] == "FOMC Meeting"
        assert result[0]["country"] == "US"
        assert result[0]["actual"] == 5.25
        assert result[0]["impact"] == "High"

    def test_none_actual_stays_none(self):
        """Economic events may not have an 'actual' value yet (future events)."""
        entries = [{"event": "CPI Release", "actual": None, "previous": 3.1}]
        result = _sanitise_economic(entries)
        assert result[0]["actual"] is None
        assert result[0]["previous"] == 3.1

    def test_missing_country_defaults_to_us(self):
        entries = [{"event": "Jobs Report"}]
        result = _sanitise_economic(entries)
        assert result[0]["country"] == "US"

    def test_missing_fields(self):
        result = _sanitise_economic([{}])
        assert result[0]["event"] == ""
        assert result[0]["date"] == ""

    def test_empty_list(self):
        assert _sanitise_economic([]) == []

    def test_multiple_events(self):
        entries = [
            {"event": "FOMC", "date": "2026-03-20"},
            {"event": "CPI", "date": "2026-03-21"},
            {"event": "Jobs", "date": "2026-03-22"},
        ]
        result = _sanitise_economic(entries)
        assert len(result) == 3


# ============================================================================
# Endpoint integration tests (via TestClient)
# ============================================================================


class TestCalendarEndpoints:
    """Test endpoint handlers via mocking the FMP client."""

    def setup_method(self):
        _cache.clear()

    def _make_app(self):
        from fastapi import FastAPI

        from src.api.dependencies import get_current_user
        from src.api.routes.calendars import router

        app = FastAPI()
        app.include_router(router)
        app.dependency_overrides[get_current_user] = lambda: {"user_id": 1}
        return app

    @patch("src.api.routes.calendars._fmp")
    def test_earnings_success(self, mock_fmp):
        from fastapi.testclient import TestClient

        app = self._make_app()
        mock_fmp.get_earnings_calendar.return_value = [
            {"date": "2026-03-15", "symbol": "AAPL", "eps": 2.10}
        ]

        client = TestClient(app)
        resp = client.get("/calendars/earnings")
        assert resp.status_code == 200
        data = resp.json()
        assert "earnings" in data
        assert data["count"] == 1
        assert data["earnings"][0]["symbol"] == "AAPL"

    @patch("src.api.routes.calendars._fmp")
    def test_earnings_with_date_range(self, mock_fmp):
        from fastapi.testclient import TestClient

        app = self._make_app()
        mock_fmp.get_earnings_calendar.return_value = []

        client = TestClient(app)
        resp = client.get("/calendars/earnings?from=2026-03-01&to=2026-03-31")
        assert resp.status_code == 200
        mock_fmp.get_earnings_calendar.assert_called_once_with(
            from_date="2026-03-01", to_date="2026-03-31", symbol=None
        )

    @patch("src.api.routes.calendars._fmp")
    def test_earnings_with_symbol_filter(self, mock_fmp):
        from fastapi.testclient import TestClient

        app = self._make_app()
        mock_fmp.get_earnings_calendar.return_value = []

        client = TestClient(app)
        resp = client.get("/calendars/earnings?symbol=AAPL")
        assert resp.status_code == 200
        mock_fmp.get_earnings_calendar.assert_called_once_with(
            from_date=None, to_date=None, symbol="AAPL"
        )

    @patch("src.api.routes.calendars._fmp")
    def test_earnings_cached(self, mock_fmp):
        from fastapi.testclient import TestClient

        app = self._make_app()
        mock_fmp.get_earnings_calendar.return_value = []

        client = TestClient(app)
        client.get("/calendars/earnings")
        client.get("/calendars/earnings")
        assert mock_fmp.get_earnings_calendar.call_count == 1

    @patch("src.api.routes.calendars._fmp")
    def test_earnings_error(self, mock_fmp):
        from fastapi.testclient import TestClient

        app = self._make_app()
        mock_fmp.get_earnings_calendar.side_effect = RuntimeError("API down")

        client = TestClient(app)
        resp = client.get("/calendars/earnings")
        assert resp.status_code == 500

    @patch("src.api.routes.calendars._fmp")
    def test_dividends_success(self, mock_fmp):
        from fastapi.testclient import TestClient

        app = self._make_app()
        mock_fmp.get_dividend_calendar.return_value = [
            {"date": "2026-03-15", "symbol": "AAPL", "dividend": 0.25}
        ]

        client = TestClient(app)
        resp = client.get("/calendars/dividends")
        assert resp.status_code == 200
        data = resp.json()
        assert "dividends" in data
        assert data["count"] == 1

    @patch("src.api.routes.calendars._fmp")
    def test_dividends_error(self, mock_fmp):
        from fastapi.testclient import TestClient

        app = self._make_app()
        mock_fmp.get_dividend_calendar.side_effect = Exception("fail")

        client = TestClient(app)
        resp = client.get("/calendars/dividends")
        assert resp.status_code == 500

    @patch("src.api.routes.calendars._fmp")
    def test_ipo_success(self, mock_fmp):
        from fastapi.testclient import TestClient

        app = self._make_app()
        mock_fmp.get_ipo_calendar.return_value = [
            {"date": "2026-04-01", "company": "NewCo", "symbol": "NEWC"}
        ]

        client = TestClient(app)
        resp = client.get("/calendars/ipo")
        assert resp.status_code == 200
        data = resp.json()
        assert "ipos" in data
        assert data["count"] == 1

    @patch("src.api.routes.calendars._fmp")
    def test_ipo_error(self, mock_fmp):
        from fastapi.testclient import TestClient

        app = self._make_app()
        mock_fmp.get_ipo_calendar.side_effect = Exception("fail")

        client = TestClient(app)
        resp = client.get("/calendars/ipo")
        assert resp.status_code == 500

    @patch("src.api.routes.calendars._fmp")
    def test_economic_success(self, mock_fmp):
        from fastapi.testclient import TestClient

        app = self._make_app()
        mock_fmp.get_economic_calendar.return_value = [
            {"date": "2026-03-20", "event": "FOMC", "impact": "High"}
        ]

        client = TestClient(app)
        resp = client.get("/calendars/economic")
        assert resp.status_code == 200
        data = resp.json()
        assert "events" in data
        assert data["count"] == 1

    @patch("src.api.routes.calendars._fmp")
    def test_economic_error(self, mock_fmp):
        from fastapi.testclient import TestClient

        app = self._make_app()
        mock_fmp.get_economic_calendar.side_effect = Exception("fail")

        client = TestClient(app)
        resp = client.get("/calendars/economic")
        assert resp.status_code == 500

    @patch("src.api.routes.calendars._fmp")
    def test_different_date_ranges_have_different_cache_keys(self, mock_fmp):
        from fastapi.testclient import TestClient

        app = self._make_app()
        mock_fmp.get_earnings_calendar.return_value = []

        client = TestClient(app)
        client.get("/calendars/earnings?from=2026-01-01&to=2026-01-31")
        client.get("/calendars/earnings?from=2026-02-01&to=2026-02-28")
        assert mock_fmp.get_earnings_calendar.call_count == 2
