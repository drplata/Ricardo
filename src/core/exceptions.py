"""
Custom exception hierarchy for Strategy Investor.

All application-specific exceptions inherit from ``AppError``,
which itself is a plain ``Exception``.  This allows callers to
catch broad categories (``AppError``) or specific sub-types
(``ExternalServiceError``, ``ValidationError``, …) depending on
the recovery strategy needed.

Usage::

    from src.core.exceptions import NotFoundError, ExternalServiceError

    raise NotFoundError("Ticker", "INVALID")
    raise ExternalServiceError("FMP", original_error)
"""

from __future__ import annotations


class AppError(Exception):
    """Base exception for all application-level errors."""

    def __init__(
        self, message: str = "An application error occurred", *, code: str | None = None
    ) -> None:
        self.message = message
        self.code = code
        super().__init__(message)


# ── Validation / Input Errors ────────────────────────────────────────


class ValidationError(AppError):
    """Raised when user input or data fails validation rules."""

    def __init__(self, message: str = "Validation failed", *, field: str | None = None) -> None:
        self.field = field
        super().__init__(message, code="VALIDATION_ERROR")


class InsufficientCreditsError(AppError):
    """Raised when a user lacks credits for a billed operation."""

    def __init__(self, required: int, available: int) -> None:
        self.required = required
        self.available = available
        super().__init__(
            f"Insufficient credits: need {required}, have {available}",
            code="INSUFFICIENT_CREDITS",
        )


# ── Not-Found Errors ────────────────────────────────────────────────


class NotFoundError(AppError):
    """Raised when a requested resource does not exist."""

    def __init__(self, resource: str, identifier: str | int | None = None) -> None:
        self.resource = resource
        self.identifier = identifier
        detail = f"{resource} not found"
        if identifier is not None:
            detail = f"{resource} '{identifier}' not found"
        super().__init__(detail, code="NOT_FOUND")


# ── Authentication / Authorization ──────────────────────────────────


class AuthenticationError(AppError):
    """Raised when authentication fails (bad credentials, expired token)."""

    def __init__(self, message: str = "Authentication failed") -> None:
        super().__init__(message, code="AUTH_ERROR")


class AuthorizationError(AppError):
    """Raised when user lacks permission for a resource or action."""

    def __init__(self, message: str = "Insufficient permissions") -> None:
        super().__init__(message, code="FORBIDDEN")


# ── External Service Errors ─────────────────────────────────────────


class ExternalServiceError(AppError):
    """Raised when an external API or service call fails."""

    def __init__(self, service: str, cause: Exception | None = None) -> None:
        self.service = service
        self.cause = cause
        detail = f"External service error: {service}"
        if cause:
            detail += f" — {type(cause).__name__}: {cause}"
        super().__init__(detail, code="EXTERNAL_SERVICE_ERROR")


class DataProviderError(ExternalServiceError):
    """Raised when a financial data provider (FMP, Polygon, Tiingo, yfinance) fails."""

    def __init__(self, provider: str, cause: Exception | None = None) -> None:
        super().__init__(provider, cause)
        self.code = "DATA_PROVIDER_ERROR"


class AIProviderError(ExternalServiceError):
    """Raised when an AI/LLM provider (Gemini, Claude, Grok) fails."""

    def __init__(self, provider: str, cause: Exception | None = None) -> None:
        super().__init__(provider, cause)
        self.code = "AI_PROVIDER_ERROR"


# ── Configuration / Infrastructure ──────────────────────────────────


class ConfigurationError(AppError):
    """Raised when required configuration is missing or invalid."""

    def __init__(self, message: str = "Configuration error") -> None:
        super().__init__(message, code="CONFIG_ERROR")


class DatabaseError(AppError):
    """Raised when a database operation fails unexpectedly."""

    def __init__(self, message: str = "Database error", cause: Exception | None = None) -> None:
        self.cause = cause
        super().__init__(message, code="DB_ERROR")


# ── Rate Limiting ───────────────────────────────────────────────────


class RateLimitError(AppError):
    """Raised when a rate limit is exceeded."""

    def __init__(self, service: str, retry_after: float | None = None) -> None:
        self.service = service
        self.retry_after = retry_after
        detail = f"Rate limit exceeded for {service}"
        if retry_after:
            detail += f" — retry after {retry_after:.1f}s"
        super().__init__(detail, code="RATE_LIMIT")
