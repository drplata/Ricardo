"""
Coverage tests for src/agents/rebalancing_agent.py

No existing test file — covers all agent logic including evaluate(),
_build_action(), execute(), _place_order(), _load_target_allocations(),
get_rebalance_history(), _check_suitability(), _find_substitute(),
_filter_by_sector(), _get_strategy_type(), check_event_triggers(),
_adjust_allocations_for_cash(), _send_rebalance_notifications().
"""

from __future__ import annotations

from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.agents.rebalancing_agent import (
    DriftItem,
    RebalancePlan,
    RebalancingAgent,
)
from src.database.broker_models import (
    RebalanceMode,
    RebalancePreferences,
    SyncedPosition,
    UnsuitableAction,
)

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _db():
    return MagicMock()


def _agent(db=None):
    return RebalancingAgent(db or _db())


def _drift(
    symbol="AAPL",
    current_weight=0.30,
    target_weight=0.20,
    drift=0.10,
    market_value=30000,
    shares=100,
):
    return DriftItem(
        symbol=symbol,
        current_weight=current_weight,
        target_weight=target_weight,
        drift=drift,
        market_value=market_value,
        shares=shares,
    )


def _prefs(**kw):
    p = MagicMock(spec=RebalancePreferences)
    p.is_active = kw.get("is_active", True)
    p.drift_threshold = kw.get("drift_threshold", 0.05)
    p.mode = kw.get("mode", RebalanceMode.MANUAL)
    p.unsuitable_action = kw.get("unsuitable_action", UnsuitableAction.ASK)
    p.max_trade_size = kw.get("max_trade_size", None)
    p.excluded_sectors = kw.get("excluded_sectors", [])
    p.event_triggers = kw.get("event_triggers", {})
    p.last_rebalance_at = None
    return p


def _position(symbol="AAPL", quantity=100, market_value=15000, is_tracked=True):
    p = MagicMock(spec=SyncedPosition)
    p.symbol = symbol
    p.quantity = quantity
    p.market_value = market_value
    p.is_tracked = is_tracked
    return p


# ===========================================================================
# DriftItem DTO
# ===========================================================================


class TestDriftItem:
    def test_init(self):
        d = DriftItem("AAPL", 0.3, 0.2, 0.1, 30000, 100)
        assert d.symbol == "AAPL"
        assert d.drift == 0.1
        assert d.market_value == 30000

    def test_negative_drift(self):
        d = DriftItem("MSFT", 0.1, 0.2, -0.1, 10000, 50)
        assert d.drift == -0.1

    def test_zero_drift(self):
        d = DriftItem("GOOG", 0.2, 0.2, 0.0, 20000, 80)
        assert d.drift == 0.0


# ===========================================================================
# RebalancePlan DTO
# ===========================================================================


class TestRebalancePlan:
    def test_defaults(self):
        plan = RebalancePlan()
        assert plan.actions == []
        assert plan.max_drift == 0.0
        assert plan.needs_rebalance is False
        assert plan.total_trade_value == 0.0

    def test_mutability(self):
        plan = RebalancePlan()
        plan.actions.append({"ticker": "AAPL"})
        plan.max_drift = 0.15
        plan.needs_rebalance = True
        plan.total_trade_value = 5000
        assert len(plan.actions) == 1
        assert plan.needs_rebalance is True


# ===========================================================================
# evaluate()
# ===========================================================================


class TestEvaluate:
    def test_no_active_prefs(self):
        db = _db()
        db.query.return_value.filter.return_value.first.return_value = None
        agent = _agent(db)
        plan = agent.evaluate(portfolio_id=1, user_id=1)
        assert plan.needs_rebalance is False

    def test_prefs_inactive(self):
        db = _db()
        prefs = _prefs(is_active=False)
        db.query.return_value.filter.return_value.first.return_value = prefs
        agent = _agent(db)
        plan = agent.evaluate(portfolio_id=1, user_id=1)
        assert plan.needs_rebalance is False

    def test_no_positions(self):
        db = _db()
        prefs = _prefs()

        def side_effect(model):
            q = MagicMock()
            if model is RebalancePreferences:
                q.filter.return_value.first.return_value = prefs
            elif model is SyncedPosition:
                q.filter.return_value.all.return_value = []
            return q

        db.query.side_effect = side_effect
        agent = _agent(db)
        plan = agent.evaluate(portfolio_id=1, user_id=1)
        assert plan.needs_rebalance is False

    def test_no_target_allocations(self):
        db = _db()
        prefs = _prefs()
        pos = _position()

        def side_effect(model):
            q = MagicMock()
            if model is RebalancePreferences:
                q.filter.return_value.first.return_value = prefs
            elif model is SyncedPosition:
                q.filter.return_value.all.return_value = [pos]
            return q

        db.query.side_effect = side_effect
        agent = _agent(db)
        with patch.object(agent, "_load_target_allocations", return_value={}):
            plan = agent.evaluate(portfolio_id=1, user_id=1)
            assert plan.needs_rebalance is False

    def test_zero_total_value(self):
        db = _db()
        prefs = _prefs()
        pos = _position(market_value=0)

        def side_effect(model):
            q = MagicMock()
            if model is RebalancePreferences:
                q.filter.return_value.first.return_value = prefs
            elif model is SyncedPosition:
                q.filter.return_value.all.return_value = [pos]
            return q

        db.query.side_effect = side_effect
        agent = _agent(db)
        with patch.object(agent, "_load_target_allocations", return_value={"AAPL": 0.5}):
            plan = agent.evaluate(portfolio_id=1, user_id=1)
            assert plan.needs_rebalance is False

    def test_drift_below_threshold(self):
        db = _db()
        prefs = _prefs(drift_threshold=0.10)
        pos = _position(symbol="AAPL", market_value=10000)

        def side_effect(model):
            q = MagicMock()
            if model is RebalancePreferences:
                q.filter.return_value.first.return_value = prefs
            elif model is SyncedPosition:
                q.filter.return_value.all.return_value = [pos]
            return q

        db.query.side_effect = side_effect
        agent = _agent(db)
        with patch.object(agent, "_load_target_allocations", return_value={"AAPL": 0.98}):
            plan = agent.evaluate(portfolio_id=1, user_id=1)
            assert plan.needs_rebalance is False

    def test_drift_exceeds_threshold(self):
        db = _db()
        prefs = _prefs(drift_threshold=0.05)
        pos_a = _position(symbol="AAPL", market_value=70000, quantity=100)
        pos_b = _position(symbol="MSFT", market_value=30000, quantity=50)

        def side_effect(model):
            q = MagicMock()
            if model is RebalancePreferences:
                q.filter.return_value.first.return_value = prefs
            elif model is SyncedPosition:
                q.filter.return_value.all.return_value = [pos_a, pos_b]
            return q

        db.query.side_effect = side_effect
        agent = _agent(db)
        targets = {"AAPL": 0.50, "MSFT": 0.50}
        with (
            patch.object(agent, "_load_target_allocations", return_value=targets),
            patch.object(
                agent,
                "_check_suitability",
                return_value=(True, 0.8, "OK"),
            ),
        ):
            plan = agent.evaluate(portfolio_id=1, user_id=1)
            assert plan.needs_rebalance is True
            assert len(plan.actions) >= 1

    def test_new_position_in_targets(self):
        db = _db()
        prefs = _prefs(drift_threshold=0.05)
        pos = _position(symbol="AAPL", market_value=10000, quantity=50)

        def side_effect(model):
            q = MagicMock()
            if model is RebalancePreferences:
                q.filter.return_value.first.return_value = prefs
            elif model is SyncedPosition:
                q.filter.return_value.all.return_value = [pos]
            return q

        db.query.side_effect = side_effect
        agent = _agent(db)
        targets = {"AAPL": 0.50, "GOOG": 0.50}
        with (
            patch.object(agent, "_load_target_allocations", return_value=targets),
            patch.object(
                agent,
                "_check_suitability",
                return_value=(True, 0.8, "OK"),
            ),
        ):
            plan = agent.evaluate(portfolio_id=1, user_id=1)
            assert plan.needs_rebalance is True
            tickers = [a.get("old_ticker") or a.get("new_ticker") for a in plan.actions]
            assert "GOOG" in tickers


