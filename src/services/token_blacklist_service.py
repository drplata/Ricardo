"""
Token Blacklist Service

Provides JWT token blacklisting for:
- Proper logout (invalidate tokens)
- Security incidents (revoke all user tokens)
- Password changes (invalidate old tokens)

Uses Redis in production, in-memory fallback for development.
"""

import logging
import threading
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta

from src.config.settings import config as app_config

logger = logging.getLogger(__name__)


# =============================================================================
# CONFIGURATION
# =============================================================================


@dataclass
class BlacklistConfig:
    """Token blacklist configuration."""

    # Use Redis in production — read from centralized config
    use_redis: bool = app_config.REDIS_URL != ""
    redis_url: str = app_config.REDIS_URL

    # Token expiry (should match JWT expiry)
    access_token_ttl: int = 1800  # 30 minutes
    refresh_token_ttl: int = 604800  # 7 days

    # Cleanup interval for in-memory store
    cleanup_interval: int = 300  # 5 minutes


# =============================================================================
# IN-MEMORY BLACKLIST (Development)
# =============================================================================


class InMemoryBlacklist:
    """
    In-memory token blacklist for development.

    Not suitable for production with multiple workers.
    """

    def __init__(self):
        self._blacklist: dict[str, datetime] = {}
        self._user_revocations: dict[int, datetime] = {}
        self._lock = threading.Lock()
        self._last_cleanup = datetime.now(UTC)

    def _cleanup_expired(self):
        """Remove expired entries."""
        now = datetime.now(UTC)

        # Only cleanup every 5 minutes
        if (now - self._last_cleanup).seconds < 300:
            return

        with self._lock:
            # Remove expired token entries
            expired = [jti for jti, exp in self._blacklist.items() if exp < now]
            for jti in expired:
                del self._blacklist[jti]

            # Remove old user revocations (older than refresh token TTL)
            cutoff = now - timedelta(days=7)
            old_users = [
                uid for uid, revoked_at in self._user_revocations.items() if revoked_at < cutoff
            ]
            for uid in old_users:
                del self._user_revocations[uid]

            self._last_cleanup = now

            if expired or old_users:
                logger.debug(f"Blacklist cleanup: {len(expired)} tokens, {len(old_users)} users")

    def add_token(self, jti: str, expires_at: datetime) -> bool:
        """Add a token to the blacklist."""
        self._cleanup_expired()

        with self._lock:
            self._blacklist[jti] = expires_at

        logger.debug(f"Token blacklisted: {jti[:8]}...")
        return True

    def is_blacklisted(self, jti: str) -> bool:
        """Check if a token is blacklisted."""
        with self._lock:
            if jti in self._blacklist:
                # Check if not expired
                if self._blacklist[jti] > datetime.now(UTC):
                    return True
                # Clean up expired entry
                del self._blacklist[jti]
        return False

    def revoke_all_user_tokens(self, user_id: int) -> bool:
        """Revoke all tokens for a user (issued before now)."""
        with self._lock:
            self._user_revocations[user_id] = datetime.now(UTC)

        logger.info(f"All tokens revoked for user {user_id}")
        return True

    def is_user_token_revoked(self, user_id: int, token_issued_at: datetime) -> bool:
        """Check if a user's token was issued before revocation."""
        with self._lock:
            if user_id in self._user_revocations:
                return token_issued_at < self._user_revocations[user_id]
        return False

    @property
    def stats(self) -> dict:
        """Get blacklist statistics."""
        with self._lock:
            return {
                "blacklisted_tokens": len(self._blacklist),
                "user_revocations": len(self._user_revocations),
                "storage": "in-memory",
            }


# =============================================================================
# REDIS BLACKLIST (Production)
# =============================================================================


