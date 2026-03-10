"""
RL Training Service (Phase K.7d)

Manages the train → validate → deploy lifecycle for the RL portfolio
optimiser.  Key responsibilities:

1. **Chronological data splitting** — train / validate / test with a purge
   gap between each split to prevent look-ahead bias.
2. **Model training** — delegates to :class:`RLPortfolioOptimizer`.
3. **Validation** — runs the trained model on the validation set and
   computes Sharpe, max drawdown, and total return.
4. **Model versioning** — saves timestamped model artefacts.
5. **Benchmark comparison** — compares RL performance against equal-weight
   and inverse-volatility baselines.

Usage::

    svc = RLTrainingService(n_assets=5)
    report = svc.run_pipeline(
        prices,
        total_timesteps=50_000,
        regime_labels=labels,
    )
    print(report)
"""

from __future__ import annotations

import time
from dataclasses import dataclass, field
from datetime import UTC, datetime
from pathlib import Path

import numpy as np

from src.utils.logger import get_logger

logger = get_logger(__name__)


# ── Data Types ───────────────────────────────────────────────────────────────


@dataclass
class SplitIndices:
    """Index boundaries for chronological data splits."""

    train_start: int
    train_end: int
    purge_end: int
    val_start: int
    val_end: int
    test_start: int
    test_end: int


@dataclass
class EvalMetrics:
    """Performance metrics for a weight strategy on a price series."""

    total_return: float
    annualised_return: float
    annualised_volatility: float
    sharpe_ratio: float
    max_drawdown: float
    calmar_ratio: float


@dataclass
class PipelineReport:
    """Full output of a train-validate-test run."""

    timestamp: str
    n_assets: int
    n_bars: int
    splits: SplitIndices

    # Training
    train_timesteps: int
    train_wall_seconds: float
    model_path: str | None

    # Validation metrics
    val_rl: EvalMetrics | None
    val_equal: EvalMetrics
    val_inv_vol: EvalMetrics

    # Test metrics (if model passed validation)
    test_rl: EvalMetrics | None = None
    test_equal: EvalMetrics | None = None
    test_inv_vol: EvalMetrics | None = None

    # Decision
    deployed: bool = False
    rejection_reason: str | None = None

    extra: dict = field(default_factory=dict)


# ── Service ──────────────────────────────────────────────────────────────────


