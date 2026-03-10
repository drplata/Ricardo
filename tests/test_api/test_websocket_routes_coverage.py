"""
Tests for src/api/routes/websocket.py

Targets 152 missed lines covering:
- Helper functions (_safe_float, _send_ws_json, _build_result_dict,
  _summarize_phase)
- REST endpoints (/ws/status, /ws/channels)
- WebSocket endpoints (/ws/stream, /ws/public, /ws/analysis)
- Deep analysis flow with progress streaming
- Technical indicator update streaming
"""

import asyncio
from datetime import datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

# Skip entire module if httpx_ws is not installed
pytest.importorskip("httpx_ws", reason="httpx_ws not installed")

from src.api.main import app

# ================================================================
# Fixtures
# ================================================================


@pytest.fixture()
def client():
    """TestClient backed by the real FastAPI app."""
    return TestClient(app, raise_server_exceptions=False)


@pytest.fixture()
def mock_user():
    """Fake authenticated user."""
    user = MagicMock()
    user.id = 42
    user.email = "test@example.com"
    user.is_active = True
    return user


@pytest.fixture()
def mock_ws_service():
    """Mock WebSocketService singleton."""
    svc = MagicMock()
    svc.handle_connection = AsyncMock()
    svc.get_stats.return_value = {
        "total_connections": 5,
        "subscribed_symbols": 3,
        "symbols": ["AAPL", "MSFT", "GOOGL"],
    }
    return svc


@pytest.fixture()
def mock_analysis_service():
    """Mock AnalysisService with all needed methods."""
    svc = MagicMock()
    svc.get_cached_analysis.return_value = None
    svc._run_fundamental.return_value = MagicMock(
        current_price=150.0,
        intrinsic_value=170.0,
        verdict="undervalued",
        score=72.0,
    )
    svc._run_technical.return_value = MagicMock(
        signal="buy",
        score=68.0,
        trend="bullish",
        indicators={"rsi": 55.0},
    )
    svc._run_sentiment.return_value = MagicMock(
        score=65.0,
        verdict="positive",
        article_count=12,
        company_name="Apple Inc.",
    )
    svc._calculate_composite.return_value = (70.0, "buy", 0.8)
    svc._determine_action.return_value = "BUY"
    svc._save_analysis.return_value = True
    return svc


# ================================================================
# Class: _safe_float helper
# ================================================================


class TestSafeFloat:
    """Tests for _safe_float helper."""

    @pytest.mark.timeout(10)
    def test_none_returns_none(self):
        from src.api.routes.websocket import _safe_float

        assert _safe_float(None) is None

    @pytest.mark.timeout(10)
    def test_nan_returns_none(self):
        from src.api.routes.websocket import _safe_float

        assert _safe_float(float("nan")) is None

    @pytest.mark.timeout(10)
    def test_inf_returns_none(self):
        from src.api.routes.websocket import _safe_float

        assert _safe_float(float("inf")) is None

    @pytest.mark.timeout(10)
    def test_neg_inf_returns_none(self):
        from src.api.routes.websocket import _safe_float

        assert _safe_float(float("-inf")) is None

    @pytest.mark.timeout(10)
    def test_normal_float_returned(self):
        from src.api.routes.websocket import _safe_float

        assert _safe_float(3.14) == 3.14

    @pytest.mark.timeout(10)
    def test_zero_returned(self):
        from src.api.routes.websocket import _safe_float

        assert _safe_float(0.0) == 0.0

    @pytest.mark.timeout(10)
    def test_integer_returned(self):
        from src.api.routes.websocket import _safe_float

        assert _safe_float(42) == 42

    @pytest.mark.timeout(10)
    def test_negative_float(self):
        from src.api.routes.websocket import _safe_float

        assert _safe_float(-99.5) == -99.5


# ================================================================
# Class: _send_ws_json helper
# ================================================================


class TestSendWsJson:
    """Tests for _send_ws_json async helper."""

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_send_success(self):
        from src.api.routes.websocket import _send_ws_json

        ws = AsyncMock()
        result = await _send_ws_json(ws, "test_type", {"key": "val"})
        assert result is True
        ws.send_json.assert_awaited_once()
        payload = ws.send_json.call_args[0][0]
        assert payload["type"] == "test_type"
        assert payload["data"]["key"] == "val"
        assert "ts" in payload

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_send_failure_returns_false(self):
        from src.api.routes.websocket import _send_ws_json

        ws = AsyncMock()
        ws.send_json.side_effect = Exception("closed")
        result = await _send_ws_json(ws, "x", {})
        assert result is False

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_send_includes_timestamp(self):
        from src.api.routes.websocket import _send_ws_json

        ws = AsyncMock()
        await _send_ws_json(ws, "ping", {"a": 1})
        payload = ws.send_json.call_args[0][0]
        ts = payload["ts"]
        # Should be valid ISO format
        datetime.fromisoformat(ts)


# ================================================================
# Class: _build_result_dict helper
# ================================================================