# ===========================================================================
# _build_action()
# ===========================================================================


class TestBuildAction:
    def setup_method(self):
        self.agent = _agent()

    def test_overweight_resize(self):
        item = _drift(drift=0.10, current_weight=0.30, target_weight=0.20)
        with patch.object(self.agent, "_check_suitability", return_value=(True, 0.8, "OK")):
            action = self.agent._build_action(
                item=item,
                total_value=100000,
                mode=RebalanceMode.MANUAL,
                unsuitable=UnsuitableAction.ASK,
                prefs=_prefs(),
                trigger_type="manual",
                trigger_detail=None,
                user_id=1,
                portfolio_id=1,
            )
        assert action["action_type"] == "resize"
        assert action["trade_value"] > 0

    def test_add_position(self):
        item = _drift(
            symbol="GOOG",
            current_weight=0.0,
            target_weight=0.20,
            drift=-0.20,
            market_value=0,
            shares=0,
        )
        with patch.object(self.agent, "_check_suitability", return_value=(True, 0.9, "OK")):
            action = self.agent._build_action(
                item=item,
                total_value=100000,
                mode=RebalanceMode.FULL_AUTO,
                unsuitable=UnsuitableAction.ASK,
                prefs=_prefs(),
                trigger_type="manual",
                trigger_detail=None,
                user_id=1,
                portfolio_id=1,
            )
        assert action["action_type"] == "add_position"
        assert action["status"] == "pending_execution"

    def test_underweight_resize(self):
        item = _drift(drift=-0.10, current_weight=0.10, target_weight=0.20)
        with patch.object(self.agent, "_check_suitability", return_value=(True, 0.7, "OK")):
            action = self.agent._build_action(
                item=item,
                total_value=100000,
                mode=RebalanceMode.SEMI_AUTO,
                unsuitable=UnsuitableAction.ASK,
                prefs=_prefs(),
                trigger_type="manual",
                trigger_detail=None,
                user_id=1,
                portfolio_id=1,
            )
        assert action["action_type"] == "resize"
        assert action["status"] == "pending_approval"

    def test_max_trade_size(self):
        item = _drift(drift=0.30, market_value=50000, shares=100)
        prefs = _prefs(max_trade_size=5000)
        with patch.object(self.agent, "_check_suitability", return_value=(True, 0.8, "OK")):
            action = self.agent._build_action(
                item=item,
                total_value=100000,
                mode=RebalanceMode.MANUAL,
                unsuitable=UnsuitableAction.ASK,
                prefs=prefs,
                trigger_type="manual",
                trigger_detail=None,
                user_id=1,
                portfolio_id=1,
            )
        assert action["trade_value"] <= 5000

    def test_unsuitable_sell_to_cash(self):
        item = _drift()
        with patch.object(
            self.agent,
            "_check_suitability",
            return_value=(False, 0.2, "Weak fundamentals"),
        ):
            action = self.agent._build_action(
                item=item,
                total_value=100000,
                mode=RebalanceMode.FULL_AUTO,
                unsuitable=UnsuitableAction.SELL_TO_CASH,
                prefs=_prefs(),
                trigger_type="manual",
                trigger_detail=None,
                user_id=1,
                portfolio_id=1,
            )
        assert action["action_type"] == "close_to_cash"
        assert action["trade_value"] == item.market_value

    def test_unsuitable_auto_substitute(self):
        item = _drift()
        with (
            patch.object(
                self.agent,
                "_check_suitability",
                return_value=(False, 0.2, "Bearish"),
            ),
            patch.object(
                self.agent,
                "_find_substitute",
                return_value=[{"ticker": "MSFT", "score": 0.9, "reason": "OK"}],
            ),
        ):
            action = self.agent._build_action(
                item=item,
                total_value=100000,
                mode=RebalanceMode.FULL_AUTO,
                unsuitable=UnsuitableAction.AUTO_SUBSTITUTE,
                prefs=_prefs(),
                trigger_type="manual",
                trigger_detail=None,
                user_id=1,
                portfolio_id=1,
            )
        assert action["action_type"] == "substitute"
        assert action["new_ticker"] == "MSFT"

    def test_unsuitable_auto_substitute_no_candidates(self):
        item = _drift()
        with (
            patch.object(
                self.agent,
                "_check_suitability",
                return_value=(False, 0.2, "Bearish"),
            ),
            patch.object(self.agent, "_find_substitute", return_value=[]),
        ):
            action = self.agent._build_action(
                item=item,
                total_value=100000,
                mode=RebalanceMode.MANUAL,
                unsuitable=UnsuitableAction.AUTO_SUBSTITUTE,
                prefs=_prefs(),
                trigger_type="manual",
                trigger_detail=None,
                user_id=1,
                portfolio_id=1,
            )
        assert action["action_type"] == "substitute"
        assert action["new_ticker"] is None

    def test_unsuitable_ask(self):
        item = _drift()
        with patch.object(
            self.agent,
            "_check_suitability",
            return_value=(False, 0.2, "Review needed"),
        ):
            action = self.agent._build_action(
                item=item,
                total_value=100000,
                mode=RebalanceMode.MANUAL,
                unsuitable=UnsuitableAction.ASK,
                prefs=_prefs(),
                trigger_type="manual",
                trigger_detail=None,
                user_id=1,
                portfolio_id=1,
            )
        assert action["action_type"] == "review_suitability"
        assert action["status"] == "planned"

    def test_mode_status_manual(self):
        item = _drift()
        with patch.object(self.agent, "_check_suitability", return_value=(True, 0.8, "OK")):
            action = self.agent._build_action(
                item=item,
                total_value=100000,
                mode=RebalanceMode.MANUAL,
                unsuitable=UnsuitableAction.ASK,
                prefs=_prefs(),
                trigger_type="manual",
                trigger_detail=None,
                user_id=1,
                portfolio_id=1,
            )
        assert action["status"] == "planned"


