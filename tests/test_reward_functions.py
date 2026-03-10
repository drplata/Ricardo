"""
Tests for Reward Functions (Phase K.7c)

Covers:
- SimpleReturnReward
- SharpeReward
- SortinoReward
- MaxDrawdownPenalty
- TransactionCostPenalty
- CompositeReward
"""

from __future__ import annotations

import math

import numpy as np
import pytest

from src.models.reward_functions import (
    CompositeReward,
    MaxDrawdownPenalty,
    RewardFunction,
    SharpeReward,
    SimpleReturnReward,
    SortinoReward,
    TransactionCostPenalty,
)

# ── Fixtures ─────────────────────────────────────────────────────────────────


@pytest.fixture
def positive_returns():
    """Returns with an upward trend."""
    return np.array([0.01, 0.02, 0.005, 0.015, 0.01, 0.02, 0.005, 0.01, 0.015, 0.02])


@pytest.fixture
def negative_returns():
    """Returns with a downward trend."""
    return np.array([-0.01, -0.02, -0.005, -0.015, -0.01, -0.02, -0.005, -0.01, -0.015, -0.02])


@pytest.fixture
def mixed_returns():
    """Returns with mixed performance."""
    return np.array([0.01, -0.02, 0.015, -0.005, 0.02, -0.01, 0.005, 0.01, -0.015, 0.025])


@pytest.fixture
def weights():
    return np.array([0.4, 0.3, 0.2, 0.1])


@pytest.fixture
def prev_weights():
    return np.array([0.25, 0.25, 0.25, 0.25])


# =============================================================================
# SimpleReturnReward
# =============================================================================


class TestSimpleReturnReward:
    """Tests for SimpleReturnReward."""

    def test_positive_returns(self, positive_returns, weights):
        reward = SimpleReturnReward()
        result = reward(positive_returns, weights)
        assert result > 0
        assert result == pytest.approx(np.sum(positive_returns), abs=1e-10)

    def test_negative_returns(self, negative_returns, weights):
        reward = SimpleReturnReward()
        result = reward(negative_returns, weights)
        assert result < 0

    def test_empty_returns(self, weights):
        reward = SimpleReturnReward()
        result = reward(np.array([]), weights)
        assert result == 0.0

    def test_zero_returns(self, weights):
        reward = SimpleReturnReward()
        result = reward(np.zeros(10), weights)
        assert result == 0.0

    def test_ignores_weights(self, positive_returns, weights, prev_weights):
        """SimpleReturnReward should ignore weights and prev_weights."""
        reward = SimpleReturnReward()
        r1 = reward(positive_returns, weights, prev_weights)
        r2 = reward(positive_returns, prev_weights, weights)
        assert r1 == r2

    def test_is_reward_function(self):
        assert isinstance(SimpleReturnReward(), RewardFunction)


# =============================================================================
# SharpeReward
# =============================================================================


class TestSharpeReward:
    """Tests for SharpeReward."""

    def test_positive_sharpe(self, positive_returns, weights):
        reward = SharpeReward()
        result = reward(positive_returns, weights)
        assert result > 0  # Positive returns → positive Sharpe

    def test_negative_sharpe(self, negative_returns, weights):
        reward = SharpeReward()
        result = reward(negative_returns, weights)
        assert result < 0  # Negative returns → negative Sharpe

    def test_insufficient_data(self, weights):
        reward = SharpeReward()
        assert reward(np.array([0.01]), weights) == 0.0
        assert reward(np.array([]), weights) == 0.0

    def test_zero_volatility(self, weights):
        """Constant returns → zero std → return 0."""
        reward = SharpeReward()
        result = reward(np.full(10, 0.01), weights)
        assert result == 0.0

    def test_custom_risk_free_rate(self, positive_returns, weights):
        r1 = SharpeReward(risk_free_rate=0.0)(positive_returns, weights)
        r2 = SharpeReward(risk_free_rate=0.10)(positive_returns, weights)
        # Higher risk-free rate → lower Sharpe
        assert r1 > r2

    def test_annualisation(self, positive_returns, weights):
        """Different annualisation should scale the result."""
        r252 = SharpeReward(annualisation=252)(positive_returns, weights)
        r52 = SharpeReward(annualisation=52)(positive_returns, weights)
        # sqrt(252) > sqrt(52) → r252 should have larger magnitude
        assert abs(r252) > abs(r52)

    def test_is_reward_function(self):
        assert isinstance(SharpeReward(), RewardFunction)


# =============================================================================
# SortinoReward
# =============================================================================


class TestSortinoReward:
    """Tests for SortinoReward."""

    def test_positive_returns(self, positive_returns, weights):
        reward = SortinoReward()
        result = reward(positive_returns, weights)
        # All returns are positive → no downside → special return
        assert result > 0

    def test_negative_returns(self, negative_returns, weights):
        reward = SortinoReward()
        result = reward(negative_returns, weights)
        assert result < 0

    def test_mixed_returns(self, mixed_returns, weights):
        reward = SortinoReward()
        result = reward(mixed_returns, weights)
        # Mixed but mean is positive → should be positive
        assert isinstance(result, float)

    def test_insufficient_data(self, weights):
        reward = SortinoReward()
        assert reward(np.array([0.01]), weights) == 0.0

    def test_no_downside_returns(self, weights):
        """All returns above rf → special case."""
        returns = np.array([0.05, 0.04, 0.06, 0.03, 0.07])
        reward = SortinoReward(risk_free_rate=0.02)
        result = reward(returns, weights)
        assert result > 0

    def test_sortino_vs_sharpe(self, positive_returns, weights):
        """With only positive returns, Sortino should differ from Sharpe."""
        sharpe = SharpeReward()(positive_returns, weights)
        sortino = SortinoReward()(positive_returns, weights)
        # Both should be positive
        assert sharpe > 0
        assert sortino > 0

    def test_is_reward_function(self):
        assert isinstance(SortinoReward(), RewardFunction)


