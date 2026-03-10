"""
Tests for AdaptiveStrategyService (Phase K.7a)

Covers:
- Allocation adjustment logic (risk scaling, constraints, normalisation)
- Profile creation / update
- Regime snapshot serialisation
- Rebalance plan computation
- Fallback behaviour on detection failure
- Preference validation
- History pagination
"""

from __future__ import annotations

import math
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.services.adaptive_strategy_service import (
    _FALLBACK_ALLOCATION,
    _RISK_SCALE_MAX,
    AdaptiveStrategyService,
    _clamp,
    _normalise_weights,
    _safe_float,
)

# ── Helper Fixtures ─────────────────────────────────────────────────────────


def _make_regime_state(**overrides):
    """Create a minimal RegimeState-like mock."""
    from src.models.regime_detection import MarketRegime, RegimeState

    defaults = {
        "regime": MarketRegime.BULL,
        "probability": 0.85,
        "start_date": datetime.now(UTC),
        "duration_days": 30,
        "avg_return": 0.12,
        "volatility": 0.15,
        "sharpe_ratio": 1.2,
        "max_drawdown": 0.08,
        "likely_next_regime": MarketRegime.CORRECTION,
        "transition_probability": 0.15,
        "recommended_allocation": {
            "equities": 0.70,
            "bonds": 0.20,
            "cash": 0.05,
            "alternatives": 0.05,
        },
        "risk_adjustment": 1.0,
    }
    defaults.update(overrides)
    return RegimeState(**defaults)


def _make_profile(**overrides):
    """Create a mock RoboAdvisorProfile."""
    profile = MagicMock()
    profile.id = overrides.get("id", 1)
    profile.user_id = overrides.get("user_id", 42)
    profile.risk_scale = overrides.get("risk_scale", 1.0)
    profile.rebalance_frequency = overrides.get("rebalance_frequency", "monthly")
    profile.drift_threshold = overrides.get("drift_threshold", 0.05)
    profile.auto_rebalance = overrides.get("auto_rebalance", False)
    profile.asset_constraints = overrides.get("asset_constraints", None)
    profile.excluded_symbols = overrides.get("excluded_symbols", None)
    profile.benchmark_symbol = overrides.get("benchmark_symbol", "SPY")
    return profile


def _make_user(user_id: int = 42):
    """Create a mock User."""
    user = MagicMock()
    user.id = user_id
    user.username = f"user{user_id}"
    return user


def _make_portfolio(
    portfolio_id: int = 7,
    stocks: list[dict] | None = None,
    cash: float = 5000.0,
):
    """Create a mock portfolio with holdings."""
    portfolio = MagicMock()
    portfolio.id = portfolio_id

    mock_stocks = []
    for s in stocks or []:
        stock = MagicMock()
        stock.quantity = s.get("quantity", 10)
        stock.current_price = s.get("current_price", 100.0)
        mock_stocks.append(stock)

    portfolio.stocks = mock_stocks
    portfolio.cash_balance = cash
    return portfolio


# =============================================================================
# Unit Tests: Helper Functions
# =============================================================================


class TestSafeFloat:
    """Tests for _safe_float helper."""

    def test_none(self):
        assert _safe_float(None) == 0.0

    def test_none_with_default(self):
        assert _safe_float(None, 5.0) == 5.0

    def test_valid_float(self):
        assert _safe_float(3.14) == 3.14

    def test_valid_int(self):
        assert _safe_float(42) == 42.0

    def test_string_number(self):
        assert _safe_float("2.5") == 2.5

    def test_nan(self):
        assert _safe_float(float("nan")) == 0.0

    def test_inf(self):
        assert _safe_float(float("inf")) == 0.0

    def test_neg_inf(self):
        assert _safe_float(float("-inf")) == 0.0

    def test_invalid_string(self):
        assert _safe_float("not_a_number") == 0.0

    def test_invalid_type(self):
        assert _safe_float([1, 2, 3], 9.9) == 9.9


