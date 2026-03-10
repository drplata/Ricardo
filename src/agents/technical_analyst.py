"""
Technical Analyst Agent

Analyzes price action and generates technical signals using
multiple indicators across trend, momentum, volatility, and volume.
"""

import logging
import time
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd

logger = logging.getLogger(__name__)

# Cache TTL for price data (5 minutes for intraday, data doesn't change that fast)
PRICE_CACHE_TTL = 300


@dataclass
class TechnicalSignal:
    """Individual technical indicator signal."""

    name: str
    value: float
    signal: str  # "buy", "sell", "neutral"
    strength: float  # 0-1


@dataclass
class TechnicalAnalysis:
    """Complete technical analysis result."""

    ticker: str
    current_price: float

    # Composite signal (-1 to +1)
    composite_signal: float
    signal_label: str  # "strong_buy", "buy", "neutral", "sell", "strong_sell"

    # Trend analysis
    trend: str  # "bullish", "bearish", "neutral"
    trend_strength: float

    # Individual indicators
    indicators: dict[str, float] = field(default_factory=dict)
    signals: list[TechnicalSignal] = field(default_factory=list)

    # Support/Resistance
    support_levels: list[float] = field(default_factory=list)
    resistance_levels: list[float] = field(default_factory=list)

    # Patterns detected
    patterns: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ticker": self.ticker,
            "current_price": self.current_price,
            "composite_signal": self.composite_signal,
            "signal_label": self.signal_label,
            "trend": self.trend,
            "trend_strength": self.trend_strength,
            "indicators": self.indicators,
            "support_levels": self.support_levels,
            "resistance_levels": self.resistance_levels,
            "patterns": self.patterns,
        }


# Indicator weights for composite signal
INDICATOR_WEIGHTS = {"trend": 0.35, "momentum": 0.30, "volume": 0.20, "volatility": 0.15}


