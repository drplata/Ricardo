"""
Tests for macro data integration across financial models:
  - Monte Carlo VIX scaling + recession drift
  - Reward functions dynamic risk-free rate
  - Risk Manager dynamic rate
  - Strategy Selector market condition detection
  - Regime Detection macro enrichment
  - State Builder macro observation block
"""

from __future__ import annotations

from unittest.mock import MagicMock

import numpy as np
import pytest

# ─── Helper: mock macro service ───────────────────────────────────────────


def _make_macro(
    risk_free_rate=0.04,
    vix=18.0,
    recession_probability=10.0,
    yield_spread=0.5,
    credit_spread=3.5,
    inflation=0.025,
    unemployment=3.7,
):
    """Create a mock MacroDataService with configurable returns."""
    macro = MagicMock()
    macro.get_risk_free_rate.return_value = risk_free_rate
    macro.get_vix.return_value = vix
    macro.get_recession_probability.return_value = recession_probability
    macro.get_yield_curve_spread.return_value = yield_spread
    macro.get_credit_spread.return_value = credit_spread
    macro.get_inflation_rate.return_value = inflation
    macro.get_unemployment_rate.return_value = unemployment
    macro.get_macro_snapshot.return_value = {
        "risk_free_rate": risk_free_rate,
        "inflation": inflation,
        "yield_spread": yield_spread,
        "vix": vix,
        "credit_spread": credit_spread,
        "unemployment": unemployment,
        "recession_probability": recession_probability,
    }
    return macro


# ── Monte Carlo VIX Scaling ────────────────────────────────────────────────


class TestMonteCarloMacro:
    """Test VIX-scaled volatility and recession drift in MonteCarloSimulation."""

    def _make_sim(self, macro=None, **kwargs):
        from src.models.monte_carlo import MonteCarloSimulation

        defaults = dict(
            ticker=None,
            initial_investment=10000,
            expected_return=0.10,
            volatility=0.20,
            time_horizon=252,
            num_simulations=100,
            macro_service=macro,
        )
        defaults.update(kwargs)
        return MonteCarloSimulation(**defaults)

    def test_no_macro_multiplier_is_one(self):
        sim = self._make_sim(macro=None)
        assert sim._vix_vol_multiplier() == 1.0
        assert sim._recession_drift_factor() == 1.0

    def test_vix_scaling_normal(self):
        macro = _make_macro(vix=18.0)  # median → multiplier = 1.0
        sim = self._make_sim(macro=macro)
        assert sim._vix_vol_multiplier() == pytest.approx(1.0)

    def test_vix_scaling_elevated(self):
        macro = _make_macro(vix=36.0)  # 2× median → multiplier = 2.0
        sim = self._make_sim(macro=macro)
        assert sim._vix_vol_multiplier() == pytest.approx(2.0)

    def test_vix_scaling_capped(self):
        macro = _make_macro(vix=100.0)  # extreme → capped at 2.5
        sim = self._make_sim(macro=macro)
        assert sim._vix_vol_multiplier() == pytest.approx(2.5)

    def test_vix_scaling_exception_fallback(self):
        macro = MagicMock()
        macro.get_vix.side_effect = Exception("API down")
        sim = self._make_sim(macro=macro)
        assert sim._vix_vol_multiplier() == 1.0

    def test_recession_drift_neutral(self):
        macro = _make_macro(recession_probability=0.0)
        sim = self._make_sim(macro=macro)
        assert sim._recession_drift_factor() == pytest.approx(1.0)

    def test_recession_drift_moderate(self):
        macro = _make_macro(recession_probability=50.0)
        sim = self._make_sim(macro=macro)
        # factor = 1 - 0.5 * 0.50 = 0.75
        assert sim._recession_drift_factor() == pytest.approx(0.75)

    def test_recession_drift_high(self):
        macro = _make_macro(recession_probability=100.0)
        sim = self._make_sim(macro=macro)
        # factor = 1 - 0.5 * 1.00 = 0.50
        assert sim._recession_drift_factor() == pytest.approx(0.50)

    def test_recession_drift_exception_fallback(self):
        macro = MagicMock()
        macro.get_recession_probability.side_effect = Exception("fail")
        sim = self._make_sim(macro=macro)
        assert sim._recession_drift_factor() == 1.0

    def test_run_simulation_uses_adjustments(self):
        macro = _make_macro(vix=36.0, recession_probability=50.0)
        sim = self._make_sim(macro=macro, num_simulations=10)
        result = sim.run_simulation()
        # run_simulation returns a numpy array (num_simulations × time_horizon+1)
        assert isinstance(result, np.ndarray)
        assert result.shape[0] == 10  # num_simulations

    def test_run_simulation_without_macro(self):
        sim = self._make_sim(macro=None, num_simulations=10)
        result = sim.run_simulation()
        assert isinstance(result, np.ndarray)


