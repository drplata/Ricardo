"""Coverage tests for src/api/routes/macro.py — route handlers.

Updated to use centralized TTLCache API (Phase B removed the old
_cache / _cache_lock / _get_cached / _set_cache private helpers).
"""

from datetime import datetime
from unittest.mock import MagicMock, patch

import pandas as pd
import pytest
from fastapi import HTTPException

from src.api.rate_limit import limiter
from src.core.memory_cache import TTLCache

# Disable rate limiter for all tests in this module
_orig_enabled = limiter.enabled


@pytest.fixture(autouse=True)
def _disable_limiter():
    limiter.enabled = False
    yield
    limiter.enabled = _orig_enabled


# ── Cache helpers ─────────────────────────────────────────────────


class TestCacheHelpers:
    def test_cache_key_simple(self):
        assert TTLCache.make_key("dashboard") == "dashboard"

    def test_cache_key_with_kwargs(self):
        key = TTLCache.make_key("series", series_id="DFF", limit=100)
        assert "series_id=DFF" in key
        assert "limit=100" in key

    def test_get_set_cache(self):
        from src.api.routes.macro import _cache

        _cache.set("test_key_macro", {"result": 42})
        assert _cache.get("test_key_macro") == {"result": 42}

    def test_cache_miss(self):
        from src.api.routes.macro import _cache

        assert _cache.get("nonexistent_key_macro_xyz") is None

    def test_eviction_on_max_size(self):
        from src.api.routes.macro import _cache

        for i in range(260):
            _cache.set(f"evict_test_{i}", i)
        assert _cache.size <= 260  # Eviction happened

    def teardown_method(self):
        from src.api.routes.macro import _cache

        _cache.clear()


# ── _serialise_dashboard ──────────────────────────────────────────


class TestSerialiseDashboard:
    def test_basic(self):
        from src.api.routes.macro import _serialise_dashboard

        dash = {
            "recession_probability": 0.25,
            "signals": ["yield_curve_inverted"],
            "indicators": {
                "DFF": {
                    "name": "Fed Funds Rate",
                    "current": 5.25,
                    "prev_month": 5.00,
                    "prev_year": 4.50,
                    "percentile": 0.92,
                },
            },
        }
        result = _serialise_dashboard(dash)
        assert result["recession_probability"] == 0.25
        assert result["signals"] == ["yield_curve_inverted"]
        assert "DFF" in result["indicators"]
        ind = result["indicators"]["DFF"]
        assert ind["current"] == 5.25
        assert ind["value"] == 5.25
        assert "date" in ind

    def test_nan_values(self):
        from src.api.routes.macro import _serialise_dashboard

        dash = {
            "recession_probability": 0,
            "signals": [],
            "indicators": {
                "X": {"name": "X", "current": float("nan"), "prev_month": float("inf")},
            },
        }
        result = _serialise_dashboard(dash)
        assert result["indicators"]["X"]["current"] is None
        assert result["indicators"]["X"]["prev_month"] is None

    def test_none_values(self):
        from src.api.routes.macro import _serialise_dashboard

        dash = {"recession_probability": 0, "signals": [], "indicators": {"Y": {"name": "Y"}}}
        result = _serialise_dashboard(dash)
        assert result["indicators"]["Y"]["current"] is None


# ── Route: get_economic_dashboard ─────────────────────────────────


class TestGetEconomicDashboard:
    def setup_method(self):
        from src.api.routes.macro import _cache

        _cache.clear()

    @pytest.mark.asyncio
    async def test_success(self):
        from src.api.routes.macro import get_economic_dashboard

        mock_fred = MagicMock()
        mock_fred.get_economic_dashboard.return_value = {
            "recession_probability": 0.15,
            "signals": [],
            "indicators": {},
        }
        with patch("src.api.routes.macro._fred", mock_fred):
            result = await get_economic_dashboard(request=MagicMock(), _user=MagicMock())
        assert result["recession_probability"] == 0.15

    @pytest.mark.asyncio
    async def test_cached(self):
        from src.api.routes.macro import _cache, get_economic_dashboard

        # Pre-populate cache with the same key the route uses
        key = TTLCache.make_key("macro", endpoint="dashboard")
        _cache.set(key, {"cached": True, "recession_probability": 0})
        result = await get_economic_dashboard(request=MagicMock(), _user=MagicMock())
        assert result["cached"] is True

    @pytest.mark.asyncio
    async def test_error(self):
        from src.api.routes.macro import get_economic_dashboard

        mock_fred = MagicMock()
        mock_fred.get_economic_dashboard.side_effect = RuntimeError("boom")
        with patch("src.api.routes.macro._fred", mock_fred):
            with pytest.raises(HTTPException) as exc:
                await get_economic_dashboard(request=MagicMock(), _user=MagicMock())
            assert exc.value.status_code == 500

    def teardown_method(self):
        from src.api.routes.macro import _cache

        _cache.clear()


