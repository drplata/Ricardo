"""
Market Regime Detection

Identifies market regimes (bull, bear, high volatility, etc.)
using statistical methods and Hidden Markov Models.
"""

import warnings
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum

import numpy as np
import pandas as pd

from src.utils.logger import get_logger

logger = get_logger(__name__)

warnings.filterwarnings("ignore")


class MarketRegime(StrEnum):
    """Market regime types."""

    BULL = "bull"  # Strong uptrend, low volatility
    BEAR = "bear"  # Strong downtrend, high volatility
    RECOVERY = "recovery"  # Transitioning from bear to bull
    CORRECTION = "correction"  # Transitioning from bull to bear
    HIGH_VOLATILITY = "high_volatility"  # Uncertain, high vol
    LOW_VOLATILITY = "low_volatility"  # Calm, range-bound
    CRISIS = "crisis"  # Extreme volatility, rapid decline


@dataclass
class RegimeState:
    """Current regime state information."""

    regime: MarketRegime
    probability: float
    start_date: datetime
    duration_days: int

    # Metrics at current regime
    avg_return: float
    volatility: float
    sharpe_ratio: float
    max_drawdown: float

    # Transition probabilities
    likely_next_regime: MarketRegime
    transition_probability: float

    # Recommendations
    recommended_allocation: dict[str, float] = field(default_factory=dict)
    risk_adjustment: float = 1.0


@dataclass
class RegimeHistory:
    """Historical regime analysis."""

    regimes: pd.Series  # Time series of regimes
    probabilities: pd.DataFrame  # Probability of each regime over time
    transitions: pd.DataFrame  # Transition matrix
    regime_stats: dict[MarketRegime, dict[str, float]]  # Stats per regime