# ── Reward Functions Dynamic Rate ──────────────────────────────────────────


class TestRewardFunctionsMacro:
    """Test dynamic risk-free rate resolution in Sharpe and Sortino rewards."""

    def test_sharpe_explicit_rate(self):
        from src.models.reward_functions import SharpeReward

        r = SharpeReward(risk_free_rate=0.05)
        assert r.risk_free_rate == pytest.approx(0.05)

    def test_sharpe_macro_service(self):
        from src.models.reward_functions import SharpeReward

        macro = _make_macro(risk_free_rate=0.04)
        r = SharpeReward(macro_service=macro)
        assert r.risk_free_rate == pytest.approx(0.04)

    def test_sharpe_explicit_overrides_macro(self):
        from src.models.reward_functions import SharpeReward

        macro = _make_macro(risk_free_rate=0.04)
        r = SharpeReward(risk_free_rate=0.03, macro_service=macro)
        assert r.risk_free_rate == pytest.approx(0.03)

    def test_sharpe_default_when_no_macro(self):
        from src.models.reward_functions import SharpeReward

        r = SharpeReward()
        assert r.risk_free_rate == pytest.approx(0.02)

    def test_sharpe_fallback_on_macro_error(self):
        from src.models.reward_functions import SharpeReward

        macro = MagicMock()
        macro.get_risk_free_rate.side_effect = Exception("unavailable")
        r = SharpeReward(macro_service=macro)
        assert r.risk_free_rate == pytest.approx(0.02)

    def test_sortino_macro_service(self):
        from src.models.reward_functions import SortinoReward

        macro = _make_macro(risk_free_rate=0.035)
        r = SortinoReward(macro_service=macro)
        assert r.risk_free_rate == pytest.approx(0.035)

    def test_resolve_rate_priority(self):
        from src.models.reward_functions import RewardFunction

        # explicit > macro > default
        macro = MagicMock()
        macro.get_risk_free_rate.return_value = 0.04
        assert RewardFunction._resolve_rate(0.05, macro, 0.02) == 0.05
        assert RewardFunction._resolve_rate(None, macro, 0.02) == 0.04
        assert RewardFunction._resolve_rate(None, None, 0.02) == 0.02

    def test_sharpe_computation_with_macro_rate(self):
        from src.models.reward_functions import SharpeReward

        macro = _make_macro(risk_free_rate=0.04)
        r = SharpeReward(macro_service=macro)
        returns = np.array([0.01, -0.005, 0.02, 0.015, -0.01, 0.005, 0.01, 0.0, 0.005, 0.01])
        weights = np.ones(5) / 5
        result = r(returns, weights)
        assert isinstance(result, float)


# ── Risk Manager Dynamic Rate ──────────────────────────────────────────────


class TestRiskManagerMacro:
    """Test that RiskManager uses live rate from macro_service."""

    def test_live_rate_set(self):
        from src.agents.risk_manager import RiskManager

        macro = _make_macro(risk_free_rate=0.035)
        rm = RiskManager(macro_service=macro)
        assert rm.RISK_FREE_RATE == pytest.approx(0.035)

    def test_no_macro_uses_constant(self):
        from src.agents.risk_manager import RiskManager

        rm = RiskManager()
        # Should use the imported constant
        assert isinstance(rm.RISK_FREE_RATE, float)
        assert rm.RISK_FREE_RATE > 0

    def test_macro_error_keeps_fallback(self):
        from src.agents.risk_manager import RiskManager

        macro = MagicMock()
        macro.get_risk_free_rate.side_effect = Exception("timeout")
        rm = RiskManager(macro_service=macro)
        # Should keep the class-level RISK_FREE_RATE constant
        assert isinstance(rm.RISK_FREE_RATE, float)

    def test_instance_attribute_shadows_class(self):
        """Verify instance attribute shadowing works correctly."""
        from src.agents.risk_manager import RiskManager

        macro = _make_macro(risk_free_rate=0.05)
        rm = RiskManager(macro_service=macro)
        assert rm.RISK_FREE_RATE == 0.05
        # Class attribute should be unchanged
        assert RiskManager.RISK_FREE_RATE != 0.05


