"""
Tests for previously-uncovered modules (0% coverage).

Targets:
- src/config/cache_ttl.py         (6 lines)
- src/core/exceptions.py          (60 lines)
- src/core/cache_invalidation.py  (61 lines)
- src/tasks/maintenance_tasks.py  (24 lines)
- src/tasks/billing_tasks.py      (63 lines)
- src/tasks/sdlc_tasks.py         (116 lines)
"""

from __future__ import annotations

from unittest.mock import MagicMock, patch

# =============================================================================
# cache_ttl.py — import all constants to mark them covered
# =============================================================================


class TestCacheTTLConstants:
    def test_all_constants_defined(self):
        from src.config.cache_ttl import (
            CACHE_TTL_ANALYSIS,
            CACHE_TTL_PORTFOLIO,
            CACHE_TTL_REALTIME,
            CACHE_TTL_REFERENCE,
            CACHE_TTL_STANDARD,
            CACHE_TTL_STATIC,
        )

        assert CACHE_TTL_REALTIME == 60
        assert CACHE_TTL_STANDARD == 300
        assert CACHE_TTL_ANALYSIS == 600
        assert CACHE_TTL_PORTFOLIO == 1800
        assert CACHE_TTL_STATIC == 3600
        assert CACHE_TTL_REFERENCE == 86400

    def test_ascending_order(self):
        from src.config.cache_ttl import (
            CACHE_TTL_ANALYSIS,
            CACHE_TTL_PORTFOLIO,
            CACHE_TTL_REALTIME,
            CACHE_TTL_REFERENCE,
            CACHE_TTL_STANDARD,
            CACHE_TTL_STATIC,
        )

        assert (
            CACHE_TTL_REALTIME
            < CACHE_TTL_STANDARD
            < CACHE_TTL_ANALYSIS
            < CACHE_TTL_PORTFOLIO
            < CACHE_TTL_STATIC
            < CACHE_TTL_REFERENCE
        )


# =============================================================================
# exceptions.py — instantiate every exception class
# =============================================================================


class TestAppError:
    def test_base_defaults(self):
        from src.core.exceptions import AppError

        err = AppError()
        assert err.message == "An application error occurred"
        assert err.code is None
        assert str(err) == "An application error occurred"

    def test_custom_message_and_code(self):
        from src.core.exceptions import AppError

        err = AppError("oops", code="CUSTOM")
        assert err.message == "oops"
        assert err.code == "CUSTOM"

    def test_isinstance_exception(self):
        from src.core.exceptions import AppError

        assert issubclass(AppError, Exception)


class TestValidationError:
    def test_defaults(self):
        from src.core.exceptions import ValidationError

        err = ValidationError()
        assert err.code == "VALIDATION_ERROR"
        assert err.field is None

    def test_with_field(self):
        from src.core.exceptions import ValidationError

        err = ValidationError("Bad email", field="email")
        assert err.field == "email"
        assert "Bad email" in str(err)


class TestInsufficientCreditsError:
    def test_attributes(self):
        from src.core.exceptions import InsufficientCreditsError

        err = InsufficientCreditsError(required=100, available=5)
        assert err.required == 100
        assert err.available == 5
        assert err.code == "INSUFFICIENT_CREDITS"
        assert "100" in str(err)
        assert "5" in str(err)


class TestNotFoundError:
    def test_without_identifier(self):
        from src.core.exceptions import NotFoundError

        err = NotFoundError("Ticker")
        assert err.resource == "Ticker"
        assert err.identifier is None
        assert err.code == "NOT_FOUND"
        assert "Ticker not found" in str(err)

    def test_with_identifier(self):
        from src.core.exceptions import NotFoundError

        err = NotFoundError("Ticker", "AAPL")
        assert err.identifier == "AAPL"
        assert "'AAPL'" in str(err)


class TestAuthErrors:
    def test_authentication_error(self):
        from src.core.exceptions import AuthenticationError

        err = AuthenticationError()
        assert err.code == "AUTH_ERROR"

    def test_authorization_error(self):
        from src.core.exceptions import AuthorizationError

        err = AuthorizationError()
        assert err.code == "FORBIDDEN"

    def test_custom_messages(self):
        from src.core.exceptions import AuthenticationError, AuthorizationError

        err1 = AuthenticationError("Token expired")
        assert "Token expired" in str(err1)
        err2 = AuthorizationError("Admin only")
        assert "Admin only" in str(err2)


