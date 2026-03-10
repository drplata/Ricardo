"""
SnapTrade Webhook Endpoint (v7.0 §2)

Receives and processes webhook events from SnapTrade:
- CONNECTION_ADDED / CONNECTION_DELETED / CONNECTION_BROKEN / CONNECTION_FIXED
- ACCOUNT_HOLDINGS_UPDATED / ACCOUNT_TRANSACTIONS_UPDATED
- NEW_ACCOUNT_AVAILABLE / USER_REGISTERED / CONNECTION_ATTEMPTED

Verifies HMAC-SHA256 signature on every request.
"""

import hashlib
import hmac
import json
import logging
from base64 import b64encode
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, HTTPException, Request, status
from sqlalchemy.orm import Session

from src.database.broker_models import BrokerConnection, ConnectionStatus
from src.database.connection import SessionLocal

logger = logging.getLogger(__name__)
router = APIRouter()

# Maximum age of a webhook event (seconds) to prevent replay attacks
MAX_WEBHOOK_AGE = 300  # 5 minutes


def _verify_signature(payload: dict, signature: str) -> bool:
    """
    Verify SnapTrade webhook HMAC-SHA256 signature.

    Per SnapTrade docs:
    - Header: 'Signature'
    - Sign: json.dumps(payload, separators=(",", ":"), sort_keys=True)
    - Key: SNAPTRADE_CONSUMER_KEY (client secret)
    - Encoding: base64 of HMAC-SHA256 digest
    """
    from src.config.settings import config

    consumer_key = config.SNAPTRADE_CONSUMER_KEY
    if not consumer_key:
        logger.error("SNAPTRADE_CONSUMER_KEY not configured — cannot verify webhook")
        return False

    if not signature:
        logger.warning("No Signature header present in webhook request")
        return False

    # Compute expected signature per SnapTrade docs
    sig_content = json.dumps(payload, separators=(",", ":"), sort_keys=True)
    sig_digest = hmac.new(
        consumer_key.encode(),
        sig_content.encode(),
        hashlib.sha256,
    ).digest()
    expected = b64encode(sig_digest).decode()

    if not hmac.compare_digest(expected, signature):
        logger.warning(
            "Webhook HMAC mismatch — verify the webhook is registered under "
            "the correct SnapTrade Client ID (production, not test)"
        )
        return False

    # Check timestamp freshness from payload (replay protection) — advisory only
    event_timestamp = payload.get("eventTimestamp", "")
    if event_timestamp:
        try:
            ts = datetime.fromisoformat(event_timestamp)
            age = abs((datetime.now(UTC) - ts).total_seconds())
            if age > MAX_WEBHOOK_AGE:
                logger.warning(
                    f"Webhook timestamp is {age:.0f}s old (max {MAX_WEBHOOK_AGE}s) "
                    "— accepting anyway as signature is valid"
                )
        except (ValueError, TypeError):
            pass  # Non-standard timestamp format, skip check

    return True


@router.post("/broker/webhook", status_code=200, response_model=dict[str, Any])
async def snaptrade_webhook(request: Request):
    """
    SnapTrade webhook receiver.

    Accepts webhook events, verifies signature, and processes:
    - Connection lifecycle events
    - Holdings/transaction sync triggers
    - Account discovery events
    """
    body = await request.body()
    signature = request.headers.get("Signature", "")

    # Parse payload first (needed for signature verification)
    try:
        payload = json.loads(body)
    except Exception:
        logger.error("Webhook payload is not valid JSON")
        raise HTTPException(status_code=400, detail="Invalid JSON payload")

    # Verify signature
    if not _verify_signature(payload, signature):
        logger.warning("Webhook signature verification failed")
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid webhook signature",
        )

    event_type = payload.get("eventType", payload.get("type", "UNKNOWN"))
    user_id = payload.get("userId", "")
    data = payload

    logger.info(f"SnapTrade webhook received: type={event_type} userId={user_id}")

    db: Session = SessionLocal()
    try:
        if event_type == "USER_REGISTERED":
            _handle_user_registered(db, user_id, data)

        elif event_type == "CONNECTION_ATTEMPTED":
            _handle_connection_attempted(db, user_id, data)

        elif event_type == "CONNECTION_ADDED":
            _handle_connection_added(db, user_id, data)

        elif event_type == "CONNECTION_DELETED":
            _handle_connection_deleted(db, user_id, data)

        elif event_type == "CONNECTION_BROKEN":
            _handle_connection_broken(db, user_id, data)

        elif event_type == "CONNECTION_FIXED":
            _handle_connection_fixed(db, user_id, data)

        elif event_type == "NEW_ACCOUNT_AVAILABLE":
            _handle_new_account(db, user_id, data)

        elif event_type == "ACCOUNT_HOLDINGS_UPDATED":
            _handle_holdings_updated(db, user_id, data)

        elif event_type == "ACCOUNT_TRANSACTIONS_UPDATED":
            _handle_transactions_updated(db, user_id, data)

        else:
            logger.info(f"Unhandled webhook event type: {event_type}")

        db.commit()
    except Exception as e:
        db.rollback()
        logger.exception(f"Error processing webhook event {event_type}: {e}")
        # Return 200 anyway to prevent SnapTrade retries for processing errors
    finally:
        db.close()

    return {"status": "ok", "event": event_type}


