"""Coverage tests for src/auth/session_store.py — InMemorySessionStore + RedisSessionStore."""

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

from src.auth.session_store import (
    SESSION_PREFIX,
    TOKEN_BLACKLIST_PREFIX,
    USER_SESSIONS_PREFIX,
    InMemorySessionStore,
    RedisSessionStore,
)

# ============================================================================
# Constants
# ============================================================================


class TestConstants:
    def test_session_prefix(self):
        assert SESSION_PREFIX == "session:"

    def test_token_blacklist_prefix(self):
        assert TOKEN_BLACKLIST_PREFIX == "token_blacklist:"

    def test_user_sessions_prefix(self):
        assert USER_SESSIONS_PREFIX == "user_sessions:"


# ============================================================================
# InMemorySessionStore
# ============================================================================


class TestInMemorySessionStore:
    def setup_method(self):
        self.store = InMemorySessionStore()

    def test_store_and_get(self):
        self.store.store_session("s1", {"user_id": 1}, 3600)
        data = self.store.get_session("s1")
        assert data == {"user_id": 1}

    def test_get_nonexistent(self):
        assert self.store.get_session("no_such_session") is None

    def test_delete_session(self):
        self.store.store_session("s2", {"user_id": 2}, 3600)
        assert self.store.delete_session("s2") is True
        assert self.store.get_session("s2") is None

    def test_delete_nonexistent(self):
        assert self.store.delete_session("nope") is False

    def test_refresh_session(self):
        self.store.store_session("s3", {"user_id": 3}, 10)
        result = self.store.refresh_session("s3", 7200)
        assert result is True
        # Should still be accessible
        assert self.store.get_session("s3") is not None

    def test_refresh_nonexistent(self):
        assert self.store.refresh_session("nope", 3600) is False

    def test_expired_session_returns_none(self):
        self.store.store_session("exp", {"data": "old"}, 1)
        # Manually expire it
        self.store._sessions["exp"] = ({"data": "old"}, datetime.now(UTC) - timedelta(seconds=10))
        assert self.store.get_session("exp") is None

    def test_add_to_blacklist(self):
        result = self.store.add_to_blacklist("jti123", 3600)
        assert result is True

    def test_is_blacklisted(self):
        self.store.add_to_blacklist("jti_bl", 3600)
        assert self.store.is_blacklisted("jti_bl") is True

    def test_is_not_blacklisted(self):
        assert self.store.is_blacklisted("unknown_jti") is False

    def test_expired_blacklist_entry(self):
        self.store.add_to_blacklist("jti_old", 1)
        # Manually expire it
        self.store._blacklist["jti_old"] = datetime.now(UTC) - timedelta(seconds=10)
        assert self.store.is_blacklisted("jti_old") is False

    def test_get_user_sessions_empty(self):
        assert self.store.get_user_sessions(999) == []

    def test_add_user_session(self):
        self.store.add_user_session(1, "sess_a")
        self.store.add_user_session(1, "sess_b")
        sessions = self.store.get_user_sessions(1)
        assert set(sessions) == {"sess_a", "sess_b"}

    def test_remove_user_session(self):
        self.store.add_user_session(2, "sess_c")
        result = self.store.remove_user_session(2, "sess_c")
        assert result is True
        assert self.store.get_user_sessions(2) == []

    def test_remove_user_session_unknown_user(self):
        assert self.store.remove_user_session(999, "sess_x") is False

    def test_cleanup_expired(self):
        # Add expired and valid sessions
        now = datetime.now(UTC)
        self.store._sessions["old1"] = ({"x": 1}, now - timedelta(seconds=100))
        self.store._sessions["valid1"] = ({"x": 2}, now + timedelta(seconds=100))
        self.store._blacklist["old_jti"] = now - timedelta(seconds=100)
        self.store._blacklist["valid_jti"] = now + timedelta(seconds=100)

        # Trigger cleanup via store_session
        self.store.store_session("trigger", {"t": 1}, 60)

        assert "old1" not in self.store._sessions
        assert "valid1" in self.store._sessions
        assert "old_jti" not in self.store._blacklist
        assert "valid_jti" in self.store._blacklist


