"""
N.4.2 — Data Provider Resilience (Failover Chain)

Verifies:
- When a primary provider fails, the next provider in the chain is tried.
- Per-asset-class provider ordering is respected.
- Circuit breakers open after repeated failures and skip providers.
- All providers failing returns an error dict rather than raising.
"""

from __future__ import annotations

from unittest.mock import patch

from src.services.data_provider_router import (
    DataProviderCircuit,
    DataProviderRouter,
    ProviderCircuitState,
)

# ===========================================================================
# Circuit Breaker Unit Tests
# ===========================================================================


class TestCircuitBreaker:
    """Unit tests for DataProviderCircuit state machine."""

    def test_initial_state_is_closed(self):
        cb = DataProviderCircuit(name="test")
        assert cb.state == ProviderCircuitState.CLOSED

    def test_closed_allows_execution(self):
        cb = DataProviderCircuit(name="test")
        can, reason = cb.can_execute()
        assert can is True
        assert reason == ""

    def test_transitions_to_open_after_threshold(self):
        cb = DataProviderCircuit(name="test", failure_threshold=3)
        for _ in range(3):
            cb.record_failure("err")
        assert cb.state == ProviderCircuitState.OPEN

    def test_open_blocks_execution(self):
        cb = DataProviderCircuit(name="test", failure_threshold=2)
        cb.record_failure("err")
        cb.record_failure("err")
        can, reason = cb.can_execute()
        assert can is False
        assert "OPEN" in reason

    def test_half_open_after_recovery_timeout(self):
        cb = DataProviderCircuit(name="test", failure_threshold=1, reset_timeout=0)
        cb.record_failure("err")
        assert cb.state == ProviderCircuitState.OPEN
        # Recovery timeout = 0 seconds, so it should transition immediately
        can, _ = cb.can_execute()
        assert can is True
        assert cb.state == ProviderCircuitState.HALF_OPEN

    def test_half_open_success_closes_circuit(self):
        cb = DataProviderCircuit(name="test", failure_threshold=1, reset_timeout=0)
        cb.record_failure("err")
        cb.can_execute()  # Transition to half-open
        cb.record_success()
        assert cb.state == ProviderCircuitState.CLOSED

    def test_half_open_failure_reopens_circuit(self):
        cb = DataProviderCircuit(name="test", failure_threshold=1, reset_timeout=0)
        cb.record_failure("err")
        cb.can_execute()  # Transition to half-open
        cb.record_failure("err again")
        assert cb.state == ProviderCircuitState.OPEN

    def test_success_resets_failure_count(self):
        cb = DataProviderCircuit(name="test", failure_threshold=5)
        cb.record_failure("err")
        cb.record_failure("err")
        assert cb.failure_count == 2
        cb.record_success()
        assert cb.failure_count == 0


# ===========================================================================
# Provider Ordering per Asset Class
# ===========================================================================


class TestProviderOrdering:
    """Verifies per-asset-class provider chain ordering."""

    def test_equity_default_order(self):
        router = DataProviderRouter()
        order = router._get_provider_order("equity")
        assert order == ["fmp", "polygon", "tiingo", "yfinance"]

    def test_crypto_skips_fmp(self):
        """Crypto should NOT include fmp (FMP has no crypto support)."""
        router = DataProviderRouter()
        order = router._get_provider_order("crypto")
        assert "fmp" not in order
        # Should start with polygon for crypto
        assert order[0] == "polygon"

    def test_forex_order(self):
        router = DataProviderRouter()
        order = router._get_provider_order("forex")
        assert order[0] == "polygon"

    def test_unknown_asset_class_uses_default(self):
        router = DataProviderRouter()
        order = router._get_provider_order("unknown_asset_class")
        assert order == router._default_provider_order

    def test_none_asset_class_uses_default(self):
        router = DataProviderRouter()
        order = router._get_provider_order(None)
        assert order == router._default_provider_order


# ===========================================================================
# Failover Integration Tests (mocked providers)
# ===========================================================================


