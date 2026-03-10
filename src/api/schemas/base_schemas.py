"""Base schemas, enums, and constrained types used across all domains."""

from datetime import UTC, datetime
from enum import StrEnum
from typing import Annotated, Any

from pydantic import BaseModel, ConfigDict, Field

# =============================================================================
# ENUMS
# =============================================================================


class OrderSide(StrEnum):
    """Trade order side."""

    BUY = "buy"
    SELL = "sell"


class OrderType(StrEnum):
    """Trade order type."""

    MARKET = "market"
    LIMIT = "limit"
    STOP = "stop"
    STOP_LIMIT = "stop_limit"


class TimeInForce(StrEnum):
    """Order time in force."""

    DAY = "day"
    GTC = "gtc"
    IOC = "ioc"
    FOK = "fok"


class AnalysisType(StrEnum):
    """Type of analysis to run."""

    FUNDAMENTAL = "fundamental"
    TECHNICAL = "technical"
    SENTIMENT = "sentiment"
    COMPREHENSIVE = "comprehensive"


class RiskLevel(StrEnum):
    """Risk tolerance level."""

    CONSERVATIVE = "conservative"
    MODERATE = "moderate"
    AGGRESSIVE = "aggressive"


class SubscriptionTier(StrEnum):
    """Subscription tiers — must match subscription_tiers.name in DB."""

    FREE = "free"
    STARTER = "starter"
    PROFESSIONAL = "professional"


# =============================================================================
# BASE MODELS
# =============================================================================


class BaseSchema(BaseModel):
    """Base schema with common configuration."""

    model_config = ConfigDict(
        str_strip_whitespace=True,
        validate_assignment=True,
        extra="ignore",  # Silently drop extra fields (safe for responses from ORM)
        from_attributes=True,  # Allow ORM mode
    )


class StrictInputSchema(BaseModel):
    """Strict schema for request bodies — rejects unknown fields."""

    model_config = ConfigDict(
        str_strip_whitespace=True,
        validate_assignment=True,
        extra="forbid",
        from_attributes=True,
    )


# =============================================================================
# FINANCIAL VALIDATION TYPES
# =============================================================================

Ticker = Annotated[
    str,
    Field(
        min_length=1,
        max_length=10,
        pattern=r"^[A-Z]{1,5}(\.[A-Z])?$",
        description="Stock ticker symbol (e.g., AAPL, BRK.B)",
    ),
]

InvestmentAmount = Annotated[
    float, Field(gt=0, le=100_000_000, description="Investment amount in USD ($0.01 - $100M)")
]

Percentage = Annotated[float, Field(ge=0, le=100, description="Percentage value (0-100)")]

RiskScore = Annotated[int, Field(ge=1, le=10, description="Risk tolerance score (1-10)")]

PortfolioSize = Annotated[int, Field(ge=1, le=100, description="Number of holdings (1-100)")]


# =============================================================================
# PAGINATION SCHEMAS
# =============================================================================


class PaginationParams(BaseSchema):
    """Pagination parameters."""

    page: int = Field(default=1, ge=1)
    page_size: int = Field(default=20, ge=1, le=100)
    sort_by: str | None = None
    sort_desc: bool = False


class PaginatedResponse(BaseSchema):
    """Generic paginated response."""

    items: list[Any]
    total: int
    page: int
    page_size: int
    total_pages: int
    has_next: bool
    has_prev: bool


# =============================================================================
# ERROR SCHEMAS
# =============================================================================


class ValidationFieldError(BaseSchema):
    """Single field-level validation error."""

    field: str
    message: str
    type: str = "value_error"


class ErrorResponse(BaseSchema):
    """Unified error response envelope.

    Every error returned by the API follows this shape::

        {
            "error": "not_found",
            "message": "Portfolio 42 not found",
            "component": "validation | auth | billing | compliance | not_found | rate_limit | trading | service | request | unknown",
            "request_id": "a1b2c3d4e5f6",
            "timestamp": "2025-01-30T12:00:00+00:00",
            "details": { ... }          // component-specific, optional
        }
    """

    error: str
    message: str
    component: str
    request_id: str | None = None
    timestamp: datetime = Field(default_factory=lambda: datetime.now(UTC))
    details: dict[str, Any] | None = None

    model_config = ConfigDict(
        str_strip_whitespace=True,
        extra="allow",
        from_attributes=True,
    )


# =============================================================================
# GENERIC RESPONSE SCHEMAS
# =============================================================================


class MessageResponse(BaseSchema):
    """Simple message-only response used across many endpoints."""

    message: str


class MessageWithBackupCodesResponse(BaseSchema):
    """Message response that also returns 2FA backup codes."""

    message: str
    backup_codes: list[str]


class ServiceInfoResponse(BaseSchema):
    """Response for the /info endpoint."""

    service: str
    version: str
    environment: str
    python_version: str
    startup_time: str | None = None
    features: dict[str, bool]
    limits: dict[str, int]


# =============================================================================
# HEALTH & STATUS SCHEMAS
# =============================================================================


class HealthCheckResponse(BaseSchema):
    """Health check response."""

    status: str
    version: str
    timestamp: datetime
    database: str
    cache: str
    uptime_seconds: float | None = None


class IntegrationStatus(BaseSchema):
    """Integration status response."""

    name: str
    status: str  # healthy, degraded, unhealthy
    version: str | None = None
    latest_version: str | None = None
    update_available: bool = False
    last_checked: datetime
    response_time_ms: float | None = None
    error: str | None = None


class IntegrationReportResponse(BaseSchema):
    """Full integration monitoring report."""

    report_time: datetime
    integrations: list[IntegrationStatus]
    packages: list[IntegrationStatus]
    overall_health: str
    recommendations: list[str] = Field(default_factory=list)


# =============================================================================
# WEBHOOK SCHEMAS
# =============================================================================


class StripeWebhookEvent(BaseSchema):
    """Stripe webhook event payload."""

    id: str
    type: str
    data: dict[str, Any]
    created: int
    livemode: bool

    model_config = ConfigDict(extra="allow")
