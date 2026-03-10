"""
Broker Adapter Interface & Implementations (§3 SnapTrade Broker Integration)

Provides an abstract broker interface with concrete adapters:
- SnapTradeAdapter  (20+ brokerages via SnapTrade aggregator)
- PaperTradingAdapter  (built-in simulator)
- BrokerAggregator     (priority routing + fallback)
"""

from __future__ import annotations

import asyncio
import logging
import time
from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


# ── Shared DTOs ──────────────────────────────────────────────────────────────


@dataclass
class AccountInfo:
    account_id: str
    status: str
    currency: str
    cash: float
    portfolio_value: float
    buying_power: float
    equity: float


@dataclass
class Position:
    symbol: str
    quantity: float
    side: str  # "long" | "short"
    market_value: float
    cost_basis: float
    unrealized_pnl: float
    unrealized_pnl_pct: float
    current_price: float
    avg_entry_price: float


@dataclass
class OrderRequest:
    symbol: str
    qty: float
    side: str  # "buy" | "sell" | "buy_to_open" | "buy_to_close" | "sell_to_open" | "sell_to_close"
    order_type: str  # "market" | "limit" | "stop" | "stop_limit"
    limit_price: float | None = None
    stop_price: float | None = None
    time_in_force: str = "day"
    # D2: Options
    asset_class: str = "equity"  # "equity" | "option" | "crypto"
    option_type: str | None = None  # "call" | "put"
    strike_price: float | None = None
    expiry_date: str | None = None  # "YYYY-MM-DD"
    # D4: Fractional shares
    fractional: bool = False


@dataclass
class OrderResponse:
    order_id: str
    status: str
    filled_qty: float = 0
    filled_price: float | None = None


@dataclass
class OrderRecord:
    order_id: str
    symbol: str
    side: str
    order_type: str
    qty: float
    filled_qty: float
    filled_price: float | None
    status: str
    submitted_at: str
    filled_at: str | None = None


@dataclass
class OrderImpact:
    """Pre-trade impact preview (§3 checked order flow)."""

    trade_id: str  # SnapTrade tradeId or internal ref
    symbol: str
    side: str
    qty: float
    estimated_price: float
    estimated_total: float  # price × qty
    estimated_commission: float
    currency: str = "USD"
    buying_power_before: float = 0
    buying_power_after: float = 0
    warnings: list[str] = field(default_factory=list)


# ── Abstract Interface ───────────────────────────────────────────────────────


class BrokerAdapter(ABC):
    """Abstract interface for broker integrations."""

    @abstractmethod
    async def get_account(self) -> AccountInfo: ...

    @abstractmethod
    async def get_positions(self) -> list[Position]: ...

    @abstractmethod
    async def place_order(self, order: OrderRequest) -> OrderResponse: ...

    async def get_order_impact(self, order: OrderRequest) -> OrderImpact:
        """Preview the impact of an order before execution (checked order flow)."""
        raise NotImplementedError("Adapter does not support order impact preview")

    async def execute_checked_order(self, trade_id: str) -> OrderResponse:
        """Execute a previously previewed order by its trade_id."""
        raise NotImplementedError("Adapter does not support checked order execution")

    @abstractmethod
    async def get_order_history(self, limit: int = 50) -> list[OrderRecord]: ...

    @abstractmethod
    async def cancel_order(self, order_id: str) -> bool: ...


# ── SnapTrade Adapter ────────────────────────────────────────────────────────


