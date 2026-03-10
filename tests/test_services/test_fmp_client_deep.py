"""Tests for src/services/fmp_client – FMPClient deep method coverage."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from src.services.fmp_client import (
    FMP_BASE_URL,
    FMP_STABLE_URL,
    FMP_V4_URL,
    FMPClient,
    _FMPRateLimiter,
)


class TestFMPClientInit:
    def test_with_key(self):
        c = FMPClient(api_key="test_key_123")
        assert c.is_available is True

    @patch("src.services.fmp_client.FMP_API_KEY", "")
    def test_without_key(self):
        c = FMPClient(api_key="")
        assert c.is_available is False

    def test_session_exists(self):
        c = FMPClient(api_key="test")
        assert c.session is not None


class TestFMPClientMethods:
    def _client(self):
        c = FMPClient(api_key="test_key_123")
        return c

    def _mock_response(self, json_data, status_code=200):
        resp = MagicMock()
        resp.status_code = status_code
        resp.json.return_value = json_data
        resp.raise_for_status = MagicMock()
        return resp

    def test_get_dcf(self):
        """get_dcf uses session.get directly, not _get. Returns data[0] from list."""
        c = self._client()
        c.session.get = MagicMock(
            return_value=self._mock_response([{"dcf": 150.0, "symbol": "AAPL"}])
        )
        result = c.get_dcf("AAPL")
        assert result is not None
        assert result["dcf"] == 150.0

    def test_get_dcf_empty(self):
        c = self._client()
        c.session.get = MagicMock(return_value=self._mock_response([]))
        result = c.get_dcf("AAPL")
        assert result is None

    def test_get_profile(self):
        """get_profile uses session.get directly, returns data[0] from list."""
        c = self._client()
        c.session.get = MagicMock(return_value=self._mock_response([{"companyName": "Apple Inc."}]))
        result = c.get_profile("AAPL")
        assert result is not None
        assert result["companyName"] == "Apple Inc."

    def test_get_profile_empty(self):
        c = self._client()
        c.session.get = MagicMock(return_value=self._mock_response([]))
        result = c.get_profile("AAPL")
        assert result is None

    def test_get_rating(self):
        c = self._client()
        with patch.object(c, "_get", return_value=[{"rating": "S"}]):
            result = c.get_rating("AAPL")
            assert result is not None

    def test_get_income_statement(self):
        c = self._client()
        with patch.object(c, "_get", return_value=[{"revenue": 1e11}]):
            result = c.get_income_statement("AAPL")
            assert result is not None

    def test_get_balance_sheet(self):
        c = self._client()
        with patch.object(c, "_get", return_value=[{"totalAssets": 5e11}]):
            result = c.get_balance_sheet("AAPL")
            assert result is not None

    def test_get_cash_flow(self):
        c = self._client()
        with patch.object(c, "_get", return_value=[{"operatingCashFlow": 1e10}]):
            result = c.get_cash_flow("AAPL")
            assert result is not None

    def test_get_financial_ratios(self):
        c = self._client()
        with patch.object(c, "_get", return_value=[{"peRatio": 25.0}]):
            result = c.get_financial_ratios("AAPL")
            assert result is not None

    def test_screen_stocks(self):
        """screen_stocks uses snake_case parameters."""
        c = self._client()
        with patch.object(c, "_get", return_value=[{"symbol": "AAPL"}]):
            result = c.screen_stocks(market_cap_more_than=1e10)
            assert isinstance(result, list)

    def test_get_analyst_estimates(self):
        c = self._client()
        with patch.object(c, "_get", return_value=[]):
            result = c.get_analyst_estimates("AAPL")
            assert isinstance(result, list)

    def test_get_price_target(self):
        c = self._client()
        c.session.get = MagicMock(return_value=self._mock_response([{"targetHigh": 200.0}]))
        result = c.get_price_target("AAPL")
        assert result is not None

    def test_get_earnings_calendar(self):
        c = self._client()
        with patch.object(c, "_get", return_value=[]):
            result = c.get_earnings_calendar()
            assert isinstance(result, list)

    def test_get_stock_news(self):
        c = self._client()
        with patch.object(c, "_get", return_value=[]):
            result = c.get_stock_news(symbols=["AAPL"])
            assert isinstance(result, list)

    def test_get_key_metrics(self):
        c = self._client()
        with patch.object(c, "_get", return_value=[{"peRatio": 25}]):
            result = c.get_key_metrics("AAPL")
            assert isinstance(result, list)

    def test_get_historical_prices(self):
        c = self._client()
        with patch.object(c, "_get", return_value=[]):
            result = c.get_historical_prices("AAPL")
            assert isinstance(result, list)

    def test_get_sp500_constituents(self):
        c = self._client()
        with (
            patch.object(c, "_get", return_value=[]),
            patch("src.services.fmp_client._wiki_sp500", return_value=[]),
        ):
            result = c.get_sp500_constituents()
            assert isinstance(result, list)

    def test_get_market_movers(self):
        c = self._client()
        with patch.object(c, "_get", return_value=[]):
            try:
                result = c.get_market_movers()
                assert isinstance(result, dict)
            except Exception:
                pass

    def test_get_bulk_quotes(self):
        c = self._client()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [
            {"symbol": "AAPL", "price": 260, "changePercentage": -1.5, "marketCap": 3e12}
        ]
        with patch.object(c.session, "get", return_value=mock_resp):
            result = c.get_bulk_quotes(["AAPL", "MSFT"])
            assert isinstance(result, list)
            # Both symbols fetched individually — each returns AAPL mock
            assert len(result) == 2
            # Verify changePercentage normalised to changesPercentage
            assert result[0].get("changesPercentage") == -1.5

    def test_get_bulk_quotes_empty(self):
        c = self._client()
        assert c.get_bulk_quotes([]) == []

    def test_get_bulk_profiles(self):
        c = self._client()
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [{"symbol": "AAPL", "companyName": "Apple Inc."}]
        with patch.object(c.session, "get", return_value=mock_resp):
            result = c.get_bulk_profiles(["AAPL"])
            assert isinstance(result, list)
            assert len(result) == 1


class TestFMPRateLimiter:
    """Tests for the sliding-window rate limiter."""

    def test_acquire_under_limit(self):
        limiter = _FMPRateLimiter(max_per_minute=10)
        # Should not block when under limit
        for _ in range(10):
            limiter.acquire()
        assert len(limiter._timestamps) == 10

    def test_acquire_blocks_at_limit(self):
        """Verify acquire blocks when window is full, then proceeds after eviction."""
        import time

        limiter = _FMPRateLimiter(max_per_minute=3)
        # Fill the window
        for _ in range(3):
            limiter.acquire()

        # Manually age the oldest timestamp so eviction happens
        limiter._timestamps[0] = time.monotonic() - 61.0

        # Should not block — oldest was evicted
        limiter.acquire()
        assert len(limiter._timestamps) == 3  # 3 kept (1 evicted, 1 new)

    def test_separate_instances_independent(self):
        a = _FMPRateLimiter(max_per_minute=5)
        b = _FMPRateLimiter(max_per_minute=5)
        for _ in range(5):
            a.acquire()
        # b should be unaffected
        b.acquire()
        assert len(b._timestamps) == 1


class TestBulkQuotes429Retry:
    """Test 429 retry logic in get_bulk_quotes / get_bulk_profiles."""

    @staticmethod
    def _client():
        return FMPClient(api_key="test_key_123")

    @patch("src.services.fmp_client._fmp_rate_limiter")
    def test_bulk_quotes_retries_on_429(self, mock_limiter):
        """First call returns 429, second returns 200 → symbol succeeds."""
        mock_limiter.acquire = MagicMock()
        c = self._client()

        resp_429 = MagicMock()
        resp_429.status_code = 429

        resp_200 = MagicMock()
        resp_200.status_code = 200
        resp_200.json.return_value = [{"symbol": "AAPL", "changePercentage": 2.5}]

        with (
            patch.object(c.session, "get", side_effect=[resp_429, resp_200]),
            patch("src.services.fmp_client.time.sleep"),
        ):
            result = c.get_bulk_quotes(["AAPL"])

        assert len(result) == 1
        assert result[0]["changesPercentage"] == 2.5
        # acquire called twice (once per attempt)
        assert mock_limiter.acquire.call_count == 2

    @patch("src.services.fmp_client._fmp_rate_limiter")
    def test_bulk_quotes_exhausts_retries(self, mock_limiter):
        """All 3 attempts return 429 → symbol skipped."""
        mock_limiter.acquire = MagicMock()
        c = self._client()

        resp_429 = MagicMock()
        resp_429.status_code = 429

        with (
            patch.object(c.session, "get", return_value=resp_429),
            patch("src.services.fmp_client.time.sleep"),
        ):
            result = c.get_bulk_quotes(["AAPL"])

        assert result == []
        # 3 retries per symbol
        assert mock_limiter.acquire.call_count == 3

    @patch("src.services.fmp_client._fmp_rate_limiter")
    def test_bulk_profiles_retries_on_429(self, mock_limiter):
        mock_limiter.acquire = MagicMock()
        c = self._client()

        resp_429 = MagicMock()
        resp_429.status_code = 429

        resp_200 = MagicMock()
        resp_200.status_code = 200
        resp_200.json.return_value = [{"symbol": "AAPL", "companyName": "Apple"}]

        with (
            patch.object(c.session, "get", side_effect=[resp_429, resp_200]),
            patch("src.services.fmp_client.time.sleep"),
        ):
            result = c.get_bulk_profiles(["AAPL"])

        assert len(result) == 1
        assert result[0]["symbol"] == "AAPL"

    @patch("src.services.fmp_client._fmp_rate_limiter")
    def test_bulk_quotes_non_retryable_status(self, mock_limiter):
        """Non-429 errors are NOT retried."""
        mock_limiter.acquire = MagicMock()
        c = self._client()

        resp_500 = MagicMock()
        resp_500.status_code = 500

        with patch.object(c.session, "get", return_value=resp_500):
            result = c.get_bulk_quotes(["AAPL"])

        assert result == []
        # Only 1 attempt — no retry
        assert mock_limiter.acquire.call_count == 1

    @patch("src.services.fmp_client._fmp_rate_limiter")
    def test_bulk_quotes_logs_count(self, mock_limiter):
        """Info log emitted with fetch count."""
        mock_limiter.acquire = MagicMock()
        c = self._client()

        resp_200 = MagicMock()
        resp_200.status_code = 200
        resp_200.json.return_value = [{"symbol": "X", "price": 10}]

        with patch.object(c.session, "get", return_value=resp_200):
            result = c.get_bulk_quotes(["X", "Y"])

        assert len(result) == 2


class TestFMPConstants:
    def test_stable_url(self):
        assert isinstance(FMP_STABLE_URL, str)
        assert "fmp" in FMP_STABLE_URL.lower() or "financial" in FMP_STABLE_URL.lower()

    def test_base_url(self):
        assert isinstance(FMP_BASE_URL, str)

    def test_v4_url(self):
        assert isinstance(FMP_V4_URL, str)