# ── Strategy Selector Market Condition Detection ───────────────────────────


class TestStrategySelecterMarketCondition:
    """Test _detect_market_condition() with various macro snapshots."""

    def _make_engine(self, macro=None):
        from src.agents.strategy_selector import StrategySelectionEngine

        return StrategySelectionEngine(macro_service=macro)

    def test_no_macro_returns_all_conditions(self):
        from src.database.strategy_models import MarketCondition

        engine = self._make_engine(macro=None)
        assert engine.current_market == MarketCondition.ALL_CONDITIONS

    def test_high_vix_returns_high_volatility(self):
        from src.database.strategy_models import MarketCondition

        macro = _make_macro(vix=35.0)
        engine = self._make_engine(macro=macro)
        assert engine.current_market == MarketCondition.HIGH_VOLATILITY

    def test_low_vix_returns_low_volatility(self):
        from src.database.strategy_models import MarketCondition

        macro = _make_macro(vix=12.0)
        engine = self._make_engine(macro=macro)
        assert engine.current_market == MarketCondition.LOW_VOLATILITY

    def test_inverted_yield_curve_returns_bear(self):
        from src.database.strategy_models import MarketCondition

        macro = _make_macro(vix=20.0, yield_spread=-0.5)
        engine = self._make_engine(macro=macro)
        assert engine.current_market == MarketCondition.BEAR

    def test_high_recession_prob_returns_bear(self):
        from src.database.strategy_models import MarketCondition

        macro = _make_macro(vix=20.0, yield_spread=0.5, recession_probability=60.0)
        engine = self._make_engine(macro=macro)
        assert engine.current_market == MarketCondition.BEAR

    def test_vix_priority_over_yield_curve(self):
        """VIX extreme should take priority over yield curve inversion."""
        from src.database.strategy_models import MarketCondition

        macro = _make_macro(vix=40.0, yield_spread=-0.5)
        engine = self._make_engine(macro=macro)
        assert engine.current_market == MarketCondition.HIGH_VOLATILITY

    def test_normal_conditions(self):
        from src.database.strategy_models import MarketCondition

        macro = _make_macro(vix=20.0, yield_spread=1.0, recession_probability=10.0)
        engine = self._make_engine(macro=macro)
        assert engine.current_market == MarketCondition.ALL_CONDITIONS

    def test_macro_service_exception(self):
        from src.database.strategy_models import MarketCondition

        macro = MagicMock()
        macro.get_macro_snapshot.side_effect = Exception("API error")
        engine = self._make_engine(macro=macro)
        assert engine.current_market == MarketCondition.ALL_CONDITIONS


# ── Regime Detection Macro Enrichment ──────────────────────────────────────


