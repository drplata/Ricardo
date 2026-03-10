"""
API Key Management Service

Provides programmatic API access for developers and integrations.

Features:
- API key generation and validation
- Key scopes and permissions (AES-256-GCM encrypted at rest)
- HMAC-SHA256 key hashing (rainbow-table resistant)
- Usage tracking and quotas
- Key rotation support
- Multiple keys per user
- DB-persisted (survives restarts)
"""

import logging
import os
import secrets
import uuid
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


# =============================================================================
# ENUMS AND MODELS
# =============================================================================


class ApiKeyScope(StrEnum):
    """Scopes/permissions for API keys."""

    READ_PORTFOLIO = "read:portfolio"
    WRITE_PORTFOLIO = "write:portfolio"
    READ_ANALYSIS = "read:analysis"
    EXECUTE_ANALYSIS = "execute:analysis"
    READ_MARKET = "read:market"
    PAPER_TRADING = "paper:trading"
    LIVE_TRADING = "live:trading"
    READ_ACCOUNT = "read:account"
    WRITE_ACCOUNT = "write:account"
    ADMIN = "admin"


# Predefined scope bundles
SCOPE_BUNDLES = {
    "read_only": [
        ApiKeyScope.READ_PORTFOLIO,
        ApiKeyScope.READ_ANALYSIS,
        ApiKeyScope.READ_MARKET,
        ApiKeyScope.READ_ACCOUNT,
    ],
    "trading": [
        ApiKeyScope.READ_PORTFOLIO,
        ApiKeyScope.WRITE_PORTFOLIO,
        ApiKeyScope.READ_MARKET,
        ApiKeyScope.PAPER_TRADING,
    ],
    "full_access": [
        ApiKeyScope.READ_PORTFOLIO,
        ApiKeyScope.WRITE_PORTFOLIO,
        ApiKeyScope.READ_ANALYSIS,
        ApiKeyScope.EXECUTE_ANALYSIS,
        ApiKeyScope.READ_MARKET,
        ApiKeyScope.PAPER_TRADING,
        ApiKeyScope.READ_ACCOUNT,
        ApiKeyScope.WRITE_ACCOUNT,
    ],
}


@dataclass
class ApiKey:
    """API key data structure (view model for API responses)."""

    key_id: str
    user_id: str
    name: str
    key_hash: str  # HMAC-SHA256 hash, never the plain key
    key_prefix: str  # First 8 chars for identification
    scopes: list[ApiKeyScope]
    created_at: datetime = field(default_factory=lambda: datetime.now(UTC))
    expires_at: datetime | None = None
    last_used_at: datetime | None = None
    last_used_ip: str | None = None
    is_active: bool = True
    usage_count: int = 0
    rate_limit: int | None = None  # Custom rate limit, None = use default

    def to_dict(self, include_stats: bool = True) -> dict:
        """Convert to dictionary (safe for API response)."""
        result = {
            "key_id": self.key_id,
            "name": self.name,
            "key_prefix": self.key_prefix,
            "scopes": [s.value for s in self.scopes],
            "created_at": self.created_at.isoformat(),
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
            "is_active": self.is_active,
        }

        if include_stats:
            result.update(
                {
                    "last_used_at": self.last_used_at.isoformat() if self.last_used_at else None,
                    "usage_count": self.usage_count,
                }
            )

        return result

    def has_scope(self, scope: ApiKeyScope) -> bool:
        """Check if key has a specific scope."""
        if ApiKeyScope.ADMIN in self.scopes:
            return True
        return scope in self.scopes

    def is_valid(self) -> bool:
        """Check if key is valid (active and not expired)."""
        if not self.is_active:
            return False
        if self.expires_at and datetime.now(UTC) > self.expires_at:
            return False
        return True


@dataclass
class ApiKeyValidation:
    """Result of API key validation."""

    valid: bool
    key: ApiKey | None = None
    user_id: str | None = None
    error: str | None = None


# =============================================================================
# HELPERS
# =============================================================================


def _get_crypto():
    """Lazy import to avoid circular deps and allow fallback."""
    from src.utils.quantum_safe_crypto import get_crypto

    return get_crypto()


def _row_to_api_key(row) -> ApiKey:
    """Convert a UserApiKey ORM row to an ApiKey dataclass."""
    crypto = _get_crypto()
    try:
        scope_strings = crypto.decrypt_json(row.encrypted_scopes)
        scopes = [ApiKeyScope(s) for s in scope_strings]
    except Exception:
        logger.warning("Failed to decrypt scopes for key %s — using empty", row.key_id)
        scopes = []

    return ApiKey(
        key_id=row.key_id,
        user_id=str(row.user_id),
        name=row.name,
        key_hash=row.key_hash,
        key_prefix=row.key_prefix,
        scopes=scopes,
        created_at=row.created_at,
        expires_at=row.expires_at,
        last_used_at=row.last_used_at,
        last_used_ip=row.last_used_ip,
        is_active=row.is_active,
        usage_count=row.usage_count,
        rate_limit=row.rate_limit,
    )


