"""Trade order schemas."""

from datetime import datetime

from pydantic import ConfigDict, Field, field_validator, model_validator

from src.api.schemas.base_schemas import (
    BaseSchema,
    OrderSide,
    OrderType,
    StrictInputSchema,
    TimeInForce,
)


class TradeOrderRequest(StrictInputSchema):
    """Request schema for placing a trade order."""

    ticker: str = Field(..., min_length=1, max_length=10, description="Stock ticker")
    side: OrderSide
    quantity: float = Field(..., gt=0, le=1_000_000, description="Number of shares")
    order_type: OrderType = OrderType.MARKET
    limit_price: float | None = Field(None, gt=0, le=1_000_000)
    stop_price: float | None = Field(None, gt=0, le=1_000_000)
    time_in_force: TimeInForce = TimeInForce.DAY

    @field_validator("ticker")
    @classmethod
    def validate_ticker(cls, v: str) -> str:
        """Normalize ticker to uppercase."""
        return v.strip().upper()

    @model_validator(mode="after")
    def validate_prices(self) -> "TradeOrderRequest":
        """Validate limit/stop prices based on order type."""
        if self.order_type == OrderType.LIMIT and self.limit_price is None:
            raise ValueError("Limit price required for limit orders")
        if self.order_type == OrderType.STOP and self.stop_price is None:
            raise ValueError("Stop price required for stop orders")
        if self.order_type == OrderType.STOP_LIMIT:
            if self.limit_price is None or self.stop_price is None:
                raise ValueError("Both limit and stop prices required for stop-limit orders")
        return self


class TradeOrderResponse(BaseSchema):
    """Response schema for a trade order."""

    order_id: str
    ticker: str
    side: OrderSide
    quantity: float
    order_type: OrderType
    status: str
    submitted_at: datetime
    filled_qty: float | None = None
    filled_avg_price: float | None = None

    model_config = ConfigDict(extra="allow")


class OrderCreateResponse(BaseSchema):
    """Response for POST /trading/orders."""

    order_id: str
    broker_order_id: str | None = None
    symbol: str
    side: str
    quantity: float
    order_type: str
    status: str
    is_paper: bool
    filled_quantity: float = 0
    filled_price: float | None = None
    credits_used: int | float = 0


class OrderDetailResponse(BaseSchema):
    """Response for GET /trading/orders/{id}."""

    id: str
    broker_order_id: str | None = None
    symbol: str
    side: str
    order_type: str
    quantity: float
    limit_price: float | None = None
    stop_price: float | None = None
    time_in_force: str | None = None
    status: str
    is_paper: bool
    extended_hours: bool | None = None
    filled_quantity: float = 0
    filled_price: float | None = None
    created_at: str | None = None
    executed_at: str | None = None
    client_order_id: str | None = None


class OrderCancelResponse(BaseSchema):
    """Response for DELETE /trading/orders/{id}."""

    message: str
    order_id: str
    status: str


class PositionsResponse(BaseSchema):
    """Response for GET /trading/positions."""

    positions: list[dict[str, object]]
    count: int
