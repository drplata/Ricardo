"""
Unified Error Handling — Component-aware, request-ID-tagged error responses.

Design principle: Every error response the client receives has the **same
envelope** (``error``, ``message``, ``request_id``, ``timestamp``) plus an
optional component-specific ``details`` payload whose shape depends on the
error category.

Components:
    validation  — field-level validation failures (422)
    auth        — authentication/authorization errors (401/403)
    billing     — credit/subscription errors (402/403)
    compliance  — regulatory gate failures (403)
    not_found   — resource lookup failures (404)
    rate_limit  — throttling (429)
    trading     — trade execution errors (400/422)
    service     — upstream/internal service errors (500/502/503)
    unknown     — catch-all for unexpected errors (500)

Usage in route handlers::

    from src.api.error_responses import raise_not_found, raise_billing_error

    raise_not_found("Portfolio", portfolio_id)
    raise_billing_error("Insufficient credits", credits_required=5, credits_available=2)

Or use the exception classes directly::

    raise NotFoundError("Portfolio", portfolio_id)
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import HTTPException, Request, status
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

from src.core.request_context import get_request_id

logger = logging.getLogger(__name__)


# =============================================================================
# ERROR ENVELOPE BUILDER
# =============================================================================


def _build_error_body(
    *,
    error: str,
    message: str,
    component: str,
    details: dict[str, Any] | list[Any] | None = None,
) -> dict[str, Any]:
    """Build a standardised error response body.

    Every error response has this shape::

        {
            "error": "not_found",
            "message": "Portfolio 42 not found",
            "component": "not_found",
            "request_id": "a1b2c3d4e5f6",
            "timestamp": "2025-01-30T12:00:00Z",
            "details": { ... }          # component-specific, may be omitted
        }
    """
    body: dict[str, Any] = {
        "error": error,
        "message": message,
        "component": component,
        "request_id": get_request_id(),
        "timestamp": datetime.now(UTC).isoformat(),
    }
    if details is not None:
        body["details"] = details
    return body


# =============================================================================
# EXCEPTION CLASSES — one per component
# =============================================================================


class APIError(HTTPException):
    """Base class for all structured API errors.

    Subclasses set ``component`` and optionally override ``details_payload``
    to provide component-specific context.
    """

    component: str = "unknown"

    def __init__(
        self,
        status_code: int,
        message: str,
        *,
        error: str | None = None,
        details: dict[str, Any] | list[Any] | None = None,
        headers: dict[str, str] | None = None,
    ):
        self.message = message
        self.error_code = error or self.component
        self.details_payload = details
        # HTTPException stores "detail" — we store the full body for our handler
        super().__init__(status_code=status_code, detail=message, headers=headers)


class ValidationError(APIError):
    """Field-level validation error (422)."""

    component = "validation"

    def __init__(self, message: str, *, fields: list[dict[str, Any]] | None = None):
        super().__init__(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            message=message,
            details={"fields": fields or []},
        )


class AuthError(APIError):
    """Authentication/authorization error (401/403)."""

    component = "auth"

    def __init__(
        self,
        message: str = "Authentication required",
        *,
        status_code: int = status.HTTP_401_UNAUTHORIZED,
        requires_2fa: bool = False,
        headers: dict[str, str] | None = None,
    ):
        details = {}
        if requires_2fa:
            details["requires_2fa"] = True
            headers = headers or {}
            headers["X-2FA-Required"] = "true"
        super().__init__(
            status_code=status_code,
            message=message,
            details=details or None,
            headers=headers,
        )


class BillingError(APIError):
    """Credit or subscription error (402/403)."""

    component = "billing"

    def __init__(
        self,
        message: str,
        *,
        credits_required: float | None = None,
        credits_available: float | None = None,
        breakdown: dict[str, float] | None = None,
    ):
        details: dict[str, Any] = {}
        if credits_required is not None:
            details["credits_required"] = credits_required
        if credits_available is not None:
            details["credits_available"] = credits_available
        if breakdown:
            details["breakdown"] = breakdown
        super().__init__(
            status_code=status.HTTP_402_PAYMENT_REQUIRED,
            message=message,
            error="insufficient_credits",
            details=details or None,
        )


class ComplianceError(APIError):
    """Regulatory compliance gate failure (403)."""

    component = "compliance"

    def __init__(self, message: str, *, failures: list[str] | None = None):
        details = {"failures": failures} if failures else None
        super().__init__(
            status_code=status.HTTP_403_FORBIDDEN,
            message=message,
            error="compliance_gates_failed",
            details=details,
        )


class NotFoundError(APIError):
    """Resource not found (404)."""

    component = "not_found"

    def __init__(self, resource: str, identifier: Any = None):
        msg = (
            f"{resource} not found" if identifier is None else f"{resource} {identifier} not found"
        )
        super().__init__(
            status_code=status.HTTP_404_NOT_FOUND,
            message=msg,
        )


class RateLimitError(APIError):
    """Rate limit exceeded (429)."""

    component = "rate_limit"

    def __init__(
        self,
        message: str = "Rate limit exceeded",
        *,
        retry_after: float | None = None,
        limit: int | None = None,
    ):
        details: dict[str, Any] = {}
        if retry_after is not None:
            details["retry_after"] = retry_after
        if limit is not None:
            details["limit"] = limit
        headers = {}
        if retry_after is not None:
            headers["Retry-After"] = str(int(retry_after))
        super().__init__(
            status_code=status.HTTP_429_TOO_MANY_REQUESTS,
            message=message,
            details=details or None,
            headers=headers or None,
        )


class TradingError(APIError):
    """Trade execution error (400/422)."""

    component = "trading"

    def __init__(
        self,
        message: str,
        *,
        status_code: int = status.HTTP_400_BAD_REQUEST,
        order_id: str | None = None,
        ticker: str | None = None,
    ):
        details: dict[str, Any] = {}
        if order_id:
            details["order_id"] = order_id
        if ticker:
            details["ticker"] = ticker
        super().__init__(
            status_code=status_code,
            message=message,
            details=details or None,
        )


class ServiceError(APIError):
    """Upstream or internal service error (500/502/503)."""

    component = "service"

    def __init__(
        self,
        message: str = "Service temporarily unavailable",
        *,
        status_code: int = status.HTTP_503_SERVICE_UNAVAILABLE,
        service: str | None = None,
    ):
        details = {"service": service} if service else None
        super().__init__(
            status_code=status_code,
            message=message,
            error="service_unavailable",
            details=details,
        )


# =============================================================================
# CONVENIENCE RAISE HELPERS
# =============================================================================


def raise_not_found(resource: str, identifier: Any = None) -> None:
    """Raise a 404 for a missing resource."""
    raise NotFoundError(resource, identifier)


def raise_billing_error(
    message: str,
    *,
    credits_required: float | None = None,
    credits_available: float | None = None,
    breakdown: dict[str, float] | None = None,
) -> None:
    """Raise a 402 for insufficient credits."""
    raise BillingError(
        message,
        credits_required=credits_required,
        credits_available=credits_available,
        breakdown=breakdown,
    )


# =============================================================================
# FASTAPI EXCEPTION HANDLERS
# =============================================================================


async def app_error_handler(request: Request, exc) -> JSONResponse:
    """Handle AppError exceptions with machine-readable error codes.

    Produces a response body containing ``message`` and ``error_code``
    so the frontend can programmatically differentiate error types.
    """
    return JSONResponse(
        status_code=exc.status_code,
        content=exc.detail,
        headers=getattr(exc, "headers", None),
    )


async def api_error_handler(request: Request, exc: APIError) -> JSONResponse:
    """Handle structured APIError exceptions."""
    body = _build_error_body(
        error=exc.error_code,
        message=exc.message,
        component=exc.component,
        details=exc.details_payload,
    )
    return JSONResponse(status_code=exc.status_code, content=body, headers=exc.headers)


async def http_exception_handler(request: Request, exc: HTTPException) -> JSONResponse:
    """Handle FastAPI/Starlette HTTPExceptions with the unified envelope.

    This covers all existing ``raise HTTPException(...)`` calls that haven't
    been migrated to ``APIError`` subclasses yet, ensuring a consistent
    response shape from day one.  Also handles Starlette's internal 404s.
    """
    status_code = exc.status_code
    # Determine the component from status code heuristics
    component = _classify_status_code(status_code)

    # The detail may be a string or a dict (ad-hoc patterns in existing code)
    if isinstance(exc.detail, dict):
        message = exc.detail.get("message", exc.detail.get("error", str(exc.detail)))
        details = {k: v for k, v in exc.detail.items() if k != "message"}
    else:
        message = str(exc.detail) if exc.detail else "An error occurred"
        details = None

    body = _build_error_body(
        error=component,
        message=message,
        component=component,
        details=details if details else None,
    )
    headers = getattr(exc, "headers", None)
    return JSONResponse(status_code=exc.status_code, content=body, headers=headers)


async def validation_exception_handler(
    request: Request, exc: RequestValidationError
) -> JSONResponse:
    """Handle Pydantic / FastAPI validation errors with the unified envelope.

    Normalises the default 422 response into our ``validation`` component
    schema so the frontend only needs one error parser.
    """
    fields = []
    for err in exc.errors():
        loc = err.get("loc", ())
        field_name = ".".join(str(part) for part in loc if part not in ("body", "query", "path"))
        fields.append(
            {
                "field": field_name or "unknown",
                "message": err.get("msg", "Validation error"),
                "type": err.get("type", "value_error"),
            }
        )

    body = _build_error_body(
        error="validation_error",
        message="Request validation failed",
        component="validation",
        details={"fields": fields},
    )
    return JSONResponse(status_code=status.HTTP_422_UNPROCESSABLE_ENTITY, content=body)


async def global_exception_handler(request: Request, exc: Exception) -> JSONResponse:
    """Catch-all for unhandled exceptions.

    Returns a generic 500 or 503 (for DB errors) with request_id for
    correlation.  Full details are logged server-side only.
    """
    from sqlalchemy.exc import OperationalError

    if isinstance(exc, OperationalError):
        logger.error("Database connection error: %s", exc, exc_info=True)
        body = _build_error_body(
            error="service_unavailable",
            message="Database temporarily unavailable",
            component="service",
            details={"service": "database"},
        )
        return JSONResponse(status_code=503, content=body)

    logger.error("Unhandled exception: %s", exc, exc_info=True)
    body = _build_error_body(
        error="internal_error",
        message="An unexpected error occurred",
        component="unknown",
    )
    return JSONResponse(status_code=500, content=body)


# =============================================================================
# REGISTRATION HELPER
# =============================================================================


def register_error_handlers(app) -> None:
    """Register all error handlers on the FastAPI app.

    Call this **once** during app startup, after the app is created.
    Order matters: more specific handlers first.

    We register against both ``fastapi.HTTPException`` and
    ``starlette.exceptions.HTTPException`` because Starlette's router
    raises the Starlette variant for "route not found" 404s.
    """
    from starlette.exceptions import HTTPException as StarletteHTTPException

    from src.api.error_codes import AppError

    # AppError must be registered before the generic HTTPException handler
    # so that its machine-readable error_code is preserved in the response.
    app.add_exception_handler(AppError, app_error_handler)
    app.add_exception_handler(APIError, api_error_handler)
    app.add_exception_handler(HTTPException, http_exception_handler)
    app.add_exception_handler(StarletteHTTPException, http_exception_handler)
    app.add_exception_handler(RequestValidationError, validation_exception_handler)
    app.add_exception_handler(Exception, global_exception_handler)


# =============================================================================
# INTERNAL HELPERS
# =============================================================================


def _classify_status_code(code: int) -> str:
    """Map an HTTP status code to a component name (heuristic)."""
    if code == 401:
        return "auth"
    if code == 402:
        return "billing"
    if code == 403:
        return "auth"
    if code == 404:
        return "not_found"
    if code == 422:
        return "validation"
    if code == 429:
        return "rate_limit"
    if code >= 500:
        return "service"
    return "request"