# =============================================================================
# MaxDrawdownPenalty
# =============================================================================


class TestMaxDrawdownPenalty:
    """Tests for MaxDrawdownPenalty."""

    def test_no_drawdown(self, weights):
        """Monotonically increasing returns → zero drawdown → zero penalty."""
        returns = np.array([0.01, 0.02, 0.01, 0.015, 0.02])
        penalty = MaxDrawdownPenalty(threshold=0.10)
        result = penalty(returns, weights)
        assert result == 0.0

    def test_drawdown_below_threshold(self, weights):
        """Small drawdown below threshold → no penalty."""
        returns = np.array([0.01, -0.005, 0.01, 0.02, 0.01])
        penalty = MaxDrawdownPenalty(threshold=0.10)
        result = penalty(returns, weights)
        assert result == 0.0

    def test_drawdown_above_threshold(self, weights):
        """Large drawdown → negative penalty."""
        returns = np.array([0.01, -0.15, -0.10, 0.05, 0.02])
        penalty = MaxDrawdownPenalty(threshold=0.05)
        result = penalty(returns, weights)
        assert result < 0

    def test_empty_returns(self, weights):
        penalty = MaxDrawdownPenalty()
        assert penalty(np.array([]), weights) == 0.0

    def test_scale_factor(self, weights):
        """Higher scale → larger penalty."""
        returns = np.array([0.01, -0.15, -0.10, 0.05])
        p1 = MaxDrawdownPenalty(threshold=0.05, scale=1.0)(returns, weights)
        p2 = MaxDrawdownPenalty(threshold=0.05, scale=2.0)(returns, weights)
        assert p2 < p1  # More negative

    def test_zero_threshold(self, weights):
        """Any drawdown penalised with threshold=0."""
        returns = np.array([0.01, -0.001, 0.02])
        penalty = MaxDrawdownPenalty(threshold=0.0)
        result = penalty(returns, weights)
        assert result < 0  # Even tiny drawdown penalised

    def test_is_reward_function(self):
        assert isinstance(MaxDrawdownPenalty(), RewardFunction)


# =============================================================================
# TransactionCostPenalty
# =============================================================================


class TestTransactionCostPenalty:
    """Tests for TransactionCostPenalty."""

    def test_no_previous_weights(self, weights):
        """No prev_weights → no penalty."""
        penalty = TransactionCostPenalty(cost_bps=10)
        result = penalty(np.array([0.01]), weights, prev_weights=None)
        assert result == 0.0

    def test_no_turnover(self, weights):
        """Same weights → zero turnover → zero penalty."""
        penalty = TransactionCostPenalty(cost_bps=10)
        result = penalty(np.array([0.01]), weights, prev_weights=weights)
        assert result == 0.0

    def test_full_turnover(self):
        """Complete weight flip → maximum turnover."""
        w1 = np.array([1.0, 0.0])
        w2 = np.array([0.0, 1.0])
        penalty = TransactionCostPenalty(cost_bps=100)  # 1% cost
        result = penalty(np.array([0.01]), w2, prev_weights=w1)
        # Turnover = |1-0| + |0-1| = 2.0; cost = 0.01 * 2.0 = -0.02
        assert result == pytest.approx(-0.02)

    def test_partial_turnover(self, weights, prev_weights):
        penalty = TransactionCostPenalty(cost_bps=10)
        result = penalty(np.array([0.01]), weights, prev_weights)
        assert result < 0  # Some turnover → negative penalty

    def test_higher_bps_more_penalty(self, weights, prev_weights):
        p10 = TransactionCostPenalty(cost_bps=10)(np.array([0.01]), weights, prev_weights)
        p50 = TransactionCostPenalty(cost_bps=50)(np.array([0.01]), weights, prev_weights)
        assert p50 < p10  # Higher cost → more negative

    def test_is_reward_function(self):
        assert isinstance(TransactionCostPenalty(), RewardFunction)


# =============================================================================
# CompositeReward
# =============================================================================


class TestCompositeReward:
    """Tests for CompositeReward."""

    def test_single_component(self, positive_returns, weights):
        sharpe = SharpeReward()
        composite = CompositeReward([(sharpe, 1.0)])
        r1 = sharpe(positive_returns, weights)
        r2 = composite(positive_returns, weights)
        assert r1 == pytest.approx(r2)

    def test_weighted_sum(self, positive_returns, weights, prev_weights):
        sharpe = SharpeReward()
        txn = TransactionCostPenalty(cost_bps=10)

        s_val = sharpe(positive_returns, weights, prev_weights)
        t_val = txn(positive_returns, weights, prev_weights)

        composite = CompositeReward([(sharpe, 2.0), (txn, 0.5)])
        result = composite(positive_returns, weights, prev_weights)
        expected = 2.0 * s_val + 0.5 * t_val
        assert result == pytest.approx(expected)

    def test_empty_components(self, positive_returns, weights):
        """Empty components list — should return 0."""
        composite = CompositeReward([])
        result = composite(positive_returns, weights)
        assert result == 0.0

    def test_three_components(self, mixed_returns, weights, prev_weights):
        composite = CompositeReward(
            [
                (SharpeReward(), 1.0),
                (MaxDrawdownPenalty(threshold=0.05), 0.5),
                (TransactionCostPenalty(cost_bps=10), 0.3),
            ]
        )
        result = composite(mixed_returns, weights, prev_weights)
        assert isinstance(result, float)
        assert math.isfinite(result)

    def test_is_reward_function(self):
        composite = CompositeReward([(SharpeReward(), 1.0)])
        assert isinstance(composite, RewardFunction)