class RuleBasedRegimeDetector:
    """
    Rule-based regime detection using technical indicators.

    Simpler but more interpretable than HMM.
    """

    def __init__(
        self,
        trend_lookback: int = 200,
        vol_lookback: int = 21,
        vol_threshold_high: float = 1.5,
        vol_threshold_low: float = 0.7,
    ):
        self.trend_lookback = trend_lookback
        self.vol_lookback = vol_lookback
        self.vol_threshold_high = vol_threshold_high
        self.vol_threshold_low = vol_threshold_low

    def detect_regime(self, data: pd.DataFrame) -> RegimeState:
        """
        Detect current market regime.

        Args:
            data: OHLCV DataFrame with DatetimeIndex

        Returns:
            Current RegimeState
        """
        # Handle multi-level columns
        if isinstance(data.columns, pd.MultiIndex):
            data = data.droplevel(1, axis=1)

        price_col = "Close" if "Close" in data.columns else data.columns[0]
        prices = data[price_col]
        returns = prices.pct_change().dropna()

        if len(returns) < self.trend_lookback:
            raise ValueError(f"Need at least {self.trend_lookback} data points")

        # Calculate indicators
        current_price = prices.iloc[-1]
        ma_200 = prices.rolling(min(200, len(prices) - 1)).mean().iloc[-1]
        ma_50 = prices.rolling(min(50, len(prices) - 1)).mean().iloc[-1]
        _ma_20 = prices.rolling(20).mean().iloc[-1]

        # Trend metrics
        price_vs_ma200 = current_price / ma_200 - 1
        price_vs_ma50 = current_price / ma_50 - 1
        ma_50_vs_200 = ma_50 / ma_200 - 1

        # Volatility metrics
        current_vol = returns.tail(self.vol_lookback).std() * np.sqrt(252)
        historical_vol = returns.std() * np.sqrt(252)
        vol_ratio = current_vol / historical_vol

        # Momentum
        momentum_1m = (prices.iloc[-1] / prices.iloc[-21] - 1) if len(prices) >= 21 else 0
        momentum_3m = (prices.iloc[-1] / prices.iloc[-63] - 1) if len(prices) >= 63 else 0

        # Drawdown
        rolling_max = prices.rolling(252, min_periods=1).max()
        drawdown = (prices - rolling_max) / rolling_max
        current_dd = drawdown.iloc[-1]
        max_dd = drawdown.min()

        # Determine regime
        regime = self._classify_regime(
            price_vs_ma200,
            price_vs_ma50,
            ma_50_vs_200,
            vol_ratio,
            momentum_1m,
            momentum_3m,
            current_dd,
        )

        # Find regime start
        regime_start, duration = self._find_regime_start(data, regime)

        # Calculate regime statistics
        regime_returns = returns.tail(duration)
        avg_return = regime_returns.mean() * 252
        sharpe = (
            avg_return / (regime_returns.std() * np.sqrt(252)) if len(regime_returns) > 1 else 0
        )

        # Get recommended allocation
        allocation, risk_adj = self._get_regime_allocation(regime, vol_ratio)

        # Predict next regime
        next_regime, trans_prob = self._predict_next_regime(
            regime, momentum_1m, vol_ratio, current_dd
        )

        return RegimeState(
            regime=regime,
            probability=0.8,  # Confidence estimate
            start_date=regime_start,
            duration_days=duration,
            avg_return=avg_return,
            volatility=current_vol,
            sharpe_ratio=sharpe,
            max_drawdown=abs(max_dd),
            likely_next_regime=next_regime,
            transition_probability=trans_prob,
            recommended_allocation=allocation,
            risk_adjustment=risk_adj,
        )

    def _classify_regime(
        self,
        price_vs_ma200: float,
        price_vs_ma50: float,
        ma_50_vs_200: float,
        vol_ratio: float,
        momentum_1m: float,
        momentum_3m: float,
        drawdown: float,
    ) -> MarketRegime:
        """Classify regime based on indicators."""

        # Crisis: Sharp decline with extreme volatility
        if drawdown < -0.20 and vol_ratio > 2.0:
            return MarketRegime.CRISIS

        # Bear market: Below MAs with negative momentum
        if price_vs_ma200 < -0.05 and price_vs_ma50 < 0 and momentum_3m < -0.10:
            if vol_ratio > self.vol_threshold_high:
                return MarketRegime.BEAR
            return MarketRegime.CORRECTION

        # Bull market: Above MAs with positive momentum
        if price_vs_ma200 > 0.05 and ma_50_vs_200 > 0 and momentum_3m > 0.05:
            if vol_ratio < self.vol_threshold_low:
                return MarketRegime.BULL
            return MarketRegime.BULL

        # Recovery: Coming off lows
        if price_vs_ma200 < 0 and momentum_1m > 0.05 and momentum_3m > 0:
            return MarketRegime.RECOVERY

        # Correction: Coming off highs
        if price_vs_ma200 > 0 and momentum_1m < -0.03:
            return MarketRegime.CORRECTION

        # Volatility-based
        if vol_ratio > self.vol_threshold_high:
            return MarketRegime.HIGH_VOLATILITY

        if vol_ratio < self.vol_threshold_low:
            return MarketRegime.LOW_VOLATILITY

        # Default based on trend
        if price_vs_ma200 > 0:
            return MarketRegime.BULL
        else:
            return MarketRegime.BEAR

    def _find_regime_start(
        self, data: pd.DataFrame, current_regime: MarketRegime
    ) -> tuple[datetime, int]:
        """Find when current regime started."""
        # Simplified: look for regime change in last 252 days
        lookback = min(252, len(data) - 1)

        for i in range(1, lookback):
            # Check if regime was different i days ago
            # This is simplified - full implementation would re-run detection
            pass

        # Default to 30 days if can't determine
        duration = 30
        start_date = data.index[-duration] if len(data) >= duration else data.index[0]

        return start_date, duration

    def _get_regime_allocation(
        self, regime: MarketRegime, vol_ratio: float
    ) -> tuple[dict[str, float], float]:
        """Get recommended allocation for regime."""
        allocations = {
            MarketRegime.BULL: {
                "equities": 0.70,
                "bonds": 0.20,
                "cash": 0.05,
                "alternatives": 0.05,
            },
            MarketRegime.BEAR: {
                "equities": 0.30,
                "bonds": 0.40,
                "cash": 0.20,
                "alternatives": 0.10,
            },
            MarketRegime.RECOVERY: {
                "equities": 0.55,
                "bonds": 0.30,
                "cash": 0.10,
                "alternatives": 0.05,
            },
            MarketRegime.CORRECTION: {
                "equities": 0.45,
                "bonds": 0.35,
                "cash": 0.15,
                "alternatives": 0.05,
            },
            MarketRegime.HIGH_VOLATILITY: {
                "equities": 0.40,
                "bonds": 0.30,
                "cash": 0.20,
                "alternatives": 0.10,
            },
            MarketRegime.LOW_VOLATILITY: {
                "equities": 0.60,
                "bonds": 0.30,
                "cash": 0.05,
                "alternatives": 0.05,
            },
            MarketRegime.CRISIS: {
                "equities": 0.20,
                "bonds": 0.30,
                "cash": 0.40,
                "alternatives": 0.10,
            },
        }

        risk_adjustments = {
            MarketRegime.BULL: 1.0,
            MarketRegime.BEAR: 0.6,
            MarketRegime.RECOVERY: 0.8,
            MarketRegime.CORRECTION: 0.7,
            MarketRegime.HIGH_VOLATILITY: 0.5,
            MarketRegime.LOW_VOLATILITY: 1.1,
            MarketRegime.CRISIS: 0.3,
        }

        return allocations[regime], risk_adjustments[regime]

    def _predict_next_regime(
        self, current: MarketRegime, momentum: float, vol_ratio: float, drawdown: float
    ) -> tuple[MarketRegime, float]:
        """Predict most likely next regime."""
        # Simplified transition logic
        transitions = {
            MarketRegime.BULL: (MarketRegime.CORRECTION, 0.15),
            MarketRegime.BEAR: (MarketRegime.RECOVERY, 0.20),
            MarketRegime.RECOVERY: (MarketRegime.BULL, 0.40),
            MarketRegime.CORRECTION: (MarketRegime.BEAR, 0.30),
            MarketRegime.HIGH_VOLATILITY: (MarketRegime.LOW_VOLATILITY, 0.25),
            MarketRegime.LOW_VOLATILITY: (MarketRegime.BULL, 0.30),
            MarketRegime.CRISIS: (MarketRegime.RECOVERY, 0.35),
        }

        return transitions.get(current, (MarketRegime.BULL, 0.20))

    def get_regime_history(self, data: pd.DataFrame, window: int = 63) -> RegimeHistory:
        """
        Calculate historical regime classification.

        Args:
            data: OHLCV DataFrame
            window: Rolling window for regime detection

        Returns:
            RegimeHistory with full analysis
        """
        regimes = []
        dates = []

        for i in range(window, len(data)):
            subset = data.iloc[max(0, i - 252) : i + 1]
            try:
                state = self.detect_regime(subset)
                regimes.append(state.regime.value)
                dates.append(data.index[i])
            except Exception:
                regimes.append(None)
                dates.append(data.index[i])

        regime_series = pd.Series(regimes, index=dates)

        # Calculate transition matrix
        transitions = self._calculate_transitions(regime_series.dropna())

        # Calculate stats per regime
        regime_stats = self._calculate_regime_stats(data, regime_series)

        return RegimeHistory(
            regimes=regime_series,
            probabilities=pd.DataFrame(),  # Would need HMM for probabilities
            transitions=transitions,
            regime_stats=regime_stats,
        )

    def _calculate_transitions(self, regimes: pd.Series) -> pd.DataFrame:
        """Calculate regime transition matrix."""
        regime_values = [r.value if hasattr(r, "value") else r for r in MarketRegime]
        matrix = pd.DataFrame(0, index=regime_values, columns=regime_values, dtype=float)

        for i in range(len(regimes) - 1):
            from_regime = regimes.iloc[i]
            to_regime = regimes.iloc[i + 1]
            if from_regime and to_regime:
                matrix.loc[from_regime, to_regime] += 1

        # Normalize rows
        row_sums = matrix.sum(axis=1)
        matrix = matrix.div(row_sums, axis=0).fillna(0)

        return matrix

    def _calculate_regime_stats(
        self, data: pd.DataFrame, regimes: pd.Series
    ) -> dict[MarketRegime, dict[str, float]]:
        """Calculate statistics for each regime."""
        if isinstance(data.columns, pd.MultiIndex):
            data = data.droplevel(1, axis=1)

        price_col = "Close" if "Close" in data.columns else data.columns[0]
        returns = data[price_col].pct_change()

        stats = {}

        for regime in MarketRegime:
            mask = regimes == regime.value
            if not mask.any():
                continue

            regime_dates = mask[mask].index
            regime_returns = returns.reindex(regime_dates).dropna()

            if len(regime_returns) == 0:
                continue

            avg_ret = regime_returns.mean() * 252
            vol = regime_returns.std() * np.sqrt(252)
            sharpe = avg_ret / vol if vol > 0 else 0

            stats[regime] = {
                "avg_return": avg_ret,
                "volatility": vol,
                "sharpe_ratio": sharpe,
                "days_in_regime": len(regime_returns),
                "pct_of_time": len(regime_returns) / len(returns),
            }

        return stats


