"""
Tests for src/agents/technical_analyst.py — Batch 4c

Covers: TechnicalSignal, TechnicalAnalysis dataclasses,
TechnicalAnalyst class with all indicator calculations,
signal analysis, pattern detection, and trend determination.
"""

from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest

from src.agents.technical_analyst import (
    TechnicalAnalysis,
    TechnicalAnalyst,
    TechnicalSignal,
)

# ---------------------------------------------------------------------------
# Helper: create synthetic DataFrame mimicking yfinance output
# ---------------------------------------------------------------------------


def _make_df(n: int = 100, base: float = 100.0, trend: float = 0.1) -> pd.DataFrame:
    """Create a DataFrame with Open/High/Low/Close/Volume columns."""
    np.random.seed(42)
    dates = pd.date_range("2023-01-01", periods=n, freq="B")
    close = np.cumsum(np.random.normal(trend, 2, n)) + base
    high = close + np.abs(np.random.normal(0, 1, n))
    low = close - np.abs(np.random.normal(0, 1, n))
    open_ = close + np.random.normal(0, 0.5, n)
    volume = np.random.randint(1_000_000, 5_000_000, n)
    return pd.DataFrame(
        {"Open": open_, "High": high, "Low": low, "Close": close, "Volume": volume},
        index=dates,
    )


# ===========================================================================
# Dataclasses
# ===========================================================================


class TestTechnicalSignal:
    def test_creation(self):
        sig = TechnicalSignal(name="rsi", value=0.5, signal="buy", strength=0.8)
        assert sig.name == "rsi"
        assert sig.signal == "buy"
        assert sig.strength == 0.8


class TestTechnicalAnalysisDataclass:
    def test_to_dict(self):
        ta = TechnicalAnalysis(
            ticker="AAPL",
            current_price=150.0,
            composite_signal=0.6,
            signal_label="strong_buy",
            trend="bullish",
            trend_strength=0.8,
            indicators={"rsi": 45.0},
            support_levels=[140.0],
            resistance_levels=[160.0],
            patterns=["uptrend"],
        )
        d = ta.to_dict()
        assert d["ticker"] == "AAPL"
        assert d["composite_signal"] == 0.6
        assert "patterns" in d


# ===========================================================================
# TechnicalAnalyst — Indicator calculations
# ===========================================================================


class TestIndicatorCalculations:
    def setup_method(self):
        self.analyst = TechnicalAnalyst()
        self.df = _make_df(100)

    def test_sma(self):
        result = self.analyst._calculate_sma(self.df, 20)
        assert not result.empty
        assert len(result) == 100

    def test_sma_insufficient_data(self):
        short_df = _make_df(5)
        result = self.analyst._calculate_sma(short_df, 20)
        assert result.empty

    def test_ema(self):
        result = self.analyst._calculate_ema(self.df, 12)
        assert not result.empty

    def test_ema_insufficient(self):
        result = self.analyst._calculate_ema(_make_df(5), 20)
        assert result.empty

    def test_macd(self):
        macd_line, signal, hist = self.analyst._calculate_macd(self.df)
        assert not macd_line.empty
        assert not signal.empty
        assert not hist.empty

    def test_macd_insufficient(self):
        m, s, h = self.analyst._calculate_macd(_make_df(10))
        assert m.empty

    def test_rsi(self):
        result = self.analyst._calculate_rsi(self.df)
        assert not result.empty
        vals = result.dropna()
        assert all(0 <= v <= 100 for v in vals)

    def test_rsi_insufficient(self):
        result = self.analyst._calculate_rsi(_make_df(5))
        assert result.empty

    def test_stochastic(self):
        k, d = self.analyst._calculate_stochastic(self.df)
        assert not k.empty
        assert not d.empty

    def test_stochastic_insufficient(self):
        k, d = self.analyst._calculate_stochastic(_make_df(5))
        assert k.empty

    def test_cci(self):
        result = self.analyst._calculate_cci(self.df)
        assert not result.empty

    def test_cci_insufficient(self):
        result = self.analyst._calculate_cci(_make_df(5))
        assert result.empty

    def test_williams_r(self):
        result = self.analyst._calculate_williams_r(self.df)
        assert not result.empty

    def test_williams_r_insufficient(self):
        result = self.analyst._calculate_williams_r(_make_df(5))
        assert result.empty

    def test_bollinger_bands(self):
        u, m, lower = self.analyst._calculate_bollinger_bands(self.df)
        assert not u.empty
        assert not m.empty
        assert not lower.empty

    def test_bollinger_insufficient(self):
        u, m, lower = self.analyst._calculate_bollinger_bands(_make_df(5))
        assert u.empty

    def test_atr(self):
        result = self.analyst._calculate_atr(self.df)
        assert not result.empty
        vals = result.dropna()
        assert all(v >= 0 for v in vals)

    def test_atr_insufficient(self):
        result = self.analyst._calculate_atr(_make_df(5))
        assert result.empty

    def test_obv(self):
        result = self.analyst._calculate_obv(self.df)
        assert not result.empty
        assert len(result) == 100


