"""
WebSocket Service for Real-Time Data

Provides real-time market data, portfolio updates, and notifications
via WebSocket connections. Supports both internal events and external
market data feeds.

Features:
- Real-time price updates for watched symbols
- Portfolio value change notifications
- Trade execution alerts
- Market news and alerts
- Connection management with heartbeat
"""

import asyncio
import json
import logging
import uuid
from collections import defaultdict
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from enum import StrEnum

from fastapi import WebSocket, WebSocketDisconnect

logger = logging.getLogger(__name__)


# =============================================================================
# ENUMS AND MODELS
# =============================================================================


class MessageType(StrEnum):
    """WebSocket message types."""

    # Connection management
    CONNECT = "connect"
    DISCONNECT = "disconnect"
    HEARTBEAT = "heartbeat"
    ERROR = "error"

    # Subscriptions
    SUBSCRIBE = "subscribe"
    UNSUBSCRIBE = "unsubscribe"
    SUBSCRIBED = "subscribed"
    UNSUBSCRIBED = "unsubscribed"

    # Market data
    QUOTE = "quote"
    TRADE = "trade"
    BAR = "bar"

    # Portfolio updates
    PORTFOLIO_UPDATE = "portfolio_update"
    POSITION_UPDATE = "position_update"
    ORDER_UPDATE = "order_update"

    # Alerts and notifications
    ALERT = "alert"
    NOTIFICATION = "notification"
    NEWS = "news"

    # Deep analysis streaming
    ANALYSIS_START = "analysis_start"
    ANALYSIS_PROGRESS = "analysis_progress"
    ANALYSIS_RESULT = "analysis_result"
    ANALYSIS_ERROR = "analysis_error"
    ANALYSIS_COMPLETE = "analysis_complete"

    # Technical analysis near-real-time
    TECHNICAL_UPDATE = "technical_update"


class Channel(StrEnum):
    """Subscription channels."""

    QUOTES = "quotes"
    TRADES = "trades"
    BARS = "bars"
    PORTFOLIO = "portfolio"
    ORDERS = "orders"
    ALERTS = "alerts"
    NEWS = "news"
    ANALYSIS = "analysis"
    TECHNICAL = "technical"


class AlertPriority(StrEnum):
    """Alert priority levels."""

    LOW = "low"
    MEDIUM = "medium"
    HIGH = "high"
    CRITICAL = "critical"


@dataclass
class WebSocketMessage:
    """Standard WebSocket message format."""

    type: MessageType
    channel: str | None = None
    data: dict | None = None
    timestamp: str = field(default_factory=lambda: datetime.now(UTC).isoformat())
    message_id: str = field(default_factory=lambda: str(uuid.uuid4()))

    def to_json(self) -> str:
        """Convert message to JSON string."""
        return json.dumps(
            {
                "type": self.type.value,
                "channel": self.channel,
                "data": self.data,
                "timestamp": self.timestamp,
                "message_id": self.message_id,
            }
        )

    @classmethod
    def from_json(cls, data: str) -> "WebSocketMessage":
        """Parse message from JSON string."""
        parsed = json.loads(data)
        return cls(
            type=MessageType(parsed.get("type", "error")),
            channel=parsed.get("channel"),
            data=parsed.get("data"),
            timestamp=parsed.get("timestamp", datetime.now(UTC).isoformat()),
            message_id=parsed.get("message_id", str(uuid.uuid4())),
        )


@dataclass
class QuoteData:
    """Real-time quote data."""

    symbol: str
    bid: float
    ask: float
    bid_size: int
    ask_size: int
    last: float
    volume: int
    timestamp: str

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class TradeData:
    """Real-time trade data."""

    symbol: str
    price: float
    size: int
    exchange: str
    timestamp: str
    conditions: list = field(default_factory=list)

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class BarData:
    """OHLCV bar data."""

    symbol: str
    open: float
    high: float
    low: float
    close: float
    volume: int
    timestamp: str
    vwap: float | None = None

    def to_dict(self) -> dict:
        return asdict(self)


