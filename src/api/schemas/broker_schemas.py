"""Broker & Trading schemas — extracted from routes/broker.py."""

from pydantic import BaseModel, Field


class BrokerConnectIn(BaseModel):
    provider: str = Field("snaptrade", pattern="^(snaptrade|paper)$")
    brokerage_name: str | None = None


class BrokerOrderIn(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=10)
    side: str = Field(
        ..., pattern="^(buy|sell|buy_to_open|buy_to_close|sell_to_open|sell_to_close)$"
    )
    quantity: float = Field(..., gt=0)
    order_type: str = Field("market", pattern="^(market|limit|stop|stop_limit)$")
    limit_price: float | None = Field(None, gt=0)
    stop_price: float | None = Field(None, gt=0)
    time_in_force: str = Field("day", pattern="^(day|gtc|ioc|fok)$")
    # Options fields (D2)
    asset_class: str = Field("equity", pattern="^(equity|option|crypto)$")
    option_type: str | None = Field(None, pattern="^(call|put)$")
    strike_price: float | None = Field(None, gt=0)
    expiry_date: str | None = Field(None, description="YYYY-MM-DD")
    # Fractional flag (D4)
    fractional: bool = Field(False, description="Allow fractional share quantities")
    # Trading mode override — allows the frontend toggle to force paper mode
    mode: str | None = Field(None, pattern="^(paper|live)$", description="Override trading mode")


class CallbackConfirmIn(BaseModel):
    authorization_id: str = Field(..., description="authorizationId from SnapTrade callback")


class CheckedOrderIn(BaseModel):
    trade_id: str = Field(..., min_length=1, description="Trade ID from impact preview")
    symbol: str = Field(..., min_length=1, max_length=10)
    side: str = Field(..., pattern="^(buy|sell)$")
    quantity: float = Field(..., gt=0)
    estimated_total: float = Field(0, ge=0, description="Estimated total from impact for audit")
    portfolio_id: int | None = None
    # Trading mode override — allows the frontend toggle to force paper mode
    mode: str | None = Field(None, pattern="^(paper|live)$", description="Override trading mode")


class BatchOrderItem(BaseModel):
    symbol: str = Field(..., min_length=1, max_length=10)
    side: str = Field(..., pattern="^(buy|sell)$")
    quantity: float = Field(..., gt=0)
    order_type: str = Field("market", pattern="^(market|limit|stop|stop_limit)$")
    limit_price: float | None = None


class BatchOrderRequest(BaseModel):
    portfolio_id: int
    orders: list[BatchOrderItem] = Field(..., min_length=1, max_length=50)


class RebalancePrefsIn(BaseModel):
    mode: str = Field("manual", pattern="^(manual|semi_auto|full_auto)$")
    frequency: str = Field("weekly", pattern="^(daily|weekly|monthly|off)$")
    drift_threshold: float = Field(0.05, ge=0.01, le=0.20)
    unsuitable_action: str = Field("ask", pattern="^(ask|auto_substitute|sell_to_cash)$")
    event_triggers: dict | None = None
    max_trade_size: float | None = Field(None, gt=0)
    excluded_sectors: list[str] | None = None
    is_active: bool | None = None