# ============================================================================
# RedisSessionStore — key generation and error paths
# ============================================================================


class TestRedisSessionStoreKeys:
    @patch("redis.from_url")
    def setup_method(self, method, mock_redis):
        mock_client = MagicMock()
        mock_redis.return_value = mock_client
        self.store = RedisSessionStore(redis_url="redis://localhost:6379/0")
        self.mock_client = mock_client

    def test_make_session_key(self):
        assert self.store._make_session_key("abc") == "session:abc"

    def test_make_blacklist_key(self):
        assert self.store._make_blacklist_key("jti1") == "token_blacklist:jti1"

    def test_make_user_sessions_key(self):
        assert self.store._make_user_sessions_key(42) == "user_sessions:42"

    def test_store_session(self):
        result = self.store.store_session("s1", {"user": 1}, 3600)
        assert result is True
        self.mock_client.setex.assert_called_once()

    def test_store_session_error(self):
        self.mock_client.setex.side_effect = Exception("redis down")
        result = self.store.store_session("s2", {"user": 2}, 3600)
        assert result is False

    def test_get_session_found(self):
        self.mock_client.get.return_value = '{"user": 1}'
        data = self.store.get_session("s1")
        assert data == {"user": 1}

    def test_get_session_not_found(self):
        self.mock_client.get.return_value = None
        assert self.store.get_session("nope") is None

    def test_get_session_error(self):
        self.mock_client.get.side_effect = Exception("redis down")
        assert self.store.get_session("s3") is None

    def test_delete_session(self):
        self.mock_client.delete.return_value = 1
        assert self.store.delete_session("s1") is True

    def test_delete_session_not_found(self):
        self.mock_client.delete.return_value = 0
        assert self.store.delete_session("nope") is False

    def test_delete_session_error(self):
        self.mock_client.delete.side_effect = Exception("redis down")
        assert self.store.delete_session("s1") is False

    def test_refresh_session(self):
        self.mock_client.expire.return_value = True
        assert self.store.refresh_session("s1", 7200) is True

    def test_refresh_session_error(self):
        self.mock_client.expire.side_effect = Exception("redis down")
        assert self.store.refresh_session("s1", 7200) is False

    def test_add_to_blacklist(self):
        result = self.store.add_to_blacklist("jti1", 3600)
        assert result is True
        self.mock_client.setex.assert_called()

    def test_add_to_blacklist_error(self):
        self.mock_client.setex.side_effect = Exception("redis down")
        assert self.store.add_to_blacklist("jti2", 3600) is False

    def test_is_blacklisted_true(self):
        self.mock_client.exists.return_value = 1
        assert self.store.is_blacklisted("jti1") is True

    def test_is_blacklisted_false(self):
        self.mock_client.exists.return_value = 0
        assert self.store.is_blacklisted("jti2") is False

    def test_is_blacklisted_error(self):
        self.mock_client.exists.side_effect = Exception("redis down")
        assert self.store.is_blacklisted("jti3") is False

    def test_get_user_sessions(self):
        self.mock_client.smembers.return_value = {"s1", "s2"}
        sessions = self.store.get_user_sessions(1)
        assert set(sessions) == {"s1", "s2"}

    def test_get_user_sessions_error(self):
        self.mock_client.smembers.side_effect = Exception("redis down")
        assert self.store.get_user_sessions(1) == []

    def test_add_user_session(self):
        result = self.store.add_user_session(1, "s1")
        assert result is True
        self.mock_client.sadd.assert_called_once()
        self.mock_client.expire.assert_called()

    def test_add_user_session_error(self):
        self.mock_client.sadd.side_effect = Exception("redis down")
        assert self.store.add_user_session(1, "s1") is False

    def test_remove_user_session(self):
        result = self.store.remove_user_session(1, "s1")
        assert result is True
        self.mock_client.srem.assert_called_once()

    def test_remove_user_session_error(self):
        self.mock_client.srem.side_effect = Exception("redis down")
        assert self.store.remove_user_session(1, "s1") is False