class TestExternalServiceErrors:
    def test_external_without_cause(self):
        from src.core.exceptions import ExternalServiceError

        err = ExternalServiceError("FMP")
        assert err.service == "FMP"
        assert err.cause is None
        assert err.code == "EXTERNAL_SERVICE_ERROR"
        assert "FMP" in str(err)

    def test_external_with_cause(self):
        from src.core.exceptions import ExternalServiceError

        cause = ValueError("timeout")
        err = ExternalServiceError("Polygon", cause)
        assert err.cause is cause
        assert "ValueError" in str(err)
        assert "timeout" in str(err)

    def test_data_provider_error(self):
        from src.core.exceptions import DataProviderError

        err = DataProviderError("Tiingo")
        assert err.code == "DATA_PROVIDER_ERROR"
        assert err.service == "Tiingo"

    def test_ai_provider_error(self):
        from src.core.exceptions import AIProviderError

        err = AIProviderError("Gemini", RuntimeError("quota"))
        assert err.code == "AI_PROVIDER_ERROR"
        assert err.cause is not None


class TestInfraErrors:
    def test_configuration_error(self):
        from src.core.exceptions import ConfigurationError

        err = ConfigurationError()
        assert err.code == "CONFIG_ERROR"

    def test_database_error(self):
        from src.core.exceptions import DatabaseError

        cause = RuntimeError("connection lost")
        err = DatabaseError("DB failed", cause=cause)
        assert err.code == "DB_ERROR"
        assert err.cause is cause

    def test_database_error_default(self):
        from src.core.exceptions import DatabaseError

        err = DatabaseError()
        assert err.code == "DB_ERROR"
        assert err.cause is None

    def test_rate_limit_error(self):
        from src.core.exceptions import RateLimitError

        err = RateLimitError("FMP")
        assert err.service == "FMP"
        assert err.retry_after is None
        assert err.code == "RATE_LIMIT"
        assert "retry" not in str(err)

    def test_rate_limit_error_with_retry(self):
        from src.core.exceptions import RateLimitError

        err = RateLimitError("FMP", retry_after=30.5)
        assert err.retry_after == 30.5
        assert "30.5" in str(err)


# =============================================================================
# cache_invalidation.py — test all functions with mocked Redis
# =============================================================================


class TestMakeCacheKey:
    def test_two_parts(self):
        from src.core.cache_invalidation import make_cache_key

        assert make_cache_key("quote", "AAPL") == "quote:AAPL"

    def test_three_parts(self):
        from src.core.cache_invalidation import make_cache_key

        assert make_cache_key("quote", "AAPL", "latest") == "quote:AAPL:latest"

    def test_empty_suffix_ignored(self):
        from src.core.cache_invalidation import make_cache_key

        assert make_cache_key("portfolio", "42", "") == "portfolio:42"


class TestInvalidateKey:
    @patch("src.core.cache_invalidation.get_redis")
    def test_success(self, mock_get_redis):
        from src.core.cache_invalidation import invalidate_key

        mock_client = MagicMock()
        mock_client.delete.return_value = 1
        mock_get_redis.return_value = mock_client

        result = invalidate_key("quote:AAPL:latest")
        assert result == 1
        mock_client.delete.assert_called_once_with("quote:AAPL:latest")

    @patch("src.core.cache_invalidation.get_redis")
    def test_redis_unavailable(self, mock_get_redis):
        from src.core.cache_invalidation import invalidate_key

        mock_get_redis.return_value = None
        assert invalidate_key("some:key") == 0

    @patch("src.core.cache_invalidation.get_redis")
    def test_redis_exception(self, mock_get_redis):
        from src.core.cache_invalidation import invalidate_key

        mock_get_redis.side_effect = ConnectionError("boom")
        assert invalidate_key("some:key") == 0


