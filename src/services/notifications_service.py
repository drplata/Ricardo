"""
Notifications Service — Delivery Layer + In-Memory Notification Store

Architecture note (Feb 2026):
  Alert CRUD and evaluation → DB-backed ``alert_service.py`` (canonical)
  Notification delivery      → THIS file (WebSocket + email dispatch)
  In-memory notifications    → Kept here for the ``/notifications`` route
  In-memory alert storage    → Legacy, still used by ``/notifications/alerts``
                                route; prefer ``/alerts`` DB-backed endpoints.

The primary export for other services is ``deliver_alert_notification()``
which handles WebSocket push without coupling to the in-memory store.
"""

import logging
import threading
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from src.services.websocket_service import (
    AlertData,
    AlertPriority,
    get_websocket_service,
)

logger = logging.getLogger(__name__)


# =============================================================================
# ENUMS AND MODELS
# =============================================================================


class AlertType(StrEnum):
    """Types of alerts."""

    # Price alerts
    PRICE_ABOVE = "price_above"
    PRICE_BELOW = "price_below"
    PRICE_CHANGE_PCT = "price_change_pct"

    # Portfolio alerts
    PORTFOLIO_VALUE_CHANGE = "portfolio_value_change"
    POSITION_GAIN = "position_gain"
    POSITION_LOSS = "position_loss"
    REBALANCE_NEEDED = "rebalance_needed"

    # Corporate events
    EARNINGS_UPCOMING = "earnings_upcoming"
    DIVIDEND_UPCOMING = "dividend_upcoming"
    DIVIDEND_PAID = "dividend_paid"

    # Trading
    ORDER_FILLED = "order_filled"
    ORDER_REJECTED = "order_rejected"
    ORDER_EXPIRED = "order_expired"

    # System
    SYSTEM_ANNOUNCEMENT = "system_announcement"
    MAINTENANCE_SCHEDULED = "maintenance_scheduled"


class AlertStatus(StrEnum):
    """Alert status."""

    ACTIVE = "active"
    TRIGGERED = "triggered"
    ACKNOWLEDGED = "acknowledged"
    DISMISSED = "dismissed"
    EXPIRED = "expired"


class NotificationChannel(StrEnum):
    """Notification delivery channels."""

    IN_APP = "in_app"
    WEBSOCKET = "websocket"
    EMAIL = "email"
    PUSH = "push"


@dataclass
class AlertCondition:
    """Condition for triggering an alert."""

    alert_type: AlertType
    symbol: str | None = None
    threshold: float | None = None
    comparison: str = "gte"  # gte, lte, eq, change_pct

    def to_dict(self) -> dict:
        return {
            "alert_type": self.alert_type.value,
            "symbol": self.symbol,
            "threshold": self.threshold,
            "comparison": self.comparison,
        }


@dataclass
class UserAlert:
    """User-configured alert."""

    alert_id: str
    user_id: str
    condition: AlertCondition
    status: AlertStatus = AlertStatus.ACTIVE
    title: str = ""
    message_template: str = ""
    priority: AlertPriority = AlertPriority.MEDIUM
    channels: list[NotificationChannel] = field(
        default_factory=lambda: [NotificationChannel.IN_APP]
    )
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    triggered_at: datetime | None = None
    expires_at: datetime | None = None
    repeat: bool = False
    cooldown_minutes: int = 60
    last_triggered: datetime | None = None

    def to_dict(self) -> dict:
        return {
            "alert_id": self.alert_id,
            "user_id": self.user_id,
            "condition": self.condition.to_dict(),
            "status": self.status.value,
            "title": self.title,
            "message_template": self.message_template,
            "priority": self.priority.value,
            "channels": [c.value for c in self.channels],
            "created_at": self.created_at.isoformat(),
            "triggered_at": self.triggered_at.isoformat() if self.triggered_at else None,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "repeat": self.repeat,
            "cooldown_minutes": self.cooldown_minutes,
        }