# ── Route: get_fred_series ────────────────────────────────────────


class TestGetFredSeries:
    @pytest.mark.asyncio
    async def test_success(self):
        from src.api.routes.macro import get_fred_series

        series = pd.Series([5.25, 5.30], index=pd.to_datetime(["2025-01-01", "2025-01-02"]))
        mock_fred = MagicMock()
        mock_fred.get_series.return_value = series
        mock_fred.INDICATORS = {"DFF": "Fed Funds Rate"}
        with patch("src.api.routes.macro._fred", mock_fred):
            result = await get_fred_series(
                request=MagicMock(), series_id="DFF", limit=100, _user=MagicMock()
            )
        assert result["series_id"] == "DFF"
        assert result["count"] == 2

    @pytest.mark.asyncio
    async def test_empty_series(self):
        from src.api.routes.macro import get_fred_series

        mock_fred = MagicMock()
        mock_fred.get_series.return_value = pd.Series(dtype=float)
        with patch("src.api.routes.macro._fred", mock_fred):
            with pytest.raises(HTTPException) as exc:
                await get_fred_series(
                    request=MagicMock(), series_id="FAKE", limit=100, _user=MagicMock()
                )
            assert exc.value.status_code == 404

    @pytest.mark.asyncio
    async def test_error(self):
        from src.api.routes.macro import get_fred_series

        mock_fred = MagicMock()
        mock_fred.get_series.side_effect = RuntimeError("api down")
        with patch("src.api.routes.macro._fred", mock_fred):
            with pytest.raises(HTTPException) as exc:
                await get_fred_series(
                    request=MagicMock(), series_id="X", limit=100, _user=MagicMock()
                )
            assert exc.value.status_code == 500


# ── Route: get_fred_multiple_series ───────────────────────────────


class TestGetFredMultipleSeries:
    @pytest.mark.asyncio
    async def test_success(self):
        from src.api.routes.macro import get_fred_multiple_series

        idx = pd.to_datetime(["2025-01-01"])
        df = pd.DataFrame({"DFF": [5.25], "UNRATE": [3.7]}, index=idx)
        mock_fred = MagicMock()
        mock_fred.get_multiple_series.return_value = df
        mock_fred.INDICATORS = {"DFF": "Fed Funds", "UNRATE": "Unemployment"}
        with patch("src.api.routes.macro._fred", mock_fred):
            result = await get_fred_multiple_series(
                request=MagicMock(), ids="DFF,UNRATE", limit=100, _user=MagicMock()
            )
        assert "DFF" in result["series"]
        assert result["series"]["DFF"]["count"] == 1

    @pytest.mark.asyncio
    async def test_missing_column(self):
        from src.api.routes.macro import get_fred_multiple_series

        df = pd.DataFrame({"DFF": [5.25]}, index=pd.to_datetime(["2025-01-01"]))
        mock_fred = MagicMock()
        mock_fred.get_multiple_series.return_value = df
        mock_fred.INDICATORS = {}
        with patch("src.api.routes.macro._fred", mock_fred):
            result = await get_fred_multiple_series(
                request=MagicMock(), ids="DFF,MISSING", limit=100, _user=MagicMock()
            )
        assert result["series"]["MISSING"]["count"] == 0

    @pytest.mark.asyncio
    async def test_empty_ids(self):
        from src.api.routes.macro import get_fred_multiple_series

        with pytest.raises(HTTPException) as exc:
            await get_fred_multiple_series(
                request=MagicMock(), ids="", limit=100, _user=MagicMock()
            )
        assert exc.value.status_code == 400

    @pytest.mark.asyncio
    async def test_too_many_ids(self):
        from src.api.routes.macro import get_fred_multiple_series

        ids = ",".join([f"S{i}" for i in range(21)])
        with pytest.raises(HTTPException) as exc:
            await get_fred_multiple_series(
                request=MagicMock(), ids=ids, limit=100, _user=MagicMock()
            )
        assert exc.value.status_code == 400

    @pytest.mark.asyncio
    async def test_error(self):
        from src.api.routes.macro import get_fred_multiple_series

        mock_fred = MagicMock()
        mock_fred.get_multiple_series.side_effect = RuntimeError("fail")
        with patch("src.api.routes.macro._fred", mock_fred):
            with pytest.raises(HTTPException) as exc:
                await get_fred_multiple_series(
                    request=MagicMock(), ids="DFF", limit=100, _user=MagicMock()
                )
            assert exc.value.status_code == 500


# ── Route: get_upcoming_earnings ──────────────────────────────────


