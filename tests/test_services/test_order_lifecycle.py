"""Tests for src.services.order_lifecycle — state machine, expiration, reconciliation."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from decimal import Decimal
from unittest.mock import MagicMock

from src.services.order_lifecycle import (
    OrderExpirationService,
    OrderState,
    TradeReconciliationService,
    is_terminal_state,
    is_valid_transition,
)

# =============================================================================
# ORDER STATE MACHINE
# =============================================================================


class TestOrderStateMachine:
    def test_pending_to_submitted(self):
        assert is_valid_transition("pending", "submitted") is True

    def test_pending_to_filled_invalid(self):
        assert is_valid_transition("pending", "filled") is False

    def test_submitted_to_partially_filled(self):
        assert is_valid_transition("submitted", "partially_filled") is True

    def test_submitted_to_filled(self):
        assert is_valid_transition("submitted", "filled") is True

    def test_submitted_to_expired(self):
        assert is_valid_transition("submitted", "expired") is True

    def test_partially_filled_to_filled(self):
        assert is_valid_transition("partially_filled", "filled") is True

    def test_partially_filled_to_cancelled(self):
        assert is_valid_transition("partially_filled", "cancelled") is True

    def test_filled_is_terminal(self):
        assert is_terminal_state("filled") is True
        assert is_valid_transition("filled", "cancelled") is False

    def test_cancelled_is_terminal(self):
        assert is_terminal_state("cancelled") is True

    def test_expired_is_terminal(self):
        assert is_terminal_state("expired") is True

    def test_rejected_is_terminal(self):
        assert is_terminal_state("rejected") is True

    def test_pending_is_not_terminal(self):
        assert is_terminal_state("pending") is False

    def test_invalid_state(self):
        assert is_valid_transition("nonexistent", "filled") is False
        assert is_terminal_state("nonexistent") is False

    def test_all_states_exist(self):
        expected = {
            "pending",
            "submitted",
            "partially_filled",
            "filled",
            "cancelled",
            "expired",
            "rejected",
        }
        actual = {s.value for s in OrderState}
        assert actual == expected


# =============================================================================
# ORDER EXPIRATION
# =============================================================================


class TestOrderExpiration:
    def test_no_stale_orders(self):
        db = MagicMock()
        db.query.return_value.filter.return_value.all.return_value = []

        svc = OrderExpirationService()
        result = svc.expire_stale_orders(db)
        assert result == []

    def test_expires_stale_orders(self):
        mock_order = MagicMock()
        mock_order.id = 42
        mock_order.ticker = "AAPL"
        mock_order.side = "buy"
        mock_order.quantity = Decimal("10")
        mock_order.submitted_at = datetime.now(UTC) - timedelta(hours=12)
        mock_order.status = "pending"

        db = MagicMock()
        db.query.return_value.filter.return_value.all.return_value = [mock_order]

        svc = OrderExpirationService(day_order_hours=8)
        result = svc.expire_stale_orders(db)
        assert len(result) == 1
        assert result[0]["order_id"] == 42
        assert result[0]["reason"] == "expired_stale_order"
        db.commit.assert_called_once()


# =============================================================================
# TRADE RECONCILIATION
# =============================================================================


class TestTradeReconciliation:
    def test_clean_reconciliation(self):
        """Positions match orders — no discrepancies."""
        from src.database.broker_models import PaperTradingOrder

        # Mock filled buy order: 10 shares AAPL
        mock_order = MagicMock()
        mock_order.ticker = "AAPL"
        mock_order.quantity = Decimal("10")
        mock_order.side = "buy"
        mock_order.status = "filled"

        # Mock position: 10 shares AAPL
        mock_pos = MagicMock()
        mock_pos.ticker = "AAPL"
        mock_pos.shares = Decimal("10")

        # Need separate query chains for orders vs positions
        order_query = MagicMock()
        order_query.filter.return_value.all.return_value = [mock_order]

        pos_query = MagicMock()
        pos_query.filter_by.return_value.all.return_value = [mock_pos]

        db = MagicMock()
        db.query.side_effect = lambda model: (
            order_query if model is PaperTradingOrder else pos_query
        )

        report = TradeReconciliationService.reconcile_paper_positions(db, account_id=1)
        assert report["status"] == "clean"
        assert report["matched"] == 1
        assert report["discrepancies"] == []

    def test_discrepancy_detected(self):
        """Position doesn't match expected from orders."""
        from src.database.broker_models import PaperTradingOrder

        mock_order = MagicMock()
        mock_order.ticker = "AAPL"
        mock_order.quantity = Decimal("10")
        mock_order.side = "buy"
        mock_order.status = "filled"

        mock_pos = MagicMock()
        mock_pos.ticker = "AAPL"
        mock_pos.shares = Decimal("8")  # Should be 10!

        order_query = MagicMock()
        order_query.filter.return_value.all.return_value = [mock_order]

        pos_query = MagicMock()
        pos_query.filter_by.return_value.all.return_value = [mock_pos]

        db = MagicMock()
        db.query.side_effect = lambda model: (
            order_query if model is PaperTradingOrder else pos_query
        )

        report = TradeReconciliationService.reconcile_paper_positions(db, account_id=1)
        assert report["status"] == "discrepancies_found"
        assert len(report["discrepancies"]) == 1
        assert report["discrepancies"][0]["ticker"] == "AAPL"

    def test_broker_reconciliation_clean(self):
        """Broker positions match local synced positions."""
        mock_synced = MagicMock()
        mock_synced.ticker = "MSFT"
        mock_synced.shares = Decimal("50")
        mock_synced.market_value = Decimal("20000")

        db = MagicMock()
        db.query.return_value.join.return_value.filter.return_value.all.return_value = [mock_synced]

        broker_positions = [{"symbol": "MSFT", "quantity": 50, "market_value": 20000}]

        report = TradeReconciliationService.reconcile_broker_positions(
            db, user_id=1, broker_positions=broker_positions
        )
        assert report["status"] == "clean"
        assert report["matched"] == 1

    def test_broker_reconciliation_with_missing(self):
        """Broker has a position we don't know about."""
        db = MagicMock()
        db.query.return_value.join.return_value.filter.return_value.all.return_value = []

        broker_positions = [{"symbol": "TSLA", "quantity": 25, "market_value": 10000}]

        report = TradeReconciliationService.reconcile_broker_positions(
            db, user_id=1, broker_positions=broker_positions
        )
        assert report["status"] == "discrepancies_found"
        assert len(report["discrepancies"]) == 1
        assert report["discrepancies"][0]["symbol"] == "TSLA"