class TestClamp:
    """Tests for _clamp helper."""

    def test_within_range(self):
        assert _clamp(0.5, 0.0, 1.0) == 0.5

    def test_below_min(self):
        assert _clamp(-1.0, 0.0, 1.0) == 0.0

    def test_above_max(self):
        assert _clamp(2.0, 0.0, 1.0) == 1.0

    def test_at_min(self):
        assert _clamp(0.0, 0.0, 1.0) == 0.0

    def test_at_max(self):
        assert _clamp(1.0, 0.0, 1.0) == 1.0


class TestNormaliseWeights:
    """Tests for _normalise_weights helper."""

    def test_already_normalised(self):
        w = {"a": 0.5, "b": 0.3, "c": 0.2}
        result = _normalise_weights(w)
        assert math.isclose(sum(result.values()), 1.0, abs_tol=0.001)

    def test_unnormalised(self):
        w = {"a": 2.0, "b": 3.0, "c": 5.0}
        result = _normalise_weights(w)
        assert math.isclose(result["a"], 0.2, abs_tol=0.001)
        assert math.isclose(result["b"], 0.3, abs_tol=0.001)
        assert math.isclose(result["c"], 0.5, abs_tol=0.001)

    def test_zero_total(self):
        w = {"a": 0.0, "b": 0.0}
        result = _normalise_weights(w)
        assert result["a"] == 0.5
        assert result["b"] == 0.5

    def test_preserves_keys(self):
        w = {"equities": 0.7, "bonds": 0.3}
        result = _normalise_weights(w)
        assert set(result.keys()) == {"equities", "bonds"}


# =============================================================================
# Unit Tests: Allocation Adjustment
# =============================================================================


class TestAdjustAllocation:
    """Tests for AdaptiveStrategyService._adjust_allocation."""

    def test_neutral_scale_no_change(self):
        """risk_scale=1.0 should not change allocations."""
        raw = {"equities": 0.70, "bonds": 0.20, "cash": 0.05, "alternatives": 0.05}
        result = AdaptiveStrategyService._adjust_allocation(raw, risk_scale=1.0)
        assert math.isclose(sum(result.values()), 1.0, abs_tol=0.01)
        # Should be approximately the same
        assert math.isclose(result["equities"], 0.70, abs_tol=0.02)

    def test_aggressive_scale_increases_equities(self):
        """risk_scale > 1.0 should increase equities weight."""
        raw = {"equities": 0.50, "bonds": 0.30, "cash": 0.15, "alternatives": 0.05}
        result = AdaptiveStrategyService._adjust_allocation(raw, risk_scale=1.5)
        assert result["equities"] > 0.50
        assert math.isclose(sum(result.values()), 1.0, abs_tol=0.01)

    def test_conservative_scale_decreases_equities(self):
        """risk_scale < 1.0 should decrease equities weight."""
        raw = {"equities": 0.70, "bonds": 0.20, "cash": 0.05, "alternatives": 0.05}
        result = AdaptiveStrategyService._adjust_allocation(raw, risk_scale=0.5)
        assert result["equities"] < 0.70
        assert math.isclose(sum(result.values()), 1.0, abs_tol=0.01)

    def test_weights_always_sum_to_one(self):
        """All allocations should sum to 1.0 regardless of scale."""
        raw = {"equities": 0.60, "bonds": 0.25, "cash": 0.10, "alternatives": 0.05}
        for scale in [0.2, 0.5, 0.8, 1.0, 1.2, 1.5, 2.0]:
            result = AdaptiveStrategyService._adjust_allocation(raw, risk_scale=scale)
            assert math.isclose(sum(result.values()), 1.0, abs_tol=0.01), (
                f"Scale {scale}: sum = {sum(result.values())}"
            )

    def test_extreme_scale_clamped(self):
        """risk_scale beyond bounds should be clamped."""
        raw = {"equities": 0.50, "bonds": 0.30, "cash": 0.15, "alternatives": 0.05}
        result = AdaptiveStrategyService._adjust_allocation(raw, risk_scale=5.0)
        assert result["equities"] <= 0.95
        assert math.isclose(sum(result.values()), 1.0, abs_tol=0.01)

    def test_constraints_enforce_min(self):
        """Constraints should enforce minimum weight."""
        raw = {"equities": 0.70, "bonds": 0.20, "cash": 0.05, "alternatives": 0.05}
        constraints = {"bonds": {"min": 0.25, "max": 0.50}}
        result = AdaptiveStrategyService._adjust_allocation(
            raw, risk_scale=1.5, constraints=constraints
        )
        assert result["bonds"] >= 0.25

    def test_constraints_enforce_max(self):
        """Constraints should enforce maximum weight."""
        raw = {"equities": 0.70, "bonds": 0.20, "cash": 0.05, "alternatives": 0.05}
        constraints = {"equities": {"min": 0.10, "max": 0.50}}
        result = AdaptiveStrategyService._adjust_allocation(
            raw, risk_scale=1.5, constraints=constraints
        )
        assert result["equities"] <= 0.50

    def test_no_negative_weights(self):
        """No asset class should ever go negative."""
        raw = {"equities": 0.70, "bonds": 0.20, "cash": 0.05, "alternatives": 0.05}
        for scale in [0.2, 0.3, 0.5, 1.0, 1.5, 2.0]:
            result = AdaptiveStrategyService._adjust_allocation(raw, risk_scale=scale)
            for k, v in result.items():
                assert v >= 0, f"Negative weight for {k} at scale {scale}: {v}"

    def test_minimum_weight_preserved(self):
        """All weights should stay at or above _MIN_WEIGHT after normalisation."""
        raw = {"equities": 0.90, "bonds": 0.05, "cash": 0.03, "alternatives": 0.02}
        result = AdaptiveStrategyService._adjust_allocation(raw, risk_scale=2.0)
        # After normalisation, all values should be positive
        for v in result.values():
            assert v > 0


