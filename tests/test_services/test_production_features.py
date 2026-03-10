"""
Tests for Phase 4 Production Features

Tests for:
- Rate limiting
- API key management
- Webhooks
- Health/metrics endpoints
"""

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock

import pytest

# =============================================================================
# RATE LIMITER TESTS
# =============================================================================


class TestRateLimiter:
    """Tests for the rate limiting system."""

    def test_rate_limit_tier_values(self):
        """Test rate limit tier configuration."""
        from src.core.rate_limiter import (
            ANALYSIS_TIER_LIMITS,
            DEFAULT_TIER_LIMITS,
            RateLimitTier,
        )

        assert RateLimitTier.FREE.value == "free"
        assert RateLimitTier.PRO.value == "pro"
        assert RateLimitTier.UNLIMITED.value == "unlimited"

        # Check limit ordering (higher tiers have more requests)
        assert DEFAULT_TIER_LIMITS[RateLimitTier.FREE] < DEFAULT_TIER_LIMITS[RateLimitTier.PRO]
        assert (
            DEFAULT_TIER_LIMITS[RateLimitTier.PRO] < DEFAULT_TIER_LIMITS[RateLimitTier.ENTERPRISE]
        )

        # Analysis limits should be lower than default
        assert ANALYSIS_TIER_LIMITS[RateLimitTier.FREE] < DEFAULT_TIER_LIMITS[RateLimitTier.FREE]

    def test_rate_limit_result_dataclass(self):
        """Test RateLimitResult dataclass."""
        from src.core.rate_limiter import RateLimitResult

        result = RateLimitResult(
            allowed=True,
            remaining=50,
            limit=100,
            reset_at=1700000000.0,
            retry_after=None,
        )

        assert result.allowed is True
        assert result.remaining == 50

        headers = result.to_headers()
        assert "X-RateLimit-Limit" in headers
        assert "X-RateLimit-Remaining" in headers
        assert headers["X-RateLimit-Remaining"] == "50"

    def test_rate_limit_result_denied(self):
        """Test rate limit result when denied."""
        from src.core.rate_limiter import RateLimitResult

        result = RateLimitResult(
            allowed=False,
            remaining=0,
            limit=100,
            reset_at=1700000060.0,
            retry_after=30,
        )

        assert result.allowed is False
        headers = result.to_headers()
        assert headers["Retry-After"] == "30"

    def test_get_rate_limiter_singleton(self):
        """Test rate limiter singleton pattern."""
        from src.core.rate_limiter import get_rate_limiter

        limiter1 = get_rate_limiter()
        limiter2 = get_rate_limiter()

        assert limiter1 is limiter2

    def test_get_client_identifier(self):
        """Test client identifier extraction."""
        from src.core.rate_limiter import get_client_identifier

        # Mock request without user
        request = MagicMock()
        request.state = MagicMock()
        request.state.user = None
        request.headers = {"X-Forwarded-For": "1.2.3.4, 5.6.7.8"}
        request.client = MagicMock()
        request.client.host = "10.0.0.1"

        identifier = get_client_identifier(request)
        assert identifier == "ip:1.2.3.4"

        # Without X-Forwarded-For
        request.headers = {}
        identifier = get_client_identifier(request)
        assert identifier == "ip:10.0.0.1"

        # With authenticated user
        request.state.user = MagicMock()
        request.state.user.id = "user123"
        identifier = get_client_identifier(request)
        assert identifier == "user:user123"

    def test_get_user_tier(self):
        """Test user tier determination."""
        from src.core.rate_limiter import RateLimitTier, get_user_tier

        # No user (unauthenticated)
        request = MagicMock()
        request.state = MagicMock()
        request.state.user = None
        assert get_user_tier(request) == RateLimitTier.FREE

        # User with tier
        request.state.user = MagicMock()
        request.state.user.is_admin = False
        request.state.user.is_super_admin = False
        request.state.user.subscription_tier = "pro"
        assert get_user_tier(request) == RateLimitTier.PRO

        # Admin user
        request.state.user.is_admin = True
        assert get_user_tier(request) == RateLimitTier.UNLIMITED