class TestFailoverChain:
    """Tests that failover works end-to-end with mocked providers."""

    def _make_router_with_mock_provider(self):
        """Create a router where _call_provider is mocked."""
        router = DataProviderRouter()
        return router

    def test_primary_fails_secondary_succeeds(self):
        """When the first provider raises, the second is tried."""
        router = DataProviderRouter()

        call_log = []

        def mock_call_provider(provider_name, ticker, *, asset_class=None):
            call_log.append(provider_name)
            if provider_name == "fmp":
                raise ValueError("FMP rate limited")
            return {
                "ticker": ticker,
                "current_price": 150.0,
                "company_name": "Test Corp",
            }

        with patch.object(router, "_call_provider", side_effect=mock_call_provider):
            with patch.object(router, "_log_health"):  # Suppress DB logging
                result = router.get_fundamentals("AAPL", asset_class="equity")

        # FMP should have been tried first, then polygon
        assert "fmp" in call_log
        assert result["current_price"] == 150.0
        assert result["_provider"] != "fmp"  # Should be polygon or later

    def test_all_providers_fail_returns_error(self):
        """When every provider fails, return an error dict (no exception)."""
        router = DataProviderRouter()

        def mock_call_provider(provider_name, ticker, *, asset_class=None):
            raise ValueError(f"{provider_name} is down")

        with patch.object(router, "_call_provider", side_effect=mock_call_provider):
            with patch.object(router, "_log_health"):
                result = router.get_fundamentals("AAPL", asset_class="equity")

        assert "error" in result
        assert "All data providers failed" in result["error"]

    def test_circuit_breaker_skips_open_provider(self):
        """A provider with an open circuit should be skipped entirely."""
        router = DataProviderRouter()

        # Force fmp circuit open
        circuit = router._circuits["fmp"]
        for _ in range(circuit.failure_threshold):
            circuit.record_failure("simulated failure")
        assert circuit.state == ProviderCircuitState.OPEN

        call_log = []

        def mock_call_provider(provider_name, ticker, *, asset_class=None):
            call_log.append(provider_name)
            return {
                "ticker": ticker,
                "current_price": 100.0,
                "company_name": "Corp",
            }

        with patch.object(router, "_call_provider", side_effect=mock_call_provider):
            with patch.object(router, "_log_health"):
                router.get_fundamentals("AAPL", asset_class="equity")

        # fmp should NOT appear in call_log since its circuit is open
        assert "fmp" not in call_log

    def test_crypto_failover_uses_crypto_ordering(self):
        """Crypto requests should follow the crypto-specific provider order."""
        router = DataProviderRouter()
        call_log = []

        def mock_call_provider(provider_name, ticker, *, asset_class=None):
            call_log.append(provider_name)
            if provider_name == "polygon":
                raise ValueError("Polygon crypto down")
            return {
                "ticker": ticker,
                "current_price": 50_000.0,
                "company_name": "Bitcoin",
            }

        with patch.object(router, "_call_provider", side_effect=mock_call_provider):
            with patch.object(router, "_log_health"):
                result = router.get_fundamentals("BTC-USD", asset_class="crypto")

        # Polygon should be tried first for crypto (no fmp)
        assert call_log[0] == "polygon"
        assert "fmp" not in call_log
        assert result["current_price"] == 50_000.0

    def test_empty_response_triggers_failover(self):
        """Provider returning empty/error data triggers failover."""
        router = DataProviderRouter()
        call_count = {"n": 0}

        def mock_call_provider(provider_name, ticker, *, asset_class=None):
            call_count["n"] += 1
            if call_count["n"] == 1:
                return {"error": "No data"}  # First provider: empty
            return {
                "ticker": ticker,
                "current_price": 200.0,
                "company_name": "Fallback Corp",
            }

        with patch.object(router, "_call_provider", side_effect=mock_call_provider):
            with patch.object(router, "_log_health"):
                result = router.get_fundamentals("MSFT", asset_class="equity")

        assert call_count["n"] >= 2
        assert result.get("current_price") == 200.0

    def test_price_history_failover(self):
        """get_price_history also uses failover."""
        router = DataProviderRouter()
        call_log = []

        def mock_call_price_history(provider_name, ticker, period, interval, *, asset_class=None):
            call_log.append(provider_name)
            if provider_name == "fmp":
                raise ValueError("FMP history unavailable")
            return {
                "ticker": ticker,
                "prices": [100, 101, 102],
                "dates": ["2026-01-01", "2026-01-02", "2026-01-03"],
            }

        with patch.object(router, "_call_price_history", side_effect=mock_call_price_history):
            with patch.object(router, "_log_health"):
                result = router.get_price_history("AAPL", asset_class="equity")

        assert "fmp" in call_log
        assert len(call_log) >= 2  # Fallback was used
        assert result["prices"] == [100, 101, 102]

    def test_result_includes_provider_metadata(self):
        """Successful response should contain _provider and _latency_ms."""
        router = DataProviderRouter()

        def mock_call_provider(provider_name, ticker, *, asset_class=None):
            return {
                "ticker": ticker,
                "current_price": 150.0,
                "company_name": "Test Corp",
            }

        with patch.object(router, "_call_provider", side_effect=mock_call_provider):
            with patch.object(router, "_log_health"):
                result = router.get_fundamentals("AAPL", asset_class="equity")

        assert "_provider" in result
        assert result["_provider"] == "fmp"  # First in equity ordering
        assert "_latency_ms" in result
        assert isinstance(result["_latency_ms"], int)

    def test_all_providers_fail_includes_individual_errors(self):
        """Error response should list each provider's failure reason."""
        router = DataProviderRouter()

        def mock_call_provider(provider_name, ticker, *, asset_class=None):
            raise ValueError(f"{provider_name} timed out")

        with patch.object(router, "_call_provider", side_effect=mock_call_provider):
            with patch.object(router, "_log_health"):
                result = router.get_fundamentals("AAPL", asset_class="equity")

        assert "provider_errors" in result
        errors = result["provider_errors"]
        assert len(errors) == 4  # fmp, polygon, tiingo, yfinance
        assert any("fmp" in e for e in errors)

    def test_data_without_price_or_name_triggers_failover(self):
        """Provider returning data without price/name should be treated as failure."""
        router = DataProviderRouter()
        call_log = []

        def mock_call_provider(provider_name, ticker, *, asset_class=None):
            call_log.append(provider_name)
            if provider_name == "fmp":
                return {"ticker": ticker, "some_field": 42}  # No price, no name
            return {
                "ticker": ticker,
                "current_price": 300.0,
                "company_name": "Valid Corp",
            }

        with patch.object(router, "_call_provider", side_effect=mock_call_provider):
            with patch.object(router, "_log_health"):
                result = router.get_fundamentals("AAPL", asset_class="equity")

        assert len(call_log) >= 2
        assert result["current_price"] == 300.0
        assert result["_provider"] != "fmp"

    def test_quote_failover(self):
        """get_quote also supports failover."""
        router = DataProviderRouter()
        call_log = []

        def mock_call_quote(provider_name, ticker, *, asset_class=None):
            call_log.append(provider_name)
            if provider_name == "fmp":
                raise ValueError("FMP quote unavailable")
            return {"ticker": ticker, "price": 175.50}

        with patch.object(router, "_call_quote", side_effect=mock_call_quote):
            with patch.object(router, "_log_health"):
                result = router.get_quote("AAPL", asset_class="equity")

        assert "fmp" in call_log
        assert len(call_log) >= 2
        assert result["price"] == 175.50
        assert result["_provider"] != "fmp"

    def test_quote_all_fail(self):
        """get_quote returns error dict when all providers fail."""
        router = DataProviderRouter()

        def mock_call_quote(provider_name, ticker, *, asset_class=None):
            raise ValueError(f"{provider_name} quote down")

        with patch.object(router, "_call_quote", side_effect=mock_call_quote):
            with patch.object(router, "_log_health"):
                result = router.get_quote("AAPL", asset_class="equity")

        assert "error" in result
        assert "All providers failed for quote" in result["error"]

    def test_price_history_all_fail(self):
        """get_price_history returns error when all providers fail."""
        router = DataProviderRouter()

        def mock_call_price_history(provider_name, ticker, period, interval, *, asset_class=None):
            raise ValueError(f"{provider_name} history down")

        with patch.object(router, "_call_price_history", side_effect=mock_call_price_history):
            with patch.object(router, "_log_health"):
                result = router.get_price_history("AAPL", asset_class="equity")

        assert "error" in result
        assert "All providers failed for price history" in result["error"]


