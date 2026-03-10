"""Tests for src/services/websocket_service – enums, WebSocketMessage."""

from __future__ import annotations

import json

from src.services.websocket_service import (
    AlertPriority,
    Channel,
    MessageType,
    WebSocketMessage,
)

# ── MessageType enum ─────────────────────────────────────────


class TestMessageType:
    def test_connection_types(self):
        assert MessageType.CONNECT == "connect"
        assert MessageType.DISCONNECT == "disconnect"
        assert MessageType.HEARTBEAT == "heartbeat"
        assert MessageType.ERROR == "error"

    def test_subscription_types(self):
        assert MessageType.SUBSCRIBE == "subscribe"
        assert MessageType.UNSUBSCRIBE == "unsubscribe"
        assert MessageType.SUBSCRIBED == "subscribed"

    def test_market_data_types(self):
        assert MessageType.QUOTE == "quote"
        assert MessageType.TRADE == "trade"
        assert MessageType.BAR == "bar"

    def test_portfolio_types(self):
        assert MessageType.PORTFOLIO_UPDATE == "portfolio_update"
        assert MessageType.POSITION_UPDATE == "position_update"
        assert MessageType.ORDER_UPDATE == "order_update"

    def test_alert_types(self):
        assert MessageType.ALERT == "alert"
        assert MessageType.NOTIFICATION == "notification"
        assert MessageType.NEWS == "news"

    def test_analysis_types(self):
        assert MessageType.ANALYSIS_START == "analysis_start"
        assert MessageType.ANALYSIS_PROGRESS == "analysis_progress"
        assert MessageType.ANALYSIS_RESULT == "analysis_result"
        assert MessageType.ANALYSIS_ERROR == "analysis_error"
        assert MessageType.ANALYSIS_COMPLETE == "analysis_complete"
        assert MessageType.TECHNICAL_UPDATE == "technical_update"

    def test_count(self):
        assert len(MessageType) >= 21


# ── Channel enum ─────────────────────────────────────────────


class TestChannel:
    def test_values(self):
        assert Channel.QUOTES == "quotes"
        assert Channel.TRADES == "trades"
        assert Channel.BARS == "bars"
        assert Channel.PORTFOLIO == "portfolio"
        assert Channel.ORDERS == "orders"
        assert Channel.ALERTS == "alerts"
        assert Channel.NEWS == "news"
        assert Channel.ANALYSIS == "analysis"
        assert Channel.TECHNICAL == "technical"

    def test_count(self):
        assert len(Channel) == 9


# ── AlertPriority enum ──────────────────────────────────────


class TestAlertPriority:
    def test_values(self):
        assert AlertPriority.LOW == "low"
        assert AlertPriority.MEDIUM == "medium"
        assert AlertPriority.HIGH == "high"
        assert AlertPriority.CRITICAL == "critical"

    def test_count(self):
        assert len(AlertPriority) == 4


# ── WebSocketMessage ─────────────────────────────────────────


class TestWebSocketMessage:
    def test_minimal(self):
        msg = WebSocketMessage(type=MessageType.HEARTBEAT)
        assert msg.type == MessageType.HEARTBEAT
        assert msg.channel is None
        assert msg.data is None
        assert msg.timestamp is not None
        assert msg.message_id is not None

    def test_with_data(self):
        msg = WebSocketMessage(
            type=MessageType.QUOTE,
            channel="quotes",
            data={"symbol": "AAPL", "price": 180.0},
        )
        assert msg.data["symbol"] == "AAPL"
        assert msg.channel == "quotes"

    def test_to_json(self):
        msg = WebSocketMessage(
            type=MessageType.ALERT,
            channel="alerts",
            data={"message": "Price above threshold"},
        )
        j = msg.to_json()
        parsed = json.loads(j)
        assert parsed["type"] == "alert"
        assert parsed["channel"] == "alerts"
        assert "timestamp" in parsed
        assert "message_id" in parsed

    def test_unique_message_ids(self):
        msg1 = WebSocketMessage(type=MessageType.HEARTBEAT)
        msg2 = WebSocketMessage(type=MessageType.HEARTBEAT)
        assert msg1.message_id != msg2.message_id

    def test_to_json_none_data(self):
        msg = WebSocketMessage(type=MessageType.DISCONNECT)
        j = msg.to_json()
        parsed = json.loads(j)
        assert parsed["data"] is None
        assert parsed["channel"] is None