class MacroEnrichedRegimeDetector(RuleBasedRegimeDetector):
    """Rule-based regime detection enriched with macro-economic signals.

    When a ``MacroDataService`` is provided the detector cross-references
    the purely price-based classification with macro indicators (VIX,
    yield curve spread, credit spreads, recession probability) to either
    **confirm** or **contest** the price regime.  This produces a
    ``confidence`` value that is more informative than the parent class's
    fixed 0.80.

    *Backwards compatible* — when ``macro_service`` is ``None`` this
    behaves identically to :class:`RuleBasedRegimeDetector`.
    """

    # Macro signals and which price-regimes they support
    _BEARISH_REGIMES = {MarketRegime.BEAR, MarketRegime.CRISIS, MarketRegime.CORRECTION}
    _BULLISH_REGIMES = {MarketRegime.BULL, MarketRegime.RECOVERY, MarketRegime.LOW_VOLATILITY}

    def __init__(
        self,
        macro_service: object | None = None,
        *,
        trend_lookback: int = 200,
        vol_lookback: int = 21,
        vol_threshold_high: float = 1.5,
        vol_threshold_low: float = 0.7,
    ) -> None:
        super().__init__(
            trend_lookback=trend_lookback,
            vol_lookback=vol_lookback,
            vol_threshold_high=vol_threshold_high,
            vol_threshold_low=vol_threshold_low,
        )
        self._macro = macro_service

    # ── Override ─────────────────────────────────────────────────────

    def detect_regime(self, data: pd.DataFrame) -> RegimeState:
        """Detect regime then adjust confidence using macro signals."""
        state = super().detect_regime(data)

        if self._macro is None:
            return state

        try:
            macro_conf = self._macro_confidence(state.regime)
        except Exception as exc:
            logger.debug("Macro confidence computation skipped: %s", exc)
            return state

        # Blend: 60% price confidence, 40% macro confidence
        blended = 0.60 * state.probability + 0.40 * macro_conf
        blended = round(min(max(blended, 0.0), 1.0), 2)

        return RegimeState(
            regime=state.regime,
            probability=blended,
            start_date=state.start_date,
            duration_days=state.duration_days,
            avg_return=state.avg_return,
            volatility=state.volatility,
            sharpe_ratio=state.sharpe_ratio,
            max_drawdown=state.max_drawdown,
            likely_next_regime=state.likely_next_regime,
            transition_probability=state.transition_probability,
            recommended_allocation=state.recommended_allocation,
            risk_adjustment=state.risk_adjustment,
        )

    # ── Helpers ──────────────────────────────────────────────────────

    @staticmethod
    def _vote_signal(
        value: object,
        *,
        bearish_thresh: float,
        bullish_thresh: float,
        bearish_above: bool,
        is_bullish: bool,
        is_bearish: bool,
    ) -> tuple[int, int, int]:
        """Return (total, votes_for, votes_against) for a single macro signal."""
        if not isinstance(value, int | float):
            return (0, 0, 0)
        # Determine if signal is risk-on or risk-off
        is_risk_off = value > bearish_thresh if bearish_above else value < bearish_thresh
        is_risk_on = value < bullish_thresh if bearish_above else value > bullish_thresh
        v_for = int((is_risk_off and is_bearish) or (is_risk_on and is_bullish))
        v_against = int((is_risk_off and is_bullish) or (is_risk_on and is_bearish))
        return (1, v_for, v_against)

    def _macro_confidence(self, price_regime: MarketRegime) -> float:
        """Score how well macro indicators support the price-based regime.

        Returns a value in [0.0, 1.0]:
        * 1.0 → macro signals fully confirm the price regime
        * 0.5 → neutral / mixed signals
        * 0.0 → macro signals fully contradict the price regime
        """
        snapshot = self._macro.get_macro_snapshot()  # type: ignore[union-attr]
        is_bull = price_regime in self._BULLISH_REGIMES
        is_bear = price_regime in self._BEARISH_REGIMES

        # Each signal: (value, bearish_thresh, bullish_thresh, bearish_above)
        signals = [
            (snapshot.get("vix"), 25, 18, True),
            (snapshot.get("yield_spread"), 0, 0.5, False),
            (snapshot.get("credit_spread"), 5.0, 3.5, True),
            (snapshot.get("recession_probability"), 50, 20, True),
        ]

        total = votes_for = votes_against = 0
        for val, b_thresh, bu_thresh, b_above in signals:
            t, vf, va = self._vote_signal(
                val,
                bearish_thresh=b_thresh,
                bullish_thresh=bu_thresh,
                bearish_above=b_above,
                is_bullish=is_bull,
                is_bearish=is_bear,
            )
            total += t
            votes_for += vf
            votes_against += va

        if total == 0:
            return 0.5  # neutral

        # Net agreement: range [-1, +1] → mapped to [0, 1]
        net = (votes_for - votes_against) / total
        return 0.5 + 0.5 * net


