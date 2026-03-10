"""Strategy schemas."""

from datetime import datetime

from pydantic import ConfigDict, Field, model_validator

from src.api.schemas.base_schemas import BaseSchema, RiskLevel, StrictInputSchema


class StrategyScreeningCriteria(BaseSchema):
    """Screening criteria for a strategy."""

    metric: str = Field(..., min_length=1, max_length=50)
    operator: str = Field(..., pattern=r"^(>|>=|<|<=|==|!=|between)$")
    value: float
    value_max: float | None = None  # For 'between' operator

    @model_validator(mode="after")
    def validate_between(self) -> "StrategyScreeningCriteria":
        if self.operator == "between" and self.value_max is None:
            raise ValueError("value_max required for 'between' operator")
        return self


class StrategyCreateRequest(StrictInputSchema):
    """Request to create an investment strategy."""

    name: str = Field(..., min_length=3, max_length=100)
    description: str | None = Field(None, max_length=1000)
    category: str = Field(..., min_length=1, max_length=50)
    risk_level: RiskLevel
    min_investment: float = Field(default=1000, ge=0, le=100_000_000)
    criteria: list[StrategyScreeningCriteria] = Field(default_factory=list)
    universes: list[str] = Field(default_factory=lambda: ["sp500"])


class StrategyResponse(BaseSchema):
    """Response for an investment strategy."""

    id: int
    name: str
    description: str | None = None
    category: str
    risk_level: str
    min_investment: float
    matching_stocks_count: int | None = None
    avg_return_1y: float | None = None
    is_public: bool
    created_at: datetime


class StrategyCategoriesResponse(BaseSchema):
    """Response for GET /strategies/categories."""

    categories: list[dict[str, object]]


class StrategySubscriptionsResponse(BaseSchema):
    """Response for GET /strategies/me/subscriptions."""

    preferences: object = None
    subscriptions: list[object] = []
    count: int = 0
    note: str | None = None

    model_config = ConfigDict(extra="allow")


class StrategySubscribeResponse(BaseSchema):
    """Response for POST /strategies/subscribe."""

    message: str
    strategy_id: str
    strategy_name: str
    capital_requested: float
    note: str | None = None


class StrategyCreateResponse(BaseSchema):
    """Response for POST /strategies/create."""

    message: str
    strategy_id: str
    name: str
    credits_used: int | float = 0
    credits_remaining: int | float = 0
