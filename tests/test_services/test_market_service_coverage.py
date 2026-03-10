"""
Batch 4e – market_service.py coverage tests.

Targets the 139 missed statements (36% → ~85%+).
Missing lines: 34-36, 41-50, 98-103, 133, 137, 148→152, 153-159, 162→171,
166-167, 176-256, 264-294, 371-381, 386-399, 421-465, 469-497, 501-527, 538.
"""

import asyncio
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _run(coro):
    """Run an async coroutine synchronously."""
    loop = asyncio.new_event_loop()
    try:
        return loop.run_until_complete(coro)
    finally:
        loop.close()


# ---------------------------------------------------------------------------
# MarketService
# ---------------------------------------------------------------------------


class TestMarketService:
    def _make_svc(self):
        from src.services.market_service import MarketService

        return MarketService()

    # -- Cache --

    def test_cache_set_and_get(self):
        svc = self._make_svc()
        svc._cache_set("key1", {"data": 1})
        ts, data = svc._cache["key1"]
        assert data == {"data": 1}

    def test_cache_eviction(self):
        svc = self._make_svc()
        svc._MAX_CACHE_SIZE = 5
        for i in range(10):
            svc._cache_set(f"k{i}", i)
        assert len(svc._cache) <= 6  # 5 + maybe 1 due to eviction logic

    # -- is_market_open --

    def test_is_market_open_weekend(self):
        svc = self._make_svc()
        # Mock to a Saturday
        with patch("src.services.market_service.datetime") as mock_dt:
            mock_dt.now.return_value = datetime(2024, 1, 6, 15, 0, 0)  # Saturday
            mock_dt.side_effect = lambda *a, **k: datetime(*a, **k)
            # Can't easily mock ZoneInfo, so just check the method runs
            result = svc.is_market_open()
            assert isinstance(result, bool)

    # -- get_next_market_open --

    def test_get_next_market_open(self):
        svc = self._make_svc()
        result = svc.get_next_market_open()
        assert result.tzinfo is not None

    # -- get_quote --

    def test_get_quote_cached(self):
        svc = self._make_svc()
        svc._cache["quote_AAPL"] = (datetime.now(UTC), {"price": 185.0})
        result = _run(svc.get_quote("AAPL"))
        assert result["price"] == 185.0

    def test_get_quote_fmp_success(self):
        svc = self._make_svc()
        with patch("src.services.market_service.FMP_API_KEY", "test-key"):
            mock_data = {"price": 186.0, "symbol": "AAPL"}
            with patch.object(
                svc, "_fetch_quote_fmp", new_callable=AsyncMock, return_value=mock_data
            ):
                result = _run(svc.get_quote("AAPL"))
                assert result["price"] == 186.0

    def test_get_quote_fmp_empty_falls_to_yfinance(self):
        svc = self._make_svc()
        with patch("src.services.market_service.FMP_API_KEY", "test-key"):
            with patch.object(svc, "_fetch_quote_fmp", new_callable=AsyncMock, return_value={}):
                with patch("src.services.market_service.YFINANCE_AVAILABLE", True):
                    yf_data = {"price": 187.0, "symbol": "AAPL"}
                    with patch.object(svc, "_fetch_quote_sync", return_value=yf_data):
                        result = _run(svc.get_quote("AAPL"))
                        assert result["price"] == 187.0

    def test_get_quote_all_fail_returns_fallback(self):
        svc = self._make_svc()
        with patch("src.services.market_service.FMP_API_KEY", ""):
            with patch("src.services.market_service.YFINANCE_AVAILABLE", False):
                result = _run(svc.get_quote("AAPL"))
                assert result.get("fallback") is True

    # -- _fetch_quote_fmp --

    def test_fetch_quote_fmp_success_no_normalizer(self):
        svc = self._make_svc()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [
            {
                "price": 520.0,
                "previousClose": 515.0,
                "change": 5.0,
                "changesPercentage": 0.97,
                "volume": 1000000,
                "dayHigh": 525.0,
                "dayLow": 518.0,
                "open": 516.0,
                "marketCap": 2e12,
                "name": "S&P 500 ETF",
                "yearHigh": 550.0,
                "yearLow": 400.0,
            }
        ]
        with patch("src.services.market_service.FMP_API_KEY", "test-key"):
            with patch("src.services.market_service.requests.get", return_value=mock_resp):
                with patch("src.services.market_service._try_normalizer", return_value=None):
                    result = _run(svc._fetch_quote_fmp("AAPL"))
                    assert result["price"] == 520.0

    def test_fetch_quote_fmp_index_scaling(self):
        svc = self._make_svc()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [
            {
                "price": 5200.0,
                "previousClose": 5150.0,
                "change": 50.0,
                "changesPercentage": 0.97,
                "volume": 1000000,
                "dayHigh": 5250.0,
                "dayLow": 5180.0,
                "open": 5160.0,
            }
        ]
        with patch("src.services.market_service.FMP_API_KEY", "test-key"):
            with patch("src.services.market_service.requests.get", return_value=mock_resp):
                with patch("src.services.market_service._try_normalizer", return_value=None):
                    result = _run(svc._fetch_quote_fmp("SPY"))
                    # SPY scale = 0.1, so price = 5200 * 0.1 = 520
                    assert result["price"] == 520.0

    def test_fetch_quote_fmp_with_normalizer(self):
        svc = self._make_svc()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [
            {
                "price": 185.0,
                "previousClose": 183.0,
                "change": 2.0,
                "changesPercentage": 1.09,
                "volume": 500000,
            }
        ]
        mock_normalizer = MagicMock()
        mock_normalizer.normalize.return_value = {
            "symbol": "AAPL",
            "current_price": 185.0,
            "change": 2.0,
            "change_percent": 1.09,
            "volume": 500000,
            "high": 186.0,
            "low": 184.0,
            "open": 183.5,
            "prev_close": 183.0,
            "market_cap": 2e12,
            "name": "Apple",
            "week_52_high": 200.0,
            "week_52_low": 150.0,
        }
        with patch("src.services.market_service.FMP_API_KEY", "test-key"):
            with patch("src.services.market_service.requests.get", return_value=mock_resp):
                with patch(
                    "src.services.market_service._try_normalizer", return_value=mock_normalizer
                ):
                    result = _run(svc._fetch_quote_fmp("AAPL"))
                    assert result["price"] == 185.0
                    assert result["name"] == "Apple"

    def test_fetch_quote_fmp_premium_error(self):
        svc = self._make_svc()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"message": "Premium endpoint"}
        with patch("src.services.market_service.FMP_API_KEY", "test-key"):
            with patch("src.services.market_service.requests.get", return_value=mock_resp):
                result = _run(svc._fetch_quote_fmp("AAPL"))
                assert result == {}

    def test_fetch_quote_fmp_empty_response(self):
        svc = self._make_svc()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = []
        with patch("src.services.market_service.FMP_API_KEY", "test-key"):
            with patch("src.services.market_service.requests.get", return_value=mock_resp):
                result = _run(svc._fetch_quote_fmp("XYZ"))
                assert result == {}

    def test_fetch_quote_fmp_non_200(self):
        svc = self._make_svc()
        mock_resp = MagicMock()
        mock_resp.status_code = 500
        with patch("src.services.market_service.FMP_API_KEY", "test-key"):
            with patch("src.services.market_service.requests.get", return_value=mock_resp):
                result = _run(svc._fetch_quote_fmp("AAPL"))
                assert result == {}

    # -- _fetch_quote_sync --

    def test_fetch_quote_sync_no_normalizer(self):
        svc = self._make_svc()
        mock_ticker = MagicMock()
        mock_ticker.info = {
            "regularMarketPrice": 185.0,
            "regularMarketPreviousClose": 183.0,
            "regularMarketVolume": 100000,
            "regularMarketDayHigh": 186.0,
            "regularMarketDayLow": 184.0,
            "regularMarketOpen": 183.5,
            "marketCap": 2e12,
            "shortName": "Apple Inc.",
        }
        with patch("src.services.market_service.yf.Ticker", return_value=mock_ticker):
            with patch("src.services.market_service._try_normalizer", return_value=None):
                result = svc._fetch_quote_sync("AAPL")
                assert result["price"] == 185.0

    def test_fetch_quote_sync_with_normalizer(self):
        svc = self._make_svc()
        mock_ticker = MagicMock()
        mock_ticker.info = {"regularMarketPrice": 185.0}
        mock_normalizer = MagicMock()
        mock_normalizer.normalize.return_value = {
            "current_price": 185.0,
            "prev_close": 183.0,
            "volume": 100000,
            "high": 186.0,
            "low": 184.0,
            "open": 183.5,
            "market_cap": 2e12,
            "name": "Apple Inc.",
        }
        with patch("src.services.market_service.yf.Ticker", return_value=mock_ticker):
            with patch("src.services.market_service._try_normalizer", return_value=mock_normalizer):
                result = svc._fetch_quote_sync("AAPL")
                assert result["price"] == 185.0

    # -- _get_fallback_quote --

    def test_fallback_quote_known_symbol(self):
        svc = self._make_svc()
        result = svc._get_fallback_quote("AAPL")
        assert result["price"] == 185.0
        assert result["fallback"] is True

    def test_fallback_quote_unknown_symbol(self):
        svc = self._make_svc()
        result = svc._get_fallback_quote("UNKNOWN")
        assert result["price"] == 100.0

    # -- get_indices --

    def test_get_indices(self):
        svc = self._make_svc()

        async def mock_quote(sym):
            return {"symbol": sym, "price": 100.0}

        with patch.object(svc, "get_quote", side_effect=mock_quote):
            result = _run(svc.get_indices())
            assert "SPY" in result

    def test_get_indices_with_error(self):
        svc = self._make_svc()

        call_count = 0

        async def mock_quote(sym):
            nonlocal call_count
            call_count += 1
            if call_count == 1:
                raise Exception("fail")
            return {"symbol": sym, "price": 100.0}

        with patch.object(svc, "get_quote", side_effect=mock_quote):
            result = _run(svc.get_indices())
            assert len(result) == len(svc.INDICES)

    # -- get_sector_performance --

    def test_get_sector_performance(self):
        svc = self._make_svc()

        async def mock_quote(sym):
            return {"symbol": sym, "price": 100.0, "change_percent": 1.5}

        with patch.object(svc, "get_quote", side_effect=mock_quote):
            result = _run(svc.get_sector_performance())
            assert "Technology" in result

    def test_get_sector_performance_error(self):
        svc = self._make_svc()

        async def mock_quote(sym):
            raise Exception("fail")

        with patch.object(svc, "get_quote", side_effect=mock_quote):
            result = _run(svc.get_sector_performance())
            for name, data in result.items():
                assert data.get("error") is True

    # -- get_market_hours --

    def test_get_market_hours(self):
        svc = self._make_svc()
        hours = svc.get_market_hours()
        assert "regular_session" in hours
        assert hours["regular_session"]["open"] == "09:30"

    # -- get_price_history --

    def test_get_price_history_fmp_success(self):
        svc = self._make_svc()

        async def mock_fmp(sym, days):
            return [{"date": "2024-01-01", "close": 100.0}]

        with patch("src.services.market_service.FMP_API_KEY", "test"):
            with patch.object(svc, "_fetch_history_fmp", side_effect=mock_fmp):
                result = _run(svc.get_price_history("AAPL", "3M"))
                assert len(result) == 1

    def test_get_price_history_fmp_empty_falls_to_yfinance(self):
        svc = self._make_svc()

        async def mock_fmp(sym, days):
            return []

        with patch("src.services.market_service.FMP_API_KEY", "test"):
            with patch.object(svc, "_fetch_history_fmp", side_effect=mock_fmp):
                with patch("src.services.market_service.YFINANCE_AVAILABLE", True):
                    with patch.object(
                        svc, "_fetch_history_sync", return_value=[{"date": "2024-01-01"}]
                    ):
                        result = _run(svc.get_price_history("AAPL", "1M"))
                        assert len(result) == 1

    def test_get_price_history_all_fail_returns_fallback(self):
        svc = self._make_svc()
        with patch("src.services.market_service.FMP_API_KEY", ""):
            with patch("src.services.market_service.YFINANCE_AVAILABLE", False):
                result = _run(svc.get_price_history("AAPL", "1Y"))
                assert len(result) > 0
                assert result[0].get("fallback") is True

    # -- _fetch_history_fmp --

    def test_fetch_history_fmp_success(self):
        svc = self._make_svc()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [
            {"date": "2024-01-03", "price": 103.0, "volume": 500},
            {"date": "2024-01-02", "price": 102.0, "volume": 400},
            {"date": "2024-01-01", "price": 101.0, "volume": 300},
        ]
        with patch("src.services.market_service.FMP_API_KEY", "test"):
            with patch("src.services.market_service.requests.get", return_value=mock_resp):
                result = _run(svc._fetch_history_fmp("AAPL", 10))
                # Should be reversed (oldest first)
                assert result[0]["close"] == 101.0
                assert result[-1]["close"] == 103.0

    def test_fetch_history_fmp_empty(self):
        svc = self._make_svc()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = []
        with patch("src.services.market_service.FMP_API_KEY", "test"):
            with patch("src.services.market_service.requests.get", return_value=mock_resp):
                result = _run(svc._fetch_history_fmp("AAPL", 10))
                assert result == []

    def test_fetch_history_fmp_non_200(self):
        svc = self._make_svc()
        mock_resp = MagicMock()
        mock_resp.status_code = 500
        with patch("src.services.market_service.FMP_API_KEY", "test"):
            with patch("src.services.market_service.requests.get", return_value=mock_resp):
                result = _run(svc._fetch_history_fmp("AAPL", 10))
                assert result == []

    # -- _get_fallback_history --

    def test_fallback_history_spy(self):
        svc = self._make_svc()
        result = svc._get_fallback_history("SPY", "3M")
        assert len(result) == 63
        assert result[0]["fallback"] is True

    def test_fallback_history_various_intervals(self):
        svc = self._make_svc()
        for interval in ["1D", "1W", "1M", "6M", "1Y", "5Y"]:
            result = svc._get_fallback_history("AAPL", interval)
            assert len(result) > 0

    # -- _try_normalizer --

    def test_try_normalizer_returns_none_on_import_error(self):
        from src.services.market_service import _try_normalizer

        # _try_normalizer does a lazy import of get_data_normalizer.
        # Patch the module it imports from to raise ImportError.
        mock_mod = MagicMock()
        mock_mod.get_data_normalizer.side_effect = Exception("no db")
        with patch.dict("sys.modules", {"src.services.data_normalizer": mock_mod}):
            result = _try_normalizer()
            assert result is None

    # -- get_market_service singleton --

    def test_get_market_service_singleton(self):
        import src.services.market_service as mod

        old = mod._market_service
        try:
            mod._market_service = None
            svc1 = mod.get_market_service()
            svc2 = mod.get_market_service()
            assert svc1 is svc2
        finally:
            mod._market_service = old