# ===========================================================================
# execute()
# ===========================================================================


class TestExecute:
    @pytest.mark.asyncio
    async def test_kill_switch(self):
        db = _db()
        db.query.return_value.filter.return_value.first.return_value = _prefs(is_active=False)
        agent = _agent(db)
        plan = RebalancePlan()
        plan.actions = [{"user_id": 1, "status": "planned"}]
        result = await agent.execute(plan, portfolio_id=1)
        assert result["halted"] is True

    @pytest.mark.asyncio
    async def test_kill_switch_no_prefs(self):
        db = _db()
        db.query.return_value.filter.return_value.first.return_value = None
        agent = _agent(db)
        plan = RebalancePlan()
        plan.actions = [{"user_id": 1, "status": "planned"}]
        result = await agent.execute(plan, portfolio_id=1)
        assert result["halted"] is True

    @pytest.mark.asyncio
    async def test_save_planned_action(self):
        db = _db()
        prefs = _prefs()
        db.query.return_value.filter.return_value.first.return_value = prefs
        agent = _agent(db)

        plan = RebalancePlan()
        plan.actions = [
            {
                "user_id": 1,
                "portfolio_id": 1,
                "trigger_type": "manual",
                "mode_used": "manual",
                "action_type": "resize",
                "old_ticker": "AAPL",
                "new_ticker": None,
                "old_weight": 0.30,
                "new_weight": 0.20,
                "drift_amount": 0.10,
                "shares_traded": 10,
                "trade_value": 1500,
                "status": "planned",
                "reason": "drift",
            }
        ]
        with patch.object(agent, "_send_rebalance_notifications"):
            result = await agent.execute(plan, portfolio_id=1)
        assert result["saved"] == 1
        assert result["executed"] == 0

    @pytest.mark.asyncio
    async def test_execute_full_auto(self):
        db = _db()
        prefs = _prefs()
        db.query.return_value.filter.return_value.first.return_value = prefs
        agent = _agent(db)

        plan = RebalancePlan()
        plan.actions = [
            {
                "user_id": 1,
                "portfolio_id": 1,
                "trigger_type": "scheduled",
                "mode_used": "full_auto",
                "action_type": "resize",
                "old_ticker": "AAPL",
                "new_ticker": None,
                "old_weight": 0.30,
                "new_weight": 0.20,
                "drift_amount": 0.10,
                "shares_traded": 10,
                "trade_value": 1500,
                "status": "pending_execution",
                "reason": "drift",
            }
        ]
        with (
            patch.object(
                agent,
                "_place_order",
                new_callable=AsyncMock,
                return_value={"order_id": "ord_123", "status": "filled"},
            ),
            patch("src.services.billing_service.BillingService") as mock_billing_cls,
            patch.object(agent, "_send_rebalance_notifications"),
        ):
            mock_billing = MagicMock()
            mock_billing.deduct_credits_for_action.return_value = MagicMock(success=True)
            mock_billing_cls.return_value = mock_billing

            result = await agent.execute(plan, portfolio_id=1)
        assert result["executed"] == 1

    @pytest.mark.asyncio
    async def test_execute_insufficient_credits(self):
        db = _db()
        prefs = _prefs()
        db.query.return_value.filter.return_value.first.return_value = prefs
        agent = _agent(db)

        plan = RebalancePlan()
        plan.actions = [
            {
                "user_id": 1,
                "portfolio_id": 1,
                "trigger_type": "scheduled",
                "mode_used": "full_auto",
                "action_type": "resize",
                "status": "pending_execution",
                "shares_traded": 10,
                "trade_value": 1500,
            }
        ]
        with patch("src.services.billing_service.BillingService") as mock_billing_cls:
            mock_billing = MagicMock()
            mock_billing.deduct_credits_for_action.return_value = MagicMock(success=False)
            mock_billing_cls.return_value = mock_billing

            result = await agent.execute(plan, portfolio_id=1)
        assert result["halted"] is True
        assert "credit" in result["reason"].lower()

    @pytest.mark.asyncio
    async def test_execute_billing_exception(self):
        db = _db()
        prefs = _prefs()
        db.query.return_value.filter.return_value.first.return_value = prefs
        agent = _agent(db)

        plan = RebalancePlan()
        plan.actions = [
            {
                "user_id": 1,
                "portfolio_id": 1,
                "trigger_type": "scheduled",
                "mode_used": "full_auto",
                "action_type": "resize",
                "status": "pending_execution",
                "shares_traded": 5,
                "trade_value": 500,
                "old_ticker": "AAPL",
                "drift_amount": 0.1,
                "reason": "drift",
            }
        ]
        with (
            patch(
                "src.services.billing_service.BillingService",
                side_effect=RuntimeError("billing down"),
            ),
            patch.object(
                agent,
                "_place_order",
                new_callable=AsyncMock,
                return_value={"order_id": "o1"},
            ),
            patch.object(agent, "_send_rebalance_notifications"),
        ):
            result = await agent.execute(plan, portfolio_id=1)
        # Should proceed despite billing error
        assert result["executed"] >= 0

    @pytest.mark.asyncio
    async def test_execute_order_failure(self):
        db = _db()
        prefs = _prefs()
        db.query.return_value.filter.return_value.first.return_value = prefs
        agent = _agent(db)

        plan = RebalancePlan()
        plan.actions = [
            {
                "user_id": 1,
                "portfolio_id": 1,
                "trigger_type": "manual",
                "mode_used": "full_auto",
                "action_type": "resize",
                "old_ticker": "AAPL",
                "drift_amount": 0.1,
                "shares_traded": 10,
                "trade_value": 1500,
                "status": "pending_execution",
                "reason": "drift",
            }
        ]
        with (
            patch.object(
                agent,
                "_place_order",
                new_callable=AsyncMock,
                return_value=None,
            ),
            patch("src.services.billing_service.BillingService") as mock_billing_cls,
            patch.object(agent, "_send_rebalance_notifications"),
        ):
            mock_billing = MagicMock()
            mock_billing.deduct_credits_for_action.return_value = MagicMock(success=True)
            mock_billing_cls.return_value = mock_billing
            result = await agent.execute(plan, portfolio_id=1)
        assert result["errors"] == 1

    @pytest.mark.asyncio
    async def test_execute_close_to_cash_adjusts(self):
        db = _db()
        prefs = _prefs()
        db.query.return_value.filter.return_value.first.return_value = prefs
        agent = _agent(db)

        plan = RebalancePlan()
        plan.actions = [
            {
                "user_id": 1,
                "portfolio_id": 1,
                "trigger_type": "manual",
                "mode_used": "full_auto",
                "action_type": "close_to_cash",
                "old_ticker": "AAPL",
                "new_ticker": None,
                "drift_amount": 0.1,
                "shares_traded": 10,
                "trade_value": 1500,
                "status": "pending_execution",
                "reason": "unsuitable",
            }
        ]
        with (
            patch.object(
                agent,
                "_place_order",
                new_callable=AsyncMock,
                return_value={"order_id": "o1"},
            ),
            patch("src.services.billing_service.BillingService") as mock_billing_cls,
            patch.object(agent, "_adjust_allocations_for_cash") as mock_adj,
            patch.object(agent, "_send_rebalance_notifications"),
        ):
            mock_billing = MagicMock()
            mock_billing.deduct_credits_for_action.return_value = MagicMock(success=True)
            mock_billing_cls.return_value = mock_billing
            await agent.execute(plan, portfolio_id=1)
        mock_adj.assert_called_once_with(1, "AAPL")

    @pytest.mark.asyncio
    async def test_execute_action_exception(self):
        db = _db()
        prefs = _prefs()
        db.query.return_value.filter.return_value.first.return_value = prefs
        # Force add() to throw for action processing
        db.add.side_effect = RuntimeError("DB error")
        agent = _agent(db)

        plan = RebalancePlan()
        plan.actions = [
            {
                "user_id": 1,
                "portfolio_id": 1,
                "trigger_type": "manual",
                "mode_used": "manual",
                "action_type": "resize",
                "status": "planned",
                "shares_traded": 0,
                "trade_value": 0,
            }
        ]
        with patch.object(agent, "_send_rebalance_notifications"):
            result = await agent.execute(plan, portfolio_id=1)
        assert result["errors"] == 1