# ===========================================================================
# Router status and reset
# ===========================================================================


class TestRouterStatus:
    """Tests for get_status() and reset_circuit()."""

    def test_get_status_returns_all_providers(self):
        router = DataProviderRouter()
        status = router.get_status()
        assert set(status.keys()) == {"fmp", "polygon", "tiingo", "yfinance"}
        for provider_status in status.values():
            assert provider_status["state"] == "closed"
            assert provider_status["failure_count"] == 0

    def test_get_status_reflects_failures(self):
        router = DataProviderRouter()
        router._circuits["fmp"].record_failure("test error")
        router._circuits["fmp"].record_failure("test error")
        status = router.get_status()
        assert status["fmp"]["failure_count"] == 2

    def test_get_status_reflects_open_circuit(self):
        router = DataProviderRouter()
        for _ in range(5):
            router._circuits["polygon"].record_failure("err")
        status = router.get_status()
        assert status["polygon"]["state"] == "open"

    def test_reset_circuit(self):
        router = DataProviderRouter()
        cb = router._circuits["fmp"]
        for _ in range(5):
            cb.record_failure("err")
        assert cb.state == ProviderCircuitState.OPEN

        router.reset_circuit("fmp")
        assert cb.state == ProviderCircuitState.CLOSED
        assert cb.failure_count == 0

    def test_reset_nonexistent_circuit(self):
        """Resetting an unknown provider should not raise."""
        router = DataProviderRouter()
        router.reset_circuit("nonexistent")  # Should not raise


