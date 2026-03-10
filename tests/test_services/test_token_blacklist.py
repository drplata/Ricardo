"""
Tests for Token Blacklist Service
"""

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest

from src.services.token_blacklist_service import (
    BlacklistConfig,
    InMemoryBlacklist,
    TokenBlacklistService,
    get_blacklist_service,
)

# =============================================================================
# FIXTURES
# =============================================================================


@pytest.fixture
def blacklist_service():
    """Create a fresh blacklist service for testing."""
    # Force in-memory store
    config = BlacklistConfig(use_redis=False)
    return TokenBlacklistService(config)


@pytest.fixture
def in_memory_blacklist():
    """Create a fresh in-memory blacklist."""
    return InMemoryBlacklist()


# =============================================================================
# IN-MEMORY BLACKLIST TESTS
# =============================================================================


class TestInMemoryBlacklist:
    """Tests for in-memory blacklist."""

    def test_add_and_check_token(self, in_memory_blacklist):
        """Test adding and checking a token."""
        jti = "test-token-123"
        expires = datetime.now(UTC) + timedelta(hours=1)

        result = in_memory_blacklist.add_token(jti, expires)
        assert result is True
        assert in_memory_blacklist.is_blacklisted(jti) is True

    def test_non_blacklisted_token(self, in_memory_blacklist):
        """Test that non-blacklisted tokens return False."""
        assert in_memory_blacklist.is_blacklisted("non-existent") is False

    def test_expired_token_removed(self, in_memory_blacklist):
        """Test that expired tokens are not considered blacklisted."""
        jti = "expired-token"
        expires = datetime.now(UTC) - timedelta(hours=1)  # Already expired

        in_memory_blacklist.add_token(jti, expires)
        assert in_memory_blacklist.is_blacklisted(jti) is False

    def test_revoke_all_user_tokens(self, in_memory_blacklist):
        """Test revoking all tokens for a user."""
        user_id = 123

        result = in_memory_blacklist.revoke_all_user_tokens(user_id)
        assert result is True

        # Tokens issued before revocation should be invalid
        old_time = datetime.now(UTC) - timedelta(minutes=5)
        assert in_memory_blacklist.is_user_token_revoked(user_id, old_time) is True

        # Tokens issued after revocation should be valid
        new_time = datetime.now(UTC) + timedelta(minutes=5)
        assert in_memory_blacklist.is_user_token_revoked(user_id, new_time) is False

    def test_stats(self, in_memory_blacklist):
        """Test getting statistics."""
        # Add some tokens
        in_memory_blacklist.add_token("token1", datetime.now(UTC) + timedelta(hours=1))
        in_memory_blacklist.add_token("token2", datetime.now(UTC) + timedelta(hours=1))
        in_memory_blacklist.revoke_all_user_tokens(1)

        stats = in_memory_blacklist.stats
        assert stats["blacklisted_tokens"] == 2
        assert stats["user_revocations"] == 1
        assert stats["storage"] == "in-memory"


# =============================================================================
# TOKEN BLACKLIST SERVICE TESTS
# =============================================================================


class TestTokenBlacklistService:
    """Tests for token blacklist service."""

    def test_blacklist_token(self, blacklist_service):
        """Test blacklisting a token."""
        jti = "service-test-token"
        expires = datetime.now(UTC) + timedelta(hours=1)

        result = blacklist_service.blacklist_token(jti, expires, reason="test")
        assert result is True

    def test_is_token_blacklisted(self, blacklist_service):
        """Test checking if token is blacklisted."""
        jti = "check-test-token"
        expires = datetime.now(UTC) + timedelta(hours=1)

        assert blacklist_service.is_token_blacklisted(jti) is False

        blacklist_service.blacklist_token(jti, expires)
        assert blacklist_service.is_token_blacklisted(jti) is True

    def test_revoke_user_tokens(self, blacklist_service):
        """Test revoking all user tokens."""
        user_id = 456

        result = blacklist_service.revoke_user_tokens(user_id, reason="password_change")
        assert result is True

    def test_is_user_token_valid(self, blacklist_service):
        """Test comprehensive token validity check."""
        user_id = 789
        jti = "user-token-test"
        issued_at = datetime.now(UTC)

        # Token should be valid initially
        assert blacklist_service.is_user_token_valid(user_id, jti, issued_at) is True

        # Blacklist the specific token
        blacklist_service.blacklist_token(jti, datetime.now(UTC) + timedelta(hours=1))
        assert blacklist_service.is_user_token_valid(user_id, jti, issued_at) is False

    def test_user_revocation_invalidates_old_tokens(self, blacklist_service):
        """Test that user revocation invalidates tokens issued before."""
        user_id = 999
        jti = "old-token"
        old_issued_at = datetime.now(UTC) - timedelta(minutes=10)

        # Revoke all tokens
        blacklist_service.revoke_user_tokens(user_id)

        # Old token should be invalid
        assert blacklist_service.is_user_token_valid(user_id, jti, old_issued_at) is False

        # New token should be valid
        new_jti = "new-token"
        new_issued_at = datetime.now(UTC) + timedelta(minutes=1)
        assert blacklist_service.is_user_token_valid(user_id, new_jti, new_issued_at) is True

    def test_stats(self, blacklist_service):
        """Test getting service statistics."""
        stats = blacklist_service.stats
        assert "blacklisted_tokens" in stats
        assert "user_revocations" in stats
        assert "storage" in stats


# =============================================================================
# SINGLETON TESTS
# =============================================================================


class TestSingleton:
    """Tests for singleton pattern."""

    def test_get_blacklist_service_returns_same_instance(self):
        """Test singleton returns same instance."""
        # Reset singleton
        import src.services.token_blacklist_service as module

        module._blacklist_service = None

        service1 = get_blacklist_service()
        service2 = get_blacklist_service()

        assert service1 is service2


# =============================================================================
# REDIS BLACKLIST TESTS (Mocked)
# =============================================================================


class TestRedisBlacklist:
    """Tests for Redis blacklist with mocked Redis."""

    @patch("redis.from_url")
    def test_redis_initialization(self, mock_redis):
        """Test Redis blacklist initialization."""
        mock_client = MagicMock()
        mock_redis.return_value = mock_client
        mock_client.ping.return_value = True

        from src.services.token_blacklist_service import RedisBlacklist

        RedisBlacklist("redis://localhost:6379/0")

        mock_redis.assert_called_once()
        mock_client.ping.assert_called_once()

    @patch("redis.from_url")
    def test_redis_add_token(self, mock_redis):
        """Test adding token to Redis blacklist."""
        mock_client = MagicMock()
        mock_redis.return_value = mock_client

        from src.services.token_blacklist_service import RedisBlacklist

        blacklist = RedisBlacklist("redis://localhost:6379/0")

        jti = "redis-test-token"
        expires = datetime.now(UTC) + timedelta(hours=1)

        result = blacklist.add_token(jti, expires)

        assert result is True
        mock_client.setex.assert_called_once()

    @patch("redis.from_url")
    def test_redis_is_blacklisted(self, mock_redis):
        """Test checking blacklist in Redis."""
        mock_client = MagicMock()
        mock_redis.return_value = mock_client
        mock_client.exists.return_value = 1

        from src.services.token_blacklist_service import RedisBlacklist

        blacklist = RedisBlacklist("redis://localhost:6379/0")

        result = blacklist.is_blacklisted("some-token")

        assert result is True
        mock_client.exists.assert_called_once()