# ── Event Handlers ──────────────────────────────────────────────────────────


def _find_connection(db: Session, snap_user_id: str) -> BrokerConnection | None:
    """Find broker connection by SnapTrade userId (si_<user_id>)."""
    return (
        db.query(BrokerConnection).filter(BrokerConnection.provider_user_id == snap_user_id).first()
    )


def _handle_user_registered(db: Session, user_id: str, data: dict) -> None:
    """USER_REGISTERED: SnapTrade user was registered server-side."""
    logger.info(f"SnapTrade user registered: {user_id}")


def _handle_connection_attempted(db: Session, user_id: str, data: dict) -> None:
    """CONNECTION_ATTEMPTED: User tried to connect a brokerage."""
    result = data.get("connectionAttemptedResult", data.get("status", "unknown"))
    brokerage_id = data.get("brokerageId", "")
    logger.info(f"Connection attempt for {user_id}: result={result}, brokerage={brokerage_id}")


def _handle_connection_added(db: Session, user_id: str, data: dict) -> None:
    """CONNECTION_ADDED: Brokerage connection established successfully."""
    conn = _find_connection(db, user_id)
    if not conn:
        logger.warning(f"CONNECTION_ADDED but no BrokerConnection for user {user_id}")
        return

    auth_id = data.get("brokerageAuthorizationId", data.get("authorizationId", ""))
    brokerage = data.get("brokerageId", data.get("brokerage", ""))

    conn.connection_status = ConnectionStatus.CONNECTED
    conn.is_active = True
    conn.brokerage_authorization_id = auth_id
    if brokerage:
        conn.brokerage_name = brokerage
    conn.error_message = None
    conn.last_webhook_at = datetime.now(UTC)
    conn.webhook_error_count = 0

    logger.info(f"Connection established for {user_id}: auth_id={auth_id}, broker={brokerage}")

    # Trigger initial portfolio sync
    _trigger_portfolio_sync(conn)


def _handle_connection_deleted(db: Session, user_id: str, data: dict) -> None:
    """CONNECTION_DELETED: Brokerage connection removed."""
    conn = _find_connection(db, user_id)
    if conn:
        conn.connection_status = ConnectionStatus.DISCONNECTED
        conn.is_active = False
        conn.last_webhook_at = datetime.now(UTC)
        logger.info(f"Connection deleted for {user_id}")


def _handle_connection_broken(db: Session, user_id: str, data: dict) -> None:
    """CONNECTION_BROKEN: Brokerage connection is broken (needs reauth)."""
    conn = _find_connection(db, user_id)
    if conn:
        error = data.get("error", data.get("message", "Connection broken"))
        conn.connection_status = ConnectionStatus.ERROR
        conn.error_message = str(error)[:500]
        conn.last_webhook_at = datetime.now(UTC)
        conn.webhook_error_count = (conn.webhook_error_count or 0) + 1
        logger.warning(f"Connection broken for {user_id}: {error}")


def _handle_connection_fixed(db: Session, user_id: str, data: dict) -> None:
    """CONNECTION_FIXED: Previously broken connection is restored."""
    conn = _find_connection(db, user_id)
    if conn:
        conn.connection_status = ConnectionStatus.CONNECTED
        conn.is_active = True
        conn.error_message = None
        conn.last_webhook_at = datetime.now(UTC)
        conn.webhook_error_count = 0
        logger.info(f"Connection fixed for {user_id}")

        # Re-sync after fix
        _trigger_portfolio_sync(conn)


def _handle_new_account(db: Session, user_id: str, data: dict) -> None:
    """NEW_ACCOUNT_AVAILABLE: New account discovered on connected brokerage."""
    conn = _find_connection(db, user_id)
    if conn:
        account_id = data.get("accountId", data.get("account_id", ""))
        if account_id:
            conn.account_id = account_id
        conn.last_webhook_at = datetime.now(UTC)
        logger.info(f"New account available for {user_id}: {account_id}")


def _handle_holdings_updated(db: Session, user_id: str, data: dict) -> None:
    """ACCOUNT_HOLDINGS_UPDATED: Holdings changed — trigger portfolio sync."""
    conn = _find_connection(db, user_id)
    if conn:
        conn.last_webhook_at = datetime.now(UTC)
        logger.info(f"Holdings updated for {user_id} — triggering sync")
        _trigger_portfolio_sync(conn)


def _handle_transactions_updated(db: Session, user_id: str, data: dict) -> None:
    """ACCOUNT_TRANSACTIONS_UPDATED: Transaction history changed."""
    conn = _find_connection(db, user_id)
    if conn:
        conn.last_webhook_at = datetime.now(UTC)
        logger.info(f"Transactions updated for {user_id}")


def _trigger_portfolio_sync(conn: BrokerConnection) -> None:
    """Enqueue a portfolio sync task for this connection."""
    try:
        from src.tasks.portfolio_tasks import sync_broker_positions

        sync_broker_positions.delay(
            user_id=str(conn.user_id),
            portfolio_id="all",
        )
    except Exception as e:
        logger.warning(f"Could not enqueue portfolio sync: {e}")