class RedisBlacklist:
    """
    Redis-backed token blacklist for production.

    Supports multiple workers and automatic TTL.
    """

    def __init__(self, redis_url: str):
        try:
            import redis

            self._redis = redis.from_url(redis_url)
            self._redis.ping()
            logger.info("Redis blacklist connected")
        except Exception as e:
            logger.error(f"Redis connection failed: {e}")
            raise

    def _token_key(self, jti: str) -> str:
        """Generate Redis key for token."""
        return f"blacklist:token:{jti}"

    def _user_key(self, user_id: int) -> str:
        """Generate Redis key for user revocation."""
        return f"blacklist:user:{user_id}"

    def add_token(self, jti: str, expires_at: datetime) -> bool:
        """Add a token to the blacklist with TTL."""
        try:
            ttl = int((expires_at - datetime.now(UTC)).total_seconds())
            if ttl > 0:
                self._redis.setex(self._token_key(jti), ttl, "1")
                logger.debug(f"Token blacklisted in Redis: {jti[:8]}...")
                return True
        except Exception as e:
            logger.error(f"Redis blacklist error: {e}")
        return False

    def is_blacklisted(self, jti: str) -> bool:
        """Check if a token is blacklisted."""
        try:
            return self._redis.exists(self._token_key(jti)) > 0
        except Exception as e:
            logger.error(f"Redis check error: {e}")
            return False

    def revoke_all_user_tokens(self, user_id: int) -> bool:
        """Revoke all tokens for a user."""
        try:
            # Store revocation timestamp (7 day TTL)
            self._redis.setex(
                self._user_key(user_id),
                604800,  # 7 days
                datetime.now(UTC).isoformat(),
            )
            logger.info(f"All tokens revoked for user {user_id}")
            return True
        except Exception as e:
            logger.error(f"Redis revocation error: {e}")
            return False

    def is_user_token_revoked(self, user_id: int, token_issued_at: datetime) -> bool:
        """Check if a user's token was issued before revocation."""
        try:
            revoked_at = self._redis.get(self._user_key(user_id))
            if revoked_at:
                revoked_time = datetime.fromisoformat(revoked_at.decode())
                return token_issued_at < revoked_time
        except Exception as e:
            logger.error(f"Redis check error: {e}")
        return False

    @property
    def stats(self) -> dict:
        """Get blacklist statistics."""
        try:
            token_keys = self._redis.keys("blacklist:token:*")
            user_keys = self._redis.keys("blacklist:user:*")
            return {
                "blacklisted_tokens": len(token_keys),
                "user_revocations": len(user_keys),
                "storage": "redis",
            }
        except Exception:
            return {"storage": "redis", "error": "stats unavailable"}


# =============================================================================
# TOKEN BLACKLIST SERVICE
# =============================================================================


class TokenBlacklistService:
    """
    Token blacklist service.

    Automatically selects Redis or in-memory storage based on configuration.
    """

    def __init__(self, config: BlacklistConfig = None):
        self.config = config or BlacklistConfig()

        if self.config.use_redis:
            try:
                self._store = RedisBlacklist(self.config.redis_url)
                logger.info("Token blacklist using Redis")
            except Exception:
                logger.warning("Redis unavailable, falling back to in-memory blacklist")
                self._store = InMemoryBlacklist()
        else:
            self._store = InMemoryBlacklist()
            logger.info("Token blacklist using in-memory storage")

    def blacklist_token(self, jti: str, expires_at: datetime, reason: str = "logout") -> bool:
        """
        Add a token to the blacklist.

        Args:
            jti: JWT ID (unique token identifier)
            expires_at: When the token expires
            reason: Why the token was blacklisted

        Returns:
            True if successfully blacklisted
        """
        result = self._store.add_token(jti, expires_at)
        if result:
            logger.info(f"Token blacklisted ({reason}): {jti[:8]}...")
        return result

    def is_token_blacklisted(self, jti: str) -> bool:
        """Check if a token is blacklisted."""
        return self._store.is_blacklisted(jti)

    def revoke_user_tokens(self, user_id: int, reason: str = "security") -> bool:
        """
        Revoke all tokens for a user.

        Used for:
        - Password changes
        - Security incidents
        - Admin-initiated revocation

        Args:
            user_id: User whose tokens to revoke
            reason: Why tokens are being revoked

        Returns:
            True if successful
        """
        result = self._store.revoke_all_user_tokens(user_id)
        if result:
            logger.info(f"All tokens revoked for user {user_id} ({reason})")
        return result

    def is_user_token_valid(self, user_id: int, jti: str, issued_at: datetime) -> bool:
        """
        Check if a user's token is valid (not blacklisted or revoked).

        Args:
            user_id: User ID from token
            jti: JWT ID
            issued_at: When the token was issued

        Returns:
            True if token is valid
        """
        # Check if specific token is blacklisted
        if self._store.is_blacklisted(jti):
            return False

        # Check if all user tokens were revoked after this one was issued
        if self._store.is_user_token_revoked(user_id, issued_at):
            return False

        return True

    @property
    def stats(self) -> dict:
        """Get service statistics."""
        return self._store.stats


# =============================================================================
# SINGLETON
# =============================================================================

_blacklist_service: TokenBlacklistService | None = None
_service_lock = threading.Lock()


def get_blacklist_service() -> TokenBlacklistService:
    """Get singleton blacklist service instance."""
    global _blacklist_service

    if _blacklist_service is None:
        with _service_lock:
            if _blacklist_service is None:
                _blacklist_service = TokenBlacklistService()

    return _blacklist_service