# ===========================================================================
# Bulk fundamentals
# ===========================================================================


class TestBulkFundamentals:
    """Tests for get_bulk_fundamentals()."""

    def test_bulk_returns_results_for_all_tickers(self):
        router = DataProviderRouter()

        def mock_call_provider(provider_name, ticker, *, asset_class=None):
            return {
                "ticker": ticker,
                "current_price": 100.0,
                "company_name": f"{ticker} Corp",
            }

        with patch.object(router, "_call_provider", side_effect=mock_call_provider):
            with patch.object(router, "_log_health"):
                results = router.get_bulk_fundamentals(
                    ["AAPL", "MSFT", "GOOGL"], asset_class="equity"
                )

        assert set(results.keys()) == {"AAPL", "MSFT", "GOOGL"}
        for ticker, data in results.items():
            assert data["ticker"] == ticker
            assert data["current_price"] == 100.0

    def test_bulk_handles_individual_failures(self):
        """If one ticker fails, others should still succeed."""
        router = DataProviderRouter()

        def mock_call_provider(provider_name, ticker, *, asset_class=None):
            if ticker == "BAD":
                raise ValueError("All providers fail for BAD")
            return {
                "ticker": ticker,
                "current_price": 100.0,
                "company_name": f"{ticker} Corp",
            }

        with patch.object(router, "_call_provider", side_effect=mock_call_provider):
            with patch.object(router, "_log_health"):
                results = router.get_bulk_fundamentals(
                    ["AAPL", "BAD", "MSFT"], asset_class="equity"
                )

        assert "AAPL" in results
        assert results["AAPL"]["current_price"] == 100.0
        assert "BAD" in results
        assert "error" in results["BAD"]
        assert "MSFT" in results