@dataclass
class AlertData:
    """Alert notification data."""

    alert_id: str
    title: str
    message: str
    priority: AlertPriority
    symbol: str | None = None
    alert_type: str = "general"
    action_url: str | None = None

    def to_dict(self) -> dict:
        result = asdict(self)
        result["priority"] = self.priority.value
        return result


# =============================================================================
# CONNECTION MANAGER
# =============================================================================


@dataclass
class ConnectionInfo:
    """Information about a WebSocket connection."""

    websocket: WebSocket
    user_id: str
    connection_id: str = field(default_factory=lambda: str(uuid.uuid4()))
    connected_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    subscriptions: set = field(default_factory=set)
    last_heartbeat: datetime = field(default_factory=lambda: datetime.now(UTC))


class ConnectionManager:
    """
    Manages WebSocket connections and message routing.

    Handles:
    - Connection lifecycle (connect, disconnect)
    - Subscription management
    - Message broadcasting
    - Heartbeat monitoring
    """

    MAX_CONNECTIONS_PER_USER = 5
    MAX_TOTAL_CONNECTIONS = 10_000

    def __init__(self):
        # Active connections by user_id
        self._connections: dict[str, list[ConnectionInfo]] = defaultdict(list)
        # Connections by connection_id for quick lookup
        self._connection_map: dict[str, ConnectionInfo] = {}
        # Symbol subscriptions: symbol -> set of connection_ids
        self._symbol_subscriptions: dict[str, set[str]] = defaultdict(set)
        # Channel subscriptions: channel -> set of connection_ids
        self._channel_subscriptions: dict[Channel, set[str]] = defaultdict(set)
        # Lock for thread-safe operations
        self._lock = asyncio.Lock()

    async def connect(
        self,
        websocket: WebSocket,
        user_id: str,
    ) -> ConnectionInfo:
        """Accept a new WebSocket connection."""
        await websocket.accept()

        async with self._lock:
            # SVC-004: Enforce per-user and global connection caps
            if len(self._connection_map) >= self.MAX_TOTAL_CONNECTIONS:
                await websocket.close(code=1013, reason="Server at capacity")
                raise WebSocketDisconnect(code=1013, reason="Server at capacity")

            if len(self._connections[user_id]) >= self.MAX_CONNECTIONS_PER_USER:
                await websocket.close(code=1013, reason="Too many connections")
                raise WebSocketDisconnect(code=1013, reason="Too many connections for this user")

            conn_info = ConnectionInfo(
                websocket=websocket,
                user_id=user_id,
            )

            self._connections[user_id].append(conn_info)
            self._connection_map[conn_info.connection_id] = conn_info

        logger.info(f"WebSocket connected: user={user_id}, conn={conn_info.connection_id}")

        # Send connection confirmation
        await self._send_message(
            conn_info,
            WebSocketMessage(
                type=MessageType.CONNECT,
                data={
                    "connection_id": conn_info.connection_id,
                    "user_id": user_id,
                    "message": "Connected to Robo-Advisor real-time service",
                },
            ),
        )

        return conn_info

    async def disconnect(self, connection_id: str) -> None:
        """Remove a WebSocket connection."""
        async with self._lock:
            if connection_id not in self._connection_map:
                return

            conn_info = self._connection_map[connection_id]
            user_id = conn_info.user_id

            # Remove from user connections
            self._connections[user_id] = [
                c for c in self._connections[user_id] if c.connection_id != connection_id
            ]

            # Clean up empty user entries
            if not self._connections[user_id]:
                del self._connections[user_id]

            # Remove from symbol subscriptions
            for symbol in list(conn_info.subscriptions):
                self._symbol_subscriptions[symbol].discard(connection_id)
                if not self._symbol_subscriptions[symbol]:
                    del self._symbol_subscriptions[symbol]

            # Remove from channel subscriptions
            for channel in Channel:
                self._channel_subscriptions[channel].discard(connection_id)

            # Remove from connection map
            del self._connection_map[connection_id]

        logger.info(f"WebSocket disconnected: conn={connection_id}")

    async def subscribe(
        self,
        connection_id: str,
        channel: Channel,
        symbols: list[str] | None = None,
    ) -> bool:
        """Subscribe a connection to a channel or symbols."""
        async with self._lock:
            if connection_id not in self._connection_map:
                return False

            conn_info = self._connection_map[connection_id]

            # Subscribe to channel
            self._channel_subscriptions[channel].add(connection_id)

            # Subscribe to specific symbols if provided
            if symbols:
                for symbol in symbols:
                    symbol_upper = symbol.upper()
                    self._symbol_subscriptions[symbol_upper].add(connection_id)
                    conn_info.subscriptions.add(symbol_upper)

        logger.debug(f"Subscribed conn={connection_id} to {channel.value}, symbols={symbols}")

        # Send confirmation
        await self._send_message(
            conn_info,
            WebSocketMessage(
                type=MessageType.SUBSCRIBED, channel=channel.value, data={"symbols": symbols or []}
            ),
        )

        return True

    async def unsubscribe(
        self,
        connection_id: str,
        channel: Channel,
        symbols: list[str] | None = None,
    ) -> bool:
        """Unsubscribe a connection from a channel or symbols."""
        async with self._lock:
            if connection_id not in self._connection_map:
                return False

            conn_info = self._connection_map[connection_id]

            if symbols:
                for symbol in symbols:
                    symbol_upper = symbol.upper()
                    self._symbol_subscriptions[symbol_upper].discard(connection_id)
                    conn_info.subscriptions.discard(symbol_upper)
            else:
                # Unsubscribe from entire channel
                self._channel_subscriptions[channel].discard(connection_id)

        # Send confirmation
        await self._send_message(
            conn_info,
            WebSocketMessage(
                type=MessageType.UNSUBSCRIBED,
                channel=channel.value,
                data={"symbols": symbols or []},
            ),
        )

        return True

    async def broadcast_to_symbol(
        self,
        symbol: str,
        message: WebSocketMessage,
    ) -> int:
        """Broadcast a message to all connections subscribed to a symbol."""
        symbol_upper = symbol.upper()
        sent_count = 0

        async with self._lock:
            connection_ids = list(self._symbol_subscriptions.get(symbol_upper, set()))

        for conn_id in connection_ids:
            if conn_id in self._connection_map:
                conn_info = self._connection_map[conn_id]
                if await self._send_message(conn_info, message):
                    sent_count += 1

        return sent_count

    async def broadcast_to_channel(
        self,
        channel: Channel,
        message: WebSocketMessage,
    ) -> int:
        """Broadcast a message to all connections subscribed to a channel."""
        sent_count = 0

        async with self._lock:
            connection_ids = list(self._channel_subscriptions.get(channel, set()))

        for conn_id in connection_ids:
            if conn_id in self._connection_map:
                conn_info = self._connection_map[conn_id]
                if await self._send_message(conn_info, message):
                    sent_count += 1

        return sent_count

    async def broadcast_to_user(
        self,
        user_id: str,
        message: WebSocketMessage,
    ) -> int:
        """Broadcast a message to all connections for a user."""
        sent_count = 0

        async with self._lock:
            connections = list(self._connections.get(user_id, []))

        for conn_info in connections:
            if await self._send_message(conn_info, message):
                sent_count += 1

        return sent_count

    async def send_to_connection(
        self,
        connection_id: str,
        message: WebSocketMessage,
    ) -> bool:
        """Send a message to a specific connection."""
        if connection_id not in self._connection_map:
            return False

        conn_info = self._connection_map[connection_id]
        return await self._send_message(conn_info, message)

    async def _send_message(
        self,
        conn_info: ConnectionInfo,
        message: WebSocketMessage,
    ) -> bool:
        """Send a message to a connection, handling errors."""
        try:
            await conn_info.websocket.send_text(message.to_json())
            return True
        except Exception as e:
            logger.warning(f"Failed to send to {conn_info.connection_id}: {e}")
            # Schedule disconnect
            asyncio.create_task(self.disconnect(conn_info.connection_id))
            return False

    def get_connection_count(self) -> int:
        """Get total number of active connections."""
        return len(self._connection_map)

    def get_user_connection_count(self, user_id: str) -> int:
        """Get number of connections for a user."""
        return len(self._connections.get(user_id, []))

    def get_symbol_subscriber_count(self, symbol: str) -> int:
        """Get number of subscribers for a symbol."""
        return len(self._symbol_subscriptions.get(symbol.upper(), set()))

    def get_subscribed_symbols(self) -> list[str]:
        """Get list of all symbols with at least one subscriber."""
        return list(self._symbol_subscriptions.keys())


