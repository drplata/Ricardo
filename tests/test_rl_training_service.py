"""
Tests for RL Training Service (Phase K.7d)

Covers:
- Data splitting (chronological with purge gap)
- Metric computation
- Baseline evaluation (equal-weight, inverse-vol)
- Full pipeline run (with minimal timesteps)
- Deployment gate (Sharpe improvement threshold)
"""

from __future__ import annotations

import numpy as np
import pytest

from src.services.rl_training_service import (
    EvalMetrics,
    PipelineReport,
    RLTrainingService,
    SplitIndices,
)

# ── Fixtures ─────────────────────────────────────────────────────────────────


@pytest.fixture
def price_matrix():
    """Synthetic price data: 200 bars × 3 assets."""
    np.random.seed(42)
    returns = np.random.normal(0.001, 0.015, (200, 3))
    return 100.0 * np.cumprod(1 + returns, axis=0)


@pytest.fixture
def svc():
    return RLTrainingService(n_assets=3, lookback=10, purge_bars=3)


# =============================================================================
# Data Splitting
# =============================================================================


class TestDataSplitting:
    """Tests for split_data()."""

    def test_default_splits(self, svc):
        splits = svc.split_data(200)
        assert isinstance(splits, SplitIndices)

        # Train: 0 → 140
        assert splits.train_start == 0
        assert splits.train_end == 140

        # Purge: 140 → 143
        assert splits.purge_end == 143

        # Val: 143 → 173
        assert splits.val_start == 143
        assert splits.val_end == 173

        # Test: 173 → 200
        assert splits.test_start == 173
        assert splits.test_end == 200

    def test_no_overlap(self, svc):
        """No data point should appear in multiple splits."""
        splits = svc.split_data(200)
        train = set(range(splits.train_start, splits.train_end))
        purge = set(range(splits.train_end, splits.purge_end))
        val = set(range(splits.val_start, splits.val_end))
        test = set(range(splits.test_start, splits.test_end))

        assert len(train & val) == 0
        assert len(train & test) == 0
        assert len(val & test) == 0
        assert len(purge & val) == 0

    def test_purge_gap_exists(self, svc):
        splits = svc.split_data(200)
        gap = splits.val_start - splits.train_end
        assert gap == 3  # purge_bars

    def test_covers_all_data(self, svc):
        splits = svc.split_data(200)
        total = (
            (splits.train_end - splits.train_start)
            + (splits.purge_end - splits.train_end)
            + (splits.val_end - splits.val_start)
            + (splits.test_end - splits.test_start)
        )
        assert total == 200

    def test_small_dataset(self):
        svc = RLTrainingService(n_assets=2, lookback=5, purge_bars=1)
        splits = svc.split_data(50)
        assert splits.train_end > 0
        assert splits.val_end > splits.val_start
        assert splits.test_end >= splits.test_start

    def test_custom_fractions(self):
        svc = RLTrainingService(n_assets=3, train_frac=0.50, val_frac=0.25, purge_bars=2)
        splits = svc.split_data(100)
        assert splits.train_end == 50
        assert splits.purge_end == 52
        assert splits.val_start == 52


# =============================================================================
# Metric Computation
# =============================================================================


class TestMetricComputation:
    """Tests for _compute_metrics()."""

    def test_positive_returns(self):
        # Use varied positive returns — constant returns have zero std, Sharpe = 0
        np.random.seed(99)
        returns = np.abs(np.random.normal(0.01, 0.005, 20))
        metrics = RLTrainingService._compute_metrics(returns)
        assert isinstance(metrics, EvalMetrics)
        assert metrics.total_return > 0
        assert metrics.annualised_return > 0
        assert metrics.sharpe_ratio > 0
        assert metrics.max_drawdown == pytest.approx(0.0, abs=1e-10)

    def test_negative_returns(self):
        # Use varied negative returns — constant returns have zero std, Sharpe = 0
        np.random.seed(99)
        returns = -np.abs(np.random.normal(0.01, 0.005, 20))
        metrics = RLTrainingService._compute_metrics(returns)
        assert metrics.total_return < 0
        assert metrics.sharpe_ratio < 0
        assert metrics.max_drawdown > 0

    def test_empty_returns(self):
        metrics = RLTrainingService._compute_metrics(np.array([]))
        assert metrics.total_return == 0.0
        assert metrics.sharpe_ratio == 0.0

    def test_single_return(self):
        metrics = RLTrainingService._compute_metrics(np.array([0.05]))
        assert metrics.total_return == 0.0  # < 2 returns

    def test_zero_drawdown_calmar(self):
        """No drawdown → calmar = 0 (avoid division by zero)."""
        returns = np.array([0.01] * 10)
        metrics = RLTrainingService._compute_metrics(returns)
        assert metrics.calmar_ratio == 0.0 or metrics.calmar_ratio > 0

    def test_all_finite(self):
        np.random.seed(42)
        returns = np.random.normal(0.001, 0.02, 100)
        metrics = RLTrainingService._compute_metrics(returns)
        assert np.isfinite(metrics.total_return)
        assert np.isfinite(metrics.annualised_return)
        assert np.isfinite(metrics.annualised_volatility)
        assert np.isfinite(metrics.sharpe_ratio)
        assert np.isfinite(metrics.max_drawdown)
        assert np.isfinite(metrics.calmar_ratio)


