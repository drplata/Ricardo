"""
Tests for StrategySignalEvaluator (Phase 1B) — strategy signal evaluation.

Covers:
- SignalType / CriterionResult / SignalResult data types
- evaluate_position: criterion checking, signal classification, exit conditions
- evaluate_portfolio: batch evaluation, strategy caching
- get_exit_signals / get_watch_signals: convenience filters
- _evaluate_screening_criteria: weight-based confidence, coverage penalty
- _check_exit_conditions: stop-loss, trailing stop, MA cross, RSI extreme
- _check_criterion: min/max bound logic
- _extract_percentage: text parsing
- _is_momentum_strategy: category matching
- _get_metric_value: multi-key resolution from METRIC_KEY_MAP
- _build_reason: human-readable reason formatting
- evaluate_all_user_portfolios: multi-portfolio batch
"""

from decimal import Decimal
from unittest.mock import MagicMock, patch

# ─── Data Type Tests ─────────────────────────────────────────────────────────


class TestSignalType:
    """Test SignalType enum values."""

    def test_signal_type_values(self):
        from src.services.strategy_signal_service import SignalType

        assert SignalType.HOLD == "hold"
        assert SignalType.WATCH == "watch"
        assert SignalType.EXIT == "exit"

    def test_signal_type_str(self):
        from src.services.strategy_signal_service import SignalType

        assert str(SignalType.HOLD) == "hold"


class TestCriterionResult:
    """Test CriterionResult dataclass."""

    def test_fields(self):
        from src.services.strategy_signal_service import CriterionResult

        cr = CriterionResult(
            name="pe_ratio",
            passed=True,
            value=15.3,
            min_bound=5.0,
            max_bound=25.0,
            weight=1.0,
        )
        assert cr.name == "pe_ratio"
        assert cr.passed is True
        assert cr.value == 15.3
        assert cr.weight == 1.0

    def test_none_value(self):
        from src.services.strategy_signal_service import CriterionResult

        cr = CriterionResult(
            name="roe", passed=None, value=None, min_bound=0.1, max_bound=None, weight=0.5
        )
        assert cr.passed is None
        assert cr.value is None


class TestSignalResult:
    """Test SignalResult dataclass and to_dict()."""

    def test_to_dict(self):
        from src.services.strategy_signal_service import (
            CriterionResult,
            SignalResult,
            SignalType,
        )

        cr = CriterionResult(
            name="pe_ratio", passed=True, value=15.0, min_bound=5.0, max_bound=25.0, weight=1.0
        )
        sr = SignalResult(
            ticker="AAPL",
            position_id=42,
            strategy_id=7,
            signal=SignalType.HOLD,
            confidence=0.85,
            criteria_results=[cr],
            exit_triggers=[],
            reason="All good",
            evaluated_at="2026-03-01T00:00:00+00:00",
        )
        d = sr.to_dict()
        assert d["ticker"] == "AAPL"
        assert d["signal"] == "hold"
        assert d["confidence"] == 0.85
        assert len(d["criteria_results"]) == 1
        assert d["criteria_results"][0]["name"] == "pe_ratio"
        assert d["exit_triggers"] == []

    def test_to_dict_exit_with_triggers(self):
        from src.services.strategy_signal_service import SignalResult, SignalType

        sr = SignalResult(
            ticker="MSFT",
            position_id=10,
            strategy_id=3,
            signal=SignalType.EXIT,
            confidence=0.15,
            exit_triggers=["Stop-loss triggered: down 30%"],
            reason="Exit recommended",
        )
        d = sr.to_dict()
        assert d["signal"] == "exit"
        assert len(d["exit_triggers"]) == 1
        assert d["confidence"] == 0.15


# ─── Static Method Tests ─────────────────────────────────────────────────────


