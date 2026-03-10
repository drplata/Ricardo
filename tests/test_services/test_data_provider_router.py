"""Tests for src/services/data_provider_router – DataProviderRouter (19% → ~70%)."""

from __future__ import annotations

import time
from unittest.mock import MagicMock, patch

import pytest

from src.services.data_provider_router import (
    DataProviderCircuit,
    DataProviderRouter,
    ProviderCircuitState,
)

# ── Circuit Breaker ─────────────────────────────────────────────────────────


class TestDataProviderCircuit:
    def test_initial_state_closed(self):
        c = DataProviderCircuit(name="fmp")
        assert c.state == ProviderCircuitState.CLOSED

    def test_can_execute_when_closed(self):
        c = DataProviderCircuit(name="fmp")
        ok, reason = c.can_execute()
        assert ok is True
        assert reason == ""

    def test_opens_after_threshold(self):
        c = DataProviderCircuit(name="fmp", failure_threshold=3)
        for _ in range(3):
            c.record_failure("err")
        assert c.state == ProviderCircuitState.OPEN

    def test_cannot_execute_when_open(self):
        c = DataProviderCircuit(name="fmp", failure_threshold=1)
        c.record_failure("err")
        ok, reason = c.can_execute()
        assert ok is False
        assert "OPEN" in reason

    def test_transitions_to_half_open(self):
        c = DataProviderCircuit(name="fmp", failure_threshold=1, reset_timeout=0)
        c.record_failure("err")
        assert c.state == ProviderCircuitState.OPEN

        # With reset_timeout=0, should transition immediately
        ok, _reason = c.can_execute()
        assert ok is True
        assert c.state == ProviderCircuitState.HALF_OPEN

    def test_half_open_limits_calls(self):
        c = DataProviderCircuit(
            name="fmp", failure_threshold=1, reset_timeout=0, half_open_max_calls=1
        )
        c.record_failure("err")
        c.can_execute()  # OPEN → HALF_OPEN transition (does NOT increment half_open_calls)
        assert c.state == ProviderCircuitState.HALF_OPEN

        ok2, _ = c.can_execute()  # half_open_calls 0 < 1 → allowed, increments to 1
        assert ok2 is True

        ok3, _ = c.can_execute()  # half_open_calls 1 < 1 → False
        assert ok3 is False

    def test_success_resets_to_closed(self):
        c = DataProviderCircuit(name="fmp", failure_threshold=1, reset_timeout=0)
        c.record_failure("err")
        c.can_execute()  # → HALF_OPEN
        c.record_success()
        assert c.state == ProviderCircuitState.CLOSED
        assert c.failure_count == 0

    def test_half_open_failure_reopens(self):
        c = DataProviderCircuit(name="fmp", failure_threshold=1, reset_timeout=0)
        c.record_failure("err")
        c.can_execute()  # → HALF_OPEN
        c.record_failure("err again")
        assert c.state == ProviderCircuitState.OPEN


# ── DataProviderRouter Init ─────────────────────────────────────────────────


class TestRouterInit:
    def test_has_four_circuits(self):
        r = DataProviderRouter()
        assert set(r._circuits.keys()) == {"fmp", "yfinance", "polygon", "tiingo"}

    def test_provider_order(self):
        r = DataProviderRouter()
        assert r._get_provider_order() == ["fmp", "polygon", "tiingo", "yfinance"]


# ── get_fundamentals ────────────────────────────────────────────────────────


class TestGetFundamentals:
    def test_success_first_provider(self):
        r = DataProviderRouter()
        with patch.object(
            r,
            "_call_provider",
            return_value={"current_price": 175.0, "company_name": "Apple Inc."},
        ):
            result = r.get_fundamentals("AAPL")

        assert result["current_price"] == 175.0
        assert result["_provider"] == "fmp"

    def test_failover_to_next_provider(self):
        r = DataProviderRouter()

        call_count = 0

        def mock_call(name, ticker, **kwargs):
            nonlocal call_count
            call_count += 1
            if name == "fmp":
                raise ValueError("FMP down")
            return {"current_price": 175.0, "company_name": "Apple"}

        with patch.object(r, "_call_provider", side_effect=mock_call):
            with patch.object(r, "_log_health"):
                result = r.get_fundamentals("AAPL")

        assert result["_provider"] == "polygon"
        assert call_count == 2

    def test_all_providers_fail(self):
        r = DataProviderRouter()

        with patch.object(r, "_call_provider", side_effect=ValueError("All down")):
            with patch.object(r, "_log_health"):
                result = r.get_fundamentals("AAPL")

        assert result["error"] == "All data providers failed"
        assert len(result["provider_errors"]) == 4

    def test_skips_open_circuit(self):
        r = DataProviderRouter()
        # Open the FMP circuit
        r._circuits["fmp"].state = ProviderCircuitState.OPEN
        r._circuits["fmp"].last_failure_time = time.time()
        r._circuits["fmp"].failure_count = 10

        with patch.object(
            r,
            "_call_provider",
            return_value={"current_price": 175.0, "company_name": "Apple"},
        ) as mock_call:
            with patch.object(r, "_log_health"):
                r.get_fundamentals("AAPL")

        # Should skip fmp
        assert mock_call.call_count == 1
        assert mock_call.call_args[0][:2] == ("polygon", "AAPL")

    def test_rejects_empty_response(self):
        r = DataProviderRouter()

        with patch.object(r, "_call_provider", return_value={}):
            with patch.object(r, "_log_health"):
                result = r.get_fundamentals("AAPL")

        assert "error" in result

    def test_rejects_response_without_price_or_name(self):
        r = DataProviderRouter()

        with patch.object(r, "_call_provider", return_value={"ticker": "AAPL", "source": "fmp"}):
            with patch.object(r, "_log_health"):
                result = r.get_fundamentals("AAPL")

        assert "error" in result