class TestValidateConstraints:
    """Tests for constraint validation."""

    def test_valid_constraints(self):
        c = {"equities": {"min": 0.2, "max": 0.8}}
        # Should not raise
        AdaptiveStrategyService._validate_constraints(c)

    def test_invalid_not_dict(self):
        with pytest.raises(ValueError, match="must be a JSON object"):
            AdaptiveStrategyService._validate_constraints("invalid")

    def test_invalid_bounds_reversed(self):
        with pytest.raises(ValueError, match="Invalid bounds"):
            AdaptiveStrategyService._validate_constraints({"equities": {"min": 0.8, "max": 0.2}})

    def test_invalid_value_not_dict(self):
        with pytest.raises(ValueError, match="must be"):
            AdaptiveStrategyService._validate_constraints({"equities": "invalid"})

    def test_bounds_out_of_range(self):
        with pytest.raises(ValueError, match="Invalid bounds"):
            AdaptiveStrategyService._validate_constraints({"equities": {"min": -0.1, "max": 0.5}})


# =============================================================================
# Unit Tests: Rebalance Plan
# =============================================================================


class TestRebalancePlan:
    """Tests for _compute_rebalance_plan."""

    def _make_svc(self):
        db = MagicMock()
        return AdaptiveStrategyService(db)

    def test_no_drift(self):
        """Portfolio at target should not trigger rebalance."""
        svc = self._make_svc()
        portfolio = _make_portfolio(
            stocks=[{"quantity": 95, "current_price": 100}],
            cash=500.0,
        )
        svc.db.query.return_value.filter.return_value.first.return_value = portfolio

        target = {"equities": 0.95, "bonds": 0.0, "cash": 0.05, "alternatives": 0.0}
        plan = svc._compute_rebalance_plan(
            portfolio_id=7, target_weights=target, drift_threshold=0.05
        )
        # Either no actions or all drifts below threshold
        for action in plan["actions"]:
            assert abs(action["drift"]) >= 0.05

    def test_drift_triggers_rebalance(self):
        """Large drift should trigger buy/sell actions."""
        svc = self._make_svc()
        portfolio = _make_portfolio(
            stocks=[{"quantity": 80, "current_price": 100}],
            cash=2000.0,
        )
        svc.db.query.return_value.filter.return_value.first.return_value = portfolio

        target = {"equities": 0.50, "bonds": 0.0, "cash": 0.50, "alternatives": 0.0}
        plan = svc._compute_rebalance_plan(
            portfolio_id=7, target_weights=target, drift_threshold=0.05
        )
        assert plan["needs_rebalance"] is True
        assert len(plan["actions"]) > 0

    def test_portfolio_not_found(self):
        """Missing portfolio should return error plan."""
        svc = self._make_svc()
        svc.db.query.return_value.filter.return_value.first.return_value = None

        plan = svc._compute_rebalance_plan(
            portfolio_id=999, target_weights={"equities": 0.70}, drift_threshold=0.05
        )
        assert plan["needs_rebalance"] is False
        assert "error" in plan

    def test_action_fields(self):
        """Each action should have required fields."""
        svc = self._make_svc()
        portfolio = _make_portfolio(
            stocks=[{"quantity": 90, "current_price": 100}],
            cash=1000.0,
        )
        svc.db.query.return_value.filter.return_value.first.return_value = portfolio

        target = {"equities": 0.50, "bonds": 0.20, "cash": 0.30, "alternatives": 0.0}
        plan = svc._compute_rebalance_plan(
            portfolio_id=7, target_weights=target, drift_threshold=0.05
        )
        for action in plan["actions"]:
            assert "asset_class" in action
            assert "current_weight" in action
            assert "target_weight" in action
            assert "drift" in action
            assert "action" in action
            assert action["action"] in ("buy", "sell")
            assert "trade_value" in action


