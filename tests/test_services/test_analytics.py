"""
Tests for AnalyticsService – Phase 3 §9.
Technical indicators & support/resistance calculations.
"""

import os
import sys

import numpy as np
import pytest

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "..", ".."))

from src.services.analytics_service import (
    _fractal,
    _pivot_cluster,
    _volume_profile,
    atr,
    bollinger_bands,
    cci,
    ema,
    ichimoku,
    macd,
    mfi,
    obv,
    roc,
    rsi,
    sma,
    stochastic,
    vwap,
    williams_r,
)

# ---------------------------------------------------------------------------
# Helpers – all indicator funcs expect list[dict] with OHLCV keys
# ---------------------------------------------------------------------------


def make_bars(n=100, base=150.0, seed=42) -> list[dict]:
    """Generate synthetic OHLCV bar dicts."""
    rng = np.random.default_rng(seed)
    closes = base + np.cumsum(rng.standard_normal(n) * 2)
    bars = []
    for i, c in enumerate(closes):
        bars.append(
            {
                "date": f"2024-01-{(i % 28) + 1:02d}",
                "open": round(float(c * 0.998), 4),
                "high": round(float(c * 1.01), 4),
                "low": round(float(c * 0.99), 4),
                "close": round(float(c), 4),
                "volume": int(rng.integers(1_000_000, 10_000_000)),
            }
        )
    return bars


def make_simple_bars(prices: list[float]) -> list[dict]:
    """Create bars from a simple list of closing prices."""
    return [
        {
            "date": f"d{i}",
            "open": p * 0.998,
            "high": p * 1.01,
            "low": p * 0.99,
            "close": p,
            "volume": 5_000_000,
        }
        for i, p in enumerate(prices)
    ]


# ---------------------------------------------------------------------------
# SMA / EMA
# ---------------------------------------------------------------------------


class TestSMA:
    def test_basic_sma(self):
        bars = make_simple_bars([1, 2, 3, 4, 5])
        result = sma(bars, 3)
        assert len(result) == 5
        assert result[0] is None
        assert result[1] is None
        assert result[2] == pytest.approx(2.0, abs=0.01)
        assert result[4] == pytest.approx(4.0, abs=0.01)

    def test_sma_period_larger_than_data(self):
        bars = make_simple_bars([10.0, 20.0])
        result = sma(bars, 5)
        # When period > data length, all values should be None
        assert all(v is None for v in result)

    def test_sma_constant_array(self):
        bars = make_simple_bars([100.0] * 20)
        result = sma(bars, 5)
        assert result[-1] == pytest.approx(100.0, abs=0.01)


class TestEMA:
    def test_ema_length(self):
        bars = make_bars(50)
        result = ema(bars, 10)
        assert len(result) == 50

    def test_ema_follows_trend(self):
        bars = make_simple_bars(list(range(1, 21)))
        result = ema(bars, 5)
        valid = [x for x in result if x is not None]
        assert len(valid) > 0
        for i in range(1, len(valid)):
            assert valid[i] >= valid[i - 1]


# ---------------------------------------------------------------------------
# RSI
# ---------------------------------------------------------------------------


class TestRSI:
    def test_rsi_range(self):
        bars = make_bars(100)
        result = rsi(bars, 14)
        valid = [v for v in result if v is not None]
        for v in valid:
            assert 0 <= v <= 100

    def test_rsi_uptrend_high(self):
        bars = make_simple_bars(list(range(100, 200)))
        result = rsi(bars, 14)
        valid = [v for v in result if v is not None]
        assert valid[-1] > 50

    def test_rsi_downtrend_low(self):
        bars = make_simple_bars(list(range(200, 100, -1)))
        result = rsi(bars, 14)
        valid = [v for v in result if v is not None]
        assert valid[-1] < 50


# ---------------------------------------------------------------------------
# MACD
# ---------------------------------------------------------------------------


class TestMACD:
    def test_macd_output_structure(self):
        bars = make_bars(100)
        result = macd(bars)
        assert "macd" in result
        assert "signal" in result
        assert "histogram" in result
        assert len(result["macd"]) == 100

    def test_macd_histogram_is_diff(self):
        bars = make_bars(100)
        result = macd(bars)
        m = result["macd"]
        s = result["signal"]
        h = result["histogram"]
        if m[-1] is not None and s[-1] is not None and h[-1] is not None:
            assert h[-1] == pytest.approx(m[-1] - s[-1], abs=0.01)


# ---------------------------------------------------------------------------
# Bollinger Bands
# ---------------------------------------------------------------------------


class TestBollinger:
    def test_bollinger_structure(self):
        bars = make_bars(50)
        result = bollinger_bands(bars, 20, 2)
        assert "upper" in result
        assert "middle" in result
        assert "lower" in result

    def test_upper_above_lower(self):
        bars = make_bars(50)
        result = bollinger_bands(bars, 20, 2)
        for i in range(len(result["upper"])):
            u = result["upper"][i]
            lo = result["lower"][i]
            if u is not None and lo is not None:
                assert u >= lo


# ---------------------------------------------------------------------------
# Stochastic
# ---------------------------------------------------------------------------


class TestStochastic:
    def test_stochastic_range(self):
        bars = make_bars(100)
        result = stochastic(bars, 14, 3)
        for v in result.get("k", []):
            if v is not None and not np.isnan(v):
                assert 0 <= v <= 100


# ---------------------------------------------------------------------------
# ATR
# ---------------------------------------------------------------------------


class TestATR:
    def test_atr_positive(self):
        bars = make_bars(50)
        result = atr(bars, 14)
        valid = [v for v in result if v is not None]
        for v in valid:
            assert v >= 0


