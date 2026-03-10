"""
Comprehensive Audit Logging Service

Provides a robust audit trail for security, compliance, and debugging.
All significant user actions and system events are logged with full context.

Features:
- Structured JSON logging
- Database persistence with retention policies
- Event categorization and severity levels
- User action tracking
- Security event monitoring
- PII protection (hashing/masking)
- Async batch writing for performance
"""

import hashlib
import json
import logging
import queue
import threading
from contextlib import contextmanager
from dataclasses import asdict, dataclass
from datetime import UTC, datetime, timedelta
from enum import Enum, StrEnum
from typing import Any

logger = logging.getLogger(__name__)


class AuditEventCategory(StrEnum):
    """Categories of audit events."""

    AUTHENTICATION = "authentication"
    AUTHORIZATION = "authorization"
    USER_MANAGEMENT = "user_management"
    DATA_ACCESS = "data_access"
    DATA_MODIFICATION = "data_modification"
    TRADING = "trading"
    BILLING = "billing"
    AI_INTERACTION = "ai_interaction"
    SYSTEM = "system"
    SECURITY = "security"
    ADMIN = "admin"


class AuditEventSeverity(StrEnum):
    """Severity levels for audit events."""

    DEBUG = "debug"
    INFO = "info"
    WARNING = "warning"
    ERROR = "error"
    CRITICAL = "critical"


class AuditAction(StrEnum):
    """Specific audit actions."""

    # Authentication
    LOGIN_SUCCESS = "login_success"
    LOGIN_FAILURE = "login_failure"
    LOGOUT = "logout"
    PASSWORD_CHANGE = "password_change"
    PASSWORD_RESET_REQUEST = "password_reset_request"
    MFA_ENABLED = "mfa_enabled"
    MFA_DISABLED = "mfa_disabled"
    MFA_VERIFICATION = "mfa_verification"
    SESSION_CREATED = "session_created"
    SESSION_EXPIRED = "session_expired"
    SESSION_REVOKED = "session_revoked"

    # Authorization
    ACCESS_GRANTED = "access_granted"
    ACCESS_DENIED = "access_denied"
    PERMISSION_CHANGE = "permission_change"
    ROLE_CHANGE = "role_change"

    # User Management
    USER_CREATED = "user_created"
    USER_UPDATED = "user_updated"
    USER_DELETED = "user_deleted"
    USER_ACTIVATED = "user_activated"
    USER_DEACTIVATED = "user_deactivated"
    PROFILE_UPDATED = "profile_updated"

    # Data Access
    DATA_VIEWED = "data_viewed"
    DATA_EXPORTED = "data_exported"
    REPORT_GENERATED = "report_generated"

    # Data Modification
    DATA_CREATED = "data_created"
    DATA_UPDATED = "data_updated"
    DATA_DELETED = "data_deleted"

    # Trading
    ORDER_PLACED = "order_placed"
    ORDER_EXECUTED = "order_executed"
    ORDER_CANCELLED = "order_cancelled"
    ORDER_FAILED = "order_failed"
    PORTFOLIO_UPDATED = "portfolio_updated"

    # Billing
    SUBSCRIPTION_CREATED = "subscription_created"
    SUBSCRIPTION_UPDATED = "subscription_updated"
    SUBSCRIPTION_CANCELLED = "subscription_cancelled"
    PAYMENT_SUCCESS = "payment_success"
    PAYMENT_FAILED = "payment_failed"
    CREDITS_ADDED = "credits_added"
    CREDITS_USED = "credits_used"

    # AI
    AI_ANALYSIS_REQUESTED = "ai_analysis_requested"
    AI_ANALYSIS_COMPLETED = "ai_analysis_completed"
    AI_ANALYSIS_FAILED = "ai_analysis_failed"

    # Security
    SUSPICIOUS_ACTIVITY = "suspicious_activity"
    RATE_LIMIT_EXCEEDED = "rate_limit_exceeded"
    INVALID_TOKEN = "invalid_token"
    BRUTE_FORCE_DETECTED = "brute_force_detected"

    # System
    SERVICE_STARTED = "service_started"
    SERVICE_STOPPED = "service_stopped"
    ERROR_OCCURRED = "error_occurred"
    CONFIG_CHANGED = "config_changed"


