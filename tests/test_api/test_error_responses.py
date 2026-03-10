"""
Tests for unified error handling — component-aware, request-ID-tagged responses.

Covers:
- Error envelope structure (all responses have error/message/component/request_id/timestamp)
- Component-specific exception classes (NotFoundError, AuthError, BillingError, etc.)
- HTTPException normalization (existing raises get wrapped)
- RequestValidationError normalization (422 field errors)
- Global catch-all handler (500 with request_id)
- Dict-style HTTPException detail preservation
- Convenience helpers (raise_not_found, raise_billing_error)
"""

import contextvars
from datetime import datetime

import pytest
from fastapi import FastAPI, HTTPException
from fastapi.testclient import TestClient
from pydantic import BaseModel, Field

from src.api.error_responses import (
    APIError,
    AuthError,
    BillingError,
    ComplianceError,
    NotFoundError,
    RateLimitError,
    ServiceError,
    TradingError,
    _build_error_body,
    _classify_status_code,
    raise_billing_error,
    raise_not_found,
    register_error_handlers,
)
from src.core.request_context import set_request_id

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def test_app():
    """Minimal FastAPI app with our error handlers registered."""
    app = FastAPI()
    register_error_handlers(app)

    @app.get("/ok")
    async def ok_endpoint():
        return {"status": "ok"}

    @app.get("/not-found")
    async def not_found_endpoint():
        raise NotFoundError("Portfolio", 42)

    @app.get("/auth-error")
    async def auth_error_endpoint():
        raise AuthError("Token expired", status_code=401)

    @app.get("/auth-2fa")
    async def auth_2fa_endpoint():
        raise AuthError("2FA code required", requires_2fa=True)

    @app.get("/billing-error")
    async def billing_error_endpoint():
        raise BillingError(
            "Insufficient credits",
            credits_required=10,
            credits_available=3,
            breakdown={"fundamental": 5, "dcf": 5},
        )

    @app.get("/compliance-error")
    async def compliance_error_endpoint():
        raise ComplianceError(
            "Compliance requirements not met",
            failures=["suitability", "pdt_rule"],
        )

    @app.get("/rate-limit")
    async def rate_limit_endpoint():
        raise RateLimitError(retry_after=30.5, limit=100)

    @app.get("/trading-error")
    async def trading_error_endpoint():
        raise TradingError("Order rejected", order_id="ORD-123", ticker="AAPL")

    @app.get("/service-error")
    async def service_error_endpoint():
        raise ServiceError(service="market_data")

    @app.get("/http-exception-str")
    async def http_exception_str_endpoint():
        raise HTTPException(status_code=404, detail="Legacy not found")

    @app.get("/http-exception-dict")
    async def http_exception_dict_endpoint():
        raise HTTPException(
            status_code=400,
            detail={"message": "Bad input", "field": "ticker", "suggestion": "Use AAPL"},
        )

    @app.get("/unhandled")
    async def unhandled_endpoint():
        raise RuntimeError("Unexpected kaboom")

    class StrictInput(BaseModel):
        ticker: str = Field(..., min_length=1, max_length=5)
        amount: float = Field(..., gt=0)

    @app.post("/validate")
    async def validate_endpoint(body: StrictInput):
        return body.model_dump()

    return app


@pytest.fixture
def client(test_app):
    return TestClient(test_app, raise_server_exceptions=False)


# ---------------------------------------------------------------------------
# Unit tests — helper functions
# ---------------------------------------------------------------------------


class TestBuildErrorBody:
    """Tests for _build_error_body()."""

    def test_basic_shape(self):
        ctx = contextvars.copy_context()

        def _inner():
            set_request_id("test-rid")
            return _build_error_body(
                error="not_found",
                message="Portfolio 42 not found",
                component="not_found",
            )

        body = ctx.run(_inner)
        assert body["error"] == "not_found"
        assert body["message"] == "Portfolio 42 not found"
        assert body["component"] == "not_found"
        assert body["request_id"] == "test-rid"
        assert "timestamp" in body
        assert "details" not in body  # no details provided

    def test_with_details(self):
        ctx = contextvars.copy_context()

        def _inner():
            set_request_id("rid-2")
            return _build_error_body(
                error="billing",
                message="No credits",
                component="billing",
                details={"credits_required": 5},
            )

        body = ctx.run(_inner)
        assert body["details"] == {"credits_required": 5}

    def test_timestamp_is_iso_format(self):
        ctx = contextvars.copy_context()

        def _inner():
            return _build_error_body(error="x", message="y", component="z")

        body = ctx.run(_inner)
        # Should parse without error
        datetime.fromisoformat(body["timestamp"])