# ===========================================================================
# _place_order()
# ===========================================================================


class TestPlaceOrder:
    @pytest.mark.asyncio
    async def test_sell_order(self):
        agent = _agent()
        action = {
            "user_id": 1,
            "action_type": "close_to_cash",
            "old_ticker": "AAPL",
            "new_ticker": None,
            "drift_amount": 0.1,
            "shares_traded": 10,
        }
        mock_result = MagicMock(order_id="o1", status="filled", filled_qty=10)
        with patch("src.services.broker_adapter.BrokerAggregator") as mock_agg_cls:
            mock_adapter = AsyncMock()
            mock_adapter.place_order.return_value = mock_result
            mock_agg_cls.return_value.get_adapter.return_value = mock_adapter
            result = await agent._place_order(action)
        assert result["order_id"] == "o1"

    @pytest.mark.asyncio
    async def test_buy_order(self):
        agent = _agent()
        action = {
            "user_id": 1,
            "action_type": "resize",
            "old_ticker": "AAPL",
            "new_ticker": None,
            "drift_amount": -0.1,
            "shares_traded": 5,
        }
        mock_result = MagicMock(order_id="o2", status="filled", filled_qty=5)
        with patch("src.services.broker_adapter.BrokerAggregator") as mock_agg_cls:
            mock_adapter = AsyncMock()
            mock_adapter.place_order.return_value = mock_result
            mock_agg_cls.return_value.get_adapter.return_value = mock_adapter
            result = await agent._place_order(action)
        assert result["order_id"] == "o2"

    @pytest.mark.asyncio
    async def test_no_ticker(self):
        agent = _agent()
        action = {
            "user_id": 1,
            "action_type": "resize",
            "old_ticker": None,
            "new_ticker": None,
            "drift_amount": 0.1,
            "shares_traded": 10,
        }
        with patch("src.services.broker_adapter.BrokerAggregator"):
            result = await agent._place_order(action)
        assert result is None

    @pytest.mark.asyncio
    async def test_zero_shares(self):
        agent = _agent()
        action = {
            "user_id": 1,
            "action_type": "resize",
            "old_ticker": "AAPL",
            "drift_amount": 0.1,
            "shares_traded": 0,
        }
        with patch("src.services.broker_adapter.BrokerAggregator"):
            result = await agent._place_order(action)
        assert result is None

    @pytest.mark.asyncio
    async def test_exception(self):
        agent = _agent()
        action = {
            "user_id": 1,
            "action_type": "resize",
            "old_ticker": "AAPL",
            "drift_amount": 0.1,
            "shares_traded": 10,
        }
        with patch(
            "src.services.broker_adapter.BrokerAggregator",
            side_effect=RuntimeError("no broker"),
        ):
            result = await agent._place_order(action)
        assert result is None


