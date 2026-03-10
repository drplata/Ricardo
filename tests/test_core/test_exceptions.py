"""Tests for src/core/exceptions.py — custom exception hierarchy.

Covers all 11 exception classes: construction, attributes, inheritance,
string representation, and error codes.
"""

import pytest

from src.core.exceptions import (
    AIProviderError,
    AppError,
    AuthenticationError,
    AuthorizationError,
    ConfigurationError,
    DatabaseError,
    DataProviderError,
    ExternalServiceError,
    InsufficientCreditsError,
    NotFoundError,
    RateLimitError,
    ValidationError,
)

# ============================================================================
# AppError (base)
# ============================================================================


class TestAppError:
    def test_default_message(self):
        err = AppError()
        assert err.message == "An application error occurred"
        assert err.code is None

    def test_custom_message(self):
        err = AppError("Something broke")
        assert err.message == "Something broke"
        assert str(err) == "Something broke"

    def test_custom_code(self):
        err = AppError("oops", code="CUSTOM_CODE")
        assert err.code == "CUSTOM_CODE"

    def test_is_exception(self):
        assert issubclass(AppError, Exception)

    def test_can_be_raised_and_caught(self):
        with pytest.raises(AppError, match="boom"):
            raise AppError("boom")


# ============================================================================
# ValidationError
# ============================================================================


class TestValidationError:
    def test_default(self):
        err = ValidationError()
        assert err.message == "Validation failed"
        assert err.code == "VALIDATION_ERROR"
        assert err.field is None

    def test_custom_field(self):
        err = ValidationError("Bad email", field="email")
        assert err.field == "email"
        assert "Bad email" in str(err)

    def test_inherits_app_error(self):
        assert issubclass(ValidationError, AppError)

    @pytest.mark.parametrize("field", ["email", "password", "ticker", None])
    def test_various_fields(self, field):
        err = ValidationError("invalid", field=field)
        assert err.field == field


# ============================================================================
# InsufficientCreditsError
# ============================================================================


class TestInsufficientCreditsError:
    def test_attributes(self):
        err = InsufficientCreditsError(required=10, available=3)
        assert err.required == 10
        assert err.available == 3
        assert err.code == "INSUFFICIENT_CREDITS"

    def test_message_contains_amounts(self):
        err = InsufficientCreditsError(required=5, available=2)
        assert "5" in str(err)
        assert "2" in str(err)

    @pytest.mark.parametrize(
        "required,available",
        [
            (1, 0),
            (100, 50),
            (10, 10),
            (1000, 0),
        ],
    )
    def test_various_amounts(self, required, available):
        err = InsufficientCreditsError(required=required, available=available)
        assert err.required == required
        assert err.available == available


# ============================================================================
# NotFoundError
# ============================================================================


class TestNotFoundError:
    def test_resource_only(self):
        err = NotFoundError("Ticker")
        assert err.resource == "Ticker"
        assert err.identifier is None
        assert err.code == "NOT_FOUND"
        assert "Ticker not found" in str(err)

    def test_with_string_identifier(self):
        err = NotFoundError("Ticker", "AAPL")
        assert err.identifier == "AAPL"
        assert "AAPL" in str(err)

    def test_with_int_identifier(self):
        err = NotFoundError("Portfolio", 42)
        assert err.identifier == 42
        assert "42" in str(err)

    @pytest.mark.parametrize(
        "resource,ident",
        [
            ("User", 1),
            ("Portfolio", "abc"),
            ("Strategy", None),
            ("Ticker", "MSFT"),
            ("Order", 999),
        ],
    )
    def test_various_resources(self, resource, ident):
        err = NotFoundError(resource, ident)
        assert err.resource == resource
        assert err.identifier == ident


# ============================================================================
# AuthenticationError
# ============================================================================


class TestAuthenticationError:
    def test_default(self):
        err = AuthenticationError()
        assert err.message == "Authentication failed"
        assert err.code == "AUTH_ERROR"

    def test_custom_message(self):
        err = AuthenticationError("Token expired")
        assert "Token expired" in str(err)

    def test_inherits_app_error(self):
        assert issubclass(AuthenticationError, AppError)


# ============================================================================
# AuthorizationError
# ============================================================================


class TestAuthorizationError:
    def test_default(self):
        err = AuthorizationError()
        assert err.message == "Insufficient permissions"
        assert err.code == "FORBIDDEN"

    def test_custom_message(self):
        err = AuthorizationError("Admin only")
        assert "Admin only" in str(err)


# ============================================================================
# ExternalServiceError
# ============================================================================


