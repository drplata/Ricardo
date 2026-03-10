"""Standardized machine-readable error codes for API responses.

Every error code is a stable, machine-readable string that the frontend can
``switch`` on to show contextual UI (e.g. redirect to login, show upgrade
prompt, highlight an invalid field).

Usage::

    from src.api.error_codes import AppError, ErrorCode

    raise AppError(ErrorCode.AUTH_TOKEN_EXPIRED, "Your session has expired", status_code=401)
    raise AppError(ErrorCode.RESOURCE_NOT_FOUND, "Portfolio not found", status_code=404)

The response body produced is::

    {
        "message": "Your session has expired",
        "error_code": "AUTH_TOKEN_EXPIRED"
    }

For routes that have not yet been migrated, the existing ``HTTPException``
catch-all in ``error_responses.py`` still produces a unified envelope — but
without an ``error_code`` field.  Migrate incrementally by replacing
``raise HTTPException(...)`` with ``raise AppError(...)`` in each route module.
"""

from enum import StrEnum

from fastapi import HTTPException


class ErrorCode(StrEnum):
    """Machine-readable error codes returned in API error responses."""

    # Authentication & Authorization
    AUTH_INVALID_CREDENTIALS = "AUTH_INVALID_CREDENTIALS"
    AUTH_TOKEN_EXPIRED = "AUTH_TOKEN_EXPIRED"
    AUTH_TOKEN_INVALID = "AUTH_TOKEN_INVALID"
    AUTH_INSUFFICIENT_PERMISSIONS = "AUTH_INSUFFICIENT_PERMISSIONS"
    AUTH_ACCOUNT_LOCKED = "AUTH_ACCOUNT_LOCKED"
    AUTH_EMAIL_NOT_VERIFIED = "AUTH_EMAIL_NOT_VERIFIED"
    AUTH_2FA_REQUIRED = "AUTH_2FA_REQUIRED"
    AUTH_2FA_INVALID_CODE = "AUTH_2FA_INVALID_CODE"

    # Resource errors
    RESOURCE_NOT_FOUND = "RESOURCE_NOT_FOUND"
    RESOURCE_ALREADY_EXISTS = "RESOURCE_ALREADY_EXISTS"
    RESOURCE_CONFLICT = "RESOURCE_CONFLICT"

    # Validation
    VALIDATION_ERROR = "VALIDATION_ERROR"
    VALIDATION_INVALID_TICKER = "VALIDATION_INVALID_TICKER"
    VALIDATION_INVALID_QUANTITY = "VALIDATION_INVALID_QUANTITY"

    # Rate limiting
    RATE_LIMIT_EXCEEDED = "RATE_LIMIT_EXCEEDED"

    # External services
    EXTERNAL_SERVICE_UNAVAILABLE = "EXTERNAL_SERVICE_UNAVAILABLE"
    EXTERNAL_DATA_PROVIDER_ERROR = "EXTERNAL_DATA_PROVIDER_ERROR"
    EXTERNAL_AI_PROVIDER_ERROR = "EXTERNAL_AI_PROVIDER_ERROR"
    EXTERNAL_BROKER_ERROR = "EXTERNAL_BROKER_ERROR"

    # Billing
    BILLING_SUBSCRIPTION_REQUIRED = "BILLING_SUBSCRIPTION_REQUIRED"
    BILLING_INSUFFICIENT_CREDITS = "BILLING_INSUFFICIENT_CREDITS"
    BILLING_PAYMENT_FAILED = "BILLING_PAYMENT_FAILED"

    # Portfolio
    PORTFOLIO_LIMIT_EXCEEDED = "PORTFOLIO_LIMIT_EXCEEDED"
    PORTFOLIO_POSITION_NOT_FOUND = "PORTFOLIO_POSITION_NOT_FOUND"

    # Trading
    TRADING_INSUFFICIENT_BALANCE = "TRADING_INSUFFICIENT_BALANCE"
    TRADING_MARKET_CLOSED = "TRADING_MARKET_CLOSED"
    TRADING_ORDER_REJECTED = "TRADING_ORDER_REJECTED"

    # General
    INTERNAL_ERROR = "INTERNAL_ERROR"
    SERVICE_UNAVAILABLE = "SERVICE_UNAVAILABLE"


class AppError(HTTPException):
    """Application error with a machine-readable error code.

    Produces JSON responses in the format::

        {
            "message": "Human-readable message",
            "error_code": "MACHINE_READABLE_CODE"
        }
    """

    def __init__(
        self,
        error_code: ErrorCode,
        detail: str,
        status_code: int = 400,
        headers: dict[str, str] | None = None,
    ):
        super().__init__(
            status_code=status_code,
            detail={"message": detail, "error_code": error_code.value},
            headers=headers,
        )
        self.error_code = error_code
