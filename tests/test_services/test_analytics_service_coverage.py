"""
Tests for src/services/analytics_service.py — Batch 4c

Covers: OHLCV fetching, 14 indicator functions, support/resistance,
entry/exit zones, and helper utilities.
"""

import numpy as np
import pytest

from src.services.analytics_service import (
    _build_zones,
    _cluster_levels,
    _compute_atr_from_bars,
    _determine_position,
    _empty_zones,
    _fibonacci_extensions,
    _fibonacci_levels,
    _fractal,
    _pivot_cluster,
    _resample_bars,
    _rsi_from_bars,
    _volume_profile,
    atr,
    bollinger_bands,
    cci,
    compute_indicator,
    ema,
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
# Helper: generate synthetic OHLCV bars
# ---------------------------------------------------------------------------


def _make_bars(n: int = 100, base: float = 100.0, volatility: float = 2.0) -> list[dict]:
    """Create n synthetic daily OHLCV bars with a slight uptrend."""
    np.random.seed(42)
    bars = []
    price = base
    for i in range(n):
        change = np.random.normal(0.1, volatility)
        o = price
        c = price + change
        h = max(o, c) + abs(np.random.normal(0, 1))
        lo = min(o, c) - abs(np.random.normal(0, 1))
        vol = int(np.random.uniform(1_000_000, 5_000_000))
        bars.append(
            {
                "date": f"2024-01-{(i % 28) + 1:02d}",
                "open": round(o, 2),
                "high": round(h, 2),
                "low": round(lo, 2),
                "close": round(c, 2),
                "volume": vol,
            }
        )
        price = c
    return bars


# ===========================================================================
# _resample_bars
# ===========================================================================


class TestResampleBars:
    def test_empty(self):
        assert _resample_bars([], "weekly") == []

    def test_weekly(self):
        bars = _make_bars(30)
        result = _resample_bars(bars, "weekly")
        assert len(result) > 0
        assert len(result) < len(bars)
        assert "open" in result[0]

    def test_monthly(self):
        bars = _make_bars(60)
        result = _resample_bars(bars, "monthly")
        assert len(result) > 0
        assert len(result) <= 12


# ===========================================================================
# fetch_ohlcv (async)
# ===========================================================================


class TestFetchOhlcv:
    @pytest.mark.asyncio
    async def test_no_api_key(self, monkeypatch):
        monkeypatch.setattr("src.services.analytics_service.FMP_API_KEY", "")
        from src.services.analytics_service import fetch_ohlcv

        result = await fetch_ohlcv("AAPL")
        assert result == []

    @pytest.mark.asyncio
    async def test_success_daily(self, monkeypatch):
        monkeypatch.setattr("src.services.analytics_service.FMP_API_KEY", "test_key")
        bars = _make_bars(10)

        class FakeResp:
            status_code = 200

            def json(self):
                return list(reversed(bars))  # FMP returns newest first

            def raise_for_status(self):
                pass

        class FakeClient:
            async def get(self, url, params=None, **kwargs):
                return FakeResp()

        monkeypatch.setattr("src.core.http_client.get_http_client", lambda: FakeClient())
        from src.services.analytics_service import fetch_ohlcv

        result = await fetch_ohlcv("AAPL", timeframe="1D", limit=50)
        assert len(result) == 10

    @pytest.mark.asyncio
    async def test_402_returns_empty(self, monkeypatch):
        monkeypatch.setattr("src.services.analytics_service.FMP_API_KEY", "test_key")

        class FakeResp:
            status_code = 402

            def raise_for_status(self):
                pass

        class FakeClient:
            async def get(self, url, params=None, **kwargs):
                return FakeResp()

        monkeypatch.setattr("src.core.http_client.get_http_client", lambda: FakeClient())
        from src.services.analytics_service import fetch_ohlcv

        result = await fetch_ohlcv("AAPL")
        assert result == []

    @pytest.mark.asyncio
    async def test_429_returns_empty(self, monkeypatch):
        monkeypatch.setattr("src.services.analytics_service.FMP_API_KEY", "test_key")

        class FakeResp:
            status_code = 429

            def raise_for_status(self):
                pass

        class FakeClient:
            async def get(self, url, params=None, **kwargs):
                return FakeResp()

        monkeypatch.setattr("src.core.http_client.get_http_client", lambda: FakeClient())
        from src.services.analytics_service import fetch_ohlcv

        result = await fetch_ohlcv("AAPL")
        assert result == []

    @pytest.mark.asyncio
    async def test_404_returns_empty(self, monkeypatch):
        monkeypatch.setattr("src.services.analytics_service.FMP_API_KEY", "test_key")

        class FakeResp:
            status_code = 404

            def raise_for_status(self):
                pass

        class FakeClient:
            async def get(self, url, params=None, **kwargs):
                return FakeResp()

        monkeypatch.setattr("src.core.http_client.get_http_client", lambda: FakeClient())
        from src.services.analytics_service import fetch_ohlcv

        result = await fetch_ohlcv("AAPL")
        assert result == []

    @pytest.mark.asyncio
    async def test_dict_with_historical_key(self, monkeypatch):
        monkeypatch.setattr("src.services.analytics_service.FMP_API_KEY", "test_key")
        bars = _make_bars(5)

        class FakeResp:
            status_code = 200

            def json(self):
                return {"historical": list(reversed(bars))}

            def raise_for_status(self):
                pass

        class FakeClient:
            async def get(self, url, params=None, **kwargs):
                return FakeResp()

        monkeypatch.setattr("src.core.http_client.get_http_client", lambda: FakeClient())
        from src.services.analytics_service import fetch_ohlcv

        result = await fetch_ohlcv("AAPL", timeframe="1D", limit=50)
        assert len(result) == 5

    @pytest.mark.asyncio
    async def test_intraday_timeframe(self, monkeypatch):
        monkeypatch.setattr("src.services.analytics_service.FMP_API_KEY", "test_key")

        class FakeResp:
            status_code = 200

            def json(self):
                return []

            def raise_for_status(self):
                pass

        class FakeClient:
            async def get(self, url, params=None, **kwargs):
                assert "1min" in url  # intraday URL path
                return FakeResp()

        monkeypatch.setattr("src.core.http_client.get_http_client", lambda: FakeClient())
        from src.services.analytics_service import fetch_ohlcv

        await fetch_ohlcv("AAPL", timeframe="1min")

    @pytest.mark.asyncio
    async def test_weekly_resample(self, monkeypatch):
        monkeypatch.setattr("src.services.analytics_service.FMP_API_KEY", "test_key")
        bars = _make_bars(30)

        class FakeResp:
            status_code = 200

            def json(self):
                return list(reversed(bars))

            def raise_for_status(self):
                pass

        class FakeClient:
            async def get(self, url, params=None, **kwargs):
                return FakeResp()

        monkeypatch.setattr("src.core.http_client.get_http_client", lambda: FakeClient())
        from src.services.analytics_service import fetch_ohlcv

        result = await fetch_ohlcv("AAPL", timeframe="1W", limit=50)
        assert len(result) <= 50


# ===========================================================================
# Indicator functions (pure computation)
# ===========================================================================


class TestSMA:
    def test_basic(self):
        bars = _make_bars(30)
        result = sma(bars, 20)
        assert len(result) == 30
        assert result[0] is None  # not enough data
        assert result[19] is not None
        assert isinstance(result[19], float)

    def test_short_period(self):
        bars = _make_bars(5)
        result = sma(bars, 3)
        assert result[2] is not None


class TestEMA:
    def test_basic(self):
        bars = _make_bars(30)
        result = ema(bars, 12)
        assert len(result) == 30
        assert result[11] is not None

    def test_values_float(self):
        bars = _make_bars(20)
        result = ema(bars, 5)
        for v in result:
            if v is not None:
                assert isinstance(v, float)


class TestBollingerBands:
    def test_basic(self):
        bars = _make_bars(30)
        result = bollinger_bands(bars, 20)
        assert "upper" in result
        assert "middle" in result
        assert "lower" in result
        assert len(result["upper"]) == 30

    def test_upper_above_lower(self):
        bars = _make_bars(30)
        result = bollinger_bands(bars, 20)
        for u, low in zip(result["upper"], result["lower"]):
            if u is not None and low is not None:
                assert u >= low


class TestRSI:
    def test_basic(self):
        bars = _make_bars(30)
        result = rsi(bars, 14)
        assert len(result) == 30
        for v in result:
            if v is not None:
                assert 0 <= v <= 100

    def test_all_gains(self):
        """RSI should be near 100 for steadily increasing prices."""
        bars = [
            {
                "date": f"2024-01-{i + 1:02d}",
                "open": i * 10,
                "high": i * 10 + 5,
                "low": i * 10 - 1,
                "close": (i + 1) * 10,
                "volume": 1000,
            }
            for i in range(20)
        ]
        result = rsi(bars, 14)
        last = result[-1]
        assert last is not None
        assert last > 80


class TestMACD:
    def test_basic(self):
        bars = _make_bars(50)
        result = macd(bars)
        assert "macd" in result
        assert "signal" in result
        assert "histogram" in result
        assert len(result["macd"]) == 50


class TestStochastic:
    def test_basic(self):
        bars = _make_bars(30)
        result = stochastic(bars)
        assert "k" in result
        assert "d" in result
        assert len(result["k"]) == 30


class TestATR:
    def test_basic(self):
        bars = _make_bars(30)
        result = atr(bars)
        assert len(result) == 30
        for v in result:
            if v is not None:
                assert v >= 0


class TestOBV:
    def test_basic(self):
        bars = _make_bars(20)
        result = obv(bars)
        assert len(result) == 20
        assert isinstance(result[0], float)


class TestVWAP:
    def test_basic(self):
        bars = _make_bars(20)
        result = vwap(bars)
        assert len(result) == 20
        assert result[0] is not None


class TestCCI:
    def test_basic(self):
        bars = _make_bars(30)
        result = cci(bars)
        assert len(result) == 30


class TestWilliamsR:
    def test_basic(self):
        bars = _make_bars(30)
        result = williams_r(bars)
        assert len(result) == 30


class TestROC:
    def test_basic(self):
        bars = _make_bars(20)
        result = roc(bars)
        assert len(result) == 20
        assert result[0] is None
        assert result[10] is not None


class TestMFI:
    def test_basic(self):
        bars = _make_bars(30)
        result = mfi(bars)
        assert len(result) == 30


class TestADX:
    def test_basic(self):
        from src.services.analytics_service import adx

        bars = _make_bars(60)
        result = adx(bars)
        assert len(result) == 60

    def test_short_data(self):
        from src.services.analytics_service import adx

        bars = _make_bars(5)
        result = adx(bars)
        assert all(v is None for v in result)


class TestComputeIndicator:
    def test_known_indicator(self):
        bars = _make_bars(30)
        result = compute_indicator(bars, "sma", {"period": 10})
        assert len(result) == 30

    def test_unknown_indicator(self):
        bars = _make_bars(10)
        with pytest.raises(ValueError, match="Unknown indicator"):
            compute_indicator(bars, "nonexistent")

    def test_case_insensitive(self):
        bars = _make_bars(30)
        result = compute_indicator(bars, "RSI")
        assert len(result) == 30


# ===========================================================================
# Support / Resistance helpers
# ===========================================================================


class TestPivotCluster:
    def test_basic(self):
        bars = _make_bars(100)
        h = np.array([b["high"] for b in bars])
        lo = np.array([b["low"] for b in bars])
        c = np.array([b["close"] for b in bars])
        current = float(c[-1])
        result = _pivot_cluster(h, lo, c, current)
        assert "resistance_levels" in result
        assert "support_levels" in result
        assert "current_position" in result

    def test_no_pivots_short_data(self):
        h = np.array([1.0, 2.0, 3.0])
        lo = np.array([0.5, 1.5, 2.5])
        c = np.array([0.8, 1.8, 2.8])
        result = _pivot_cluster(h, lo, c, 2.8)
        assert result["current_position"] == "unknown"


class TestVolumeProfile:
    def test_basic(self):
        bars = _make_bars(100)
        c = np.array([b["close"] for b in bars])
        v = np.array([b["volume"] for b in bars], dtype=float)
        current = float(c[-1])
        result = _volume_profile(c, v, current)
        assert "resistance_levels" in result

    def test_flat_prices(self):
        c = np.array([100.0] * 20)
        v = np.array([1000.0] * 20)
        result = _volume_profile(c, v, 100.0)
        assert result["current_position"] == "unknown"


class TestFractal:
    def test_basic(self):
        bars = _make_bars(100)
        h = np.array([b["high"] for b in bars])
        lo = np.array([b["low"] for b in bars])
        current = float(bars[-1]["close"])
        result = _fractal(h, lo, current)
        assert "resistance_levels" in result
        assert "support_levels" in result


class TestClusterLevels:
    def test_basic(self):
        levels = [100.0, 100.5, 105.0, 110.0]
        result = _cluster_levels(levels, 100.0, threshold=0.015)
        assert len(result) <= len(levels)
        assert result[0] == 100.0

    def test_empty(self):
        assert _cluster_levels([], 100.0) == []


class TestDeterminePosition:
    def test_near_support(self):
        assert _determine_position(101.0, [110.0], [100.0]) == "near_support"

    def test_near_resistance(self):
        assert _determine_position(109.0, [110.0], [100.0]) == "near_resistance"

    def test_mid_range(self):
        assert _determine_position(105.0, [110.0], [100.0]) == "mid_range"

    def test_no_levels(self):
        result = _determine_position(100.0, [], [])
        assert result in ("mid_range", "near_support", "near_resistance")


# ===========================================================================
# Fibonacci
# ===========================================================================


class TestFibonacci:
    def test_retracement_levels(self):
        result = _fibonacci_levels(200.0, 100.0)
        assert result["0.0"] == 200.0
        assert result["1.0"] == 100.0
        assert result["0.5"] == 150.0

    def test_extension_levels(self):
        result = _fibonacci_extensions(200.0, 100.0)
        assert result["1.0"] == 200.0
        assert result["2.0"] == 300.0


# ===========================================================================
# ATR / RSI from bars helpers
# ===========================================================================


class TestComputeAtrFromBars:
    def test_basic(self):
        bars = _make_bars(30)
        result = _compute_atr_from_bars(bars)
        assert result > 0

    def test_short_data(self):
        bars = _make_bars(5)
        result = _compute_atr_from_bars(bars, period=14)
        assert result == 0.0


class TestRsiFromBars:
    def test_basic(self):
        bars = _make_bars(30)
        result = _rsi_from_bars(bars)
        assert result is not None
        assert 0 <= result <= 100

    def test_short_data(self):
        bars = _make_bars(5)
        result = _rsi_from_bars(bars)
        assert result is None


# ===========================================================================
# compute_support_resistance (async)
# ===========================================================================


class TestComputeSupportResistance:
    @pytest.mark.asyncio
    async def test_too_few_bars(self, monkeypatch):
        from src.services.analytics_service import compute_support_resistance

        monkeypatch.setattr(
            "src.services.analytics_service.fetch_ohlcv", lambda *a, **kw: self._async_return([])
        )

        async def _fake(*a, **kw):
            return _make_bars(5)

        monkeypatch.setattr("src.services.analytics_service.fetch_ohlcv", _fake)
        result = await compute_support_resistance("AAPL")
        assert result["current_position"] == "unknown"

    @pytest.mark.asyncio
    async def test_pivot_cluster_method(self, monkeypatch):
        async def _fake(*a, **kw):
            return _make_bars(100)

        monkeypatch.setattr("src.services.analytics_service.fetch_ohlcv", _fake)
        from src.services.analytics_service import compute_support_resistance

        result = await compute_support_resistance("AAPL", method="pivot_cluster")
        assert "resistance_levels" in result

    @pytest.mark.asyncio
    async def test_volume_profile_method(self, monkeypatch):
        async def _fake(*a, **kw):
            return _make_bars(100)

        monkeypatch.setattr("src.services.analytics_service.fetch_ohlcv", _fake)
        from src.services.analytics_service import compute_support_resistance

        result = await compute_support_resistance("AAPL", method="volume_profile")
        assert "support_levels" in result

    @pytest.mark.asyncio
    async def test_fractal_method(self, monkeypatch):
        async def _fake(*a, **kw):
            return _make_bars(100)

        monkeypatch.setattr("src.services.analytics_service.fetch_ohlcv", _fake)
        from src.services.analytics_service import compute_support_resistance

        result = await compute_support_resistance("AAPL", method="fractal")
        assert "support_levels" in result


# ===========================================================================
# compute_entry_exit_zones (async)
# ===========================================================================


class TestComputeEntryExitZones:
    @pytest.mark.asyncio
    async def test_too_few_bars(self, monkeypatch):
        async def _fake(*a, **kw):
            return _make_bars(10)

        monkeypatch.setattr("src.services.analytics_service.fetch_ohlcv", _fake)
        from src.services.analytics_service import compute_entry_exit_zones

        result = await compute_entry_exit_zones("AAPL")
        assert result["current_price"] == 0

    @pytest.mark.asyncio
    async def test_basic(self, monkeypatch):
        async def _fake(*a, **kw):
            return _make_bars(100)

        monkeypatch.setattr("src.services.analytics_service.fetch_ohlcv", _fake)
        from src.services.analytics_service import compute_entry_exit_zones

        result = await compute_entry_exit_zones("AAPL")
        assert result["current_price"] > 0
        assert "entry_zones" in result
        assert "exit_zones" in result
        assert "stop_loss" in result
        assert "fibonacci" in result
        assert "atr" in result


# ===========================================================================
# _build_zones
# ===========================================================================


class TestBuildZones:
    def test_empty(self):
        assert _build_zones([], 100.0, 1.0, "entry", 1.0, 50.0) == []

    def test_entry_zones(self):
        levels = [98.0, 97.5, 95.0, 90.0]
        zones = _build_zones(levels, 100.0, 1.5, "entry", 1.0, 30.0)
        assert len(zones) <= 3
        for z in zones:
            assert "center" in z
            assert "confidence" in z

    def test_exit_zones(self):
        levels = [102.0, 105.0, 110.0]
        zones = _build_zones(levels, 100.0, 1.5, "exit", 1.0, 75.0)
        assert len(zones) <= 3

    def test_rsi_bonus_entry(self):
        levels = [99.0]
        zones = _build_zones(levels, 100.0, 2.0, "entry", 1.0, 25.0)  # RSI < 35
        assert zones[0]["confidence"] > 0

    def test_rsi_bonus_exit(self):
        levels = [101.0]
        zones = _build_zones(levels, 100.0, 2.0, "exit", 1.0, 80.0)  # RSI > 65
        assert zones[0]["confidence"] > 0

    def test_no_rsi(self):
        levels = [99.0]
        zones = _build_zones(levels, 100.0, 2.0, "entry", 1.0, None)
        assert len(zones) == 1


class TestEmptyZones:
    def test_structure(self):
        result = _empty_zones()
        assert result["current_price"] == 0
        assert result["entry_zones"] == []
        assert result["exit_zones"] == []
        assert result["fibonacci"]["retracement"] == {}