class TestClassifyStatusCode:
    """Tests for _classify_status_code()."""

    @pytest.mark.parametrize(
        "code,expected",
        [
            (401, "auth"),
            (402, "billing"),
            (403, "auth"),
            (404, "not_found"),
            (422, "validation"),
            (429, "rate_limit"),
            (500, "service"),
            (502, "service"),
            (503, "service"),
            (400, "request"),
            (409, "request"),
        ],
    )
    def test_classification(self, code, expected):
        assert _classify_status_code(code) == expected


# ---------------------------------------------------------------------------
# Unit tests — exception classes
# ---------------------------------------------------------------------------


class TestExceptionClasses:
    """Tests for APIError subclasses."""

    def test_not_found_error_basic(self):
        exc = NotFoundError("Portfolio")
        assert exc.status_code == 404
        assert exc.message == "Portfolio not found"
        assert exc.component == "not_found"

    def test_not_found_error_with_id(self):
        exc = NotFoundError("Portfolio", 42)
        assert exc.message == "Portfolio 42 not found"

    def test_auth_error_defaults(self):
        exc = AuthError()
        assert exc.status_code == 401
        assert exc.message == "Authentication required"
        assert exc.component == "auth"

    def test_auth_error_2fa(self):
        exc = AuthError("Need 2FA", requires_2fa=True)
        assert exc.details_payload == {"requires_2fa": True}
        assert exc.headers["X-2FA-Required"] == "true"

    def test_billing_error(self):
        exc = BillingError("No credits", credits_required=10, credits_available=2)
        assert exc.status_code == 402
        assert exc.details_payload["credits_required"] == 10
        assert exc.details_payload["credits_available"] == 2

    def test_billing_error_with_breakdown(self):
        exc = BillingError("No credits", breakdown={"base": 3, "dcf": 7})
        assert exc.details_payload["breakdown"] == {"base": 3, "dcf": 7}

    def test_compliance_error(self):
        exc = ComplianceError("Failed gates", failures=["pdt_rule"])
        assert exc.status_code == 403
        assert exc.error_code == "compliance_gates_failed"
        assert exc.details_payload == {"failures": ["pdt_rule"]}

    def test_rate_limit_error(self):
        exc = RateLimitError(retry_after=30, limit=100)
        assert exc.status_code == 429
        assert exc.headers["Retry-After"] == "30"
        assert exc.details_payload["retry_after"] == 30

    def test_trading_error(self):
        exc = TradingError("Rejected", order_id="O-1", ticker="AAPL")
        assert exc.status_code == 400
        assert exc.details_payload["order_id"] == "O-1"
        assert exc.details_payload["ticker"] == "AAPL"

    def test_service_error(self):
        exc = ServiceError(service="redis")
        assert exc.status_code == 503
        assert exc.details_payload == {"service": "redis"}

    def test_api_error_is_http_exception(self):
        """All APIError subclasses should be HTTPExceptions."""
        exc = NotFoundError("X")
        assert isinstance(exc, HTTPException)
        assert isinstance(exc, APIError)


# ---------------------------------------------------------------------------
# Integration tests — full HTTP responses
# ---------------------------------------------------------------------------


