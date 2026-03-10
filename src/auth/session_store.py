"""
Session Store Abstraction

Provides a unified interface for session storage with:
- Redis backend for production (horizontal scaling)
- In-memory fallback for development
- JWT token blacklist support

This module addresses the production requirement for persistent
session storage that survives restarts and supports multiple instances.
"""

import json
import logging
import os
import threading
from abc import ABC, abstractmethod
from datetime import UTC, datetime, timedelta
from typing import Any

from src.config.settings import config

logger = logging.getLogger(__name__)

# Redis configuration — read from centralized config
REDIS_URL = config.REDIS_URL
REDIS_ENABLED = os.environ.get("REDIS_ENABLED", "false").lower() == "true"
SESSION_PREFIX = "session:"
TOKEN_BLACKLIST_PREFIX = "token_blacklist:"
USER_SESSIONS_PREFIX = "user_sessions:"


class SessionStoreInterface(ABC):
    """Abstract base class for session storage backends."""

    @abstractmethod
    def store_session(
        self, session_id: str, session_data: dict[str, Any], ttl_seconds: int
    ) -> bool:
        """Store a session with TTL."""
        pass

    @abstractmethod
    def get_session(self, session_id: str) -> dict[str, Any] | None:
        """Retrieve a session by ID."""
        pass

    @abstractmethod
    def delete_session(self, session_id: str) -> bool:
        """Delete a session."""
        pass

    @abstractmethod
    def refresh_session(self, session_id: str, ttl_seconds: int) -> bool:
        """Extend session TTL."""
        pass

    @abstractmethod
    def add_to_blacklist(self, token_jti: str, expires_in_seconds: int) -> bool:
        """Add a token JTI to the blacklist."""
        pass

    @abstractmethod
    def is_blacklisted(self, token_jti: str) -> bool:
        """Check if a token JTI is blacklisted."""
        pass

    @abstractmethod
    def get_user_sessions(self, user_id: int) -> list[str]:
        """Get all session IDs for a user."""
        pass

    @abstractmethod
    def add_user_session(self, user_id: int, session_id: str) -> bool:
        """Associate a session with a user."""
        pass

    @abstractmethod
    def remove_user_session(self, user_id: int, session_id: str) -> bool:
        """Remove a session from user's session list."""
        pass


class InMemorySessionStore(SessionStoreInterface):
    """
    In-memory session store for development.

    WARNING: Sessions are lost on restart. Use Redis in production.
    """

    def __init__(self):
        self._sessions: dict[str, tuple] = {}  # session_id -> (data, expires_at)
        self._blacklist: dict[str, datetime] = {}  # jti -> expires_at
        self._user_sessions: dict[int, set[str]] = {}  # user_id -> set of session_ids
        self._lock = threading.Lock()
        logger.warning("Using in-memory session store. Sessions will be lost on restart.")

    def _cleanup_expired(self):
        """Remove expired entries."""
        now = datetime.now(UTC)

        # Cleanup sessions
        expired_sessions = [sid for sid, (_, exp) in self._sessions.items() if exp < now]
        for sid in expired_sessions:
            self._sessions.pop(sid, None)

        # Cleanup blacklist
        expired_tokens = [jti for jti, exp in self._blacklist.items() if exp < now]
        for jti in expired_tokens:
            self._blacklist.pop(jti, None)

    def store_session(
        self, session_id: str, session_data: dict[str, Any], ttl_seconds: int
    ) -> bool:
        with self._lock:
            self._cleanup_expired()
            expires_at = datetime.now(UTC) + timedelta(seconds=ttl_seconds)
            self._sessions[session_id] = (session_data, expires_at)
            return True

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        with self._lock:
            self._cleanup_expired()
            if session_id not in self._sessions:
                return None
            data, expires_at = self._sessions[session_id]
            if datetime.now(UTC) > expires_at:
                self._sessions.pop(session_id, None)
                return None
            return data

    def delete_session(self, session_id: str) -> bool:
        with self._lock:
            return self._sessions.pop(session_id, None) is not None

    def refresh_session(self, session_id: str, ttl_seconds: int) -> bool:
        with self._lock:
            if session_id not in self._sessions:
                return False
            data, _ = self._sessions[session_id]
            expires_at = datetime.now(UTC) + timedelta(seconds=ttl_seconds)
            self._sessions[session_id] = (data, expires_at)
            return True

    def add_to_blacklist(self, token_jti: str, expires_in_seconds: int) -> bool:
        with self._lock:
            expires_at = datetime.now(UTC) + timedelta(seconds=expires_in_seconds)
            self._blacklist[token_jti] = expires_at
            return True

    def is_blacklisted(self, token_jti: str) -> bool:
        with self._lock:
            if token_jti not in self._blacklist:
                return False
            if datetime.now(UTC) > self._blacklist[token_jti]:
                self._blacklist.pop(token_jti, None)
                return False
            return True

    def get_user_sessions(self, user_id: int) -> list[str]:
        with self._lock:
            return list(self._user_sessions.get(user_id, set()))

    def add_user_session(self, user_id: int, session_id: str) -> bool:
        with self._lock:
            if user_id not in self._user_sessions:
                self._user_sessions[user_id] = set()
            self._user_sessions[user_id].add(session_id)
            return True

    def remove_user_session(self, user_id: int, session_id: str) -> bool:
        with self._lock:
            if user_id in self._user_sessions:
                self._user_sessions[user_id].discard(session_id)
                return True
            return False


