"""Tests for src.core.data_validation — financial data validation guards."""

from __future__ import annotations

import pytest

from src.core.data_validation import (
    _coerce_float,
    _is_finite,
    validate_market_data,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


class TestIsFinite:
    def test_normal_float(self):
        assert _is_finite(42.0) is True

    def test_int(self):
        assert _is_finite(7) is True

    def test_nan(self):
        assert _is_finite(float("nan")) is False

    def test_inf(self):
        assert _is_finite(float("inf")) is False

    def test_none(self):
        assert _is_finite(None) is False

    def test_string_number(self):
        assert _is_finite("3.14") is True

    def test_non_numeric_string(self):
        assert _is_finite("abc") is False


class TestCoerceFloat:
    def test_normal(self):
        assert _coerce_float(42) == 42.0

    def test_nan_returns_none(self):
        assert _coerce_float(float("nan")) is None

    def test_inf_returns_none(self):
        assert _coerce_float(float("inf")) is None

    def test_none_returns_none(self):
        assert _coerce_float(None) is None

    def test_string_number(self):
        assert _coerce_float("3.14") == pytest.approx(3.14)


# ---------------------------------------------------------------------------
# TTL jitter (imported from cache module but tested here for convenience)
# ---------------------------------------------------------------------------


class TestJitteredTTL:
    """Imported via data_validation re-export for testing convenience."""

    def test_zero_ttl(self):
        from src.core.cache import _jittered_ttl

        assert _jittered_ttl(0) == 0

    def test_jitter_range(self):
        from src.core.cache import _jittered_ttl

        results = {_jittered_ttl(100, 0.1) for _ in range(200)}
        # Should span at least a few distinct values
        assert len(results) > 1
        assert all(90 <= r <= 110 for r in results)

    def test_no_jitter(self):
        from src.core.cache import _jittered_ttl

        assert _jittered_ttl(300, 0.0) == 300


# ---------------------------------------------------------------------------
# Singleflight
# ---------------------------------------------------------------------------


class TestSingleflight:
    def test_deduplicates_concurrent_calls(self):
        import threading

        from src.core.cache import Singleflight

        sf = Singleflight()
        call_count = 0
        results = []

        def factory():
            nonlocal call_count
            call_count += 1
            import time

            time.sleep(0.05)  # simulate work
            return 42

        def worker():
            results.append(sf.do("key1", factory))

        threads = [threading.Thread(target=worker) for _ in range(5)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # Factory should have been called only once (or twice if threads just
        # missed each other, but never 5 times)
        assert call_count <= 2
        # All should get a result (42 or None for very late followers)
        assert any(r == 42 for r in results)


# ---------------------------------------------------------------------------
# Main validator
# ---------------------------------------------------------------------------


class TestValidateMarketData:
    def test_clean_data_passes(self):
        data = {
            "ticker": "AAPL",
            "current_price": 185.50,
            "market_cap": 2.8e12,
            "pe_ratio": 28.5,
            "dividend_yield": 0.005,
            "roe": 0.45,
            "volume": 50_000_000,
        }
        result = validate_market_data(data)
        assert result.is_valid
        assert len(result.errors) == 0
        assert result.cleaned["current_price"] == 185.50

    def test_nan_price_rejected(self):
        data = {"ticker": "BAD", "current_price": float("nan")}
        result = validate_market_data(data)
        assert not result.is_valid
        assert result.cleaned["current_price"] is None
        assert any("Non-finite" in e or "NaN" in e for e in result.errors)

    def test_inf_price_rejected(self):
        data = {"ticker": "BAD", "current_price": float("inf")}
        result = validate_market_data(data)
        assert not result.is_valid
        assert result.cleaned["current_price"] is None

    def test_negative_price_rejected(self):
        data = {"ticker": "BAD", "current_price": -5.0}
        result = validate_market_data(data)
        assert not result.is_valid
        assert result.cleaned["current_price"] is None
        assert any("Negative price" in e for e in result.errors)

    def test_daily_move_flagged(self):
        data = {"ticker": "MOVE", "current_price": 200.0}
        result = validate_market_data(data, previous_close=50.0)
        assert any("Daily move" in e for e in result.errors)
        assert result.cleaned.get("_daily_move_flagged") is True

    def test_daily_move_within_threshold(self):
        data = {"ticker": "OK", "current_price": 105.0}
        result = validate_market_data(data, previous_close=100.0)
        assert "_daily_move_flagged" not in result.cleaned

    def test_negative_volume_rejected(self):
        data = {"ticker": "X", "volume": -1000}
        result = validate_market_data(data)
        assert result.cleaned["volume"] is None
        assert any("Negative volume" in e for e in result.errors)

    def test_negative_market_cap_rejected(self):
        data = {"ticker": "X", "market_cap": -1e9}
        result = validate_market_data(data)
        assert result.cleaned["market_cap"] is None

    def test_extreme_pe_rejected(self):
        data = {"ticker": "X", "pe_ratio": 50_000.0}
        result = validate_market_data(data)
        assert result.cleaned["pe_ratio"] is None
        assert any("unreasonably high" in e for e in result.errors)

    def test_negative_pe_warned_not_rejected(self):
        """Negative P/E is valid for loss-making companies."""
        data = {"ticker": "LOSS", "pe_ratio": -15.0}
        result = validate_market_data(data)
        assert result.cleaned["pe_ratio"] == -15.0  # kept
        assert any("Negative pe_ratio" in w for w in result.warnings)

    def test_negative_dividend_yield_rejected(self):
        data = {"ticker": "X", "dividend_yield": -0.02}
        result = validate_market_data(data)
        assert result.cleaned["dividend_yield"] is None

    def test_extreme_dividend_yield_warned(self):
        data = {"ticker": "X", "dividend_yield": 1.5}
        result = validate_market_data(data)
        assert result.cleaned["dividend_yield"] == 1.5  # kept
        assert len(result.warnings) > 0

    def test_nan_in_arbitrary_field_caught(self):
        data = {"ticker": "X", "beta": float("nan")}
        result = validate_market_data(data)
        assert result.cleaned["beta"] is None

    def test_none_values_pass_through(self):
        """None is acceptable — means data not available."""
        data = {"ticker": "X", "roe": None, "pe_ratio": None}
        result = validate_market_data(data)
        assert result.is_valid

    def test_all_clean_fields_preserved(self):
        data = {
            "ticker": "MSFT",
            "current_price": 420.0,
            "pe_ratio": 35.0,
            "roe": 0.38,
            "gross_margin": 0.69,
            "dividend_yield": 0.007,
            "market_cap": 3.1e12,
            "volume": 25_000_000,
            "source": "fmp",
        }
        result = validate_market_data(data)
        assert result.is_valid
        assert result.cleaned["source"] == "fmp"
        assert result.cleaned["current_price"] == 420.0

    def test_string_in_numeric_field(self):
        data = {"ticker": "X", "current_price": "not_a_number"}
        result = validate_market_data(data)
        assert result.cleaned["current_price"] is None
        assert not result.is_valid