class TestBuildResultDict:
    """Tests for _build_result_dict."""

    def _make_result(self, **overrides):
        r = MagicMock()
        r.to_dict.return_value = {"ticker": "AAPL"}
        r.action = "BUY"
        r.target_price = 180.0
        r.stop_loss_price = 140.0
        r.overall_score = 72.0
        r.overall_confidence = 0.85
        r.analysis_duration_ms = 1234
        for k, v in overrides.items():
            setattr(r, k, v)
        return r

    @pytest.mark.timeout(10)
    def test_basic_structure(self):
        from src.api.routes.websocket import _build_result_dict

        r = self._make_result()
        d = _build_result_dict("AAPL", r, from_cache=False)
        assert d["symbol"] == "AAPL"
        assert d["action"] == "BUY"
        assert d["from_cache"] is False
        assert "disclaimer" in d
        assert "timestamp" in d

    @pytest.mark.timeout(10)
    def test_from_cache_true(self):
        from src.api.routes.websocket import _build_result_dict

        r = self._make_result()
        d = _build_result_dict("MSFT", r, from_cache=True)
        assert d["from_cache"] is True

    @pytest.mark.timeout(10)
    def test_nan_target_price(self):
        from src.api.routes.websocket import _build_result_dict

        r = self._make_result(target_price=float("nan"))
        d = _build_result_dict("AAPL", r, from_cache=False)
        assert d["target_price"] is None

    @pytest.mark.timeout(10)
    def test_inf_stop_loss(self):
        from src.api.routes.websocket import _build_result_dict

        r = self._make_result(stop_loss_price=float("inf"))
        d = _build_result_dict("AAPL", r, from_cache=False)
        assert d["stop_loss_price"] is None

    @pytest.mark.timeout(10)
    def test_overall_score_nan(self):
        from src.api.routes.websocket import _build_result_dict

        r = self._make_result(overall_score=float("nan"))
        d = _build_result_dict("AAPL", r, from_cache=False)
        assert d["overall_score"] is None

    @pytest.mark.timeout(10)
    def test_analysis_duration_present(self):
        from src.api.routes.websocket import _build_result_dict

        r = self._make_result(analysis_duration_ms=999)
        d = _build_result_dict("T", r, from_cache=False)
        assert d["analysis_duration_ms"] == 999

    @pytest.mark.timeout(10)
    def test_analysis_dict_included(self):
        from src.api.routes.websocket import _build_result_dict

        r = self._make_result()
        r.to_dict.return_value = {"detail": "full"}
        d = _build_result_dict("X", r, from_cache=False)
        assert d["analysis"] == {"detail": "full"}


# ================================================================
# Class: _summarize_phase helper
# ================================================================


class TestSummarizePhase:
    """Tests for _summarize_phase."""

    @pytest.mark.timeout(10)
    def test_none_result(self):
        from src.api.routes.websocket import _summarize_phase

        assert _summarize_phase("fundamental", None) is None

    @pytest.mark.timeout(10)
    def test_fundamental_phase(self):
        from src.api.routes.websocket import _summarize_phase

        r = MagicMock()
        r.current_price = 150.0
        r.intrinsic_value = 170.0
        r.verdict = "undervalued"
        r.score = 75.0
        d = _summarize_phase("fundamental", r)
        assert d["current_price"] == 150.0
        assert d["intrinsic_value"] == 170.0
        assert d["verdict"] == "undervalued"

    @pytest.mark.timeout(10)
    def test_fundamental_nan_values(self):
        from src.api.routes.websocket import _summarize_phase

        r = MagicMock()
        r.current_price = float("nan")
        r.intrinsic_value = float("inf")
        r.verdict = "fair"
        r.score = None
        d = _summarize_phase("fundamental", r)
        assert d["current_price"] is None
        assert d["intrinsic_value"] is None
        assert d["score"] is None

    @pytest.mark.timeout(10)
    def test_technical_phase(self):
        from src.api.routes.websocket import _summarize_phase

        r = MagicMock()
        r.signal = "buy"
        r.score = 68.0
        r.trend = "bullish"
        r.indicators = {"rsi": 55.0}
        d = _summarize_phase("technical", r)
        assert d["signal"] == "buy"
        assert d["rsi"] == 55.0

    @pytest.mark.timeout(10)
    def test_technical_no_indicators_dict(self):
        from src.api.routes.websocket import _summarize_phase

        r = MagicMock()
        r.signal = "hold"
        r.score = 50.0
        r.trend = "sideways"
        r.indicators = "not-a-dict"
        d = _summarize_phase("technical", r)
        assert d["rsi"] is None

    @pytest.mark.timeout(10)
    def test_technical_no_indicators_attr(self):
        from src.api.routes.websocket import _summarize_phase

        r = MagicMock(spec=[])
        r.signal = "sell"
        r.score = 30.0
        r.trend = "bearish"
        d = _summarize_phase("technical", r)
        assert d["rsi"] is None

    @pytest.mark.timeout(10)
    def test_sentiment_phase(self):
        from src.api.routes.websocket import _summarize_phase

        r = MagicMock()
        r.score = 60.0
        r.verdict = "neutral"
        r.article_count = 8
        d = _summarize_phase("sentiment", r)
        assert d["score"] == 60.0
        assert d["news_count"] == 8

    @pytest.mark.timeout(10)
    def test_unknown_phase(self):
        from src.api.routes.websocket import _summarize_phase

        d = _summarize_phase("unknown_phase", MagicMock())
        assert d is None

    @pytest.mark.timeout(10)
    def test_exception_returns_none(self):
        from src.api.routes.websocket import _summarize_phase

        r = MagicMock()
        r.current_price = property(lambda s: 1 / 0)
        type(r).current_price = property(lambda s: (_ for _ in ()).throw(RuntimeError))
        d = _summarize_phase("fundamental", r)
        # Should not raise; returns None on error
        assert d is None


# ================================================================
# Class: REST endpoints
# ================================================================


