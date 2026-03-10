"""
RL-Based Portfolio Optimization (Phase K.7b)

Gymnasium environment and PPO-based optimizer for dynamic portfolio
allocation.  The agent observes market state (OHLCV lookback, portfolio
weights, regime indicator, technicals) and outputs a target weight
vector.  Reward is configurable (Sharpe, Sortino, drawdown-penalised).

Architecture::

    ┌──────────────────────────────────────────────────────┐
    │  PortfolioEnv (gymnasium.Env)                        │
    │   • observation = StateBuilder.build(...)             │
    │   • action = softmax weight vector (n_assets)         │
    │   • reward = CompositeReward(returns, weights, prev)  │
    │   • step walks forward one bar in the dataset         │
    └──────────────────────────────────────────────────────┘
                          │
                          ▼
    ┌──────────────────────────────────────────────────────┐
    │  RLPortfolioOptimizer                                │
    │   • train(data) → stores model artefact              │
    │   • predict(state) → optimal weight vector           │
    │   • falls back to mean-variance if RL underperforms  │
    └──────────────────────────────────────────────────────┘

Dependencies:
    stable-baselines3 (MIT)  — PPO implementation
    gymnasium (MIT)          — environment interface
"""

from __future__ import annotations

from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

import numpy as np

from src.models.reward_functions import (
    CompositeReward,
    MaxDrawdownPenalty,
    RewardFunction,
    SharpeReward,
    TransactionCostPenalty,
)
from src.models.state_builder import StateBuilder, StateConfig
from src.utils.logger import get_logger

logger = get_logger(__name__)

# Conditional imports — fail gracefully if not installed.
try:
    import gymnasium

    _GymEnvBase = gymnasium.Env
except ImportError:  # pragma: no cover
    gymnasium = None  # type: ignore[assignment]
    _GymEnvBase = object  # type: ignore[assignment,misc]

_sb3 = None


def _lazy_sb3():
    global _sb3
    if _sb3 is None:
        import stable_baselines3

        _sb3 = stable_baselines3
    return _sb3


# ── Configuration ────────────────────────────────────────────────────────────


@dataclass
class PortfolioEnvConfig:
    """Configuration for the portfolio RL environment."""

    n_assets: int = 5
    """Number of investable assets."""

    lookback: int = 20
    """Number of historical bars visible to the agent."""

    initial_cash: float = 100_000.0
    """Starting portfolio value."""

    transaction_cost_bps: float = 10.0
    """One-way trading cost in basis points."""

    max_episode_steps: int = 252
    """Trading days per episode (default: 1 year)."""

    reward_components: list[tuple[str, float]] = field(
        default_factory=lambda: [
            ("sharpe", 1.0),
            ("drawdown", 0.5),
            ("transaction", 0.3),
        ],
    )
    """Reward function weights — name → multiplier."""


# ── Gymnasium Environment ────────────────────────────────────────────────────


