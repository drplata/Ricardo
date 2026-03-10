"""Portfolio schemas."""

from datetime import datetime
from typing import Any

from pydantic import ConfigDict, Field, field_validator, model_validator

from src.api.schemas.base_schemas import BaseSchema, StrictInputSchema


class PortfolioAllocation(BaseSchema):
    """Single allocation in a portfolio."""

    ticker: str = Field(..., min_length=1, max_length=10)
    weight: float = Field(..., ge=0, le=100, description="Allocation weight (%)")
    target_amount: float | None = Field(None, ge=0)

    @field_validator("ticker")
    @classmethod
    def validate_ticker(cls, v: str) -> str:
        return v.strip().upper()


class PortfolioCreateRequest(StrictInputSchema):
    """Request to create a new portfolio."""

    name: str = Field(..., min_length=1, max_length=100)
    description: str | None = Field(None, max_length=500)
    initial_investment: float = Field(..., gt=0, le=100_000_000)
    risk_tolerance: int = Field(..., ge=1, le=10)
    target_allocations: list[PortfolioAllocation] = Field(default_factory=list)
    strategy_id: int | None = None

    @model_validator(mode="after")
    def validate_allocations(self) -> "PortfolioCreateRequest":
        """Ensure allocations sum to 100% if provided."""
        if self.target_allocations:
            total_weight = sum(a.weight for a in self.target_allocations)
            if abs(total_weight - 100) > 0.01:
                raise ValueError(f"Allocation weights must sum to 100% (got {total_weight:.2f}%)")
        return self


class PortfolioHolding(BaseSchema):
    """A single holding in a portfolio."""

    ticker: str
    quantity: float
    avg_cost: float
    current_price: float | None = None
    market_value: float | None = None
    unrealized_pnl: float | None = None
    unrealized_pnl_pct: float | None = None
    weight: float | None = None


class PortfolioResponse(BaseSchema):
    """Response schema for portfolio data."""

    id: int
    name: str
    description: str | None = None
    total_value: float
    cash_balance: float
    invested_value: float
    total_pnl: float
    total_pnl_pct: float
    holdings: list[PortfolioHolding] = Field(default_factory=list)
    is_active: bool
    created_at: datetime
    updated_at: datetime | None = None

    model_config = ConfigDict(extra="allow")


class PortfolioPositionsResponse(BaseSchema):
    """Response for GET /portfolios/{id}/positions."""

    positions: list[dict[str, Any]]
    count: int

    model_config = ConfigDict(extra="allow")


class PortfolioPositionAddResponse(BaseSchema):
    """Response for POST /portfolios/{id}/positions."""

    message: str
    position: dict[str, Any]


class PortfolioPositionRemoveResponse(BaseSchema):
    """Response for DELETE /portfolios/{id}/positions/{symbol}."""

    message: str
    realized_pnl: float = 0


class UnifiedPositionResponse(BaseSchema):
    """A single position from the relational investments table."""

    id: int
    portfolio_id: int
    portfolio_name: str | None = None
    ticker: str
    company_name: str | None = None
    quantity: float
    purchase_price: float
    avg_cost: float | None = None
    current_price: float | None = None
    current_value: float | None = None
    cost_basis: float | None = None
    unrealized_pnl: float | None = None
    realized_pnl: float | None = None
    weight: float | None = None
    target_weight: float | None = None
    source: str = "manual"
    side: str = "long"
    is_paper: bool = True
    strategy_id: int | None = None
    rl_model_id: str | None = None
    notes: str | None = None
    created_at: str | None = None


class UnifiedPositionListResponse(BaseSchema):
    """Response for GET /positions (flat list across all portfolios)."""

    positions: list[UnifiedPositionResponse]
    count: int


class BundlePositionsRequest(BaseSchema):
    """Request for POST /positions/bundle."""

    name: str
    description: str | None = None
    position_ids: list[int]


class BundlePositionsResponse(BaseSchema):
    """Response for POST /positions/bundle."""

    message: str
    portfolio_id: int
    portfolio_name: str
    positions_moved: int


class PortfolioAnalysisWrapperResponse(BaseSchema):
    """Response for GET /portfolios/{id}/analysis."""

    portfolio_id: str
    analysis: dict[str, Any] | None = None
    message: str | None = None
    credits_used: int | float = 0

    model_config = ConfigDict(extra="allow")


class PortfolioPerformanceResponse(BaseSchema):
    """Response for GET /portfolios/{id}/performance."""

    portfolio_id: str
    period: str | None = None
    capital: float = 0
    current_value: float = 0
    total_return: float = 0
    total_return_percent: float = 0
    positions: list[dict[str, Any]] = []
    generated_at: str | None = None

    model_config = ConfigDict(extra="allow")


class RebalanceAnalysisResponse(BaseSchema):
    """Response for GET /portfolios/{id}/rebalance/analysis."""

    portfolio_id: int
    needs_rebalance: bool
    max_drift: float
    total_trade_value: float
    actions: list[dict[str, Any]]
    analyzed_at: str


class RebalanceSuggestionsResponse(BaseSchema):
    """Response for POST /portfolios/{id}/rebalance."""

    model_config = ConfigDict(extra="allow")