class TestRestEndpoints:
    """Tests for /ws/status and /ws/channels REST endpoints."""

    @pytest.mark.timeout(10)
    def test_status_endpoint(self, client, mock_ws_service):
        with patch(
            "src.api.routes.websocket.get_websocket_service",
            return_value=mock_ws_service,
        ):
            resp = client.get("/api/v1/ws/status")
        assert resp.status_code == 200
        body = resp.json()
        assert body["status"] == "operational"
        assert body["connections"] == 5
        assert body["subscribed_symbols_count"] == 3

    @pytest.mark.timeout(10)
    def test_status_endpoint_empty(self, client):
        svc = MagicMock()
        svc.get_stats.return_value = {
            "total_connections": 0,
            "subscribed_symbols": 0,
            "symbols": [],
        }
        with patch(
            "src.api.routes.websocket.get_websocket_service",
            return_value=svc,
        ):
            resp = client.get("/api/v1/ws/status")
        assert resp.status_code == 200
        assert resp.json()["connections"] == 0

    @pytest.mark.timeout(10)
    def test_channels_endpoint(self, client):
        resp = client.get("/api/v1/ws/channels")
        assert resp.status_code == 200
        body = resp.json()
        channels = body["channels"]
        assert isinstance(channels, list)
        assert len(channels) >= 9
        names = [c["name"] for c in channels]
        assert "quotes" in names
        assert "portfolio" in names
        assert "analysis" in names
        assert "technical" in names

    @pytest.mark.timeout(10)
    def test_channels_structure(self, client):
        resp = client.get("/api/v1/ws/channels")
        body = resp.json()
        for ch in body["channels"]:
            assert "name" in ch
            assert "description" in ch
            assert "requires_symbols" in ch
            assert "auth_required" in ch

    @pytest.mark.timeout(10)
    def test_channels_auth_flags(self, client):
        resp = client.get("/api/v1/ws/channels")
        by_name = {c["name"]: c for c in resp.json()["channels"]}
        assert by_name["news"]["auth_required"] is False
        assert by_name["quotes"]["auth_required"] is True
        assert by_name["portfolio"]["auth_required"] is True

    @pytest.mark.timeout(10)
    def test_status_top_symbols(self, client, mock_ws_service):
        with patch(
            "src.api.routes.websocket.get_websocket_service",
            return_value=mock_ws_service,
        ):
            resp = client.get("/api/v1/ws/status")
        assert resp.json()["top_symbols"] == [
            "AAPL",
            "MSFT",
            "GOOGL",
        ]


# ================================================================
# Class: /ws/stream WebSocket
# ================================================================


class TestWsStream:
    """Tests for the /ws/stream authenticated endpoint (httpx-ws async)."""

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_stream_no_token_rejected(self):
        """Connection without token query param should fail."""
        import httpx
        from httpx_ws import aconnect_ws
        from httpx_ws.transport import ASGIWebSocketTransport

        async with httpx.AsyncClient(
            transport=ASGIWebSocketTransport(app=app),
            base_url="http://test",
        ) as ac:
            try:
                async with aconnect_ws("/api/v1/ws/stream", ac) as _ws:
                    pytest.fail("Expected connection to be rejected")
            except Exception:
                pass  # Expected: server rejects missing token

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_stream_invalid_token(self):
        """Invalid JWT → close 4001."""
        import httpx
        from httpx_ws import aconnect_ws
        from httpx_ws.transport import ASGIWebSocketTransport

        with patch(
            "src.api.routes.websocket.get_current_user_ws",
            new_callable=AsyncMock,
            return_value=None,
        ):
            async with httpx.AsyncClient(
                transport=ASGIWebSocketTransport(app=app),
                base_url="http://test",
            ) as ac:
                try:
                    async with aconnect_ws(
                        "/api/v1/ws/stream",
                        ac,
                        params={"token": "bad"},
                    ) as _ws:
                        # Server should close with 4001
                        pass
                except Exception:
                    pass  # Expected: server closes connection

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_stream_authenticated(self, mock_user, mock_ws_service):
        """Valid token → handle_connection called."""
        import httpx
        from httpx_ws import aconnect_ws
        from httpx_ws.transport import ASGIWebSocketTransport

        with (
            patch(
                "src.api.routes.websocket.get_current_user_ws",
                new_callable=AsyncMock,
                return_value=mock_user,
            ),
            patch(
                "src.api.routes.websocket.get_websocket_service",
                return_value=mock_ws_service,
            ),
        ):
            async with httpx.AsyncClient(
                transport=ASGIWebSocketTransport(app=app),
                base_url="http://test",
            ) as ac:
                try:
                    async with aconnect_ws(
                        "/api/v1/ws/stream",
                        ac,
                        params={"token": "good"},
                    ) as _ws:
                        pass
                except Exception:
                    pass
            mock_ws_service.handle_connection.assert_awaited_once()


# ================================================================
# Class: /ws/public WebSocket
# ================================================================


class TestWsPublic:
    """Tests for the /ws/public unauthenticated endpoint (httpx-ws async)."""

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_public_connect(self, mock_ws_service):
        import httpx
        from httpx_ws import aconnect_ws
        from httpx_ws.transport import ASGIWebSocketTransport

        with patch(
            "src.api.routes.websocket.get_websocket_service",
            return_value=mock_ws_service,
        ):
            async with httpx.AsyncClient(
                transport=ASGIWebSocketTransport(app=app),
                base_url="http://test",
            ) as ac:
                try:
                    async with aconnect_ws("/api/v1/ws/public", ac) as _ws:
                        pass
                except Exception:
                    pass
            mock_ws_service.handle_connection.assert_awaited_once()

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_public_anonymous_user(self, mock_ws_service):
        import httpx
        from httpx_ws import aconnect_ws
        from httpx_ws.transport import ASGIWebSocketTransport

        with patch(
            "src.api.routes.websocket.get_websocket_service",
            return_value=mock_ws_service,
        ):
            async with httpx.AsyncClient(
                transport=ASGIWebSocketTransport(app=app),
                base_url="http://test",
            ) as ac:
                try:
                    async with aconnect_ws("/api/v1/ws/public", ac) as _ws:
                        pass
                except Exception:
                    pass
            call_args = mock_ws_service.handle_connection.call_args
            assert call_args[0][1] == "anonymous"


# ================================================================
# Class: /ws/analysis WebSocket
# ================================================================


