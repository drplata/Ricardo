"""Tests for src/tasks/notification_tasks – Celery notification tasks (0% → ~80%)."""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.tasks.notification_tasks import (
    broadcast_system_message,
    process_price_alert,
    send_alert_digest,
    send_email_notification,
    send_push_notification,
)

# ── send_email_notification ──────────────────────────────────────────────────


class TestSendEmailNotification:
    def test_success(self):
        result = send_email_notification(
            user_id="u1",
            email="user@example.com",
            subject="Test Subject",
            body="Hello world",
        )
        assert result["email"] == "user@example.com"
        assert result["subject"] == "Test Subject"
        assert result["status"] == "sent"
        assert "sent_at" in result

    def test_with_template(self):
        result = send_email_notification(
            user_id="u1",
            email="a@b.com",
            subject="Templated",
            body="Body",
            template="welcome",
            template_data={"name": "User"},
        )
        assert result["status"] == "sent"


# ── send_push_notification ───────────────────────────────────────────────────


class TestSendPushNotification:
    def test_success(self):
        result = send_push_notification(
            user_id="u1",
            title="Alert",
            body="Price target hit",
        )
        assert result["user_id"] == "u1"
        assert result["title"] == "Alert"
        assert result["devices_notified"] == 0

    def test_with_data_and_badge(self):
        result = send_push_notification(
            user_id="u1",
            title="Alert",
            body="Body",
            data={"ticker": "AAPL"},
            badge=5,
        )
        assert result["user_id"] == "u1"


# ── process_price_alert ──────────────────────────────────────────────────────


class TestProcessPriceAlert:
    @patch("src.services.notifications_service.get_notifications_service")
    def test_evaluates_alerts(self, mock_get_svc):
        mock_svc = MagicMock()
        mock_svc.evaluate_price_alerts = AsyncMock(return_value=["alert1", "alert2"])
        mock_get_svc.return_value = mock_svc

        result = process_price_alert(symbol="AAPL", price=175.50)

        assert result["symbol"] == "AAPL"
        assert result["price"] == 175.50
        assert result["alerts_triggered"] == 2
        assert "processed_at" in result

    @patch("src.services.notifications_service.get_notifications_service")
    def test_raises_on_error(self, mock_get_svc):
        mock_get_svc.side_effect = RuntimeError("Service unavailable")

        with pytest.raises(RuntimeError, match="Service unavailable"):
            process_price_alert(symbol="AAPL", price=100.0)


# ── send_alert_digest ────────────────────────────────────────────────────────


class TestSendAlertDigest:
    @patch("src.services.notifications_service.get_notifications_service")
    def test_no_alerts(self, mock_get_svc):
        mock_svc = MagicMock()
        mock_svc.get_user_alerts.return_value = []
        mock_get_svc.return_value = mock_svc

        result = send_alert_digest(user_id="u1", digest_type="daily")

        assert result["alerts"] == 0
        assert result["sent"] is False

    @patch.object(send_email_notification, "delay")
    @patch("src.services.notifications_service.get_notifications_service")
    def test_with_alerts(self, mock_get_svc, mock_email_delay):
        mock_alert1 = MagicMock(title="AAPL hit $200")
        mock_alert2 = MagicMock(title="GOOG down 5%")
        mock_svc = MagicMock()
        mock_svc.get_user_alerts.return_value = [mock_alert1, mock_alert2]
        mock_get_svc.return_value = mock_svc

        result = send_alert_digest(user_id="u1")

        assert result["alerts"] == 2
        assert result["sent"] is True
        mock_email_delay.assert_called_once()


# ── broadcast_system_message ─────────────────────────────────────────────────


class TestBroadcastSystemMessage:
    @patch("src.services.websocket_service.get_websocket_service")
    def test_targeted_broadcast(self, mock_get_ws):
        mock_ws = MagicMock()
        mock_ws.send_notification = AsyncMock(return_value=1)
        mock_get_ws.return_value = mock_ws

        result = broadcast_system_message(
            title="Maintenance",
            message="Scheduled maintenance in 1 hour",
            priority="high",
            target_users=["u1", "u2"],
        )

        assert result["title"] == "Maintenance"
        assert result["target_users"] == 2
        assert result["delivered"] == 2

    @patch("src.services.websocket_service.get_websocket_service")
    def test_broadcast_all(self, mock_get_ws):
        mock_ws = MagicMock()
        mock_get_ws.return_value = mock_ws

        result = broadcast_system_message(
            title="Update",
            message="New feature released",
        )

        assert result["target_users"] == "all"
        assert result["delivered"] == 0

    @patch("src.services.websocket_service.get_websocket_service")
    def test_broadcast_failure(self, mock_get_ws):
        mock_get_ws.side_effect = RuntimeError("WS unavailable")

        with pytest.raises(RuntimeError):
            broadcast_system_message(title="Test", message="msg")