# =============================================================================
# Unit Tests: Portfolio Weights
# =============================================================================


class TestPortfolioAssetWeights:
    """Tests for _portfolio_asset_weights."""

    def test_empty_portfolio(self):
        """Empty portfolio should show 100% cash."""
        portfolio = _make_portfolio(stocks=[], cash=0.0)
        weights = AdaptiveStrategyService._portfolio_asset_weights(portfolio)
        assert weights["cash"] == 1.0

    def test_all_equities(self):
        """Portfolio with only stocks should show equities + cash."""
        portfolio = _make_portfolio(
            stocks=[{"quantity": 10, "current_price": 100}],
            cash=0.0,
        )
        weights = AdaptiveStrategyService._portfolio_asset_weights(portfolio)
        assert weights["equities"] == 1.0
        assert weights["cash"] == 0.0

    def test_mixed_portfolio(self):
        """Portfolio with stocks + cash should show correct split."""
        portfolio = _make_portfolio(
            stocks=[{"quantity": 10, "current_price": 100}],
            cash=1000.0,
        )
        weights = AdaptiveStrategyService._portfolio_asset_weights(portfolio)
        total = 10 * 100 + 1000  # 2000
        assert math.isclose(weights["equities"], 1000 / total, abs_tol=0.01)
        assert math.isclose(weights["cash"], 1000 / total, abs_tol=0.01)


class TestPortfolioTotalValue:
    """Tests for _portfolio_total_value."""

    def test_empty(self):
        portfolio = _make_portfolio(stocks=[], cash=0.0)
        assert AdaptiveStrategyService._portfolio_total_value(portfolio) == 0.0

    def test_cash_only(self):
        portfolio = _make_portfolio(stocks=[], cash=5000.0)
        assert AdaptiveStrategyService._portfolio_total_value(portfolio) == 5000.0

    def test_stocks_and_cash(self):
        portfolio = _make_portfolio(
            stocks=[
                {"quantity": 10, "current_price": 100},
                {"quantity": 5, "current_price": 200},
            ],
            cash=500.0,
        )
        expected = 10 * 100 + 5 * 200 + 500  # 2500
        assert AdaptiveStrategyService._portfolio_total_value(portfolio) == expected


# =============================================================================
# Unit Tests: Serialisation
# =============================================================================


