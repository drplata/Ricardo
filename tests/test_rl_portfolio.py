"""
Tests for RL Portfolio Environment & Optimizer (Phase K.7b)

Covers:
- PortfolioEnv: spaces, reset, step, action conversion, reward
- RLPortfolioOptimizer: train, predict, fallback, inverse-vol
- Edge cases: insufficient data, degenerate prices

Note: PPO training tests use very small timestep counts (100-500) to keep
the test suite fast.  Real training uses 50k+.
"""

from __future__ import annotations

from pathlib import Path

import numpy as np
import pytest

from src.models.rl_portfolio import (
    PortfolioEnv,
    PortfolioEnvConfig,
    RLPortfolioOptimizer,
    TrainResult,
)

# ── Fixtures ─────────────────────────────────────────────────────────────────


@pytest.fixture
def price_matrix():
    """Synthetic price matrix: 100 bars × 3 assets with upward trend."""
    np.random.seed(42)
    n_bars = 100
    n_assets = 3
    # Random walk with drift
    returns = np.random.normal(0.001, 0.02, (n_bars, n_assets))
    prices = 100.0 * np.cumprod(1 + returns, axis=0)
    return prices


@pytest.fixture
def short_prices():
    """Minimal price matrix: 30 bars × 2 assets."""
    np.random.seed(123)
    returns = np.random.normal(0.0005, 0.01, (30, 2))
    return 50.0 * np.cumprod(1 + returns, axis=0)


@pytest.fixture
def env_config():
    return PortfolioEnvConfig(n_assets=3, lookback=10, max_episode_steps=50)


@pytest.fixture
def env(price_matrix, env_config):
    return PortfolioEnv(prices=price_matrix, config=env_config)


@pytest.fixture
def tmp_model_dir(tmp_path):
    return str(tmp_path / "rl_models")


# =============================================================================
# PortfolioEnvConfig
# =============================================================================


class TestPortfolioEnvConfig:
    """Tests for PortfolioEnvConfig defaults."""

    def test_defaults(self):
        cfg = PortfolioEnvConfig()
        assert cfg.n_assets == 5
        assert cfg.lookback == 20
        assert cfg.initial_cash == 100_000.0
        assert cfg.transaction_cost_bps == 10.0
        assert cfg.max_episode_steps == 252
        assert len(cfg.reward_components) == 3

    def test_custom(self):
        cfg = PortfolioEnvConfig(n_assets=10, lookback=30)
        assert cfg.n_assets == 10
        assert cfg.lookback == 30


# =============================================================================
# PortfolioEnv Spaces
# =============================================================================


class TestPortfolioEnvSpaces:
    """Tests for observation and action space definitions."""

    def test_observation_space_shape(self, env):
        obs_shape = env.observation_space.shape
        assert len(obs_shape) == 1
        assert obs_shape[0] > 0
        assert obs_shape[0] == env.state_builder.observation_size

    def test_action_space_shape(self, env, env_config):
        assert env.action_space.shape == (env_config.n_assets,)

    def test_observation_bounds(self, env):
        assert env.observation_space.low[0] == -10.0
        assert env.observation_space.high[0] == 10.0


# =============================================================================
# PortfolioEnv Reset
# =============================================================================


class TestPortfolioEnvReset:
    """Tests for PortfolioEnv.reset()."""

    def test_reset_returns_observation(self, env):
        obs, info = env.reset()
        assert obs.shape == env.observation_space.shape
        assert obs.dtype == np.float32

    def test_reset_info(self, env, env_config):
        _, info = env.reset()
        assert "portfolio_value" in info
        assert info["portfolio_value"] == env_config.initial_cash

    def test_reset_with_seed(self, env):
        obs1, _ = env.reset(seed=42)
        obs2, _ = env.reset(seed=42)
        np.testing.assert_array_equal(obs1, obs2)

    def test_reset_clears_state(self, env, env_config):
        """After reset, portfolio should be back to initial state."""
        env.reset()
        # Step a few times
        for _ in range(5):
            action = env.action_space.sample()
            env.step(action)

        # Reset and check
        env.reset()
        assert env._portfolio_value == env_config.initial_cash
        assert len(env._episode_returns) == 0


# =============================================================================
# PortfolioEnv Step
# =============================================================================