# ===========================================================================
# Signal analysis
# ===========================================================================


class TestSignalAnalysis:
    def setup_method(self):
        self.analyst = TechnicalAnalyst()
        self.df = _make_df(100)

    def test_analyze_trend_bullish(self):
        sma_20 = self.analyst._calculate_sma(self.df, 20)
        sma_50 = self.analyst._calculate_sma(self.df, 50)
        sma_200 = pd.Series()  # no 200-day data
        macd_line, signal_line, _ = self.analyst._calculate_macd(self.df)
        price = float(self.df["Close"].iloc[-1])
        signals = self.analyst._analyze_trend(
            price, sma_20, sma_50, sma_200, macd_line, signal_line
        )
        assert isinstance(signals, list)
        assert all(isinstance(s, TechnicalSignal) for s in signals)

    def test_analyze_momentum(self):
        rsi = self.analyst._calculate_rsi(self.df)
        k, d = self.analyst._calculate_stochastic(self.df)
        cci = self.analyst._calculate_cci(self.df)
        wr = self.analyst._calculate_williams_r(self.df)
        signals = self.analyst._analyze_momentum(rsi, k, d, cci, wr)
        assert isinstance(signals, list)

    def test_analyze_momentum_oversold_rsi(self):
        """RSI < 30 → buy signal."""
        # Create a mock RSI series
        rsi = pd.Series([25.0])
        k = pd.Series([15.0])
        d = pd.Series([20.0])
        cci = pd.Series([-150.0])
        wr = pd.Series([-85.0])
        signals = self.analyst._analyze_momentum(rsi, k, d, cci, wr)
        buy_signals = [s for s in signals if s.signal == "buy"]
        assert len(buy_signals) >= 1

    def test_analyze_momentum_overbought_rsi(self):
        """RSI > 70 → sell signal."""
        rsi = pd.Series([80.0])
        k = pd.Series([85.0])
        d = pd.Series([80.0])
        cci = pd.Series([150.0])
        wr = pd.Series([-15.0])
        signals = self.analyst._analyze_momentum(rsi, k, d, cci, wr)
        sell_signals = [s for s in signals if s.signal == "sell"]
        assert len(sell_signals) >= 1

    def test_analyze_volatility_at_lower_band(self):
        bb_upper = pd.Series([110.0])
        bb_lower = pd.Series([90.0])
        signals = self.analyst._analyze_volatility(89.0, bb_upper, bb_lower)
        assert any(s.signal == "buy" for s in signals)

    def test_analyze_volatility_at_upper_band(self):
        bb_upper = pd.Series([110.0])
        bb_lower = pd.Series([90.0])
        signals = self.analyst._analyze_volatility(111.0, bb_upper, bb_lower)
        assert any(s.signal == "sell" for s in signals)

    def test_analyze_volatility_middle(self):
        bb_upper = pd.Series([110.0])
        bb_lower = pd.Series([90.0])
        signals = self.analyst._analyze_volatility(100.0, bb_upper, bb_lower)
        assert any(s.signal == "neutral" for s in signals)

    def test_analyze_volume(self):
        obv = self.analyst._calculate_obv(self.df)
        signals = self.analyst._analyze_volume(self.df, obv)
        assert isinstance(signals, list)

    def test_analyze_volume_empty(self):
        signals = self.analyst._analyze_volume(self.df, pd.Series())
        assert signals == []


