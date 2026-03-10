"""Tests for src/services/notifications_service – enums, AlertCondition."""

from __future__ import annotations

from src.services.notifications_service import (
    AlertCondition,
    AlertStatus,
    AlertType,
    NotificationChannel,
)

# ── AlertType enum ───────────────────────────────────────────


class TestAlertType:
    def test_price_alerts(self):
        assert AlertType.PRICE_ABOVE == "price_above"
        assert AlertType.PRICE_BELOW == "price_below"
        assert AlertType.PRICE_CHANGE_PCT == "price_change_pct"

    def test_portfolio_alerts(self):
        assert AlertType.PORTFOLIO_VALUE_CHANGE == "portfolio_value_change"
        assert AlertType.POSITION_GAIN == "position_gain"
        assert AlertType.POSITION_LOSS == "position_loss"
        assert AlertType.REBALANCE_NEEDED == "rebalance_needed"

    def test_corporate_events(self):
        assert AlertType.EARNINGS_UPCOMING == "earnings_upcoming"
        assert AlertType.DIVIDEND_UPCOMING == "dividend_upcoming"
        assert AlertType.DIVIDEND_PAID == "dividend_paid"

    def test_trading(self):
        assert AlertType.ORDER_FILLED == "order_filled"
        assert AlertType.ORDER_REJECTED == "order_rejected"
        assert AlertType.ORDER_EXPIRED == "order_expired"

    def test_system(self):
        assert AlertType.SYSTEM_ANNOUNCEMENT == "system_announcement"
        assert AlertType.MAINTENANCE_SCHEDULED == "maintenance_scheduled"

    def test_count(self):
        assert len(AlertType) >= 14


# ── AlertStatus enum ─────────────────────────────────────────


class TestAlertStatus:
    def test_values(self):
        assert AlertStatus.ACTIVE == "active"
        assert AlertStatus.TRIGGERED == "triggered"
        assert AlertStatus.ACKNOWLEDGED == "acknowledged"
        assert AlertStatus.DISMISSED == "dismissed"
        assert AlertStatus.EXPIRED == "expired"

    def test_count(self):
        assert len(AlertStatus) == 5


# ── NotificationChannel enum ─────────────────────────────────


class TestNotificationChannel:
    def test_values(self):
        assert NotificationChannel.IN_APP == "in_app"
        assert NotificationChannel.WEBSOCKET == "websocket"
        assert NotificationChannel.EMAIL == "email"
        assert NotificationChannel.PUSH == "push"

    def test_count(self):
        assert len(NotificationChannel) == 4


# ── AlertCondition ───────────────────────────────────────────


class TestAlertCondition:
    def test_creation(self):
        ac = AlertCondition(
            alert_type=AlertType.PRICE_ABOVE,
            symbol="AAPL",
            threshold=200.0,
        )
        assert ac.alert_type == AlertType.PRICE_ABOVE
        assert ac.symbol == "AAPL"
        assert ac.threshold == 200.0
        assert ac.comparison == "gte"

    def test_defaults(self):
        ac = AlertCondition(alert_type=AlertType.SYSTEM_ANNOUNCEMENT)
        assert ac.symbol is None
        assert ac.threshold is None
        assert ac.comparison == "gte"

    def test_to_dict(self):
        ac = AlertCondition(
            alert_type=AlertType.PRICE_BELOW,
            symbol="MSFT",
            threshold=350.0,
            comparison="lte",
        )
        d = ac.to_dict()
        assert d["alert_type"] == "price_below"
        assert d["symbol"] == "MSFT"
        assert d["threshold"] == 350.0
        assert d["comparison"] == "lte"

    def test_to_dict_keys(self):
        ac = AlertCondition(alert_type=AlertType.ORDER_FILLED)
        d = ac.to_dict()
        assert set(d.keys()) == {"alert_type", "symbol", "threshold", "comparison"}
