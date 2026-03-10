"""Tests for ai_ops_notification_service.py – enums, dataclasses, send_email logic."""

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

from src.services.ai_ops_notification_service import (
    NotificationPriority,
    NotificationResult,
    NotificationType,
)

# ---------------------------------------------------------------------------
# Enums
# ---------------------------------------------------------------------------


class TestNotificationType:
    def test_values(self):
        assert NotificationType.INCIDENT_CRITICAL == "incident_critical"
        assert NotificationType.WEEKLY_SUMMARY == "weekly_summary"
        assert NotificationType.ANALYSIS_COMPLETE == "analysis_complete"
        assert NotificationType.MODEL_DRIFT == "model_drift"
        assert NotificationType.SYSTEM_ALERT == "system_alert"

    def test_count(self):
        assert len(NotificationType) == 7


class TestNotificationPriority:
    def test_values(self):
        assert NotificationPriority.LOW == "low"
        assert NotificationPriority.MEDIUM == "medium"
        assert NotificationPriority.HIGH == "high"
        assert NotificationPriority.CRITICAL == "critical"


# ---------------------------------------------------------------------------
# NotificationResult
# ---------------------------------------------------------------------------


class TestNotificationResult:
    def test_success(self):
        r = NotificationResult(success=True, message="Sent")
        assert r.success
        assert r.error is None

    def test_failure(self):
        r = NotificationResult(success=False, error="SMTP error")
        assert not r.success
        assert r.error == "SMTP error"

    def test_defaults(self):
        r = NotificationResult(success=True)
        assert r.message == ""
        assert r.error is None


# ---------------------------------------------------------------------------
# NotificationService.send_email (mocked dependencies)
# ---------------------------------------------------------------------------


class TestNotificationServiceSendEmail:
    @patch("src.services.ai_ops_notification_service.get_email_service")
    @patch("src.services.ai_ops_notification_service.get_settings")
    def test_send_no_recipients(self, mock_settings, mock_email_svc):
        mock_settings.return_value = MagicMock(admin_notification_emails=[])
        mock_es = MagicMock()
        mock_es.enabled = True
        mock_email_svc.return_value = mock_es

        from src.services.ai_ops_notification_service import NotificationService

        svc = NotificationService()
        result = svc.send_email([], "Subject", "<p>Body</p>")
        assert result.success is False
        assert "No recipients" in result.error

    @patch("src.services.ai_ops_notification_service.get_email_service")
    @patch("src.services.ai_ops_notification_service.get_settings")
    def test_send_success(self, mock_settings, mock_email_svc):
        mock_settings.return_value = MagicMock(admin_notification_emails=["a@b.com"])
        mock_es = MagicMock()
        mock_es.enabled = True
        mock_es.send_email.return_value = MagicMock(success=True)
        mock_email_svc.return_value = mock_es

        from src.services.ai_ops_notification_service import NotificationService

        svc = NotificationService()
        result = svc.send_email(["a@b.com"], "Test", "<p>Hi</p>")
        assert result.success is True

    @patch("src.services.ai_ops_notification_service.get_email_service")
    @patch("src.services.ai_ops_notification_service.get_settings")
    def test_send_partial_failure(self, mock_settings, mock_email_svc):
        mock_settings.return_value = MagicMock(admin_notification_emails=[])
        mock_es = MagicMock()
        mock_es.enabled = True
        mock_es.send_email.side_effect = [
            MagicMock(success=True),
            MagicMock(success=False, error="SMTP fail"),
        ]
        mock_email_svc.return_value = mock_es

        from src.services.ai_ops_notification_service import NotificationService

        svc = NotificationService()
        result = svc.send_email(["a@b.com", "c@d.com"], "Test", "<p>Hi</p>")
        assert result.success is True  # partial success still True
        assert "1/2" in result.message

    @patch("src.services.ai_ops_notification_service.get_email_service")
    @patch("src.services.ai_ops_notification_service.get_settings")
    def test_incident_alert_no_admins(self, mock_settings, mock_email_svc):
        mock_settings.return_value = MagicMock(admin_notification_emails=[])
        mock_es = MagicMock()
        mock_es.enabled = False
        mock_email_svc.return_value = mock_es

        from src.services.ai_ops_notification_service import NotificationService

        svc = NotificationService()
        result = svc.send_incident_alert("Test", "Desc", "critical", "api_error")
        assert result.success is False

    @patch("src.services.ai_ops_notification_service.get_email_service")
    @patch("src.services.ai_ops_notification_service.get_settings")
    def test_weekly_summary_no_admins(self, mock_settings, mock_email_svc):
        mock_settings.return_value = MagicMock(admin_notification_emails=[])
        mock_es = MagicMock()
        mock_es.enabled = False
        mock_email_svc.return_value = mock_es

        from src.services.ai_ops_notification_service import NotificationService

        svc = NotificationService()
        result = svc.send_weekly_summary(
            "<p>Summary</p>", datetime.now(UTC), datetime.now(UTC), 85.0
        )
        assert result.success is False
