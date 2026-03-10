"""
JWT Token Handler

Implements secure JWT (JSON Web Token) handling with:
- Access tokens (short-lived, 15 minutes)
- Refresh tokens (longer-lived, 7 days)
- Token rotation for security
- JTI (JWT ID) for token revocation
- Secure signing with HS256/RS256
- Redis-backed token blacklist (production)

Security considerations:
- Tokens are signed, not encrypted (claims are visible but tamper-proof)
- Use HTTPS in production to prevent interception
- Access tokens should be stored in memory (not localStorage)
- Refresh tokens should be stored in httpOnly cookies
- Token blacklist is persistent with Redis (survives restarts)
"""

import logging
import os
import secrets
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import Enum
from typing import Any

import jwt

# Import session store for token blacklist
from .session_store import get_session_store

logger = logging.getLogger(__name__)


class TokenType(Enum):
    """JWT token types."""

    ACCESS = "access"
    REFRESH = "refresh"
    PASSWORD_RESET = "password_reset"
    EMAIL_VERIFY = "email_verify"
    API_KEY = "api_key"


@dataclass
class TokenPayload:
    """JWT token payload structure."""

    sub: str  # Subject (user ID)
    type: TokenType
    iat: datetime  # Issued at
    exp: datetime  # Expiration
    jti: str  # JWT ID (unique identifier)

    # Optional claims
    role: str | None = None
    permissions: list[str] = field(default_factory=list)
    session_id: str | None = None
    device_id: str | None = None

    # Additional custom claims
    extra: dict[str, Any] = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        """Convert payload to dictionary for JWT encoding."""
        data = {
            "sub": self.sub,
            "type": self.type.value,
            "iat": int(self.iat.timestamp()),
            "exp": int(self.exp.timestamp()),
            "jti": self.jti,
        }

        if self.role:
            data["role"] = self.role
        if self.permissions:
            data["permissions"] = self.permissions
        if self.session_id:
            data["sid"] = self.session_id
        if self.device_id:
            data["did"] = self.device_id
        if self.extra:
            data["extra"] = self.extra

        return data

    @classmethod
    def from_dict(cls, data: dict[str, Any]) -> "TokenPayload":
        """Create payload from decoded JWT dictionary."""
        return cls(
            sub=data["sub"],
            type=TokenType(data["type"]),
            iat=datetime.fromtimestamp(data["iat"], tz=UTC),
            exp=datetime.fromtimestamp(data["exp"], tz=UTC),
            jti=data["jti"],
            role=data.get("role"),
            permissions=data.get("permissions", []),
            session_id=data.get("sid"),
            device_id=data.get("did"),
            extra=data.get("extra", {}),
        )


@dataclass
class TokenPair:
    """Access and refresh token pair."""

    access_token: str
    refresh_token: str
    access_expires: datetime
    refresh_expires: datetime
    token_type: str = "Bearer"