class TechnicalAnalyst:
    """
    Technical analysis using price action and indicators.

    Indicators:
        Trend: SMA, EMA, MACD, ADX
        Momentum: RSI, Stochastic, CCI, Williams %R
        Volatility: Bollinger Bands, ATR
        Volume: OBV, VWAP
    """

    def __init__(self):
        """Initialize Technical Analyst."""
        # Cache with TTL: {key: (data, timestamp)}
        self._cache: dict[str, tuple[pd.DataFrame, float]] = {}

    def analyze(self, ticker: str, period: str = "1y", interval: str = "1d") -> TechnicalAnalysis:
        """
        Perform comprehensive technical analysis.

        Args:
            ticker: Stock ticker symbol
            period: Data period (1d, 5d, 1mo, 3mo, 6mo, 1y, 2y, 5y)
            interval: Data interval (1m, 5m, 15m, 1h, 1d, 1wk)

        Returns:
            TechnicalAnalysis with all indicators and signals
        """
        # Fetch price data
        data = self._fetch_price_data(ticker, period, interval)

        if data.empty:
            logger.warning(f"No price data for {ticker}")
            return self._get_empty_analysis(ticker)

        current_price = float(data["Close"].iloc[-1])

        # Calculate all indicators
        indicators = {}
        signals = []

        # Trend indicators
        sma_20 = self._calculate_sma(data, 20)
        sma_50 = self._calculate_sma(data, 50)
        sma_200 = self._calculate_sma(data, 200)
        ema_12 = self._calculate_ema(data, 12)
        ema_26 = self._calculate_ema(data, 26)
        macd_line, signal_line, macd_hist = self._calculate_macd(data)

        indicators["sma_20"] = float(sma_20.iloc[-1]) if not sma_20.empty else 0
        indicators["sma_50"] = float(sma_50.iloc[-1]) if not sma_50.empty else 0
        indicators["sma_200"] = float(sma_200.iloc[-1]) if not sma_200.empty else 0
        indicators["ema_12"] = float(ema_12.iloc[-1]) if not ema_12.empty else 0
        indicators["ema_26"] = float(ema_26.iloc[-1]) if not ema_26.empty else 0
        indicators["macd"] = float(macd_line.iloc[-1]) if not macd_line.empty else 0
        indicators["macd_signal"] = float(signal_line.iloc[-1]) if not signal_line.empty else 0
        indicators["macd_histogram"] = float(macd_hist.iloc[-1]) if not macd_hist.empty else 0

        # Trend signals
        trend_signal = self._analyze_trend(
            current_price, sma_20, sma_50, sma_200, macd_line, signal_line
        )
        signals.extend(trend_signal)

        # Momentum indicators
        rsi = self._calculate_rsi(data)
        stoch_k, stoch_d = self._calculate_stochastic(data)
        cci = self._calculate_cci(data)
        williams_r = self._calculate_williams_r(data)

        indicators["rsi"] = float(rsi.iloc[-1]) if not rsi.empty else 50
        indicators["stoch_k"] = float(stoch_k.iloc[-1]) if not stoch_k.empty else 50
        indicators["stoch_d"] = float(stoch_d.iloc[-1]) if not stoch_d.empty else 50
        indicators["cci"] = float(cci.iloc[-1]) if not cci.empty else 0
        indicators["williams_r"] = float(williams_r.iloc[-1]) if not williams_r.empty else -50

        # Momentum signals
        momentum_signals = self._analyze_momentum(rsi, stoch_k, stoch_d, cci, williams_r)
        signals.extend(momentum_signals)

        # Volatility indicators
        bb_upper, bb_middle, bb_lower = self._calculate_bollinger_bands(data)
        atr = self._calculate_atr(data)

        indicators["bb_upper"] = float(bb_upper.iloc[-1]) if not bb_upper.empty else 0
        indicators["bb_middle"] = float(bb_middle.iloc[-1]) if not bb_middle.empty else 0
        indicators["bb_lower"] = float(bb_lower.iloc[-1]) if not bb_lower.empty else 0
        indicators["atr"] = float(atr.iloc[-1]) if not atr.empty else 0

        # Volatility signals
        vol_signals = self._analyze_volatility(current_price, bb_upper, bb_lower)
        signals.extend(vol_signals)

        # Volume indicators
        if "Volume" in data.columns:
            obv = self._calculate_obv(data)
            indicators["obv"] = float(obv.iloc[-1]) if not obv.empty else 0

            vol_signals_2 = self._analyze_volume(data, obv)
            signals.extend(vol_signals_2)

        # Calculate composite signal
        composite_signal = self._calculate_composite_signal(signals)
        signal_label = self._get_signal_label(composite_signal)

        # Determine trend
        trend, trend_strength = self._determine_trend(current_price, sma_20, sma_50, sma_200)

        # Find support/resistance levels
        support_levels = self._find_support_levels(data)
        resistance_levels = self._find_resistance_levels(data)

        # Detect patterns
        patterns = self._detect_patterns(data)

        return TechnicalAnalysis(
            ticker=ticker,
            current_price=current_price,
            composite_signal=composite_signal,
            signal_label=signal_label,
            trend=trend,
            trend_strength=trend_strength,
            indicators=indicators,
            signals=signals,
            support_levels=support_levels,
            resistance_levels=resistance_levels,
            patterns=patterns,
        )

    def _fetch_price_data(self, ticker: str, period: str, interval: str) -> pd.DataFrame:
        """
        Fetch historical price data.

        Uses FMP as primary source, falls back to yfinance if FMP fails.

        Args:
            ticker: Stock ticker symbol
            period: Time period (e.g., "1y", "6mo")
            interval: Data interval (e.g., "1d")

        Returns:
            DataFrame with OHLCV data
        """
        cache_key = f"{ticker}_{period}_{interval}"

        # Check cache with TTL
        if cache_key in self._cache:
            cached_data, cached_time = self._cache[cache_key]
            if time.time() - cached_time < PRICE_CACHE_TTL:
                return cached_data
            # Expired, remove from cache
            del self._cache[cache_key]

        # Try FMP first
        df = self._fetch_with_fmp(ticker)
        if not df.empty:
            self._cache[cache_key] = (df, time.time())
            return df

        # Fall back to yfinance
        logger.info(f"FMP failed for {ticker}, falling back to yfinance")
        df = self._fetch_with_yfinance(ticker, period, interval)
        if not df.empty:
            self._cache[cache_key] = (df, time.time())
        return df

    def _fetch_with_fmp(self, ticker: str) -> pd.DataFrame:
        """Fetch historical price data using FMP API."""
        try:
            from src.services.fmp_client import get_fmp_client

            fmp = get_fmp_client()

            if not fmp.is_available:
                logger.warning("FMP not available for technical analysis")
                return pd.DataFrame()

            # Get historical prices from FMP (returns up to 5 years of daily data)
            prices = fmp.get_historical_prices(ticker)

            if not prices:
                return pd.DataFrame()

            # Convert to DataFrame format matching yfinance
            df = pd.DataFrame(prices)

            # FMP returns data in descending order (newest first), so reverse it
            df = df.iloc[::-1].reset_index(drop=True)

            # Rename columns to match expected format
            df = df.rename(
                columns={
                    "open": "Open",
                    "high": "High",
                    "low": "Low",
                    "close": "Close",
                    "volume": "Volume",
                    "date": "Date",
                }
            )

            # Set date as index
            if "Date" in df.columns:
                df["Date"] = pd.to_datetime(df["Date"])
                df = df.set_index("Date")

            return df

        except Exception as e:
            logger.warning(f"FMP failed for {ticker}: {e}")
            return pd.DataFrame()

    def _fetch_with_yfinance(self, ticker: str, period: str, interval: str) -> pd.DataFrame:
        """Fetch historical price data using yfinance (fallback)."""
        try:
            import yfinance as yf

            stock = yf.Ticker(ticker)
            df = stock.history(period=period, interval=interval)

            if df.empty:
                logger.warning(f"yfinance returned no data for {ticker}")
                return pd.DataFrame()

            return df

        except Exception as e:
            logger.error(f"yfinance failed for {ticker}: {e}")
            return pd.DataFrame()

    # ==================== TREND INDICATORS ====================

    def _calculate_sma(self, data: pd.DataFrame, window: int) -> pd.Series:
        """Calculate Simple Moving Average."""
        if len(data) < window:
            return pd.Series()
        return data["Close"].rolling(window=window).mean()

    def _calculate_ema(self, data: pd.DataFrame, window: int) -> pd.Series:
        """Calculate Exponential Moving Average."""
        if len(data) < window:
            return pd.Series()
        return data["Close"].ewm(span=window, adjust=False).mean()

    def _calculate_macd(
        self, data: pd.DataFrame, fast: int = 12, slow: int = 26, signal: int = 9
    ) -> tuple[pd.Series, pd.Series, pd.Series]:
        """Calculate MACD (Moving Average Convergence Divergence)."""
        if len(data) < slow:
            return pd.Series(), pd.Series(), pd.Series()

        ema_fast = data["Close"].ewm(span=fast, adjust=False).mean()
        ema_slow = data["Close"].ewm(span=slow, adjust=False).mean()
        macd_line = ema_fast - ema_slow
        signal_line = macd_line.ewm(span=signal, adjust=False).mean()
        histogram = macd_line - signal_line

        return macd_line, signal_line, histogram

    # ==================== MOMENTUM INDICATORS ====================

    def _calculate_rsi(self, data: pd.DataFrame, window: int = 14) -> pd.Series:
        """Calculate Relative Strength Index."""
        if len(data) < window + 1:
            return pd.Series()

        delta = data["Close"].diff()
        gain = (delta.where(delta > 0, 0)).rolling(window=window).mean()
        loss = (-delta.where(delta < 0, 0)).rolling(window=window).mean()

        rs = gain / loss
        rsi = 100 - (100 / (1 + rs))

        return rsi

    def _calculate_stochastic(
        self, data: pd.DataFrame, k_window: int = 14, d_window: int = 3
    ) -> tuple[pd.Series, pd.Series]:
        """Calculate Stochastic Oscillator."""
        if len(data) < k_window:
            return pd.Series(), pd.Series()

        low_min = data["Low"].rolling(window=k_window).min()
        high_max = data["High"].rolling(window=k_window).max()

        stoch_k = 100 * (data["Close"] - low_min) / (high_max - low_min)
        stoch_d = stoch_k.rolling(window=d_window).mean()

        return stoch_k, stoch_d

    def _calculate_cci(self, data: pd.DataFrame, window: int = 20) -> pd.Series:
        """Calculate Commodity Channel Index."""
        if len(data) < window:
            return pd.Series()

        typical_price = (data["High"] + data["Low"] + data["Close"]) / 3
        sma = typical_price.rolling(window=window).mean()
        mean_deviation = typical_price.rolling(window=window).apply(
            lambda x: np.mean(np.abs(x - x.mean())), raw=True
        )

        cci = (typical_price - sma) / (0.015 * mean_deviation)

        return cci

    def _calculate_williams_r(self, data: pd.DataFrame, window: int = 14) -> pd.Series:
        """Calculate Williams %R."""
        if len(data) < window:
            return pd.Series()

        high_max = data["High"].rolling(window=window).max()
        low_min = data["Low"].rolling(window=window).min()

        williams_r = -100 * (high_max - data["Close"]) / (high_max - low_min)

        return williams_r

    # ==================== VOLATILITY INDICATORS ====================

    def _calculate_bollinger_bands(
        self, data: pd.DataFrame, window: int = 20, num_std: float = 2
    ) -> tuple[pd.Series, pd.Series, pd.Series]:
        """Calculate Bollinger Bands."""
        if len(data) < window:
            return pd.Series(), pd.Series(), pd.Series()

        middle = data["Close"].rolling(window=window).mean()
        std = data["Close"].rolling(window=window).std()

        upper = middle + (std * num_std)
        lower = middle - (std * num_std)

        return upper, middle, lower

    def _calculate_atr(self, data: pd.DataFrame, window: int = 14) -> pd.Series:
        """Calculate Average True Range."""
        if len(data) < window + 1:
            return pd.Series()

        high_low = data["High"] - data["Low"]
        high_close = np.abs(data["High"] - data["Close"].shift())
        low_close = np.abs(data["Low"] - data["Close"].shift())

        true_range = pd.concat([high_low, high_close, low_close], axis=1).max(axis=1)
        atr = true_range.rolling(window=window).mean()

        return atr

    # ==================== VOLUME INDICATORS ====================

    def _calculate_obv(self, data: pd.DataFrame) -> pd.Series:
        """Calculate On-Balance Volume."""
        obv = (np.sign(data["Close"].diff()) * data["Volume"]).fillna(0).cumsum()
        return obv

    # ==================== SIGNAL ANALYSIS ====================

    def _analyze_trend(
        self,
        price: float,
        sma_20: pd.Series,
        sma_50: pd.Series,
        sma_200: pd.Series,
        macd: pd.Series,
        macd_signal: pd.Series,
    ) -> list[TechnicalSignal]:
        """Generate trend-based signals."""
        signals = []

        # SMA crossover signals
        if not sma_20.empty and not sma_50.empty:
            sma_20_val = sma_20.iloc[-1]
            sma_50_val = sma_50.iloc[-1]

            if price > sma_20_val > sma_50_val:
                signals.append(TechnicalSignal("sma_trend", 1.0, "buy", 0.7))
            elif price < sma_20_val < sma_50_val:
                signals.append(TechnicalSignal("sma_trend", -1.0, "sell", 0.7))
            else:
                signals.append(TechnicalSignal("sma_trend", 0.0, "neutral", 0.3))

        # Golden/Death cross
        if not sma_50.empty and not sma_200.empty:
            if sma_50.iloc[-1] > sma_200.iloc[-1] and sma_50.iloc[-2] <= sma_200.iloc[-2]:
                signals.append(TechnicalSignal("golden_cross", 1.0, "buy", 0.9))
            elif sma_50.iloc[-1] < sma_200.iloc[-1] and sma_50.iloc[-2] >= sma_200.iloc[-2]:
                signals.append(TechnicalSignal("death_cross", -1.0, "sell", 0.9))

        # MACD signal
        if not macd.empty and not macd_signal.empty:
            macd_val = macd.iloc[-1]
            signal_val = macd_signal.iloc[-1]

            if macd_val > signal_val:
                strength = min(abs(macd_val - signal_val) / abs(signal_val + 0.001), 1.0)
                signals.append(TechnicalSignal("macd", 1.0, "buy", strength))
            else:
                strength = min(abs(macd_val - signal_val) / abs(signal_val + 0.001), 1.0)
                signals.append(TechnicalSignal("macd", -1.0, "sell", strength))

        return signals

    def _analyze_momentum(
        self,
        rsi: pd.Series,
        stoch_k: pd.Series,
        stoch_d: pd.Series,
        cci: pd.Series,
        williams_r: pd.Series,
    ) -> list[TechnicalSignal]:
        """Generate momentum-based signals."""
        signals = []

        # RSI signals
        if not rsi.empty:
            rsi_val = rsi.iloc[-1]
            if rsi_val < 30:
                signals.append(TechnicalSignal("rsi", 1.0, "buy", 0.8))
            elif rsi_val > 70:
                signals.append(TechnicalSignal("rsi", -1.0, "sell", 0.8))
            else:
                signals.append(TechnicalSignal("rsi", 0.0, "neutral", 0.3))

        # Stochastic signals
        if not stoch_k.empty and not stoch_d.empty:
            k_val = stoch_k.iloc[-1]
            d_val = stoch_d.iloc[-1]

            if k_val < 20 and k_val > d_val:
                signals.append(TechnicalSignal("stochastic", 1.0, "buy", 0.7))
            elif k_val > 80 and k_val < d_val:
                signals.append(TechnicalSignal("stochastic", -1.0, "sell", 0.7))
            else:
                signals.append(TechnicalSignal("stochastic", 0.0, "neutral", 0.3))

        # CCI signals
        if not cci.empty:
            cci_val = cci.iloc[-1]
            if cci_val < -100:
                signals.append(TechnicalSignal("cci", 1.0, "buy", 0.6))
            elif cci_val > 100:
                signals.append(TechnicalSignal("cci", -1.0, "sell", 0.6))
            else:
                signals.append(TechnicalSignal("cci", 0.0, "neutral", 0.3))

        # Williams %R signals
        if not williams_r.empty:
            wr_val = williams_r.iloc[-1]
            if wr_val < -80:
                signals.append(TechnicalSignal("williams_r", 1.0, "buy", 0.6))
            elif wr_val > -20:
                signals.append(TechnicalSignal("williams_r", -1.0, "sell", 0.6))
            else:
                signals.append(TechnicalSignal("williams_r", 0.0, "neutral", 0.3))

        return signals

    def _analyze_volatility(
        self, price: float, bb_upper: pd.Series, bb_lower: pd.Series
    ) -> list[TechnicalSignal]:
        """Generate volatility-based signals."""
        signals = []

        if not bb_upper.empty and not bb_lower.empty:
            upper = bb_upper.iloc[-1]
            lower = bb_lower.iloc[-1]

            # Price near Bollinger Bands
            if price <= lower:
                signals.append(TechnicalSignal("bollinger", 1.0, "buy", 0.7))
            elif price >= upper:
                signals.append(TechnicalSignal("bollinger", -1.0, "sell", 0.7))
            else:
                signals.append(TechnicalSignal("bollinger", 0.0, "neutral", 0.3))

        return signals

    def _analyze_volume(self, data: pd.DataFrame, obv: pd.Series) -> list[TechnicalSignal]:
        """Generate volume-based signals."""
        signals = []

        if not obv.empty and len(obv) > 20:
            obv_sma = obv.rolling(window=20).mean()

            if obv.iloc[-1] > obv_sma.iloc[-1]:
                signals.append(TechnicalSignal("obv", 0.5, "buy", 0.5))
            else:
                signals.append(TechnicalSignal("obv", -0.5, "sell", 0.5))

        return signals

    def _calculate_composite_signal(self, signals: list[TechnicalSignal]) -> float:
        """Calculate weighted composite signal from all indicators."""
        if not signals:
            return 0.0

        weighted_sum = 0.0
        total_weight = 0.0

        for signal in signals:
            weight = signal.strength
            weighted_sum += signal.value * weight
            total_weight += weight

        if total_weight == 0:
            return 0.0

        return weighted_sum / total_weight

    def _get_signal_label(self, signal: float) -> str:
        """Convert numeric signal to label."""
        if signal > 0.5:
            return "strong_buy"
        elif signal > 0.2:
            return "buy"
        elif signal > -0.2:
            return "neutral"
        elif signal > -0.5:
            return "sell"
        else:
            return "strong_sell"

    def _determine_trend(
        self, price: float, sma_20: pd.Series, sma_50: pd.Series, sma_200: pd.Series
    ) -> tuple[str, float]:
        """Determine overall trend and strength."""
        bullish_signals = 0
        total_signals = 0

        if not sma_20.empty:
            total_signals += 1
            if price > sma_20.iloc[-1]:
                bullish_signals += 1

        if not sma_50.empty:
            total_signals += 1
            if price > sma_50.iloc[-1]:
                bullish_signals += 1

        if not sma_200.empty:
            total_signals += 1
            if price > sma_200.iloc[-1]:
                bullish_signals += 1

        if total_signals == 0:
            return "neutral", 0.5

        ratio = bullish_signals / total_signals

        if ratio >= 0.67:
            return "bullish", ratio
        elif ratio <= 0.33:
            return "bearish", 1 - ratio
        else:
            return "neutral", 0.5

    def _find_support_levels(self, data: pd.DataFrame, num_levels: int = 3) -> list[float]:
        """Find support levels from price action (below current price)."""
        if len(data) < 20:
            return []

        current_price = float(data["Close"].iloc[-1])
        lows = data["Low"].rolling(window=5).min()
        support_levels = []

        for i in range(10, len(lows) - 5, 10):
            if lows.iloc[i] == data["Low"].iloc[i - 5 : i + 5].min():
                level = float(lows.iloc[i])
                # Only keep levels below current price (true support)
                if level < current_price * 1.02:
                    support_levels.append(level)

        # Sort descending and take the nearest levels below price
        support_levels = sorted(set(support_levels))[-num_levels:]
        return support_levels

    def _find_resistance_levels(self, data: pd.DataFrame, num_levels: int = 3) -> list[float]:
        """Find resistance levels from price action (above current price)."""
        if len(data) < 20:
            return []

        current_price = float(data["Close"].iloc[-1])
        highs = data["High"].rolling(window=5).max()
        resistance_levels = []

        for i in range(10, len(highs) - 5, 10):
            if highs.iloc[i] == data["High"].iloc[i - 5 : i + 5].max():
                level = float(highs.iloc[i])
                # Only keep levels above current price (true resistance)
                if level > current_price * 0.98:
                    resistance_levels.append(level)

        # Sort ascending and take the nearest levels above price
        resistance_levels = sorted(set(resistance_levels))[:num_levels]
        return resistance_levels

    def _detect_patterns(self, data: pd.DataFrame) -> list[str]:
        """
        Detect chart patterns using local extrema matching.

        Patterns detected:
        - Head & Shoulders / Inverse Head & Shoulders
        - Double Top / Double Bottom
        - Ascending / Descending / Symmetrical Triangle
        - Rising / Falling Wedge
        - Cup & Handle
        - Bull / Bear Flag
        - Uptrend / Downtrend / Consolidation (basic)

        Closes AC-TA-004.
        """
        patterns: list[str] = []

        if len(data) < 50:
            return patterns

        close = data["Close"].values.astype(float)
        high = data["High"].values.astype(float)
        low = data["Low"].values.astype(float)

        # ── Basic trend / consolidation (keep existing) ─────────────
        recent_highs = pd.Series(close).rolling(window=10).max().iloc[-20:]
        if recent_highs.is_monotonic_increasing:
            patterns.append("uptrend")

        recent_lows = pd.Series(close).rolling(window=10).min().iloc[-20:]
        if recent_lows.is_monotonic_decreasing:
            patterns.append("downtrend")

        recent_range = (close[-20:].max() - close[-20:].min()) / close[-20:].mean()
        if recent_range < 0.05:
            patterns.append("consolidation")

        # ── Local extrema detection (for pattern matching) ──────────
        peaks, troughs = self._find_extrema(high, low, order=5)

        if len(peaks) < 2 or len(troughs) < 2:
            return patterns

        # ── Head & Shoulders ────────────────────────────────────────
        if self._is_head_and_shoulders(peaks, troughs, high, close):
            patterns.append("head_and_shoulders")

        if self._is_inverse_head_and_shoulders(peaks, troughs, low, close):
            patterns.append("inverse_head_and_shoulders")

        # ── Double Top / Bottom ─────────────────────────────────────
        if self._is_double_top(peaks, high, close):
            patterns.append("double_top")

        if self._is_double_bottom(troughs, low, close):
            patterns.append("double_bottom")

        # ── Triangles ───────────────────────────────────────────────
        triangle = self._detect_triangle(peaks, troughs, high, low)
        if triangle:
            patterns.append(triangle)

        # ── Wedges ──────────────────────────────────────────────────
        wedge = self._detect_wedge(peaks, troughs, high, low)
        if wedge:
            patterns.append(wedge)

        # ── Cup & Handle ────────────────────────────────────────────
        if self._is_cup_and_handle(close):
            patterns.append("cup_and_handle")

        # ── Flags ───────────────────────────────────────────────────
        flag = self._detect_flag(close, high, low)
        if flag:
            patterns.append(flag)

        return patterns

    # ── Extrema helpers ──────────────────────────────────────────────────

    @staticmethod
    def _find_extrema(
        high: np.ndarray, low: np.ndarray, order: int = 5
    ) -> tuple[list[int], list[int]]:
        """Return indices of local maxima (peaks) and minima (troughs)."""
        peaks: list[int] = []
        troughs: list[int] = []
        n = len(high)
        for i in range(order, n - order):
            if all(high[i] >= high[i - j] for j in range(1, order + 1)) and all(
                high[i] >= high[i + j] for j in range(1, order + 1)
            ):
                peaks.append(i)
            if all(low[i] <= low[i - j] for j in range(1, order + 1)) and all(
                low[i] <= low[i + j] for j in range(1, order + 1)
            ):
                troughs.append(i)
        return peaks, troughs

    # ── Head & Shoulders ─────────────────────────────────────────────

    @staticmethod
    def _is_head_and_shoulders(
        peaks: list[int],
        troughs: list[int],
        high: np.ndarray,
        close: np.ndarray,
    ) -> bool:
        """Detect Head & Shoulders reversal pattern (bearish)."""
        if len(peaks) < 3:
            return False

        # Examine last 3 peaks
        for i in range(len(peaks) - 2):
            p1, p2, p3 = peaks[i], peaks[i + 1], peaks[i + 2]
            h1, h2, h3 = float(high[p1]), float(high[p2]), float(high[p3])

            # Head must be higher than both shoulders
            if h2 <= h1 or h2 <= h3:
                continue
            # Shoulders roughly equal (within 3 %)
            if abs(h1 - h3) / max(h1, h3) > 0.03:
                continue
            # Head at least 2 % above shoulders
            if (h2 - max(h1, h3)) / max(h1, h3) < 0.02:
                continue
            # Price should be near or below neckline
            neckline = min(h1, h3) * 0.98  # approximate neckline
            if float(close[-1]) < neckline:
                return True
        return False

    @staticmethod
    def _is_inverse_head_and_shoulders(
        peaks: list[int],
        troughs: list[int],
        low: np.ndarray,
        close: np.ndarray,
    ) -> bool:
        """Detect Inverse Head & Shoulders (bullish)."""
        if len(troughs) < 3:
            return False

        for i in range(len(troughs) - 2):
            t1, t2, t3 = troughs[i], troughs[i + 1], troughs[i + 2]
            l1, l2, l3 = float(low[t1]), float(low[t2]), float(low[t3])

            # Head (lowest) must be below both shoulders
            if l2 >= l1 or l2 >= l3:
                continue
            # Shoulders roughly equal
            if abs(l1 - l3) / max(l1, l3) > 0.03:
                continue
            # Head at least 2 % below shoulders
            if (min(l1, l3) - l2) / min(l1, l3) < 0.02:
                continue
            # Price should be near or above neckline
            neckline = max(l1, l3) * 1.02
            if float(close[-1]) > neckline:
                return True
        return False

    # ── Double Top / Bottom ──────────────────────────────────────────

    @staticmethod
    def _is_double_top(peaks: list[int], high: np.ndarray, close: np.ndarray) -> bool:
        """Detect double top (bearish reversal)."""
        if len(peaks) < 2:
            return False
        for i in range(len(peaks) - 1):
            p1, p2 = peaks[i], peaks[i + 1]
            h1, h2 = float(high[p1]), float(high[p2])
            # Peaks within 2 % of each other
            if abs(h1 - h2) / max(h1, h2) > 0.02:
                continue
            # At least 10 bars apart
            if p2 - p1 < 10:
                continue
            # Current price below the valley between peaks
            valley = float(np.min(close[p1:p2]))
            if float(close[-1]) < valley:
                return True
        return False

    @staticmethod
    def _is_double_bottom(troughs: list[int], low: np.ndarray, close: np.ndarray) -> bool:
        """Detect double bottom (bullish reversal)."""
        if len(troughs) < 2:
            return False
        for i in range(len(troughs) - 1):
            t1, t2 = troughs[i], troughs[i + 1]
            l1, l2 = float(low[t1]), float(low[t2])
            if abs(l1 - l2) / max(l1, l2) > 0.02:
                continue
            if t2 - t1 < 10:
                continue
            ridge = float(np.max(close[t1:t2]))
            if float(close[-1]) > ridge:
                return True
        return False

    # ── Triangles ────────────────────────────────────────────────────

    @staticmethod
    def _detect_triangle(
        peaks: list[int],
        troughs: list[int],
        high: np.ndarray,
        low: np.ndarray,
    ) -> str | None:
        """Detect ascending, descending, or symmetrical triangle."""
        if len(peaks) < 2 or len(troughs) < 2:
            return None

        # Use last few peaks/troughs for trendline slopes
        recent_peaks = peaks[-3:] if len(peaks) >= 3 else peaks[-2:]
        recent_troughs = troughs[-3:] if len(troughs) >= 3 else troughs[-2:]

        peak_vals = [float(high[p]) for p in recent_peaks]
        trough_vals = [float(low[t]) for t in recent_troughs]

        # Slope of peak trendline
        if len(peak_vals) >= 2:
            peak_slope = (peak_vals[-1] - peak_vals[0]) / max(len(peak_vals), 1)
        else:
            return None

        if len(trough_vals) >= 2:
            trough_slope = (trough_vals[-1] - trough_vals[0]) / max(len(trough_vals), 1)
        else:
            return None

        avg_price = (peak_vals[-1] + trough_vals[-1]) / 2
        if avg_price == 0:
            return None

        # Normalize slopes as % of price
        norm_peak = peak_slope / avg_price
        norm_trough = trough_slope / avg_price

        # Converging: peaks falling, troughs rising → symmetrical
        if norm_peak < -0.001 and norm_trough > 0.001:
            return "symmetrical_triangle"
        # Flat top, rising bottoms → ascending triangle (bullish)
        if abs(norm_peak) < 0.001 and norm_trough > 0.001:
            return "ascending_triangle"
        # Falling tops, flat bottom → descending triangle (bearish)
        if norm_peak < -0.001 and abs(norm_trough) < 0.001:
            return "descending_triangle"

        return None

    # ── Wedges ───────────────────────────────────────────────────────

    @staticmethod
    def _detect_wedge(
        peaks: list[int],
        troughs: list[int],
        high: np.ndarray,
        low: np.ndarray,
    ) -> str | None:
        """Detect rising or falling wedge."""
        if len(peaks) < 2 or len(troughs) < 2:
            return None

        recent_peaks = peaks[-3:] if len(peaks) >= 3 else peaks[-2:]
        recent_troughs = troughs[-3:] if len(troughs) >= 3 else troughs[-2:]

        peak_vals = [float(high[p]) for p in recent_peaks]
        trough_vals = [float(low[t]) for t in recent_troughs]

        if len(peak_vals) < 2 or len(trough_vals) < 2:
            return None

        peak_slope = (peak_vals[-1] - peak_vals[0]) / max(len(peak_vals), 1)
        trough_slope = (trough_vals[-1] - trough_vals[0]) / max(len(trough_vals), 1)

        avg_price = (peak_vals[-1] + trough_vals[-1]) / 2
        if avg_price == 0:
            return None

        norm_peak = peak_slope / avg_price
        norm_trough = trough_slope / avg_price

        # Both rising but converging → rising wedge (bearish)
        if norm_peak > 0.001 and norm_trough > 0.001:
            if norm_trough > norm_peak:  # lower trendline steeper
                return "rising_wedge"
        # Both falling but converging → falling wedge (bullish)
        if norm_peak < -0.001 and norm_trough < -0.001:
            if abs(norm_trough) < abs(norm_peak):  # upper trendline steeper
                return "falling_wedge"

        return None

    # ── Cup & Handle ─────────────────────────────────────────────────

    @staticmethod
    def _is_cup_and_handle(close: np.ndarray) -> bool:
        """
        Detect cup and handle pattern.

        Looks for U-shape recovery with shallow pullback (handle).
        """
        n = len(close)
        if n < 60:
            return False

        # Scan last 60 bars
        segment = close[-60:]
        seg_max = float(np.max(segment))
        seg_min = float(np.min(segment))

        if seg_max == seg_min:
            return False

        # Cup: price drops ≥8 %, recovers near highs
        left_rim = float(segment[0])
        bottom_idx = int(np.argmin(segment[:45]))
        bottom = float(segment[bottom_idx])
        right_area = segment[max(bottom_idx + 5, 40) :]

        if len(right_area) == 0:
            return False

        right_rim = float(np.max(right_area))

        cup_depth = (left_rim - bottom) / left_rim
        if cup_depth < 0.08 or cup_depth > 0.35:
            return False

        # Right rim should recover to within 3 % of left rim
        if right_rim < left_rim * 0.97:
            return False

        # Handle: small pullback (2-8 %) in last 15 bars
        handle = segment[-15:]
        handle_high = float(np.max(handle))
        handle_low = float(np.min(handle))
        handle_depth = (handle_high - handle_low) / handle_high

        if 0.02 <= handle_depth <= 0.08:
            return True

        return False

    # ── Flag patterns ────────────────────────────────────────────────

    @staticmethod
    def _detect_flag(close: np.ndarray, high: np.ndarray, low: np.ndarray) -> str | None:
        """Detect bull flag or bear flag."""
        n = len(close)
        if n < 30:
            return None

        # Pole: strong move in bars [-30:-15]
        pole = close[-30:-15]
        flag_part = close[-15:]

        pole_change = (float(pole[-1]) - float(pole[0])) / float(pole[0])
        flag_change = (float(flag_part[-1]) - float(flag_part[0])) / float(flag_part[0])
        flag_range = (float(np.max(flag_part)) - float(np.min(flag_part))) / float(
            np.mean(flag_part)
        )

        # Bull flag: strong up pole (>5 %), slight pullback in flag (<3 % range)
        if pole_change > 0.05 and flag_change < 0 and flag_range < 0.04:
            return "bull_flag"

        # Bear flag: strong down pole (<-5 %), slight uptick in flag
        if pole_change < -0.05 and flag_change > 0 and flag_range < 0.04:
            return "bear_flag"

        return None

    def _get_empty_analysis(self, ticker: str) -> TechnicalAnalysis:
        """Return empty analysis when data unavailable."""
        return TechnicalAnalysis(
            ticker=ticker,
            current_price=0.0,
            composite_signal=0.0,
            signal_label="neutral",
            trend="neutral",
            trend_strength=0.5,
        )

    async def analyze_async(
        self, ticker: str, period: str = "1y", interval: str = "1d"
    ) -> TechnicalAnalysis:
        """Async wrapper for analyze - runs in thread pool to avoid blocking."""
        import asyncio

        return await asyncio.to_thread(self.analyze, ticker, period, interval)
