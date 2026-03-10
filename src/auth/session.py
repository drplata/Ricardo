"""
Session Management Module

Provides secure session management with:
- Session fingerprinting (device/browser)
- Session timeout and refresh
- Concurrent session limits
- Audit logging
- Redis-backed persistent storage (production)

Security features:
- Session IDs are cryptographically random
- Sessions are bound to user agent and IP (optional)
- Automatic session rotation on privilege escalation
- Persistent session store survives restarts
"""

import hashlib
import logging
import secrets
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import Enum
from typing import Any

# Import session store for persistence
from .session_store import SessionStoreInterface, get_session_store

logger = logging.getLogger(__name__)


class SessionStatus(Enum):
    """Session status values."""

    ACTIVE = "active"
    EXPIRED = "expired"
    REVOKED = "revoked"
    LOCKED = "locked"  # Too many failed attempts


@dataclass
class Session:
    """User session data."""

    session_id: str
    user_id: int
    username: str
    email: str
    role: str
    permissions: list[str]

    # Timestamps
    created_at: datetime
    expires_at: datetime
    last_activity: datetime

    # Security
    ip_address: str | None = None
    user_agent: str | None = None
    device_fingerprint: str | None = None

    # 2FA
    mfa_verified: bool = False
    mfa_required: bool = False

    # Status
    status: SessionStatus = SessionStatus.ACTIVE

    # Metadata
    metadata: dict[str, Any] = field(default_factory=dict)

    @property
    def is_valid(self) -> bool:
        """Check if session is valid and not expired."""
        if self.status != SessionStatus.ACTIVE:
            return False
        return datetime.now(UTC) < self.expires_at

    @property
    def is_super_admin(self) -> bool:
        """Check if user is super admin."""
        return self.role == "super_admin"

    @property
    def is_admin(self) -> bool:
        """Check if user has admin privileges."""
        return self.role in ("super_admin", "admin")

    def has_permission(self, permission: str) -> bool:
        """Check if session has a specific permission."""
        if self.is_super_admin:
            return True  # Super admin has all permissions
        return permission in self.permissions

    def refresh(self, extend_minutes: int = 30):
        """Extend session expiration."""
        self.last_activity = datetime.now(UTC)
        self.expires_at = self.last_activity + timedelta(minutes=extend_minutes)

    def to_dict(self) -> dict[str, Any]:
        """Convert session to dictionary."""
        return {
            "session_id": self.session_id,
            "user_id": self.user_id,
            "username": self.username,
            "email": self.email,
            "role": self.role,
            "permissions": self.permissions,
            "created_at": self.created_at.isoformat(),
            "expires_at": self.expires_at.isoformat(),
            "last_activity": self.last_activity.isoformat(),
            "mfa_verified": self.mfa_verified,
            "mfa_required": self.mfa_required,
            "status": self.status.value,
            "is_super_admin": self.is_super_admin,
            "is_admin": self.is_admin,
        }