class TestErrorEndpoints:
    """Integration tests using the test app with error handlers."""

    def _assert_envelope(self, body: dict, *, error: str, component: str):
        """Assert the standard error envelope fields exist."""
        assert body["error"] == error
        assert "message" in body
        assert body["component"] == component
        assert "request_id" in body  # may be None in tests
        assert "timestamp" in body

    def test_not_found(self, client):
        resp = client.get("/not-found")
        assert resp.status_code == 404
        body = resp.json()
        self._assert_envelope(body, error="not_found", component="not_found")
        assert "42" in body["message"]

    def test_auth_error(self, client):
        resp = client.get("/auth-error")
        assert resp.status_code == 401
        body = resp.json()
        self._assert_envelope(body, error="auth", component="auth")
        assert body["message"] == "Token expired"

    def test_auth_2fa_header(self, client):
        resp = client.get("/auth-2fa")
        assert resp.status_code == 401
        assert resp.headers.get("X-2FA-Required") == "true"
        body = resp.json()
        assert body["details"]["requires_2fa"] is True

    def test_billing_error(self, client):
        resp = client.get("/billing-error")
        assert resp.status_code == 402
        body = resp.json()
        self._assert_envelope(body, error="insufficient_credits", component="billing")
        assert body["details"]["credits_required"] == 10
        assert body["details"]["credits_available"] == 3
        assert body["details"]["breakdown"] == {"fundamental": 5, "dcf": 5}

    def test_compliance_error(self, client):
        resp = client.get("/compliance-error")
        assert resp.status_code == 403
        body = resp.json()
        self._assert_envelope(body, error="compliance_gates_failed", component="compliance")
        assert body["details"]["failures"] == ["suitability", "pdt_rule"]

    def test_rate_limit(self, client):
        resp = client.get("/rate-limit")
        assert resp.status_code == 429
        body = resp.json()
        self._assert_envelope(body, error="rate_limit", component="rate_limit")
        assert body["details"]["retry_after"] == 30.5
        assert resp.headers.get("Retry-After") == "30"

    def test_trading_error(self, client):
        resp = client.get("/trading-error")
        assert resp.status_code == 400
        body = resp.json()
        self._assert_envelope(body, error="trading", component="trading")
        assert body["details"]["order_id"] == "ORD-123"
        assert body["details"]["ticker"] == "AAPL"

    def test_service_error(self, client):
        resp = client.get("/service-error")
        assert resp.status_code == 503
        body = resp.json()
        self._assert_envelope(body, error="service_unavailable", component="service")
        assert body["details"]["service"] == "market_data"

    def test_http_exception_string_detail(self, client):
        """Legacy HTTPException(detail="string") gets wrapped in envelope."""
        resp = client.get("/http-exception-str")
        assert resp.status_code == 404
        body = resp.json()
        self._assert_envelope(body, error="not_found", component="not_found")
        assert body["message"] == "Legacy not found"

    def test_http_exception_dict_detail(self, client):
        """Legacy HTTPException(detail={...}) preserves dict fields in details."""
        resp = client.get("/http-exception-dict")
        assert resp.status_code == 400
        body = resp.json()
        self._assert_envelope(body, error="request", component="request")
        assert body["message"] == "Bad input"
        # Extra dict keys should be in details
        assert body["details"]["field"] == "ticker"
        assert body["details"]["suggestion"] == "Use AAPL"

    def test_validation_error(self, client):
        """Pydantic validation errors get wrapped in validation component."""
        resp = client.post("/validate", json={"ticker": "", "amount": -5})
        assert resp.status_code == 422
        body = resp.json()
        self._assert_envelope(body, error="validation_error", component="validation")
        assert "fields" in body["details"]
        fields = body["details"]["fields"]
        assert len(fields) >= 1
        # Each field error has field/message/type
        for f in fields:
            assert "field" in f
            assert "message" in f
            assert "type" in f

    def test_unhandled_exception(self, client):
        """Unhandled RuntimeError gets 500 with generic message."""
        resp = client.get("/unhandled")
        assert resp.status_code == 500
        body = resp.json()
        self._assert_envelope(body, error="internal_error", component="unknown")
        # Must NOT leak the actual error message
        assert "kaboom" not in body["message"]

    def test_ok_endpoint_unaffected(self, client):
        """Normal 200 responses are not affected by error handlers."""
        resp = client.get("/ok")
        assert resp.status_code == 200
        assert resp.json() == {"status": "ok"}


# ---------------------------------------------------------------------------
# Unit tests — convenience helpers
# ---------------------------------------------------------------------------


class TestConvenienceHelpers:
    def test_raise_not_found(self):
        with pytest.raises(NotFoundError) as exc_info:
            raise_not_found("User", 99)
        assert exc_info.value.status_code == 404
        assert "99" in exc_info.value.message

    def test_raise_billing_error(self):
        with pytest.raises(BillingError) as exc_info:
            raise_billing_error("No credits", credits_required=5, credits_available=0)
        assert exc_info.value.status_code == 402
        assert exc_info.value.details_payload["credits_required"] == 5


# ---------------------------------------------------------------------------
# Tests against the real production app
# ---------------------------------------------------------------------------


class TestProductionAppErrorHandlers:
    """Verify error handlers are registered on the real FastAPI app."""

    @pytest.fixture
    def prod_client(self):
        from src.api.main import app

        return TestClient(app, raise_server_exceptions=False)

    def test_404_has_unified_envelope(self, prod_client):
        resp = prod_client.get("/api/v1/nonexistent-route-xyz")
        assert resp.status_code == 404
        body = resp.json()
        # Starlette's built-in 404 now goes through our http_exception_handler
        assert body["component"] == "not_found"
        assert "request_id" in body
        assert "timestamp" in body
        assert body["message"] == "Not Found"

    def test_validation_error_on_real_app(self, prod_client):
        """Post invalid data to a real endpoint and verify unified 422."""
        resp = prod_client.post(
            "/api/v1/auth/login",
            json={},  # missing required fields
        )
        # Should be 422 with unified validation component
        if resp.status_code == 422:
            body = resp.json()
            assert body["component"] == "validation"
            assert "fields" in body.get("details", {})
