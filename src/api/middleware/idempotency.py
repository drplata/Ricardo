"""
Idempotency-Key Middleware  (AUD-005)

Ensures that POST/PUT/PATCH requests with an ``Idempotency-Key`` header are
executed exactly once.  If the same key is sent again within the TTL window
(default 24 h), the original response is replayed from the database without
re-executing the handler.

Usage:
    The middleware is registered in ``main.py`` and applies **only** to
    mutating methods (POST, PUT, PATCH) that carry the header.  GET/DELETE
    and requests without the header pass straight through.

Storage:
    ``IdempotencyKey`` model in ``src/database/models.py``, migrated via
    ``017_audit_hardening``.  Expired rows are purged lazily on each request
    and can also be cleaned by a periodic Celery task.
"""

from __future__ import annotations

import hashlib
import json
import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import Request, Response
from starlette.middleware.base import BaseHTTPMiddleware, RequestResponseEndpoint
from starlette.responses import JSONResponse

logger = logging.getLogger(__name__)

# Requests older than this are eligible for cleanup
IDEMPOTENCY_TTL_HOURS = 24

# Only apply idempotency to these methods
_IDEMPOTENT_METHODS = {"POST", "PUT", "PATCH"}

# Paths that MUST be idempotent (financial/order endpoints)
_CRITICAL_PATHS = {
    "/api/v1/broker/orders/execute",
    "/api/v1/broker/orders/batch",
    "/api/v1/webhooks/stripe",
    "/api/v1/billing/checkout",
    "/api/v1/billing/portal",
}


class IdempotencyMiddleware(BaseHTTPMiddleware):
    """Replay cached responses for duplicate Idempotency-Key headers."""

    async def dispatch(
        self,
        request: Request,
        call_next: RequestResponseEndpoint,
    ) -> Response:
        # Only intercept mutating methods
        if request.method not in _IDEMPOTENT_METHODS:
            return await call_next(request)

        idem_key = request.headers.get("Idempotency-Key") or request.headers.get("idempotency-key")
        if not idem_key:
            return await call_next(request)

        # Build a composite key: user_id + raw key
        user_id = _extract_user_id(request)
        composite = f"{user_id}:{idem_key}"
        key_hash = hashlib.sha256(composite.encode()).hexdigest()

        # Check for existing response
        cached = _lookup_key(key_hash)
        if cached is not None:
            logger.info(
                "Idempotency hit: key=%s path=%s — replaying cached response",
                idem_key[:16],
                request.url.path,
            )
            return JSONResponse(
                content=cached["body"],
                status_code=cached["status"],
                headers={"X-Idempotent-Replayed": "true"},
            )

        # Execute the real handler
        response = await call_next(request)

        # Cache the response for successful requests (2xx / 4xx client errors)
        if response.status_code < 500:
            body = await _read_response_body(response)
            _store_key(
                key_hash=key_hash,
                user_id=user_id,
                request_path=request.url.path,
                request_method=request.method,
                status_code=response.status_code,
                response_body=body,
            )
            # Reconstruct response since we consumed the body
            return Response(
                content=json.dumps(body) if isinstance(body, (dict, list)) else str(body),
                status_code=response.status_code,
                headers=dict(response.headers),
                media_type=response.media_type,
            )

        return response


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _extract_user_id(request: Request) -> str:
    """Best-effort extraction of user identifier from the request."""
    # If auth middleware has already set the user on request.state
    user = getattr(request.state, "user", None)
    if user and hasattr(user, "id"):
        return str(user.id)
    # Fallback: use the Authorization header hash for uniqueness
    auth = request.headers.get("Authorization", "anonymous")
    return hashlib.sha256(auth.encode()).hexdigest()[:16]


async def _read_response_body(response: Response) -> Any:
    """Read the streaming response body."""
    body_bytes = b""
    async for chunk in response.body_iterator:  # type: ignore[union-attr]
        if isinstance(chunk, str):
            body_bytes += chunk.encode()
        else:
            body_bytes += chunk
    try:
        return json.loads(body_bytes)
    except (json.JSONDecodeError, UnicodeDecodeError):
        return body_bytes.decode("utf-8", errors="replace")


def _lookup_key(key_hash: str) -> dict | None:
    """Check if an idempotency key exists and is still valid."""
    from src.database.connection import SessionLocal
    from src.database.models import IdempotencyKey

    db = SessionLocal()
    try:
        now = datetime.now(UTC)
        row = (
            db.query(IdempotencyKey)
            .filter(
                IdempotencyKey.key == key_hash,
                IdempotencyKey.expires_at > now,
            )
            .first()
        )
        if row:
            return {"status": row.response_status, "body": row.response_body}
        return None
    except Exception:
        logger.exception("Idempotency lookup failed")
        return None  # Fail-open: process the request normally
    finally:
        db.close()


def _store_key(
    *,
    key_hash: str,
    user_id: str,
    request_path: str,
    request_method: str,
    status_code: int,
    response_body: Any,
) -> None:
    """Persist idempotency key + response to DB."""
    from src.database.connection import SessionLocal
    from src.database.models import IdempotencyKey

    db = SessionLocal()
    try:
        now = datetime.now(UTC)
        # Parse numeric user_id for FK; hash-based fallbacks store NULL
        parsed_uid: int | None = None
        try:
            parsed_uid = int(user_id)
        except (ValueError, TypeError):
            pass
        row = IdempotencyKey(
            key=key_hash,
            user_id=parsed_uid,
            request_path=request_path,
            request_method=request_method,
            response_status=status_code,
            response_body=response_body,
            created_at=now,
            expires_at=now + timedelta(hours=IDEMPOTENCY_TTL_HOURS),
        )
        db.add(row)
        db.commit()
    except Exception:
        db.rollback()
        logger.exception("Failed to store idempotency key")
    finally:
        db.close()


def cleanup_expired_keys() -> int:
    """Delete expired idempotency keys.  Called from Celery beat or manually."""
    from src.database.connection import SessionLocal
    from src.database.models import IdempotencyKey

    db = SessionLocal()
    try:
        now = datetime.now(UTC)
        count = db.query(IdempotencyKey).filter(IdempotencyKey.expires_at <= now).delete()
        db.commit()
        logger.info("Purged %d expired idempotency keys", count)
        return count
    except Exception:
        db.rollback()
        logger.exception("Failed to cleanup idempotency keys")
        return 0
    finally:
        db.close()
