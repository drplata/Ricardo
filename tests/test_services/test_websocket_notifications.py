"""
Tests for WebSocket and Notifications Services

Tests cover:
- WebSocket connection management
- Message broadcasting
- Subscription handling
- Notifications and alerts
- Watchlist management
"""

from unittest.mock import AsyncMock

import pytest

from src.services.notifications_service import (
    AlertStatus,
    AlertType,
    NotificationsService,
)
from src.services.websocket_service import (
    AlertPriority,
    Channel,
    ConnectionManager,
    MessageType,
    QuoteData,
    TradeData,
    WebSocketMessage,
    WebSocketService,
    get_websocket_service,
)

# =============================================================================
# WEBSOCKET MESSAGE TESTS
# =============================================================================


class TestWebSocketMessage:
    """Test WebSocket message serialization."""

    def test_message_to_json(self):
        """Test message serialization to JSON."""
        msg = WebSocketMessage(
            type=MessageType.QUOTE, channel="quotes", data={"symbol": "AAPL", "price": 150.0}
        )

        json_str = msg.to_json()
        assert '"type": "quote"' in json_str
        assert '"channel": "quotes"' in json_str
        assert '"symbol": "AAPL"' in json_str

    def test_message_from_json(self):
        """Test message deserialization from JSON."""
        json_str = '{"type": "subscribe", "channel": "quotes", "data": {"symbols": ["AAPL"]}}'

        msg = WebSocketMessage.from_json(json_str)

        assert msg.type == MessageType.SUBSCRIBE
        assert msg.channel == "quotes"
        assert msg.data["symbols"] == ["AAPL"]

    def test_message_has_timestamp(self):
        """Test that messages have timestamps."""
        msg = WebSocketMessage(type=MessageType.HEARTBEAT)

        assert msg.timestamp is not None
        assert msg.message_id is not None


class TestQuoteData:
    """Test market data models."""

    def test_quote_to_dict(self):
        """Test quote serialization."""
        quote = QuoteData(
            symbol="AAPL",
            bid=149.50,
            ask=150.00,
            bid_size=100,
            ask_size=200,
            last=149.75,
            volume=1000000,
            timestamp="2026-02-02T10:00:00Z",
        )

        d = quote.to_dict()
        assert d["symbol"] == "AAPL"
        assert d["bid"] == 149.50
        assert d["ask"] == 150.00

    def test_trade_to_dict(self):
        """Test trade serialization."""
        trade = TradeData(
            symbol="AAPL",
            price=150.00,
            size=100,
            exchange="NASDAQ",
            timestamp="2026-02-02T10:00:00Z",
        )

        d = trade.to_dict()
        assert d["symbol"] == "AAPL"
        assert d["price"] == 150.00


# =============================================================================
# CONNECTION MANAGER TESTS
# =============================================================================