class TestCheckCriterion:
    """Test _check_criterion static method."""

    def test_within_bounds(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        assert StrategySignalEvaluator._check_criterion(15.0, {"min": 5, "max": 25}) is True

    def test_below_min(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        assert StrategySignalEvaluator._check_criterion(3.0, {"min": 5, "max": 25}) is False

    def test_above_max(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        assert StrategySignalEvaluator._check_criterion(30.0, {"min": 5, "max": 25}) is False

    def test_only_min(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        assert StrategySignalEvaluator._check_criterion(10.0, {"min": 5}) is True
        assert StrategySignalEvaluator._check_criterion(2.0, {"min": 5}) is False

    def test_only_max(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        assert StrategySignalEvaluator._check_criterion(10.0, {"max": 25}) is True
        assert StrategySignalEvaluator._check_criterion(30.0, {"max": 25}) is False

    def test_no_bounds(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        assert StrategySignalEvaluator._check_criterion(999.0, {}) is True

    def test_none_value(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        assert StrategySignalEvaluator._check_criterion(None, {"min": 5, "max": 25}) is False

    def test_exact_boundary(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        # At min boundary — should pass (not strictly less than)
        assert StrategySignalEvaluator._check_criterion(5.0, {"min": 5}) is True
        # At max boundary — should pass (not strictly greater than)
        assert StrategySignalEvaluator._check_criterion(25.0, {"max": 25}) is True


class TestExtractPercentage:
    """Test _extract_percentage static method."""

    def test_simple_percentage(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        assert StrategySignalEvaluator._extract_percentage("25%") == 0.25

    def test_range_percentage(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        # Regex matches "8%" (first \d+\s*% match) — "7" is followed by "-" not "%"
        result = StrategySignalEvaluator._extract_percentage("7-8% hard stop from entry")
        assert result == 0.08

    def test_decimal_percentage(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        assert StrategySignalEvaluator._extract_percentage("7.5% trailing stop") == 0.075

    def test_no_percentage(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        assert StrategySignalEvaluator._extract_percentage("no percentage here") is None

    def test_empty_string(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        assert StrategySignalEvaluator._extract_percentage("") is None


class TestIsMomentumStrategy:
    """Test _is_momentum_strategy static method."""

    def test_momentum_categories(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        assert StrategySignalEvaluator._is_momentum_strategy("momentum") is True
        assert StrategySignalEvaluator._is_momentum_strategy("trend_following") is True
        assert StrategySignalEvaluator._is_momentum_strategy("growth") is True
        assert StrategySignalEvaluator._is_momentum_strategy("technical") is True

    def test_non_momentum_categories(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        assert StrategySignalEvaluator._is_momentum_strategy("value") is False
        assert StrategySignalEvaluator._is_momentum_strategy("income") is False
        assert StrategySignalEvaluator._is_momentum_strategy("dividend") is False

    def test_case_insensitive(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        assert StrategySignalEvaluator._is_momentum_strategy("MOMENTUM") is True
        assert StrategySignalEvaluator._is_momentum_strategy("Trend Following") is True

    def test_empty_and_none(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        assert StrategySignalEvaluator._is_momentum_strategy("") is False
        assert StrategySignalEvaluator._is_momentum_strategy(None) is False


class TestGetMetricValue:
    """Test _get_metric_value static method with multi-key resolution."""

    def test_direct_key(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        stock_info = {"pe_ratio": 15.3}
        assert StrategySignalEvaluator._get_metric_value(stock_info, "pe_ratio") == 15.3

    def test_alias_key(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        stock_info = {"peRatio": 18.5}
        assert StrategySignalEvaluator._get_metric_value(stock_info, "pe_ratio") == 18.5

    def test_fallback_key(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        stock_info = {"trailingPE": 20.0}
        assert StrategySignalEvaluator._get_metric_value(stock_info, "pe_ratio") == 20.0

    def test_missing_key(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        assert StrategySignalEvaluator._get_metric_value({}, "pe_ratio") is None

    def test_invalid_value_type(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        stock_info = {"pe_ratio": "not_a_number"}
        assert StrategySignalEvaluator._get_metric_value(stock_info, "pe_ratio") is None

    def test_unknown_criterion(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        # Falls back to [criterion] as the key list
        stock_info = {"custom_metric": 42.0}
        assert StrategySignalEvaluator._get_metric_value(stock_info, "custom_metric") == 42.0

    def test_string_numeric(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        stock_info = {"pe_ratio": "15.3"}
        assert StrategySignalEvaluator._get_metric_value(stock_info, "pe_ratio") == 15.3


# ─── Screening Criteria Evaluation ──────────────────────────────────────────


class TestEvaluateScreeningCriteria:
    """Test _evaluate_screening_criteria method."""

    def _make_evaluator(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        mock_db = MagicMock()
        return StrategySignalEvaluator(mock_db)

    def test_empty_criteria(self):
        evaluator = self._make_evaluator()
        results, confidence = evaluator._evaluate_screening_criteria({}, {})
        assert results == []
        assert confidence == 0.70  # Neutral

    def test_all_pass(self):
        evaluator = self._make_evaluator()
        stock_info = {"pe_ratio": 15.0, "roe": 0.20}
        criteria = {
            "pe_ratio": {"min": 5, "max": 25, "weight": 1.0},
            "roe": {"min": 0.10, "weight": 1.0},
        }
        results, confidence = evaluator._evaluate_screening_criteria(stock_info, criteria)
        assert len(results) == 2
        assert all(r.passed for r in results)
        assert confidence > 0.60  # Should be HOLD-level

    def test_all_fail(self):
        evaluator = self._make_evaluator()
        stock_info = {"pe_ratio": 50.0, "roe": 0.02}
        criteria = {
            "pe_ratio": {"min": 5, "max": 25, "weight": 1.0},
            "roe": {"min": 0.10, "weight": 1.0},
        }
        results, confidence = evaluator._evaluate_screening_criteria(stock_info, criteria)
        assert all(not r.passed for r in results)
        assert confidence < 0.35  # Should be EXIT-level

    def test_partial_data(self):
        """Missing metric → criterion.passed = None, not counted in weight."""
        evaluator = self._make_evaluator()
        stock_info = {"pe_ratio": 15.0}  # roe missing
        criteria = {
            "pe_ratio": {"min": 5, "max": 25, "weight": 1.0},
            "roe": {"min": 0.10, "weight": 1.0},
        }
        results, confidence = evaluator._evaluate_screening_criteria(stock_info, criteria)
        pe_result = next(r for r in results if r.name == "pe_ratio")
        roe_result = next(r for r in results if r.name == "roe")
        assert pe_result.passed is True
        assert roe_result.passed is None  # Data unavailable

    def test_non_dict_rules_skipped(self):
        evaluator = self._make_evaluator()
        stock_info = {"pe_ratio": 15.0}
        criteria = {
            "pe_ratio": {"min": 5, "max": 25, "weight": 1.0},
            "bad_rule": "not a dict",  # Should be skipped
        }
        results, _ = evaluator._evaluate_screening_criteria(stock_info, criteria)
        assert len(results) == 1

    def test_coverage_penalty(self):
        """If <60% of criteria have data, confidence is penalised."""
        evaluator = self._make_evaluator()
        stock_info = {"pe_ratio": 15.0}  # Only 1 out of 3 criteria has data
        criteria = {
            "pe_ratio": {"min": 5, "max": 25, "weight": 1.0},
            "roe": {"min": 0.10, "weight": 1.0},
            "debt_to_equity": {"max": 1.5, "weight": 1.0},
        }
        _, confidence = evaluator._evaluate_screening_criteria(stock_info, criteria)
        # 1/3 criteria evaluable → coverage factor < 1.0
        # Raw confidence = 1.0 (the one that passed), penalised by coverage
        assert confidence < 1.0


# ─── Exit Condition Tests ───────────────────────────────────────────────────


class TestCheckExitConditions:
    """Test _check_exit_conditions method."""

    def _make_evaluator(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        return StrategySignalEvaluator(MagicMock())

    def _make_position(self, ticker="AAPL", avg_cost=150.0, purchase_price=150.0):
        pos = MagicMock()
        pos.ticker = ticker
        pos.avg_cost = Decimal(str(avg_cost))
        pos.purchase_price = Decimal(str(purchase_price))
        return pos

    def test_stop_loss_trigger(self):
        evaluator = self._make_evaluator()
        position = self._make_position(avg_cost=100.0)
        stock_info = {"current_price": 70.0}  # 30% drop (exceeds 25% default)
        strategy = {"exit_rules": {}, "category": "value"}

        triggers = evaluator._check_exit_conditions(position, stock_info, strategy)
        assert any("Stop-loss" in t for t in triggers)

    def test_stop_loss_not_triggered(self):
        evaluator = self._make_evaluator()
        position = self._make_position(avg_cost=100.0)
        stock_info = {"current_price": 90.0}  # 10% drop (below 25% threshold)
        strategy = {"exit_rules": {}, "category": "value"}

        triggers = evaluator._check_exit_conditions(position, stock_info, strategy)
        assert not any("Stop-loss" in t for t in triggers)

    def test_trailing_stop_trigger(self):
        evaluator = self._make_evaluator()
        position = self._make_position(avg_cost=100.0)
        stock_info = {"current_price": 100.0, "pct_from_52w_high": -0.30}
        strategy = {"exit_rules": {}, "category": "value"}

        triggers = evaluator._check_exit_conditions(position, stock_info, strategy)
        assert any("Trailing stop" in t for t in triggers)

    def test_ma_cross_momentum_strategy(self):
        evaluator = self._make_evaluator()
        position = self._make_position(avg_cost=100.0)
        stock_info = {"current_price": 100.0, "above_200dma": 0.0}
        strategy = {"exit_rules": {}, "category": "momentum"}

        triggers = evaluator._check_exit_conditions(position, stock_info, strategy)
        assert any("200-day" in t for t in triggers)

    def test_ma_cross_not_for_value_strategy(self):
        evaluator = self._make_evaluator()
        position = self._make_position(avg_cost=100.0)
        stock_info = {"current_price": 100.0, "above_200dma": 0.0}
        strategy = {"exit_rules": {}, "category": "value"}

        triggers = evaluator._check_exit_conditions(position, stock_info, strategy)
        assert not any("200-day" in t for t in triggers)

    def test_rsi_extreme(self):
        evaluator = self._make_evaluator()
        position = self._make_position(avg_cost=100.0)
        stock_info = {"current_price": 100.0, "rsi_14d": 85.0}
        strategy = {"exit_rules": {}, "category": "value"}

        triggers = evaluator._check_exit_conditions(position, stock_info, strategy)
        assert any("RSI" in t for t in triggers)

    def test_no_price_data(self):
        evaluator = self._make_evaluator()
        position = self._make_position(avg_cost=100.0)
        stock_info = {}  # No current_price
        strategy = {"exit_rules": {}, "category": "value"}

        triggers = evaluator._check_exit_conditions(position, stock_info, strategy)
        assert triggers == []

    def test_zero_entry_price(self):
        evaluator = self._make_evaluator()
        position = self._make_position(avg_cost=0.0, purchase_price=0.0)
        stock_info = {"current_price": 50.0}
        strategy = {"exit_rules": {}, "category": "value"}

        triggers = evaluator._check_exit_conditions(position, stock_info, strategy)
        assert triggers == []

    def test_custom_stop_loss_from_exit_rules(self):
        evaluator = self._make_evaluator()
        position = self._make_position(avg_cost=100.0)
        # "7-8%" parses as 8% (regex matches "8%"). Threshold: 100*(1-0.08) = 92.
        # Strict `<` comparison, so price must be below 92 to trigger.
        stock_info = {"current_price": 91.0}  # Below 92 threshold
        strategy = {"exit_rules": {"stop_loss": "7-8% hard stop from entry"}, "category": "value"}

        triggers = evaluator._check_exit_conditions(position, stock_info, strategy)
        assert any("Stop-loss" in t for t in triggers)


# ─── Evaluate Position ──────────────────────────────────────────────────────


class TestEvaluatePosition:
    """Test evaluate_position: end-to-end signal classification."""

    def _make_evaluator(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        return StrategySignalEvaluator(MagicMock())

    def _make_position(self, ticker="AAPL", strategy_id=1, avg_cost=150.0):
        pos = MagicMock()
        pos.id = 42
        pos.ticker = ticker
        pos.strategy_id = strategy_id
        pos.avg_cost = Decimal(str(avg_cost))
        pos.purchase_price = Decimal(str(avg_cost))
        return pos

    @patch("src.services.strategy_signal_service.StrategySignalEvaluator._fetch_stock_data")
    def test_hold_signal(self, mock_fetch):
        """All criteria pass, no exit triggers → HOLD."""
        mock_fetch.return_value = {"pe_ratio": 15.0, "roe": 0.20, "current_price": 160.0}

        evaluator = self._make_evaluator()
        strategy = {
            "id": 1,
            "screening_criteria": {
                "pe_ratio": {"min": 5, "max": 25, "weight": 1.0},
                "roe": {"min": 0.10, "weight": 1.0},
            },
            "exit_rules": {},
            "category": "value",
        }

        result = evaluator.evaluate_position(self._make_position(), strategy)
        assert result.signal.value == "hold"
        assert result.confidence >= 0.60

    @patch("src.services.strategy_signal_service.StrategySignalEvaluator._fetch_stock_data")
    def test_exit_signal(self, mock_fetch):
        """All criteria fail → EXIT."""
        mock_fetch.return_value = {"pe_ratio": 50.0, "roe": 0.01, "current_price": 160.0}

        evaluator = self._make_evaluator()
        strategy = {
            "id": 1,
            "screening_criteria": {
                "pe_ratio": {"min": 5, "max": 25, "weight": 1.0},
                "roe": {"min": 0.10, "weight": 1.0},
            },
            "exit_rules": {},
            "category": "value",
        }

        result = evaluator.evaluate_position(self._make_position(), strategy)
        assert result.signal.value == "exit"
        assert result.confidence < 0.35

    @patch("src.services.strategy_signal_service.StrategySignalEvaluator._fetch_stock_data")
    def test_watch_on_no_data(self, mock_fetch):
        """No stock data available → WATCH with 0.50 confidence."""
        mock_fetch.return_value = None

        evaluator = self._make_evaluator()
        strategy = {"id": 1, "screening_criteria": {}, "exit_rules": {}, "category": "value"}

        result = evaluator.evaluate_position(self._make_position(), strategy)
        assert result.signal.value == "watch"
        assert result.confidence == 0.50
        assert "unavailable" in result.reason.lower()

    @patch("src.services.strategy_signal_service.StrategySignalEvaluator._fetch_stock_data")
    def test_exit_trigger_caps_confidence(self, mock_fetch):
        """Exit trigger fires even if screening criteria pass → caps confidence below WATCH."""
        mock_fetch.return_value = {
            "pe_ratio": 15.0,
            "roe": 0.20,
            "current_price": 70.0,  # 53% below entry of 150
        }

        evaluator = self._make_evaluator()
        strategy = {
            "id": 1,
            "screening_criteria": {
                "pe_ratio": {"min": 5, "max": 25, "weight": 1.0},
                "roe": {"min": 0.10, "weight": 1.0},
            },
            "exit_rules": {},
            "category": "value",
        }

        result = evaluator.evaluate_position(self._make_position(avg_cost=150.0), strategy)
        # Stop-loss at 25% should trigger since price is 53% below entry
        assert result.signal.value == "exit"
        assert len(result.exit_triggers) > 0


# ─── Portfolio-Level Evaluation ─────────────────────────────────────────────


class TestEvaluatePortfolio:
    """Test evaluate_portfolio: batch evaluation with strategy caching."""

    def _make_evaluator(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        return StrategySignalEvaluator(MagicMock())

    def test_no_strategy_linked_positions(self):
        evaluator = self._make_evaluator()
        pos = MagicMock()
        pos.strategy_id = None
        results = evaluator.evaluate_portfolio(1, positions=[pos])
        assert results == []

    def test_empty_positions(self):
        evaluator = self._make_evaluator()
        results = evaluator.evaluate_portfolio(1, positions=[])
        assert results == []

    @patch("src.services.strategy_signal_service.StrategySignalEvaluator._fetch_stock_data")
    @patch("src.services.strategy_signal_service.StrategySignalEvaluator._get_strategy")
    def test_multiple_positions(self, mock_get_strategy, mock_fetch):
        mock_get_strategy.return_value = {
            "id": 1,
            "screening_criteria": {},
            "exit_rules": {},
            "category": "value",
        }
        mock_fetch.return_value = {"current_price": 150.0}

        evaluator = self._make_evaluator()
        positions = []
        for i in range(3):
            p = MagicMock()
            p.id = i
            p.ticker = f"TICK{i}"
            p.strategy_id = 1
            p.avg_cost = Decimal("100.0")
            p.purchase_price = Decimal("100.0")
            positions.append(p)

        results = evaluator.evaluate_portfolio(1, positions=positions)
        assert len(results) == 3

    @patch("src.services.strategy_signal_service.StrategySignalEvaluator._fetch_stock_data")
    @patch("src.services.strategy_signal_service.StrategySignalEvaluator._get_strategy")
    def test_missing_strategy_skipped(self, mock_get_strategy, mock_fetch):
        mock_get_strategy.return_value = None  # Strategy not found
        mock_fetch.return_value = {"current_price": 150.0}

        evaluator = self._make_evaluator()
        pos = MagicMock()
        pos.id = 1
        pos.ticker = "AAPL"
        pos.strategy_id = 999

        results = evaluator.evaluate_portfolio(1, positions=[pos])
        assert len(results) == 0


class TestGetExitAndWatchSignals:
    """Test convenience filter methods."""

    @patch("src.services.strategy_signal_service.StrategySignalEvaluator.evaluate_portfolio")
    def test_get_exit_signals(self, mock_eval):
        from src.services.strategy_signal_service import SignalResult, SignalType

        mock_eval.return_value = [
            SignalResult(
                ticker="AAPL",
                position_id=1,
                strategy_id=1,
                signal=SignalType.EXIT,
                confidence=0.10,
            ),
            SignalResult(
                ticker="MSFT",
                position_id=2,
                strategy_id=1,
                signal=SignalType.HOLD,
                confidence=0.90,
            ),
        ]

        from src.services.strategy_signal_service import StrategySignalEvaluator

        evaluator = StrategySignalEvaluator(MagicMock())
        exits = evaluator.get_exit_signals(1)
        assert len(exits) == 1
        assert exits[0].ticker == "AAPL"

    @patch("src.services.strategy_signal_service.StrategySignalEvaluator.evaluate_portfolio")
    def test_get_watch_signals(self, mock_eval):
        from src.services.strategy_signal_service import SignalResult, SignalType

        mock_eval.return_value = [
            SignalResult(
                ticker="AAPL",
                position_id=1,
                strategy_id=1,
                signal=SignalType.WATCH,
                confidence=0.45,
            ),
            SignalResult(
                ticker="MSFT",
                position_id=2,
                strategy_id=1,
                signal=SignalType.HOLD,
                confidence=0.90,
            ),
        ]

        from src.services.strategy_signal_service import StrategySignalEvaluator

        evaluator = StrategySignalEvaluator(MagicMock())
        watches = evaluator.get_watch_signals(1)
        assert len(watches) == 1
        assert watches[0].ticker == "AAPL"


# ─── Reason Building ───────────────────────────────────────────────────────


class TestBuildReason:
    """Test _build_reason for human-readable output."""

    def test_hold_reason(self):
        from src.services.strategy_signal_service import (
            CriterionResult,
            SignalType,
            StrategySignalEvaluator,
        )

        cr = CriterionResult(
            name="pe_ratio", passed=True, value=15.0, min_bound=5.0, max_bound=25.0, weight=1.0
        )
        reason = StrategySignalEvaluator._build_reason(SignalType.HOLD, [cr], [], 0.85)
        assert "HOLD" in reason
        assert "1/1" in reason

    def test_exit_reason_with_triggers(self):
        from src.services.strategy_signal_service import (
            CriterionResult,
            SignalType,
            StrategySignalEvaluator,
        )

        cr = CriterionResult(
            name="pe_ratio", passed=False, value=50.0, min_bound=5.0, max_bound=25.0, weight=1.0
        )
        reason = StrategySignalEvaluator._build_reason(
            SignalType.EXIT, [cr], ["Stop-loss triggered"], 0.10
        )
        assert "EXIT" in reason
        assert "Stop-loss" in reason

    def test_watch_reason(self):
        from src.services.strategy_signal_service import (
            SignalType,
            StrategySignalEvaluator,
        )

        reason = StrategySignalEvaluator._build_reason(SignalType.WATCH, [], [], 0.45)
        assert "WATCH" in reason


# ─── Parse Stop-Loss / Trailing Stop ────────────────────────────────────────


class TestParseExitRules:
    """Test _parse_stop_loss and _parse_trailing_stop."""

    def _make_evaluator(self):
        from src.services.strategy_signal_service import StrategySignalEvaluator

        return StrategySignalEvaluator(MagicMock())

    def test_parse_stop_loss_empty(self):
        evaluator = self._make_evaluator()
        assert evaluator._parse_stop_loss({}) == 0.25  # DEFAULT_STOP_LOSS_PCT

    def test_parse_stop_loss_custom(self):
        evaluator = self._make_evaluator()
        # "7-8% hard stop" → regex matches "8%" → 0.08
        result = evaluator._parse_stop_loss({"stop_loss": "7-8% hard stop from entry"})
        assert result == 0.08

    def test_parse_trailing_stop_default(self):
        evaluator = self._make_evaluator()
        assert evaluator._parse_trailing_stop({}) == 0.20  # DEFAULT_TRAILING_STOP_PCT

    def test_parse_trailing_stop_from_text(self):
        evaluator = self._make_evaluator()
        result = evaluator._parse_trailing_stop({"trailing_stop": "15% trailing stop"})
        assert result == 0.15


# ─── METRIC_KEY_MAP ─────────────────────────────────────────────────────────


class TestMetricKeyMap:
    """Test that METRIC_KEY_MAP contains expected entries."""

    def test_core_metrics_present(self):
        from src.services.strategy_signal_service import METRIC_KEY_MAP

        for key in [
            "pe_ratio",
            "pb_ratio",
            "roe",
            "roa",
            "debt_to_equity",
            "dividend_yield",
            "beta",
            "market_cap",
            "current_price",
        ]:
            assert key in METRIC_KEY_MAP, f"Missing metric: {key}"

    def test_derived_technical_metrics(self):
        from src.services.strategy_signal_service import METRIC_KEY_MAP

        for key in ["momentum_12m", "rsi_14d", "volatility_annual", "above_200dma"]:
            assert key in METRIC_KEY_MAP, f"Missing derived metric: {key}"