@dataclass
class AuditEvent:
    """Structured audit event."""

    event_id: str
    timestamp: str
    category: str
    action: str
    severity: str
    user_id: str | None
    username: str | None
    ip_address: str | None
    user_agent: str | None
    resource_type: str | None
    resource_id: str | None
    details: dict[str, Any]
    success: bool
    error_message: str | None
    request_id: str | None
    session_id: str | None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary."""
        return asdict(self)

    def to_json(self) -> str:
        """Convert to JSON string."""
        return json.dumps(self.to_dict(), default=str)


class AuditLogStore:
    """Abstract base for audit log storage."""

    def write(self, event: AuditEvent) -> None:
        raise NotImplementedError

    def write_batch(self, events: list[AuditEvent]) -> None:
        raise NotImplementedError

    def query(
        self,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        user_id: str | None = None,
        category: str | None = None,
        action: str | None = None,
        severity: str | None = None,
        limit: int = 100,
    ) -> list[AuditEvent]:
        raise NotImplementedError

    def apply_retention_policy(self, retention_days: int) -> None:
        raise NotImplementedError


class FileAuditLogStore(AuditLogStore):
    """File-based audit log storage."""

    def __init__(self, log_dir: str = "logs/audit") -> None:
        import os

        self._log_dir = log_dir
        os.makedirs(log_dir, exist_ok=True)
        self._lock = threading.Lock()

    def _get_log_file(self, date: datetime) -> str:
        return f"{self._log_dir}/audit_{date.strftime('%Y-%m-%d')}.jsonl"

    def write(self, event: AuditEvent) -> None:
        with self._lock:
            log_file = self._get_log_file(datetime.now(UTC))
            with open(log_file, "a") as f:
                f.write(event.to_json() + "\n")

    def write_batch(self, events: list[AuditEvent]) -> None:
        with self._lock:
            log_file = self._get_log_file(datetime.now(UTC))
            with open(log_file, "a") as f:
                for event in events:
                    f.write(event.to_json() + "\n")

    def query(
        self,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        user_id: str | None = None,
        category: str | None = None,
        action: str | None = None,
        severity: str | None = None,
        limit: int = 100,
    ) -> list[AuditEvent]:
        import glob

        results = []
        log_files = sorted(glob.glob(f"{self._log_dir}/audit_*.jsonl"), reverse=True)

        for log_file in log_files:
            try:
                with open(log_file) as f:
                    for line in f:
                        if len(results) >= limit:
                            return results

                        try:
                            data = json.loads(line.strip())

                            # Apply filters
                            if user_id and data.get("user_id") != user_id:
                                continue
                            if category and data.get("category") != category:
                                continue
                            if action and data.get("action") != action:
                                continue
                            if severity and data.get("severity") != severity:
                                continue

                            event_time = datetime.fromisoformat(
                                data["timestamp"].replace("Z", "+00:00")
                            )
                            if start_time and event_time < start_time:
                                continue
                            if end_time and event_time > end_time:
                                continue

                            results.append(AuditEvent(**data))
                        except (json.JSONDecodeError, KeyError):
                            continue
            except FileNotFoundError:
                continue

        return results

    def apply_retention_policy(self, retention_days: int) -> None:
        import glob
        import os

        cutoff = datetime.now(UTC) - timedelta(days=retention_days)
        log_files = glob.glob(f"{self._log_dir}/audit_*.jsonl")

        deleted_count = 0
        for log_file in log_files:
            try:
                # Extract date from filename
                filename = os.path.basename(log_file)
                date_str = filename.replace("audit_", "").replace(".jsonl", "")
                file_date = datetime.strptime(date_str, "%Y-%m-%d").replace(tzinfo=UTC)

                if file_date < cutoff:
                    os.remove(log_file)
                    deleted_count += 1
            except (ValueError, OSError) as e:
                logger.warning(f"Could not process audit log file {log_file}: {e}")

        if deleted_count:
            logger.info(
                f"Retention policy: deleted {deleted_count} audit log files older than {retention_days} days"
            )


class DatabaseAuditLogStore(AuditLogStore):
    """Database-backed audit log storage."""

    def __init__(self, get_session_func) -> None:
        self._get_session = get_session_func

    def write(self, event: AuditEvent) -> None:
        from src.database.models import AuditLog

        try:
            with self._get_session() as db:
                log_entry = AuditLog(
                    # Map audit event fields to database model columns
                    event_type=event.action,  # action -> event_type
                    event_category=event.category,  # category -> event_category
                    timestamp=datetime.fromisoformat(event.timestamp.replace("Z", "+00:00")),
                    user_id=int(event.user_id)
                    if event.user_id and event.user_id.isdigit()
                    else None,
                    username=event.username,
                    ip_address=event.ip_address,
                    user_agent=event.user_agent,
                    resource_type=event.resource_type,
                    resource_id=event.resource_id,
                    details={
                        "event_id": event.event_id,
                        "severity": event.severity,
                        "session_id": event.session_id,
                        **(event.details or {}),
                    },
                    success=event.success,
                    error_message=event.error_message,
                    request_id=event.request_id,
                )
                db.add(log_entry)
                db.commit()
        except Exception as e:
            logger.error(f"Failed to write audit log to database: {e}")

    def write_batch(self, events: list[AuditEvent]) -> None:
        for event in events:
            self.write(event)

    def query(
        self,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        user_id: str | None = None,
        category: str | None = None,
        action: str | None = None,
        severity: str | None = None,
        limit: int = 100,
    ) -> list[AuditEvent]:
        from src.database.models import AuditLog

        try:
            with self._get_session() as db:
                query = db.query(AuditLog)

                if start_time:
                    query = query.filter(AuditLog.timestamp >= start_time)
                if end_time:
                    query = query.filter(AuditLog.timestamp <= end_time)
                if user_id:
                    query = query.filter(AuditLog.user_id == int(user_id))
                if category:
                    query = query.filter(AuditLog.event_category == category)
                if action:
                    query = query.filter(AuditLog.event_type == action)
                # Note: severity is stored in details JSON, cannot filter at DB level

                results = query.order_by(AuditLog.timestamp.desc()).limit(limit).all()

                return [
                    AuditEvent(
                        event_id=r.details.get("event_id", str(r.id))
                        if isinstance(r.details, dict)
                        else str(r.id),
                        timestamp=r.timestamp.isoformat(),
                        category=r.event_category or "system",
                        action=r.event_type,
                        severity=r.details.get("severity", "info")
                        if isinstance(r.details, dict)
                        else "info",
                        user_id=str(r.user_id) if r.user_id else None,
                        username=r.username,
                        ip_address=r.ip_address,
                        user_agent=r.user_agent,
                        resource_type=r.resource_type,
                        resource_id=r.resource_id,
                        details=r.details if isinstance(r.details, dict) else {},
                        success=r.success if r.success is not None else True,
                        error_message=r.error_message,
                        request_id=r.request_id,
                        session_id=r.details.get("session_id")
                        if isinstance(r.details, dict)
                        else None,
                    )
                    for r in results
                ]
        except Exception as e:
            logger.error(f"Failed to query audit logs: {e}")
            return []

    def apply_retention_policy(self, retention_days: int) -> None:
        from src.database.models import AuditLog

        try:
            cutoff = datetime.now(UTC) - timedelta(days=retention_days)
            with self._get_session() as db:
                deleted = db.query(AuditLog).filter(AuditLog.timestamp < cutoff).delete()
                db.commit()

                if deleted:
                    logger.info(
                        f"Retention policy: deleted {deleted} audit log entries older than {retention_days} days"
                    )
        except Exception as e:
            logger.error(f"Failed to apply retention policy: {e}")


class AuditLogger:
    """
    Main audit logging service.

    Provides async batch writing for performance and multiple storage backends.

    Usage:
        audit = get_audit_logger()

        # Log an event
        audit.log(
            category=AuditEventCategory.AUTHENTICATION,
            action=AuditAction.LOGIN_SUCCESS,
            user_id="123",
            details={"method": "password"}
        )

        # Or use context manager for request tracking
        with audit.track_request(user_id="123", ip="127.0.0.1"):  # example
            audit.log_action(AuditAction.DATA_VIEWED, resource_type="portfolio", resource_id="456")
    """

    _instance = None
    _lock = threading.Lock()

    # Retention policy: 7 years for financial data compliance
    DEFAULT_RETENTION_DAYS = 2555  # ~7 years

    def __new__(cls) -> "AuditLogger":
        with cls._lock:
            if cls._instance is None:
                cls._instance = super().__new__(cls)
                cls._instance._initialized = False
            return cls._instance

    def __init__(self) -> None:
        if self._initialized:
            return

        self._initialized = True
        self._stores: list[AuditLogStore] = []
        self._queue = queue.Queue()
        self._context = threading.local()
        self._running = True

        # Start background writer thread
        self._writer_thread = threading.Thread(target=self._background_writer, daemon=True)
        self._writer_thread.start()

        # Initialize default file store
        self._init_stores()

    def _init_stores(self) -> None:
        """Initialize audit log stores."""
        from pathlib import Path

        # File store (always enabled)
        project_root = Path(__file__).parent.parent.parent
        log_dir = project_root / "logs" / "audit"
        self._stores.append(FileAuditLogStore(str(log_dir)))

        # Database store (if configured)
        try:
            # Only use DB store if we can import models
            from src.database import models
            from src.database.connection import get_db_session

            if hasattr(models, "AuditLog"):
                self._stores.append(DatabaseAuditLogStore(get_db_session))
                logger.info("Audit logger using database backend")
        except Exception as e:
            logger.debug(f"Database audit store not available: {e}")

    def _generate_event_id(self) -> str:
        """Generate unique event ID."""
        import uuid

        return str(uuid.uuid4())

    def _hash_pii(self, value: str) -> str:
        """Hash PII data for privacy."""
        return hashlib.sha256(value.encode()).hexdigest()[:16]

    def _sanitize_details(self, details: dict[str, Any]) -> dict[str, Any]:
        """Sanitize sensitive data in details."""
        sensitive_keys = {"password", "token", "secret", "key", "credit_card", "ssn"}
        sanitized = {}

        for key, value in details.items():
            key_lower = key.lower()
            if any(s in key_lower for s in sensitive_keys):
                sanitized[key] = "[REDACTED]"
            elif isinstance(value, dict):
                sanitized[key] = self._sanitize_details(value)
            else:
                sanitized[key] = value

        return sanitized

    def _background_writer(self) -> None:
        """Background thread for batch writing audit logs."""
        batch = []
        batch_size = 10
        flush_interval = 5  # seconds
        last_flush = datetime.now(UTC)

        while self._running:
            try:
                # Get event with timeout
                try:
                    event = self._queue.get(timeout=1)
                    batch.append(event)
                except queue.Empty:
                    pass

                # Flush batch if needed
                now = datetime.now(UTC)
                should_flush = len(batch) >= batch_size or (
                    batch and (now - last_flush).total_seconds() >= flush_interval
                )

                if should_flush and batch:
                    for store in self._stores:
                        try:
                            store.write_batch(batch)
                        except Exception as e:
                            logger.error(f"Failed to write audit batch: {e}")
                    batch = []
                    last_flush = now

            except Exception as e:
                logger.error(f"Audit writer error: {e}")

        # Flush remaining on shutdown
        if batch:
            for store in self._stores:
                try:
                    store.write_batch(batch)
                except Exception:
                    logger.error(
                        "Failed to flush audit batch on shutdown for store %s", store, exc_info=True
                    )

    def log(
        self,
        category: AuditEventCategory,
        action: AuditAction,
        severity: AuditEventSeverity = AuditEventSeverity.INFO,
        user_id: str | None = None,
        username: str | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        resource_type: str | None = None,
        resource_id: str | None = None,
        details: dict[str, Any] | None = None,
        success: bool = True,
        error_message: str | None = None,
    ) -> None:
        """
        Log an audit event.

        Args:
            category: Event category
            action: Specific action
            severity: Event severity
            user_id: User ID (will use context if not provided)
            username: Username (will use context if not provided)
            ip_address: IP address (will use context if not provided)
            user_agent: User agent string
            resource_type: Type of resource accessed/modified
            resource_id: ID of resource
            details: Additional event details
            success: Whether action succeeded
            error_message: Error message if failed
        """
        # Get values from context if not provided
        ctx = getattr(self._context, "current", {})

        event = AuditEvent(
            event_id=self._generate_event_id(),
            timestamp=datetime.now(UTC).isoformat(),
            category=category.value if isinstance(category, Enum) else category,
            action=action.value if isinstance(action, Enum) else action,
            severity=severity.value if isinstance(severity, Enum) else severity,
            user_id=user_id or ctx.get("user_id"),
            username=username or ctx.get("username"),
            ip_address=ip_address or ctx.get("ip_address"),
            user_agent=user_agent or ctx.get("user_agent"),
            resource_type=resource_type,
            resource_id=resource_id,
            details=self._sanitize_details(details or {}),
            success=success,
            error_message=error_message,
            request_id=ctx.get("request_id"),
            session_id=ctx.get("session_id"),
        )

        # Add to queue for async writing
        self._queue.put(event)

    def log_action(
        self,
        action: AuditAction,
        resource_type: str | None = None,
        resource_id: str | None = None,
        details: dict[str, Any] | None = None,
        success: bool = True,
        error_message: str | None = None,
    ) -> None:
        """Convenience method to log action using current context."""
        # Infer category from action
        category_map = {
            "login": AuditEventCategory.AUTHENTICATION,
            "logout": AuditEventCategory.AUTHENTICATION,
            "password": AuditEventCategory.AUTHENTICATION,
            "mfa": AuditEventCategory.AUTHENTICATION,
            "session": AuditEventCategory.AUTHENTICATION,
            "access": AuditEventCategory.AUTHORIZATION,
            "permission": AuditEventCategory.AUTHORIZATION,
            "role": AuditEventCategory.AUTHORIZATION,
            "user": AuditEventCategory.USER_MANAGEMENT,
            "profile": AuditEventCategory.USER_MANAGEMENT,
            "view": AuditEventCategory.DATA_ACCESS,
            "export": AuditEventCategory.DATA_ACCESS,
            "report": AuditEventCategory.DATA_ACCESS,
            "creat": AuditEventCategory.DATA_MODIFICATION,
            "updat": AuditEventCategory.DATA_MODIFICATION,
            "delet": AuditEventCategory.DATA_MODIFICATION,
            "order": AuditEventCategory.TRADING,
            "portfolio": AuditEventCategory.TRADING,
            "subscription": AuditEventCategory.BILLING,
            "payment": AuditEventCategory.BILLING,
            "credit": AuditEventCategory.BILLING,
            "ai": AuditEventCategory.AI_INTERACTION,
            "suspicious": AuditEventCategory.SECURITY,
            "rate_limit": AuditEventCategory.SECURITY,
            "brute": AuditEventCategory.SECURITY,
            "invalid": AuditEventCategory.SECURITY,
            "service": AuditEventCategory.SYSTEM,
            "error": AuditEventCategory.SYSTEM,
            "config": AuditEventCategory.SYSTEM,
        }

        action_str = action.value if isinstance(action, Enum) else action
        category = AuditEventCategory.SYSTEM
        for key, cat in category_map.items():
            if key in action_str.lower():
                category = cat
                break

        severity = AuditEventSeverity.INFO
        if not success:
            severity = AuditEventSeverity.ERROR
        elif "fail" in action_str.lower() or "denied" in action_str.lower():
            severity = AuditEventSeverity.WARNING

        self.log(
            category=category,
            action=action,
            severity=severity,
            resource_type=resource_type,
            resource_id=resource_id,
            details=details,
            success=success,
            error_message=error_message,
        )

    @contextmanager
    def track_request(
        self,
        user_id: str | None = None,
        username: str | None = None,
        ip_address: str | None = None,
        user_agent: str | None = None,
        session_id: str | None = None,
    ) -> None:
        """
        Context manager for tracking a request.

        All audit logs within this context will automatically include
        the user and request information.
        """
        import uuid

        self._context.current = {
            "user_id": user_id,
            "username": username,
            "ip_address": ip_address,
            "user_agent": user_agent,
            "session_id": session_id,
            "request_id": str(uuid.uuid4()),
        }

        try:
            yield
        finally:
            self._context.current = {}

    def query(
        self,
        start_time: datetime | None = None,
        end_time: datetime | None = None,
        user_id: str | None = None,
        category: str | None = None,
        action: str | None = None,
        severity: str | None = None,
        limit: int = 100,
    ) -> list[AuditEvent]:
        """Query audit logs."""
        # Query from first store that supports it
        for store in self._stores:
            try:
                return store.query(
                    start_time=start_time,
                    end_time=end_time,
                    user_id=user_id,
                    category=category,
                    action=action,
                    severity=severity,
                    limit=limit,
                )
            except Exception as e:
                logger.warning(f"Failed to query audit store: {e}")
        return []

    def apply_retention_policy(self, retention_days: int = None) -> None:
        """Apply retention policy to all stores."""
        days = retention_days or self.DEFAULT_RETENTION_DAYS

        for store in self._stores:
            try:
                store.apply_retention_policy(days)
            except Exception as e:
                logger.error(f"Failed to apply retention policy: {e}")

    def shutdown(self) -> None:
        """Shutdown the audit logger."""
        self._running = False
        self._writer_thread.join(timeout=5)


# Global instance
_audit_logger: AuditLogger | None = None


def get_audit_logger() -> AuditLogger:
    """Get the global audit logger instance."""
    global _audit_logger
    if _audit_logger is None:
        _audit_logger = AuditLogger()
    return _audit_logger


def audit_log(category: AuditEventCategory, action: AuditAction, **kwargs) -> None:
    """Convenience function to log an audit event."""
    get_audit_logger().log(category, action, **kwargs)