# ===========================================================================
# Composite signal and trend
# ===========================================================================


class TestCompositeSignal:
    def setup_method(self):
        self.analyst = TechnicalAnalyst()

    def test_composite_empty(self):
        assert self.analyst._calculate_composite_signal([]) == 0.0

    def test_composite_buy_signals(self):
        signals = [
            TechnicalSignal("a", 1.0, "buy", 0.8),
            TechnicalSignal("b", 0.5, "buy", 0.6),
        ]
        result = self.analyst._calculate_composite_signal(signals)
        assert result > 0

    def test_composite_sell_signals(self):
        signals = [
            TechnicalSignal("a", -1.0, "sell", 0.9),
            TechnicalSignal("b", -0.8, "sell", 0.7),
        ]
        result = self.analyst._calculate_composite_signal(signals)
        assert result < 0

    def test_signal_labels(self):
        assert self.analyst._get_signal_label(0.6) == "strong_buy"
        assert self.analyst._get_signal_label(0.3) == "buy"
        assert self.analyst._get_signal_label(0.0) == "neutral"
        assert self.analyst._get_signal_label(-0.3) == "sell"
        assert self.analyst._get_signal_label(-0.6) == "strong_sell"


class TestDetermineTrend:
    def setup_method(self):
        self.analyst = TechnicalAnalyst()

    def test_bullish(self):
        sma_20 = pd.Series([99.0, 100.0])
        sma_50 = pd.Series([98.0, 99.0])
        sma_200 = pd.Series([95.0, 96.0])
        trend, strength = self.analyst._determine_trend(105.0, sma_20, sma_50, sma_200)
        assert trend == "bullish"
        assert strength >= 0.67

    def test_bearish(self):
        sma_20 = pd.Series([110.0])
        sma_50 = pd.Series([115.0])
        sma_200 = pd.Series([120.0])
        trend, strength = self.analyst._determine_trend(90.0, sma_20, sma_50, sma_200)
        assert trend == "bearish"

    def test_neutral_no_data(self):
        trend, strength = self.analyst._determine_trend(
            100.0, pd.Series(), pd.Series(), pd.Series()
        )
        assert trend == "neutral"
        assert strength == 0.5


# ===========================================================================
# Support / Resistance
# ===========================================================================


class TestSupportResistance:
    def setup_method(self):
        self.analyst = TechnicalAnalyst()
        self.df = _make_df(100)

    def test_find_support_levels(self):
        levels = self.analyst._find_support_levels(self.df)
        assert isinstance(levels, list)
        for lv in levels:
            assert isinstance(lv, float)

    def test_find_resistance_levels(self):
        levels = self.analyst._find_resistance_levels(self.df)
        assert isinstance(levels, list)

    def test_short_data_no_levels(self):
        assert self.analyst._find_support_levels(_make_df(10)) == []
        assert self.analyst._find_resistance_levels(_make_df(10)) == []


# ===========================================================================
# Pattern detection
# ===========================================================================


