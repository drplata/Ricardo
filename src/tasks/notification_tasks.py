"""
Notification Tasks

Background tasks for sending notifications and processing alerts.
"""

import logging
from datetime import UTC, datetime

from src.core.celery_app import celery_task

logger = logging.getLogger(__name__)


@celery_task(name="src.tasks.notification_tasks.send_email_notification", bind=True, max_retries=3)
def send_email_notification(
    self,
    user_id: str,
    email: str,
    subject: str,
    body: str,
    template: str | None = None,
    template_data: dict | None = None,
) -> dict:
    """
    Send an email notification to a user.

    Supports plain text or templated HTML emails.
    """
    _task_id = self.request.id

    logger.info(f"Sending email to {email}: {subject}")

    try:
        # In production, would use SendGrid, SES, etc.
        # For now, just log the email

        result = {
            "user_id": user_id,
            "email": email,
            "subject": subject,
            "sent_at": datetime.now(UTC).isoformat(),
            "status": "sent",  # Would be actual send status
        }

        logger.info(f"Email sent to {email}")
        return result

    except Exception as e:
        logger.error(f"Failed to send email to {email}: {e}")
        raise self.retry(exc=e, countdown=60)


@celery_task(name="src.tasks.notification_tasks.send_push_notification", bind=True)
def send_push_notification(
    self,
    user_id: str,
    title: str,
    body: str,
    data: dict | None = None,
    badge: int = 1,
) -> dict:
    """
    Send a push notification to user's devices.

    Requires user to have registered push tokens.
    """
    _task_id = self.request.id

    logger.info(f"Sending push to user {user_id}: {title}")

    try:
        # In production, would use FCM, APNs, etc.

        result = {
            "user_id": user_id,
            "title": title,
            "sent_at": datetime.now(UTC).isoformat(),
            "devices_notified": 0,  # Would be actual count
        }

        return result

    except Exception as e:
        logger.error(f"Failed to send push to user {user_id}: {e}")
        raise


@celery_task(name="src.tasks.notification_tasks.process_price_alert", bind=True)
def process_price_alert(
    self,
    symbol: str,
    price: float,
) -> dict:
    """
    Process price update and trigger any matching alerts.

    Called when real-time price data is received.
    """
    import asyncio

    from src.services.notifications_service import get_notifications_service

    logger.debug(f"Processing price alert for {symbol}: ${price}")

    try:
        service = get_notifications_service()

        # Run the async evaluation
        loop = asyncio.new_event_loop()
        asyncio.set_event_loop(loop)
        triggered = loop.run_until_complete(service.evaluate_price_alerts(symbol, price))
        loop.close()

        return {
            "symbol": symbol,
            "price": price,
            "alerts_triggered": len(triggered),
            "processed_at": datetime.now(UTC).isoformat(),
        }

    except Exception as e:
        logger.error(f"Error processing price alerts for {symbol}: {e}")
        raise


@celery_task(name="src.tasks.notification_tasks.send_alert_digest", bind=True)
def send_alert_digest(
    self,
    user_id: str,
    digest_type: str = "daily",
) -> dict:
    """
    Send a digest of triggered alerts to a user.

    Types: daily, weekly
    """
    logger.info(f"Sending {digest_type} digest to user {user_id}")

    try:
        from src.services.notifications_service import get_notifications_service

        service = get_notifications_service()

        # Get triggered alerts for the period
        alerts = service.get_user_alerts(
            user_id=user_id,
            status="triggered",
        )

        if not alerts:
            return {"user_id": user_id, "alerts": 0, "sent": False}

        # Format and send email
        subject = f"Your {digest_type.title()} Alert Digest - {len(alerts)} Alerts"
        body = f"You have {len(alerts)} alerts that triggered:\n\n"

        for alert in alerts[:10]:  # Max 10 in digest
            body += f"- {alert.title}\n"

        send_email_notification.delay(
            user_id=user_id,
            email="user@example.com",  # Would fetch from DB
            subject=subject,
            body=body,
        )

        return {
            "user_id": user_id,
            "alerts": len(alerts),
            "sent": True,
            "sent_at": datetime.now(UTC).isoformat(),
        }

    except Exception as e:
        logger.error(f"Failed to send digest to user {user_id}: {e}")
        raise


@celery_task(name="src.tasks.notification_tasks.broadcast_system_message", bind=True)
def broadcast_system_message(
    self,
    title: str,
    message: str,
    priority: str = "medium",
    target_users: list[str] | None = None,
) -> dict:
    """
    Broadcast a system message to all users or specific users.

    Used for maintenance notices, feature announcements, etc.
    """
    import asyncio

    from src.services.websocket_service import get_websocket_service

    logger.info(f"Broadcasting system message: {title}")

    try:
        ws_service = get_websocket_service()

        if target_users:
            # Send to specific users
            sent = 0
            for user_id in target_users:
                loop = asyncio.new_event_loop()
                asyncio.set_event_loop(loop)
                count = loop.run_until_complete(
                    ws_service.send_notification(
                        user_id=user_id,
                        title=title,
                        body=message,
                        notification_type="system",
                    )
                )
                loop.close()
                sent += count
        else:
            # Broadcast to all connected users
            # In production, would iterate through all active connections
            sent = 0

        return {
            "title": title,
            "target_users": len(target_users) if target_users else "all",
            "delivered": sent,
            "broadcast_at": datetime.now(UTC).isoformat(),
        }

    except Exception as e:
        logger.error(f"Failed to broadcast message: {e}")
        raise