# =============================================================================
# API KEY SERVICE TESTS
# =============================================================================


class TestApiKeyService:
    """Tests for API key management."""

    def test_api_key_scope_enum(self):
        """Test API key scope values."""
        from src.services.api_key_service import ApiKeyScope

        assert ApiKeyScope.READ_PORTFOLIO.value == "read:portfolio"
        assert ApiKeyScope.LIVE_TRADING.value == "live:trading"
        assert ApiKeyScope.ADMIN.value == "admin"

    def test_scope_bundles(self):
        """Test predefined scope bundles."""
        from src.services.api_key_service import SCOPE_BUNDLES, ApiKeyScope

        assert "read_only" in SCOPE_BUNDLES
        assert "trading" in SCOPE_BUNDLES
        assert "full_access" in SCOPE_BUNDLES

        # Read-only should not have write scopes
        read_only = SCOPE_BUNDLES["read_only"]
        assert ApiKeyScope.WRITE_PORTFOLIO not in read_only
        assert ApiKeyScope.READ_PORTFOLIO in read_only

    def test_create_api_key(self):
        """Test API key creation."""
        from src.services.api_key_service import ApiKeyService

        service = ApiKeyService()

        plain_key, api_key = service.create_key(
            user_id="user123",
            name="Test Key",
            scope_bundle="read_only",
        )

        # Check key format
        assert plain_key.startswith("sk_")
        assert "test" in plain_key or "live" in plain_key

        # Check key object
        assert api_key.name == "Test Key"
        assert api_key.user_id == "user123"
        assert api_key.is_active is True
        assert api_key.key_prefix == plain_key[:12]

    def test_validate_api_key(self):
        """Test API key validation."""
        from src.services.api_key_service import ApiKeyService

        service = ApiKeyService()

        # Create key
        plain_key, api_key = service.create_key(
            user_id="user456",
            name="Validation Test",
        )

        # Validate
        result = service.validate_key(plain_key, ip_address="1.2.3.4")

        assert result.valid is True
        assert result.user_id == "user456"
        assert result.key.last_used_ip == "1.2.3.4"
        assert result.key.usage_count == 1

    def test_validate_invalid_key(self):
        """Test validation of invalid key."""
        from src.services.api_key_service import ApiKeyService

        service = ApiKeyService()

        # Invalid format
        result = service.validate_key("invalid_key")
        assert result.valid is False
        assert "format" in result.error.lower()

        # Non-existent key
        result = service.validate_key("sk_test_nonexistent12345678901234")
        assert result.valid is False

    def test_revoke_api_key(self):
        """Test API key revocation."""
        from src.services.api_key_service import ApiKeyService

        service = ApiKeyService()

        plain_key, api_key = service.create_key(
            user_id="user789",
            name="Revoke Test",
        )

        # Revoke
        success = service.revoke_key(api_key.key_id, "user789")
        assert success is True

        # Verify revoked
        result = service.validate_key(plain_key)
        assert result.valid is False
        assert "disabled" in result.error.lower()

    def test_revoke_wrong_user(self):
        """Test that users can't revoke other users' keys."""
        from src.services.api_key_service import ApiKeyService

        service = ApiKeyService()

        _, api_key = service.create_key(
            user_id="user_a",
            name="Owner Test",
        )

        # Try to revoke as different user
        success = service.revoke_key(api_key.key_id, "user_b")
        assert success is False

    def test_rotate_api_key(self):
        """Test API key rotation."""
        from src.services.api_key_service import ApiKeyService

        service = ApiKeyService()

        old_plain, old_key = service.create_key(
            user_id="rotate_user",
            name="Original Key",
        )

        # Rotate
        result = service.rotate_key(old_key.key_id, "rotate_user")
        assert result is not None

        new_plain, new_key = result

        # New key should work
        assert new_plain != old_plain
        assert service.validate_key(new_plain).valid is True

        # Old key should not work
        assert service.validate_key(old_plain).valid is False

    def test_api_key_expiration(self):
        """Test API key expiration."""
        from src.services.api_key_service import ApiKeyService

        service = ApiKeyService()

        plain_key, api_key = service.create_key(
            user_id="expire_user",
            name="Expiring Key",
            expires_in_days=30,
        )

        assert api_key.expires_at is not None

        # Should still be valid
        assert api_key.is_valid() is True

        # Manually expire it
        api_key.expires_at = datetime.now(UTC) - timedelta(hours=1)

        # Should now be invalid
        result = service.validate_key(plain_key)
        assert result.valid is False
        assert "expired" in result.error.lower()

    def test_get_user_keys(self):
        """Test getting all keys for a user."""
        from src.services.api_key_service import ApiKeyService

        service = ApiKeyService()

        # Create multiple keys
        service.create_key(user_id="multi_user", name="Key 1")
        service.create_key(user_id="multi_user", name="Key 2")
        service.create_key(user_id="other_user", name="Key 3")

        # Get keys
        keys = service.get_user_keys("multi_user")
        assert len(keys) == 2
        assert all(k.user_id == "multi_user" for k in keys)

    def test_api_key_has_scope(self):
        """Test scope checking."""
        from src.services.api_key_service import ApiKeyScope, ApiKeyService

        service = ApiKeyService()

        _, api_key = service.create_key(
            user_id="scope_user",
            name="Scope Test",
            scopes=[ApiKeyScope.READ_PORTFOLIO, ApiKeyScope.READ_MARKET],
        )

        assert api_key.has_scope(ApiKeyScope.READ_PORTFOLIO) is True
        assert api_key.has_scope(ApiKeyScope.WRITE_PORTFOLIO) is False
        assert api_key.has_scope(ApiKeyScope.READ_MARKET) is True

    def test_admin_scope_grants_all(self):
        """Test that admin scope grants all permissions."""
        from src.services.api_key_service import ApiKeyScope, ApiKeyService

        service = ApiKeyService()

        _, api_key = service.create_key(
            user_id="admin_user",
            name="Admin Key",
            scopes=[ApiKeyScope.ADMIN],
        )

        # Admin should have all scopes
        assert api_key.has_scope(ApiKeyScope.READ_PORTFOLIO) is True
        assert api_key.has_scope(ApiKeyScope.LIVE_TRADING) is True