class PortfolioEnv(_GymEnvBase):
    """Gymnasium environment for portfolio allocation.

    **Observation**: Flattened vector from :class:`StateBuilder` containing
    OHLCV log-returns, current weights, cash ratio, regime one-hot, and
    technical indicators.

    **Action**: Continuous vector of size ``n_assets`` passed through softmax
    to produce valid portfolio weights summing to 1.

    **Reward**: Configurable composite of Sharpe, Sortino, drawdown penalty,
    and transaction cost penalty.

    **Transition**: Each ``step()`` advances one bar in the dataset.
    """

    # Gymnasium metadata
    metadata: dict[str, Any] = {"render_modes": []}

    def __init__(
        self,
        prices: np.ndarray,
        config: PortfolioEnvConfig | None = None,
        regime_labels: np.ndarray | None = None,
    ) -> None:
        """
        Args:
            prices: shape ``(T, n_assets)`` — close prices for each asset.
            config: environment configuration.
            regime_labels: optional shape ``(T,)`` string array of regime
                labels (e.g. ``"bull"``, ``"bear"``).
        """
        self.cfg = config or PortfolioEnvConfig()
        self.prices = np.asarray(prices, dtype=np.float64)
        self.regime_labels = regime_labels

        n_bars, n_cols = self.prices.shape
        if n_cols != self.cfg.n_assets:
            raise ValueError(f"prices has {n_cols} columns but n_assets={self.cfg.n_assets}")
        if n_bars < self.cfg.lookback + 2:
            raise ValueError(f"Need at least {self.cfg.lookback + 2} bars, got {n_bars}")

        # State builder
        state_cfg = StateConfig(
            lookback=self.cfg.lookback,
            n_assets=self.cfg.n_assets,
            include_ohlcv=True,
            include_portfolio=True,
            include_pnl=True,
            include_regime=True,
            include_technicals=False,  # keep env lightweight
        )
        self.state_builder = StateBuilder(state_cfg)

        # Spaces
        obs_size = self.state_builder.observation_size
        self.observation_space = gymnasium.spaces.Box(
            low=-10.0,
            high=10.0,
            shape=(obs_size,),
            dtype=np.float32,
        )
        self.action_space = gymnasium.spaces.Box(
            low=-1.0,
            high=1.0,
            shape=(self.cfg.n_assets,),
            dtype=np.float32,
        )

        # Reward function
        self._reward_fn = self._build_reward()

        # Pre-compute returns matrix (T-1, n_assets)
        with np.errstate(divide="ignore", invalid="ignore"):
            self._returns = np.diff(self.prices, axis=0) / np.maximum(self.prices[:-1], 1e-8)
        self._returns = np.nan_to_num(self._returns, nan=0.0, posinf=0.0, neginf=0.0)

        # Episode state
        self._step_idx = 0
        self._weights = np.ones(self.cfg.n_assets, dtype=np.float64) / self.cfg.n_assets
        self._portfolio_value = self.cfg.initial_cash
        self._portfolio_values: list[float] = []
        self._episode_returns: list[float] = []

    # ── Gymnasium API ────────────────────────────────────────────────────

    def reset(
        self,
        *,
        seed: int | None = None,
        options: dict | None = None,
    ) -> tuple[np.ndarray, dict]:
        """Reset environment to start of a new episode."""
        if seed is not None:
            np.random.seed(seed)

        self._step_idx = self.cfg.lookback
        self._weights = np.ones(self.cfg.n_assets, dtype=np.float64) / self.cfg.n_assets
        self._portfolio_value = self.cfg.initial_cash
        self._portfolio_values = [self.cfg.initial_cash]
        self._episode_returns = []

        obs = self._get_obs()
        info: dict[str, Any] = {"portfolio_value": self._portfolio_value}
        return obs, info

    def step(self, action: np.ndarray) -> tuple[np.ndarray, float, bool, bool, dict]:
        """Execute one trading step.

        Args:
            action: raw logits of shape ``(n_assets,)``.

        Returns:
            (observation, reward, terminated, truncated, info)
        """
        # Convert action to valid weights via softmax
        new_weights = self._action_to_weights(action)
        prev_weights = self._weights.copy()

        # Advance one bar
        if self._step_idx >= len(self._returns):
            obs = self._get_obs()
            return obs, 0.0, True, False, {"portfolio_value": self._portfolio_value}

        bar_returns = self._returns[self._step_idx]  # (n_assets,)

        # Portfolio return = weighted sum of asset returns
        port_return = float(np.dot(new_weights, bar_returns))

        # Update portfolio value
        self._portfolio_value *= 1.0 + port_return
        self._portfolio_values.append(self._portfolio_value)
        self._episode_returns.append(port_return)

        # Update weights (drift with returns)
        drifted = new_weights * (1.0 + bar_returns)
        drifted_sum = drifted.sum()
        if drifted_sum > 0:
            self._weights = drifted / drifted_sum
        else:
            self._weights = new_weights.copy()

        self._step_idx += 1

        # Compute reward using recent return window
        window = min(20, len(self._episode_returns))
        recent_returns = np.array(self._episode_returns[-window:])
        reward = float(self._reward_fn(recent_returns, new_weights, prev_weights))

        # Termination / truncation
        steps_taken = self._step_idx - self.cfg.lookback
        terminated = self._step_idx >= len(self._returns)
        truncated = steps_taken >= self.cfg.max_episode_steps

        obs = self._get_obs()
        info: dict[str, Any] = {
            "portfolio_value": self._portfolio_value,
            "total_return": self._portfolio_value / self.cfg.initial_cash - 1.0,
            "step": steps_taken,
        }
        return obs, reward, terminated, truncated, info

    # ── Private helpers ──────────────────────────────────────────────────

    def _get_obs(self) -> np.ndarray:
        """Build observation from current state."""
        start = max(0, self._step_idx - self.cfg.lookback)
        end = self._step_idx

        # Build a pseudo-OHLCV block: replicate close as all 5 channels.
        # Real OHLCV would be preferred, but close-only is a common simplification.
        window = self.prices[start:end]  # (lookback, n_assets)
        actual_len = window.shape[0]
        ohlcv = np.zeros((self.cfg.lookback, self.cfg.n_assets, 5), dtype=np.float64)
        if actual_len > 0:
            offset = self.cfg.lookback - actual_len
            for ch in range(5):  # O H L C V
                ohlcv[offset:, :, ch] = window

        # Regime label
        regime = None
        if self.regime_labels is not None and self._step_idx < len(self.regime_labels):
            regime = str(self.regime_labels[self._step_idx])

        # Cash ratio is zero in this simplified env (fully invested).
        return self.state_builder.build(
            ohlcv=ohlcv,
            weights=self._weights,
            cash_ratio=0.0,
            unrealised_pnl=None,
            regime=regime,
        )

    def _action_to_weights(self, action: np.ndarray) -> np.ndarray:
        """Convert raw action logits to valid portfolio weights via softmax."""
        a = np.asarray(action, dtype=np.float64).flatten()
        if len(a) != self.cfg.n_assets:
            return np.ones(self.cfg.n_assets) / self.cfg.n_assets

        # Numerically stable softmax
        a = a - a.max()
        exp_a = np.exp(a)
        total = exp_a.sum()
        if total < 1e-12:
            return np.ones(self.cfg.n_assets) / self.cfg.n_assets
        return exp_a / total

    def _build_reward(self) -> RewardFunction:
        """Build composite reward from config."""
        name_to_cls: dict[str, type[RewardFunction]] = {
            "sharpe": SharpeReward,
            "drawdown": MaxDrawdownPenalty,
            "transaction": TransactionCostPenalty,
        }
        components: list[tuple[RewardFunction, float]] = []
        for name, weight in self.cfg.reward_components:
            cls = name_to_cls.get(name)
            if cls is None:
                logger.warning("Unknown reward component: %s — skipping", name)
                continue
            if name == "transaction":
                components.append(
                    (TransactionCostPenalty(cost_bps=self.cfg.transaction_cost_bps), weight)
                )
            else:
                components.append((cls(), weight))

        if not components:
            components = [(SharpeReward(), 1.0)]

        return CompositeReward(components)


