"""
Tests for Regime Detection
"""

from datetime import datetime

import numpy as np
import pandas as pd
import pytest

from src.models.regime_detection import (
    MarketRegime,
    RegimeHistory,
    RegimeState,
    RuleBasedRegimeDetector,
)


class TestMarketRegimeEnum:
    """Tests for MarketRegime enum."""

    def test_regime_values(self):
        assert MarketRegime.BULL == "bull"
        assert MarketRegime.BEAR == "bear"
        assert MarketRegime.RECOVERY == "recovery"
        assert MarketRegime.CORRECTION == "correction"
        assert MarketRegime.HIGH_VOLATILITY == "high_volatility"
        assert MarketRegime.LOW_VOLATILITY == "low_volatility"
        assert MarketRegime.CRISIS == "crisis"


class TestRegimeState:
    """Tests for RegimeState dataclass."""

    def test_regime_state_creation(self):
        state = RegimeState(
            regime=MarketRegime.BULL,
            probability=0.85,
            start_date=datetime(2023, 1, 1),
            duration_days=90,
            avg_return=0.12,
            volatility=0.15,
            sharpe_ratio=0.8,
            max_drawdown=0.08,
            likely_next_regime=MarketRegime.CORRECTION,
            transition_probability=0.15,
            recommended_allocation={"equities": 0.7, "bonds": 0.2, "cash": 0.1},
            risk_adjustment=1.0,
        )

        assert state.regime == MarketRegime.BULL
        assert state.probability == 0.85
        assert state.duration_days == 90


class TestRuleBasedRegimeDetector:
    """Tests for RuleBasedRegimeDetector."""

    @pytest.fixture
    def detector(self):
        return RuleBasedRegimeDetector()

    @pytest.fixture
    def bull_market_data(self):
        """Create data for a bull market scenario."""
        dates = pd.date_range(start="2022-01-01", periods=300, freq="B")
        np.random.seed(42)

        # Strong uptrend with low volatility
        returns = np.random.normal(0.001, 0.008, 300)  # Positive drift, low vol
        prices = 100 * (1 + returns).cumprod()

        return pd.DataFrame(
            {
                "Open": prices * 0.995,
                "High": prices * 1.01,
                "Low": prices * 0.99,
                "Close": prices,
                "Volume": np.random.randint(1000000, 5000000, 300),
            },
            index=dates,
        )

    @pytest.fixture
    def bear_market_data(self):
        """Create data for a bear market scenario."""
        dates = pd.date_range(start="2022-01-01", periods=300, freq="B")
        np.random.seed(42)

        # Strong downtrend with high volatility
        returns = np.random.normal(-0.002, 0.02, 300)  # Negative drift, high vol
        prices = 100 * (1 + returns).cumprod()

        return pd.DataFrame(
            {
                "Open": prices * 1.005,
                "High": prices * 1.02,
                "Low": prices * 0.98,
                "Close": prices,
                "Volume": np.random.randint(1000000, 5000000, 300),
            },
            index=dates,
        )

    @pytest.fixture
    def high_vol_data(self):
        """Create data for high volatility scenario."""
        dates = pd.date_range(start="2022-01-01", periods=300, freq="B")
        np.random.seed(42)

        # Sideways with high volatility
        returns = np.random.normal(0.0, 0.025, 300)  # No trend, high vol
        prices = 100 * (1 + returns).cumprod()

        return pd.DataFrame(
            {
                "Open": prices * 0.99,
                "High": prices * 1.03,
                "Low": prices * 0.97,
                "Close": prices,
                "Volume": np.random.randint(1000000, 5000000, 300),
            },
            index=dates,
        )

    def test_detector_initialization(self, detector):
        assert detector.trend_lookback == 200
        assert detector.vol_lookback == 21
        assert detector.vol_threshold_high == 1.5
        assert detector.vol_threshold_low == 0.7

    def test_detect_bull_regime(self, detector, bull_market_data):
        state = detector.detect_regime(bull_market_data)

        assert isinstance(state, RegimeState)
        assert state.regime in [
            MarketRegime.BULL,
            MarketRegime.LOW_VOLATILITY,
            MarketRegime.RECOVERY,
        ]
        assert state.probability > 0
        assert state.recommended_allocation is not None

    def test_detect_bear_regime(self, detector, bear_market_data):
        state = detector.detect_regime(bear_market_data)

        assert isinstance(state, RegimeState)
        # Should detect bear-ish conditions
        assert state.regime in [
            MarketRegime.BEAR,
            MarketRegime.CORRECTION,
            MarketRegime.HIGH_VOLATILITY,
            MarketRegime.CRISIS,
        ]

    def test_detect_high_volatility_regime(self, detector, high_vol_data):
        state = detector.detect_regime(high_vol_data)

        assert isinstance(state, RegimeState)
        # High vol data should show elevated volatility
        assert state.volatility > 0

    def test_regime_recommendations(self, detector, bull_market_data):
        state = detector.detect_regime(bull_market_data)

        # Check allocation structure
        assert "equities" in state.recommended_allocation
        assert "bonds" in state.recommended_allocation
        assert "cash" in state.recommended_allocation

        # Allocations should sum to 1
        total = sum(state.recommended_allocation.values())
        assert abs(total - 1.0) < 0.01

    def test_risk_adjustment_factor(self, detector, bull_market_data):
        state = detector.detect_regime(bull_market_data)

        # Risk adjustment should be positive
        assert state.risk_adjustment > 0
        assert state.risk_adjustment <= 1.5  # Reasonable range

    def test_transition_prediction(self, detector, bull_market_data):
        state = detector.detect_regime(bull_market_data)

        assert state.likely_next_regime is not None
        assert isinstance(state.likely_next_regime, MarketRegime)
        assert 0 <= state.transition_probability <= 1

    def test_insufficient_data_raises_error(self, detector):
        short_data = pd.DataFrame(
            {"Close": [100, 101, 102]}, index=pd.date_range("2023-01-01", periods=3)
        )

        with pytest.raises(ValueError, match="at least"):
            detector.detect_regime(short_data)