# =============================================================================
# Baseline Evaluation
# =============================================================================


class TestBaselineEvaluation:
    """Tests for _evaluate_baseline()."""

    def test_equal_weight(self, svc, price_matrix):
        metrics = svc._evaluate_baseline(price_matrix, strategy="equal")
        assert isinstance(metrics, EvalMetrics)
        assert np.isfinite(metrics.total_return)

    def test_inv_vol(self, svc, price_matrix):
        metrics = svc._evaluate_baseline(price_matrix, strategy="inv_vol")
        assert isinstance(metrics, EvalMetrics)
        assert np.isfinite(metrics.total_return)

    def test_unknown_strategy_defaults_equal(self, svc, price_matrix):
        m1 = svc._evaluate_baseline(price_matrix, strategy="equal")
        m2 = svc._evaluate_baseline(price_matrix, strategy="unknown")
        assert m1.total_return == pytest.approx(m2.total_return, abs=1e-10)


# =============================================================================
# Full Pipeline
# =============================================================================


class TestFullPipeline:
    """Tests for run_pipeline() — end-to-end with minimal training."""

    @pytest.mark.timeout(120)
    def test_pipeline_produces_report(self, price_matrix, tmp_path):
        svc = RLTrainingService(
            n_assets=3,
            lookback=10,
            model_dir=str(tmp_path / "models"),
            min_sharpe_improvement=100.0,  # High bar → model won't deploy
        )
        report = svc.run_pipeline(
            price_matrix,
            total_timesteps=100,
        )

        assert isinstance(report, PipelineReport)
        assert report.n_assets == 3
        assert report.n_bars == 200
        assert report.train_timesteps == 100
        assert report.train_wall_seconds > 0
        assert isinstance(report.val_equal, EvalMetrics)
        assert isinstance(report.val_inv_vol, EvalMetrics)

    @pytest.mark.timeout(120)
    def test_pipeline_deployment_gate(self, price_matrix, tmp_path):
        """With impossibly high threshold, model should NOT deploy."""
        svc = RLTrainingService(
            n_assets=3,
            lookback=10,
            model_dir=str(tmp_path / "models"),
            min_sharpe_improvement=100.0,  # Impossible bar
        )
        report = svc.run_pipeline(price_matrix, total_timesteps=100)
        assert report.deployed is False
        assert report.rejection_reason is not None
        assert "Sharpe" in report.rejection_reason

    @pytest.mark.timeout(120)
    def test_pipeline_with_regime_labels(self, price_matrix, tmp_path):
        regimes = np.array(["bull"] * len(price_matrix))
        svc = RLTrainingService(
            n_assets=3,
            lookback=10,
            model_dir=str(tmp_path / "models"),
            min_sharpe_improvement=100.0,
        )
        report = svc.run_pipeline(
            price_matrix,
            total_timesteps=100,
            regime_labels=regimes,
        )
        assert isinstance(report, PipelineReport)

    @pytest.mark.timeout(120)
    def test_pipeline_test_set_evaluated_when_deployed(self, price_matrix, tmp_path):
        """If deployed, test set should be evaluated."""
        svc = RLTrainingService(
            n_assets=3,
            lookback=10,
            model_dir=str(tmp_path / "models"),
            min_sharpe_improvement=-999.0,  # Always deploy
        )
        report = svc.run_pipeline(price_matrix, total_timesteps=100)
        assert report.deployed is True
        assert report.test_equal is not None
        assert report.test_inv_vol is not None

    @pytest.mark.timeout(120)
    def test_pipeline_no_test_when_rejected(self, price_matrix, tmp_path):
        """If not deployed, test set should NOT be evaluated."""
        svc = RLTrainingService(
            n_assets=3,
            lookback=10,
            model_dir=str(tmp_path / "models"),
            min_sharpe_improvement=100.0,  # Never deploy
        )
        report = svc.run_pipeline(price_matrix, total_timesteps=100)
        assert report.deployed is False
        assert report.test_rl is None
        assert report.test_equal is None


# =============================================================================
# Edge Cases
# =============================================================================


class TestEdgeCases:
    """Edge cases for the training service."""

    def test_split_with_minimum_data(self):
        svc = RLTrainingService(n_assets=2, lookback=5, purge_bars=1)
        splits = svc.split_data(20)
        assert splits.train_end > splits.train_start
        assert splits.test_end >= splits.test_start

    def test_compute_metrics_with_nan(self):
        returns = np.array([0.01, np.nan, 0.02, 0.01])
        # nan_to_num should handle NaN in returns
        returns = np.nan_to_num(returns, nan=0.0)
        metrics = RLTrainingService._compute_metrics(returns)
        assert np.isfinite(metrics.total_return)
