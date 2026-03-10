"""
Request Context — Thread-safe request-scoped state via contextvars.

Provides a single source of truth for the current request ID, accessible
from any layer (middleware → routes → services → DB → AI calls → logs)
without explicit parameter passing.

Usage in services/utilities::

    from src.core.request_context import get_request_id
    logger.info("Processing order", extra={"request_id": get_request_id()})

The middleware sets the value automatically; application code only reads.
"""

from __future__ import annotations

import logging
import uuid
from contextvars import ContextVar
from typing import Final

# ---------------------------------------------------------------------------
# Context variable — one per async task / thread
# ---------------------------------------------------------------------------

_request_id_ctx: Final[ContextVar[str | None]] = ContextVar("request_id", default=None)


# ---------------------------------------------------------------------------
# Public helpers
# ---------------------------------------------------------------------------


def get_request_id() -> str | None:
    """Return the current request ID, or ``None`` outside a request context."""
    return _request_id_ctx.get()


def set_request_id(value: str) -> None:
    """Set the request ID for the current context (called by middleware only)."""
    _request_id_ctx.set(value)


def generate_request_id() -> str:
    """Generate a new UUID-based request ID.

    Short-format: first 8 chars of UUID4 for human readability in logs
    while still providing ~4 billion unique values.
    """
    return uuid.uuid4().hex[:12]


# ---------------------------------------------------------------------------
# Logging filter — auto-inject request_id into every LogRecord
# ---------------------------------------------------------------------------


class RequestIdLogFilter(logging.Filter):
    """Logging filter that adds ``request_id`` to every log record.

    Attach this to your root logger's handler(s) so that formatters
    (JSON or human-readable) always have the field available::

        handler.addFilter(RequestIdLogFilter())
    """

    def filter(self, record: logging.LogRecord) -> bool:
        record.request_id = _request_id_ctx.get()  # type: ignore[attr-defined]
        return True