@dataclass
class Notification:
    """A notification to be delivered to a user."""

    notification_id: str
    user_id: str
    title: str
    body: str
    notification_type: str = "info"
    priority: AlertPriority = AlertPriority.MEDIUM
    read: bool = False
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    read_at: datetime | None = None
    action_url: str | None = None
    metadata: dict = field(default_factory=dict)

    def to_dict(self) -> dict:
        return {
            "notification_id": self.notification_id,
            "user_id": self.user_id,
            "title": self.title,
            "body": self.body,
            "notification_type": self.notification_type,
            "priority": self.priority.value,
            "read": self.read,
            "created_at": self.created_at.isoformat(),
            "read_at": self.read_at.isoformat() if self.read_at else None,
            "action_url": self.action_url,
            "metadata": self.metadata,
        }


@dataclass
class WatchlistItem:
    """Item in a user's watchlist."""

    item_id: str
    user_id: str
    symbol: str
    added_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    notes: str | None = None
    target_buy_price: float | None = None
    target_sell_price: float | None = None
    alerts_enabled: bool = True

    def to_dict(self) -> dict:
        return {
            "item_id": self.item_id,
            "symbol": self.symbol,
            "added_at": self.added_at.isoformat(),
            "notes": self.notes,
            "target_buy_price": self.target_buy_price,
            "target_sell_price": self.target_sell_price,
            "alerts_enabled": self.alerts_enabled,
        }


# =============================================================================
# NOTIFICATIONS SERVICE
# =============================================================================


