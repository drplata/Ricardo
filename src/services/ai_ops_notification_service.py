"""
Notification Service

Handles all notifications for the AI Operations system:
- Email notifications (weekly summaries, incident alerts)
- In-app popup notifications
- Notification preferences management

Note: Uses centralized email_service for SMTP operations.
"""

import logging
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum
from typing import Any

from sqlalchemy import desc
from sqlalchemy.orm import Session

from src.config.settings import get_settings
from src.services.email_service import get_email_service

logger = logging.getLogger(__name__)


class NotificationType(StrEnum):
    """Types of notifications."""

    INCIDENT_CRITICAL = "incident_critical"
    INCIDENT_HIGH = "incident_high"
    WEEKLY_SUMMARY = "weekly_summary"
    ANALYSIS_COMPLETE = "analysis_complete"
    FEATURE_APPROVED = "feature_approved"
    MODEL_DRIFT = "model_drift"
    SYSTEM_ALERT = "system_alert"


class NotificationPriority(StrEnum):
    """Notification priority levels."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class NotificationResult:
    """Result from notification operation."""

    success: bool
    message: str = ""
    error: str = None


class NotificationService:
    """
    Handles sending notifications via various channels.
    Uses centralized email_service for SMTP operations.
    """

    def __init__(self):
        """Initialize notification service."""
        settings = get_settings()

        self.admin_emails = settings.admin_notification_emails
        self._email_service = get_email_service()
        self.email_enabled = self._email_service.enabled

        if self.email_enabled:
            logger.info("Email notifications enabled (via email_service)")
        else:
            logger.warning("Email notifications disabled - SMTP not configured")

    # =========================================================================
    # EMAIL NOTIFICATIONS
    # =========================================================================

    def send_email(
        self, to_emails: list[str], subject: str, body_html: str, body_text: str = None
    ) -> NotificationResult:
        """
        Send an email notification using centralized email service.

        Args:
            to_emails: List of recipient emails
            subject: Email subject
            body_html: HTML body content
            body_text: Plain text body (optional)
        """
        if not to_emails:
            return NotificationResult(success=False, error="No recipients specified")

        # Send to each recipient
        success_count = 0
        errors = []

        for email in to_emails:
            result = self._email_service.send_email(
                to_email=email, subject=subject, html_content=body_html, text_content=body_text
            )
            if result.success:
                success_count += 1
            else:
                errors.append(f"{email}: {result.error}")

        if success_count == len(to_emails):
            logger.info(f"Email sent to {success_count} recipients: {subject}")
            return NotificationResult(success=True, message=f"Sent to {success_count} recipients")
        elif success_count > 0:
            logger.warning(f"Email partially sent ({success_count}/{len(to_emails)}): {errors}")
            return NotificationResult(
                success=True, message=f"Sent to {success_count}/{len(to_emails)}", error=str(errors)
            )
        else:
            logger.error(f"Failed to send email: {errors}")
            return NotificationResult(success=False, error=str(errors))

    def send_incident_alert(
        self,
        title: str,
        description: str,
        severity: str,
        incident_type: str,
        detected_at: datetime = None,
    ) -> NotificationResult:
        """Send incident alert email to admins."""
        if not self.admin_emails:
            return NotificationResult(success=False, error="No admin emails configured")

        severity_colors = {
            "critical": "#dc3545",
            "high": "#fd7e14",
            "medium": "#ffc107",
            "low": "#28a745",
        }

        color = severity_colors.get(severity.lower(), "#6c757d")
        detected = detected_at or datetime.now(UTC)

        html = f"""
