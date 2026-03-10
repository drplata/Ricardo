"""Tests for src.services.analytics_service — standalone analytics functions."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import numpy as np
import pytest

from src.services.analytics_service import (
    INDICATOR_FUNCTIONS,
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
    adx,
    atr,
    bollinger_bands,
    cci,
    compute_entry_exit_zones,
    compute_indicator,
    compute_support_resistance,
    ema,
    fetch_ohlcv,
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

# ── Helpers ──────────────────────────────────────────────────────────────────


def _make_bars(
    closes: list[float],
    highs: list[float] | None = None,
    lows: list[float] | None = None,
    volumes: list[int] | None = None,
    dates: list[str] | None = None,
) -> list[dict]:
    """Build OHLCV bar list from close prices with optional overrides."""
    n = len(closes)
    if highs is None:
        highs = [c + 1.0 for c in closes]
    if lows is None:
        lows = [c - 1.0 for c in closes]
    if volumes is None:
        volumes = [1000] * n
    if dates is None:
        dates = [f"2025-01-{i + 1:02d}" for i in range(n)]
    return [
        {
            "date": dates[i],
            "open": closes[i],
            "high": highs[i],
            "low": lows[i],
            "close": closes[i],
            "volume": volumes[i],
        }
        for i in range(n)
    ]


def _trending_bars(n: int = 50, start: float = 100.0, step: float = 1.0) -> list[dict]:
    """Generate a monotonically increasing price series."""
    closes = [start + i * step for i in range(n)]
    highs = [c + 2.0 for c in closes]
    lows = [c - 2.0 for c in closes]
    volumes = [10000 + i * 100 for i in range(n)]
    dates = [f"2025-{(i // 28) + 1:02d}-{(i % 28) + 1:02d}" for i in range(n)]
    return _make_bars(closes, highs, lows, volumes, dates)


def _oscillating_bars(n: int = 50, base: float = 100.0, amp: float = 5.0) -> list[dict]:
    """Generate oscillating prices around base for indicator testing."""
    closes = [base + amp * np.sin(i * 0.5) for i in range(n)]
    highs = [c + 2.0 for c in closes]
    lows = [c - 2.0 for c in closes]
    volumes = [5000 + int(1000 * abs(np.sin(i * 0.3))) for i in range(n)]
    dates = [f"2025-{(i // 28) + 1:02d}-{(i % 28) + 1:02d}" for i in range(n)]
    return _make_bars(closes, highs, lows, volumes, dates)


# ── _resample_bars ───────────────────────────────────────────────────────────


class TestResampleBars:
    def test_empty(self):
        assert _resample_bars([], "weekly") == []

    def test_weekly_grouping(self):
        bars = [
            {"date": "2025-01-06", "open": 10, "high": 12, "low": 9, "close": 11, "volume": 100},
            {"date": "2025-01-07", "open": 11, "high": 14, "low": 10, "close": 13, "volume": 200},
            {"date": "2025-01-13", "open": 13, "high": 15, "low": 12, "close": 14, "volume": 150},
        ]
        result = _resample_bars(bars, "weekly")
        assert len(result) == 2
        # First week aggregates
        assert result[0]["high"] == 14
        assert result[0]["low"] == 9
        assert result[0]["close"] == 13
        assert result[0]["volume"] == 300

    def test_monthly_grouping(self):
        bars = [
            {"date": "2025-01-05", "open": 10, "high": 12, "low": 9, "close": 11, "volume": 100},
            {"date": "2025-01-20", "open": 11, "high": 15, "low": 8, "close": 14, "volume": 200},
            {"date": "2025-02-03", "open": 14, "high": 16, "low": 13, "close": 15, "volume": 50},
        ]
        result = _resample_bars(bars, "monthly")
        assert len(result) == 2
        # Jan bar
        assert result[0]["high"] == 15
        assert result[0]["low"] == 8
        assert result[0]["volume"] == 300

    def test_single_bar(self):
        bars = [
            {"date": "2025-03-01", "open": 5, "high": 6, "low": 4, "close": 5, "volume": 50},
        ]
        result = _resample_bars(bars, "weekly")
        assert len(result) == 1
        assert result[0]["close"] == 5


# ── fetch_ohlcv ──────────────────────────────────────────────────────────────


class TestFetchOhlcv:
    @pytest.mark.asyncio
    async def test_no_api_key_returns_empty(self):
        with patch("src.services.analytics_service.FMP_API_KEY", ""):
            result = await fetch_ohlcv("AAPL")
            assert result == []

    @pytest.mark.asyncio
    async def test_intraday_url(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [
            {
                "date": "2025-01-10 09:30:00",
                "open": 150,
                "high": 152,
                "low": 149,
                "close": 151,
                "volume": 10000,
            }
        ]
        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        with (
            patch("src.services.analytics_service.FMP_API_KEY", "testkey"),
            patch("httpx.AsyncClient", return_value=mock_client),
        ):
            result = await fetch_ohlcv("AAPL", timeframe="5min", limit=10)
            assert len(result) == 1
            assert result[0]["close"] == 151.0

    @pytest.mark.asyncio
    async def test_daily_with_dict_response(self):
        raw = [
            {
                "date": "2025-01-02",
                "open": 100,
                "high": 105,
                "low": 99,
                "close": 103,
                "volume": 50000,
            },
            {
                "date": "2025-01-03",
                "open": 103,
                "high": 107,
                "low": 102,
                "close": 106,
                "volume": 60000,
            },
        ]
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"historical": raw}
        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        with (
            patch("src.services.analytics_service.FMP_API_KEY", "testkey"),
            patch("httpx.AsyncClient", return_value=mock_client),
        ):
            result = await fetch_ohlcv("AAPL", timeframe="1D", limit=500)
            assert len(result) == 2
            # Reversed to chronological
            assert result[0]["close"] == 106.0
            assert result[1]["close"] == 103.0

    @pytest.mark.asyncio
    async def test_402_returns_empty(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 402
        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        with (
            patch("src.services.analytics_service.FMP_API_KEY", "testkey"),
            patch("httpx.AsyncClient", return_value=mock_client),
        ):
            result = await fetch_ohlcv("AAPL")
            assert result == []

    @pytest.mark.asyncio
    async def test_429_returns_empty(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 429
        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        with (
            patch("src.services.analytics_service.FMP_API_KEY", "testkey"),
            patch("httpx.AsyncClient", return_value=mock_client),
        ):
            result = await fetch_ohlcv("AAPL")
            assert result == []

    @pytest.mark.asyncio
    async def test_404_returns_empty(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 404
        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        with (
            patch("src.services.analytics_service.FMP_API_KEY", "testkey"),
            patch("httpx.AsyncClient", return_value=mock_client),
        ):
            result = await fetch_ohlcv("AAPL")
            assert result == []

    @pytest.mark.asyncio
    async def test_unexpected_format_returns_empty(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = {"error": "bad"}
        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        with (
            patch("src.services.analytics_service.FMP_API_KEY", "testkey"),
            patch("httpx.AsyncClient", return_value=mock_client),
        ):
            result = await fetch_ohlcv("AAPL")
            assert result == []

    @pytest.mark.asyncio
    async def test_weekly_resampling(self):
        # Create daily bars across two weeks
        raw = []
        for d in range(1, 12):
            raw.append(
                {
                    "date": f"2025-01-{d:02d}",
                    "open": 100 + d,
                    "high": 105 + d,
                    "low": 99 + d,
                    "close": 102 + d,
                    "volume": 1000,
                }
            )
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = list(reversed(raw))
        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        with (
            patch("src.services.analytics_service.FMP_API_KEY", "testkey"),
            patch("httpx.AsyncClient", return_value=mock_client),
        ):
            result = await fetch_ohlcv("AAPL", timeframe="1W", limit=500)
            assert len(result) > 0
            assert len(result) <= 11

    @pytest.mark.asyncio
    async def test_monthly_resampling(self):
        raw = []
        for d in [("2025-01-05", 100), ("2025-01-20", 110), ("2025-02-10", 120)]:
            raw.append(
                {
                    "date": d[0],
                    "open": d[1],
                    "high": d[1] + 5,
                    "low": d[1] - 5,
                    "close": d[1],
                    "volume": 500,
                }
            )
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = list(reversed(raw))
        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        with (
            patch("src.services.analytics_service.FMP_API_KEY", "testkey"),
            patch("httpx.AsyncClient", return_value=mock_client),
        ):
            result = await fetch_ohlcv("AAPL", timeframe="1M", limit=500)
            assert len(result) == 2

    @pytest.mark.asyncio
    async def test_adjclose_fallback(self):
        mock_resp = MagicMock()
        mock_resp.status_code = 200
        mock_resp.json.return_value = [
            {
                "date": "2025-01-10",
                "open": 100,
                "high": 105,
                "low": 99,
                "close": None,
                "adjClose": 102,
                "volume": 5000,
            }
        ]
        mock_client = AsyncMock()
        mock_client.get.return_value = mock_resp
        mock_client.__aenter__ = AsyncMock(return_value=mock_client)
        mock_client.__aexit__ = AsyncMock(return_value=False)
        with (
            patch("src.services.analytics_service.FMP_API_KEY", "testkey"),
            patch("httpx.AsyncClient", return_value=mock_client),
        ):
            result = await fetch_ohlcv("AAPL", timeframe="1D")
            assert len(result) == 1
            assert result[0]["close"] == 102.0


# ── SMA ──────────────────────────────────────────────────────────────────────


class TestSMA:
    def test_basic(self):
        bars = _make_bars([10, 20, 30, 40, 50])
        result = sma(bars, period=3)
        assert result[0] is None
        assert result[1] is None
        assert result[2] == pytest.approx(20.0, abs=0.01)
        assert result[4] == pytest.approx(40.0, abs=0.01)

    def test_period_equals_length(self):
        bars = _make_bars([5, 10, 15])
        result = sma(bars, period=3)
        assert len(result) == 3
        assert result[2] == pytest.approx(10.0, abs=0.01)


# ── EMA ──────────────────────────────────────────────────────────────────────


class TestEMA:
    def test_basic(self):
        bars = _make_bars([10, 20, 30, 40, 50])
        result = ema(bars, period=3)
        assert result[0] is None
        assert result[1] is None
        assert result[2] is not None
        assert len(result) == 5

    def test_single_period(self):
        bars = _make_bars([100])
        result = ema(bars, period=1)
        assert result[0] == pytest.approx(100.0, abs=0.01)


# ── Bollinger Bands ──────────────────────────────────────────────────────────


class TestBollingerBands:
    def test_structure(self):
        bars = _make_bars([10, 20, 30, 40, 50] * 5)
        result = bollinger_bands(bars, period=5)
        assert "upper" in result
        assert "middle" in result
        assert "lower" in result
        assert len(result["upper"]) == len(bars)

    def test_none_prefix(self):
        bars = _make_bars([100, 101, 102, 103, 104])
        result = bollinger_bands(bars, period=3)
        assert result["upper"][0] is None
        assert result["upper"][1] is None
        assert result["upper"][2] is not None

    def test_upper_greater_than_lower(self):
        bars = _oscillating_bars(30)
        result = bollinger_bands(bars, period=10)
        for i in range(len(bars)):
            if result["upper"][i] is not None:
                assert result["upper"][i] >= result["lower"][i]


# ── RSI ──────────────────────────────────────────────────────────────────────


class TestRSI:
    def test_basic_length(self):
        bars = _trending_bars(30)
        result = rsi(bars, period=14)
        assert len(result) == 30
        # First 14 are None
        for i in range(14):
            assert result[i] is None
        assert result[14] is not None

    def test_all_gains_rsi_100(self):
        closes = [100 + i for i in range(20)]
        bars = _make_bars(closes)
        result = rsi(bars, period=14)
        assert result[14] == 100.0

    def test_oscillating(self):
        bars = _oscillating_bars(30)
        result = rsi(bars, period=14)
        for v in result[14:]:
            assert v is not None
            assert 0 <= v <= 100


# ── MACD ─────────────────────────────────────────────────────────────────────


class TestMACD:
    def test_structure(self):
        bars = _oscillating_bars(60)
        result = macd(bars)
        assert "macd" in result
        assert "signal" in result
        assert "histogram" in result
        assert len(result["macd"]) == 60

    def test_short_data_all_none_signal(self):
        bars = _make_bars([10, 20, 30])
        result = macd(bars, fast=12, slow=26, signal=9)
        # Not enough data for signal
        assert all(v is None for v in result["signal"])

    def test_histogram_equals_macd_minus_signal(self):
        bars = _oscillating_bars(80)
        result = macd(bars)
        for m, s, h in zip(result["macd"], result["signal"], result["histogram"]):
            if m is not None and s is not None and h is not None:
                assert h == pytest.approx(m - s, abs=0.001)


# ── Stochastic ───────────────────────────────────────────────────────────────


class TestStochastic:
    def test_structure(self):
        bars = _oscillating_bars(30)
        result = stochastic(bars)
        assert "k" in result
        assert "d" in result
        assert len(result["k"]) == 30

    def test_k_range(self):
        bars = _oscillating_bars(30)
        result = stochastic(bars)
        for v in result["k"]:
            if v is not None:
                assert 0 <= v <= 100

    def test_equal_high_low(self):
        closes = [50.0] * 20
        highs = [50.0] * 20
        lows = [50.0] * 20
        bars = _make_bars(closes, highs, lows)
        result = stochastic(bars, k_period=14)
        for v in result["k"]:
            if v is not None:
                assert v == 50.0


# ── ATR ──────────────────────────────────────────────────────────────────────


class TestATR:
    def test_basic(self):
        bars = _oscillating_bars(30)
        result = atr(bars, period=14)
        assert len(result) == 30
        for i in range(13):
            assert result[i] is None
        assert result[13] is not None
        assert result[13] > 0

    def test_constant_bars(self):
        bars = _make_bars([100] * 20, highs=[101] * 20, lows=[99] * 20)
        result = atr(bars, period=5)
        for v in result[4:]:
            assert v == pytest.approx(2.0, abs=0.1)


# ── ADX ──────────────────────────────────────────────────────────────────────


class TestADX:
    def test_too_short(self):
        bars = _make_bars([100, 101, 102])
        result = adx(bars, period=14)
        assert all(v is None for v in result)

    def test_trending_data(self):
        bars = _trending_bars(60)
        result = adx(bars, period=14)
        assert len(result) == 60
        non_none = [v for v in result if v is not None]
        assert len(non_none) > 0
        for v in non_none:
            assert 0 <= v <= 100

    def test_length_matches_input(self):
        bars = _oscillating_bars(40)
        result = adx(bars, period=14)
        assert len(result) == 40


# ── OBV ──────────────────────────────────────────────────────────────────────


class TestOBV:
    def test_basic(self):
        bars = _make_bars(
            [10, 12, 11, 15, 14],
            volumes=[100, 200, 150, 300, 250],
        )
        result = obv(bars)
        assert len(result) == 5
        assert result[0] == 100.0
        assert result[1] == 300.0  # price up → +200
        assert result[2] == 150.0  # price down → -150

    def test_no_change(self):
        bars = _make_bars([10, 10, 10], volumes=[100, 200, 300])
        result = obv(bars)
        assert result[1] == result[0]
        assert result[2] == result[0]


# ── VWAP ─────────────────────────────────────────────────────────────────────


class TestVWAP:
    def test_basic(self):
        bars = _make_bars(
            [100, 102, 104],
            highs=[101, 103, 105],
            lows=[99, 101, 103],
            volumes=[1000, 2000, 3000],
        )
        result = vwap(bars)
        assert len(result) == 3
        assert result[0] is not None
        assert all(v is not None for v in result)

    def test_zero_volume(self):
        bars = _make_bars([100], highs=[101], lows=[99], volumes=[0])
        result = vwap(bars)
        assert result[0] is None


# ── CCI ──────────────────────────────────────────────────────────────────────


class TestCCI:
    def test_length(self):
        bars = _oscillating_bars(30)
        result = cci(bars, period=20)
        assert len(result) == 30
        for i in range(19):
            assert result[i] is None
        assert result[19] is not None

    def test_constant_prices_cci_zero(self):
        bars = _make_bars([50] * 25, highs=[50] * 25, lows=[50] * 25)
        result = cci(bars, period=20)
        # Mean deviation = 0 → returns 0
        assert result[19] == 0


# ── Williams %R ──────────────────────────────────────────────────────────────


class TestWilliamsR:
    def test_range(self):
        bars = _oscillating_bars(30)
        result = williams_r(bars, period=14)
        assert len(result) == 30
        for v in result:
            if v is not None:
                assert -100 <= v <= 0

    def test_equal_high_low(self):
        bars = _make_bars([50] * 20, highs=[50] * 20, lows=[50] * 20)
        result = williams_r(bars, period=14)
        for v in result:
            if v is not None:
                assert v == -50.0


# ── ROC ──────────────────────────────────────────────────────────────────────


class TestROC:
    def test_basic(self):
        bars = _make_bars([100, 110, 120, 130, 140])
        result = roc(bars, period=2)
        assert result[0] is None
        assert result[1] is None
        assert result[2] == pytest.approx(20.0, abs=0.01)

    def test_zero_denominator(self):
        bars = _make_bars([0, 10, 20])
        result = roc(bars, period=1)
        assert result[1] == 0  # c[0] == 0


# ── MFI ──────────────────────────────────────────────────────────────────────


class TestMFI:
    def test_range(self):
        bars = _oscillating_bars(30)
        result = mfi(bars, period=14)
        for v in result:
            if v is not None:
                assert 0 <= v <= 100

    def test_all_gains_100(self):
        closes = [100 + i for i in range(20)]
        highs = [c + 1 for c in closes]
        lows = [c - 1 for c in closes]
        bars = _make_bars(closes, highs, lows, volumes=[1000] * 20)
        result = mfi(bars, period=14)
        # All positive flows → 100
        assert result[14] == 100.0


# ── compute_indicator dispatch ───────────────────────────────────────────────


class TestComputeIndicator:
    def test_known_indicator(self):
        bars = _oscillating_bars(30)
        result = compute_indicator(bars, "sma", {"period": 5})
        assert len(result) == 30

    def test_unknown_raises(self):
        bars = _oscillating_bars(10)
        with pytest.raises(ValueError, match="Unknown indicator"):
            compute_indicator(bars, "nonexistent_indicator")

    def test_case_insensitive(self):
        bars = _oscillating_bars(30)
        result = compute_indicator(bars, "RSI", {"period": 14})
        assert len(result) == 30

    def test_no_params(self):
        bars = _oscillating_bars(30)
        result = compute_indicator(bars, "obv")
        assert len(result) == 30

    def test_all_registered(self):
        expected = {
            "sma",
            "ema",
            "bollinger",
            "rsi",
            "macd",
            "stochastic",
            "atr",
            "adx",
            "obv",
            "vwap",
            "cci",
            "williams_r",
            "roc",
            "mfi",
            "ichimoku",
        }
        assert set(INDICATOR_FUNCTIONS.keys()) == expected


# ── Support / Resistance helpers ─────────────────────────────────────────────


class TestClusterLevels:
    def test_empty(self):
        assert _cluster_levels([], 100.0) == []

    def test_merges_nearby(self):
        result = _cluster_levels([100.0, 100.5, 105.0], 100.0, threshold=0.015)
        # 100.0 and 100.5 within 1.5% of 100 → merged
        assert len(result) == 2
        assert result[0] == 100.0
        assert result[1] == 105.0

    def test_all_spread(self):
        result = _cluster_levels([90.0, 100.0, 110.0], 100.0, threshold=0.015)
        assert len(result) == 3


class TestDeterminePosition:
    def test_near_support(self):
        pos = _determine_position(101.0, [120.0], [100.0])
        assert pos == "near_support"

    def test_near_resistance(self):
        pos = _determine_position(119.0, [120.0], [100.0])
        assert pos == "near_resistance"

    def test_mid_range(self):
        pos = _determine_position(110.0, [120.0], [100.0])
        assert pos == "mid_range"

    def test_no_levels(self):
        pos = _determine_position(100.0, [], [])
        # Fallback: near_r = 110, near_s = 90 → mid
        assert pos == "mid_range"

    def test_equal_resistance_support(self):
        pos = _determine_position(100.0, [100.0], [100.0])
        assert pos == "mid_range"


# ── Pivot cluster ────────────────────────────────────────────────────────────


class TestPivotCluster:
    def test_with_pivot_data(self):
        n = 30
        h = np.array([100 + i + 2 * (1 if i == 10 else 0) for i in range(n)], dtype=float)
        lo = np.array([100 + i - 2 * (1 if i == 15 else 0) for i in range(n)], dtype=float)
        c = np.array([100 + i for i in range(n)], dtype=float)
        current = float(c[-1])
        result = _pivot_cluster(h, lo, c, current)
        assert "resistance_levels" in result
        assert "support_levels" in result
        assert "current_position" in result

    def test_no_pivots(self):
        # Monotonically increasing — no pivot highs/lows
        n = 10
        h = np.linspace(100, 110, n)
        lo = np.linspace(99, 109, n)
        c = np.linspace(99.5, 109.5, n)
        result = _pivot_cluster(h, lo, c, float(c[-1]))
        assert result["resistance_levels"] == []
        assert result["support_levels"] == []


# ── Volume profile ───────────────────────────────────────────────────────────


class TestVolumeProfile:
    def test_basic(self):
        c = np.array([100, 102, 104, 103, 101, 105, 107, 106, 108, 110], dtype=float)
        v = np.array([1000] * 10, dtype=float)
        current = 106.0
        result = _volume_profile(c, v, current)
        assert "resistance_levels" in result
        assert "support_levels" in result

    def test_equal_prices(self):
        c = np.array([100.0] * 10, dtype=float)
        v = np.array([1000] * 10, dtype=float)
        result = _volume_profile(c, v, 100.0)
        assert result["resistance_levels"] == []
        assert result["support_levels"] == []


# ── Fractal ──────────────────────────────────────────────────────────────────


class TestFractal:
    def test_with_fractals(self):
        # Create a clear up-fractal at i=5 and down-fractal at i=10
        n = 20
        h = np.array([100.0 + i for i in range(n)])
        lo = np.array([99.0 + i for i in range(n)])
        # Up-fractal at i=5: h[5] > h[3,4,6,7]
        h[5] = 200.0
        # Down-fractal at i=10: lo[10] < lo[8,9,11,12]
        lo[10] = 50.0
        current = 110.0
        result = _fractal(h, lo, current)
        assert "resistance_levels" in result
        assert "support_levels" in result

    def test_no_fractals(self):
        n = 10
        h = np.linspace(100, 110, n)
        lo = np.linspace(99, 109, n)
        result = _fractal(h, lo, 110.0)
        assert result["resistance_levels"] == []


# ── compute_support_resistance ───────────────────────────────────────────────


class TestComputeSupportResistance:
    @pytest.mark.asyncio
    async def test_too_few_bars(self):
        with patch(
            "src.services.analytics_service.fetch_ohlcv",
            new_callable=AsyncMock,
            return_value=_make_bars([100] * 5),
        ):
            result = await compute_support_resistance("AAPL", period="3M")
            assert result["current_position"] == "unknown"

    @pytest.mark.asyncio
    async def test_pivot_cluster_method(self):
        bars = _oscillating_bars(50, base=100, amp=10)
        with patch(
            "src.services.analytics_service.fetch_ohlcv",
            new_callable=AsyncMock,
            return_value=bars,
        ):
            result = await compute_support_resistance("AAPL", period="3M", method="pivot_cluster")
            assert "resistance_levels" in result
            assert "support_levels" in result

    @pytest.mark.asyncio
    async def test_volume_profile_method(self):
        bars = _oscillating_bars(50, base=100, amp=10)
        with patch(
            "src.services.analytics_service.fetch_ohlcv",
            new_callable=AsyncMock,
            return_value=bars,
        ):
            result = await compute_support_resistance("AAPL", period="6M", method="volume_profile")
            assert "resistance_levels" in result

    @pytest.mark.asyncio
    async def test_fractal_method(self):
        bars = _oscillating_bars(50, base=100, amp=10)
        with patch(
            "src.services.analytics_service.fetch_ohlcv",
            new_callable=AsyncMock,
            return_value=bars,
        ):
            result = await compute_support_resistance("AAPL", period="1Y", method="fractal")
            assert "resistance_levels" in result

    @pytest.mark.asyncio
    async def test_unknown_method_falls_back_to_pivot(self):
        bars = _oscillating_bars(50, base=100, amp=10)
        with patch(
            "src.services.analytics_service.fetch_ohlcv",
            new_callable=AsyncMock,
            return_value=bars,
        ):
            result = await compute_support_resistance("AAPL", method="unknown_xyz")
            assert "resistance_levels" in result


# ── Fibonacci helpers ────────────────────────────────────────────────────────


class TestFibonacciLevels:
    def test_basic(self):
        result = _fibonacci_levels(200.0, 100.0)
        assert result["0.0"] == 200.0
        assert result["1.0"] == 100.0
        assert result["0.5"] == pytest.approx(150.0, abs=0.01)
        assert result["0.618"] == pytest.approx(138.2, abs=0.1)

    def test_zero_range(self):
        result = _fibonacci_levels(100.0, 100.0)
        assert result["0.0"] == 100.0
        assert result["1.0"] == 100.0
        assert result["0.5"] == 100.0


class TestFibonacciExtensions:
    def test_basic(self):
        result = _fibonacci_extensions(200.0, 100.0)
        assert result["1.0"] == 200.0
        assert result["2.0"] == pytest.approx(300.0, abs=0.01)
        assert result["1.618"] == pytest.approx(261.8, abs=0.1)

    def test_zero_range(self):
        result = _fibonacci_extensions(100.0, 100.0)
        for val in result.values():
            assert val == pytest.approx(100.0, abs=0.01)


# ── _compute_atr_from_bars / _rsi_from_bars ──────────────────────────────────


class TestComputeAtrFromBars:
    def test_basic(self):
        bars = _oscillating_bars(30)
        val = _compute_atr_from_bars(bars, period=14)
        assert val > 0

    def test_too_short(self):
        bars = _make_bars([100, 101])
        val = _compute_atr_from_bars(bars, period=14)
        assert val == 0.0


class TestRsiFromBars:
    def test_basic(self):
        bars = _oscillating_bars(30)
        val = _rsi_from_bars(bars, period=14)
        assert val is not None
        assert 0 <= val <= 100

    def test_too_short(self):
        bars = _make_bars([100, 101])
        val = _rsi_from_bars(bars, period=14)
        assert val is None

    def test_all_gains_100(self):
        closes = [100 + i for i in range(20)]
        bars = _make_bars(closes)
        val = _rsi_from_bars(bars, period=14)
        assert val == 100.0


# ── _build_zones ─────────────────────────────────────────────────────────────


class TestBuildZones:
    def test_empty_levels(self):
        result = _build_zones([], 100.0, 2.0, "entry", 2.0, 50.0)
        assert result == []

    def test_entry_zones_sorted_descending(self):
        result = _build_zones([90.0, 85.0, 80.0], 100.0, 2.0, "entry", 2.0, 50.0)
        assert len(result) <= 3
        if len(result) >= 2:
            assert result[0]["center"] >= result[1]["center"]

    def test_exit_zones_sorted_ascending(self):
        result = _build_zones([110.0, 120.0, 130.0], 100.0, 2.0, "exit", 2.0, 50.0)
        assert len(result) <= 3
        if len(result) >= 2:
            assert result[0]["center"] <= result[1]["center"]

    def test_rsi_entry_bonus(self):
        # RSI < 35 → confidence boost for entry
        result_low_rsi = _build_zones([99.0], 100.0, 2.0, "entry", 2.0, 30.0)
        result_normal_rsi = _build_zones([99.0], 100.0, 2.0, "entry", 2.0, 50.0)
        assert result_low_rsi[0]["confidence"] >= result_normal_rsi[0]["confidence"]

    def test_rsi_exit_bonus(self):
        # RSI > 65 → confidence boost for exit
        result_high_rsi = _build_zones([110.0], 100.0, 2.0, "exit", 2.0, 70.0)
        result_normal_rsi = _build_zones([110.0], 100.0, 2.0, "exit", 2.0, 50.0)
        assert result_high_rsi[0]["confidence"] >= result_normal_rsi[0]["confidence"]

    def test_rsi_none(self):
        result = _build_zones([95.0], 100.0, 2.0, "entry", 2.0, None)
        assert len(result) == 1

    def test_proximity_bonus(self):
        # Level very close to current → extra confidence
        result_close = _build_zones([100.5], 100.0, 2.0, "exit", 2.0, 50.0)
        result_far = _build_zones([120.0], 100.0, 2.0, "exit", 2.0, 50.0)
        assert result_close[0]["confidence"] >= result_far[0]["confidence"]

    def test_max_zones_limit(self):
        levels = [90.0, 80.0, 70.0, 60.0, 50.0]
        result = _build_zones(levels, 100.0, 1.0, "entry", 1.0, 50.0, max_zones=2)
        assert len(result) <= 2

    def test_cluster_merging(self):
        # Two levels within zone_width should merge
        result = _build_zones([100.0, 100.5], 110.0, 2.0, "entry", 2.0, 50.0)
        assert len(result) == 1
        assert result[0]["confluence"] == 2

    def test_zone_structure(self):
        result = _build_zones([95.0], 100.0, 2.0, "entry", 2.0, 50.0)
        zone = result[0]
        assert "low" in zone
        assert "high" in zone
        assert "center" in zone
        assert "confluence" in zone
        assert "confidence" in zone
        assert zone["low"] < zone["high"]

    def test_current_zero(self):
        result = _build_zones([5.0], 0.0, 1.0, "entry", 1.0, 50.0)
        assert len(result) == 1


# ── _empty_zones ─────────────────────────────────────────────────────────────


class TestEmptyZones:
    def test_structure(self):
        result = _empty_zones()
        assert result["current_price"] == 0
        assert result["entry_zones"] == []
        assert result["exit_zones"] == []
        assert result["stop_loss"] == 0
        assert result["atr"] == 0
        assert result["rsi"] is None
        assert result["fibonacci"]["retracement"] == {}
        assert result["fibonacci"]["extensions"] == {}
        assert result["fibonacci"]["swing_high"] == 0
        assert result["fibonacci"]["swing_low"] == 0


# ── compute_entry_exit_zones ─────────────────────────────────────────────────


class TestComputeEntryExitZones:
    @pytest.mark.asyncio
    async def test_too_few_bars(self):
        with patch(
            "src.services.analytics_service.fetch_ohlcv",
            new_callable=AsyncMock,
            return_value=_make_bars([100] * 10),
        ):
            result = await compute_entry_exit_zones("AAPL", period="3M")
            assert result["entry_zones"] == []
            assert result["exit_zones"] == []

    @pytest.mark.asyncio
    async def test_full_pipeline(self):
        bars = _oscillating_bars(60, base=150, amp=15)
        with patch(
            "src.services.analytics_service.fetch_ohlcv",
            new_callable=AsyncMock,
            return_value=bars,
        ):
            result = await compute_entry_exit_zones("AAPL", period="3M")
            assert "current_price" in result
            assert "entry_zones" in result
            assert "exit_zones" in result
            assert "stop_loss" in result
            assert "atr" in result
            assert "rsi" in result
            assert "fibonacci" in result
            assert result["atr"] > 0
            assert result["current_price"] > 0

    @pytest.mark.asyncio
    async def test_fibonacci_in_result(self):
        bars = _oscillating_bars(60, base=150, amp=15)
        with patch(
            "src.services.analytics_service.fetch_ohlcv",
            new_callable=AsyncMock,
            return_value=bars,
        ):
            result = await compute_entry_exit_zones("AAPL", period="6M")
            fib = result["fibonacci"]
            assert "retracement" in fib
            assert "extensions" in fib
            assert "swing_high" in fib
            assert "swing_low" in fib
            assert fib["swing_high"] >= fib["swing_low"]

    @pytest.mark.asyncio
    async def test_stop_loss_below_entry(self):
        bars = _oscillating_bars(60, base=150, amp=15)
        with patch(
            "src.services.analytics_service.fetch_ohlcv",
            new_callable=AsyncMock,
            return_value=bars,
        ):
            result = await compute_entry_exit_zones("AAPL")
            if result["entry_zones"]:
                assert result["stop_loss"] < result["entry_zones"][0]["center"]

    @pytest.mark.asyncio
    async def test_risk_reward_on_exit_zones(self):
        bars = _oscillating_bars(60, base=150, amp=15)
        with patch(
            "src.services.analytics_service.fetch_ohlcv",
            new_callable=AsyncMock,
            return_value=bars,
        ):
            result = await compute_entry_exit_zones("AAPL")
            for zone in result["exit_zones"]:
                assert "risk_reward" in zone

    @pytest.mark.asyncio
    async def test_period_lookup(self):
        bars = _oscillating_bars(60, base=150, amp=15)
        with patch(
            "src.services.analytics_service.fetch_ohlcv",
            new_callable=AsyncMock,
            return_value=bars,
        ) as mock_fetch:
            await compute_entry_exit_zones("AAPL", period="1Y")
            call_args = mock_fetch.call_args
            assert call_args[1].get("limit", call_args[0][2] if len(call_args[0]) > 2 else None)

    @pytest.mark.asyncio
    async def test_trending_up_data(self):
        bars = _trending_bars(60, start=100, step=2)
        with patch(
            "src.services.analytics_service.fetch_ohlcv",
            new_callable=AsyncMock,
            return_value=bars,
        ):
            result = await compute_entry_exit_zones("AAPL")
            assert result["rsi"] is not None
            assert result["rsi"] > 50  # Trending up → high RSI