class TestConnectionManager:
    """Test WebSocket connection management."""

    @pytest.fixture
    def manager(self):
        """Create a fresh connection manager."""
        return ConnectionManager()

    @pytest.fixture
    def mock_websocket(self):
        """Create a mock WebSocket."""
        ws = AsyncMock()
        ws.accept = AsyncMock()
        ws.send_text = AsyncMock()
        ws.close = AsyncMock()
        return ws

    @pytest.mark.asyncio
    async def test_connect_accepts_websocket(self, manager, mock_websocket):
        """Test that connect accepts the WebSocket."""
        conn_info = await manager.connect(mock_websocket, "user123")

        mock_websocket.accept.assert_called_once()
        assert conn_info.user_id == "user123"
        assert conn_info.connection_id is not None

    @pytest.mark.asyncio
    async def test_connect_sends_confirmation(self, manager, mock_websocket):
        """Test that connect sends confirmation message."""
        await manager.connect(mock_websocket, "user123")

        mock_websocket.send_text.assert_called_once()
        call_arg = mock_websocket.send_text.call_args[0][0]
        assert '"type": "connect"' in call_arg

    @pytest.mark.asyncio
    async def test_disconnect_removes_connection(self, manager, mock_websocket):
        """Test that disconnect removes the connection."""
        conn_info = await manager.connect(mock_websocket, "user123")

        assert manager.get_connection_count() == 1

        await manager.disconnect(conn_info.connection_id)

        assert manager.get_connection_count() == 0

    @pytest.mark.asyncio
    async def test_subscribe_to_channel(self, manager, mock_websocket):
        """Test subscribing to a channel."""
        conn_info = await manager.connect(mock_websocket, "user123")

        result = await manager.subscribe(
            conn_info.connection_id, Channel.QUOTES, symbols=["AAPL", "GOOGL"]
        )

        assert result is True
        assert manager.get_symbol_subscriber_count("AAPL") == 1
        assert manager.get_symbol_subscriber_count("GOOGL") == 1

    @pytest.mark.asyncio
    async def test_unsubscribe_from_symbols(self, manager, mock_websocket):
        """Test unsubscribing from symbols."""
        conn_info = await manager.connect(mock_websocket, "user123")
        await manager.subscribe(conn_info.connection_id, Channel.QUOTES, ["AAPL"])

        result = await manager.unsubscribe(
            conn_info.connection_id, Channel.QUOTES, symbols=["AAPL"]
        )

        assert result is True
        assert manager.get_symbol_subscriber_count("AAPL") == 0

    @pytest.mark.asyncio
    async def test_broadcast_to_symbol(self, manager, mock_websocket):
        """Test broadcasting to symbol subscribers."""
        conn_info = await manager.connect(mock_websocket, "user123")
        await manager.subscribe(conn_info.connection_id, Channel.QUOTES, ["AAPL"])

        # Reset mock to clear connect message
        mock_websocket.send_text.reset_mock()

        msg = WebSocketMessage(type=MessageType.QUOTE, data={"symbol": "AAPL", "price": 150.0})

        sent = await manager.broadcast_to_symbol("AAPL", msg)

        assert sent == 1
        mock_websocket.send_text.assert_called_once()

    @pytest.mark.asyncio
    async def test_broadcast_to_user(self, manager, mock_websocket):
        """Test broadcasting to a specific user."""
        await manager.connect(mock_websocket, "user123")
        mock_websocket.send_text.reset_mock()

        msg = WebSocketMessage(type=MessageType.NOTIFICATION, data={"title": "Test"})

        sent = await manager.broadcast_to_user("user123", msg)

        assert sent == 1

    @pytest.mark.asyncio
    async def test_multiple_connections_per_user(self, manager):
        """Test handling multiple connections for same user."""
        ws1 = AsyncMock()
        ws1.accept = AsyncMock()
        ws1.send_text = AsyncMock()

        ws2 = AsyncMock()
        ws2.accept = AsyncMock()
        ws2.send_text = AsyncMock()

        await manager.connect(ws1, "user123")
        await manager.connect(ws2, "user123")

        assert manager.get_user_connection_count("user123") == 2

    def test_get_subscribed_symbols(self, manager):
        """Test getting list of subscribed symbols."""
        # Initially empty
        assert manager.get_subscribed_symbols() == []


# =============================================================================
# WEBSOCKET SERVICE TESTS
# =============================================================================


class TestWebSocketService:
    """Test WebSocket service functionality."""

    @pytest.fixture
    def service(self):
        """Create a fresh WebSocket service."""
        return WebSocketService()

    @pytest.mark.asyncio
    async def test_publish_quote(self, service):
        """Test publishing a quote."""
        quote = QuoteData(
            symbol="AAPL",
            bid=149.50,
            ask=150.00,
            bid_size=100,
            ask_size=200,
            last=149.75,
            volume=1000000,
            timestamp="2026-02-02T10:00:00Z",
        )

        # No subscribers, should return 0
        sent = await service.publish_quote(quote)
        assert sent == 0

    @pytest.mark.asyncio
    async def test_notify_portfolio_update(self, service):
        """Test portfolio update notification."""
        sent = await service.notify_portfolio_update(
            user_id="user123",
            portfolio_id="portfolio456",
            total_value=100000.0,
            day_change=500.0,
            day_change_pct=0.5,
        )

        # No connected users
        assert sent == 0

    def test_get_stats(self, service):
        """Test getting service statistics."""
        stats = service.get_stats()

        assert "total_connections" in stats
        assert "subscribed_symbols" in stats
        assert stats["total_connections"] == 0


class TestGetWebSocketServiceSingleton:
    """Test singleton pattern."""

    def test_returns_same_instance(self):
        """Test that get_websocket_service returns same instance."""
        s1 = get_websocket_service()
        s2 = get_websocket_service()

        assert s1 is s2


# =============================================================================
# NOTIFICATIONS SERVICE TESTS
# =============================================================================


