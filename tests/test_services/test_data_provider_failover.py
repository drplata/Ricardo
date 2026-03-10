"""
Tests for DataProviderRouter failover behaviour.

Verifies that when a higher-priority provider fails, the router
correctly falls back to the next available provider in the chain.

Issue #60
"""

from __future__ import annotations

from unittest.mock import patch

import pytest

from src.services.data_provider_router import (
    DataProviderRouter,
    ProviderCircuitState,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_router() -> DataProviderRouter:
    """Create a fresh router with clean circuit breakers."""
    router = DataProviderRouter()
    # Reset all circuits so test isolation is guaranteed
    for circuit in router._circuits.values():
        circuit.reset()
    return router


def _success_data(provider: str) -> dict:
    """Return minimal valid fundamentals data for a provider."""
    return {
        "ticker": "AAPL",
        "company_name": "Apple Inc.",
        "current_price": 175.0,
        "price": 175.0,
        "source": provider,
    }


def _quote_data(provider: str) -> dict:
    """Return minimal valid quote data for a provider."""
    return {
        "ticker": "AAPL",
        "price": 175.0,
        "source": provider,
    }


def _price_history_data(provider: str) -> dict:
    """Return minimal valid price history data for a provider."""
    return {
        "ticker": "AAPL",
        "period": "1y",
        "interval": "1d",
        "prices": [170.0, 171.0, 172.0],
        "dates": ["2025-01-01", "2025-01-02", "2025-01-03"],
        "volumes": [1000000, 1100000, 1200000],
    }


# ===========================================================================
# Test: get_fundamentals failover
# ===========================================================================


class TestGetFundamentalsFailover:
    """Verify failover in get_fundamentals (FMP -> Polygon -> Tiingo -> yfinance)."""

    @pytest.mark.timeout(10)
    @patch.object(DataProviderRouter, "_call_provider")
    @patch("src.models.valuation_registry.detect_asset_class", side_effect=Exception("skip"))
    def test_fmp_fails_falls_back_to_polygon(self, _detect, mock_call):
        """When FMP raises, the router should try Polygon and succeed."""
        router = _make_router()

        def side_effect(provider_name, ticker, *, asset_class=None):
            if provider_name == "fmp":
                raise ConnectionError("FMP is down")
            if provider_name == "polygon":
                return _success_data("polygon")
            raise ValueError(f"Unexpected provider: {provider_name}")

        mock_call.side_effect = side_effect

        result = router.get_fundamentals("AAPL")
        assert result.get("_provider") == "polygon"
        assert result["current_price"] == 175.0
        assert "error" not in result

    @pytest.mark.timeout(10)
    @patch.object(DataProviderRouter, "_call_provider")
    @patch("src.models.valuation_registry.detect_asset_class", side_effect=Exception("skip"))
    def test_fmp_and_polygon_fail_falls_back_to_tiingo(self, _detect, mock_call):
        """When FMP and Polygon both raise, the router should try Tiingo."""
        router = _make_router()

        def side_effect(provider_name, ticker, *, asset_class=None):
            if provider_name == "fmp":
                raise ConnectionError("FMP is down")
            if provider_name == "polygon":
                raise ConnectionError("Polygon is down")
            if provider_name == "tiingo":
                return _success_data("tiingo")
            raise ValueError(f"Unexpected provider: {provider_name}")

        mock_call.side_effect = side_effect

        result = router.get_fundamentals("AAPL")
        assert result.get("_provider") == "tiingo"
        assert result["company_name"] == "Apple Inc."

    @pytest.mark.timeout(10)
    @patch.object(DataProviderRouter, "_call_provider")
    @patch("src.models.valuation_registry.detect_asset_class", side_effect=Exception("skip"))
    def test_all_providers_fail_returns_error(self, _detect, mock_call):
        """When every provider fails, an error dict is returned."""
        router = _make_router()

        mock_call.side_effect = ConnectionError("All down")

        result = router.get_fundamentals("AAPL")
        assert "error" in result
        assert result["error"] == "All data providers failed"
        assert "provider_errors" in result
        assert len(result["provider_errors"]) == 4  # fmp, polygon, tiingo, yfinance

    @pytest.mark.timeout(10)
    @patch.object(DataProviderRouter, "_call_provider")
    @patch("src.models.valuation_registry.detect_asset_class", side_effect=Exception("skip"))
    def test_successful_response_from_secondary_is_correct(self, _detect, mock_call):
        """Secondary provider response should contain _provider and _latency_ms metadata."""
        router = _make_router()

        def side_effect(provider_name, ticker, *, asset_class=None):
            if provider_name == "fmp":
                raise TimeoutError("FMP timed out")
            if provider_name == "polygon":
                return _success_data("polygon")
            raise ValueError(f"Unexpected: {provider_name}")

        mock_call.side_effect = side_effect

        result = router.get_fundamentals("AAPL")
        assert result["_provider"] == "polygon"
        assert "_latency_ms" in result
        assert isinstance(result["_latency_ms"], int)
        assert result["_latency_ms"] >= 0


# ===========================================================================
# Test: Circuit breaker opens after repeated failures
# ===========================================================================


class TestCircuitBreakerOpensOnRepeatedFailures:
    """After failure_threshold failures, the circuit should open and skip the provider."""

    @pytest.mark.timeout(10)
    @patch.object(DataProviderRouter, "_call_provider")
    @patch("src.models.valuation_registry.detect_asset_class", side_effect=Exception("skip"))
    def test_circuit_opens_after_threshold(self, _detect, mock_call):
        """After 5 failures (default threshold), FMP circuit opens."""
        router = _make_router()
        router._circuits["fmp"].failure_threshold = 3

        call_count = {"fmp": 0, "polygon": 0}

        def side_effect(provider_name, ticker, *, asset_class=None):
            call_count[provider_name] = call_count.get(provider_name, 0) + 1
            if provider_name == "fmp":
                raise ConnectionError("FMP error")
            return _success_data(provider_name)

        mock_call.side_effect = side_effect

        # First 3 calls: FMP fails, falls back to polygon
        for _ in range(3):
            result = router.get_fundamentals("AAPL")
            assert result["_provider"] == "polygon"

        # FMP circuit should now be OPEN
        assert router._circuits["fmp"].state == ProviderCircuitState.OPEN

        # 4th call: FMP is skipped entirely, polygon is called directly
        mock_call.reset_mock()
        call_count.clear()

        result = router.get_fundamentals("AAPL")
        assert result["_provider"] == "polygon"

        # Verify FMP was NOT called (circuit is open)
        fmp_calls = [c for c in mock_call.call_args_list if c[0][0] == "fmp"]
        assert len(fmp_calls) == 0

    @pytest.mark.timeout(10)
    def test_circuit_breaker_status_reflects_open_state(self):
        """get_status() should report the correct state."""
        router = _make_router()
        circuit = router._circuits["fmp"]
        circuit.failure_threshold = 2

        circuit.record_failure("err1")
        circuit.record_failure("err2")

        status = router.get_status()
        assert status["fmp"]["state"] == "open"
        assert status["fmp"]["failure_count"] == 2

    @pytest.mark.timeout(10)
    def test_reset_circuit_restores_closed_state(self):
        """reset_circuit() should reset a provider to CLOSED."""
        router = _make_router()
        circuit = router._circuits["fmp"]
        circuit.failure_threshold = 1
        circuit.record_failure("err")
        assert circuit.state == ProviderCircuitState.OPEN

        router.reset_circuit("fmp")
        assert circuit.state == ProviderCircuitState.CLOSED
        assert circuit.failure_count == 0


# ===========================================================================
# Test: get_quote failover
# ===========================================================================


class TestGetQuoteFailover:
    """Verify failover in get_quote."""

    @pytest.mark.timeout(10)
    @patch.object(DataProviderRouter, "_call_quote")
    @patch("src.models.valuation_registry.detect_asset_class", side_effect=Exception("skip"))
    def test_quote_falls_back_on_failure(self, _detect, mock_call):
        """When FMP quote fails, polygon quote is used."""
        router = _make_router()

        def side_effect(provider_name, ticker, *, asset_class=None):
            if provider_name == "fmp":
                raise ConnectionError("FMP down")
            if provider_name == "polygon":
                return _quote_data("polygon")
            raise ValueError(f"Unexpected: {provider_name}")

        mock_call.side_effect = side_effect

        result = router.get_quote("AAPL")
        assert result["_provider"] == "polygon"
        assert result["price"] == 175.0

    @pytest.mark.timeout(10)
    @patch.object(DataProviderRouter, "_call_quote")
    @patch("src.models.valuation_registry.detect_asset_class", side_effect=Exception("skip"))
    def test_quote_all_fail_returns_error(self, _detect, mock_call):
        """When all quote providers fail, error dict returned."""
        router = _make_router()
        mock_call.side_effect = ConnectionError("All down")

        result = router.get_quote("AAPL")
        assert "error" in result
        assert "All providers failed" in result["error"]


# ===========================================================================
# Test: get_price_history failover
# ===========================================================================


class TestGetPriceHistoryFailover:
    """Verify failover in get_price_history."""

    @pytest.mark.timeout(10)
    @patch.object(DataProviderRouter, "_call_price_history")
    @patch("src.models.valuation_registry.detect_asset_class", side_effect=Exception("skip"))
    def test_price_history_falls_back_on_failure(self, _detect, mock_call):
        """When FMP price history fails, polygon is tried."""
        router = _make_router()

        def side_effect(provider_name, ticker, period, interval, *, asset_class=None):
            if provider_name == "fmp":
                raise ConnectionError("FMP down")
            if provider_name == "polygon":
                return _price_history_data("polygon")
            raise ValueError(f"Unexpected: {provider_name}")

        mock_call.side_effect = side_effect

        result = router.get_price_history("AAPL")
        assert result["_provider"] == "polygon"
        assert len(result["prices"]) == 3

    @pytest.mark.timeout(10)
    @patch.object(DataProviderRouter, "_call_price_history")
    @patch("src.models.valuation_registry.detect_asset_class", side_effect=Exception("skip"))
    def test_price_history_all_fail_returns_error(self, _detect, mock_call):
        """When all providers fail for price history, error dict returned."""
        router = _make_router()
        mock_call.side_effect = ConnectionError("All down")

        result = router.get_price_history("AAPL")
        assert "error" in result
        assert "All providers failed" in result["error"]


# ===========================================================================
# Test: Provider order by asset class
# ===========================================================================


class TestProviderOrderByAssetClass:
    """Verify provider ordering is adjusted for different asset classes."""

    @pytest.mark.timeout(10)
    def test_equity_default_order(self):
        router = _make_router()
        order = router._get_provider_order("equity")
        assert order == ["fmp", "polygon", "tiingo", "yfinance"]

    @pytest.mark.timeout(10)
    def test_crypto_skips_fmp(self):
        router = _make_router()
        order = router._get_provider_order("crypto")
        assert "fmp" not in order
        assert order[0] == "polygon"

    @pytest.mark.timeout(10)
    def test_none_uses_default_order(self):
        router = _make_router()
        order = router._get_provider_order(None)
        assert order == ["fmp", "polygon", "tiingo", "yfinance"]

    @pytest.mark.timeout(10)
    def test_unknown_asset_class_uses_default(self):
        router = _make_router()
        order = router._get_provider_order("unknown_asset")
        assert order == ["fmp", "polygon", "tiingo", "yfinance"]


# ===========================================================================
# Test: Empty / invalid data triggers failover
# ===========================================================================


class TestInvalidDataTriggersFailover:
    """Provider returning empty or error data should trigger failover."""

    @pytest.mark.timeout(10)
    @patch.object(DataProviderRouter, "_call_provider")
    @patch("src.models.valuation_registry.detect_asset_class", side_effect=Exception("skip"))
    def test_empty_response_triggers_failover(self, _detect, mock_call):
        """An empty dict from FMP should trigger failover to polygon."""
        router = _make_router()

        def side_effect(provider_name, ticker, *, asset_class=None):
            if provider_name == "fmp":
                return {}  # Empty response
            if provider_name == "polygon":
                return _success_data("polygon")
            raise ValueError(f"Unexpected: {provider_name}")

        mock_call.side_effect = side_effect

        result = router.get_fundamentals("AAPL")
        assert result["_provider"] == "polygon"

    @pytest.mark.timeout(10)
    @patch.object(DataProviderRouter, "_call_provider")
    @patch("src.models.valuation_registry.detect_asset_class", side_effect=Exception("skip"))
    def test_error_field_triggers_failover(self, _detect, mock_call):
        """A response with 'error' key should trigger failover."""
        router = _make_router()

        def side_effect(provider_name, ticker, *, asset_class=None):
            if provider_name == "fmp":
                return {"error": "API limit reached"}
            if provider_name == "polygon":
                return _success_data("polygon")
            raise ValueError(f"Unexpected: {provider_name}")

        mock_call.side_effect = side_effect

        result = router.get_fundamentals("AAPL")
        assert result["_provider"] == "polygon"

    @pytest.mark.timeout(10)
    @patch.object(DataProviderRouter, "_call_provider")
    @patch("src.models.valuation_registry.detect_asset_class", side_effect=Exception("skip"))
    def test_no_price_or_name_triggers_failover(self, _detect, mock_call):
        """Data without price or name fields is rejected."""
        router = _make_router()

        def side_effect(provider_name, ticker, *, asset_class=None):
            if provider_name == "fmp":
                return {"ticker": "AAPL", "volume": 1000}  # No price or name
            if provider_name == "polygon":
                return _success_data("polygon")
            raise ValueError(f"Unexpected: {provider_name}")

        mock_call.side_effect = side_effect

        result = router.get_fundamentals("AAPL")
        assert result["_provider"] == "polygon"