# =============================================================================
# API KEY SERVICE
# =============================================================================


class ApiKeyService:
    """
    Service for managing API keys with DB persistence.

    Keys are stored in the ``user_api_keys`` table with:
    - HMAC-SHA256 hash for fast lookup (replaces bare SHA-256)
    - AES-256-GCM encrypted scopes (quantum-resistant)
    - Usage tracking persisted across restarts

    When no DB session is provided, a per-instance in-memory store is
    used as fallback (useful for unit tests and CLI tooling).
    """

    # Key format: sk_[env]_[random 32 chars]
    KEY_PREFIX = "sk"
    KEY_LENGTH = 32

    def __init__(self):
        self._env = "live" if os.getenv("ENVIRONMENT") == "production" else "test"
        # In-memory fallback — keyed by HMAC hash
        self._mem_by_hash: dict[str, ApiKey] = {}
        # Also keyed by key_id for revoke/rotate lookups
        self._mem_by_id: dict[str, ApiKey] = {}

    def _get_model(self):
        """Lazy import ORM model."""
        from src.database.api_key_models import UserApiKey

        return UserApiKey

    def create_key(
        self,
        user_id: str,
        name: str,
        scopes: list[ApiKeyScope] | None = None,
        scope_bundle: str | None = None,
        expires_in_days: int | None = None,
        rate_limit: int | None = None,
        db: Session | None = None,
    ) -> tuple[str, ApiKey]:
        """
        Create a new API key.

        Returns the plain key (only shown once) and the ApiKey object.
        """
        crypto = _get_crypto()

        # Generate secure random key
        random_part = secrets.token_urlsafe(self.KEY_LENGTH)
        plain_key = f"{self.KEY_PREFIX}_{self._env}_{random_part}"

        # HMAC-SHA256 hash for secure lookup
        key_hash = crypto.hmac_hash(plain_key)
        key_prefix = plain_key[:12]

        # Determine scopes
        if scope_bundle and scope_bundle in SCOPE_BUNDLES:
            key_scopes = SCOPE_BUNDLES[scope_bundle]
        elif scopes:
            key_scopes = scopes
        else:
            key_scopes = SCOPE_BUNDLES["read_only"]

        # Calculate expiration
        expires_at = None
        if expires_in_days:
            expires_at = datetime.now(UTC) + timedelta(days=expires_in_days)

        key_id = str(uuid.uuid4())

        # Encrypt scopes for DB storage
        encrypted_scopes = crypto.encrypt_json([s.value for s in key_scopes])

        # Persist to DB if session provided
        if db is not None:
            UserApiKey = self._get_model()
            row = UserApiKey(
                user_id=int(user_id),
                key_id=key_id,
                key_hash=key_hash,
                key_prefix=key_prefix,
                name=name,
                encrypted_scopes=encrypted_scopes,
                is_active=True,
                expires_at=expires_at,
                rate_limit=rate_limit,
            )
            db.add(row)
            db.commit()
            db.refresh(row)

        api_key = ApiKey(
            key_id=key_id,
            user_id=user_id,
            name=name,
            key_hash=key_hash,
            key_prefix=key_prefix,
            scopes=key_scopes,
            expires_at=expires_at,
            rate_limit=rate_limit,
        )

        # Store in memory fallback when no DB session
        if db is None:
            self._mem_by_hash[key_hash] = api_key
            self._mem_by_id[key_id] = api_key

        logger.info("Created API key %s... for user %s", key_prefix, user_id)
        return plain_key, api_key

    def validate_key(
        self,
        plain_key: str,
        ip_address: str | None = None,
        db: Session | None = None,
    ) -> ApiKeyValidation:
        """
        Validate an API key.

        Looks up by HMAC-SHA256 hash and updates usage statistics.
        """
        if not plain_key or not plain_key.startswith(f"{self.KEY_PREFIX}_"):
            return ApiKeyValidation(valid=False, error="Invalid key format")

        crypto = _get_crypto()
        key_hash = crypto.hmac_hash(plain_key)

        if db is not None:
            UserApiKey = self._get_model()
            row = db.query(UserApiKey).filter(UserApiKey.key_hash == key_hash).first()

            if not row:
                return ApiKeyValidation(valid=False, error="Key not found")

            api_key = _row_to_api_key(row)

            if not api_key.is_active:
                return ApiKeyValidation(valid=False, error="Key is disabled")

            if api_key.expires_at and datetime.now(UTC) > api_key.expires_at:
                return ApiKeyValidation(valid=False, error="Key has expired")

            # Update usage stats in DB
            row.last_used_at = datetime.now(UTC)
            row.last_used_ip = ip_address
            row.usage_count = (row.usage_count or 0) + 1
            db.commit()

            api_key.last_used_at = row.last_used_at
            api_key.last_used_ip = ip_address
            api_key.usage_count = row.usage_count

            return ApiKeyValidation(valid=True, key=api_key, user_id=api_key.user_id)

        # ── In-memory fallback (unit tests / CLI) ──
        api_key = self._mem_by_hash.get(key_hash)
        if not api_key:
            return ApiKeyValidation(valid=False, error="Key not found")

        if not api_key.is_active:
            return ApiKeyValidation(valid=False, error="Key is disabled")

        if api_key.expires_at and datetime.now(UTC) > api_key.expires_at:
            return ApiKeyValidation(valid=False, error="Key has expired")

        api_key.last_used_at = datetime.now(UTC)
        api_key.last_used_ip = ip_address
        api_key.usage_count += 1

        return ApiKeyValidation(valid=True, key=api_key, user_id=api_key.user_id)

    def get_key(self, key_id: str, db: Session | None = None) -> ApiKey | None:
        """Get an API key by ID."""
        if db is not None:
            UserApiKey = self._get_model()
            row = db.query(UserApiKey).filter(UserApiKey.key_id == key_id).first()
            return _row_to_api_key(row) if row else None

        return self._mem_by_id.get(key_id)

    def get_user_keys(
        self,
        user_id: str,
        active_only: bool = True,
        db: Session | None = None,
    ) -> list[ApiKey]:
        """Get all API keys for a user."""
        if db is not None:
            UserApiKey = self._get_model()
            query = db.query(UserApiKey).filter(UserApiKey.user_id == int(user_id))

            if active_only:
                query = query.filter(UserApiKey.is_active.is_(True))

            rows = query.order_by(UserApiKey.created_at.desc()).all()
            return [_row_to_api_key(row) for row in rows]

        # In-memory fallback
        keys = [k for k in self._mem_by_id.values() if k.user_id == user_id]
        if active_only:
            keys = [k for k in keys if k.is_active]
        return sorted(keys, key=lambda k: k.created_at, reverse=True)

    def revoke_key(self, key_id: str, user_id: str, db: Session | None = None) -> bool:
        """Revoke an API key. User must own the key."""
        if db is not None:
            UserApiKey = self._get_model()
            row = (
                db.query(UserApiKey)
                .filter(UserApiKey.key_id == key_id, UserApiKey.user_id == int(user_id))
                .first()
            )
            if not row:
                return False

            row.is_active = False
            row.revoked_at = datetime.now(UTC)
            db.commit()

            logger.info("Revoked API key %s... for user %s", row.key_prefix, user_id)
            return True

        # In-memory fallback
        api_key = self._mem_by_id.get(key_id)
        if not api_key or api_key.user_id != user_id:
            return False

        api_key.is_active = False
        logger.info("Revoked API key %s... for user %s", api_key.key_prefix, user_id)
        return True

    def rotate_key(
        self,
        key_id: str,
        user_id: str,
        db: Session | None = None,
    ) -> tuple[str, ApiKey] | None:
        """Rotate an API key (create new, revoke old)."""
        old_key = self.get_key(key_id, db=db)
        if not old_key or old_key.user_id != user_id:
            return None

        new_plain_key, new_key = self.create_key(
            user_id=user_id,
            name=f"{old_key.name} (rotated)",
            scopes=old_key.scopes,
            rate_limit=old_key.rate_limit,
            db=db,
        )

        self.revoke_key(key_id, user_id, db=db)

        logger.info("Rotated API key %s... -> %s...", old_key.key_prefix, new_key.key_prefix)
        return new_plain_key, new_key

    def update_key_scopes(
        self,
        key_id: str,
        user_id: str,
        scopes: list[ApiKeyScope],
        db: Session | None = None,
    ) -> ApiKey | None:
        """Update the scopes of an API key."""
        if db is None:
            return None

        UserApiKey = self._get_model()
        row = (
            db.query(UserApiKey)
            .filter(UserApiKey.key_id == key_id, UserApiKey.user_id == int(user_id))
            .first()
        )
        if not row:
            return None

        crypto = _get_crypto()
        row.encrypted_scopes = crypto.encrypt_json([s.value for s in scopes])
        db.commit()
        db.refresh(row)

        return _row_to_api_key(row)

    def delete_key(self, key_id: str, user_id: str, db: Session | None = None) -> bool:
        """Permanently delete an API key."""
        if db is None:
            return False

        UserApiKey = self._get_model()
        row = (
            db.query(UserApiKey)
            .filter(UserApiKey.key_id == key_id, UserApiKey.user_id == int(user_id))
            .first()
        )
        if not row:
            return False

        db.delete(row)
        db.commit()

        logger.info("Deleted API key %s... for user %s", row.key_prefix, user_id)
        return True


# =============================================================================
# SINGLETON INSTANCE
# =============================================================================

_api_key_service: ApiKeyService | None = None


def get_api_key_service() -> ApiKeyService:
    """Get the singleton API key service instance."""
    global _api_key_service
    if _api_key_service is None:
        _api_key_service = ApiKeyService()
    return _api_key_service