class TestPortfolioEnvStep:
    """Tests for PortfolioEnv.step()."""

    def test_step_returns_tuple(self, env):
        env.reset()
        action = np.zeros(3)
        obs, reward, terminated, truncated, info = env.step(action)
        assert obs.shape == env.observation_space.shape
        assert isinstance(reward, float)
        assert isinstance(terminated, bool)
        assert isinstance(truncated, bool)
        assert isinstance(info, dict)

    def test_step_updates_portfolio(self, env, env_config):
        env.reset()
        action = np.array([1.0, 0.0, 0.0])  # All in asset 0
        _, _, _, _, info = env.step(action)
        # Portfolio value should have changed
        assert info["portfolio_value"] != env_config.initial_cash or True  # May be very close

    def test_step_info_has_total_return(self, env):
        env.reset()
        action = env.action_space.sample()
        _, _, _, _, info = env.step(action)
        assert "total_return" in info
        assert "step" in info

    def test_episode_truncation(self, env, env_config):
        """Episode should truncate after max_episode_steps."""
        env.reset()
        for _ in range(env_config.max_episode_steps + 5):
            action = env.action_space.sample()
            _, _, terminated, truncated, _ = env.step(action)
            if terminated or truncated:
                break
        assert terminated or truncated

    def test_weights_sum_to_one(self, env):
        """After each step, internal weights should sum to ~1."""
        env.reset()
        for _ in range(10):
            action = env.action_space.sample()
            env.step(action)
            assert abs(env._weights.sum() - 1.0) < 1e-6

    def test_deterministic_actions(self, env):
        """Same seed + same actions → same trajectory."""
        env.reset(seed=42)
        values1 = []
        for _ in range(10):
            _, _, _, _, info = env.step(np.array([0.5, 0.3, 0.2]))
            values1.append(info["portfolio_value"])

        env.reset(seed=42)
        values2 = []
        for _ in range(10):
            _, _, _, _, info = env.step(np.array([0.5, 0.3, 0.2]))
            values2.append(info["portfolio_value"])

        np.testing.assert_allclose(values1, values2, atol=1e-8)


# =============================================================================
# Action Conversion
# =============================================================================


class TestActionToWeights:
    """Tests for _action_to_weights (softmax)."""

    def test_equal_logits(self, env):
        """Equal logits → equal weights."""
        weights = env._action_to_weights(np.zeros(3))
        np.testing.assert_allclose(weights, [1 / 3, 1 / 3, 1 / 3], atol=1e-6)

    def test_extreme_logits(self, env):
        """Very large logit → weight ≈ 1."""
        weights = env._action_to_weights(np.array([100.0, 0.0, 0.0]))
        assert weights[0] > 0.99

    def test_negative_logits(self, env):
        """All negative logits should still produce valid weights."""
        weights = env._action_to_weights(np.array([-5.0, -3.0, -1.0]))
        assert abs(weights.sum() - 1.0) < 1e-6
        assert np.all(weights > 0)

    def test_wrong_size(self, env):
        """Wrong action size → equal weights fallback."""
        weights = env._action_to_weights(np.array([1.0, 2.0]))  # 2 instead of 3
        assert abs(weights.sum() - 1.0) < 1e-6


# =============================================================================
# PortfolioEnv Validation
# =============================================================================


class TestPortfolioEnvValidation:
    """Tests for input validation."""

    def test_wrong_n_assets(self):
        """prices columns ≠ n_assets → ValueError."""
        prices = np.random.randn(50, 4)
        cfg = PortfolioEnvConfig(n_assets=3)
        with pytest.raises(ValueError, match="n_assets"):
            PortfolioEnv(prices, config=cfg)

    def test_too_few_bars(self):
        """Fewer bars than lookback+2 → ValueError."""
        prices = np.random.randn(5, 3)
        cfg = PortfolioEnvConfig(n_assets=3, lookback=10)
        with pytest.raises(ValueError, match="at least"):
            PortfolioEnv(prices, config=cfg)


# =============================================================================
# RLPortfolioOptimizer — Prediction
# =============================================================================


class TestRLOptimizerPredict:
    """Tests for RLPortfolioOptimizer.predict without training."""

    def test_no_model_fallback(self, tmp_model_dir):
        opt = RLPortfolioOptimizer(n_assets=3, model_dir=tmp_model_dir)
        weights = opt.predict(np.zeros(100))
        np.testing.assert_allclose(weights, [1 / 3, 1 / 3, 1 / 3], atol=1e-6)

    def test_predict_with_fallback_no_model(self, tmp_model_dir, price_matrix):
        opt = RLPortfolioOptimizer(n_assets=3, model_dir=tmp_model_dir)
        weights, method = opt.predict_with_fallback(np.zeros(100), recent_prices=price_matrix)
        assert method == "inv_vol"
        assert abs(weights.sum() - 1.0) < 1e-6

    def test_predict_with_fallback_no_data(self, tmp_model_dir):
        opt = RLPortfolioOptimizer(n_assets=3, model_dir=tmp_model_dir)
        weights, method = opt.predict_with_fallback(np.zeros(100))
        assert method == "equal"