class RLTrainingService:
    """End-to-end RL training pipeline with chronological validation.

    Args:
        n_assets: number of assets in the universe.
        lookback: lookback window for the RL agent.
        train_frac: fraction of data for training (default 0.70).
        val_frac: fraction for validation (default 0.15).
        purge_bars: number of bars to skip between train and validation
            to prevent look-ahead bias (default 5).
        model_dir: directory for saving model artefacts.
        min_sharpe_improvement: RL must beat the best baseline's Sharpe
            by at least this much to be deployed (default 0.1).
    """

    def __init__(
        self,
        n_assets: int = 5,
        lookback: int = 20,
        train_frac: float = 0.70,
        val_frac: float = 0.15,
        purge_bars: int = 5,
        model_dir: str | None = None,
        min_sharpe_improvement: float = 0.1,
    ) -> None:
        self.n_assets = n_assets
        self.lookback = lookback
        self.train_frac = train_frac
        self.val_frac = val_frac
        self.purge_bars = purge_bars
        self.model_dir = Path(model_dir) if model_dir else Path("models/rl")
        self.model_dir.mkdir(parents=True, exist_ok=True)
        self.min_sharpe_improvement = min_sharpe_improvement

    # ── Public API ───────────────────────────────────────────────────────

    def run_pipeline(
        self,
        prices: np.ndarray,
        total_timesteps: int = 50_000,
        learning_rate: float = 3e-4,
        regime_labels: np.ndarray | None = None,
    ) -> PipelineReport:
        """Run the full train → validate → (test) pipeline.

        Args:
            prices: shape ``(T, n_assets)`` — close price matrix.
            total_timesteps: PPO training steps.
            learning_rate: PPO learning rate.
            regime_labels: optional per-bar regime strings.

        Returns:
            :class:`PipelineReport` with metrics and deployment decision.
        """
        from src.models.rl_portfolio import RLPortfolioOptimizer

        prices = np.asarray(prices, dtype=np.float64)
        n_bars = prices.shape[0]

        logger.info(
            "RL pipeline: %d bars, %d assets, %d timesteps",
            n_bars,
            self.n_assets,
            total_timesteps,
        )

        # 1. Split data
        splits = self.split_data(n_bars)

        # 2. Train
        train_prices = prices[splits.train_start : splits.train_end]
        train_regimes = (
            regime_labels[splits.train_start : splits.train_end]
            if regime_labels is not None
            else None
        )

        ts = datetime.now(tz=UTC).strftime("%Y%m%d_%H%M%S")
        save_path = str(self.model_dir / f"ppo_portfolio_{ts}")

        optimizer = RLPortfolioOptimizer(
            n_assets=self.n_assets,
            lookback=self.lookback,
            model_dir=str(self.model_dir),
        )

        t0 = time.monotonic()
        optimizer.train(
            prices=train_prices,
            total_timesteps=total_timesteps,
            learning_rate=learning_rate,
            regime_labels=train_regimes,
            save_path=save_path,
        )
        wall_seconds = time.monotonic() - t0

        logger.info("Training completed in %.1fs", wall_seconds)

        # 3. Validate
        val_prices = prices[splits.val_start : splits.val_end]
        val_regimes = (
            regime_labels[splits.val_start : splits.val_end] if regime_labels is not None else None
        )

        val_rl = self._evaluate_rl(optimizer, val_prices, val_regimes)
        val_equal = self._evaluate_baseline(val_prices, strategy="equal")
        val_inv_vol = self._evaluate_baseline(val_prices, strategy="inv_vol")

        # 4. Deployment decision
        best_baseline_sharpe = max(val_equal.sharpe_ratio, val_inv_vol.sharpe_ratio)
        rl_sharpe = val_rl.sharpe_ratio if val_rl else -999.0

        deployed = False
        rejection_reason = None

        if val_rl is None:
            rejection_reason = "RL evaluation failed"
        elif rl_sharpe < best_baseline_sharpe + self.min_sharpe_improvement:
            rejection_reason = (
                f"RL Sharpe ({rl_sharpe:.3f}) < baseline ({best_baseline_sharpe:.3f}) "
                f"+ threshold ({self.min_sharpe_improvement})"
            )
        else:
            deployed = True

        # 5. Optional test evaluation
        test_rl = None
        test_equal = None
        test_inv_vol = None

        if deployed:
            test_prices = prices[splits.test_start : splits.test_end]
            test_regimes = (
                regime_labels[splits.test_start : splits.test_end]
                if regime_labels is not None
                else None
            )
            test_rl = self._evaluate_rl(optimizer, test_prices, test_regimes)
            test_equal = self._evaluate_baseline(test_prices, strategy="equal")
            test_inv_vol = self._evaluate_baseline(test_prices, strategy="inv_vol")

        logger.info(
            "Pipeline complete: deployed=%s, rl_sharpe=%.3f, baseline_sharpe=%.3f",
            deployed,
            rl_sharpe,
            best_baseline_sharpe,
        )

        return PipelineReport(
            timestamp=ts,
            n_assets=self.n_assets,
            n_bars=n_bars,
            splits=splits,
            train_timesteps=total_timesteps,
            train_wall_seconds=wall_seconds,
            model_path=save_path if deployed else None,
            val_rl=val_rl,
            val_equal=val_equal,
            val_inv_vol=val_inv_vol,
            test_rl=test_rl,
            test_equal=test_equal,
            test_inv_vol=test_inv_vol,
            deployed=deployed,
            rejection_reason=rejection_reason,
        )

    def split_data(self, n_bars: int) -> SplitIndices:
        """Compute chronological split boundaries with purge gap.

        Layout::

            |--- train ---|-- purge --|--- val ---|--- test ---|
            0          train_end   purge_end   val_end      n_bars

        The purge gap prevents information leakage from the training
        set into the validation set (e.g. overlapping return windows).
        """
        train_end = int(n_bars * self.train_frac)
        purge_end = train_end + self.purge_bars
        val_end = purge_end + int(n_bars * self.val_frac)
        val_end = min(val_end, n_bars)

        return SplitIndices(
            train_start=0,
            train_end=train_end,
            purge_end=purge_end,
            val_start=purge_end,
            val_end=val_end,
            test_start=val_end,
            test_end=n_bars,
        )

    # ── Evaluation helpers ───────────────────────────────────────────────

    def _evaluate_rl(
        self,
        optimizer,
        prices: np.ndarray,
        regime_labels: np.ndarray | None,
    ) -> EvalMetrics | None:
        """Evaluate the RL model by running it through a fresh env."""
        try:
            from src.models.rl_portfolio import PortfolioEnv, PortfolioEnvConfig

            env_cfg = PortfolioEnvConfig(
                n_assets=self.n_assets,
                lookback=self.lookback,
                max_episode_steps=len(prices),
            )
            env = PortfolioEnv(prices=prices, config=env_cfg, regime_labels=regime_labels)

            obs, _ = env.reset()
            daily_returns: list[float] = []
            done = False

            while not done:
                weights = optimizer.predict(obs)
                obs, _, terminated, truncated, info = env.step(weights)
                done = terminated or truncated
                if env._episode_returns:
                    daily_returns.append(env._episode_returns[-1])

            return self._compute_metrics(np.array(daily_returns))

        except Exception as e:
            logger.error("RL evaluation failed: %s", e, exc_info=True)
            return None

    def _evaluate_baseline(self, prices: np.ndarray, strategy: str = "equal") -> EvalMetrics:
        """Evaluate a simple baseline strategy (no RL)."""
        with np.errstate(divide="ignore", invalid="ignore"):
            asset_returns = np.diff(prices, axis=0) / np.maximum(prices[:-1], 1e-8)

        asset_returns = np.nan_to_num(asset_returns, nan=0.0, posinf=0.0, neginf=0.0)

        if strategy == "equal":
            weights = np.ones(self.n_assets) / self.n_assets
        elif strategy == "inv_vol":
            vols = np.std(asset_returns, axis=0) + 1e-8
            inv_vol = 1.0 / vols
            weights = inv_vol / inv_vol.sum()
        else:
            weights = np.ones(self.n_assets) / self.n_assets

        daily_returns = asset_returns @ weights
        return self._compute_metrics(daily_returns)

    def load_and_predict(
        self,
        model_path: str,
        symbols: list[str],
        prices: np.ndarray,
    ) -> dict[str, float]:
        """Load a trained model and return portfolio allocation weights.

        Args:
            model_path: filesystem path to the saved model (without .zip extension).
            symbols: ordered list of ticker symbols matching the columns of *prices*.
            prices: shape ``(T, n_assets)`` — recent close price matrix used
                to build the observation vector.

        Returns:
            Dict mapping each symbol to its target weight (sums to ~1.0).
        """
        from src.models.rl_portfolio import PortfolioEnv, PortfolioEnvConfig, RLPortfolioOptimizer

        prices = np.asarray(prices, dtype=np.float64)
        n_assets = len(symbols)

        optimizer = RLPortfolioOptimizer(
            n_assets=n_assets,
            lookback=self.lookback,
            model_dir=str(self.model_dir),
        )
        optimizer.load(model_path)

        # Build a short evaluation environment just to get the latest observation
        env_cfg = PortfolioEnvConfig(
            n_assets=n_assets,
            lookback=self.lookback,
            max_episode_steps=len(prices),
        )
        env = PortfolioEnv(prices=prices, config=env_cfg)
        obs, _ = env.reset()

        # Step through all bars to reach the latest state
        done = False
        while not done:
            weights = optimizer.predict(obs)
            obs, _, terminated, truncated, _ = env.step(weights)
            done = terminated or truncated

        # Final weights from the last prediction
        weights = optimizer.predict(obs)
        weight_list = weights.tolist() if hasattr(weights, "tolist") else list(weights)

        # Normalise to sum to 1.0
        total = sum(weight_list)
        if total > 1e-8:
            weight_list = [w / total for w in weight_list]

        return dict(zip(symbols, weight_list))

    @staticmethod
    def _compute_metrics(daily_returns: np.ndarray) -> EvalMetrics:
        """Compute standard performance metrics from daily return series."""
        if len(daily_returns) < 2:
            return EvalMetrics(
                total_return=0.0,
                annualised_return=0.0,
                annualised_volatility=0.0,
                sharpe_ratio=0.0,
                max_drawdown=0.0,
                calmar_ratio=0.0,
            )

        # Total return
        cum = np.cumprod(1.0 + daily_returns)
        total_return = float(cum[-1] - 1.0)

        # Annualised return & vol
        n_days = len(daily_returns)
        ann_factor = 252.0 / max(n_days, 1)
        ann_return = float((1.0 + total_return) ** ann_factor - 1.0)
        ann_vol = float(np.std(daily_returns, ddof=1) * np.sqrt(252))

        # Sharpe (risk-free = 2%)
        rf_daily = 0.02 / 252.0
        excess = float(np.mean(daily_returns) - rf_daily)
        std = float(np.std(daily_returns, ddof=1))
        sharpe = (excess / std * np.sqrt(252)) if std > 1e-9 else 0.0

        # Max drawdown
        peak = np.maximum.accumulate(cum)
        dd = (peak - cum) / np.where(peak > 0, peak, 1.0)
        max_dd = float(np.max(dd)) if len(dd) > 0 else 0.0

        # Calmar ratio (annualised return / max drawdown)
        calmar = ann_return / max_dd if max_dd > 1e-9 else 0.0

        return EvalMetrics(
            total_return=total_return,
            annualised_return=ann_return,
            annualised_volatility=ann_vol,
            sharpe_ratio=sharpe,
            max_drawdown=max_dd,
            calmar_ratio=calmar,
        )