class TestPatternDetection:
    def setup_method(self):
        self.analyst = TechnicalAnalyst()

    def test_detect_patterns_short_data(self):
        result = self.analyst._detect_patterns(_make_df(20))
        assert result == []

    def test_detect_patterns_normal_data(self):
        result = self.analyst._detect_patterns(_make_df(100))
        assert isinstance(result, list)

    def test_find_extrema(self):
        high = np.array([1, 2, 5, 3, 1, 2, 8, 3, 1, 2, 4, 2, 1], dtype=float)
        low = np.array([0, 1, 3, 2, 0, 1, 6, 2, 0, 1, 3, 1, 0], dtype=float)
        peaks, troughs = TechnicalAnalyst._find_extrema(high, low, order=2)
        assert isinstance(peaks, list)
        assert isinstance(troughs, list)

    def test_head_and_shoulders(self):
        # Construct peaks where middle is highest
        peaks = [10, 30, 50]
        troughs = [20, 40]
        high = np.zeros(60)
        close = np.zeros(60)
        high[10] = 100.0
        high[30] = 120.0  # head
        high[50] = 100.0  # right shoulder
        close[-1] = 95.0  # below neckline
        result = TechnicalAnalyst._is_head_and_shoulders(peaks, troughs, high, close)
        assert isinstance(result, bool)

    def test_inverse_head_and_shoulders(self):
        troughs = [10, 30, 50]
        peaks = [20, 40]
        low = np.full(60, 200.0)
        close = np.full(60, 200.0)
        low[10] = 100.0
        low[30] = 80.0  # head (lowest)
        low[50] = 100.0  # right shoulder
        close[-1] = 110.0  # above neckline
        result = TechnicalAnalyst._is_inverse_head_and_shoulders(peaks, troughs, low, close)
        assert isinstance(result, bool)

    def test_double_top(self):
        peaks = [10, 30]
        high = np.zeros(50)
        close = np.zeros(50)
        high[10] = 100.0
        high[30] = 100.0
        close[15:30] = 90.0  # valley
        close[-1] = 85.0  # below valley
        result = TechnicalAnalyst._is_double_top(peaks, high, close)
        assert isinstance(result, bool)

    def test_double_bottom(self):
        troughs = [10, 30]
        low = np.full(50, 200.0)
        close = np.full(50, 200.0)
        low[10] = 100.0
        low[30] = 100.0
        close[15:30] = 110.0  # ridge
        close[-1] = 115.0  # above ridge
        result = TechnicalAnalyst._is_double_bottom(troughs, low, close)
        assert isinstance(result, bool)

    def test_detect_triangle(self):
        peaks = [10, 20, 30]
        troughs = [15, 25, 35]
        high = np.array([100.0] * 40)
        low = np.array([90.0] * 40)
        # Flat top, rising bottoms → ascending
        high[10], high[20], high[30] = 110, 110, 110
        low[15], low[25], low[35] = 85, 90, 95
        result = TechnicalAnalyst._detect_triangle(peaks, troughs, high, low)
        assert result is None or isinstance(result, str)

    def test_detect_wedge(self):
        peaks = [10, 20, 30]
        troughs = [15, 25, 35]
        high = np.array([100.0] * 40)
        low = np.array([90.0] * 40)
        result = TechnicalAnalyst._detect_wedge(peaks, troughs, high, low)
        assert result is None or isinstance(result, str)

    def test_cup_and_handle_short_data(self):
        assert TechnicalAnalyst._is_cup_and_handle(np.array([100.0] * 30)) is False

    def test_detect_flag_short_data(self):
        assert (
            TechnicalAnalyst._detect_flag(
                np.array([100.0] * 10),
                np.array([101.0] * 10),
                np.array([99.0] * 10),
            )
            is None
        )


# ===========================================================================
# Full analyze flow
# ===========================================================================


class TestAnalyzeFlow:
    def test_analyze_with_data(self):
        analyst = TechnicalAnalyst()
        df = _make_df(200)
        with patch.object(analyst, "_fetch_price_data", return_value=df):
            result = analyst.analyze("AAPL")
        assert isinstance(result, TechnicalAnalysis)
        assert result.ticker == "AAPL"
        assert result.current_price > 0
        assert result.signal_label in ("strong_buy", "buy", "neutral", "sell", "strong_sell")
        assert result.trend in ("bullish", "bearish", "neutral")

    def test_analyze_empty_data(self):
        analyst = TechnicalAnalyst()
        with patch.object(analyst, "_fetch_price_data", return_value=pd.DataFrame()):
            result = analyst.analyze("AAPL")
        assert result.current_price == 0.0
        assert result.signal_label == "neutral"

    def test_empty_analysis(self):
        analyst = TechnicalAnalyst()
        result = analyst._get_empty_analysis("AAPL")
        assert result.ticker == "AAPL"
        assert result.composite_signal == 0.0