class SnapTradeAdapter(BrokerAdapter):
    """
    SnapTrade broker adapter — connects to 20+ brokerages via
    the SnapTrade API (https://docs.snaptrade.com).
    """

    BASE_URL = "https://api.snaptrade.com/api/v1"

    def __init__(self, client_id: str, consumer_key: str, user_id: str, user_secret: str):
        self.client_id = client_id
        self.consumer_key = consumer_key
        self.user_id = user_id
        self.user_secret = user_secret
        # E2-5: Track rate-limit headers from SnapTrade
        self._rate_limit_remaining: int | None = None
        self._rate_limit_reset: float = 0  # epoch when limit resets

    # ── helpers ──

    def _build_auth(
        self,
        api_path: str,
        extra_params: dict[str, str] | None = None,
        body: dict | None = None,
    ) -> tuple[dict[str, str], dict[str, str]]:
        """Build SnapTrade auth headers + query params for a request.

        Returns (headers, query_params).
        """
        from src.utils.snaptrade_auth import snaptrade_request_auth

        user_params = {"userId": self.user_id, "userSecret": self.user_secret}
        if extra_params:
            user_params.update(extra_params)
        return snaptrade_request_auth(
            self.client_id,
            self.consumer_key,
            api_path,
            extra_params=user_params,
            body=body,
        )

    async def _request(
        self,
        method: str,
        path: str,
        *,
        _max_retries: int = 3,
        _base_delay: float = 1.0,
        **kwargs,
    ) -> Any:
        """
        Make an HTTP request to SnapTrade with:
        - E2-2: Exponential backoff with jitter on 429/5xx errors
        - E2-5: X-RateLimit-Remaining header respect (pre-emptive wait)
        """
        import random

        import httpx

        from src.core.http_client import get_http_client

        url = f"{self.BASE_URL}{path}"
        api_path = f"/api/v1{path}"
        extra_params = kwargs.pop("params", {})
        body = kwargs.get("json", None)

        # Compute per-request signature (includes path, query & body)
        headers, params = self._build_auth(api_path, extra_params=extra_params, body=body)

        # E2-5: If we know we're rate-limited, wait before sending
        if self._rate_limit_remaining is not None and self._rate_limit_remaining <= 1:
            wait = max(0, self._rate_limit_reset - time.time())
            if wait > 0:
                logger.info(f"SnapTrade rate limit near zero — waiting {wait:.1f}s")
                await asyncio.sleep(min(wait, 60))

        last_exc: Exception | None = None
        client = get_http_client()

        for attempt in range(_max_retries + 1):
            try:
                resp = await client.request(
                    method, url, headers=headers, params=params, timeout=15, **kwargs
                )

                # E2-5: Read rate-limit headers
                rl_remaining = resp.headers.get("X-RateLimit-Remaining")
                rl_reset = resp.headers.get("X-RateLimit-Reset")
                if rl_remaining is not None:
                    try:
                        self._rate_limit_remaining = int(rl_remaining)
                    except ValueError as e:
                        logger.debug(
                            "Failed to parse X-RateLimit-Remaining header '%s': %s", rl_remaining, e
                        )
                if rl_reset is not None:
                    try:
                        self._rate_limit_reset = float(rl_reset)
                    except ValueError as e:
                        logger.debug(
                            "Failed to parse X-RateLimit-Reset header '%s': %s", rl_reset, e
                        )

                # E2-2: Retry on 429 (Too Many Requests) or 5xx
                if resp.status_code == 429 or resp.status_code >= 500:
                    retry_after = resp.headers.get("Retry-After")
                    if retry_after and attempt < _max_retries:
                        delay = float(retry_after)
                    elif attempt < _max_retries:
                        delay = _base_delay * (2**attempt) + random.uniform(0, 1)
                    else:
                        resp.raise_for_status()  # last attempt — raise

                    logger.warning(
                        f"SnapTrade {method} {path} returned {resp.status_code}, "
                        f"retrying in {delay:.1f}s (attempt {attempt + 1}/{_max_retries})"
                    )
                    await asyncio.sleep(delay)
                    continue

                resp.raise_for_status()
                return resp.json()

            except httpx.ConnectError as e:
                last_exc = e
                if attempt < _max_retries:
                    delay = _base_delay * (2**attempt) + random.uniform(0, 1)
                    logger.warning(
                        f"SnapTrade connection error on {path}, retrying in {delay:.1f}s: {e}"
                    )
                    await asyncio.sleep(delay)
                else:
                    raise

        raise last_exc or RuntimeError("SnapTrade request failed after retries")

    # ── interface ──

    async def get_account(self) -> AccountInfo:
        data = await self._request("GET", "/accounts")
        if not data:
            raise RuntimeError("No accounts returned from SnapTrade")
        acct = data[0] if isinstance(data, list) else data
        bal = acct.get("balance", {}) if isinstance(acct.get("balance"), dict) else {}
        return AccountInfo(
            account_id=str(acct.get("id", "")),
            status="active",
            currency=bal.get("currency", "USD"),
            cash=float(bal.get("cash", 0)),
            portfolio_value=float(bal.get("total", {}).get("value", 0))
            if isinstance(bal.get("total"), dict)
            else 0,
            buying_power=float(bal.get("buying_power", {}).get("value", 0))
            if isinstance(bal.get("buying_power"), dict)
            else 0,
            equity=float(bal.get("total", {}).get("value", 0))
            if isinstance(bal.get("total"), dict)
            else 0,
        )

    async def get_positions(self) -> list[Position]:
        data = await self._request("GET", "/holdings")
        positions: list[Position] = []
        holdings = data if isinstance(data, list) else data.get("positions", [])
        for h in holdings:
            sym = h.get("symbol", {})
            ticker = sym.get("symbol", "") if isinstance(sym, dict) else str(sym)
            qty = float(h.get("units", 0))
            price = float(h.get("price", 0))
            avg = float(h.get("average_purchase_price", price))
            mv = qty * price
            cb = qty * avg
            positions.append(
                Position(
                    symbol=ticker,
                    quantity=qty,
                    side="long" if qty > 0 else "short",
                    market_value=mv,
                    cost_basis=cb,
                    unrealized_pnl=mv - cb,
                    unrealized_pnl_pct=((mv - cb) / cb * 100) if cb else 0,
                    current_price=price,
                    avg_entry_price=avg,
                )
            )
        return positions

    async def get_order_impact(self, order: OrderRequest) -> OrderImpact:
        """Call SnapTrade's getOrderImpact endpoint for a pre-trade preview."""
        body: dict[str, Any] = {
            "action": order.side.upper(),
            "order_type": order.order_type.capitalize(),
            "time_in_force": order.time_in_force.upper(),
            "universal_symbol_id": order.symbol,
            "units": order.qty,
        }
        if order.limit_price:
            body["price"] = order.limit_price
        if order.stop_price:
            body["stop"] = order.stop_price
        if order.asset_class == "option" and order.option_type:
            body["option_type"] = order.option_type
            if order.strike_price:
                body["strike"] = order.strike_price
            if order.expiry_date:
                body["expiry_date"] = order.expiry_date

        try:
            data = await self._request("POST", "/trade/impact", json=body)
        except Exception as e:
            logger.warning(f"SnapTrade impact endpoint failed, computing locally: {e}")
            # Fallback: estimate locally from a simple quote
            return await self._estimate_impact_locally(order)

        trade = data.get("trade", data)
        impact = data.get("combined_remaining_balance", data.get("impact", {}))

        return OrderImpact(
            trade_id=str(trade.get("id", "")),
            symbol=order.symbol,
            side=order.side,
            qty=order.qty,
            estimated_price=float(trade.get("price", order.limit_price or 0)),
            estimated_total=float(impact.get("amount", order.qty * float(trade.get("price", 0)))),
            estimated_commission=float(impact.get("commission", 0)),
            currency=str(impact.get("currency", "USD")),
            buying_power_before=float(data.get("buying_power_before", 0)),
            buying_power_after=float(data.get("buying_power_after", 0)),
            warnings=[w for w in data.get("warnings", []) if isinstance(w, str)],
        )

    async def _estimate_impact_locally(self, order: OrderRequest) -> OrderImpact:
        """Fallback impact estimation when the SnapTrade impact endpoint is unavailable."""
        import uuid

        price = float(order.limit_price) if order.limit_price else 0
        # Try to get a real price from a quote
        if not price:
            try:
                data = await self._request(
                    "GET", "/marketData/quotes", params={"symbols": order.symbol}
                )
                if data and isinstance(data, list):
                    price = float(data[0].get("last_trade_price", 0))
            except Exception as e:
                logger.debug(
                    "Failed to fetch quote for local impact estimation of %s: %s", order.symbol, e
                )

        total = round(order.qty * price, 2)
        return OrderImpact(
            trade_id=f"local-{uuid.uuid4().hex[:12]}",
            symbol=order.symbol,
            side=order.side,
            qty=order.qty,
            estimated_price=price,
            estimated_total=total,
            estimated_commission=0,
            warnings=["Impact estimated locally — actual values may differ"]
            if price
            else ["Could not obtain a current quote — review carefully"],
        )

    async def execute_checked_order(self, trade_id: str) -> OrderResponse:
        """Execute a previously previewed order by its SnapTrade tradeId."""
        if trade_id.startswith("local-"):
            # Was a local fallback — can't use checked flow, raise
            raise RuntimeError(
                "Cannot execute checked order for locally-estimated impact. "
                "Use place_order() instead."
            )

        data = await self._request("POST", f"/trade/{trade_id}")
        return OrderResponse(
            order_id=str(data.get("brokerage_order_id", "")),
            status=data.get("status", "pending"),
            filled_qty=float(data.get("filled_quantity", 0)),
            filled_price=float(data.get("execution_price"))
            if data.get("execution_price")
            else None,
        )

    async def place_order(self, order: OrderRequest) -> OrderResponse:
        body: dict[str, Any] = {
            "action": order.side.upper(),
            "order_type": order.order_type.capitalize(),
            "time_in_force": order.time_in_force.upper(),
            "universal_symbol_id": order.symbol,
            "units": order.qty,
        }
        if order.limit_price:
            body["price"] = order.limit_price
        if order.stop_price:
            body["stop"] = order.stop_price
        # D2: Options — SnapTrade uses options chain endpoint
        if order.asset_class == "option" and order.option_type:
            body["option_type"] = order.option_type
            if order.strike_price:
                body["strike"] = order.strike_price
            if order.expiry_date:
                body["expiry_date"] = order.expiry_date
        # D4: Fractional shares
        if order.fractional:
            body["notional_value"] = None  # SnapTrade may use units as fractional

        data = await self._request("POST", "/trade/place", json=body)
        return OrderResponse(
            order_id=str(data.get("brokerage_order_id", "")),
            status=data.get("status", "pending"),
            filled_qty=float(data.get("filled_quantity", 0)),
            filled_price=float(data.get("execution_price"))
            if data.get("execution_price")
            else None,
        )

    async def get_order_history(self, limit: int = 50) -> list[OrderRecord]:
        data = await self._request("GET", "/activities", params={"type": "TRADE"})
        records: list[OrderRecord] = []
        items = data if isinstance(data, list) else []
        for item in items[:limit]:
            records.append(
                OrderRecord(
                    order_id=str(item.get("id", "")),
                    symbol=str(item.get("symbol", "")),
                    side=item.get("action", "buy").lower(),
                    order_type=item.get("type", "market").lower(),
                    qty=float(item.get("units", 0)),
                    filled_qty=float(item.get("units", 0)),
                    filled_price=float(item.get("price", 0)),
                    status="filled",
                    submitted_at=str(item.get("trade_date", "")),
                )
            )
        return records

    async def cancel_order(self, order_id: str) -> bool:
        try:
            await self._request("POST", "/trade/cancel", json={"brokerage_order_id": order_id})
            return True
        except Exception as e:
            logger.error(f"SnapTrade cancel failed: {e}")
            return False