class HMMRegimeDetector:
    """
    Hidden Markov Model based regime detection.

    More sophisticated but requires hmmlearn library.
    """

    def __init__(self, n_regimes: int = 4):
        self.n_regimes = n_regimes
        self.model = None
        self._regime_mapping: dict[int, MarketRegime] = {}

    def fit(self, data: pd.DataFrame) -> "HMMRegimeDetector":
        """
        Fit HMM model to historical data.

        Args:
            data: OHLCV DataFrame

        Returns:
            self
        """
        try:
            from hmmlearn.hmm import GaussianHMM
        except ImportError:
            logger.warning("hmmlearn not installed, using rule-based detection")
            return self

        # Prepare features
        if isinstance(data.columns, pd.MultiIndex):
            data = data.droplevel(1, axis=1)

        price_col = "Close" if "Close" in data.columns else data.columns[0]
        returns = data[price_col].pct_change().dropna()

        # Features: return, volatility
        features = pd.DataFrame(
            {"return": returns, "volatility": returns.rolling(21).std()}
        ).dropna()

        X = features.values.reshape(-1, 2)

        # Fit HMM
        self.model = GaussianHMM(
            n_components=self.n_regimes, covariance_type="full", n_iter=100, random_state=42
        )
        self.model.fit(X)

        # Map states to regimes
        self._map_states_to_regimes(X)

        return self

    def _map_states_to_regimes(self, X: np.ndarray):
        """Map HMM states to meaningful regime labels."""
        # Get state characteristics
        state_means = self.model.means_

        # Sort by mean return
        state_order = np.argsort(state_means[:, 0])  # Column 0 is return

        regime_labels = [
            MarketRegime.BEAR,
            MarketRegime.CORRECTION,
            MarketRegime.RECOVERY,
            MarketRegime.BULL,
        ][: self.n_regimes]

        self._regime_mapping = {state_order[i]: regime_labels[i] for i in range(self.n_regimes)}

    def predict(self, data: pd.DataFrame) -> pd.Series:
        """
        Predict regimes for data.

        Args:
            data: OHLCV DataFrame

        Returns:
            Series of regime predictions
        """
        if self.model is None:
            raise ValueError("Model not fitted. Call fit() first.")

        if isinstance(data.columns, pd.MultiIndex):
            data = data.droplevel(1, axis=1)

        price_col = "Close" if "Close" in data.columns else data.columns[0]
        returns = data[price_col].pct_change().dropna()

        features = pd.DataFrame(
            {"return": returns, "volatility": returns.rolling(21).std()}
        ).dropna()

        X = features.values.reshape(-1, 2)
        states = self.model.predict(X)

        regimes = [self._regime_mapping.get(s, MarketRegime.BULL) for s in states]

        return pd.Series(regimes, index=features.index)