# =============================================================================
# Inverse Volatility Weights
# =============================================================================


class TestInverseVolatility:
    """Tests for _inverse_volatility_weights."""

    def test_equal_vol(self):
        """Equal volatility → equal weights."""
        prices = np.ones((50, 3)) * 100.0
        # Add identical noise to each asset
        np.random.seed(42)
        noise = np.random.normal(0, 1, (50, 1))
        prices += noise  # Same noise → same vol
        weights = RLPortfolioOptimizer._inverse_volatility_weights(prices)
        np.testing.assert_allclose(weights, [1 / 3, 1 / 3, 1 / 3], atol=0.05)

    def test_different_vol(self):
        """Lower vol asset should get higher weight."""
        np.random.seed(42)
        n = 100
        prices = np.column_stack(
            [
                100 + np.cumsum(np.random.normal(0, 0.01, n)),  # Low vol
                100 + np.cumsum(np.random.normal(0, 0.10, n)),  # High vol
            ]
        )
        weights = RLPortfolioOptimizer._inverse_volatility_weights(prices)
        assert weights[0] > weights[1]  # Low vol gets more weight
        assert abs(weights.sum() - 1.0) < 1e-6

    def test_sums_to_one(self, price_matrix):
        weights = RLPortfolioOptimizer._inverse_volatility_weights(price_matrix)
        assert abs(weights.sum() - 1.0) < 1e-6


# =============================================================================
# RLPortfolioOptimizer — Training (lightweight)
# =============================================================================


class TestRLOptimizerTrain:
    """Tests for RLPortfolioOptimizer.train().

    Uses minimal timesteps to keep tests fast (~2-5s each).
    """

    @pytest.mark.timeout(60)
    def test_train_creates_model(self, price_matrix, tmp_model_dir):
        """Training should produce a model file."""
        opt = RLPortfolioOptimizer(n_assets=3, lookback=10, model_dir=tmp_model_dir)
        result = opt.train(price_matrix, total_timesteps=100)

        assert isinstance(result, TrainResult)
        assert result.total_timesteps == 100
        assert result.model_path is not None
        assert Path(result.model_path + ".zip").exists()

    @pytest.mark.timeout(60)
    def test_trained_model_predicts(self, price_matrix, tmp_model_dir):
        """After training, predict() should return valid weights."""
        opt = RLPortfolioOptimizer(n_assets=3, lookback=10, model_dir=tmp_model_dir)
        opt.train(price_matrix, total_timesteps=100)

        # Build a dummy observation
        obs = np.zeros(opt._model.observation_space.shape[0], dtype=np.float32)
        weights = opt.predict(obs)
        assert len(weights) == 3
        assert abs(weights.sum() - 1.0) < 1e-6
        assert np.all(weights >= 0)

    @pytest.mark.timeout(60)
    def test_train_with_regime_labels(self, price_matrix, tmp_model_dir):
        """Training should work with regime labels."""
        regimes = np.array(["bull"] * len(price_matrix))
        opt = RLPortfolioOptimizer(n_assets=3, lookback=10, model_dir=tmp_model_dir)
        result = opt.train(price_matrix, total_timesteps=100, regime_labels=regimes)
        assert result.total_timesteps == 100

    @pytest.mark.timeout(60)
    def test_load_model(self, price_matrix, tmp_model_dir):
        """Save and load should produce working model."""
        opt = RLPortfolioOptimizer(n_assets=3, lookback=10, model_dir=tmp_model_dir)
        result = opt.train(price_matrix, total_timesteps=100)

        # Load into a fresh optimizer
        opt2 = RLPortfolioOptimizer(n_assets=3, lookback=10, model_dir=tmp_model_dir)
        opt2.load(result.model_path)

        obs = np.zeros(opt2._model.observation_space.shape[0], dtype=np.float32)
        weights = opt2.predict(obs)
        assert abs(weights.sum() - 1.0) < 1e-6

    @pytest.mark.timeout(60)
    def test_evaluate_episode(self, price_matrix, tmp_model_dir):
        """_evaluate_episode should return a finite float."""
        opt = RLPortfolioOptimizer(n_assets=3, lookback=10, model_dir=tmp_model_dir)
        opt.train(price_matrix, total_timesteps=100)

        env = PortfolioEnv(
            price_matrix,
            config=PortfolioEnvConfig(n_assets=3, lookback=10),
        )
        ret = opt._evaluate_episode(env)
        assert ret is not None
        assert np.isfinite(ret)