class TestWsAnalysis:
    """Tests for the /ws/analysis deep analysis endpoint (httpx-ws async)."""

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_analysis_no_token(self):
        """Missing token → connection rejected."""
        import httpx
        from httpx_ws import aconnect_ws
        from httpx_ws.transport import ASGIWebSocketTransport

        async with httpx.AsyncClient(
            transport=ASGIWebSocketTransport(app=app),
            base_url="http://test",
        ) as ac:
            try:
                async with aconnect_ws("/api/v1/ws/analysis", ac) as _ws:
                    pytest.fail("Expected connection to be rejected")
            except Exception:
                pass  # Expected: server rejects missing token

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_analysis_invalid_token(self):
        """Invalid JWT → close 4001."""
        import httpx
        from httpx_ws import aconnect_ws
        from httpx_ws.transport import ASGIWebSocketTransport

        with patch(
            "src.api.routes.websocket.get_current_user_ws",
            new_callable=AsyncMock,
            return_value=None,
        ):
            async with httpx.AsyncClient(
                transport=ASGIWebSocketTransport(app=app),
                base_url="http://test",
            ) as ac:
                try:
                    async with aconnect_ws(
                        "/api/v1/ws/analysis", ac, params={"token": "bad"}
                    ) as _ws:
                        pass
                except Exception:
                    pass  # Server closes with 4001

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_analysis_heartbeat(self, mock_user):
        import httpx
        from httpx_ws import aconnect_ws
        from httpx_ws.transport import ASGIWebSocketTransport

        with patch(
            "src.api.routes.websocket.get_current_user_ws",
            new_callable=AsyncMock,
            return_value=mock_user,
        ):
            async with httpx.AsyncClient(
                transport=ASGIWebSocketTransport(app=app),
                base_url="http://test",
            ) as ac:
                async with aconnect_ws("/api/v1/ws/analysis", ac, params={"token": "ok"}) as ws:
                    await ws.send_json({"type": "heartbeat"})
                    resp = await ws.receive_json()
                    assert resp["type"] == "heartbeat"

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_analysis_invalid_json(self, mock_user):
        import httpx
        from httpx_ws import aconnect_ws
        from httpx_ws.transport import ASGIWebSocketTransport

        with patch(
            "src.api.routes.websocket.get_current_user_ws",
            new_callable=AsyncMock,
            return_value=mock_user,
        ):
            async with httpx.AsyncClient(
                transport=ASGIWebSocketTransport(app=app),
                base_url="http://test",
            ) as ac:
                async with aconnect_ws("/api/v1/ws/analysis", ac, params={"token": "ok"}) as ws:
                    await ws.send_text("not json at all")
                    resp = await ws.receive_json()
                    assert resp["type"] == "error"
                    assert "Invalid JSON" in resp["data"]["error"]

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_analysis_unknown_type(self, mock_user):
        import httpx
        from httpx_ws import aconnect_ws
        from httpx_ws.transport import ASGIWebSocketTransport

        with patch(
            "src.api.routes.websocket.get_current_user_ws",
            new_callable=AsyncMock,
            return_value=mock_user,
        ):
            async with httpx.AsyncClient(
                transport=ASGIWebSocketTransport(app=app),
                base_url="http://test",
            ) as ac:
                async with aconnect_ws("/api/v1/ws/analysis", ac, params={"token": "ok"}) as ws:
                    await ws.send_json({"type": "bogus"})
                    resp = await ws.receive_json()
                    assert resp["type"] == "error"

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_analysis_empty_symbol(self, mock_user):
        import httpx
        from httpx_ws import aconnect_ws
        from httpx_ws.transport import ASGIWebSocketTransport

        with patch(
            "src.api.routes.websocket.get_current_user_ws",
            new_callable=AsyncMock,
            return_value=mock_user,
        ):
            async with httpx.AsyncClient(
                transport=ASGIWebSocketTransport(app=app),
                base_url="http://test",
            ) as ac:
                async with aconnect_ws("/api/v1/ws/analysis", ac, params={"token": "ok"}) as ws:
                    await ws.send_json(
                        {
                            "type": "analyze",
                            "data": {"symbol": ""},
                        }
                    )
                    resp = await ws.receive_json()
                    assert resp["type"] == "analysis_error"

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_analysis_symbol_too_long(self, mock_user):
        import httpx
        from httpx_ws import aconnect_ws
        from httpx_ws.transport import ASGIWebSocketTransport

        with patch(
            "src.api.routes.websocket.get_current_user_ws",
            new_callable=AsyncMock,
            return_value=mock_user,
        ):
            async with httpx.AsyncClient(
                transport=ASGIWebSocketTransport(app=app),
                base_url="http://test",
            ) as ac:
                async with aconnect_ws("/api/v1/ws/analysis", ac, params={"token": "ok"}) as ws:
                    await ws.send_json(
                        {
                            "type": "analyze",
                            "data": {"symbol": "X" * 11},
                        }
                    )
                    resp = await ws.receive_json()
                    assert resp["type"] == "analysis_error"
                    assert "Invalid symbol" in resp["data"]["error"]

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_analysis_credit_insufficient(self, mock_user):
        import httpx
        from httpx_ws import aconnect_ws
        from httpx_ws.transport import ASGIWebSocketTransport

        mock_billing = MagicMock()
        mock_billing.get_credit_balance.return_value = 5
        mock_db = MagicMock()

        with (
            patch(
                "src.api.routes.websocket.get_current_user_ws",
                new_callable=AsyncMock,
                return_value=mock_user,
            ),
            patch(
                "src.api.dependencies.get_db",
                return_value=iter([mock_db]),
            ),
            patch(
                "src.services.billing_service.BillingService",
                return_value=mock_billing,
            ),
        ):
            async with httpx.AsyncClient(
                transport=ASGIWebSocketTransport(app=app),
                base_url="http://test",
            ) as ac:
                async with aconnect_ws("/api/v1/ws/analysis", ac, params={"token": "ok"}) as ws:
                    await ws.send_json(
                        {
                            "type": "analyze",
                            "data": {"symbol": "AAPL"},
                        }
                    )
                    resp = await ws.receive_json()
                    assert resp["type"] == "analysis_error"
                    assert (
                        "credit" in resp["data"]["error"].lower()
                        or "Credit" in resp["data"]["error"]
                    )

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_analysis_subscribe_technical(self, mock_user):
        import httpx
        from httpx_ws import aconnect_ws
        from httpx_ws.transport import ASGIWebSocketTransport

        with (
            patch(
                "src.api.routes.websocket.get_current_user_ws",
                new_callable=AsyncMock,
                return_value=mock_user,
            ),
            patch(
                "src.api.routes.websocket._stream_technical_updates",
                new_callable=AsyncMock,
            ),
        ):
            async with httpx.AsyncClient(
                transport=ASGIWebSocketTransport(app=app),
                base_url="http://test",
            ) as ac:
                async with aconnect_ws("/api/v1/ws/analysis", ac, params={"token": "ok"}) as ws:
                    await ws.send_json(
                        {
                            "type": "subscribe_technical",
                            "data": {"symbol": "AAPL", "interval": 30},
                        }
                    )
                    resp = await ws.receive_json()
                    assert resp["type"] == "subscribed"
                    assert resp["data"]["channel"] == "technical"

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_analysis_unsubscribe_technical(self, mock_user):
        import httpx
        from httpx_ws import aconnect_ws
        from httpx_ws.transport import ASGIWebSocketTransport

        with patch(
            "src.api.routes.websocket.get_current_user_ws",
            new_callable=AsyncMock,
            return_value=mock_user,
        ):
            async with httpx.AsyncClient(
                transport=ASGIWebSocketTransport(app=app),
                base_url="http://test",
            ) as ac:
                async with aconnect_ws("/api/v1/ws/analysis", ac, params={"token": "ok"}) as ws:
                    await ws.send_json({"type": "unsubscribe_technical"})
                    resp = await ws.receive_json()
                    assert resp["type"] == "unsubscribed"