class TestNotificationsService:
    """Test notifications service."""

    @pytest.fixture
    def service(self):
        """Create a fresh notifications service."""
        return NotificationsService()

    def test_create_price_alert(self, service):
        """Test creating a price alert."""
        alert = service.create_alert(
            user_id="user123",
            alert_type=AlertType.PRICE_ABOVE,
            symbol="AAPL",
            threshold=200.0,
            priority=AlertPriority.HIGH,
        )

        assert alert.alert_id is not None
        assert alert.user_id == "user123"
        assert alert.condition.alert_type == AlertType.PRICE_ABOVE
        assert alert.condition.symbol == "AAPL"
        assert alert.condition.threshold == 200.0
        assert alert.status == AlertStatus.ACTIVE

    def test_get_user_alerts(self, service):
        """Test getting user alerts."""
        service.create_alert("user123", AlertType.PRICE_ABOVE, "AAPL", 200.0)
        service.create_alert("user123", AlertType.PRICE_BELOW, "GOOGL", 100.0)
        service.create_alert("user456", AlertType.PRICE_ABOVE, "MSFT", 300.0)

        user_alerts = service.get_user_alerts("user123")

        assert len(user_alerts) == 2

    def test_get_user_alerts_filtered_by_status(self, service):
        """Test filtering alerts by status."""
        alert1 = service.create_alert("user123", AlertType.PRICE_ABOVE, "AAPL", 200.0)
        service.create_alert("user123", AlertType.PRICE_BELOW, "GOOGL", 100.0)

        # Dismiss one alert
        service.dismiss_alert(alert1.alert_id)

        active_alerts = service.get_user_alerts("user123", status=AlertStatus.ACTIVE)

        assert len(active_alerts) == 1

    def test_update_alert(self, service):
        """Test updating an alert."""
        alert = service.create_alert("user123", AlertType.PRICE_ABOVE, "AAPL", 200.0)

        updated = service.update_alert(
            alert.alert_id,
            threshold=250.0,
            priority=AlertPriority.CRITICAL,
        )

        assert updated.condition.threshold == 250.0
        assert updated.priority == AlertPriority.CRITICAL

    def test_delete_alert(self, service):
        """Test deleting an alert."""
        alert = service.create_alert("user123", AlertType.PRICE_ABOVE, "AAPL", 200.0)

        result = service.delete_alert(alert.alert_id)

        assert result is True
        assert service.get_alert(alert.alert_id) is None

    def test_acknowledge_alert(self, service):
        """Test acknowledging an alert."""
        alert = service.create_alert("user123", AlertType.PRICE_ABOVE, "AAPL", 200.0)

        result = service.acknowledge_alert(alert.alert_id)

        assert result is True
        assert service.get_alert(alert.alert_id).status == AlertStatus.ACKNOWLEDGED

    @pytest.mark.asyncio
    async def test_evaluate_price_alert_triggers(self, service):
        """Test that price alerts trigger correctly."""
        # Create alert for AAPL above $200
        service.create_alert("user123", AlertType.PRICE_ABOVE, "AAPL", 200.0)

        # Price below threshold - should not trigger
        triggered = await service.evaluate_price_alerts("AAPL", 190.0)
        assert len(triggered) == 0

        # Price above threshold - should trigger
        triggered = await service.evaluate_price_alerts("AAPL", 205.0)
        assert len(triggered) == 1

    @pytest.mark.asyncio
    async def test_create_notification(self, service):
        """Test creating a notification."""
        notification = await service.create_notification(
            user_id="user123",
            title="Test Notification",
            body="This is a test",
            notification_type="info",
            send_websocket=False,  # Don't try to send
        )

        assert notification.notification_id is not None
        assert notification.title == "Test Notification"
        assert notification.read is False

    @pytest.mark.asyncio
    async def test_get_user_notifications(self, service):
        """Test getting user notifications."""
        await service.create_notification("user123", "Test 1", "Body 1", send_websocket=False)
        await service.create_notification("user123", "Test 2", "Body 2", send_websocket=False)

        notifications = service.get_user_notifications("user123")

        assert len(notifications) == 2

    @pytest.mark.asyncio
    async def test_mark_notification_read(self, service):
        """Test marking notification as read."""
        notification = await service.create_notification(
            "user123", "Test", "Body", send_websocket=False
        )

        result = service.mark_notification_read(notification.notification_id)

        assert result is True
        assert service.get_notification(notification.notification_id).read is True

    @pytest.mark.asyncio
    async def test_get_unread_count(self, service):
        """Test getting unread count."""
        await service.create_notification("user123", "Test 1", "Body 1", send_websocket=False)
        await service.create_notification("user123", "Test 2", "Body 2", send_websocket=False)

        count = service.get_unread_count("user123")

        assert count == 2

        # Mark one as read
        notifications = service.get_user_notifications("user123")
        service.mark_notification_read(notifications[0].notification_id)

        count = service.get_unread_count("user123")
        assert count == 1


# =============================================================================
# WATCHLIST TESTS
# =============================================================================