class TestExternalServiceError:
    def test_without_cause(self):
        err = ExternalServiceError("FMP")
        assert err.service == "FMP"
        assert err.cause is None
        assert err.code == "EXTERNAL_SERVICE_ERROR"
        assert "FMP" in str(err)

    def test_with_cause(self):
        original = ConnectionError("timeout")
        err = ExternalServiceError("Polygon", original)
        assert err.cause is original
        assert "ConnectionError" in str(err)
        assert "timeout" in str(err)

    @pytest.mark.parametrize(
        "service",
        [
            "FMP",
            "Polygon",
            "Tiingo",
            "yfinance",
            "Stripe",
            "Redis",
        ],
    )
    def test_various_services(self, service):
        err = ExternalServiceError(service)
        assert err.service == service
        assert service in str(err)


# ============================================================================
# DataProviderError
# ============================================================================


class TestDataProviderError:
    def test_inherits_external_service(self):
        assert issubclass(DataProviderError, ExternalServiceError)

    def test_code_override(self):
        err = DataProviderError("FMP")
        assert err.code == "DATA_PROVIDER_ERROR"
        assert err.service == "FMP"

    def test_with_cause(self):
        cause = TimeoutError("slow")
        err = DataProviderError("Tiingo", cause)
        assert err.cause is cause

    @pytest.mark.parametrize(
        "provider",
        [
            "FMP",
            "Polygon",
            "Tiingo",
            "yfinance",
        ],
    )
    def test_data_providers(self, provider):
        err = DataProviderError(provider)
        assert err.service == provider


# ============================================================================
# AIProviderError
# ============================================================================


class TestAIProviderError:
    def test_inherits_external_service(self):
        assert issubclass(AIProviderError, ExternalServiceError)

    def test_code_override(self):
        err = AIProviderError("Gemini")
        assert err.code == "AI_PROVIDER_ERROR"

    @pytest.mark.parametrize("provider", ["Gemini", "Claude", "Grok"])
    def test_ai_providers(self, provider):
        err = AIProviderError(provider)
        assert err.service == provider


# ============================================================================
# ConfigurationError
# ============================================================================


class TestConfigurationError:
    def test_default(self):
        err = ConfigurationError()
        assert err.message == "Configuration error"
        assert err.code == "CONFIG_ERROR"

    def test_custom_message(self):
        err = ConfigurationError("Missing API key")
        assert "Missing API key" in str(err)


# ============================================================================
# DatabaseError
# ============================================================================


class TestDatabaseError:
    def test_default(self):
        err = DatabaseError()
        assert err.message == "Database error"
        assert err.code == "DB_ERROR"
        assert err.cause is None

    def test_with_cause(self):
        original = RuntimeError("connection lost")
        err = DatabaseError("Query failed", cause=original)
        assert err.cause is original
        assert "Query failed" in str(err)


# ============================================================================
# RateLimitError
# ============================================================================


class TestRateLimitError:
    def test_without_retry(self):
        err = RateLimitError("FMP")
        assert err.service == "FMP"
        assert err.retry_after is None
        assert err.code == "RATE_LIMIT"

    def test_with_retry(self):
        err = RateLimitError("Polygon", retry_after=30.5)
        assert err.retry_after == 30.5
        assert "30.5" in str(err)

    @pytest.mark.parametrize(
        "service,retry",
        [
            ("FMP", 60.0),
            ("Polygon", 0.5),
            ("SEC", None),
            ("Tiingo", 120.0),
        ],
    )
    def test_various_services_and_retries(self, service, retry):
        err = RateLimitError(service, retry_after=retry)
        assert err.service == service
        assert err.retry_after == retry


# ============================================================================
# Inheritance hierarchy checks
# ============================================================================


ALL_EXCEPTIONS = [
    AppError,
    ValidationError,
    InsufficientCreditsError,
    NotFoundError,
    AuthenticationError,
    AuthorizationError,
    ExternalServiceError,
    DataProviderError,
    AIProviderError,
    ConfigurationError,
    DatabaseError,
    RateLimitError,
]


@pytest.mark.parametrize("exc_class", ALL_EXCEPTIONS)
def test_all_inherit_from_app_error(exc_class):
    assert issubclass(exc_class, AppError)


@pytest.mark.parametrize("exc_class", ALL_EXCEPTIONS)
def test_all_inherit_from_exception(exc_class):
    assert issubclass(exc_class, Exception)


@pytest.mark.parametrize("exc_class", ALL_EXCEPTIONS)
def test_all_can_be_caught_as_app_error(exc_class):
    """Every custom exception should be catchable via `except AppError`."""
    # Build with required args
    if exc_class == InsufficientCreditsError:
        inst = exc_class(required=1, available=0)
    elif exc_class == NotFoundError:
        inst = exc_class("Resource")
    elif exc_class in (ExternalServiceError, DataProviderError, AIProviderError):
        inst = exc_class("service")
    elif exc_class == RateLimitError:
        inst = exc_class("service")
    elif exc_class == DatabaseError:
        inst = exc_class()
    else:
        inst = exc_class()

    with pytest.raises(AppError):
        raise inst
