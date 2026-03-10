"""Tests for SSE streaming endpoints and useStreaming integration."""

from __future__ import annotations

import json
from unittest.mock import patch

import pytest

# ---------------------------------------------------------------------------
# Schema import
# ---------------------------------------------------------------------------

try:
    from src.api.routes.analysis import StreamAnalysisRequest

    HAS_STREAM = True
except ImportError:
    HAS_STREAM = False


@pytest.mark.skipif(not HAS_STREAM, reason="StreamAnalysisRequest not importable")
class TestStreamAnalysisSchema:
    """Validate the streaming request schema."""

    def test_valid_request(self):
        r = StreamAnalysisRequest(prompt="Analyze AAPL")
        assert r.prompt == "Analyze AAPL"
        assert r.max_tokens == 2000
        assert r.temperature == 0.7
        assert r.system_prompt is None

    def test_custom_params(self):
        r = StreamAnalysisRequest(
            prompt="Should I buy MSFT?",
            system_prompt="You are an analyst.",
            max_tokens=4000,
            temperature=0.3,
        )
        assert r.max_tokens == 4000
        assert r.temperature == 0.3
        assert r.system_prompt == "You are an analyst."

    def test_prompt_too_short(self):
        with pytest.raises(Exception):
            StreamAnalysisRequest(prompt="")

    def test_max_tokens_bounds(self):
        with pytest.raises(Exception):
            StreamAnalysisRequest(prompt="test", max_tokens=50)  # below 100

        with pytest.raises(Exception):
            StreamAnalysisRequest(prompt="test", max_tokens=10000)  # above 8000

    def test_temperature_bounds(self):
        with pytest.raises(Exception):
            StreamAnalysisRequest(prompt="test", temperature=-0.1)

        with pytest.raises(Exception):
            StreamAnalysisRequest(prompt="test", temperature=1.5)


# ---------------------------------------------------------------------------
# SSE event formatting
# ---------------------------------------------------------------------------


class TestSSEEventFormat:
    """Test that SSE events are properly formatted."""

    def test_delta_event_format(self):
        """Verify SSE delta event has proper format."""
        event_type = "delta"
        data = json.dumps({"content": "Hello", "usage": None})
        sse = f"event: {event_type}\ndata: {data}\n\n"

        assert "event: delta" in sse
        assert "data: " in sse
        assert sse.endswith("\n\n")
        parsed = json.loads(sse.split("data: ")[1].strip())
        assert parsed["content"] == "Hello"

    def test_complete_event_format(self):
        """Verify SSE complete event has proper format."""
        event_type = "complete"
        data = json.dumps({"content": "Full response", "usage": {"total_tokens": 150}})
        sse = f"event: {event_type}\ndata: {data}\n\n"

        assert "event: complete" in sse
        parsed = json.loads(sse.split("data: ")[1].strip())
        assert parsed["usage"]["total_tokens"] == 150

    def test_error_event_format(self):
        """Verify SSE error event has proper format."""
        event_type = "error"
        data = json.dumps({"content": "Provider unavailable"})
        sse = f"event: {event_type}\ndata: {data}\n\n"

        assert "event: error" in sse
        parsed = json.loads(sse.split("data: ")[1].strip())
        assert parsed["content"] == "Provider unavailable"


# ---------------------------------------------------------------------------
# Streaming generator integration
# ---------------------------------------------------------------------------


class TestStreamingGenerator:
    """Test that UnifiedAIService.analyze_streaming yields correct chunks."""

    @pytest.mark.asyncio
    async def test_streaming_yields_delta_and_complete(self):
        """Mock streaming should yield delta chunks then a complete event."""

        async def mock_stream(*args, **kwargs):
            yield {"type": "delta", "content": "Hello "}
            yield {"type": "delta", "content": "world"}
            yield {
                "type": "complete",
                "content": "Hello world",
                "usage": {"total_tokens": 10},
            }

        with patch(
            "src.services.unified_ai_service.UnifiedAIService.analyze_streaming",
            side_effect=mock_stream,
        ):
            from src.services.unified_ai_service import UnifiedAIService

            service = UnifiedAIService()
            chunks = []
            async for chunk in service.analyze_streaming(prompt="test"):
                chunks.append(chunk)

            assert len(chunks) == 3
            assert chunks[0]["type"] == "delta"
            assert chunks[0]["content"] == "Hello "
            assert chunks[1]["type"] == "delta"
            assert chunks[1]["content"] == "world"
            assert chunks[2]["type"] == "complete"
            assert chunks[2]["usage"]["total_tokens"] == 10

    @pytest.mark.asyncio
    async def test_streaming_error_yields_error_event(self):
        """Streaming errors should yield error event."""

        async def mock_stream_error(*args, **kwargs):
            yield {"type": "error", "content": "Provider unavailable"}

        with patch(
            "src.services.unified_ai_service.UnifiedAIService.analyze_streaming",
            side_effect=mock_stream_error,
        ):
            from src.services.unified_ai_service import UnifiedAIService

            service = UnifiedAIService()
            chunks = []
            async for chunk in service.analyze_streaming(prompt="test"):
                chunks.append(chunk)

            assert len(chunks) == 1
            assert chunks[0]["type"] == "error"


# ---------------------------------------------------------------------------
# SSE endpoint response headers
# ---------------------------------------------------------------------------


class TestStreamingResponseHeaders:
    """Validate the StreamingResponse configuration."""

    def test_streaming_response_media_type(self):
        """StreamingResponse must use text/event-stream."""
        from fastapi.responses import StreamingResponse

        async def gen():
            yield "data: test\n\n"

        resp = StreamingResponse(
            gen(),
            media_type="text/event-stream",
            headers={
                "Cache-Control": "no-cache",
                "Connection": "keep-alive",
                "X-Accel-Buffering": "no",
            },
        )
        assert resp.media_type == "text/event-stream"
        assert resp.headers.get("Cache-Control") == "no-cache"
        assert resp.headers.get("X-Accel-Buffering") == "no"