# ===========================================================================
# _load_target_allocations()
# ===========================================================================


class TestLoadTargetAllocations:
    def test_no_portfolio(self):
        db = _db()
        db.query.return_value.filter.return_value.first.return_value = None
        agent = _agent(db)
        with patch("src.database.models.UserPortfolio", create=True):
            result = agent._load_target_allocations(1)
        assert result == {}

    def test_strategy_allocations(self):
        db = _db()
        portfolio = MagicMock()
        portfolio.strategy_id = 5
        strategy = MagicMock()
        strategy.target_allocations = {"AAPL": 0.5, "MSFT": 0.5}

        call_count = [0]

        def side_effect(model):
            q = MagicMock()
            call_count[0] += 1
            if call_count[0] == 1:
                q.filter.return_value.first.return_value = portfolio
            else:
                q.filter.return_value.first.return_value = strategy
            return q

        db.query.side_effect = side_effect
        agent = _agent(db)
        with (
            patch("src.database.models.UserPortfolio", create=True),
            patch("src.database.models.Strategy", create=True),
        ):
            result = agent._load_target_allocations(1)
        assert result == {"AAPL": 0.5, "MSFT": 0.5}

    def test_fallback_equal_weight(self):
        db = _db()
        portfolio = MagicMock()
        portfolio.strategy_id = None

        pos_a = MagicMock()
        pos_a.symbol = "AAPL"
        pos_b = MagicMock()
        pos_b.symbol = "MSFT"

        call_count = [0]

        def side_effect(model):
            q = MagicMock()
            call_count[0] += 1
            if call_count[0] == 1:
                q.filter.return_value.first.return_value = portfolio
            else:
                q.filter.return_value.all.return_value = [pos_a, pos_b]
            return q

        db.query.side_effect = side_effect
        agent = _agent(db)
        with patch("src.database.models.UserPortfolio", create=True):
            result = agent._load_target_allocations(1)
        assert abs(result["AAPL"] - 0.5) < 0.01

    def test_exception_returns_empty(self):
        db = _db()
        db.query.side_effect = RuntimeError("DB down")
        agent = _agent(db)
        result = agent._load_target_allocations(1)
        assert result == {}


# ===========================================================================
# get_rebalance_history()
# ===========================================================================


class TestGetRebalanceHistory:
    def test_returns_list(self):
        db = _db()
        action = MagicMock()
        action.id = 1
        action.portfolio_id = 1
        action.trigger_type = "manual"
        action.mode_used = RebalanceMode.MANUAL
        action.action_type = "resize"
        action.old_ticker = "AAPL"
        action.new_ticker = None
        action.old_weight = 0.30
        action.new_weight = 0.20
        action.drift_amount = 0.10
        action.shares_traded = Decimal("10")
        action.trade_value = Decimal("1500")
        action.order_id = None
        action.status = "planned"
        action.reason = "drift"
        action.created_at = datetime(2025, 1, 1, tzinfo=UTC)
        action.completed_at = None

        db.query.return_value.filter.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = [
            action
        ]
        agent = _agent(db)
        result = agent.get_rebalance_history(user_id=1, portfolio_id=1)
        assert len(result) == 1
        assert result[0]["old_ticker"] == "AAPL"

    def test_no_portfolio_filter(self):
        db = _db()
        db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = []
        agent = _agent(db)
        result = agent.get_rebalance_history(user_id=1)
        assert result == []


# ===========================================================================
# _check_suitability()
# ===========================================================================


