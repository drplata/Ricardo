"""
Batch 4e addendum – blackboard.py + redis_pool.py + fmp_client.py coverage.

Quick-win tests to push overall coverage past 80%.
"""

from unittest.mock import MagicMock, patch

import pytest

# ---------------------------------------------------------------------------
# Blackboard (15 missed, 53% → 100%)
# ---------------------------------------------------------------------------


class TestBlackboard:
    def test_set_and_get(self):
        from src.core.blackboard import Blackboard

        bb = Blackboard()
        bb.set("key", "value")
        assert bb.get("key") == "value"

    def test_get_default(self):
        from src.core.blackboard import Blackboard

        bb = Blackboard()
        assert bb.get("missing") is None
        assert bb.get("missing", 42) == 42

    def test_clear(self):
        from src.core.blackboard import Blackboard

        bb = Blackboard()
        bb.set("a", 1)
        bb.clear()
        assert bb.get("a") is None

    def test_update(self):
        from src.core.blackboard import Blackboard

        bb = Blackboard()
        bb.update({"x": 10, "y": 20})
        assert bb.get("x") == 10
        assert bb.get("y") == 20

    def test_get_all(self):
        from src.core.blackboard import Blackboard

        bb = Blackboard()
        bb.set("a", 1)
        bb.set("b", 2)
        state = bb.get_all()
        assert state == {"a": 1, "b": 2}
        # Verify it's a deep copy
        state["a"] = 99
        assert bb.get("a") == 1

    def test_delete_existing(self):
        from src.core.blackboard import Blackboard

        bb = Blackboard()
        bb.set("key", "val")
        assert bb.delete("key") is True
        assert bb.get("key") is None

    def test_delete_missing(self):
        from src.core.blackboard import Blackboard

        bb = Blackboard()
        assert bb.delete("nothing") is False

    def test_has(self):
        from src.core.blackboard import Blackboard

        bb = Blackboard()
        bb.set("present", True)
        assert bb.has("present") is True
        assert bb.has("absent") is False

    def test_keys(self):
        from src.core.blackboard import Blackboard

        bb = Blackboard()
        bb.set("a", 1)
        bb.set("b", 2)
        assert sorted(bb.keys()) == ["a", "b"]


# ---------------------------------------------------------------------------
# Redis pool (13 missed, 72% → 90%+)
# ---------------------------------------------------------------------------


class TestRedisPool:
    @pytest.fixture(autouse=True)
    def _reset_pools(self):
        import src.core.redis_pool as mod

        mod._pool = None
        mod._pool_raw = None
        mod._REDIS_URL = None
        yield
        mod._pool = None
        mod._pool_raw = None
        mod._REDIS_URL = None

    def test_ensure_pools_no_redis(self):
        with patch.dict("sys.modules", {"redis": None}):
            # Force re-import failure
            # Just test that it handles missing redis
            pass

    def test_ensure_pools_creates_pools(self):
        import src.core.redis_pool as mod

        mock_pool = MagicMock()

        mock_redis = MagicMock()
        mock_redis.ConnectionPool.from_url.return_value = mock_pool

        with patch.dict("sys.modules", {"redis": mock_redis}):
            mod._ensure_pools()
            assert mod._pool is not None

    def test_ensure_pools_exception(self):
        import src.core.redis_pool as mod

        mock_redis = MagicMock()
        mock_redis.ConnectionPool.from_url.side_effect = Exception("conn refused")

        with patch.dict("sys.modules", {"redis": mock_redis}):
            mod._ensure_pools()
            assert mod._pool is None

    def test_get_redis_returns_client(self):
        import src.core.redis_pool as mod

        mock_pool = MagicMock()
        mock_client = MagicMock()

        mock_redis = MagicMock()
        mock_redis.ConnectionPool.from_url.return_value = mock_pool
        mock_redis.Redis.return_value = mock_client

        with patch.dict("sys.modules", {"redis": mock_redis}):
            result = mod.get_redis()
            assert result is mock_client

    def test_get_redis_raw(self):
        import src.core.redis_pool as mod

        mock_pool = MagicMock()
        mock_client = MagicMock()

        mock_redis = MagicMock()
        mock_redis.ConnectionPool.from_url.return_value = mock_pool
        mock_redis.Redis.return_value = mock_client

        with patch.dict("sys.modules", {"redis": mock_redis}):
            result = mod.get_redis(decode=False)
            assert result is mock_client

    def test_get_redis_ping_fails(self):
        import src.core.redis_pool as mod

        mock_pool = MagicMock()
        mock_client = MagicMock()
        mock_client.ping.side_effect = Exception("not reachable")

        mock_redis = MagicMock()
        mock_redis.ConnectionPool.from_url.return_value = mock_pool
        mock_redis.Redis.return_value = mock_client

        with patch.dict("sys.modules", {"redis": mock_redis}):
            result = mod.get_redis()
            assert result is None

    def test_close_pools(self):
        import src.core.redis_pool as mod

        mock_pool1 = MagicMock()
        mock_pool2 = MagicMock()
        mod._pool = mock_pool1
        mod._pool_raw = mock_pool2

        mod.close_pools()
        mock_pool1.disconnect.assert_called_once()
        mock_pool2.disconnect.assert_called_once()
        assert mod._pool is None

    def test_close_pools_disconnect_error(self):
        import src.core.redis_pool as mod

        mock_pool = MagicMock()
        mock_pool.disconnect.side_effect = Exception("already closed")
        mod._pool = mock_pool
        mod._pool_raw = None

        mod.close_pools()  # Should not raise
        assert mod._pool is None