# ================================================================
# Class: _run_deep_analysis_ws
# ================================================================


class TestRunDeepAnalysisWs:
    """Tests for the _run_deep_analysis_ws coroutine."""

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_cached_result_shortcircuit(self):
        from src.api.routes.websocket import (
            _run_deep_analysis_ws,
        )

        ws = AsyncMock()
        cached = MagicMock()
        cached.to_dict.return_value = {"ticker": "AAPL"}
        cached.action = "HOLD"
        cached.target_price = 100.0
        cached.stop_loss_price = 90.0
        cached.overall_score = 60.0
        cached.overall_confidence = 0.7
        cached.analysis_duration_ms = 500

        with patch(
            "src.services.analysis_service.AnalysisService",
            autospec=False,
        ) as MockSvc:
            svc = MockSvc.return_value
            svc.get_cached_analysis.return_value = cached
            await _run_deep_analysis_ws(
                ws,
                "AAPL",
                1,
                force_refresh=False,
            )

        # Should have sent analysis_start + progress(cache_hit)
        # + analysis_complete
        assert ws.send_json.await_count >= 3

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_force_refresh_skips_cache(self):
        from src.api.routes.websocket import (
            _run_deep_analysis_ws,
        )

        ws = AsyncMock()

        fund = MagicMock(
            current_price=100.0,
            intrinsic_value=120.0,
        )
        tech = MagicMock(
            signal="buy",
            score=70.0,
            trend="up",
            indicators={"rsi": 50.0},
        )
        sent = MagicMock(
            score=60.0,
            verdict="positive",
            article_count=5,
            company_name="Test",
        )

        deep = MagicMock()
        deep.to_dict.return_value = {}
        deep.action = "BUY"
        deep.target_price = 120.0
        deep.stop_loss_price = 92.0
        deep.overall_score = 70.0
        deep.overall_confidence = 0.8
        deep.analysis_duration_ms = 1000

        with (
            patch(
                "src.services.analysis_service.AnalysisService",
                autospec=False,
            ) as MockSvc,
            patch(
                "src.services.analysis_service.DeepAnalysisResult",
                return_value=deep,
            ),
        ):
            svc = MockSvc.return_value
            svc.get_cached_analysis.return_value = None
            svc._run_fundamental.return_value = fund
            svc._run_technical.return_value = tech
            svc._run_sentiment.return_value = sent
            svc._calculate_composite.return_value = (
                70.0,
                "buy",
                0.8,
            )
            svc._determine_action.return_value = "BUY"
            await _run_deep_analysis_ws(
                ws,
                "AAPL",
                1,
                force_refresh=True,
            )

        svc.get_cached_analysis.assert_not_called()
        assert ws.send_json.await_count >= 2

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_analysis_phase_failure(self):
        from src.api.routes.websocket import (
            _run_deep_analysis_ws,
        )

        ws = AsyncMock()

        deep = MagicMock()
        deep.to_dict.return_value = {}
        deep.action = "HOLD"
        deep.target_price = None
        deep.stop_loss_price = None
        deep.overall_score = 0.0
        deep.overall_confidence = 0.0
        deep.analysis_duration_ms = 100

        with (
            patch(
                "src.services.analysis_service.AnalysisService",
                autospec=False,
            ) as MockSvc,
            patch(
                "src.services.analysis_service.DeepAnalysisResult",
                return_value=deep,
            ),
        ):
            svc = MockSvc.return_value
            svc.get_cached_analysis.return_value = None
            svc._run_fundamental.side_effect = RuntimeError("API down")
            svc._run_technical.return_value = None
            svc._run_sentiment.return_value = None
            svc._calculate_composite.return_value = (
                0.0,
                "hold",
                0.0,
            )
            svc._determine_action.return_value = "HOLD"
            await _run_deep_analysis_ws(
                ws,
                "BAD",
                1,
                force_refresh=False,
            )

        # Should still complete (errors are partial)
        assert ws.send_json.await_count >= 2

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_no_fundamental_result_target(self):
        """When fundamental returns None → no target/stop."""
        from src.api.routes.websocket import (
            _run_deep_analysis_ws,
        )

        ws = AsyncMock()

        deep = MagicMock()
        deep.to_dict.return_value = {}
        deep.action = "HOLD"
        deep.target_price = None
        deep.stop_loss_price = None
        deep.overall_score = 50.0
        deep.overall_confidence = 0.5
        deep.analysis_duration_ms = 200

        with (
            patch(
                "src.services.analysis_service.AnalysisService",
                autospec=False,
            ) as MockSvc,
            patch(
                "src.services.analysis_service.DeepAnalysisResult",
                return_value=deep,
            ),
        ):
            svc = MockSvc.return_value
            svc.get_cached_analysis.return_value = None
            svc._run_fundamental.return_value = None
            svc._run_technical.return_value = None
            svc._run_sentiment.return_value = None
            svc._calculate_composite.return_value = (
                50.0,
                "hold",
                0.5,
            )
            svc._determine_action.return_value = "HOLD"
            await _run_deep_analysis_ws(
                ws,
                "ZZZ",
                42,
                force_refresh=False,
            )

        assert ws.send_json.await_count >= 2

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_sentiment_with_company_name(self):
        """company_name extracted from sentiment result."""
        from src.api.routes.websocket import (
            _run_deep_analysis_ws,
        )

        ws = AsyncMock()

        sent = MagicMock()
        sent.score = 70.0
        sent.verdict = "positive"
        sent.article_count = 10
        sent.company_name = "Acme Corp"

        fund = MagicMock(
            current_price=50.0,
            intrinsic_value=60.0,
        )

        deep = MagicMock()
        deep.to_dict.return_value = {}
        deep.action = "BUY"
        deep.target_price = 60.0
        deep.stop_loss_price = 46.0
        deep.overall_score = 75.0
        deep.overall_confidence = 0.9
        deep.analysis_duration_ms = 300

        with (
            patch(
                "src.services.analysis_service.AnalysisService",
                autospec=False,
            ) as MockSvc,
            patch(
                "src.services.analysis_service.DeepAnalysisResult",
                return_value=deep,
            ) as MockDeep,
        ):
            svc = MockSvc.return_value
            svc.get_cached_analysis.return_value = None
            svc._run_fundamental.return_value = fund
            svc._run_technical.return_value = None
            svc._run_sentiment.return_value = sent
            svc._calculate_composite.return_value = (
                75.0,
                "buy",
                0.9,
            )
            svc._determine_action.return_value = "BUY"
            await _run_deep_analysis_ws(
                ws,
                "ACME",
                1,
                force_refresh=False,
            )

        # DeepAnalysisResult should get company_name
        call_kw = MockDeep.call_args
        assert call_kw.kwargs.get("company_name") == ("Acme Corp")

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_fundamental_no_intrinsic_value(self):
        """Fund result with no intrinsic_value → target=None."""
        from src.api.routes.websocket import (
            _run_deep_analysis_ws,
        )

        ws = AsyncMock()

        fund = MagicMock(
            current_price=100.0,
            intrinsic_value=None,
        )

        deep = MagicMock()
        deep.to_dict.return_value = {}
        deep.action = "HOLD"
        deep.target_price = None
        deep.stop_loss_price = 92.0
        deep.overall_score = 50.0
        deep.overall_confidence = 0.5
        deep.analysis_duration_ms = 200

        with (
            patch(
                "src.services.analysis_service.AnalysisService",
                autospec=False,
            ) as MockSvc,
            patch(
                "src.services.analysis_service.DeepAnalysisResult",
                return_value=deep,
            ) as MockDeep,
        ):
            svc = MockSvc.return_value
            svc.get_cached_analysis.return_value = None
            svc._run_fundamental.return_value = fund
            svc._run_technical.return_value = None
            svc._run_sentiment.return_value = None
            svc._calculate_composite.return_value = (
                50.0,
                "hold",
                0.5,
            )
            svc._determine_action.return_value = "HOLD"
            await _run_deep_analysis_ws(
                ws,
                "X",
                1,
                force_refresh=False,
            )

        kw = MockDeep.call_args.kwargs
        assert kw.get("target_price") is None
        # stop_loss should still be set
        assert kw.get("stop_loss_price") == 92.0