# ---------------------------------------------------------------------------
# OBV
# ---------------------------------------------------------------------------


class TestOBV:
    def test_obv_length(self):
        bars = make_bars(50)
        result = obv(bars)
        assert len(result) == 50


# ---------------------------------------------------------------------------
# CCI
# ---------------------------------------------------------------------------


class TestCCI:
    def test_cci_length(self):
        bars = make_bars(50)
        result = cci(bars, 20)
        assert len(result) == 50


# ---------------------------------------------------------------------------
# Williams %R
# ---------------------------------------------------------------------------


class TestWilliamsR:
    def test_williams_range(self):
        bars = make_bars(50)
        result = williams_r(bars, 14)
        valid = [v for v in result if v is not None]
        for v in valid:
            assert -100 <= v <= 0


# ---------------------------------------------------------------------------
# ROC
# ---------------------------------------------------------------------------


class TestROC:
    def test_roc_length(self):
        bars = make_bars(50)
        result = roc(bars, 10)
        assert len(result) == 50


# ---------------------------------------------------------------------------
# MFI
# ---------------------------------------------------------------------------


class TestMFI:
    def test_mfi_range(self):
        bars = make_bars(50)
        result = mfi(bars, 14)
        valid = [v for v in result if v is not None]
        for v in valid:
            assert 0 <= v <= 100


# ---------------------------------------------------------------------------
# VWAP
# ---------------------------------------------------------------------------


class TestVWAP:
    def test_vwap_positive(self):
        bars = make_bars(50)
        result = vwap(bars)
        valid = [v for v in result if v is not None]
        for v in valid:
            assert v > 0


# ---------------------------------------------------------------------------
# Support & Resistance (internal functions – no async, no network)
# ---------------------------------------------------------------------------


def _make_arrays(n=200, seed=42):
    rng = np.random.default_rng(seed)
    closes = 150 + np.cumsum(rng.standard_normal(n) * 2)
    highs = closes * 1.01
    lows = closes * 0.99
    volumes = rng.integers(1_000_000, 10_000_000, n).astype(float)
    current = float(closes[-1])
    return highs, lows, closes, volumes, current


class TestSupportResistance:
    def test_pivot_cluster_output(self):
        hi, lo, c, v, cur = _make_arrays()
        result = _pivot_cluster(hi, lo, c, cur)
        assert "resistance_levels" in result
        assert "support_levels" in result
        assert "current_position" in result

    def test_volume_profile_output(self):
        hi, lo, c, v, cur = _make_arrays()
        result = _volume_profile(c, v, cur)
        assert "resistance_levels" in result
        assert "support_levels" in result

    def test_fractal_output(self):
        hi, lo, c, v, cur = _make_arrays()
        result = _fractal(hi, lo, cur)
        assert "resistance_levels" in result
        assert "support_levels" in result

    def test_resistance_are_dicts(self):
        hi, lo, c, v, cur = _make_arrays()
        result = _pivot_cluster(hi, lo, c, cur)
        for level in result["resistance_levels"]:
            assert "label" in level
            assert "price" in level
            assert level["price"] > 0


# ---------------------------------------------------------------------------
# Ichimoku Cloud  (Phase K)
# ---------------------------------------------------------------------------


class TestIchimoku:
    def test_returns_five_components(self):
        bars = make_bars(100)
        result = ichimoku(bars)
        assert "tenkan_sen" in result
        assert "kijun_sen" in result
        assert "senkou_span_a" in result
        assert "senkou_span_b" in result
        assert "chikou_span" in result

    def test_output_lengths_match_bars(self):
        bars = make_bars(100)
        result = ichimoku(bars)
        for key in ["tenkan_sen", "kijun_sen", "senkou_span_a", "senkou_span_b", "chikou_span"]:
            assert len(result[key]) == len(bars), f"{key} length mismatch"

    def test_tenkan_sen_starts_after_period(self):
        bars = make_bars(60)
        result = ichimoku(bars, tenkan=9)
        # First 8 values should be None
        assert all(v is None for v in result["tenkan_sen"][:8])
        # 9th value should be a number
        assert result["tenkan_sen"][8] is not None

    def test_kijun_sen_starts_after_period(self):
        bars = make_bars(60)
        result = ichimoku(bars, kijun=26)
        assert all(v is None for v in result["kijun_sen"][:25])
        assert result["kijun_sen"][25] is not None

    def test_custom_params(self):
        bars = make_bars(100)
        result = ichimoku(bars, tenkan=7, kijun=22, senkou_b=44)
        # Tenkan with period 7 should start at index 6
        assert all(v is None for v in result["tenkan_sen"][:6])
        assert result["tenkan_sen"][6] is not None

    def test_midpoint_values_are_reasonable(self):
        """Tenkan / Kijun values should be between high and low of the lookback window."""
        bars = make_bars(60)
        result = ichimoku(bars)
        for i in range(9, len(bars)):
            val = result["tenkan_sen"][i]
            if val is not None:
                window = bars[i - 8 : i + 1]
                hi = max(b["high"] for b in window)
                lo = min(b["low"] for b in window)
                assert lo <= val <= hi, f"tenkan_sen[{i}]={val} outside [{lo}, {hi}]"

    def test_chikou_span(self):
        """Chikou span = close shifted back by kijun periods."""
        bars = make_bars(60)
        result = ichimoku(bars, kijun=26)
        chikou = result["chikou_span"]
        # chikou[0] should be close[26] (shifted back)
        assert chikou[0] == pytest.approx(bars[26]["close"], abs=0.01)
        # Last kijun values should be None (no future data)
        assert all(v is None for v in chikou[-26:])
