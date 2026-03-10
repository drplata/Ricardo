"""Tests for src/tasks/portfolio_tasks – Celery portfolio tasks (0% → ~75%)."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.tasks.portfolio_tasks import (
    FREQUENCY_INTERVALS,
    calculate_portfolio_metrics,
    check_all_alerts,
    check_rebalance_needed,
    check_rebalancing_all,
    generate_tax_lots_report,
    sync_broker_positions,
    trigger_rebalance_event,
    update_portfolio_values,
)


@pytest.fixture
def mock_task_tracker():
    with patch("src.tasks.portfolio_tasks.task_tracker") as tracker:
        yield tracker


# ── FREQUENCY_INTERVALS ─────────────────────────────────────────────────────


class TestFrequencyIntervals:
    def test_daily(self):
        assert FREQUENCY_INTERVALS["daily"] == timedelta(days=1)

    def test_weekly(self):
        assert FREQUENCY_INTERVALS["weekly"] == timedelta(weeks=1)

    def test_biweekly(self):
        assert FREQUENCY_INTERVALS["biweekly"] == timedelta(weeks=2)

    def test_monthly(self):
        assert FREQUENCY_INTERVALS["monthly"] == timedelta(days=30)

    def test_quarterly(self):
        assert FREQUENCY_INTERVALS["quarterly"] == timedelta(days=90)


# ── check_all_alerts ─────────────────────────────────────────────────────────


class TestCheckAllAlerts:
    def test_returns_counts(self):
        result = check_all_alerts()
        assert result["alerts_checked"] == 0
        assert result["alerts_triggered"] == 0
        assert "checked_at" in result


# ── calculate_portfolio_metrics ──────────────────────────────────────────────


class TestCalculatePortfolioMetrics:
    @patch("src.database.connection.SessionLocal")
    def test_success(self, mock_factory, mock_task_tracker):
        mock_db = MagicMock()
        mock_factory.return_value = mock_db

        result = calculate_portfolio_metrics(user_id="u1", portfolio_id="p1")

        assert result["portfolio_id"] == "p1"
        assert result["total_value"] == 0.0
        assert "risk_metrics" in result
        assert "calculated_at" in result
        mock_db.close.assert_called_once()


# ── check_rebalance_needed ───────────────────────────────────────────────────


class TestCheckRebalanceNeeded:
    @patch("src.database.connection.SessionLocal")
    def test_no_rebalance_needed(self, mock_factory):
        mock_db = MagicMock()
        mock_factory.return_value = mock_db

        mock_plan = MagicMock()
        mock_plan.needs_rebalance = False
        mock_plan.max_drift = 0.02
        mock_plan.actions = []
        mock_plan.total_trade_value = 0

        with patch("src.agents.rebalancing_agent.RebalancingAgent") as MockAgent:
            MockAgent.return_value.evaluate.return_value = mock_plan
            result = check_rebalance_needed(user_id="1", portfolio_id="10")

        assert result["needs_rebalance"] is False
        assert result["max_drift"] == 0.02

    @patch("src.database.connection.SessionLocal")
    def test_rebalance_needed_full_auto(self, mock_factory):
        mock_db = MagicMock()
        mock_factory.return_value = mock_db

        mock_plan = MagicMock()
        mock_plan.needs_rebalance = True
        mock_plan.max_drift = 0.08
        mock_plan.actions = [{"mode_used": "full_auto"}]
        mock_plan.total_trade_value = 5000

        with patch("src.agents.rebalancing_agent.RebalancingAgent") as MockAgent:
            agent_inst = MockAgent.return_value
            agent_inst.evaluate.return_value = mock_plan
            agent_inst.execute = AsyncMock(return_value={"orders": 3})

            result = check_rebalance_needed(user_id="1", portfolio_id="10")

        assert result["needs_rebalance"] is True
        assert "execution" in result

    @patch("src.database.connection.SessionLocal")
    def test_rebalance_needed_manual(self, mock_factory):
        mock_db = MagicMock()
        mock_factory.return_value = mock_db

        mock_plan = MagicMock()
        mock_plan.needs_rebalance = True
        mock_plan.max_drift = 0.06
        mock_plan.actions = [{"mode_used": "manual"}]
        mock_plan.total_trade_value = 3000

        with patch("src.agents.rebalancing_agent.RebalancingAgent") as MockAgent:
            agent_inst = MockAgent.return_value
            agent_inst.evaluate.return_value = mock_plan
            agent_inst.execute = AsyncMock(return_value={"saved": True})

            result = check_rebalance_needed(user_id="1", portfolio_id="10")

        assert result["needs_rebalance"] is True
        assert "saved_actions" in result


# ── check_rebalancing_all ────────────────────────────────────────────────────


class TestCheckRebalancingAll:
    @patch("src.database.connection.SessionLocal")
    def test_dispatches_due_portfolios(self, mock_factory):
        mock_db = MagicMock()
        mock_factory.return_value = mock_db

        # Create mock preferences
        pref1 = MagicMock()
        pref1.frequency = "daily"
        pref1.last_rebalance_at = datetime.now(UTC) - timedelta(days=2)
        pref1.user_id = 1
        pref1.portfolio_id = 10
        pref1.drift_threshold = 0.05
        pref1.is_active = True

        pref2 = MagicMock()
        pref2.frequency = "weekly"
        pref2.last_rebalance_at = datetime.now(UTC) - timedelta(hours=1)  # Too recent
        pref2.user_id = 2
        pref2.portfolio_id = 20
        pref2.drift_threshold = 0.03
        pref2.is_active = True

        mock_db.query.return_value.filter.return_value.all.return_value = [pref1, pref2]

        with patch.object(check_rebalance_needed, "delay"):
            result = check_rebalancing_all()

        assert result["total_preferences"] == 2
        assert result["dispatched"] == 1
        assert result["skipped"] == 1

    @patch("src.database.connection.SessionLocal")
    def test_empty_preferences(self, mock_factory):
        mock_db = MagicMock()
        mock_factory.return_value = mock_db
        mock_db.query.return_value.filter.return_value.all.return_value = []

        result = check_rebalancing_all()

        assert result["dispatched"] == 0
        assert result["skipped"] == 0


# ── trigger_rebalance_event ──────────────────────────────────────────────────


class TestTriggerRebalanceEvent:
    def test_no_symbols(self):
        result = trigger_rebalance_event(
            event_type="earnings",
            event_data={"symbols": []},
        )
        assert result["affected_portfolios"] == 0

    @patch("src.database.connection.SessionLocal")
    def test_with_affected_portfolios(self, mock_factory):
        mock_db = MagicMock()
        mock_factory.return_value = mock_db

        # Mock DB queries
        mock_db.query.return_value.filter.return_value.distinct.return_value.all.return_value = [
            (1,),
            (2,),
        ]

        mock_pref = MagicMock()
        mock_pref.user_id = 1
        mock_db.query.return_value.filter.return_value.first.return_value = mock_pref

        mock_plan = MagicMock()
        mock_plan.needs_rebalance = True

        with patch("src.agents.rebalancing_agent.RebalancingAgent") as MockAgent:
            agent_inst = MockAgent.return_value
            agent_inst.check_event_triggers = AsyncMock(return_value=mock_plan)
            agent_inst.execute = AsyncMock(return_value={"ok": True})

            result = trigger_rebalance_event(
                event_type="news_signals",
                event_data={"symbols": ["AAPL", "MSFT"]},
            )

        assert result["event_type"] == "news_signals"
        assert result["affected_portfolios"] == 2


# ── update_portfolio_values ──────────────────────────────────────────────────


class TestUpdatePortfolioValues:
    @patch("src.services.websocket_service.get_websocket_service")
    def test_returns_count(self, mock_ws):
        mock_ws.return_value = MagicMock()
        result = update_portfolio_values(portfolio_ids=["1", "2"])
        assert result["portfolios_updated"] == 0
        assert "updated_at" in result

    @patch("src.services.websocket_service.get_websocket_service")
    def test_all_portfolios(self, mock_ws):
        mock_ws.return_value = MagicMock()
        result = update_portfolio_values(portfolio_ids=None)
        assert result["portfolios_updated"] == 0


# ── generate_tax_lots_report ─────────────────────────────────────────────────


class TestGenerateTaxLotsReport:
    def test_generates_report(self, mock_task_tracker):
        result = generate_tax_lots_report(
            user_id="u1",
            portfolio_id="p1",
            tax_year=2025,
        )
        assert result["portfolio_id"] == "p1"
        assert result["tax_year"] == 2025
        assert result["net_gain_loss"] == 0.0
        assert "generated_at" in result


# ── sync_broker_positions ────────────────────────────────────────────────────


class TestSyncBrokerPositions:
    @patch("src.database.connection.SessionLocal")
    def test_sync_specific_connection(self, mock_factory):
        mock_db = MagicMock()
        mock_factory.return_value = mock_db

        with patch("src.services.portfolio_sync_service.PortfolioSyncService") as MockSvc:
            svc_inst = MockSvc.return_value
            svc_inst.sync = AsyncMock(return_value={"positions_synced": 5})

            result = sync_broker_positions(user_id="1", connection_id="10")

        assert result["positions_synced"] == 5

    @patch("src.database.connection.SessionLocal")
    def test_sync_all_connections(self, mock_factory):
        mock_db = MagicMock()
        mock_factory.return_value = mock_db

        conn1 = MagicMock(id=1, user_id=1, is_active=True)
        conn2 = MagicMock(id=2, user_id=1, is_active=True)
        mock_db.query.return_value.filter.return_value.all.return_value = [conn1, conn2]

        with patch("src.services.portfolio_sync_service.PortfolioSyncService") as MockSvc:
            svc_inst = MockSvc.return_value
            svc_inst.sync = AsyncMock(
                return_value={"positions_synced": 3, "positions_added": 1, "positions_removed": 0}
            )

            result = sync_broker_positions(user_id="1")

        assert result["connections_synced"] == 2
        assert result["positions_synced"] == 6  # 3 per conn × 2

    @patch("src.database.connection.SessionLocal")
    def test_sync_failure_retries(self, mock_factory):
        mock_factory.side_effect = RuntimeError("DB down")

        with pytest.raises(Exception):
            sync_broker_positions(user_id="1")