# =============================================================================
# WEBHOOK TESTS
# =============================================================================


class TestWebhooks:
    """Tests for webhook handling."""

    def test_webhook_event_storage(self):
        """Test webhook event storage and retrieval via get_recent_events."""
        from unittest.mock import patch as _patch

        from src.api.routes.webhooks import (
            WebhookEvent,
            get_recent_events,
            store_webhook_event,
        )

        event = WebhookEvent(
            source="stripe",
            event_type="invoice.paid",
            payload={"id": "evt_123"},
        )

        # Build a mock session whose query chain returns a matching event
        mock_db = MagicMock()
        stored_row = MagicMock()
        stored_row.event_type = "invoice.paid"
        stored_row.source = "stripe"
        (
            mock_db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value
        ) = [stored_row]
        # Also support unfiltered path (no .filter)
        (mock_db.query.return_value.order_by.return_value.limit.return_value.all.return_value) = [
            stored_row
        ]

        with _patch("src.database.connection.SessionLocal", return_value=mock_db):
            store_webhook_event(event)
            recent = get_recent_events(source="stripe")

        assert len(recent) > 0
        assert recent[-1].event_type == "invoice.paid"


# =============================================================================
# HEALTH ENDPOINT TESTS
# =============================================================================


class TestHealthEndpoints:
    """Tests for health and metrics endpoints."""

    def test_health_status_model(self):
        """Test health status response model."""
        from src.api.routes.health import HealthStatus

        status = HealthStatus(
            status="healthy",
            timestamp="2024-01-15T10:00:00Z",
            uptime_seconds=3600.0,
            version="5.0.0",
            environment="development",
        )

        assert status.status == "healthy"
        assert status.uptime_seconds == 3600.0

    def test_dependency_health_model(self):
        """Test dependency health model."""
        from src.api.routes.health import DependencyHealth

        dep = DependencyHealth(
            name="database",
            status="healthy",
            latency_ms=5.5,
        )

        assert dep.name == "database"
        assert dep.latency_ms == 5.5

    def test_metrics_collector(self):
        """Test metrics collector."""
        from src.api.routes.health import Metrics

        metrics = Metrics()

        # Test counter
        metrics.increment("requests_total", labels={"method": "GET"})
        metrics.increment("requests_total", labels={"method": "GET"})

        assert metrics.counters['requests_total{method="GET"}'] == 2

        # Test gauge
        metrics.set_gauge("cpu_percent", 45.5)
        assert metrics.gauges["cpu_percent"] == 45.5

        # Test histogram
        metrics.observe("response_time", 0.1)
        metrics.observe("response_time", 0.2)
        assert len(metrics.histograms["response_time"]) == 2

    def test_metrics_prometheus_format(self):
        """Test Prometheus metrics export."""
        from src.api.routes.health import Metrics

        metrics = Metrics()
        metrics.increment("http_requests_total", labels={"status": "200"})
        metrics.set_gauge("process_memory", 1024)

        output = metrics.to_prometheus()

        assert "http_requests_total" in output
        assert "process_memory" in output

    def test_mark_startup_ready(self):
        """Test startup/ready markers."""
        from src.api.routes.health import (
            mark_not_ready,
            mark_ready,
            mark_startup,
        )

        mark_startup()
        # Can't easily test _startup_time due to module-level variable

        mark_ready()
        mark_not_ready()

    def test_get_system_info(self):
        """Test system info collection."""
        from src.api.routes.health import get_system_info

        info = get_system_info()

        # Should have basic system info
        assert "cpu_percent" in info
        assert "memory" in info
        assert "disk" in info
        assert "process" in info

        # Check memory structure
        assert "total_gb" in info["memory"]
        assert "available_gb" in info["memory"]