# ============================================================================
# SMOLAGENTS TOOLS
# ============================================================================

from smolagents import tool


@tool
def detect_market_regime(ticker: str = "SPY", lookback_days: int = 500) -> str:
    """
    Detect the current market regime for a ticker or index.

    Args:
        ticker: Stock/ETF ticker (default SPY for broad market)
        lookback_days: Days of history for analysis

    Returns:
        Detailed regime analysis with recommendations
    """
    import yfinance as yf

    end_date = datetime.now(UTC)
    start_date = end_date - timedelta(days=lookback_days)

    data = yf.download(ticker, start=start_date, end=end_date, progress=False)
    if data.empty:
        return f"No data found for {ticker}"

    detector = RuleBasedRegimeDetector()

    try:
        state = detector.detect_regime(data)
    except Exception as e:
        return f"Regime detection failed: {e}"

    # Format output
    lines = [
        f"# Market Regime Analysis: {ticker}",
        "",
        f"## Current Regime: **{state.regime.value.upper()}**",
        f"**Confidence:** {state.probability:.0%}",
        f"**Duration:** {state.duration_days} days (since {state.start_date.strftime('%Y-%m-%d')})",
        "",
        "## Regime Metrics",
        f"- Annualized Return: {state.avg_return:.1%}",
        f"- Annualized Volatility: {state.volatility:.1%}",
        f"- Sharpe Ratio: {state.sharpe_ratio:.2f}",
        f"- Max Drawdown: {state.max_drawdown:.1%}",
        "",
        "## Regime Transition",
        f"**Most Likely Next Regime:** {state.likely_next_regime.value}",
        f"**Transition Probability:** {state.transition_probability:.0%}",
        "",
        "## Recommended Asset Allocation",
        "| Asset Class | Weight |",
        "|-------------|--------|",
    ]

    for asset, weight in state.recommended_allocation.items():
        lines.append(f"| {asset.title()} | {weight:.0%} |")

    lines.extend(
        [
            "",
            f"**Risk Adjustment Factor:** {state.risk_adjustment:.2f}",
            "",
            "## Regime Descriptions",
            "- **BULL**: Strong uptrend, low volatility - favor equities",
            "- **BEAR**: Downtrend, high volatility - favor bonds/cash",
            "- **RECOVERY**: Transitioning from bear to bull - gradually add risk",
            "- **CORRECTION**: Pullback in uptrend - reduce risk",
            "- **HIGH_VOL**: Uncertain, choppy - reduce position sizes",
            "- **LOW_VOL**: Calm, range-bound - consider option strategies",
            "- **CRISIS**: Extreme decline - capital preservation priority",
        ]
    )

    return "\n".join(lines)