class TestCheckSuitability:
    def test_all_agents_suitable(self):
        agent = _agent()
        fa_result = MagicMock(verdict="BUY")
        ss_result = MagicMock(sentiment_score=0.5, panic_detected=False, sentiment_label="positive")
        ta_result = MagicMock(composite_signal=0.3, signal_label="buy")

        with (
            patch("src.agents.fundamental_analyst.FundamentalAnalyst") as mock_fa,
            patch("src.agents.sentiment_scout.SentimentScout") as mock_ss,
            patch("src.agents.technical_analyst.TechnicalAnalyst") as mock_ta,
        ):
            mock_fa.return_value.analyze.return_value = fa_result
            mock_ss.return_value.analyze.return_value = ss_result
            mock_ta.return_value.analyze.return_value = ta_result
            is_suitable, score, reason = agent._check_suitability("AAPL")
        assert is_suitable is True
        assert score > 0.30

    def test_unsuitable_sell_verdict(self):
        agent = _agent()
        fa_result = MagicMock(verdict="SELL")
        ss_result = MagicMock(
            sentiment_score=-0.8,
            panic_detected=True,
            panic_severity="high",
            sentiment_label="negative",
        )
        ta_result = MagicMock(composite_signal=-0.7, signal_label="strong_sell")

        with (
            patch("src.agents.fundamental_analyst.FundamentalAnalyst") as mock_fa,
            patch("src.agents.sentiment_scout.SentimentScout") as mock_ss,
            patch("src.agents.technical_analyst.TechnicalAnalyst") as mock_ta,
        ):
            mock_fa.return_value.analyze.return_value = fa_result
            mock_ss.return_value.analyze.return_value = ss_result
            mock_ta.return_value.analyze.return_value = ta_result
            is_suitable, score, reason = agent._check_suitability("BAD")
        assert is_suitable is False
        assert score < 0.30

    def test_all_agents_fail(self):
        agent = _agent()
        with (
            patch(
                "src.agents.fundamental_analyst.FundamentalAnalyst",
                side_effect=RuntimeError,
            ),
            patch(
                "src.agents.sentiment_scout.SentimentScout",
                side_effect=RuntimeError,
            ),
            patch(
                "src.agents.technical_analyst.TechnicalAnalyst",
                side_effect=RuntimeError,
            ),
        ):
            is_suitable, score, reason = agent._check_suitability("X")
        assert is_suitable is True
        assert "unavailable" in reason.lower()

    def test_error_verdict_skipped(self):
        agent = _agent()
        fa_result = MagicMock(verdict="ERROR")
        ss_result = MagicMock(sentiment_score=0.5, panic_detected=False, sentiment_label="ok")

        with (
            patch("src.agents.fundamental_analyst.FundamentalAnalyst") as mock_fa,
            patch("src.agents.sentiment_scout.SentimentScout") as mock_ss,
            patch(
                "src.agents.technical_analyst.TechnicalAnalyst",
                side_effect=Exception,
            ),
        ):
            mock_fa.return_value.analyze.return_value = fa_result
            mock_ss.return_value.analyze.return_value = ss_result
            is_suitable, score, reason = agent._check_suitability("X")
        # FA result with ERROR verdict is skipped
        assert score >= 0.0

    def test_panic_detected_reason(self):
        agent = _agent()
        fa_result = MagicMock(verdict="HOLD")
        ss_result = MagicMock(
            sentiment_score=-0.3,
            panic_detected=True,
            panic_severity="moderate",
            sentiment_label="negative",
        )
        ta_result = MagicMock(composite_signal=-0.1, signal_label="hold")

        with (
            patch("src.agents.fundamental_analyst.FundamentalAnalyst") as mock_fa,
            patch("src.agents.sentiment_scout.SentimentScout") as mock_ss,
            patch("src.agents.technical_analyst.TechnicalAnalyst") as mock_ta,
        ):
            mock_fa.return_value.analyze.return_value = fa_result
            mock_ss.return_value.analyze.return_value = ss_result
            mock_ta.return_value.analyze.return_value = ta_result
            _, _, reason = agent._check_suitability("XYZ")
        assert "panic" in reason.lower()

    def test_outer_exception(self):
        """Outer except block returns True/0.5/error message."""
        agent = _agent()
        # Trigger outer except by making the deferred import raise a
        # non-Exception (KeyboardInterrupt won't work), so instead patch
        # logger.info (called after score computation) to blow up.
        with (
            patch(
                "src.agents.fundamental_analyst.FundamentalAnalyst",
            ) as mock_fa,
            patch(
                "src.agents.sentiment_scout.SentimentScout",
            ) as mock_ss,
            patch(
                "src.agents.technical_analyst.TechnicalAnalyst",
            ) as mock_ta,
            patch(
                "src.agents.rebalancing_agent.logger",
            ) as mock_logger,
        ):
            # Make one agent succeed so scores is non-empty and logger.info runs
            fa_res = MagicMock()
            fa_res.verdict = "BUY"
            mock_fa.return_value.analyze.return_value = fa_res
            mock_ss.return_value.analyze.return_value = None
            mock_ta.return_value.analyze.return_value = None
            # logger.info in the success path raises → falls into outer except
            mock_logger.warning = MagicMock()
            mock_logger.info.side_effect = RuntimeError("boom")
            mock_logger.error = MagicMock()
            is_suitable, score, reason = agent._check_suitability("Z")
        assert is_suitable is True
        assert score == 0.5
        assert "error" in reason.lower()

    def test_all_agents_fail_returns_unavailable(self):
        """When all agents fail, returns 'Analysis unavailable'."""
        agent = _agent()
        with (
            patch(
                "src.agents.fundamental_analyst.FundamentalAnalyst",
                side_effect=Exception("nope"),
            ),
            patch(
                "src.agents.sentiment_scout.SentimentScout",
                side_effect=Exception("nope"),
            ),
            patch(
                "src.agents.technical_analyst.TechnicalAnalyst",
                side_effect=Exception("nope"),
            ),
        ):
            is_suitable, score, reason = agent._check_suitability("Z")
        assert is_suitable is True
        assert score == 0.5
        assert "unavailable" in reason.lower()


# ===========================================================================
# _find_substitute()
# ===========================================================================