<!DOCTYPE html>
<html>
<head>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; }}
        .container {{ max-width: 600px; margin: 0 auto; padding: 20px; }}
        .header {{ background: {color}; color: white; padding: 20px; border-radius: 8px 8px 0 0; }}
        .content {{ background: #f8f9fa; padding: 20px; border-radius: 0 0 8px 8px; }}
        .severity {{ display: inline-block; padding: 4px 12px; background: {color}; color: white; border-radius: 4px; font-size: 12px; text-transform: uppercase; }}
        .meta {{ color: #6c757d; font-size: 14px; margin-top: 16px; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h2 style="margin: 0;">🚨 Incident Alert</h2>
        </div>
        <div class="content">
            <h3 style="margin-top: 0;">{title}</h3>
            <p><span class="severity">{severity}</span></p>
            <p>{description}</p>
            <div class="meta">
                <p><strong>Type:</strong> {incident_type}</p>
                <p><strong>Detected:</strong> {detected.strftime("%Y-%m-%d %H:%M UTC")}</p>
            </div>
            <hr style="border: none; border-top: 1px solid #dee2e6; margin: 20px 0;">
            <p style="font-size: 14px; color: #6c757d;">
                This is an automated alert from the AI Operations system.
                <br>Log in to the admin panel to view details and resolve.
            </p>
        </div>
    </div>
</body>
</html>
"""

        subject = f"[{severity.upper()}] Incident: {title}"
        return self.send_email(self.admin_emails, subject, html)

    def send_weekly_summary(
        self, summary_html: str, period_start: datetime, period_end: datetime, health_score: float
    ) -> NotificationResult:
        """Send weekly summary email to admins."""
        if not self.admin_emails:
            return NotificationResult(success=False, error="No admin emails configured")

        health_color = (
            "#28a745" if health_score >= 80 else "#ffc107" if health_score >= 60 else "#dc3545"
        )

        html = f"""
<!DOCTYPE html>
<html>
<head>
    <style>
        body {{ font-family: -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif; }}
        .container {{ max-width: 700px; margin: 0 auto; padding: 20px; }}
        .header {{ background: linear-gradient(135deg, #667eea 0%, #764ba2 100%); color: white; padding: 30px; border-radius: 8px 8px 0 0; }}
        .health-score {{ display: inline-block; padding: 8px 20px; background: {health_color}; color: white; border-radius: 20px; font-size: 24px; font-weight: bold; }}
        .content {{ background: #ffffff; padding: 30px; border: 1px solid #e9ecef; border-radius: 0 0 8px 8px; }}
        .section {{ margin-bottom: 24px; }}
        .section-title {{ color: #495057; font-size: 18px; border-bottom: 2px solid #e9ecef; padding-bottom: 8px; margin-bottom: 16px; }}
    </style>
</head>
<body>
    <div class="container">
        <div class="header">
            <h1 style="margin: 0 0 10px 0;">📊 Weekly Operations Summary</h1>
            <p style="margin: 0; opacity: 0.9;">{period_start.strftime("%B %d")} - {period_end.strftime("%B %d, %Y")}</p>
            <div style="margin-top: 20px;">
                <span class="health-score">{health_score:.0f}/100</span>
                <span style="margin-left: 10px; opacity: 0.9;">Health Score</span>
            </div>
        </div>
        <div class="content">
            {summary_html}
            <hr style="border: none; border-top: 1px solid #dee2e6; margin: 30px 0;">
            <p style="font-size: 14px; color: #6c757d; text-align: center;">
                Robo-Advisor AI Operations | Automated Weekly Report
            </p>
        </div>
    </div>
</body>
</html>
"""

        subject = f"Weekly Operations Summary - Health Score: {health_score:.0f}/100"
        return self.send_email(self.admin_emails, subject, html)

    # =========================================================================
    # IN-APP NOTIFICATIONS (Database-backed)
    # =========================================================================

    def create_popup_notification(
        self,
        db: Session,
        title: str,
        message: str,
        notification_type: NotificationType,
        priority: NotificationPriority = NotificationPriority.MEDIUM,
        user_id: int = None,
        link: str = None,
        metadata: dict = None,
    ) -> int:
        """
        Create an in-app popup notification.

        Args:
            db: Database session
            title: Notification title
            message: Notification message
            notification_type: Type of notification
            priority: Priority level
            user_id: Specific user (None for all admins)
            link: Link to related page
            metadata: Additional data

        Returns:
            Notification ID
        """
        from src.database.ops_models import AppNotification

        notification = AppNotification(
            title=title,
            message=message,
            notification_type=notification_type.value,
            priority=priority.value,
            user_id=user_id,
            link=link,
            extra_data=metadata or {},
        )

        db.add(notification)
        db.commit()

        logger.info(f"Created popup notification: {title}")
        return notification.id

    def get_unread_notifications(
        self, db: Session, user_id: int = None, limit: int = 20
    ) -> list[Any]:
        """Get unread notifications for a user or all admins."""
        from src.database.ops_models import AppNotification

        query = db.query(AppNotification).filter(AppNotification.is_read.is_(False))

        if user_id:
            query = query.filter(
                (AppNotification.user_id == user_id) | (AppNotification.user_id.is_(None))
            )
        else:
            query = query.filter(AppNotification.user_id.is_(None))

        return query.order_by(desc(AppNotification.created_at)).limit(limit).all()

    def mark_notification_read(
        self, db: Session, notification_id: int, user_id: int = None
    ) -> bool:
        """Mark a notification as read."""
        from src.database.ops_models import AppNotification

        query = db.query(AppNotification).filter(AppNotification.id == notification_id)
        if user_id is not None:
            query = query.filter(
                (AppNotification.user_id == user_id) | (AppNotification.user_id.is_(None))
            )
        notification = query.first()
        if notification:
            notification.is_read = True
            notification.read_at = datetime.now(UTC)
            db.commit()
            return True
        return False

    def mark_all_read(self, db: Session, user_id: int = None) -> int:
        """Mark all notifications as read."""
        from src.database.ops_models import AppNotification

        query = db.query(AppNotification).filter(AppNotification.is_read.is_(False))

        if user_id:
            query = query.filter(
                (AppNotification.user_id == user_id) | (AppNotification.user_id.is_(None))
            )

        count = query.update(
            {AppNotification.is_read: True, AppNotification.read_at: datetime.now(UTC)}
        )

        db.commit()
        return count

    def dismiss_notification(self, db: Session, notification_id: int, user_id: int = None) -> bool:
        """Dismiss/delete a notification."""
        from src.database.ops_models import AppNotification

        query = db.query(AppNotification).filter(AppNotification.id == notification_id)
        if user_id is not None:
            query = query.filter(
                (AppNotification.user_id == user_id) | (AppNotification.user_id.is_(None))
            )
        notification = query.first()
        if notification:
            notification.is_dismissed = True
            db.commit()
            return True
        return False


# Singleton instance
_notification_service: NotificationService | None = None


def get_notification_service() -> NotificationService:
    """Get the global notification service instance."""
    global _notification_service
    if _notification_service is None:
        _notification_service = NotificationService()
    return _notification_service