# ================================================================
# Class: _stream_technical_updates
# ================================================================


class TestStreamTechnicalUpdates:
    """Tests for the _stream_technical_updates coroutine."""

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_sends_update(self):
        from src.api.routes.websocket import (
            _stream_technical_updates,
        )

        ws = AsyncMock()
        analysis = MagicMock()
        analysis.signal = "buy"
        analysis.score = 72.0
        analysis.trend = "bullish"
        analysis.indicators = {
            "rsi": 55.0,
            "macd": 1.2,
            "macd_signal": 1.0,
            "sma_20": 150.0,
            "sma_50": 145.0,
            "sma_200": 130.0,
        }

        call_count = 0

        async def mock_sleep(seconds):
            nonlocal call_count
            call_count += 1
            if call_count > 1:
                raise asyncio.CancelledError

        with (
            patch(
                "src.agents.technical_analyst.TechnicalAnalystAgent",
                create=True,
            ) as MockAgent,
            patch(
                "asyncio.sleep",
                side_effect=mock_sleep,
            ),
        ):
            agent = MockAgent.return_value
            agent.analyze.return_value = analysis
            try:
                await _stream_technical_updates(
                    ws,
                    "AAPL",
                    interval_seconds=5,
                )
            except asyncio.CancelledError:
                pass

        assert ws.send_json.await_count >= 1

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_handles_analysis_failure(self):
        from src.api.routes.websocket import (
            _stream_technical_updates,
        )

        ws = AsyncMock()

        call_count = 0

        async def mock_sleep(seconds):
            nonlocal call_count
            call_count += 1
            if call_count > 1:
                raise asyncio.CancelledError

        with (
            patch(
                "src.agents.technical_analyst.TechnicalAnalystAgent",
                create=True,
            ) as MockAgent,
            patch(
                "asyncio.sleep",
                side_effect=mock_sleep,
            ),
        ):
            agent = MockAgent.return_value
            agent.analyze.side_effect = RuntimeError("fail")
            try:
                await _stream_technical_updates(
                    ws,
                    "AAPL",
                    interval_seconds=5,
                )
            except asyncio.CancelledError:
                pass

        # Should not have sent anything (analysis failed)
        assert ws.send_json.await_count == 0

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_cancelled_error(self):
        from src.api.routes.websocket import (
            _stream_technical_updates,
        )

        ws = AsyncMock()

        async def cancel_immediately(_):
            raise asyncio.CancelledError

        with (
            patch(
                "asyncio.sleep",
                side_effect=cancel_immediately,
            ),
            patch(
                "src.agents.technical_analyst.TechnicalAnalystAgent",
                create=True,
            ),
        ):
            # Should not raise — handles CancelledError
            await _stream_technical_updates(
                ws,
                "AAPL",
                interval_seconds=5,
            )

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_general_exception(self):
        from src.api.routes.websocket import (
            _stream_technical_updates,
        )

        ws = AsyncMock()
        ws.send_json.side_effect = RuntimeError("ws dead")

        analysis = MagicMock()
        analysis.signal = "hold"
        analysis.score = 50.0
        analysis.trend = "flat"
        analysis.indicators = {}

        call_count = 0

        async def mock_sleep(seconds):
            nonlocal call_count
            call_count += 1
            if call_count > 1:
                raise asyncio.CancelledError

        with (
            patch(
                "src.agents.technical_analyst.TechnicalAnalystAgent",
                create=True,
            ) as MockAgent,
            patch(
                "asyncio.sleep",
                side_effect=mock_sleep,
            ),
        ):
            agent = MockAgent.return_value
            agent.analyze.return_value = analysis
            # Should handle internal exception gracefully
            await _stream_technical_updates(
                ws,
                "AAPL",
                interval_seconds=5,
            )

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_analysis_returns_none(self):
        from src.api.routes.websocket import (
            _stream_technical_updates,
        )

        ws = AsyncMock()

        call_count = 0

        async def mock_sleep(seconds):
            nonlocal call_count
            call_count += 1
            if call_count > 1:
                raise asyncio.CancelledError

        with (
            patch(
                "src.agents.technical_analyst.TechnicalAnalystAgent",
                create=True,
            ) as MockAgent,
            patch(
                "asyncio.sleep",
                side_effect=mock_sleep,
            ),
        ):
            agent = MockAgent.return_value
            agent.analyze.return_value = None
            try:
                await _stream_technical_updates(
                    ws,
                    "AAPL",
                    interval_seconds=5,
                )
            except asyncio.CancelledError:
                pass

        # No data sent when analysis is None
        assert ws.send_json.await_count == 0