class TestWatchlist:
    """Test watchlist functionality."""

    @pytest.fixture
    def service(self):
        """Create a fresh notifications service."""
        return NotificationsService()

    def test_add_to_watchlist(self, service):
        """Test adding symbol to watchlist."""
        item = service.add_to_watchlist(
            user_id="user123",
            symbol="AAPL",
            notes="Great stock",
            target_buy_price=150.0,
            target_sell_price=200.0,
            create_alerts=False,  # Don't create alerts for test
        )

        assert item.symbol == "AAPL"
        assert item.notes == "Great stock"
        assert item.target_buy_price == 150.0
        assert item.target_sell_price == 200.0

    def test_get_watchlist(self, service):
        """Test getting watchlist."""
        service.add_to_watchlist("user123", "AAPL", create_alerts=False)
        service.add_to_watchlist("user123", "GOOGL", create_alerts=False)

        watchlist = service.get_watchlist("user123")

        assert len(watchlist) == 2
        symbols = [item.symbol for item in watchlist]
        assert "AAPL" in symbols
        assert "GOOGL" in symbols

    def test_update_watchlist_item(self, service):
        """Test updating watchlist item."""
        service.add_to_watchlist("user123", "AAPL", create_alerts=False)

        updated = service.update_watchlist_item(
            "user123",
            "AAPL",
            notes="Updated notes",
            target_buy_price=140.0,
        )

        assert updated.notes == "Updated notes"
        assert updated.target_buy_price == 140.0

    def test_remove_from_watchlist(self, service):
        """Test removing from watchlist."""
        service.add_to_watchlist("user123", "AAPL", create_alerts=False)

        result = service.remove_from_watchlist("user123", "AAPL")

        assert result is True
        assert not service.is_in_watchlist("user123", "AAPL")

    def test_is_in_watchlist(self, service):
        """Test checking if symbol is in watchlist."""
        assert not service.is_in_watchlist("user123", "AAPL")

        service.add_to_watchlist("user123", "AAPL", create_alerts=False)

        assert service.is_in_watchlist("user123", "AAPL")
        assert not service.is_in_watchlist("user123", "GOOGL")

    def test_add_with_alerts(self, service):
        """Test that adding to watchlist creates price alerts."""
        service.add_to_watchlist(
            "user123",
            "AAPL",
            target_buy_price=150.0,
            target_sell_price=200.0,
            create_alerts=True,
        )

        alerts = service.get_user_alerts("user123")

        # Should have 2 alerts: one for buy target, one for sell target
        assert len(alerts) == 2
        alert_types = [a.condition.alert_type for a in alerts]
        assert AlertType.PRICE_BELOW in alert_types
        assert AlertType.PRICE_ABOVE in alert_types


# =============================================================================
# NOTIFICATIONS API ENDPOINT TESTS
# =============================================================================


class TestNotificationsAPI:
    """Test notifications API endpoints."""

    @pytest.fixture
    def client(self):
        """Create a test client."""
        from fastapi.testclient import TestClient

        from src.api.main import app

        return TestClient(app)

    def test_list_notifications_requires_auth(self, client):
        """Test that listing notifications requires auth."""
        response = client.get("/api/v1/notifications/")
        assert response.status_code == 401

    def test_alerts_consolidated_to_alerts_route(self, client):
        """Alert endpoints consolidated to /api/v1/alerts (DB-backed)."""
        response = client.get("/api/v1/notifications/alerts")
        # These routes no longer exist under /notifications
        assert response.status_code in (404, 405)

    def test_get_watchlist_requires_auth(self, client):
        """Test that getting watchlist requires auth."""
        response = client.get("/api/v1/notifications/watchlist")
        assert response.status_code == 401

    def test_add_to_watchlist_requires_auth(self, client):
        """Test that adding to watchlist requires auth."""
        response = client.post(
            "/api/v1/notifications/watchlist",
            json={
                "symbol": "AAPL",
            },
        )
        assert response.status_code == 401


# =============================================================================
# WEBSOCKET API ENDPOINT TESTS
# =============================================================================


class TestWebSocketAPI:
    """Test WebSocket API endpoints."""

    @pytest.fixture
    def client(self):
        """Create a test client."""
        from fastapi.testclient import TestClient

        from src.api.main import app

        return TestClient(app)

    def test_websocket_status(self, client):
        """Test WebSocket status endpoint."""
        response = client.get("/api/v1/ws/status")

        assert response.status_code == 200
        data = response.json()
        assert "status" in data
        assert data["status"] == "operational"

    def test_list_channels(self, client):
        """Test listing available channels."""
        response = client.get("/api/v1/ws/channels")

        assert response.status_code == 200
        data = response.json()
        assert "channels" in data

        channel_names = [c["name"] for c in data["channels"]]
        assert "quotes" in channel_names
        assert "trades" in channel_names
        assert "portfolio" in channel_names