@tool
def get_regime_history(ticker: str = "SPY", years: int = 5) -> str:
    """
    Get historical regime analysis with statistics.

    Args:
        ticker: Stock/ETF ticker
        years: Years of history to analyze

    Returns:
        Historical regime statistics
    """
    import yfinance as yf

    end_date = datetime.now(UTC)
    start_date = end_date - timedelta(days=years * 365)

    data = yf.download(ticker, start=start_date, end=end_date, progress=False)
    if data.empty:
        return f"No data found for {ticker}"

    detector = RuleBasedRegimeDetector()
    history = detector.get_regime_history(data)

    lines = [
        f"# Historical Regime Analysis: {ticker}",
        f"**Period:** {years} years",
        "",
        "## Regime Statistics",
        "| Regime | % Time | Ann. Return | Volatility | Sharpe |",
        "|--------|--------|-------------|------------|--------|",
    ]

    for regime, stats in history.regime_stats.items():
        lines.append(
            f"| {regime.value} | {stats['pct_of_time']:.1%} | "
            f"{stats['avg_return']:.1%} | {stats['volatility']:.1%} | "
            f"{stats['sharpe_ratio']:.2f} |"
        )

    lines.extend(
        [
            "",
            "## Regime Transition Matrix",
            "Probability of transitioning from row to column regime:",
            "",
            history.transitions.to_markdown(),
        ]
    )

    return "\n".join(lines)