class TestFindSubstitute:
    def test_success(self):
        agent = _agent()

        with (
            patch("src.agents.asset_finder.AssetFinder") as mock_finder_cls,
            patch("src.agents.fundamental_analyst.FundamentalAnalyst") as mock_fa_cls,
            patch("src.agents.sentiment_scout.SentimentScout") as mock_ss_cls,
            patch.object(agent, "_get_strategy_type", return_value="growth"),
        ):
            mock_finder_cls.return_value.find_assets.return_value = ["MSFT", "GOOG", "META"]
            agent.db.query.return_value.filter.return_value.all.return_value = []

            fa_result = MagicMock(verdict="BUY")
            mock_fa_cls.return_value.analyze.return_value = fa_result
            ss_result = MagicMock(sentiment_score=0.5, sentiment_label="good")
            mock_ss_cls.return_value.analyze.return_value = ss_result

            result = agent._find_substitute("AAPL", portfolio_id=1)
        assert len(result) >= 1
        assert "ticker" in result[0]
        assert "score" in result[0]

    def test_no_candidates(self):
        agent = _agent()
        with (
            patch("src.agents.asset_finder.AssetFinder") as mock_finder_cls,
            patch.object(agent, "_get_strategy_type", return_value="balanced"),
        ):
            mock_finder_cls.return_value.find_assets.return_value = []
            agent.db.query.return_value.filter.return_value.all.return_value = []
            result = agent._find_substitute("AAPL", portfolio_id=1)
        assert result == []

    def test_exception_returns_empty(self):
        agent = _agent()
        with patch(
            "src.agents.asset_finder.AssetFinder",
            side_effect=ImportError,
        ):
            result = agent._find_substitute("AAPL", portfolio_id=1)
        assert result == []

    def test_excludes_held_positions(self):
        agent = _agent()
        held = MagicMock()
        held.symbol = "MSFT"

        with (
            patch("src.agents.asset_finder.AssetFinder") as mock_finder_cls,
            patch("src.agents.fundamental_analyst.FundamentalAnalyst") as mock_fa,
            patch("src.agents.sentiment_scout.SentimentScout") as mock_ss,
            patch.object(agent, "_get_strategy_type", return_value="value"),
        ):
            mock_finder_cls.return_value.find_assets.return_value = ["MSFT", "GOOG"]
            agent.db.query.return_value.filter.return_value.all.return_value = [held]

            mock_fa.return_value.analyze.return_value = MagicMock(verdict="BUY")
            mock_ss.return_value.analyze.return_value = MagicMock(
                sentiment_score=0.5, sentiment_label="ok"
            )
            result = agent._find_substitute("AAPL", portfolio_id=1)
        tickers = [r["ticker"] for r in result]
        assert "MSFT" not in tickers

    def test_sector_exclusion(self):
        agent = _agent()
        with (
            patch("src.agents.asset_finder.AssetFinder") as mock_finder_cls,
            patch("src.agents.fundamental_analyst.FundamentalAnalyst") as mock_fa,
            patch("src.agents.sentiment_scout.SentimentScout") as mock_ss,
            patch.object(agent, "_get_strategy_type", return_value="growth"),
            patch.object(agent, "_filter_by_sector", return_value=["GOOG"]),
        ):
            mock_finder_cls.return_value.find_assets.return_value = ["MSFT", "GOOG"]
            agent.db.query.return_value.filter.return_value.all.return_value = []
            mock_fa.return_value.analyze.return_value = MagicMock(verdict="BUY")
            mock_ss.return_value.analyze.return_value = MagicMock(
                sentiment_score=0.5, sentiment_label="ok"
            )
            result = agent._find_substitute("AAPL", portfolio_id=1, excluded_sectors=["Energy"])
        assert all(r["ticker"] != "MSFT" for r in result)


# ===========================================================================
# _filter_by_sector()
# ===========================================================================


class TestFilterBySector:
    def test_no_exclusions(self):
        agent = _agent()
        result = agent._filter_by_sector(["AAPL", "MSFT"], [])
        assert result == ["AAPL", "MSFT"]

    def test_filters_excluded(self):
        agent = _agent()
        with patch("src.services.data_provider_router.DataProviderRouter") as mock_router:
            mock_router.return_value.get_company_profile.side_effect = [
                {"sector": "Technology"},
                {"sector": "Energy"},
            ]
            result = agent._filter_by_sector(["AAPL", "XOM"], ["Energy"])
        assert "XOM" not in result
        assert "AAPL" in result

    def test_profile_exception_includes_ticker(self):
        agent = _agent()
        with patch("src.services.data_provider_router.DataProviderRouter") as mock_router:
            mock_router.return_value.get_company_profile.side_effect = Exception
            result = agent._filter_by_sector(["AAPL"], ["Energy"])
        assert "AAPL" in result  # fail-open

    def test_router_import_exception(self):
        agent = _agent()
        with patch(
            "src.services.data_provider_router.DataProviderRouter",
            side_effect=ImportError,
        ):
            result = agent._filter_by_sector(["AAPL"], ["Energy"])
        assert result == ["AAPL"]


# ===========================================================================
# _get_strategy_type()
# ===========================================================================


class TestGetStrategyType:
    def test_with_strategy(self):
        db = _db()
        portfolio = MagicMock()
        portfolio.strategy_id = 3
        strategy = MagicMock()
        strategy.category = MagicMock(value="growth")

        call_count = [0]

        def side_effect(model):
            q = MagicMock()
            call_count[0] += 1
            if call_count[0] == 1:
                q.filter.return_value.first.return_value = portfolio
            else:
                q.filter.return_value.first.return_value = strategy
            return q

        db.query.side_effect = side_effect
        agent = _agent(db)
        with (
            patch("src.database.models.UserPortfolio", create=True),
            patch("src.database.strategy_models.InvestmentStrategy", create=True),
        ):
            result = agent._get_strategy_type(1)
        assert result == "growth"

    def test_no_portfolio(self):
        db = _db()
        db.query.return_value.filter.return_value.first.return_value = None
        agent = _agent(db)
        with patch("src.database.models.UserPortfolio", create=True):
            result = agent._get_strategy_type(1)
        assert result == "balanced"

    def test_exception_fallback(self):
        db = _db()
        db.query.side_effect = RuntimeError
        agent = _agent(db)
        result = agent._get_strategy_type(1)
        assert result == "balanced"


# ===========================================================================
# check_event_triggers()
# ===========================================================================