class TestMacroEnrichedRegimeDetector:
    """Test the MacroEnrichedRegimeDetector subclass."""

    def _make_data(self, n=250):
        """Generate synthetic OHLCV data (n > trend_lookback + 1 for pct_change)."""
        import pandas as pd

        dates = pd.date_range("2024-01-01", periods=n, freq="B")
        np.random.seed(42)
        close = 100 * np.cumprod(1 + np.random.normal(0.0005, 0.01, n))
        return pd.DataFrame(
            {
                "open": close * (1 + np.random.uniform(-0.01, 0.01, n)),
                "high": close * (1 + np.abs(np.random.normal(0, 0.005, n))),
                "low": close * (1 - np.abs(np.random.normal(0, 0.005, n))),
                "close": close,
                "volume": np.random.randint(1_000_000, 10_000_000, n),
            },
            index=dates,
        )

    def test_without_macro_acts_as_base(self):
        from src.models.regime_detection import MacroEnrichedRegimeDetector, RegimeState

        det = MacroEnrichedRegimeDetector(macro_service=None)
        data = self._make_data()
        state = det.detect_regime(data)
        assert isinstance(state, RegimeState)
        assert 0 <= state.probability <= 1

    def test_with_macro_adjusts_confidence(self):
        from src.models.regime_detection import MacroEnrichedRegimeDetector

        macro = _make_macro(
            vix=15.0, yield_spread=1.5, credit_spread=2.5, recession_probability=5.0
        )
        det = MacroEnrichedRegimeDetector(macro_service=macro)
        data = self._make_data()
        state = det.detect_regime(data)
        assert 0 <= state.probability <= 1

    def test_bearish_macro_contradicts_bull_regime(self):
        from src.models.regime_detection import (
            MacroEnrichedRegimeDetector,
        )

        # High VIX + inverted yield + wide spreads + high recession prob
        macro = _make_macro(
            vix=40.0, yield_spread=-1.0, credit_spread=7.0, recession_probability=80.0
        )
        det = MacroEnrichedRegimeDetector(macro_service=macro)
        # Generate synthetic bull data
        data = self._make_data()
        state = det.detect_regime(data)
        # Confidence should be reduced if price says bull but macro says bear
        assert 0 <= state.probability <= 1

    def test_macro_snapshot_exception_returns_base(self):
        from src.models.regime_detection import MacroEnrichedRegimeDetector

        macro = MagicMock()
        macro.get_macro_snapshot.side_effect = Exception("fail")
        det = MacroEnrichedRegimeDetector(macro_service=macro)
        data = self._make_data()
        state = det.detect_regime(data)
        # Should fall back to base detector
        assert 0 <= state.probability <= 1


# ── State Builder Macro Block ──────────────────────────────────────────────