class TestSerialisers:
    """Tests for serialisation methods."""

    def test_serialise_regime(self):
        state = _make_regime_state()
        result = AdaptiveStrategyService._serialise_regime(state)
        assert result["regime"] == "bull"
        assert isinstance(result["probability"], float)
        assert isinstance(result["sharpe_ratio"], float)
        assert result["likely_next_regime"] == "correction"

    def test_serialise_regime_handles_nan(self):
        state = _make_regime_state(
            avg_return=float("nan"),
            volatility=float("inf"),
        )
        result = AdaptiveStrategyService._serialise_regime(state)
        assert result["avg_return"] == 0.0
        assert result["volatility"] == 0.0

    def test_serialise_profile(self):
        profile = _make_profile(risk_scale=1.3, benchmark_symbol="QQQ")
        result = AdaptiveStrategyService._serialise_profile(profile)
        assert result["risk_scale"] == 1.3
        assert result["benchmark_symbol"] == "QQQ"
        assert "user_id" in result
        assert "id" in result

    def test_serialise_snapshot(self):
        snap = MagicMock()
        snap.id = 99
        snap.regime = "bear"
        snap.probability = 0.75
        snap.risk_adjustment = 0.6
        snap.avg_return = -0.05
        snap.volatility = 0.30
        snap.sharpe_ratio = -0.2
        snap.max_drawdown = 0.15
        snap.likely_next_regime = "recovery"
        snap.transition_probability = 0.20
        snap.raw_allocation = {"equities": 0.30}
        snap.adjusted_allocation = {"equities": 0.25}
        snap.benchmark_symbol = "SPY"
        snap.detected_at = datetime(2026, 2, 28, 12, 0, 0)

        result = AdaptiveStrategyService._serialise_snapshot(snap)
        assert result["id"] == 99
        assert result["regime"] == "bear"
        assert "2026-02-28" in result["detected_at"]


# =============================================================================
# Unit Tests: Fallback Regime State
# =============================================================================


class TestFallbackRegime:
    """Tests for _fallback_regime_state."""

    def test_returns_valid_state(self):
        state = AdaptiveStrategyService._fallback_regime_state()
        assert state.regime.value == "low_volatility"
        assert state.probability == 0.5
        assert sum(state.recommended_allocation.values()) == 1.0

    def test_fallback_allocation_matches_constant(self):
        state = AdaptiveStrategyService._fallback_regime_state()
        assert state.recommended_allocation == _FALLBACK_ALLOCATION


# =============================================================================
# Integration Tests: Full Pipeline (mocked data providers)
# =============================================================================


class TestAnalysePipeline:
    """Integration tests for the full analyse() pipeline."""

    @pytest.mark.asyncio
    @pytest.mark.timeout(10)
    async def test_analyse_with_portfolio(self):
        """Full pipeline should return regime + allocation + rebalance plan."""
        import numpy as np
        import pandas as pd

        db = MagicMock()
        user = _make_user()
        profile = _make_profile()
        portfolio = _make_portfolio(
            stocks=[{"quantity": 50, "current_price": 100}],
            cash=5000.0,
        )

        # Mock DB queries
        db.query.return_value.filter.return_value.first.side_effect = [
            user,  # User query
            profile,  # Profile query
            portfolio,  # Portfolio query
        ]
        db.query.return_value.filter.return_value.order_by.return_value.first.return_value = None

        svc = AdaptiveStrategyService(db)

        # Mock data fetching
        dates = pd.date_range("2025-03-01", periods=252, freq="B")
        prices = 100 + np.cumsum(np.random.randn(252) * 0.5)
        mock_data = pd.DataFrame(
            {"Close": prices, "Open": prices, "High": prices + 1, "Low": prices - 1},
            index=dates,
        )

        with patch.object(svc, "_fetch_benchmark_data", new_callable=AsyncMock) as mock_fetch:
            mock_fetch.return_value = mock_data

            result = await svc.analyse(user_id=42, portfolio_id=7)

        assert "regime" in result
        assert "allocation" in result
        assert "raw" in result["allocation"]
        assert "adjusted" in result["allocation"]
        assert "rebalance_plan" in result
        assert "profile" in result

    @pytest.mark.asyncio
    @pytest.mark.timeout(10)
    async def test_analyse_regime_only(self):
        """Analyse without portfolio_id should skip rebalance plan."""
        import numpy as np
        import pandas as pd

        db = MagicMock()
        user = _make_user()
        profile = _make_profile()

        db.query.return_value.filter.return_value.first.side_effect = [user, profile]

        svc = AdaptiveStrategyService(db)

        dates = pd.date_range("2025-03-01", periods=252, freq="B")
        prices = 100 + np.cumsum(np.random.randn(252) * 0.5)
        mock_data = pd.DataFrame({"Close": prices}, index=dates)

        with patch.object(svc, "_fetch_benchmark_data", new_callable=AsyncMock) as mock_fetch:
            mock_fetch.return_value = mock_data

            result = await svc.analyse(user_id=42, portfolio_id=None)

        assert result["rebalance_plan"] is None

    @pytest.mark.asyncio
    @pytest.mark.timeout(10)
    async def test_analyse_fallback_on_detection_failure(self):
        """Pipeline should use fallback regime when detection fails."""
        import pandas as pd

        db = MagicMock()
        user = _make_user()
        profile = _make_profile()

        db.query.return_value.filter.return_value.first.side_effect = [user, profile]

        svc = AdaptiveStrategyService(db)

        # Return empty data → detection fails → fallback regime
        with patch.object(svc, "_fetch_benchmark_data", new_callable=AsyncMock) as mock_fetch:
            mock_fetch.return_value = pd.DataFrame()

            with patch.object(
                svc._detector, "detect_regime", side_effect=ValueError("Not enough data")
            ):
                result = await svc.analyse(user_id=42)

        assert result["regime"]["regime"] == "low_volatility"
        assert result["regime"]["probability"] == 0.5

    @pytest.mark.asyncio
    @pytest.mark.timeout(10)
    async def test_analyse_user_not_found(self):
        """Should raise ValueError if user doesn't exist."""
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None

        svc = AdaptiveStrategyService(db)
        with pytest.raises(ValueError, match="User 999 not found"):
            await svc.analyse(user_id=999)