class NotificationsService:
    """
    Centralized notifications and alerts management service.

    Manages:
    - User alerts configuration
    - Alert evaluation and triggering
    - Notification delivery
    - Watchlist management
    - Notification history
    """

    def __init__(self):
        # In-memory storage (would be DB in production)
        self._lock = threading.Lock()
        self._alerts: dict[str, UserAlert] = {}  # alert_id -> UserAlert
        self._user_alerts: dict[str, list[str]] = {}  # user_id -> [alert_ids]
        self._notifications: dict[str, Notification] = {}  # notification_id -> Notification
        self._user_notifications: dict[str, list[str]] = {}  # user_id -> [notification_ids]
        self._watchlists: dict[
            str, dict[str, WatchlistItem]
        ] = {}  # user_id -> {symbol: WatchlistItem}

        # Symbol -> (current_price, timestamp) cache for alert evaluation
        # Entries older than 5 minutes are considered stale
        self._price_cache: dict[str, tuple[float, float]] = {}  # symbol -> (price, time.time())
        self._price_cache_ttl = 300  # 5 minutes

    # -------------------------------------------------------------------------
    # Alert Management
    # -------------------------------------------------------------------------

    def create_alert(
        self,
        user_id: str,
        alert_type: AlertType,
        symbol: str | None = None,
        threshold: float | None = None,
        comparison: str = "gte",
        title: str | None = None,
        message_template: str | None = None,
        priority: AlertPriority = AlertPriority.MEDIUM,
        channels: list[NotificationChannel] | None = None,
        expires_at: datetime | None = None,
        repeat: bool = False,
        cooldown_minutes: int = 60,
    ) -> UserAlert:
        """Create a new alert for a user."""
        alert_id = str(uuid.uuid4())

        # Auto-generate title if not provided
        if not title:
            title = self._generate_alert_title(alert_type, symbol, threshold, comparison)

        # Auto-generate message template if not provided
        if not message_template:
            message_template = self._generate_message_template(
                alert_type, symbol, threshold, comparison
            )

        condition = AlertCondition(
            alert_type=alert_type,
            symbol=symbol,
            threshold=threshold,
            comparison=comparison,
        )

        alert = UserAlert(
            alert_id=alert_id,
            user_id=user_id,
            condition=condition,
            title=title,
            message_template=message_template,
            priority=priority,
            channels=channels or [NotificationChannel.IN_APP, NotificationChannel.WEBSOCKET],
            expires_at=expires_at,
            repeat=repeat,
            cooldown_minutes=cooldown_minutes,
        )

        # Store alert
        with self._lock:
            self._alerts[alert_id] = alert
            if user_id not in self._user_alerts:
                self._user_alerts[user_id] = []
            self._user_alerts[user_id].append(alert_id)

        logger.info(f"Created alert {alert_id} for user {user_id}: {alert_type.value}")
        return alert

    def get_alert(self, alert_id: str) -> UserAlert | None:
        """Get an alert by ID."""
        with self._lock:
            return self._alerts.get(alert_id)

    def get_user_alerts(
        self,
        user_id: str,
        status: AlertStatus | None = None,
        alert_type: AlertType | None = None,
    ) -> list[UserAlert]:
        """Get all alerts for a user, optionally filtered."""
        alert_ids = self._user_alerts.get(user_id, [])
        with self._lock:
            alerts = [self._alerts[aid] for aid in alert_ids if aid in self._alerts]

        if status:
            alerts = [a for a in alerts if a.status == status]

        if alert_type:
            alerts = [a for a in alerts if a.condition.alert_type == alert_type]

        return alerts

    def update_alert(
        self,
        alert_id: str,
        threshold: float | None = None,
        status: AlertStatus | None = None,
        priority: AlertPriority | None = None,
        expires_at: datetime | None = None,
    ) -> UserAlert | None:
        """Update an existing alert."""
        with self._lock:
            if alert_id not in self._alerts:
                return None

            alert = self._alerts[alert_id]

            if threshold is not None:
                alert.condition.threshold = threshold
            if status is not None:
                alert.status = status
            if priority is not None:
                alert.priority = priority
            if expires_at is not None:
                alert.expires_at = expires_at

            return alert

    def delete_alert(self, alert_id: str) -> bool:
        """Delete an alert."""
        with self._lock:
            if alert_id not in self._alerts:
                return False

            alert = self._alerts[alert_id]
            user_id = alert.user_id

            del self._alerts[alert_id]
            if user_id in self._user_alerts:
                self._user_alerts[user_id] = [
                    aid for aid in self._user_alerts[user_id] if aid != alert_id
                ]

        return True

    def acknowledge_alert(self, alert_id: str) -> bool:
        """Mark an alert as acknowledged."""
        with self._lock:
            if alert_id not in self._alerts:
                return False
            self._alerts[alert_id].status = AlertStatus.ACKNOWLEDGED
        return True

    def dismiss_alert(self, alert_id: str) -> bool:
        """Dismiss an alert."""
        with self._lock:
            if alert_id not in self._alerts:
                return False
            self._alerts[alert_id].status = AlertStatus.DISMISSED
        return True

    # -------------------------------------------------------------------------
    # Alert Evaluation
    # -------------------------------------------------------------------------

    def update_price(self, symbol: str, price: float) -> None:
        """Update cached price for a symbol (with timestamp for TTL)."""
        import time

        with self._lock:
            self._price_cache[symbol.upper()] = (price, time.time())
            # Evict entries beyond 1000 symbols to bound memory
            if len(self._price_cache) > 1000:
                oldest = sorted(self._price_cache, key=lambda k: self._price_cache[k][1])
                for k in oldest[:100]:
                    del self._price_cache[k]

    async def evaluate_price_alerts(self, symbol: str, price: float) -> list[UserAlert]:
        """Evaluate and trigger price-based alerts for a symbol."""
        symbol = symbol.upper()
        self.update_price(symbol, price)

        triggered_alerts = []

        # Find all active alerts for this symbol
        for alert in self._alerts.values():
            if alert.status != AlertStatus.ACTIVE:
                continue

            if alert.condition.symbol != symbol:
                continue

            # Check expiration
            if alert.expires_at and datetime.now(UTC) > alert.expires_at:
                alert.status = AlertStatus.EXPIRED
                continue

            # Check cooldown
            if alert.last_triggered:
                cooldown_end = alert.last_triggered + timedelta(minutes=alert.cooldown_minutes)
                if datetime.now(UTC) < cooldown_end:
                    continue

            # Evaluate condition
            triggered = self._evaluate_price_condition(alert.condition, price)

            if triggered:
                await self._trigger_alert(alert, {"price": price, "symbol": symbol})
                triggered_alerts.append(alert)

        return triggered_alerts

    def _evaluate_price_condition(
        self,
        condition: AlertCondition,
        price: float,
    ) -> bool:
        """Evaluate if a price condition is met."""
        if condition.threshold is None:
            return False

        if condition.alert_type == AlertType.PRICE_ABOVE:
            return price >= condition.threshold

        elif condition.alert_type == AlertType.PRICE_BELOW:
            return price <= condition.threshold

        elif condition.alert_type == AlertType.PRICE_CHANGE_PCT:
            # Would need previous price to calculate
            return False

        return False

    async def _trigger_alert(self, alert: UserAlert, context: dict) -> None:
        """Trigger an alert and send notifications."""
        now = datetime.now(UTC)
        alert.triggered_at = now
        alert.last_triggered = now

        if not alert.repeat:
            alert.status = AlertStatus.TRIGGERED

        # Format message with context (safe_substitute prevents template injection)
        from string import Template

        message = Template(alert.message_template).safe_substitute(context)

        # Create notification
        _notification = await self.create_notification(
            user_id=alert.user_id,
            title=alert.title,
            body=message,
            notification_type=alert.condition.alert_type.value,
            priority=alert.priority,
            metadata={"alert_id": alert.alert_id, **context},
        )

        # Send via WebSocket if enabled
        if NotificationChannel.WEBSOCKET in alert.channels:
            ws_service = get_websocket_service()
            alert_data = AlertData(
                alert_id=alert.alert_id,
                title=alert.title,
                message=message,
                priority=alert.priority,
                symbol=alert.condition.symbol,
                alert_type=alert.condition.alert_type.value,
            )
            await ws_service.send_alert(alert.user_id, alert_data)

        logger.info(f"Alert {alert.alert_id} triggered for user {alert.user_id}")

    def _generate_alert_title(
        self,
        alert_type: AlertType,
        symbol: str | None,
        threshold: float | None,
        comparison: str,
    ) -> str:
        """Generate a title for an alert."""
        titles = {
            AlertType.PRICE_ABOVE: f"{symbol} Price Alert (Above ${threshold})"
            if symbol
            else "Price Alert",
            AlertType.PRICE_BELOW: f"{symbol} Price Alert (Below ${threshold})"
            if symbol
            else "Price Alert",
            AlertType.EARNINGS_UPCOMING: f"{symbol} Earnings Coming Up"
            if symbol
            else "Earnings Alert",
            AlertType.ORDER_FILLED: "Order Filled",
            AlertType.REBALANCE_NEEDED: "Portfolio Rebalancing Needed",
        }
        return titles.get(alert_type, f"{alert_type.value.replace('_', ' ').title()}")

    def _generate_message_template(
        self,
        alert_type: AlertType,
        symbol: str | None,
        threshold: float | None,
        comparison: str,
    ) -> str:
        """Generate a message template for an alert."""
        templates = {
            AlertType.PRICE_ABOVE: f"{symbol} has reached ${{price:.2f}}, above your target of ${threshold}",
            AlertType.PRICE_BELOW: f"{symbol} has dropped to ${{price:.2f}}, below your target of ${threshold}",
            AlertType.ORDER_FILLED: "Your order for {symbol} has been filled at ${price:.2f}",
            AlertType.REBALANCE_NEEDED: "Your portfolio has drifted from target allocations",
        }
        return templates.get(alert_type, "{symbol} alert triggered")

    # -------------------------------------------------------------------------
    # Notification Management
    # -------------------------------------------------------------------------

    async def create_notification(
        self,
        user_id: str,
        title: str,
        body: str,
        notification_type: str = "info",
        priority: AlertPriority = AlertPriority.MEDIUM,
        action_url: str | None = None,
        metadata: dict | None = None,
        send_websocket: bool = True,
    ) -> Notification:
        """Create and optionally send a notification."""
        notification_id = str(uuid.uuid4())

        notification = Notification(
            notification_id=notification_id,
            user_id=user_id,
            title=title,
            body=body,
            notification_type=notification_type,
            priority=priority,
            action_url=action_url,
            metadata=metadata or {},
        )

        # Store notification
        with self._lock:
            self._notifications[notification_id] = notification
            if user_id not in self._user_notifications:
                self._user_notifications[user_id] = []
            self._user_notifications[user_id].append(notification_id)

        # Send via WebSocket
        if send_websocket:
            ws_service = get_websocket_service()
            await ws_service.send_notification(
                user_id=user_id,
                title=title,
                body=body,
                notification_type=notification_type,
                action_url=action_url,
            )

        return notification

    def get_notification(self, notification_id: str) -> Notification | None:
        """Get a notification by ID."""
        with self._lock:
            return self._notifications.get(notification_id)

    def get_user_notifications(
        self,
        user_id: str,
        unread_only: bool = False,
        limit: int = 50,
        offset: int = 0,
    ) -> list[Notification]:
        """Get notifications for a user."""
        notification_ids = self._user_notifications.get(user_id, [])
        with self._lock:
            notifications = [
                self._notifications[nid] for nid in notification_ids if nid in self._notifications
            ]

        # Sort by created_at descending
        notifications.sort(key=lambda n: n.created_at, reverse=True)

        if unread_only:
            notifications = [n for n in notifications if not n.read]

        return notifications[offset : offset + limit]

    def get_total_count(self, user_id: str, unread_only: bool = False) -> int:
        """Get total notification count for a user (for pagination metadata)."""
        notification_ids = self._user_notifications.get(user_id, [])
        with self._lock:
            notifications = [
                self._notifications[nid] for nid in notification_ids if nid in self._notifications
            ]
        if unread_only:
            return len([n for n in notifications if not n.read])
        return len(notifications)

    def get_unread_count(self, user_id: str) -> int:
        """Get count of unread notifications for a user."""
        return len(self.get_user_notifications(user_id, unread_only=True, limit=1000))

    def mark_notification_read(self, notification_id: str) -> bool:
        """Mark a notification as read."""
        with self._lock:
            if notification_id not in self._notifications:
                return False
            self._notifications[notification_id].read = True
            self._notifications[notification_id].read_at = datetime.now(UTC)
        return True

    def mark_all_read(self, user_id: str) -> int:
        """Mark all notifications as read for a user."""
        count = 0
        with self._lock:
            for notification_id in self._user_notifications.get(user_id, []):
                if notification_id in self._notifications:
                    if not self._notifications[notification_id].read:
                        self._notifications[notification_id].read = True
                        self._notifications[notification_id].read_at = datetime.now(UTC)
                        count += 1
        return count

    def delete_notification(self, notification_id: str) -> bool:
        """Delete a notification."""
        with self._lock:
            if notification_id not in self._notifications:
                return False

            notification = self._notifications[notification_id]
            user_id = notification.user_id

            del self._notifications[notification_id]
            if user_id in self._user_notifications:
                self._user_notifications[user_id] = [
                    nid for nid in self._user_notifications[user_id] if nid != notification_id
                ]

        return True

    # -------------------------------------------------------------------------
    # Watchlist Management
    # -------------------------------------------------------------------------

    def add_to_watchlist(
        self,
        user_id: str,
        symbol: str,
        notes: str | None = None,
        target_buy_price: float | None = None,
        target_sell_price: float | None = None,
        create_alerts: bool = True,
    ) -> WatchlistItem:
        """Add a symbol to user's watchlist."""
        symbol = symbol.upper()
        item_id = str(uuid.uuid4())

        item = WatchlistItem(
            item_id=item_id,
            user_id=user_id,
            symbol=symbol,
            notes=notes,
            target_buy_price=target_buy_price,
            target_sell_price=target_sell_price,
        )

        if user_id not in self._watchlists:
            self._watchlists[user_id] = {}

        self._watchlists[user_id][symbol] = item

        # Auto-create price alerts if targets specified
        if create_alerts:
            if target_buy_price:
                self.create_alert(
                    user_id=user_id,
                    alert_type=AlertType.PRICE_BELOW,
                    symbol=symbol,
                    threshold=target_buy_price,
                    title=f"{symbol} Buy Target Reached",
                    repeat=True,
                    cooldown_minutes=60 * 24,  # Once per day
                )

            if target_sell_price:
                self.create_alert(
                    user_id=user_id,
                    alert_type=AlertType.PRICE_ABOVE,
                    symbol=symbol,
                    threshold=target_sell_price,
                    title=f"{symbol} Sell Target Reached",
                    repeat=True,
                    cooldown_minutes=60 * 24,  # Once per day
                )

        logger.info(f"Added {symbol} to watchlist for user {user_id}")
        return item

    def get_watchlist(self, user_id: str) -> list[WatchlistItem]:
        """Get user's watchlist."""
        return list(self._watchlists.get(user_id, {}).values())

    def get_watchlist_item(self, user_id: str, symbol: str) -> WatchlistItem | None:
        """Get a specific watchlist item."""
        symbol = symbol.upper()
        return self._watchlists.get(user_id, {}).get(symbol)

    def update_watchlist_item(
        self,
        user_id: str,
        symbol: str,
        notes: str | None = None,
        target_buy_price: float | None = None,
        target_sell_price: float | None = None,
        alerts_enabled: bool | None = None,
    ) -> WatchlistItem | None:
        """Update a watchlist item."""
        symbol = symbol.upper()

        if user_id not in self._watchlists:
            return None

        if symbol not in self._watchlists[user_id]:
            return None

        item = self._watchlists[user_id][symbol]

        if notes is not None:
            item.notes = notes
        if target_buy_price is not None:
            item.target_buy_price = target_buy_price
        if target_sell_price is not None:
            item.target_sell_price = target_sell_price
        if alerts_enabled is not None:
            item.alerts_enabled = alerts_enabled

        return item

    def remove_from_watchlist(self, user_id: str, symbol: str) -> bool:
        """Remove a symbol from user's watchlist."""
        symbol = symbol.upper()

        if user_id not in self._watchlists:
            return False

        if symbol not in self._watchlists[user_id]:
            return False

        del self._watchlists[user_id][symbol]
        return True

    def is_in_watchlist(self, user_id: str, symbol: str) -> bool:
        """Check if a symbol is in user's watchlist."""
        symbol = symbol.upper()
        return symbol in self._watchlists.get(user_id, {})