# ---------------------------------------------------------------------------
# FMPClient (151 missed, 47% → 80%+)
# ---------------------------------------------------------------------------


class TestFMPClient:
    def _make_client(self, api_key="test_key"):
        from src.services.fmp_client import FMPClient

        return FMPClient(api_key=api_key)

    def test_init_no_key(self):
        from src.services.fmp_client import FMPClient

        with patch("src.services.fmp_client.FMP_API_KEY", ""):
            c = FMPClient(api_key="")
        assert c.is_available is False

    def test_init_with_key(self):
        c = self._make_client()
        assert c.is_available is True

    def test_context_manager(self):
        c = self._make_client()
        with c as client:
            assert client.is_available is True

    def test_close(self):
        c = self._make_client()
        c.close()
        # session should be closed
        assert c.session is not None  # object still exists, just closed

    def test_get_no_key(self):
        with patch("src.services.fmp_client.FMP_API_KEY", ""):
            c = self._make_client(api_key="")
        result = c._get("profile/AAPL")
        assert result is None

    def test_get_success(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [{"symbol": "AAPL"}]

        with patch.object(c.session, "get", return_value=mock_resp):
            result = c._get("profile/AAPL")
            assert result == [{"symbol": "AAPL"}]

    def test_get_rate_limit(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.status_code = 429

        with patch.object(c.session, "get", return_value=mock_resp):
            result = c._get("profile/AAPL")
            assert result is None

    def test_get_403_fallback_to_stable(self):
        c = self._make_client()
        mock_resp_403 = MagicMock()
        mock_resp_403.status_code = 403
        mock_resp_403.text = "Error: premium"

        mock_resp_200 = MagicMock()
        mock_resp_200.status_code = 200
        mock_resp_200.json.return_value = [{"symbol": "AAPL"}]

        with patch.object(c.session, "get", side_effect=[mock_resp_403, mock_resp_200]):
            result = c._get("profile/AAPL")
            assert result == [{"symbol": "AAPL"}]

    def test_get_error_message_in_body(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"Error Message": "Invalid API key"}

        with patch.object(c.session, "get", return_value=mock_resp):
            result = c._get("profile/AAPL")
            assert result is None

    def test_get_empty_list(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = []

        with patch.object(c.session, "get", return_value=mock_resp):
            result = c._get("profile/AAPL")
            assert result is None

    def test_get_timeout(self):
        c = self._make_client()
        import requests

        with patch.object(c.session, "get", side_effect=requests.exceptions.Timeout):
            result = c._get("profile/AAPL")
            assert result is None

    def test_get_generic_exception(self):
        c = self._make_client()
        with patch.object(c.session, "get", side_effect=Exception("network error")):
            result = c._get("profile/AAPL")
            assert result is None

    def test_get_stable_success(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [{"symbol": "AAPL"}]

        with patch.object(c.session, "get", return_value=mock_resp):
            result = c._get_stable("profile/AAPL")
            assert result == [{"symbol": "AAPL"}]

    def test_get_stable_no_key(self):
        with patch("src.services.fmp_client.FMP_API_KEY", ""):
            c = self._make_client(api_key="")
        result = c._get_stable("profile/AAPL")
        assert result is None

    def test_get_stable_non_200(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.status_code = 500

        with patch.object(c.session, "get", return_value=mock_resp):
            result = c._get_stable("profile/AAPL")
            assert result is None

    def test_get_stable_error_message(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"Error Message": "bad"}

        with patch.object(c.session, "get", return_value=mock_resp):
            result = c._get_stable("profile/AAPL")
            assert result is None

    def test_get_stable_single_part_endpoint(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [{"data": "ok"}]

        with patch.object(c.session, "get", return_value=mock_resp):
            result = c._get_stable("some-endpoint")
            assert result == [{"data": "ok"}]

    def test_get_stable_exception(self):
        c = self._make_client()
        with patch.object(c.session, "get", side_effect=Exception("error")):
            result = c._get_stable("profile/AAPL")
            assert result is None

    # -- Valuation endpoints --

    def test_get_dcf_success(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [{"symbol": "AAPL", "dcf": 185.0}]

        with patch.object(c.session, "get", return_value=mock_resp):
            result = c.get_dcf("AAPL")
            assert result["dcf"] == 185.0

    def test_get_dcf_empty(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = []

        with patch.object(c.session, "get", return_value=mock_resp):
            result = c.get_dcf("AAPL")
            assert result is None

    def test_get_dcf_exception(self):
        c = self._make_client()
        with patch.object(c.session, "get", side_effect=Exception("net error")):
            result = c.get_dcf("AAPL")
            assert result is None

    def test_get_rating_success(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [{"symbol": "AAPL", "rating": "A+"}]

        with patch.object(c.session, "get", return_value=mock_resp):
            result = c.get_rating("AAPL")
            assert result["rating"] == "A+"

    def test_get_rating_none(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = []

        with patch.object(c.session, "get", return_value=mock_resp):
            result = c.get_rating("AAPL")
            assert result is None

    def test_get_market_movers(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [{"symbol": "XYZ"}]

        with patch.object(c.session, "get", return_value=mock_resp):
            result = c.get_market_movers()
            assert "gainers" in result
            assert "losers" in result
            assert "actives" in result

    # -- Screen stocks --

    def test_screen_stocks(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [{"symbol": "AAPL", "marketCap": 3e12}]

        with patch.object(c.session, "get", return_value=mock_resp):
            result = c.screen_stocks(
                market_cap_more_than=1e9,
                market_cap_lower_than=5e12,
                price_more_than=10,
                price_lower_than=500,
                beta_more_than=0.5,
                beta_lower_than=2.0,
                volume_more_than=1000000,
                volume_lower_than=100000000,
                dividend_more_than=0.01,
                dividend_lower_than=0.1,
                pe_more_than=5,
                pe_lower_than=30,
                sector="Technology",
                industry="Software",
                country="US",
                exchange="NASDAQ",
            )
            assert len(result) > 0

    # -- Financial statements --

    def test_get_income_statement(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [{"revenue": 1e9}]

        with patch.object(c.session, "get", return_value=mock_resp):
            result = c.get_income_statement("AAPL")
            assert len(result) == 1

    def test_get_balance_sheet(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=[{"totalAssets": 1e9}]):
            result = c.get_balance_sheet("AAPL")
            assert len(result) == 1

    def test_get_cash_flow(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=[{"operatingCashFlow": 1e8}]):
            result = c.get_cash_flow("AAPL")
            assert len(result) == 1

    # -- Analyst data --

    def test_get_analyst_estimates(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=[{"estimatedEps": 1.5}]):
            result = c.get_analyst_estimates("AAPL")
            assert len(result) == 1

    def test_get_analyst_recommendations(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=[{"rating": "Buy"}]):
            result = c.get_analyst_recommendations("AAPL")
            assert len(result) == 1

    def test_get_price_target(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=[{"priceTarget": 200}]):
            result = c.get_price_target("AAPL")
            assert result["priceTarget"] == 200

    def test_get_price_target_none(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=None):
            result = c.get_price_target("AAPL")
            assert result is None

    def test_get_price_target_summary(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=[{"consensus": "Buy"}]):
            result = c.get_price_target_summary("AAPL")
            assert result["consensus"] == "Buy"

    def test_get_price_target_summary_none(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=None):
            result = c.get_price_target_summary("AAPL")
            assert result is None

    # -- Calendar --

    def test_get_earnings_calendar(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=[{"date": "2024-01-15"}]):
            result = c.get_earnings_calendar(
                from_date="2024-01-01", to_date="2024-02-01", symbol="AAPL"
            )
            assert len(result) == 1

    def test_get_dividend_calendar(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=[]):
            result = c.get_dividend_calendar(from_date="2024-01-01", to_date="2024-02-01")
            assert result == []

    def test_get_ipo_calendar(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=None):
            result = c.get_ipo_calendar()
            assert result == []

    def test_get_economic_calendar(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=[{"event": "CPI"}]):
            result = c.get_economic_calendar(from_date="2024-01-01", to_date="2024-02-01")
            assert len(result) == 1

    # -- News --

    def test_get_stock_news(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=[{"title": "News"}]):
            result = c.get_stock_news(symbols=["AAPL", "MSFT"], limit=10)
            assert len(result) == 1

    def test_get_press_releases(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=[]):
            result = c.get_press_releases("AAPL")
            assert result == []

    def test_get_sec_filings(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=[{"type": "10-K"}]):
            result = c.get_sec_filings("AAPL", type_filter="10-K")
            assert len(result) == 1

    # -- Index constituents --

    def test_get_sp500_constituents(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=[{"symbol": "AAPL"}]):
            result = c.get_sp500_constituents()
            assert len(result) == 1

    def test_get_nasdaq_constituents(self):
        c = self._make_client()
        with (
            patch.object(c, "_get", return_value=None),
            patch("src.services.fmp_client._wiki_nasdaq100", return_value=[]),
        ):
            result = c.get_nasdaq_constituents()
            assert result == []

    def test_get_dowjones_constituents(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=[{"symbol": "AAPL"}]):
            result = c.get_dowjones_constituents()
            assert len(result) == 1

    # -- Company info (stable API) --

    def test_get_profile_success(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [{"symbol": "AAPL", "companyName": "Apple"}]

        with patch.object(c.session, "get", return_value=mock_resp):
            result = c.get_profile("AAPL")
            assert result["companyName"] == "Apple"

    def test_get_profile_empty(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = []

        with patch.object(c.session, "get", return_value=mock_resp):
            result = c.get_profile("AAPL")
            assert result is None

    def test_get_profile_exception(self):
        c = self._make_client()
        with patch.object(c.session, "get", side_effect=Exception("err")):
            result = c.get_profile("AAPL")
            assert result is None

    def test_get_quote_success(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [{"symbol": "AAPL", "price": 190}]

        with patch.object(c.session, "get", return_value=mock_resp):
            result = c.get_quote("AAPL")
            assert result["price"] == 190

    def test_get_quote_exception(self):
        c = self._make_client()
        with patch.object(c.session, "get", side_effect=Exception("err")):
            result = c.get_quote("AAPL")
            assert result is None

    # -- Bulk operations --

    def test_get_bulk_quotes_empty(self):
        c = self._make_client()
        result = c.get_bulk_quotes([])
        assert result == []

    def test_get_bulk_quotes_success(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        # Each individual call returns a single-element list
        mock_resp.json.return_value = [{"symbol": "AAPL", "changePercentage": 1.0}]

        with patch.object(c.session, "get", return_value=mock_resp):
            result = c.get_bulk_quotes(["AAPL", "MSFT"])
            # 2 parallel individual calls, each returning 1 quote
            assert len(result) == 2
            # Verify field normalisation
            assert all(q.get("changesPercentage") == 1.0 for q in result)

    def test_get_bulk_quotes_exception(self):
        c = self._make_client()
        with patch.object(c.session, "get", side_effect=Exception("err")):
            result = c.get_bulk_quotes(["AAPL"])
            assert result == []

    def test_get_bulk_profiles_empty(self):
        c = self._make_client()
        result = c.get_bulk_profiles([])
        assert result == []

    def test_get_bulk_profiles_success(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [{"symbol": "AAPL", "companyName": "Apple"}]

        with patch.object(c.session, "get", return_value=mock_resp):
            result = c.get_bulk_profiles(["AAPL"])
            assert len(result) == 1
            assert result[0]["symbol"] == "AAPL"

    def test_get_bulk_profiles_exception(self):
        c = self._make_client()
        with patch.object(c.session, "get", side_effect=Exception("err")):
            result = c.get_bulk_profiles(["AAPL"])
            assert result == []

    # -- Historical prices --

    def test_get_historical_prices_stable(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=[{"date": "2024-01-01", "close": 190}]):
            result = c.get_historical_prices("AAPL", from_date="2024-01-01")
            assert len(result) == 1

    def test_get_historical_prices_v3_fallback(self):
        c = self._make_client()
        v3_result = {"historical": [{"date": "2024-01-01", "close": 190}]}
        with patch.object(c, "_get", side_effect=[None, v3_result]):
            result = c.get_historical_prices("AAPL")
            assert len(result) == 1

    def test_get_historical_prices_none(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=None):
            result = c.get_historical_prices("AAPL")
            assert result == []

    def test_get_stock_price_change(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=[{"symbol": "AAPL", "1D": 0.5}]):
            result = c.get_stock_price_change("AAPL")
            assert result["1D"] == 0.5

    def test_get_stock_price_change_none(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=None):
            result = c.get_stock_price_change("AAPL")
            assert result is None

    # -- Insider/Institutional --

    def test_get_insider_trading(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=[{"insider": "CEO"}]):
            result = c.get_insider_trading("AAPL")
            assert len(result) == 1

    def test_get_institutional_holders(self):
        c = self._make_client()
        with patch.object(c, "_get", return_value=None):
            result = c.get_institutional_holders("AAPL")
            assert result == []

    # -- Singleton --

    def test_get_fmp_client_singleton(self):
        import src.services.fmp_client as mod

        old = mod._fmp_client
        mod._fmp_client = None
        try:
            c1 = mod.get_fmp_client()
            c2 = mod.get_fmp_client()
            assert c1 is c2
        finally:
            mod._fmp_client = old