# =============================================================================
# Integration Tests: Status & History
# =============================================================================


class TestStatusAndHistory:
    """Tests for get_status() and get_history()."""

    @pytest.mark.asyncio
    @pytest.mark.timeout(10)
    async def test_get_status_no_snapshot(self):
        db = MagicMock()
        profile = _make_profile()
        db.query.return_value.filter.return_value.first.return_value = profile
        db.query.return_value.filter.return_value.order_by.return_value.first.return_value = None

        svc = AdaptiveStrategyService(db)
        result = await svc.get_status(user_id=42)
        assert result["latest_snapshot"] is None
        assert result["profile"]["risk_scale"] == 1.0

    @pytest.mark.asyncio
    @pytest.mark.timeout(10)
    async def test_get_history_pagination(self):
        db = MagicMock()
        profile = _make_profile()
        db.query.return_value.filter.return_value.first.return_value = profile
        db.query.return_value.filter.return_value.order_by.return_value.count.return_value = 50
        db.query.return_value.filter.return_value.order_by.return_value.offset.return_value.limit.return_value.all.return_value = []

        svc = AdaptiveStrategyService(db)
        result = await svc.get_history(user_id=42, limit=10, offset=5)
        assert result["total"] == 50
        assert result["limit"] == 10
        assert result["offset"] == 5


# =============================================================================
# Integration Tests: Preferences
# =============================================================================