class TestRegimeHistory:
    """Tests for regime history analysis."""

    @pytest.fixture
    def detector(self):
        return RuleBasedRegimeDetector()

    @pytest.fixture
    def long_term_data(self):
        """Create multi-year data with different regimes."""
        dates = pd.date_range(start="2020-01-01", periods=750, freq="B")
        np.random.seed(42)

        # Create varying market conditions
        prices = [100]
        for i in range(1, 750):
            if i < 250:  # Bull market
                ret = np.random.normal(0.001, 0.01)
            elif i < 400:  # Correction
                ret = np.random.normal(-0.001, 0.015)
            elif i < 500:  # Recovery
                ret = np.random.normal(0.0015, 0.012)
            else:  # Bull continues
                ret = np.random.normal(0.0008, 0.01)
            prices.append(prices[-1] * (1 + ret))

        return pd.DataFrame({"Close": prices}, index=dates)

    def test_get_regime_history(self, detector, long_term_data):
        history = detector.get_regime_history(long_term_data, window=63)

        assert isinstance(history, RegimeHistory)
        assert len(history.regimes) > 0
        assert history.regime_stats is not None

    def test_transition_matrix(self, detector, long_term_data):
        history = detector.get_regime_history(long_term_data)

        # Transition matrix should be a DataFrame
        assert isinstance(history.transitions, pd.DataFrame)

        # Rows should sum to approximately 1 (or 0 if no transitions from that state)
        row_sums = history.transitions.sum(axis=1)
        for sum_val in row_sums:
            assert sum_val == 0 or abs(sum_val - 1.0) < 0.01

    def test_regime_stats_calculation(self, detector, long_term_data):
        history = detector.get_regime_history(long_term_data)

        # Should have stats for at least one regime
        assert len(history.regime_stats) > 0

        # Check stat structure for each regime
        for regime, stats in history.regime_stats.items():
            assert "avg_return" in stats
            assert "volatility" in stats
            assert "sharpe_ratio" in stats
            assert "days_in_regime" in stats


class TestRegimeAllocations:
    """Tests for regime-based allocation recommendations."""

    @pytest.fixture
    def detector(self):
        return RuleBasedRegimeDetector()

    def test_bull_allocation_favors_equities(self, detector):
        alloc, risk_adj = detector._get_regime_allocation(MarketRegime.BULL, 1.0)

        assert alloc["equities"] >= 0.6
        assert risk_adj >= 1.0

    def test_bear_allocation_favors_safety(self, detector):
        alloc, risk_adj = detector._get_regime_allocation(MarketRegime.BEAR, 1.5)

        assert alloc["equities"] <= 0.4
        assert alloc["cash"] + alloc["bonds"] >= 0.5
        assert risk_adj < 1.0

    def test_crisis_allocation_preserves_capital(self, detector):
        alloc, risk_adj = detector._get_regime_allocation(MarketRegime.CRISIS, 2.0)

        assert alloc["equities"] <= 0.3
        assert alloc["cash"] >= 0.3
        assert risk_adj < 0.5