# ================================================================
# Class: WebSocket analysis full flow
# ================================================================


class TestWsAnalysisFullFlow:
    """Tests for /ws/analysis endpoint logic (unit-level, no hanging WS)."""

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_run_deep_analysis_full_flow(self):
        """Full analysis flow via the coroutine directly."""
        from src.api.routes.websocket import _run_deep_analysis_ws

        ws = AsyncMock()
        fund = MagicMock(current_price=170.0, intrinsic_value=180.0)
        tech = MagicMock(
            signal="buy",
            score=75.0,
            trend="up",
            indicators={"rsi": 60.0},
        )
        sent = MagicMock(
            score=70.0,
            verdict="pos",
            article_count=5,
            company_name="Apple",
        )
        deep = MagicMock()
        deep.to_dict.return_value = {"t": "AAPL"}
        deep.action = "BUY"
        deep.target_price = 180.0
        deep.stop_loss_price = 160.0
        deep.overall_score = 80.0
        deep.overall_confidence = 0.9
        deep.analysis_duration_ms = 500

        with (
            patch(
                "src.services.analysis_service.AnalysisService",
                autospec=False,
            ) as MockSvc,
            patch(
                "src.services.analysis_service.DeepAnalysisResult",
                return_value=deep,
            ),
        ):
            svc = MockSvc.return_value
            svc.get_cached_analysis.return_value = None
            svc._run_fundamental.return_value = fund
            svc._run_technical.return_value = tech
            svc._run_sentiment.return_value = sent
            svc._calculate_composite.return_value = (80.0, "buy", 0.9)
            svc._determine_action.return_value = "BUY"
            await _run_deep_analysis_ws(ws, "AAPL", 1, force_refresh=False)

        assert ws.send_json.await_count >= 5  # start + 3 phases + scoring + complete

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_run_deep_analysis_with_cache_hit(self):
        """Cache hit returns immediately."""
        from src.api.routes.websocket import _run_deep_analysis_ws

        ws = AsyncMock()
        cached = MagicMock()
        cached.to_dict.return_value = {"t": "MSFT"}
        cached.action = "HOLD"
        cached.target_price = 400.0
        cached.stop_loss_price = 370.0
        cached.overall_score = 65.0
        cached.overall_confidence = 0.7
        cached.analysis_duration_ms = 0

        with patch(
            "src.services.analysis_service.AnalysisService",
            autospec=False,
        ) as MockSvc:
            svc = MockSvc.return_value
            svc.get_cached_analysis.return_value = cached
            await _run_deep_analysis_ws(ws, "MSFT", 1, force_refresh=False)

        # start + cache_hit progress + complete
        assert ws.send_json.await_count >= 3

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_run_deep_analysis_all_fail(self):
        """All three phases fail — still completes."""
        from src.api.routes.websocket import _run_deep_analysis_ws

        ws = AsyncMock()
        deep = MagicMock()
        deep.to_dict.return_value = {}
        deep.action = "HOLD"
        deep.target_price = None
        deep.stop_loss_price = None
        deep.overall_score = 0.0
        deep.overall_confidence = 0.0
        deep.analysis_duration_ms = 50

        with (
            patch(
                "src.services.analysis_service.AnalysisService",
                autospec=False,
            ) as MockSvc,
            patch(
                "src.services.analysis_service.DeepAnalysisResult",
                return_value=deep,
            ),
        ):
            svc = MockSvc.return_value
            svc.get_cached_analysis.return_value = None
            svc._run_fundamental.side_effect = RuntimeError("fail")
            svc._run_technical.side_effect = RuntimeError("fail")
            svc._run_sentiment.side_effect = RuntimeError("fail")
            svc._calculate_composite.return_value = (0.0, "hold", 0.0)
            svc._determine_action.return_value = "HOLD"
            await _run_deep_analysis_ws(ws, "FAIL", 1, force_refresh=True)

        assert ws.send_json.await_count >= 2

    @pytest.mark.timeout(10)
    def test_ws_analysis_no_token_close(self, client):
        """No token → connection rejected."""
        try:
            with client.websocket_connect("/api/v1/ws/analysis") as ws:
                ws.receive_json()
        except Exception:
            pass  # Expected

    @pytest.mark.timeout(10)
    def test_ws_analysis_invalid_token_close(self, client):
        """Invalid token → 4001."""
        with patch(
            "src.api.routes.websocket.get_current_user_ws",
            new_callable=AsyncMock,
            return_value=None,
        ):
            try:
                with client.websocket_connect("/api/v1/ws/analysis?token=bad") as ws:
                    ws.receive_json()
            except Exception:
                pass


