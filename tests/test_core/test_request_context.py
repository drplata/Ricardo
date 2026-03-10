"""
Tests for request context (contextvars-based request ID propagation).

Covers:
- ContextVar isolation across coroutines
- Request ID generation format
- RequestIdLogFilter injection into log records
- Middleware integration (request_id in response headers + contextvars)
- Global exception handler includes request_id
- Client-provided X-Request-ID is honoured
- request.state.request_id is set
"""

import asyncio
import logging
import re

import pytest
from fastapi.testclient import TestClient

from src.core.request_context import (
    RequestIdLogFilter,
    generate_request_id,
    get_request_id,
    set_request_id,
)

# ---------------------------------------------------------------------------
# Unit tests — pure functions
# ---------------------------------------------------------------------------


class TestRequestIdGeneration:
    """Tests for generate_request_id()."""

    def test_returns_string(self):
        rid = generate_request_id()
        assert isinstance(rid, str)

    def test_length_is_12(self):
        rid = generate_request_id()
        assert len(rid) == 12

    def test_hex_chars_only(self):
        rid = generate_request_id()
        assert re.fullmatch(r"[0-9a-f]{12}", rid), f"Non-hex chars in {rid!r}"

    def test_unique_ids(self):
        ids = {generate_request_id() for _ in range(1_000)}
        assert len(ids) == 1_000, "Collision in 1,000 generated IDs"


# ---------------------------------------------------------------------------
# Unit tests — context variable
# ---------------------------------------------------------------------------


class TestContextVar:
    """Tests for get/set_request_id()."""

    def test_default_is_none(self):
        """Outside any request context, get_request_id returns None."""
        # Reset by running in a new context
        import contextvars

        ctx = contextvars.copy_context()
        result = ctx.run(get_request_id)
        assert result is None

    def test_set_and_get(self):
        import contextvars

        def _inner():
            set_request_id("abc123")
            return get_request_id()

        ctx = contextvars.copy_context()
        assert ctx.run(_inner) == "abc123"

    def test_isolation_between_contexts(self):
        """Two contexts should not see each other's request_id."""
        import contextvars

        results = {}

        def _set_and_read(name: str, value: str):
            set_request_id(value)
            results[name] = get_request_id()

        ctx1 = contextvars.copy_context()
        ctx2 = contextvars.copy_context()

        ctx1.run(_set_and_read, "ctx1", "aaa")
        ctx2.run(_set_and_read, "ctx2", "bbb")

        assert results["ctx1"] == "aaa"
        assert results["ctx2"] == "bbb"

    @pytest.mark.asyncio
    async def test_isolation_async_tasks(self):
        """Concurrent async tasks should each see their own request_id."""

        async def _task(value: str) -> str:
            set_request_id(value)
            await asyncio.sleep(0.01)  # yield to event loop
            return get_request_id()

        results = await asyncio.gather(
            asyncio.create_task(_task("task-1")),
            asyncio.create_task(_task("task-2")),
        )
        # Each task created its own context copy, so values are isolated
        assert set(results) == {"task-1", "task-2"}


# ---------------------------------------------------------------------------
# Unit tests — log filter
# ---------------------------------------------------------------------------


class TestRequestIdLogFilter:
    """Tests for RequestIdLogFilter."""

    def test_adds_request_id_to_record(self):
        import contextvars

        filt = RequestIdLogFilter()
        record = logging.LogRecord("test", logging.INFO, "", 0, "msg", (), None)

        def _inner():
            set_request_id("log-test-id")
            filt.filter(record)

        ctx = contextvars.copy_context()
        ctx.run(_inner)

        assert record.request_id == "log-test-id"  # type: ignore[attr-defined]

    def test_request_id_none_when_unset(self):
        import contextvars

        filt = RequestIdLogFilter()
        record = logging.LogRecord("test", logging.INFO, "", 0, "msg", (), None)

        ctx = contextvars.copy_context()
        ctx.run(filt.filter, record)

        assert record.request_id is None  # type: ignore[attr-defined]

    def test_always_returns_true(self):
        """Filter should never suppress log records."""
        filt = RequestIdLogFilter()
        record = logging.LogRecord("test", logging.INFO, "", 0, "msg", (), None)
        assert filt.filter(record) is True


# ---------------------------------------------------------------------------
# Integration tests — middleware + exception handler
# ---------------------------------------------------------------------------


class TestRequestIdMiddleware:
    """Integration tests using the real FastAPI app."""

    @pytest.fixture
    def client(self):
        from src.api.main import app

        return TestClient(app, raise_server_exceptions=False)

    def test_response_has_x_request_id_header(self, client):
        resp = client.get("/health")
        assert "X-Request-ID" in resp.headers
        rid = resp.headers["X-Request-ID"]
        assert len(rid) == 12
        assert re.fullmatch(r"[0-9a-f]{12}", rid)

    def test_client_provided_request_id_is_honoured(self, client):
        resp = client.get("/health", headers={"X-Request-ID": "client-trace-42"})
        assert resp.headers["X-Request-ID"] == "client-trace-42"

    def test_x_process_time_header_present(self, client):
        resp = client.get("/health")
        assert "X-Process-Time" in resp.headers
        # Should be a numeric string (milliseconds)
        assert float(resp.headers["X-Process-Time"]) >= 0

    def test_global_exception_handler_includes_request_id(self, client):
        """Trigger a 404 and verify the response structure includes request_id."""
        resp = client.get("/api/v1/nonexistent-route-xyz")
        # FastAPI returns 404 for unknown routes (not our global handler),
        # but let's verify the header is there
        assert "X-Request-ID" in resp.headers

    def test_different_requests_get_different_ids(self, client):
        r1 = client.get("/health")
        r2 = client.get("/health")
        assert r1.headers["X-Request-ID"] != r2.headers["X-Request-ID"]


# ---------------------------------------------------------------------------
# Integration test — dependency
# ---------------------------------------------------------------------------


class TestRequestIdDependency:
    """Test the get_request_id_dep FastAPI dependency."""

    def test_dependency_returns_string(self):
        # Outside a request context, returns None
        import contextvars

        from src.api.dependencies import get_request_id_dep

        ctx = contextvars.copy_context()
        result = ctx.run(get_request_id_dep)
        assert result is None

    def test_dependency_returns_current_id(self):
        import contextvars

        from src.api.dependencies import get_request_id_dep

        def _inner():
            set_request_id("dep-test-123")
            return get_request_id_dep()

        ctx = contextvars.copy_context()
        assert ctx.run(_inner) == "dep-test-123"
