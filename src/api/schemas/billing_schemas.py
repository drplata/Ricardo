"""Billing schemas."""

from typing import Any

from pydantic import ConfigDict

from src.api.schemas.base_schemas import BaseSchema


class BillingTiersResponse(BaseSchema):
    """Response for GET /billing/tiers."""

    tiers: list[dict[str, Any]]

    model_config = ConfigDict(extra="allow")


class BillingSubscriptionActionResponse(BaseSchema):
    """Response for POST /billing/subscription and /subscription/cancel."""

    message: str | None = None
    status: str | None = None
    checkout_url: str | None = None
    subscription_id: str | None = None
    effective_date: str | None = None

    model_config = ConfigDict(extra="allow")


class CreditsPurchaseResponse(BaseSchema):
    """Response for POST /billing/credits/purchase."""

    client_secret: str | None = None
    credits: int | None = None
    price: float | None = None

    model_config = ConfigDict(extra="allow")


class CreditsCostsResponse(BaseSchema):
    """Response for GET /billing/credits/costs."""

    categories: dict[str, Any]
    category_info: dict[str, Any] | None = None

    model_config = ConfigDict(extra="allow")


class BillingUsageResponse(BaseSchema):
    """Response for GET /billing/usage."""

    usage: list[dict[str, Any]]
    period: dict[str, Any] | None = None
    total_credits_used: float | None = None

    model_config = ConfigDict(extra="allow")


class InvoiceListResponse(BaseSchema):
    """Response for GET /billing/invoices."""

    invoices: list[dict[str, Any]]
    count: int


class InvoiceDetailResponse(BaseSchema):
    """Response for GET /billing/invoices/{id}."""

    id: str | None = None
    number: str | None = None
    date: str | None = None
    amount: float | None = None
    status: str | None = None

    model_config = ConfigDict(extra="allow")