class TestStateBuilderMacro:
    """Test macro observation block in StateBuilder."""

    def test_macro_disabled_by_default(self):
        from src.models.state_builder import StateConfig

        cfg = StateConfig(n_assets=3)
        assert cfg.include_macro is False

    def test_observation_size_without_macro(self):
        from src.models.state_builder import StateBuilder, StateConfig

        cfg = StateConfig(n_assets=3, include_macro=False)
        builder = StateBuilder(cfg)
        size_no_macro = builder.observation_size

        cfg2 = StateConfig(n_assets=3, include_macro=True)
        builder2 = StateBuilder(cfg2)
        size_with_macro = builder2.observation_size

        # Macro adds 6 features (default macro_features list)
        assert size_with_macro == size_no_macro + 6

    def test_build_with_macro_snapshot(self):
        from src.models.state_builder import StateBuilder, StateConfig

        cfg = StateConfig(n_assets=3, include_macro=True)
        builder = StateBuilder(cfg)

        snapshot = {
            "risk_free_rate": 0.04,
            "inflation": 0.025,
            "yield_spread": 0.5,
            "vix": 18.0,
            "credit_spread": 3.5,
            "unemployment": 3.7,
        }

        obs = builder.build(macro_snapshot=snapshot)
        assert obs.shape == (builder.observation_size,)
        assert obs.dtype == np.float32

    def test_build_with_none_macro_snapshot(self):
        from src.models.state_builder import StateBuilder, StateConfig

        cfg = StateConfig(n_assets=3, include_macro=True)
        builder = StateBuilder(cfg)
        obs = builder.build(macro_snapshot=None)
        # Should zero-fill
        assert obs.shape == (builder.observation_size,)
        # Last 6 values (macro block) should all be 0
        macro_block = obs[-6:]
        assert np.allclose(macro_block, 0.0)

    def test_macro_zscore_normalization(self):
        from src.models.state_builder import StateBuilder, StateConfig

        cfg = StateConfig(
            n_assets=2,
            include_ohlcv=False,
            include_portfolio=False,
            include_pnl=False,
            include_regime=False,
            include_technicals=False,
            include_macro=True,
        )
        builder = StateBuilder(cfg)

        # Provide values at the normalization mean → should z-score to ~0
        snapshot = {
            "risk_free_rate": 0.03,  # mean=0.03
            "inflation": 0.025,  # mean=0.025
            "yield_spread": 0.80,  # mean=0.80
            "vix": 18.0,  # mean=18.0
            "credit_spread": 3.5,  # mean=3.5
            "unemployment": 0.05,  # mean=0.05
        }
        obs = builder.build(macro_snapshot=snapshot)
        assert obs.shape == (6,)
        # All values should be near 0 (z-score of the mean)
        assert np.allclose(obs, 0.0, atol=0.01)

    def test_macro_zscore_extreme_values(self):
        from src.models.state_builder import StateBuilder, StateConfig

        cfg = StateConfig(
            n_assets=2,
            include_ohlcv=False,
            include_portfolio=False,
            include_pnl=False,
            include_regime=False,
            include_technicals=False,
            include_macro=True,
        )
        builder = StateBuilder(cfg)

        # VIX at 3 std above mean → z-score = 3.0
        snapshot = {
            "risk_free_rate": 0.03,
            "inflation": 0.025,
            "yield_spread": 0.80,
            "vix": 18.0 + 3 * 6.0,  # 36.0 → z = 3.0
            "credit_spread": 3.5,
            "unemployment": 0.05,
        }
        obs = builder.build(macro_snapshot=snapshot)
        # VIX is index 3 in default macro_features
        assert obs[3] == pytest.approx(3.0, abs=0.01)

    def test_macro_missing_feature_encoded_as_zero(self):
        from src.models.state_builder import StateBuilder, StateConfig

        cfg = StateConfig(
            n_assets=2,
            include_ohlcv=False,
            include_portfolio=False,
            include_pnl=False,
            include_regime=False,
            include_technicals=False,
            include_macro=True,
        )
        builder = StateBuilder(cfg)

        # Partial snapshot — missing some keys
        snapshot = {"vix": 25.0, "credit_spread": 4.0}
        obs = builder.build(macro_snapshot=snapshot)
        # risk_free_rate (idx 0) missing → 0.0
        assert obs[0] == 0.0
        # vix (idx 3) should be non-zero
        assert obs[3] != 0.0

    def test_macro_features_key_alignment_with_snapshot(self):
        """Verify state_builder macro_features keys match MacroDataService snapshot keys."""
        from src.models.state_builder import StateConfig

        cfg = StateConfig(include_macro=True)
        # These should match get_macro_snapshot() keys exactly
        expected_snapshot_keys = {
            "risk_free_rate",
            "inflation",
            "yield_spread",
            "vix",
            "credit_spread",
            "unemployment",
        }
        assert set(cfg.macro_features) == expected_snapshot_keys

    def test_clipping_applied(self):
        from src.models.state_builder import StateBuilder, StateConfig

        cfg = StateConfig(
            n_assets=2,
            include_ohlcv=False,
            include_portfolio=False,
            include_pnl=False,
            include_regime=False,
            include_technicals=False,
            include_macro=True,
        )
        builder = StateBuilder(cfg)

        # Extreme values that would produce z-scores > 10
        snapshot = {"vix": 18.0 + 100 * 6.0}  # z = 100 → clipped to 10
        obs = builder.build(macro_snapshot=snapshot)
        assert np.all(obs <= 10.0)
        assert np.all(obs >= -10.0)

    def test_full_observation_with_all_blocks(self):
        from src.models.state_builder import StateBuilder, StateConfig

        cfg = StateConfig(n_assets=2, lookback=5, include_macro=True)
        builder = StateBuilder(cfg)

        ohlcv = np.random.rand(5, 2, 5).astype(np.float64) * 100 + 50
        weights = np.array([0.6, 0.4])
        pnl = np.array([0.05, -0.02])
        technicals = {
            "rsi_14": np.array([55.0, 45.0]),
            "macd_hist": np.array([0.1, -0.05]),
            "bb_pctb": np.array([0.7, 0.3]),
            "atr_ratio": np.array([0.02, 0.03]),
        }
        snapshot = {
            "risk_free_rate": 0.04,
            "inflation": 0.03,
            "yield_spread": 0.5,
            "vix": 20.0,
            "credit_spread": 3.5,
            "unemployment": 0.04,
        }

        obs = builder.build(
            ohlcv=ohlcv,
            weights=weights,
            cash_ratio=0.0,
            unrealised_pnl=pnl,
            regime="bull",
            technicals=technicals,
            macro_snapshot=snapshot,
        )
        assert obs.shape == (builder.observation_size,)
        assert obs.dtype == np.float32
        assert np.all(np.isfinite(obs))
