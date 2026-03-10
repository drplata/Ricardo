"""Tests for src/core/http_client.py — shared httpx.AsyncClient pool.

Tests cover lazy creation, singleton behavior, close lifecycle, and
re-creation after close.
"""

import httpx
import pytest

import src.core.http_client as http_module
from src.core.http_client import close_http_client, get_http_client


@pytest.fixture(autouse=True)
def reset_client():
    """Reset the module-level client singleton between tests."""
    http_module._client = None
    yield
    http_module._client = None


class TestGetHttpClient:
    def test_returns_async_client(self):
        client = get_http_client()
        assert isinstance(client, httpx.AsyncClient)

    def test_singleton_behavior(self):
        c1 = get_http_client()
        c2 = get_http_client()
        assert c1 is c2

    def test_client_has_timeout(self):
        client = get_http_client()
        assert client.timeout.connect == 10.0
        assert client.timeout.read == 30.0

    def test_client_follows_redirects(self):
        client = get_http_client()
        assert client.follow_redirects is True

    def test_client_has_connection_limits(self):
        client = get_http_client()
        pool = client._transport._pool
        assert pool._max_connections == 100
        assert pool._max_keepalive_connections == 20


class TestCloseHttpClient:
    @pytest.mark.asyncio
    async def test_close_sets_none(self):
        _ = get_http_client()
        await close_http_client()
        assert http_module._client is None

    @pytest.mark.asyncio
    async def test_close_idempotent(self):
        await close_http_client()  # No client yet — should not raise
        assert http_module._client is None

    @pytest.mark.asyncio
    async def test_recreate_after_close(self):
        c1 = get_http_client()
        await close_http_client()
        c2 = get_http_client()
        assert c2 is not c1
        assert isinstance(c2, httpx.AsyncClient)

    @pytest.mark.asyncio
    async def test_close_on_closed_client(self):
        client = get_http_client()
        await client.aclose()
        # Now call our close — should handle already-closed gracefully
        await close_http_client()
        assert http_module._client is None

    def test_get_after_manual_close_recreates(self):
        """If the client is manually closed, get_http_client() should recreate."""
        import asyncio

        c1 = get_http_client()
        loop = asyncio.new_event_loop()
        try:
            loop.run_until_complete(c1.aclose())
        finally:
            loop.close()
        c2 = get_http_client()
        assert c2 is not c1
        assert not c2.is_closed