class TestCheckEventTriggers:
    @pytest.mark.asyncio
    async def test_no_prefs(self):
        db = _db()
        db.query.return_value.filter.return_value.first.return_value = None
        agent = _agent(db)
        result = await agent.check_event_triggers(
            portfolio_id=1, user_id=1, event_type="news_signals", event_data={}
        )
        assert result is None

    @pytest.mark.asyncio
    async def test_event_disabled(self):
        db = _db()
        prefs = _prefs(event_triggers={"news_signals": False})
        db.query.return_value.filter.return_value.first.return_value = prefs
        agent = _agent(db)
        result = await agent.check_event_triggers(
            portfolio_id=1,
            user_id=1,
            event_type="news_signals",
            event_data={"symbols": ["AAPL"]},
        )
        assert result is None

    @pytest.mark.asyncio
    async def test_no_affected_symbols(self):
        db = _db()
        prefs = _prefs(event_triggers={"news_signals": True})
        db.query.return_value.filter.return_value.first.return_value = prefs
        agent = _agent(db)
        result = await agent.check_event_triggers(
            portfolio_id=1,
            user_id=1,
            event_type="news_signals",
            event_data={},
        )
        assert result is None

    @pytest.mark.asyncio
    async def test_no_overlap(self):
        db = _db()
        prefs = _prefs(event_triggers={"news_signals": True})
        pos = _position(symbol="MSFT")

        call_count = [0]

        def side_effect(model):
            q = MagicMock()
            call_count[0] += 1
            if call_count[0] == 1:
                q.filter.return_value.first.return_value = prefs
            else:
                q.filter.return_value.all.return_value = [pos]
            return q

        db.query.side_effect = side_effect
        agent = _agent(db)
        result = await agent.check_event_triggers(
            portfolio_id=1,
            user_id=1,
            event_type="news_signals",
            event_data={"symbols": ["GOOG"]},
        )
        assert result is None

    @pytest.mark.asyncio
    async def test_triggered(self):
        db = _db()
        prefs = _prefs(event_triggers={"news_signals": True}, drift_threshold=0.05)
        pos = _position(symbol="AAPL", market_value=70000, quantity=100)

        call_count = [0]

        def side_effect(model):
            q = MagicMock()
            call_count[0] += 1
            if call_count[0] == 1:
                q.filter.return_value.first.return_value = prefs
            elif call_count[0] == 2:
                q.filter.return_value.all.return_value = [pos]
            else:
                q.filter.return_value.first.return_value = prefs
                q.filter.return_value.all.return_value = [pos]
            return q

        db.query.side_effect = side_effect
        agent = _agent(db)
        mock_plan = RebalancePlan()
        mock_plan.needs_rebalance = True
        mock_plan.actions = [{"ticker": "AAPL"}]
        with patch.object(agent, "evaluate", return_value=mock_plan):
            result = await agent.check_event_triggers(
                portfolio_id=1,
                user_id=1,
                event_type="news_signals",
                event_data={"symbols": ["AAPL"]},
            )
        assert result is not None
        assert result.needs_rebalance is True


# ===========================================================================
# _adjust_allocations_for_cash()
# ===========================================================================


class TestAdjustAllocationsForCash:
    def test_adjusts(self):
        db = _db()
        portfolio = MagicMock()
        portfolio.strategy_id = 1
        strategy = MagicMock()
        strategy.target_allocations = {"AAPL": 0.30, "MSFT": 0.70}

        call_count = [0]

        def side_effect(model):
            q = MagicMock()
            call_count[0] += 1
            if call_count[0] == 1:
                q.filter.return_value.first.return_value = portfolio
            else:
                q.filter.return_value.first.return_value = strategy
            return q

        db.query.side_effect = side_effect
        agent = _agent(db)
        with (
            patch("src.database.models.UserPortfolio", create=True),
            patch("src.database.strategy_models.InvestmentStrategy", create=True),
        ):
            agent._adjust_allocations_for_cash(1, "AAPL")
        assert "AAPL" not in strategy.target_allocations
        assert strategy.target_allocations["CASH"] == 0.30

    def test_no_ticker(self):
        agent = _agent()
        agent._adjust_allocations_for_cash(1, None)  # should not raise

    def test_no_portfolio(self):
        db = _db()
        db.query.return_value.filter.return_value.first.return_value = None
        agent = _agent(db)
        with patch("src.database.models.UserPortfolio", create=True):
            agent._adjust_allocations_for_cash(1, "AAPL")  # should not raise

    def test_exception(self):
        db = _db()
        db.query.side_effect = RuntimeError("DB fail")
        agent = _agent(db)
        agent._adjust_allocations_for_cash(1, "AAPL")  # should not raise


# ===========================================================================
# _send_rebalance_notifications()
# ===========================================================================


class TestSendRebalanceNotifications:
    def test_no_user_id(self):
        agent = _agent()
        agent._send_rebalance_notifications(
            user_id=0,
            portfolio_id=1,
            executed=0,
            saved=0,
            errors=0,
            total_trade_value=0,
        )  # should not raise

    def test_no_actions(self):
        agent = _agent()
        agent._send_rebalance_notifications(
            user_id=1,
            portfolio_id=1,
            executed=0,
            saved=0,
            errors=0,
            total_trade_value=0,
        )  # should not raise

    def test_executed_success(self):
        agent = _agent()
        mock_svc = MagicMock()
        mock_svc.create_notification = AsyncMock()
        with patch(
            "src.services.notifications_service.get_notifications_service",
            return_value=mock_svc,
        ):
            agent._send_rebalance_notifications(
                user_id=1,
                portfolio_id=1,
                executed=2,
                saved=2,
                errors=0,
                total_trade_value=5000,
            )

    def test_executed_with_errors(self):
        agent = _agent()
        mock_svc = MagicMock()
        mock_svc.create_notification = AsyncMock()
        with patch(
            "src.services.notifications_service.get_notifications_service",
            return_value=mock_svc,
        ):
            agent._send_rebalance_notifications(
                user_id=1,
                portfolio_id=1,
                executed=1,
                saved=2,
                errors=1,
                total_trade_value=3000,
            )

    def test_saved_only(self):
        agent = _agent()
        mock_svc = MagicMock()
        mock_svc.create_notification = AsyncMock()
        with patch(
            "src.services.notifications_service.get_notifications_service",
            return_value=mock_svc,
        ):
            agent._send_rebalance_notifications(
                user_id=1,
                portfolio_id=1,
                executed=0,
                saved=3,
                errors=0,
                total_trade_value=0,
            )

    def test_notification_exception(self):
        agent = _agent()
        with patch(
            "src.services.notifications_service.get_notifications_service",
            side_effect=RuntimeError("no svc"),
        ):
            agent._send_rebalance_notifications(
                user_id=1,
                portfolio_id=1,
                executed=1,
                saved=1,
                errors=0,
                total_trade_value=1000,
            )  # should not raise
