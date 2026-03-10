"""
Webhook Handlers

Endpoints for receiving webhooks from external services:
- SnapTrade broker (via broker routes)
- Payment processors (Stripe)

Webhook events are persisted to the database (WebhookEventLog)
for audit trail and replay capability.
"""

import logging
import os
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from src.api.dependencies import require_admin
from src.database.models import User, WebhookEventLog

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Webhooks"])


# =============================================================================
# STRIPE WEBHOOK VERIFICATION
# =============================================================================


def verify_stripe_signature(
    payload: bytes,
    signature: str,
    secret: str | None = None,
) -> tuple[bool, dict | None]:
    """
    Verify Stripe webhook signature using Stripe's official SDK.

    Returns:
        Tuple of (is_valid, event_data)
    """
    if not secret:
        secret = os.getenv("STRIPE_WEBHOOK_SECRET")

    if not secret:
        env = os.getenv("ENVIRONMENT", "development").lower()
        skip_verification = os.getenv("SKIP_WEBHOOK_VERIFICATION", "").lower() == "true"
        if env in ("production", "prod", "staging"):
            logger.error("STRIPE_WEBHOOK_SECRET not configured — rejecting webhook in production")
            return False, None
        if not skip_verification:
            logger.error(
                "STRIPE_WEBHOOK_SECRET not configured and SKIP_WEBHOOK_VERIFICATION not set — "
                "rejecting webhook. Set SKIP_WEBHOOK_VERIFICATION=true for local dev."
            )
            return False, None
        # Explicit dev-only skip
        logger.warning("Skipping webhook verification (SKIP_WEBHOOK_VERIFICATION=true)")
        try:
            import json

            return True, json.loads(payload)
        except Exception:
            return False, None

    # Use Stripe's official verification
    try:
        import stripe

        event = stripe.Webhook.construct_event(payload, signature, secret)
        return True, event
    except ValueError as e:
        logger.error(f"Invalid webhook payload: {e}")
        return False, None
    except stripe.error.SignatureVerificationError as e:
        logger.error(f"Invalid Stripe signature: {e}")
        return False, None
    except Exception as e:
        logger.error(f"Error verifying Stripe signature: {e}")
        return False, None


# =============================================================================
# WEBHOOK EVENT STORAGE (DB-backed)
# =============================================================================


class WebhookEvent:
    """In-process wrapper for webhook event data (used during request lifecycle)."""

    def __init__(
        self,
        source: str,
        event_type: str,
        payload: dict,
        event_id: str | None = None,
        received_at: datetime | None = None,
    ):
        self.source = source
        self.event_type = event_type
        self.payload = payload
        self.event_id = event_id
        self.received_at = received_at or datetime.now(UTC)
        self.processed = False
        self.processed_at: datetime | None = None
        self.error: str | None = None
        self._db_id: int | None = None  # DB row ID after persistence


def store_webhook_event(event: WebhookEvent, db: Session | None = None) -> None:
    """Persist webhook event to database."""
    if db is None:
        # Fallback: create a new session for background task context
        from src.database.connection import SessionLocal

        db = SessionLocal()
        try:
            _persist_event(event, db)
            db.commit()
        except Exception:
            db.rollback()
            logger.exception("Failed to persist webhook event to DB")
        finally:
            db.close()
    else:
        _persist_event(event, db)


def _persist_event(event: WebhookEvent, db: Session) -> None:
    """Insert webhook event row."""
    # Skip if event_id already exists (dedup)
    if event.event_id:
        existing = (
            db.query(WebhookEventLog).filter(WebhookEventLog.event_id == event.event_id).first()
        )
        if existing:
            logger.info(f"Duplicate webhook event_id={event.event_id}, skipping")
            event._db_id = existing.id
            return

    row = WebhookEventLog(
        source=event.source,
        event_type=event.event_type,
        event_id=event.event_id,
        payload=event.payload,
        received_at=event.received_at,
        processed=event.processed,
        processed_at=event.processed_at,
        error=event.error,
    )
    db.add(row)
    db.flush()
    event._db_id = row.id


def mark_event_processed(event: WebhookEvent, error: str | None = None) -> None:
    """Mark a webhook event as processed in the DB."""
    if event._db_id is None:
        return
    from src.database.connection import SessionLocal

    db = SessionLocal()
    try:
        row = db.query(WebhookEventLog).filter(WebhookEventLog.id == event._db_id).first()
        if row:
            row.processed = True
            row.processed_at = datetime.now(UTC)
            row.error = error
            db.commit()
    except Exception:
        db.rollback()
        logger.exception("Failed to mark webhook event as processed")
    finally:
        db.close()


def get_recent_events(source: str | None = None, limit: int = 50) -> list[WebhookEventLog]:
    """Get recent webhook events from DB."""
    from src.database.connection import SessionLocal

    db = SessionLocal()
    try:
        query = db.query(WebhookEventLog)
        if source:
            query = query.filter(WebhookEventLog.source == source)
        return query.order_by(WebhookEventLog.received_at.desc()).limit(limit).all()
    finally:
        db.close()