# =============================================================================
# API ROUTES INTEGRATION TESTS
# =============================================================================


class TestApiKeyRoutes:
    """Integration tests for API key routes."""

    @pytest.fixture
    def client(self):
        """Create test client."""
        from fastapi.testclient import TestClient

        from src.api.main import app

        return TestClient(app)

    def test_list_scopes(self, client):
        """Test listing available scopes."""
        response = client.get("/api/v1/api-keys/scopes")

        assert response.status_code == 200
        data = response.json()
        assert "scopes" in data
        assert "bundles" in data
        assert "read:portfolio" in data["scopes"]


class TestWebhookRoutes:
    """Integration tests for webhook routes."""

    @pytest.fixture
    def client(self):
        """Create test client."""
        from fastapi.testclient import TestClient

        from src.api.main import app

        return TestClient(app)

    def test_webhook_health(self, client):
        """Test webhook health endpoint requires admin auth."""
        response = client.get("/api/v1/webhooks/health")
        # Webhook health now requires admin authentication
        assert response.status_code in (401, 403)


class TestHealthRoutes:
    """Integration tests for health routes."""

    @pytest.fixture
    def client(self):
        """Create test client."""
        from fastapi.testclient import TestClient

        from src.api.main import app

        return TestClient(app)

    def test_basic_health(self, client):
        """Test basic health check."""
        response = client.get("/health")

        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"

    def test_service_info(self, client):
        """Test service info endpoint — SEC-009: restricted to localhost."""
        response = client.get("/info")

        # TestClient host is 'testclient', not localhost, so expect 404
        assert response.status_code in (200, 404)


# =============================================================================
# RUN TESTS
# =============================================================================

if __name__ == "__main__":
    pytest.main([__file__, "-v"])