class RedisSessionStore(SessionStoreInterface):
    """
    Redis-backed session store for production.

    Provides:
    - Persistent sessions across restarts
    - Horizontal scaling support
    - Automatic expiration via Redis TTL
    """

    def __init__(self, redis_url: str = None):
        self.redis_url = redis_url or REDIS_URL
        self._client = None
        self._connect()

    def _connect(self):
        """Establish Redis connection."""
        try:
            import redis

            self._client = redis.from_url(
                self.redis_url,
                decode_responses=True,
                socket_timeout=5,
                socket_connect_timeout=5,
                retry_on_timeout=True,
            )
            self._client.ping()
            logger.info(f"Redis session store connected: {self.redis_url}")
        except ImportError:
            logger.error("Redis package not installed. Run: pip install redis")
            raise
        except Exception as e:
            logger.error(f"Failed to connect to Redis: {e}")
            raise

    def _make_session_key(self, session_id: str) -> str:
        return f"{SESSION_PREFIX}{session_id}"

    def _make_blacklist_key(self, jti: str) -> str:
        return f"{TOKEN_BLACKLIST_PREFIX}{jti}"

    def _make_user_sessions_key(self, user_id: int) -> str:
        return f"{USER_SESSIONS_PREFIX}{user_id}"

    def store_session(
        self, session_id: str, session_data: dict[str, Any], ttl_seconds: int
    ) -> bool:
        try:
            key = self._make_session_key(session_id)
            self._client.setex(key, ttl_seconds, json.dumps(session_data, default=str))
            return True
        except Exception as e:
            logger.error(f"Failed to store session: {e}")
            return False

    def get_session(self, session_id: str) -> dict[str, Any] | None:
        try:
            key = self._make_session_key(session_id)
            data = self._client.get(key)
            if data:
                return json.loads(data)
            return None
        except Exception as e:
            logger.error(f"Failed to get session: {e}")
            return None

    def delete_session(self, session_id: str) -> bool:
        try:
            key = self._make_session_key(session_id)
            return self._client.delete(key) > 0
        except Exception as e:
            logger.error(f"Failed to delete session: {e}")
            return False

    def refresh_session(self, session_id: str, ttl_seconds: int) -> bool:
        try:
            key = self._make_session_key(session_id)
            return self._client.expire(key, ttl_seconds)
        except Exception as e:
            logger.error(f"Failed to refresh session: {e}")
            return False

    def add_to_blacklist(self, token_jti: str, expires_in_seconds: int) -> bool:
        try:
            key = self._make_blacklist_key(token_jti)
            self._client.setex(key, expires_in_seconds, "1")
            return True
        except Exception as e:
            logger.error(f"Failed to blacklist token: {e}")
            return False

    def is_blacklisted(self, token_jti: str) -> bool:
        try:
            key = self._make_blacklist_key(token_jti)
            return self._client.exists(key) > 0
        except Exception as e:
            logger.error(f"Failed to check blacklist: {e}")
            return False  # Fail open to avoid blocking valid tokens

    def get_user_sessions(self, user_id: int) -> list[str]:
        try:
            key = self._make_user_sessions_key(user_id)
            return list(self._client.smembers(key) or [])
        except Exception as e:
            logger.error(f"Failed to get user sessions: {e}")
            return []

    def add_user_session(self, user_id: int, session_id: str) -> bool:
        try:
            key = self._make_user_sessions_key(user_id)
            self._client.sadd(key, session_id)
            # Set TTL on user sessions set (12 hours max)
            self._client.expire(key, 43200)
            return True
        except Exception as e:
            logger.error(f"Failed to add user session: {e}")
            return False

    def remove_user_session(self, user_id: int, session_id: str) -> bool:
        try:
            key = self._make_user_sessions_key(user_id)
            self._client.srem(key, session_id)
            return True
        except Exception as e:
            logger.error(f"Failed to remove user session: {e}")
            return False


# Global session store instance
_session_store: SessionStoreInterface | None = None


def get_session_store() -> SessionStoreInterface:
    """
    Get the global session store instance.

    Returns RedisSessionStore if REDIS_ENABLED=true and Redis is available,
    otherwise falls back to InMemorySessionStore.
    """
    global _session_store

    if _session_store is not None:
        return _session_store

    if REDIS_ENABLED:
        try:
            _session_store = RedisSessionStore()
            logger.info("Using Redis session store")
            return _session_store
        except Exception as e:
            logger.warning(f"Redis unavailable, falling back to in-memory: {e}")

    _session_store = InMemorySessionStore()
    return _session_store


def reset_session_store():
    """Reset the global session store (for testing)."""
    global _session_store
    _session_store = None