# =============================================================================
# SINGLETON INSTANCE
# =============================================================================

_notifications_service: NotificationsService | None = None


def get_notifications_service() -> NotificationsService:
    """Get the singleton notifications service instance."""
    global _notifications_service
    if _notifications_service is None:
        _notifications_service = NotificationsService()
    return _notifications_service


# =============================================================================
# DELIVERY-ONLY ENTRY POINT (for use by other services)
# =============================================================================


async def deliver_alert_notification(
    user_id: int | str,
    title: str,
    message: str,
    *,
    symbol: str | None = None,
    alert_type: str = "info",
    alert_id: int | str | None = None,
    priority: AlertPriority = AlertPriority.MEDIUM,
) -> None:
    """
    Push a real-time notification to the user via WebSocket.

    This is the **canonical delivery function** — other services (e.g.
    ``alert_service``, Celery tasks) should call this instead of
    reaching into the NotificationsService internals.

    Does NOT persist anything; fire-and-forget delivery.  If the WebSocket
    connection is absent the notification is silently dropped (the user
    will see it via the next GET /alerts poll).
    """
    try:
        ws_service = get_websocket_service()
        alert_data = AlertData(
            alert_id=str(alert_id) if alert_id else "",
            title=title,
            message=message,
            priority=priority,
            symbol=symbol,
            alert_type=alert_type,
        )
        await ws_service.send_alert(str(user_id), alert_data)
        logger.debug(
            "Delivered WS notification to user=%s title=%s",
            user_id,
            title,
        )
    except Exception:
        # Delivery is best-effort; never crash the caller
        logger.warning(
            "Failed to deliver WS notification to user=%s",
            user_id,
            exc_info=True,
        )