# =============================================================================
# WEBSOCKET SERVICE
# =============================================================================


class WebSocketService:
    """
    High-level WebSocket service for the application.

    Provides methods for:
    - Publishing market data updates
    - Sending portfolio notifications
    - Broadcasting alerts
    - Managing market data streams
    """

    def __init__(self):
        self.manager = ConnectionManager()
        self._market_stream = None
        self._running = False

    # -------------------------------------------------------------------------
    # Market Data Publishing
    # -------------------------------------------------------------------------

    async def publish_quote(self, quote: QuoteData) -> int:
        """Publish a quote update to subscribers."""
        message = WebSocketMessage(
            type=MessageType.QUOTE,
            channel=Channel.QUOTES.value,
            data=quote.to_dict(),
        )
        return await self.manager.broadcast_to_symbol(quote.symbol, message)

    async def publish_trade(self, trade: TradeData) -> int:
        """Publish a trade update to subscribers."""
        message = WebSocketMessage(
            type=MessageType.TRADE,
            channel=Channel.TRADES.value,
            data=trade.to_dict(),
        )
        return await self.manager.broadcast_to_symbol(trade.symbol, message)

    async def publish_bar(self, bar: BarData) -> int:
        """Publish a bar update to subscribers."""
        message = WebSocketMessage(
            type=MessageType.BAR,
            channel=Channel.BARS.value,
            data=bar.to_dict(),
        )
        return await self.manager.broadcast_to_symbol(bar.symbol, message)

    # -------------------------------------------------------------------------
    # Portfolio Notifications
    # -------------------------------------------------------------------------

    async def notify_portfolio_update(
        self,
        user_id: str,
        portfolio_id: str,
        total_value: float,
        day_change: float,
        day_change_pct: float,
    ) -> int:
        """Notify user of portfolio value change."""
        message = WebSocketMessage(
            type=MessageType.PORTFOLIO_UPDATE,
            channel=Channel.PORTFOLIO.value,
            data={
                "portfolio_id": portfolio_id,
                "total_value": total_value,
                "day_change": day_change,
                "day_change_pct": day_change_pct,
            },
        )
        return await self.manager.broadcast_to_user(user_id, message)

    async def notify_position_update(
        self,
        user_id: str,
        symbol: str,
        quantity: float,
        market_value: float,
        unrealized_pl: float,
        unrealized_pl_pct: float,
    ) -> int:
        """Notify user of position change."""
        message = WebSocketMessage(
            type=MessageType.POSITION_UPDATE,
            channel=Channel.PORTFOLIO.value,
            data={
                "symbol": symbol,
                "quantity": quantity,
                "market_value": market_value,
                "unrealized_pl": unrealized_pl,
                "unrealized_pl_pct": unrealized_pl_pct,
            },
        )
        return await self.manager.broadcast_to_user(user_id, message)

    async def notify_order_update(
        self,
        user_id: str,
        order_id: str,
        symbol: str,
        side: str,
        status: str,
        filled_qty: float,
        filled_avg_price: float | None,
    ) -> int:
        """Notify user of order status change."""
        message = WebSocketMessage(
            type=MessageType.ORDER_UPDATE,
            channel=Channel.ORDERS.value,
            data={
                "order_id": order_id,
                "symbol": symbol,
                "side": side,
                "status": status,
                "filled_qty": filled_qty,
                "filled_avg_price": filled_avg_price,
            },
        )
        return await self.manager.broadcast_to_user(user_id, message)

    # -------------------------------------------------------------------------
    # Alerts and Notifications
    # -------------------------------------------------------------------------

    async def send_alert(
        self,
        user_id: str,
        alert: AlertData,
    ) -> int:
        """Send an alert to a user."""
        message = WebSocketMessage(
            type=MessageType.ALERT,
            channel=Channel.ALERTS.value,
            data=alert.to_dict(),
        )
        return await self.manager.broadcast_to_user(user_id, message)

    async def send_notification(
        self,
        user_id: str,
        title: str,
        body: str,
        notification_type: str = "info",
        action_url: str | None = None,
    ) -> int:
        """Send a general notification to a user."""
        message = WebSocketMessage(
            type=MessageType.NOTIFICATION,
            data={
                "title": title,
                "body": body,
                "type": notification_type,
                "action_url": action_url,
            },
        )
        return await self.manager.broadcast_to_user(user_id, message)

    async def broadcast_news(
        self,
        headline: str,
        summary: str,
        source: str,
        url: str,
        symbols: list[str] | None = None,
    ) -> int:
        """Broadcast news to subscribers."""
        message = WebSocketMessage(
            type=MessageType.NEWS,
            channel=Channel.NEWS.value,
            data={
                "headline": headline,
                "summary": summary,
                "source": source,
                "url": url,
                "symbols": symbols or [],
            },
        )

        # Broadcast to news channel subscribers
        count = await self.manager.broadcast_to_channel(Channel.NEWS, message)

        # Also send to symbol subscribers if specific symbols mentioned
        if symbols:
            for symbol in symbols:
                count += await self.manager.broadcast_to_symbol(symbol, message)

        return count

    # -------------------------------------------------------------------------
    # Deep Analysis Streaming
    # -------------------------------------------------------------------------

    async def send_analysis_progress(
        self,
        user_id: str,
        symbol: str,
        phase: str,
        progress: int,
        message: str,
        partial_data: dict | None = None,
    ) -> int:
        """Send deep analysis progress update to a user.

        Args:
            user_id: Target user.
            symbol: Ticker being analysed.
            phase: Current phase (fundamental/technical/sentiment/scoring/complete).
            progress: Percentage 0-100.
            message: Human-readable status message.
            partial_data: Partial result data available so far.
        """
        msg = WebSocketMessage(
            type=MessageType.ANALYSIS_PROGRESS,
            channel=Channel.ANALYSIS.value,
            data={
                "symbol": symbol,
                "phase": phase,
                "progress": progress,
                "message": message,
                "partial_data": partial_data,
            },
        )
        return await self.manager.broadcast_to_user(str(user_id), msg)

    async def send_analysis_result(
        self,
        user_id: str,
        symbol: str,
        result: dict,
    ) -> int:
        """Send the completed deep analysis result."""
        msg = WebSocketMessage(
            type=MessageType.ANALYSIS_COMPLETE,
            channel=Channel.ANALYSIS.value,
            data={"symbol": symbol, "result": result},
        )
        return await self.manager.broadcast_to_user(str(user_id), msg)

    async def send_analysis_error(
        self,
        user_id: str,
        symbol: str,
        error: str,
    ) -> int:
        """Send an analysis error notification."""
        msg = WebSocketMessage(
            type=MessageType.ANALYSIS_ERROR,
            channel=Channel.ANALYSIS.value,
            data={"symbol": symbol, "error": error},
        )
        return await self.manager.broadcast_to_user(str(user_id), msg)

    async def send_technical_update(
        self,
        user_id: str,
        symbol: str,
        indicators: dict,
    ) -> int:
        """Send near-real-time technical indicator update."""
        msg = WebSocketMessage(
            type=MessageType.TECHNICAL_UPDATE,
            channel=Channel.TECHNICAL.value,
            data={"symbol": symbol, "indicators": indicators},
        )
        return await self.manager.broadcast_to_user(str(user_id), msg)

    # -------------------------------------------------------------------------
    # Connection Handling
    # -------------------------------------------------------------------------

    async def handle_connection(
        self,
        websocket: WebSocket,
        user_id: str,
    ) -> None:
        """
        Main WebSocket connection handler.

        Handles incoming messages and routes them appropriately.
        """
        conn_info = await self.manager.connect(websocket, user_id)

        try:
            while True:
                # Receive and parse message
                raw_message = await websocket.receive_text()

                try:
                    message = WebSocketMessage.from_json(raw_message)
                except json.JSONDecodeError:
                    await self.manager.send_to_connection(
                        conn_info.connection_id,
                        WebSocketMessage(
                            type=MessageType.ERROR, data={"error": "Invalid JSON format"}
                        ),
                    )
                    continue

                # Handle message types
                await self._handle_message(conn_info, message)

        except WebSocketDisconnect:
            logger.info(f"Client disconnected: {conn_info.connection_id}")
        except Exception as e:
            logger.error(f"WebSocket error: {e}")
        finally:
            await self.manager.disconnect(conn_info.connection_id)

    async def _handle_message(
        self,
        conn_info: ConnectionInfo,
        message: WebSocketMessage,
    ) -> None:
        """Handle incoming WebSocket messages."""

        if message.type == MessageType.HEARTBEAT:
            # Respond to heartbeat
            conn_info.last_heartbeat = datetime.now(UTC)
            await self.manager.send_to_connection(
                conn_info.connection_id, WebSocketMessage(type=MessageType.HEARTBEAT)
            )

        elif message.type == MessageType.SUBSCRIBE:
            # Handle subscription request
            channel_str = message.channel or message.data.get("channel")
            symbols = message.data.get("symbols") if message.data else None

            try:
                channel = Channel(channel_str)
                await self.manager.subscribe(conn_info.connection_id, channel, symbols)
            except ValueError:
                await self.manager.send_to_connection(
                    conn_info.connection_id,
                    WebSocketMessage(
                        type=MessageType.ERROR, data={"error": f"Unknown channel: {channel_str}"}
                    ),
                )

        elif message.type == MessageType.UNSUBSCRIBE:
            # Handle unsubscription request
            channel_str = message.channel or message.data.get("channel")
            symbols = message.data.get("symbols") if message.data else None

            try:
                channel = Channel(channel_str)
                await self.manager.unsubscribe(conn_info.connection_id, channel, symbols)
            except ValueError:
                await self.manager.send_to_connection(
                    conn_info.connection_id,
                    WebSocketMessage(
                        type=MessageType.ERROR, data={"error": f"Unknown channel: {channel_str}"}
                    ),
                )

        else:
            # Unknown message type
            await self.manager.send_to_connection(
                conn_info.connection_id,
                WebSocketMessage(
                    type=MessageType.ERROR, data={"error": f"Unknown message type: {message.type}"}
                ),
            )

    # -------------------------------------------------------------------------
    # Statistics
    # -------------------------------------------------------------------------

    def get_stats(self) -> dict:
        """Get WebSocket service statistics."""
        return {
            "total_connections": self.manager.get_connection_count(),
            "subscribed_symbols": len(self.manager.get_subscribed_symbols()),
            "symbols": self.manager.get_subscribed_symbols()[:20],  # First 20
        }


# =============================================================================
# SINGLETON INSTANCE
# =============================================================================

_websocket_service: WebSocketService | None = None


def get_websocket_service() -> WebSocketService:
    """Get the singleton WebSocket service instance."""
    global _websocket_service
    if _websocket_service is None:
        _websocket_service = WebSocketService()
    return _websocket_service