@tool
def get_regime_based_strategy() -> str:
    """
    Get regime-based investment strategy recommendations.

    Returns:
        Strategy guide for each regime
    """
    return """
# Regime-Based Investment Strategies

## BULL MARKET
**Characteristics:** Strong uptrend, low volatility, positive momentum
**Strategy:**
- Overweight equities (60-80%)
- Use momentum strategies
- Maintain minimal cash
- Consider growth over value
- Use leverage cautiously

## BEAR MARKET
**Characteristics:** Downtrend, high volatility, negative momentum
**Strategy:**
- Underweight equities (20-40%)
- Increase bond allocation
- Hold more cash (15-25%)
- Focus on defensive sectors (utilities, healthcare)
- Consider inverse ETFs or puts for hedging

## RECOVERY
**Characteristics:** Bottoming process, improving momentum
**Strategy:**
- Gradually increase equity exposure
- Focus on quality growth
- Consider small caps (historically outperform in recovery)
- Reduce defensive positions

## CORRECTION
**Characteristics:** Pullback in uptrend
**Strategy:**
- Modestly reduce equity exposure
- Increase quality focus
- Consider adding on dips
- Tighten stop losses

## HIGH VOLATILITY
**Characteristics:** Choppy, uncertain direction
**Strategy:**
- Reduce position sizes by 30-50%
- Use options for hedging
- Widen stop losses
- Consider volatility strategies (straddles)

## LOW VOLATILITY
**Characteristics:** Calm, range-bound
**Strategy:**
- Can increase position sizes
- Sell options premium
- Consider mean reversion strategies
- Watch for breakout signals

## CRISIS
**Characteristics:** Extreme decline, panic selling
**Strategy:**
- Capital preservation is priority
- Hold 30-50% cash
- Only highest quality bonds
- Prepare shopping list for recovery
- Avoid panic selling at lows

## Implementation Tips
1. Don't overreact to short-term regime changes
2. Gradual transitions (25% adjustment per week)
3. Combine with fundamental analysis
4. Monitor regime confidence levels
5. Use multiple timeframes for confirmation
"""