# ── Broker Aggregator ────────────────────────────────────────────────────────


class BrokerAggregator:
    """
    Routes requests to the appropriate adapter with fallback logic.

    Priority:
    1. SnapTrade (if connected and healthy)
    2. Paper Trading (always available)
    """

    def __init__(self, db_session):
        self.db = db_session

    def get_adapter(self, user_id: int, *, force_paper: bool = False) -> BrokerAdapter:
        from src.config.settings import config
        from src.database.broker_models import BrokerConnection, BrokerProvider, ConnectionStatus

        # Allow callers (or env kill-switch) to force paper mode
        if force_paper or not config.LIVE_TRADING_ENABLED:
            from src.services.paper_trading_engine import PaperTradingAdapter

            return PaperTradingAdapter(user_id=user_id, db=self.db)

        # 1. Check for active SnapTrade connection
        snap = (
            self.db.query(BrokerConnection)
            .filter(
                BrokerConnection.user_id == user_id,
                BrokerConnection.provider == BrokerProvider.SNAPTRADE,
                BrokerConnection.is_active.is_(True),
                BrokerConnection.connection_status == ConnectionStatus.CONNECTED,
            )
            .first()
        )
        if snap and snap.provider_user_id and snap.provider_user_secret:
            from src.utils.crypto import decrypt_broker_secret

            return SnapTradeAdapter(
                client_id=config.SNAPTRADE_CLIENT_ID,
                consumer_key=config.SNAPTRADE_CONSUMER_KEY,
                user_id=snap.provider_user_id,
                user_secret=decrypt_broker_secret(snap.provider_user_secret),
            )

        # 2. Paper trading (always available as fallback)
        from src.services.paper_trading_engine import PaperTradingAdapter

        return PaperTradingAdapter(user_id=user_id, db=self.db)