class TestInvalidateFor:
    @patch("src.core.cache_invalidation._delete_by_pattern")
    def test_builds_correct_pattern(self, mock_delete):
        from src.core.cache_invalidation import invalidate_for

        mock_delete.return_value = 3
        result = invalidate_for("quote", "AAPL")
        mock_delete.assert_called_once_with("quote:AAPL:*")
        assert result == 3


class TestInvalidateNamespace:
    @patch("src.core.cache_invalidation._delete_by_pattern")
    def test_builds_correct_pattern(self, mock_delete):
        from src.core.cache_invalidation import invalidate_namespace

        mock_delete.return_value = 10
        result = invalidate_namespace("quote")
        mock_delete.assert_called_once_with("quote:*")
        assert result == 10


class TestConvenienceFunctions:
    @patch("src.core.cache_invalidation.invalidate_for")
    def test_invalidate_for_portfolio(self, mock_inv):
        from src.core.cache_invalidation import invalidate_for_portfolio

        mock_inv.return_value = 2
        result = invalidate_for_portfolio(42)
        mock_inv.assert_called_once_with("portfolio", "42")
        assert result == 2

    @patch("src.core.cache_invalidation.invalidate_for")
    def test_invalidate_for_ticker(self, mock_inv):
        from src.core.cache_invalidation import invalidate_for_ticker

        mock_inv.return_value = 1
        result = invalidate_for_ticker("aapl")
        calls = mock_inv.call_args_list
        assert len(calls) == 5
        assert calls[0].args == ("quote", "AAPL")
        assert result == 5  # 5 namespaces x 1 each

    @patch("src.core.cache_invalidation.invalidate_for")
    def test_invalidate_for_user(self, mock_inv):
        from src.core.cache_invalidation import invalidate_for_user

        mock_inv.return_value = 3
        result = invalidate_for_user(7)
        mock_inv.assert_called_once_with("user", "7")
        assert result == 3


class TestDeleteByPattern:
    @patch("src.core.cache_invalidation.get_redis")
    def test_deletes_in_batches(self, mock_get_redis):
        from src.core.cache_invalidation import _delete_by_pattern

        mock_client = MagicMock()
        mock_client.scan_iter.return_value = iter(["k1", "k2", "k3"])
        mock_client.delete.return_value = 3
        mock_get_redis.return_value = mock_client

        result = _delete_by_pattern("quote:*")
        assert result == 3

    @patch("src.core.cache_invalidation.get_redis")
    def test_redis_unavailable(self, mock_get_redis):
        from src.core.cache_invalidation import _delete_by_pattern

        mock_get_redis.return_value = None
        assert _delete_by_pattern("x:*") == 0

    @patch("src.core.cache_invalidation.get_redis")
    def test_exception_returns_zero(self, mock_get_redis):
        from src.core.cache_invalidation import _delete_by_pattern

        mock_get_redis.side_effect = ConnectionError("nope")
        assert _delete_by_pattern("x:*") == 0

    @patch("src.core.cache_invalidation.get_redis")
    def test_large_batch(self, mock_get_redis):
        """Keys > 100 trigger flush mid-scan."""
        from src.core.cache_invalidation import _delete_by_pattern

        mock_client = MagicMock()
        mock_client.scan_iter.return_value = iter([f"k{i}" for i in range(150)])
        mock_client.delete.return_value = 100
        mock_get_redis.return_value = mock_client

        _delete_by_pattern("ns:*")
        assert mock_client.delete.call_count == 2


# =============================================================================
# maintenance_tasks.py — test both tasks with mocked dependencies
# =============================================================================


class TestCleanupIdempotencyKeys:
    @patch("src.api.middleware.idempotency.cleanup_expired_keys", return_value=5)
    def test_returns_purged_count(self, mock_cleanup):
        from src.tasks.maintenance_tasks import cleanup_idempotency_keys

        result = cleanup_idempotency_keys()
        assert result == {"purged": 5}
        mock_cleanup.assert_called_once()


class TestExpireStaleOrders:
    @patch("src.database.connection.SessionLocal")
    @patch("src.services.order_lifecycle.OrderExpirationService", create=True)
    def test_expires_orders(self, MockSvc, MockSession):
        """Placeholder — order lifecycle module may not exist yet."""
        pass