# ===========================================================================
# Fetch data (FMP + yfinance)
# ===========================================================================


class TestFetchData:
    def test_cache_hit(self):
        import time

        analyst = TechnicalAnalyst()
        df = _make_df(10)
        analyst._cache["AAPL_1y_1d"] = (df, time.time())
        result = analyst._fetch_price_data("AAPL", "1y", "1d")
        assert len(result) == 10

    def test_cache_expired(self):
        import time

        analyst = TechnicalAnalyst()
        df = _make_df(10)
        analyst._cache["AAPL_1y_1d"] = (df, time.time() - 600)  # expired
        new_df = _make_df(20)
        with patch.object(analyst, "_fetch_with_fmp", return_value=new_df):
            result = analyst._fetch_price_data("AAPL", "1y", "1d")
        assert len(result) == 20

    def test_fmp_fails_fallback_yfinance(self):
        analyst = TechnicalAnalyst()
        yf_df = _make_df(15)
        with (
            patch.object(analyst, "_fetch_with_fmp", return_value=pd.DataFrame()),
            patch.object(analyst, "_fetch_with_yfinance", return_value=yf_df),
        ):
            result = analyst._fetch_price_data("AAPL", "1y", "1d")
        assert len(result) == 15

    def test_fetch_with_fmp_success(self):
        analyst = TechnicalAnalyst()
        mock_fmp = MagicMock()
        mock_fmp.is_available = True
        mock_fmp.get_historical_prices.return_value = [
            {
                "date": "2024-01-01",
                "open": 100,
                "high": 105,
                "low": 95,
                "close": 102,
                "volume": 1000,
            }
        ]
        with patch("src.services.fmp_client.get_fmp_client", return_value=mock_fmp):
            result = analyst._fetch_with_fmp("AAPL")
        assert not result.empty

    def test_fetch_with_fmp_not_available(self):
        analyst = TechnicalAnalyst()
        mock_fmp = MagicMock()
        mock_fmp.is_available = False
        with patch("src.services.fmp_client.get_fmp_client", return_value=mock_fmp):
            result = analyst._fetch_with_fmp("AAPL")
        assert result.empty

    def test_fetch_with_fmp_exception(self):
        analyst = TechnicalAnalyst()
        with patch("src.services.fmp_client.get_fmp_client", side_effect=Exception("fail")):
            result = analyst._fetch_with_fmp("AAPL")
        assert result.empty

    def test_fetch_with_yfinance_success(self):
        analyst = TechnicalAnalyst()
        df = _make_df(10)
        mock_ticker = MagicMock()
        mock_ticker.history.return_value = df
        with patch("yfinance.Ticker", return_value=mock_ticker):
            result = analyst._fetch_with_yfinance("AAPL", "1y", "1d")
        assert not result.empty

    def test_fetch_with_yfinance_empty(self):
        analyst = TechnicalAnalyst()
        mock_ticker = MagicMock()
        mock_ticker.history.return_value = pd.DataFrame()
        with patch("yfinance.Ticker", return_value=mock_ticker):
            result = analyst._fetch_with_yfinance("AAPL", "1y", "1d")
        assert result.empty

    def test_fetch_with_yfinance_exception(self):
        analyst = TechnicalAnalyst()
        with patch("yfinance.Ticker", side_effect=Exception("fail")):
            result = analyst._fetch_with_yfinance("AAPL", "1y", "1d")
        assert result.empty


# ===========================================================================
# Async analyze
# ===========================================================================


class TestAnalyzeAsync:
    @pytest.mark.asyncio
    async def test_analyze_async(self):
        analyst = TechnicalAnalyst()
        df = _make_df(200)
        with patch.object(analyst, "_fetch_price_data", return_value=df):
            result = await analyst.analyze_async("AAPL")
        assert isinstance(result, TechnicalAnalysis)
        assert result.ticker == "AAPL"