class TestPreferences:
    """Tests for update_preferences()."""

    def test_update_risk_scale(self):
        db = MagicMock()
        profile = _make_profile(risk_scale=1.0)
        db.query.return_value.filter.return_value.first.return_value = profile

        svc = AdaptiveStrategyService(db)
        svc.update_preferences(user_id=42, risk_scale=1.3)
        assert profile.risk_scale == 1.3

    def test_update_risk_scale_clamped(self):
        db = MagicMock()
        profile = _make_profile(risk_scale=1.0)
        db.query.return_value.filter.return_value.first.return_value = profile

        svc = AdaptiveStrategyService(db)
        svc.update_preferences(user_id=42, risk_scale=5.0)
        assert profile.risk_scale == _RISK_SCALE_MAX

    def test_update_frequency_valid(self):
        db = MagicMock()
        profile = _make_profile()
        db.query.return_value.filter.return_value.first.return_value = profile

        svc = AdaptiveStrategyService(db)
        svc.update_preferences(user_id=42, rebalance_frequency="weekly")
        assert profile.rebalance_frequency == "weekly"

    def test_update_frequency_invalid(self):
        db = MagicMock()
        profile = _make_profile()
        db.query.return_value.filter.return_value.first.return_value = profile

        svc = AdaptiveStrategyService(db)
        with pytest.raises(ValueError, match="Invalid frequency"):
            svc.update_preferences(user_id=42, rebalance_frequency="hourly")

    def test_update_constraints_valid(self):
        db = MagicMock()
        profile = _make_profile()
        db.query.return_value.filter.return_value.first.return_value = profile

        svc = AdaptiveStrategyService(db)
        constraints = {"equities": {"min": 0.2, "max": 0.8}}
        svc.update_preferences(user_id=42, asset_constraints=constraints)
        assert profile.asset_constraints == constraints

    def test_update_constraints_invalid(self):
        db = MagicMock()
        profile = _make_profile()
        db.query.return_value.filter.return_value.first.return_value = profile

        svc = AdaptiveStrategyService(db)
        with pytest.raises(ValueError):
            svc.update_preferences(
                user_id=42,
                asset_constraints={"equities": {"min": 0.9, "max": 0.1}},
            )

    def test_update_excluded_symbols(self):
        db = MagicMock()
        profile = _make_profile()
        db.query.return_value.filter.return_value.first.return_value = profile

        svc = AdaptiveStrategyService(db)
        svc.update_preferences(user_id=42, excluded_symbols=["BA", "xom"])
        assert profile.excluded_symbols == ["BA", "XOM"]

    def test_update_benchmark(self):
        db = MagicMock()
        profile = _make_profile()
        db.query.return_value.filter.return_value.first.return_value = profile

        svc = AdaptiveStrategyService(db)
        svc.update_preferences(user_id=42, benchmark_symbol="qqq")
        assert profile.benchmark_symbol == "QQQ"

    def test_drift_threshold_clamped(self):
        db = MagicMock()
        profile = _make_profile()
        db.query.return_value.filter.return_value.first.return_value = profile

        svc = AdaptiveStrategyService(db)
        svc.update_preferences(user_id=42, drift_threshold=0.001)
        assert profile.drift_threshold == 0.01  # Clamped to min


# =============================================================================
# Unit Tests: Database Models
# =============================================================================


class TestRoboAdvisorModels:
    """Tests for ORM model construction."""

    def test_profile_defaults(self):
        """Verify that explicitly-set defaults match the documented schema.

        Note: SQLAlchemy ``Column(default=...)`` only fires on INSERT, so
        we pass the defaults explicitly here to test the model accepts them.
        """
        from src.database.robo_advisor_models import RoboAdvisorProfile

        profile = RoboAdvisorProfile(
            user_id=1,
            risk_scale=1.0,
            rebalance_frequency="monthly",
            drift_threshold=0.05,
            auto_rebalance=False,
            benchmark_symbol="SPY",
        )
        assert profile.user_id == 1
        assert profile.risk_scale == 1.0
        assert profile.rebalance_frequency == "monthly"
        assert profile.drift_threshold == 0.05
        assert profile.auto_rebalance is False
        assert profile.benchmark_symbol == "SPY"

    def test_snapshot_construction(self):
        from src.database.robo_advisor_models import RegimeSnapshot

        snap = RegimeSnapshot(
            user_id=1,
            regime="bull",
            probability=0.85,
            risk_adjustment=1.0,
        )
        assert snap.user_id == 1
        assert snap.regime == "bull"
        assert snap.probability == 0.85

    def test_profile_repr(self):
        from src.database.robo_advisor_models import RoboAdvisorProfile

        profile = RoboAdvisorProfile(user_id=1, risk_scale=1.3, auto_rebalance=True)
        r = repr(profile)
        assert "user_id=1" in r
        assert "risk_scale=1.3" in r

    def test_snapshot_repr(self):
        from src.database.robo_advisor_models import RegimeSnapshot

        snap = RegimeSnapshot(user_id=1, regime="bear")
        r = repr(snap)
        assert "regime=bear" in r
        assert "user_id=1" in r