# =============================================================================
# STRIPE WEBHOOK HANDLERS (for billing)
# =============================================================================


def process_stripe_event(event: WebhookEvent, event_data: dict | None = None) -> dict:
    """
    Process Stripe webhook event using the centralized WebhookHandler.

    Args:
        event: The stored webhook event
        event_data: Parsed Stripe event data (from signature verification)

    Returns:
        Processing result dictionary
    """
    from src.services.webhook_handler import get_webhook_handler

    # Use provided event_data or extract from payload
    if event_data is None:
        payload = event.payload
        event_type = payload.get("type", "unknown")
        data = payload.get("data", {}).get("object", {})
        event_id = payload.get("id", "unknown")
    else:
        # Stripe event object structure
        event_type = event_data.get("type", "unknown")
        data = event_data.get("data", {}).get("object", {})
        event_id = event_data.get("id", "unknown")

    logger.info(f"Processing Stripe event: {event_type} (ID: {event_id})")

    try:
        # Use centralized webhook handler
        handler = get_webhook_handler()
        result = handler.handle_event(event_type, data, event_id)

        event.processed = True
        event.processed_at = datetime.now(UTC)
        mark_event_processed(event)

        return result

    except Exception as e:
        logger.error(f"Error processing Stripe event {event_type}: {e}")
        event.processed = False
        event.error = str(e)
        mark_event_processed(event, error=str(e))
        return {"status": "error", "error": str(e)}


@router.post("/stripe", status_code=status.HTTP_200_OK, response_model=dict[str, Any])
async def stripe_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    stripe_signature: str | None = Header(None, alias="Stripe-Signature"),
):
    """
    Receive webhooks from Stripe.

    Configure this endpoint in Stripe Dashboard:
    https://dashboard.stripe.com/webhooks

    Events to subscribe to:
    - customer.subscription.created
    - customer.subscription.updated
    - customer.subscription.deleted
    - customer.subscription.trial_will_end
    - invoice.paid
    - invoice.payment_failed
    - payment_intent.succeeded
    - charge.refunded

    Note: For production, prefer using the dedicated webhook server
    at /webhook/stripe (port 8000) for better isolation.
    """
    body = await request.body()

    # Verify signature and parse event
    if not stripe_signature:
        logger.warning("Missing Stripe-Signature header")
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Missing Stripe-Signature header",
        )

    is_valid, event_data = verify_stripe_signature(body, stripe_signature)

    if not is_valid:
        logger.warning("Invalid Stripe webhook signature")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid signature",
        )

    # Extract event info
    event_type = event_data.get("type", "unknown")
    event_id = event_data.get("id", "unknown")

    # Store event for audit (with event_id for dedup)
    stored_event = WebhookEvent(
        source="stripe",
        event_type=event_type,
        payload=event_data if isinstance(event_data, dict) else event_data.to_dict(),
        event_id=event_id,
    )
    store_webhook_event(stored_event)

    logger.info(f"Received Stripe webhook: {event_type} (ID: {event_id})")

    # Process in background to return 200 quickly
    background_tasks.add_task(process_stripe_event, stored_event, event_data)

    return {"received": True, "event_id": event_id, "event_type": event_type}


# =============================================================================
# ADMIN ENDPOINTS
# =============================================================================


@router.get("/events", response_model=list[dict])
def list_webhook_events(
    source: str | None = None,
    limit: int = 50,
    current_user: User = Depends(require_admin),
):
    """
    List recent webhook events (admin only).

    For debugging and audit purposes.
    """
    events = get_recent_events(source=source, limit=limit)

    return [
        {
            "source": e.source,
            "event_type": e.event_type,
            "received_at": e.received_at.isoformat(),
            "processed": e.processed,
            "processed_at": e.processed_at.isoformat() if e.processed_at else None,
            "error": e.error,
            # Don't include full payload for privacy
            "payload_keys": list(e.payload.keys()) if e.payload else [],
        }
        for e in reversed(events)
    ]


@router.get("/health", response_model=dict[str, Any])
def webhook_health(current_user: User = Depends(require_admin)):
    """Check webhook endpoint health."""
    recent_events = get_recent_events(limit=100)

    # Calculate stats
    stripe_events = [e for e in recent_events if e.source == "stripe"]
    snaptrade_events = [e for e in recent_events if e.source == "snaptrade"]

    processed = [e for e in recent_events if e.processed]
    failed = [e for e in recent_events if e.error]

    return {
        "status": "healthy",
        "recent_events": len(recent_events),
        "by_source": {
            "stripe": len(stripe_events),
            "snaptrade": len(snaptrade_events),
        },
        "processed": len(processed),
        "failed": len(failed),
    }