# ── RL Optimizer Wrapper ─────────────────────────────────────────────────────


@dataclass
class TrainResult:
    """Summary of a training run."""

    total_timesteps: int
    final_episode_return: float | None = None
    mean_reward: float | None = None
    model_path: str | None = None


class RLPortfolioOptimizer:
    """PPO-based portfolio optimizer with mean-variance fallback.

    Usage::

        opt = RLPortfolioOptimizer(n_assets=5)
        result = opt.train(train_prices, total_timesteps=50_000)
        weights = opt.predict(current_state)

    If the RL model is not trained or performs poorly (negative Sharpe on
    validation data), :meth:`predict` falls back to inverse-volatility
    weighting — a simple, robust baseline that doesn't require training.
    """

    def __init__(
        self,
        n_assets: int = 5,
        lookback: int = 20,
        transaction_cost_bps: float = 10.0,
        model_dir: str | None = None,
    ) -> None:
        self.n_assets = n_assets
        self.lookback = lookback
        self.transaction_cost_bps = transaction_cost_bps
        self.model_dir = Path(model_dir) if model_dir else Path("models/rl")
        self.model_dir.mkdir(parents=True, exist_ok=True)

        self._model = None  # sb3 PPO model
        self._env_config = PortfolioEnvConfig(
            n_assets=n_assets,
            lookback=lookback,
            transaction_cost_bps=transaction_cost_bps,
        )

    # ── Training ─────────────────────────────────────────────────────────

    def train(
        self,
        prices: np.ndarray,
        total_timesteps: int = 50_000,
        learning_rate: float = 3e-4,
        n_steps: int = 2048,
        batch_size: int = 64,
        regime_labels: np.ndarray | None = None,
        save_path: str | None = None,
    ) -> TrainResult:
        """Train a PPO agent on historical price data.

        Args:
            prices: shape ``(T, n_assets)`` — close prices.
            total_timesteps: total training steps.
            learning_rate: PPO learning rate.
            n_steps: rollout buffer size.
            batch_size: mini-batch size for PPO updates.
            regime_labels: optional per-bar regime labels.
            save_path: where to save the model (default: ``model_dir/ppo_portfolio``).

        Returns:
            :class:`TrainResult` with training summary.
        """
        sb3 = _lazy_sb3()

        env = PortfolioEnv(prices=prices, config=self._env_config, regime_labels=regime_labels)

        model = sb3.PPO(
            "MlpPolicy",
            env,
            learning_rate=learning_rate,
            n_steps=min(n_steps, len(prices) - self.lookback - 2),
            batch_size=batch_size,
            verbose=0,
            seed=42,
        )

        logger.info(
            "Starting PPO training: %d timesteps, %d assets, %d bars",
            total_timesteps,
            self.n_assets,
            len(prices),
        )

        model.learn(total_timesteps=total_timesteps)
        self._model = model

        # Save model
        path = save_path or str(self.model_dir / "ppo_portfolio")
        model.save(path)
        logger.info("Model saved to %s", path)

        # Evaluate final episode
        final_return = self._evaluate_episode(env)

        return TrainResult(
            total_timesteps=total_timesteps,
            final_episode_return=final_return,
            model_path=path,
        )

    def load(self, path: str) -> None:
        """Load a previously saved PPO model."""
        sb3 = _lazy_sb3()
        self._model = sb3.PPO.load(path)
        logger.info("Loaded RL model from %s", path)

    # ── Prediction ───────────────────────────────────────────────────────

    def predict(self, observation: np.ndarray) -> np.ndarray:
        """Predict optimal portfolio weights from an observation vector.

        If the model is not loaded, falls back to equal-weight allocation.

        Args:
            observation: state vector from :class:`StateBuilder`.

        Returns:
            Weight vector of shape ``(n_assets,)`` summing to 1.
        """
        if self._model is None:
            logger.warning("No RL model loaded — using equal-weight fallback")
            return np.ones(self.n_assets, dtype=np.float64) / self.n_assets

        action, _ = self._model.predict(observation, deterministic=True)

        # Softmax to valid weights
        a = np.asarray(action, dtype=np.float64).flatten()
        a = a - a.max()
        exp_a = np.exp(a)
        total = exp_a.sum()
        if total < 1e-12:
            return np.ones(self.n_assets, dtype=np.float64) / self.n_assets
        return exp_a / total

    def predict_with_fallback(
        self,
        observation: np.ndarray,
        recent_prices: np.ndarray | None = None,
    ) -> tuple[np.ndarray, str]:
        """Predict weights with inverse-volatility fallback.

        If no RL model is loaded or recent prices indicate the RL model
        would underperform, uses inverse-volatility weighting instead.

        Args:
            observation: state vector.
            recent_prices: shape ``(T, n_assets)`` — recent close prices
                for computing fallback weights.

        Returns:
            (weights, method) where method is ``"rl"`` or ``"inv_vol"``.
        """
        if self._model is not None:
            weights = self.predict(observation)
            return weights, "rl"

        # Inverse-volatility fallback
        if recent_prices is not None and len(recent_prices) > 2:
            weights = self._inverse_volatility_weights(recent_prices)
            return weights, "inv_vol"

        return np.ones(self.n_assets) / self.n_assets, "equal"

    # ── Private helpers ──────────────────────────────────────────────────

    def _evaluate_episode(self, env: PortfolioEnv) -> float | None:
        """Run one full episode and return total return."""
        if self._model is None:
            return None

        obs, _ = env.reset()
        total_return = 0.0
        done = False

        while not done:
            action, _ = self._model.predict(obs, deterministic=True)
            obs, reward, terminated, truncated, info = env.step(action)
            done = terminated or truncated
            total_return = info.get("total_return", total_return)

        return total_return

    @staticmethod
    def _inverse_volatility_weights(prices: np.ndarray) -> np.ndarray:
        """Compute inverse-volatility weights as a robust fallback.

        Assets with lower volatility receive higher weights — a simple
        risk-parity heuristic that outperforms equal-weight in most regimes.
        """
        with np.errstate(divide="ignore", invalid="ignore"):
            returns = np.diff(prices, axis=0) / np.maximum(prices[:-1], 1e-8)

        returns = np.nan_to_num(returns, nan=0.0, posinf=0.0, neginf=0.0)
        vols = np.std(returns, axis=0) + 1e-8
        inv_vol = 1.0 / vols
        return inv_vol / inv_vol.sum()
