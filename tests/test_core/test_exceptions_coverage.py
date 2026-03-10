"""Tests for src/core/exceptions.py — custom exception hierarchy.

Covers all 11 exception classes: construction, attributes, codes,
inheritance chains, and try/except catchability.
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

ALL_EXCEPTION_CLASSES = [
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

EXPECTED_CODES = {
    ValidationError: "VALIDATION_ERROR",
    InsufficientCreditsError: "INSUFFICIENT_CREDITS",
    NotFoundError: "NOT_FOUND",
    AuthenticationError: "AUTH_ERROR",
    AuthorizationError: "FORBIDDEN",
    ExternalServiceError: "EXTERNAL_SERVICE_ERROR",
    DataProviderError: "DATA_PROVIDER_ERROR",
    AIProviderError: "AI_PROVIDER_ERROR",
    ConfigurationError: "CONFIG_ERROR",
    DatabaseError: "DB_ERROR",
    RateLimitError: "RATE_LIMIT",
}


def _make_instance(exc_class):
    if exc_class is InsufficientCreditsError:
        return exc_class(required=10, available=3)
    elif exc_class is NotFoundError:
        return exc_class("Resource")
    elif exc_class in (ExternalServiceError, DataProviderError, AIProviderError):
        return exc_class("SomeService")
    elif exc_class is RateLimitError:
        return exc_class("SomeService")
    else:
        return exc_class()


class TestAppError:
    def test_default_message(self):
        e = AppError()
        assert e.message == "An application error occurred"
        assert e.code is None

    def test_custom_message(self):
        e = AppError("custom problem")
        assert str(e) == "custom problem"

    def test_custom_code(self):
        e = AppError("msg", code="MY_CODE")
        assert e.code == "MY_CODE"


class TestValidationError:
    def test_defaults(self):
        e = ValidationError()
        assert e.field is None
        assert e.code == "VALIDATION_ERROR"

    def test_with_field(self):
        e = ValidationError("bad email", field="email")
        assert e.field == "email"


class TestInsufficientCreditsError:
    @pytest.mark.parametrize("required,available", [(1, 0), (100, 99), (0, 0), (1000000, 1)])
    def test_attributes(self, required, available):
        e = InsufficientCreditsError(required=required, available=available)
        assert e.required == required
        assert e.available == available
        assert str(required) in e.message


class TestNotFoundError:
    def test_without_identifier(self):
        e = NotFoundError("Ticker")
        assert "Ticker not found" in e.message

    def test_with_identifier(self):
        e = NotFoundError("Ticker", "AAPL")
        assert "AAPL" in e.message

    @pytest.mark.parametrize(
        "resource,ident",
        [
            ("User", "john@example.com"),
            ("Portfolio", 1),
            ("Strategy", None),
        ],
    )
    def test_various(self, resource, ident):
        e = NotFoundError(resource, ident)
        assert e.resource == resource


class TestAuthErrors:
    def test_authentication_defaults(self):
        e = AuthenticationError()
        assert e.code == "AUTH_ERROR"

    def test_authorization_defaults(self):
        e = AuthorizationError()
        assert e.code == "FORBIDDEN"


class TestExternalServiceError:
    def test_without_cause(self):
        e = ExternalServiceError("FMP")
        assert e.service == "FMP"
        assert e.cause is None

    def test_with_cause(self):
        cause = ConnectionError("timeout")
        e = ExternalServiceError("Polygon", cause)
        assert "ConnectionError" in e.message


class TestDataProviderError:
    @pytest.mark.parametrize("provider", ["FMP", "Polygon", "Tiingo", "yfinance"])
    def test_all_providers(self, provider):
        e = DataProviderError(provider)
        assert e.code == "DATA_PROVIDER_ERROR"


class TestAIProviderError:
    @pytest.mark.parametrize("provider", ["Gemini", "Claude", "Grok"])
    def test_all_providers(self, provider):
        e = AIProviderError(provider)
        assert e.code == "AI_PROVIDER_ERROR"


class TestDatabaseError:
    def test_with_cause(self):
        cause = RuntimeError("conn reset")
        e = DatabaseError("failed", cause=cause)
        assert e.cause is cause


class TestRateLimitError:
    def test_with_retry(self):
        e = RateLimitError("FMP", retry_after=30.5)
        assert "30.5" in e.message

    @pytest.mark.parametrize("service,retry", [("FMP", None), ("API", 0.5)])
    def test_various(self, service, retry):
        e = RateLimitError(service, retry_after=retry)
        assert e.service == service


class TestHierarchy:
    @pytest.mark.parametrize("exc_class", ALL_EXCEPTION_CLASSES)
    def test_inherits_exception(self, exc_class):
        assert issubclass(exc_class, Exception)

    @pytest.mark.parametrize("exc_class", ALL_EXCEPTION_CLASSES)
    def test_inherits_app_error(self, exc_class):
        assert issubclass(exc_class, AppError)

    @pytest.mark.parametrize("exc_class", ALL_EXCEPTION_CLASSES)
    def test_has_message(self, exc_class):
        e = _make_instance(exc_class)
        assert isinstance(e.message, str)

    @pytest.mark.parametrize("exc_class", ALL_EXCEPTION_CLASSES)
    def test_catchable(self, exc_class):
        with pytest.raises(AppError):
            raise _make_instance(exc_class)


class TestErrorCodes:
    @pytest.mark.parametrize(
        "exc_class,expected_code",
        list(EXPECTED_CODES.items()),
        ids=[c.__name__ for c in EXPECTED_CODES],
    )
    def test_code(self, exc_class, expected_code):
        e = _make_instance(exc_class)
        assert e.code == expected_code
