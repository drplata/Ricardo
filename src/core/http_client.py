"""Shared httpx.AsyncClient pool — avoids per-request TCP/TLS overhead.

Usage:
    from src.core.http_client import get_http_client

    client = get_http_client()
    resp = await client.get("https://example.com", timeout=15)

The client is created lazily on first access and closed during
application shutdown via ``close_http_client()``, which is called
from the FastAPI lifespan handler.
"""

from __future__ import annotations

import logging

import httpx

logger = logging.getLogger(__name__)

_client: httpx.AsyncClient | None = None


def get_http_client() -> httpx.AsyncClient:
    """Return the shared async HTTP client, creating it lazily if needed."""
    global _client
    if _client is None or _client.is_closed:
        _client = httpx.AsyncClient(
            # Sane defaults — callers can override per-request via timeout= kwarg
            timeout=httpx.Timeout(30.0, connect=10.0),
            limits=httpx.Limits(
                max_connections=100,
                max_keepalive_connections=20,
                keepalive_expiry=30,
            ),
            follow_redirects=True,
        )
        logger.info("✅ Shared httpx.AsyncClient created")
    return _client


async def close_http_client() -> None:
    """Close the shared client — call during app shutdown."""
    global _client
    if _client is not None and not _client.is_closed:
        await _client.aclose()
        logger.info("✅ Shared httpx.AsyncClient closed")
    _client = None