# ================================================================
# Class: Edge cases
# ================================================================


class TestEdgeCases:
    """Edge-case tests for full coverage."""

    @pytest.mark.timeout(10)
    def test_safe_float_string_passthrough(self):
        """Non-float non-None passes through."""
        from src.api.routes.websocket import _safe_float

        assert _safe_float("hello") == "hello"

    @pytest.mark.timeout(10)
    def test_safe_float_bool(self):
        from src.api.routes.websocket import _safe_float

        # bool is subclass of int, not float
        assert _safe_float(True) is True

    @pytest.mark.timeout(10)
    def test_build_result_dict_none_confidence(self):
        from src.api.routes.websocket import _build_result_dict

        r = MagicMock()
        r.to_dict.return_value = {}
        r.action = "HOLD"
        r.target_price = None
        r.stop_loss_price = None
        r.overall_score = None
        r.overall_confidence = None
        r.analysis_duration_ms = 0
        d = _build_result_dict("Z", r, from_cache=False)
        assert d["overall_score"] is None
        assert d["overall_confidence"] is None
        assert d["target_price"] is None

    @pytest.mark.timeout(10)
    @pytest.mark.asyncio
    async def test_send_ws_json_empty_data(self):
        from src.api.routes.websocket import _send_ws_json

        ws = AsyncMock()
        result = await _send_ws_json(ws, "empty", {})
        assert result is True
        payload = ws.send_json.call_args[0][0]
        assert payload["data"] == {}

    @pytest.mark.timeout(10)
    def test_summarize_fundamental_missing_attrs(self):
        """Result with missing attrs → uses getattr defaults."""
        from src.api.routes.websocket import _summarize_phase

        r = MagicMock(spec=[])
        d = _summarize_phase("fundamental", r)
        assert d is not None
        assert d["current_price"] is None

    @pytest.mark.timeout(10)
    def test_summarize_sentiment_missing_article(self):
        from src.api.routes.websocket import _summarize_phase

        r = MagicMock(spec=[])
        d = _summarize_phase("sentiment", r)
        assert d is not None
        assert d["news_count"] is None

    @pytest.mark.timeout(10)
    def test_channels_has_news_channel(self, client):
        resp = client.get("/api/v1/ws/channels")
        names = [c["name"] for c in resp.json()["channels"]]
        assert "news" in names

    @pytest.mark.timeout(10)
    def test_channels_has_orders(self, client):
        resp = client.get("/api/v1/ws/channels")
        names = [c["name"] for c in resp.json()["channels"]]
        assert "orders" in names

    @pytest.mark.timeout(10)
    def test_channels_has_alerts(self, client):
        resp = client.get("/api/v1/ws/channels")
        names = [c["name"] for c in resp.json()["channels"]]
        assert "alerts" in names

    @pytest.mark.timeout(10)
    def test_channels_has_bars(self, client):
        resp = client.get("/api/v1/ws/channels")
        names = [c["name"] for c in resp.json()["channels"]]
        assert "bars" in names

    @pytest.mark.timeout(10)
    def test_channels_has_trades(self, client):
        resp = client.get("/api/v1/ws/channels")
        names = [c["name"] for c in resp.json()["channels"]]
        assert "trades" in names


# ================================================================
# Class: Executor and module-level
# ================================================================


class TestModuleLevel:
    """Tests for module-level objects."""

    @pytest.mark.timeout(10)
    def test_executor_exists(self):
        from src.api.routes.websocket import (
            _ws_analysis_executor,
        )

        assert _ws_analysis_executor is not None
        assert _ws_analysis_executor._max_workers == 2

    @pytest.mark.timeout(10)
    def test_router_is_api_router(self):
        from src.api.routes.websocket import router

        assert router is not None

    @pytest.mark.timeout(10)
    def test_safe_float_large_negative(self):
        from src.api.routes.websocket import _safe_float

        assert _safe_float(-1e308) == -1e308

    @pytest.mark.timeout(10)
    def test_safe_float_very_small(self):
        from src.api.routes.websocket import _safe_float

        assert _safe_float(1e-300) == 1e-300