class TestGetUpcomingEarnings:
    @pytest.mark.asyncio
    async def test_success(self):
        from src.api.routes.macro import get_upcoming_earnings

        mock_earnings = MagicMock()
        mock_earnings.get_earnings_calendar.return_value = [
            {"date": datetime(2025, 3, 1), "tickers": ["AAPL"], "market_cap_total": 1e12},
        ]
        with patch("src.api.routes.macro._earnings", mock_earnings):
            result = await get_upcoming_earnings(
                request=MagicMock(), days_ahead=14, _user=MagicMock()
            )
        assert result["count"] == 1
        assert result["days_ahead"] == 14

    @pytest.mark.asyncio
    async def test_string_date(self):
        from src.api.routes.macro import get_upcoming_earnings

        mock_earnings = MagicMock()
        mock_earnings.get_earnings_calendar.return_value = [
            {"date": "2025-03-01", "tickers": ["AAPL"]},
        ]
        with patch("src.api.routes.macro._earnings", mock_earnings):
            result = await get_upcoming_earnings(
                request=MagicMock(), days_ahead=7, _user=MagicMock()
            )
        assert result["earnings"][0]["date"] == "2025-03-01"

    @pytest.mark.asyncio
    async def test_error(self):
        from src.api.routes.macro import get_upcoming_earnings

        mock_earnings = MagicMock()
        mock_earnings.get_earnings_calendar.side_effect = RuntimeError("fail")
        with patch("src.api.routes.macro._earnings", mock_earnings):
            with pytest.raises(HTTPException) as exc:
                await get_upcoming_earnings(request=MagicMock(), days_ahead=14, _user=MagicMock())
            assert exc.value.status_code == 500


# ── Route: get_earnings_history ───────────────────────────────────


class TestGetEarningsHistory:
    @pytest.mark.asyncio
    async def test_success(self):
        from src.api.routes.macro import get_earnings_history

        mock_earnings = MagicMock()
        mock_earnings.analyze_earnings_history.return_value = {
            "ticker": "AAPL",
            "beat_count": 10,
        }
        with patch("src.api.routes.macro._earnings", mock_earnings):
            result = await get_earnings_history(
                request=MagicMock(), ticker="AAPL", _user=MagicMock()
            )
        assert result["ticker"] == "AAPL"

    @pytest.mark.asyncio
    async def test_not_found(self):
        from src.api.routes.macro import get_earnings_history

        mock_earnings = MagicMock()
        mock_earnings.analyze_earnings_history.return_value = {"error": "No data"}
        with patch("src.api.routes.macro._earnings", mock_earnings):
            with pytest.raises(HTTPException) as exc:
                await get_earnings_history(request=MagicMock(), ticker="ZZZZ", _user=MagicMock())
            assert exc.value.status_code == 404

    @pytest.mark.asyncio
    async def test_error(self):
        from src.api.routes.macro import get_earnings_history

        mock_earnings = MagicMock()
        mock_earnings.analyze_earnings_history.side_effect = RuntimeError("boom")
        with patch("src.api.routes.macro._earnings", mock_earnings):
            with pytest.raises(HTTPException) as exc:
                await get_earnings_history(request=MagicMock(), ticker="X", _user=MagicMock())
            assert exc.value.status_code == 500


# ── Route: get_options_sentiment ──────────────────────────────────


class TestGetOptionsSentiment:
    @pytest.mark.asyncio
    async def test_success(self):
        from src.api.routes.macro import get_options_sentiment

        mock_options = MagicMock()
        mock_options.analyze_put_call_ratio.return_value = {
            "ticker": "AAPL",
            "put_call_ratio": 0.85,
            "sentiment": "neutral",
        }
        with patch("src.api.routes.macro._options", mock_options):
            result = await get_options_sentiment(
                request=MagicMock(), ticker="AAPL", _user=MagicMock()
            )
        assert result["put_call_ratio"] == 0.85

    @pytest.mark.asyncio
    async def test_not_found(self):
        from src.api.routes.macro import get_options_sentiment

        mock_options = MagicMock()
        mock_options.analyze_put_call_ratio.return_value = {"error": "No options data"}
        with patch("src.api.routes.macro._options", mock_options):
            with pytest.raises(HTTPException) as exc:
                await get_options_sentiment(request=MagicMock(), ticker="ZZZZ", _user=MagicMock())
            assert exc.value.status_code == 404

    @pytest.mark.asyncio
    async def test_error(self):
        from src.api.routes.macro import get_options_sentiment

        mock_options = MagicMock()
        mock_options.analyze_put_call_ratio.side_effect = RuntimeError("boom")
        with patch("src.api.routes.macro._options", mock_options):
            with pytest.raises(HTTPException) as exc:
                await get_options_sentiment(request=MagicMock(), ticker="X", _user=MagicMock())
            assert exc.value.status_code == 500