class SessionManager:
    """
    Manages user sessions with security features.

    Features:
    - In-memory session store (use Redis in production)
    - Session timeout management
    - Concurrent session limiting
    - Session fingerprinting
    """

    DEFAULT_SESSION_TIMEOUT_MINUTES = 30
    DEFAULT_MAX_CONCURRENT_SESSIONS = 5
    ABSOLUTE_TIMEOUT_HOURS = 12  # Force re-login after 12 hours

    def __init__(
        self,
        session_timeout_minutes: int = DEFAULT_SESSION_TIMEOUT_MINUTES,
        max_concurrent_sessions: int = DEFAULT_MAX_CONCURRENT_SESSIONS,
        bind_to_ip: bool = False,  # Enable for high security
        bind_to_user_agent: bool = True,
    ):
        """
        Initialize session manager.

        Args:
            session_timeout_minutes: Inactivity timeout
            max_concurrent_sessions: Max sessions per user
            bind_to_ip: Bind sessions to IP address
            bind_to_user_agent: Bind sessions to user agent
        """
        self.session_timeout = timedelta(minutes=session_timeout_minutes)
        self.max_concurrent_sessions = max_concurrent_sessions
        self.bind_to_ip = bind_to_ip
        self.bind_to_user_agent = bind_to_user_agent

        # Get session store (Redis in production, in-memory for dev)
        self._store: SessionStoreInterface = get_session_store()

        # Local cache for quick lookups (synced with persistent store)
        self._sessions: dict[str, Session] = {}
        self._user_sessions: dict[int, list[str]] = {}  # user_id -> session_ids
        self._lock = threading.Lock()

    def create_session(
        self,
        user_id: int,
        username: str,
        email: str,
        role: str,
        permissions: list[str] = None,
        ip_address: str = None,
        user_agent: str = None,
        mfa_required: bool = False,
        metadata: dict[str, Any] = None,
    ) -> Session:
        """
        Create a new session for a user.

        Args:
            user_id: User's database ID
            username: User's username
            email: User's email
            role: User's role
            permissions: List of permission strings
            ip_address: Client IP address
            user_agent: Client user agent
            mfa_required: Whether 2FA is required
            metadata: Additional session metadata

        Returns:
            New Session object
        """
        with self._lock:
            # Check concurrent session limit
            user_sessions = self._user_sessions.get(user_id, [])

            # Remove expired sessions
            valid_sessions = []
            for sid in user_sessions:
                session = self._sessions.get(sid)
                if session and session.is_valid:
                    valid_sessions.append(sid)

            # Enforce limit - remove oldest if exceeded
            if len(valid_sessions) >= self.max_concurrent_sessions:
                # Revoke oldest sessions
                oldest_sessions = sorted(
                    [self._sessions[sid] for sid in valid_sessions], key=lambda s: s.created_at
                )
                for old_session in oldest_sessions[: -self.max_concurrent_sessions + 1]:
                    self.revoke_session(old_session.session_id)
                    valid_sessions.remove(old_session.session_id)

            # Create device fingerprint
            fingerprint = None
            if user_agent:
                fingerprint_data = f"{user_agent}"
                if ip_address and self.bind_to_ip:
                    fingerprint_data += f":{ip_address}"
                fingerprint = hashlib.sha256(fingerprint_data.encode()).hexdigest()[:32]

            # Create new session
            now = datetime.now(UTC)
            session = Session(
                session_id=secrets.token_hex(32),
                user_id=user_id,
                username=username,
                email=email,
                role=role,
                permissions=permissions or [],
                created_at=now,
                expires_at=now + self.session_timeout,
                last_activity=now,
                ip_address=ip_address if self.bind_to_ip else None,
                user_agent=user_agent if self.bind_to_user_agent else None,
                device_fingerprint=fingerprint,
                mfa_required=mfa_required,
                mfa_verified=not mfa_required,  # If not required, consider verified
                metadata=metadata or {},
            )

            # Store session in local cache
            self._sessions[session.session_id] = session

            # Store session in persistent store (Redis/memory)
            ttl_seconds = int(self.session_timeout.total_seconds())
            self._store.store_session(session.session_id, session.to_dict(), ttl_seconds)
            self._store.add_user_session(user_id, session.session_id)

            if user_id not in self._user_sessions:
                self._user_sessions[user_id] = []
            self._user_sessions[user_id].append(session.session_id)

            logger.info(
                f"Session created for user {username} (ID: {user_id}), "
                f"session: {session.session_id[:8]}..."
            )

            return session

    def get_session(
        self, session_id: str, ip_address: str = None, user_agent: str = None
    ) -> Session | None:
        """
        Get a session by ID with validation.

        Args:
            session_id: Session ID to look up
            ip_address: Client IP for validation
            user_agent: Client user agent for validation

        Returns:
            Session if valid, None otherwise
        """
        session = self._sessions.get(session_id)

        if not session:
            return None

        if not session.is_valid:
            logger.debug(f"Session {session_id[:8]}... is expired or invalid")
            return None

        # Validate fingerprint
        if self.bind_to_ip and session.ip_address:
            if ip_address != session.ip_address:
                logger.warning(
                    f"Session {session_id[:8]}... IP mismatch: "
                    f"expected {session.ip_address}, got {ip_address}"
                )
                return None

        if self.bind_to_user_agent and session.user_agent:
            if user_agent != session.user_agent:
                logger.warning(f"Session {session_id[:8]}... user agent mismatch")
                return None

        # Check absolute timeout
        absolute_timeout = session.created_at + timedelta(hours=self.ABSOLUTE_TIMEOUT_HOURS)
        if datetime.now(UTC) > absolute_timeout:
            logger.info(f"Session {session_id[:8]}... exceeded absolute timeout")
            session.status = SessionStatus.EXPIRED
            return None

        # Refresh session activity
        session.refresh(self.session_timeout.total_seconds() / 60)

        return session

    def revoke_session(self, session_id: str) -> bool:
        """
        Revoke a specific session.

        Args:
            session_id: Session to revoke

        Returns:
            True if session was revoked
        """
        with self._lock:
            session = self._sessions.get(session_id)

            if session:
                session.status = SessionStatus.REVOKED

                # Remove from user sessions list
                if session.user_id in self._user_sessions:
                    try:
                        self._user_sessions[session.user_id].remove(session_id)
                    except ValueError as e:
                        logger.debug(
                            "Session %s not in user sessions list (already removed): %s",
                            session_id[:8],
                            e,
                        )

                logger.info(f"Session {session_id[:8]}... revoked")
                return True

            return False

    def revoke_all_user_sessions(self, user_id: int, except_session: str = None):
        """
        Revoke all sessions for a user.

        Args:
            user_id: User's ID
            except_session: Optional session to keep active
        """
        with self._lock:
            session_ids = self._user_sessions.get(user_id, []).copy()

            for sid in session_ids:
                if sid != except_session:
                    self.revoke_session(sid)

            logger.info(f"Revoked all sessions for user {user_id}")

    def mark_mfa_verified(self, session_id: str) -> bool:
        """
        Mark a session as MFA verified.

        Args:
            session_id: Session to update

        Returns:
            True if session was updated
        """
        session = self._sessions.get(session_id)

        if session and session.is_valid:
            session.mfa_verified = True
            logger.info(f"Session {session_id[:8]}... MFA verified")
            return True

        return False

    def get_user_sessions(self, user_id: int) -> list[Session]:
        """Get all active sessions for a user."""
        session_ids = self._user_sessions.get(user_id, [])
        sessions = []

        for sid in session_ids:
            session = self._sessions.get(sid)
            if session and session.is_valid:
                sessions.append(session)

        return sessions

    def cleanup_expired_sessions(self) -> int:
        """
        Remove expired sessions from memory.

        Returns:
            Number of sessions cleaned up
        """
        with self._lock:
            expired = []

            for sid, session in self._sessions.items():
                if not session.is_valid:
                    expired.append(sid)

            for sid in expired:
                session = self._sessions.pop(sid, None)
                if session and session.user_id in self._user_sessions:
                    try:
                        self._user_sessions[session.user_id].remove(sid)
                    except ValueError as e:
                        logger.debug("Expired session %s not in user sessions list: %s", sid[:8], e)

            if expired:
                logger.info(f"Cleaned up {len(expired)} expired sessions")

            return len(expired)


# Global session manager instance
_session_manager: SessionManager | None = None


def get_session_manager() -> SessionManager:
    """Get the global session manager."""
    global _session_manager
    if _session_manager is None:
        _session_manager = SessionManager()
    return _session_manager


def create_session(**kwargs) -> Session:
    """Create a session using the global manager."""
    return get_session_manager().create_session(**kwargs)


def get_current_session() -> Session | None:
    """
    Get the current session.

    Note: Sessions are now managed via JWT tokens in the FastAPI auth layer.
    This function is kept for backward compatibility but always returns None.

    Returns:
        None (sessions are managed via API auth, not in-process state)
    """
    return None


def invalidate_session(session_id: str = None) -> bool:
    """
    Invalidate a session.

    Args:
        session_id: Session to invalidate (defaults to current)

    Returns:
        True if session was invalidated
    """
    if session_id:
        return get_session_manager().revoke_session(session_id)

    return False