# ── get_bulk_fundamentals ───────────────────────────────────────────────────


class TestGetBulkFundamentals:
    def test_fetches_multiple_tickers(self):
        r = DataProviderRouter()

        with patch.object(
            r,
            "get_fundamentals",
            side_effect=lambda t: {"ticker": t, "current_price": 100.0, "company_name": t},
        ):
            results = r.get_bulk_fundamentals(["AAPL", "MSFT"])

        assert "AAPL" in results
        assert "MSFT" in results

    def test_handles_individual_failures(self):
        r = DataProviderRouter()

        def mock_get(ticker, asset_class=None):
            if ticker == "FAIL":
                raise RuntimeError("bad ticker")
            return {"ticker": ticker, "current_price": 100.0, "company_name": ticker}

        with patch.object(r, "get_fundamentals", side_effect=mock_get):
            results = r.get_bulk_fundamentals(["AAPL", "FAIL"])

        assert results["AAPL"]["current_price"] == 100.0
        assert "error" in results["FAIL"]


# ── _call_provider ──────────────────────────────────────────────────────────


class TestCallProvider:
    def test_unknown_provider_raises(self):
        r = DataProviderRouter()
        with pytest.raises(ValueError, match="Unknown provider"):
            r._call_provider("badprovider", "AAPL")

    @patch("src.services.data_providers.get_data_provider")
    def test_fmp_no_api_key(self, mock_get):
        r = DataProviderRouter()
        with patch("src.services.data_providers.FMP_API_KEY", ""):
            with pytest.raises(ValueError, match="FMP_API_KEY"):
                r._call_provider("fmp", "AAPL")

    @patch("src.services.polygon_client.get_polygon_client")
    def test_polygon_not_available(self, mock_get):
        mock_client = MagicMock()
        mock_client.is_available = False
        mock_get.return_value = mock_client
        r = DataProviderRouter()
        with pytest.raises(ValueError, match="POLYGON_API_KEY"):
            r._call_provider("polygon", "AAPL")

    @patch("src.services.tiingo_client.get_tiingo_client")
    def test_tiingo_not_available(self, mock_get):
        mock_client = MagicMock()
        mock_client.is_available = False
        mock_get.return_value = mock_client
        r = DataProviderRouter()
        with pytest.raises(ValueError, match="TIINGO_API_TOKEN"):
            r._call_provider("tiingo", "AAPL")


# ── get_status ──────────────────────────────────────────────────────────────


class TestGetStatus:
    def test_returns_all_circuits(self):
        r = DataProviderRouter()
        status = r.get_status()
        assert len(status) == 4
        for name, info in status.items():
            assert info["state"] == "closed"
            assert info["failure_count"] == 0


# ── reset_circuit ───────────────────────────────────────────────────────────


class TestResetCircuit:
    def test_resets_to_closed(self):
        r = DataProviderRouter()
        r._circuits["fmp"].state = ProviderCircuitState.OPEN
        r._circuits["fmp"].failure_count = 10

        r.reset_circuit("fmp")

        assert r._circuits["fmp"].state == ProviderCircuitState.CLOSED
        assert r._circuits["fmp"].failure_count == 0

    def test_nonexistent_provider_no_error(self):
        r = DataProviderRouter()
        r.reset_circuit("nonexistent")  # Should not raise


# ── Singleton ───────────────────────────────────────────────────────────────


class TestSingleton:
    def test_get_data_router(self):
        import src.services.data_provider_router as mod

        mod._router = None
        router = mod.get_data_router()
        assert isinstance(router, DataProviderRouter)
        assert mod.get_data_router() is router
        mod._router = None
