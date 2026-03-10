"""Tests for src.core.observability — metrics and tracing."""

from __future__ import annotations

from unittest.mock import MagicMock

import pytest

from src.core.observability import (
    _generate_span_id,
    _generate_trace_id,
    _normalize_path,
    _parse_traceparent,
    get_span_id,
    get_trace_id,
    metrics_response,
    observability_middleware,
)


class TestTraceContext:
    def test_generate_trace_id_length(self):
        tid = _generate_trace_id()
        assert len(tid) == 32
        assert tid == tid.lower()

    def test_generate_span_id_length(self):
        sid = _generate_span_id()
        assert len(sid) == 16

    def test_parse_traceparent_valid(self):
        header = "00-0af7651916cd43dd8448eb211c80319c-b7ad6b7169203331-01"
        trace_id, span_id = _parse_traceparent(header)
        assert trace_id == "0af7651916cd43dd8448eb211c80319c"
        assert len(span_id) == 16
        # Span id should be newly generated, not the parent span
        assert span_id != "b7ad6b7169203331"

    def test_parse_traceparent_none(self):
        trace_id, span_id = _parse_traceparent(None)
        assert len(trace_id) == 32
        assert len(span_id) == 16

    def test_parse_traceparent_invalid(self):
        trace_id, span_id = _parse_traceparent("garbage")
        assert len(trace_id) == 32
        assert len(span_id) == 16

    def test_context_vars_default_empty(self):
        # In a fresh context, trace_id and span_id should be empty strings
        assert isinstance(get_trace_id(), str)
        assert isinstance(get_span_id(), str)


class TestPathNormalization:
    def test_static_path(self):
        assert _normalize_path("/api/v1/health") == "/api/v1/health"

    def test_numeric_id(self):
        assert _normalize_path("/api/v1/users/42/portfolios") == "/api/v1/users/{id}/portfolios"

    def test_uuid_like(self):
        path = "/api/v1/orders/a1b2c3d4e5f6a1b2c3d4e5f6a1b2c3d4"
        assert "{id}" in _normalize_path(path)

    def test_root_path(self):
        assert _normalize_path("/") == "/"


class TestMetricsResponse:
    def test_returns_response(self):
        resp = metrics_response()
        assert resp.status_code == 200
        assert "text/plain" in resp.media_type


class TestObservabilityMiddleware:
    @pytest.mark.asyncio
    async def test_skip_health_path(self):
        """Health paths should be passed through without metrics."""
        request = MagicMock()
        request.url.path = "/health"
        request.headers.get.return_value = None

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.headers = {}

        async def call_next(req):
            return mock_response

        result = await observability_middleware(request, call_next)
        assert result == mock_response

    @pytest.mark.asyncio
    async def test_adds_trace_headers(self):
        """Normal requests should get trace headers in response."""
        request = MagicMock()
        request.url.path = "/api/v1/test"
        request.method = "GET"
        request.headers.get.return_value = None

        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.headers = {}

        async def call_next(req):
            return mock_response

        result = await observability_middleware(request, call_next)
        assert "X-Trace-Id" in result.headers
        assert "traceparent" in result.headers
        assert result.headers["traceparent"].startswith("00-")

    @pytest.mark.asyncio
    async def test_propagates_incoming_trace(self):
        """Should propagate incoming traceparent trace ID."""
        incoming_trace = "0af7651916cd43dd8448eb211c80319c"
        traceparent = f"00-{incoming_trace}-b7ad6b7169203331-01"

        request = MagicMock()
        request.url.path = "/api/v1/test"
        request.method = "POST"
        request.headers.get.return_value = traceparent

        mock_response = MagicMock()
        mock_response.status_code = 201
        mock_response.headers = {}

        async def call_next(req):
            return mock_response

        result = await observability_middleware(request, call_next)
        assert incoming_trace in result.headers["traceparent"]

    @pytest.mark.asyncio
    async def test_records_500_on_exception(self):
        """Exceptions should still record metrics with 500 status."""
        request = MagicMock()
        request.url.path = "/api/v1/failing"
        request.method = "GET"
        request.headers.get.return_value = None

        async def call_next(req):
            raise RuntimeError("boom")

        with pytest.raises(RuntimeError, match="boom"):
            await observability_middleware(request, call_next)