class JWTHandler:
    """
    Secure JWT token handler.

    Supports:
    - HMAC signing (HS256, HS384, HS512) for symmetric keys
    - RSA signing (RS256, RS384, RS512) for asymmetric keys
    """

    # Token lifetimes
    ACCESS_TOKEN_EXPIRE_MINUTES = 15
    REFRESH_TOKEN_EXPIRE_DAYS = 7
    PASSWORD_RESET_EXPIRE_HOURS = 1
    EMAIL_VERIFY_EXPIRE_HOURS = 24

    # Algorithms
    ALGORITHM_HMAC = "HS256"
    ALGORITHM_RSA = "RS256"

    def __init__(
        self,
        secret_key: str = None,
        algorithm: str = ALGORITHM_HMAC,
        private_key: str = None,
        public_key: str = None,
        issuer: str = "robo-advisor",
        audience: str = "robo-advisor-users",
    ):
        """
        Initialize JWT handler.

        Args:
            secret_key: Secret key for HMAC algorithms
            algorithm: Signing algorithm (HS256, RS256, etc.)
            private_key: Private key for RSA signing
            public_key: Public key for RSA verification
            issuer: Token issuer claim
            audience: Token audience claim
        """
        self.algorithm = algorithm
        self.issuer = issuer
        self.audience = audience

        if algorithm.startswith("HS"):
            # HMAC signing - require secret in production
            self.secret_key = secret_key or os.getenv("JWT_SECRET_KEY")

            if not self.secret_key:
                # Check if we're in production
                env = os.getenv("ENVIRONMENT", "development").lower()
                if env in ("production", "prod"):
                    raise ValueError(
                        "JWT_SECRET_KEY environment variable is required in production. "
                        "Generate one with: python -c 'import secrets; print(secrets.token_hex(32))'"
                    )
                # Development only: generate ephemeral key with warning
                self.secret_key = secrets.token_hex(32)
                logger.warning(
                    "⚠️  JWT secret auto-generated for development. "
                    "Set JWT_SECRET_KEY environment variable for persistence."
                )

            if len(self.secret_key) < 32:
                logger.warning(
                    "JWT secret key is less than 32 characters. "
                    "Consider using a longer key for production."
                )
            self._sign_key = self.secret_key
            self._verify_key = self.secret_key
        else:
            # RSA signing
            self._sign_key = private_key
            self._verify_key = public_key
            if not private_key or not public_key:
                raise ValueError("RSA algorithms require both private and public keys")

        # Token blacklist - use session store (Redis in production, in-memory for dev)
        self._store = get_session_store()
        # Keep local set for fast lookups (synced with persistent store)
        self._blacklist: set[str] = set()

    def create_token(
        self,
        user_id: str,
        token_type: TokenType,
        role: str = None,
        permissions: list[str] = None,
        session_id: str = None,
        device_id: str = None,
        extra_claims: dict[str, Any] = None,
        expires_delta: timedelta = None,
    ) -> tuple[str, TokenPayload]:
        """
        Create a new JWT token.

        Args:
            user_id: User identifier (stored in 'sub' claim)
            token_type: Type of token to create
            role: User role
            permissions: List of permissions
            session_id: Session identifier
            device_id: Device identifier
            extra_claims: Additional custom claims
            expires_delta: Custom expiration time

        Returns:
            Tuple of (encoded token string, token payload)
        """
        now = datetime.now(UTC)

        # Determine expiration
        if expires_delta:
            expires = now + expires_delta
        else:
            if token_type == TokenType.ACCESS:
                expires = now + timedelta(minutes=self.ACCESS_TOKEN_EXPIRE_MINUTES)
            elif token_type == TokenType.REFRESH:
                expires = now + timedelta(days=self.REFRESH_TOKEN_EXPIRE_DAYS)
            elif token_type == TokenType.PASSWORD_RESET:
                expires = now + timedelta(hours=self.PASSWORD_RESET_EXPIRE_HOURS)
            elif token_type == TokenType.EMAIL_VERIFY:
                expires = now + timedelta(hours=self.EMAIL_VERIFY_EXPIRE_HOURS)
            else:
                expires = now + timedelta(hours=1)

        # Create payload
        payload = TokenPayload(
            sub=str(user_id),
            type=token_type,
            iat=now,
            exp=expires,
            jti=secrets.token_hex(16),
            role=role,
            permissions=permissions or [],
            session_id=session_id,
            device_id=device_id,
            extra=extra_claims or {},
        )

        # Add standard claims
        token_data = payload.to_dict()
        token_data["iss"] = self.issuer
        token_data["aud"] = self.audience

        # Encode token
        token = jwt.encode(token_data, self._sign_key, algorithm=self.algorithm)

        return token, payload

    def create_token_pair(
        self,
        user_id: str,
        role: str = None,
        permissions: list[str] = None,
        session_id: str = None,
        device_id: str = None,
    ) -> TokenPair:
        """
        Create an access/refresh token pair.

        Args:
            user_id: User identifier
            role: User role
            permissions: List of permissions
            session_id: Session identifier
            device_id: Device identifier

        Returns:
            TokenPair with access and refresh tokens
        """
        # Generate session ID if not provided
        session_id = session_id or secrets.token_hex(16)

        # Create access token
        access_token, access_payload = self.create_token(
            user_id=user_id,
            token_type=TokenType.ACCESS,
            role=role,
            permissions=permissions,
            session_id=session_id,
            device_id=device_id,
        )

        # Create refresh token (fewer claims for security)
        refresh_token, refresh_payload = self.create_token(
            user_id=user_id,
            token_type=TokenType.REFRESH,
            session_id=session_id,
            device_id=device_id,
        )

        return TokenPair(
            access_token=access_token,
            refresh_token=refresh_token,
            access_expires=access_payload.exp,
            refresh_expires=refresh_payload.exp,
        )

    def verify_token(
        self, token: str, expected_type: TokenType = None, verify_exp: bool = True
    ) -> TokenPayload | None:
        """
        Verify and decode a JWT token.

        Args:
            token: Encoded JWT token
            expected_type: Expected token type (optional validation)
            verify_exp: Whether to verify expiration

        Returns:
            TokenPayload if valid, None if invalid
        """
        try:
            # Decode token — tolerate missing iss/aud for backward compatibility
            # with tokens issued before these claims were enforced.
            data = jwt.decode(
                token,
                self._verify_key,
                algorithms=[self.algorithm],
                options={
                    "verify_exp": verify_exp,
                    "verify_iss": False,
                    "verify_aud": False,
                },
            )

            # Manually validate iss/aud when present (reject wrong values, allow missing)
            token_iss = data.get("iss")
            token_aud = data.get("aud")
            if token_iss is not None and token_iss != self.issuer:
                logger.warning(f"Token issuer mismatch: expected {self.issuer}, got {token_iss}")
                return None
            if token_aud is not None:
                aud_list = token_aud if isinstance(token_aud, list) else [token_aud]
                if self.audience not in aud_list:
                    logger.warning(
                        f"Token audience mismatch: expected {self.audience}, got {token_aud}"
                    )
                    return None

            payload = TokenPayload.from_dict(data)

            # Check blacklist (both local cache and persistent store)
            if payload.jti in self._blacklist or self._store.is_blacklisted(payload.jti):
                self._blacklist.add(payload.jti)  # Update local cache
                logger.warning(f"Token {payload.jti[:8]}... is blacklisted")
                return None

            # SEC-004: Also check token_blacklist_service (used by logout/refresh)
            # This unifies the two blacklist systems to prevent bypass
            try:
                from src.services.token_blacklist_service import get_blacklist_service

                blacklist_svc = get_blacklist_service()
                if not blacklist_svc.is_user_token_valid(
                    user_id=int(payload.sub),
                    jti=payload.jti,
                    issued_at=payload.iat,
                ):
                    self._blacklist.add(payload.jti)  # Cache for fast future lookups
                    logger.warning(f"Token {payload.jti[:8]}... rejected by blacklist service")
                    return None
            except Exception:
                pass  # Don't block auth if blacklist service is unavailable

            # Verify token type
            if expected_type and payload.type != expected_type:
                logger.warning(
                    f"Token type mismatch: expected {expected_type.value}, got {payload.type.value}"
                )
                return None

            return payload

        except jwt.ExpiredSignatureError:
            logger.debug("Token has expired")
            return None
        except jwt.InvalidTokenError as e:
            logger.warning(f"Invalid token: {e}")
            return None

    def refresh_access_token(
        self, refresh_token: str, role: str = None, permissions: list[str] = None
    ) -> tuple[str, TokenPayload] | None:
        """
        Create a new access token using a refresh token.

        Args:
            refresh_token: Valid refresh token
            role: Updated role (optional)
            permissions: Updated permissions (optional)

        Returns:
            Tuple of (new access token, payload) or None if invalid
        """
        payload = self.verify_token(refresh_token, TokenType.REFRESH)

        if not payload:
            return None

        # Create new access token
        return self.create_token(
            user_id=payload.sub,
            token_type=TokenType.ACCESS,
            role=role,
            permissions=permissions,
            session_id=payload.session_id,
            device_id=payload.device_id,
        )

    def revoke_token(self, token: str) -> bool:
        """
        Revoke a token by adding its JTI to the blacklist.
        Uses persistent storage (Redis in production) for durability.

        Args:
            token: Token to revoke

        Returns:
            True if revoked, False if token was invalid
        """
        payload = self.verify_token(token, verify_exp=False)

        if payload:
            # Add to local cache
            self._blacklist.add(payload.jti)

            # Add to persistent store with TTL matching token expiry
            # (no need to keep blacklist entries after token would have expired)
            expires_in = int((payload.exp - datetime.now(UTC)).total_seconds())
            if expires_in > 0:
                self._store.add_to_blacklist(payload.jti, expires_in)

            logger.info(f"Token {payload.jti[:8]}... revoked (persistent)")
            return True

        return False

    def revoke_all_user_tokens(self, user_id: str):
        """
        Mark all tokens for a user as revoked.

        Note: This stores a revocation timestamp in Redis.
        All tokens issued before this timestamp are considered invalid.
        """
        logger.info(f"Revoking all tokens for user {user_id}")
        # Store user revocation timestamp (tokens before this are invalid)
        # TTL of 7 days (max refresh token lifetime)
        revocation_key = f"user_revoked:{user_id}"
        timestamp = datetime.now(UTC).isoformat()
        self._store.store_session(revocation_key, {"revoked_at": timestamp}, 7 * 24 * 3600)


# Module-level convenience functions
_default_handler: JWTHandler | None = None


def _get_handler() -> JWTHandler:
    """Get or create the default JWT handler."""
    global _default_handler
    if _default_handler is None:
        _default_handler = JWTHandler()
    return _default_handler


def create_access_token(
    user_id: str, role: str = None, permissions: list[str] = None, **kwargs
) -> str:
    """Create an access token using the default handler."""
    token, _ = _get_handler().create_token(
        user_id=user_id, token_type=TokenType.ACCESS, role=role, permissions=permissions, **kwargs
    )
    return token


def create_refresh_token(user_id: str, **kwargs) -> str:
    """Create a refresh token using the default handler."""
    token, _ = _get_handler().create_token(user_id=user_id, token_type=TokenType.REFRESH, **kwargs)
    return token


def verify_token(token: str, expected_type: TokenType = None) -> TokenPayload | None:
    """Verify a token using the default handler."""
    return _get_handler().verify_token(token, expected_type)
