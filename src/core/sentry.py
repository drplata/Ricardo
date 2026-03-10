"""
Sentry Error Tracking Configuration

Provides centralized error tracking, performance monitoring,
and release tracking for the Strategy Investor platform.
"""

import logging
import os
import sys
from collections.abc import Callable
from functools import wraps
from typing import Any

logger = logging.getLogger(__name__)

# Check if Sentry is available
try:
    import sentry_sdk
    from sentry_sdk.integrations.asyncio import AsyncioIntegration
    from sentry_sdk.integrations.fastapi import FastApiIntegration
    from sentry_sdk.integrations.logging import LoggingIntegration
    from sentry_sdk.integrations.redis import RedisIntegration
    from sentry_sdk.integrations.sqlalchemy import SqlalchemyIntegration

    SENTRY_AVAILABLE = True
except ImportError:
    SENTRY_AVAILABLE = False
    logger.warning("sentry-sdk not installed. Error tracking disabled.")


def init_sentry(
    dsn: str | None = None,
    environment: str | None = None,
    release: str | None = None,
    sample_rate: float = 1.0,
    traces_sample_rate: float = 0.1,
    profiles_sample_rate: float = 0.1,
) -> bool:
    """
    Initialize Sentry error tracking.

    Args:
        dsn: Sentry DSN (from env SENTRY_DSN if not provided)
        environment: Environment name (production, staging, development)
        release: Release version string
        sample_rate: Error sample rate (0.0 to 1.0)
        traces_sample_rate: Performance tracing sample rate
        profiles_sample_rate: Profiling sample rate

    Returns:
        True if Sentry was initialized, False otherwise
    """
    if not SENTRY_AVAILABLE:
        logger.warning("Sentry SDK not available. Skipping initialization.")
        return False

    # Never send test errors to Sentry
    env_name = os.getenv("ENVIRONMENT", "").lower()
    if env_name == "test":
        logger.info("ENVIRONMENT=test — Sentry disabled to prevent test noise.")
        return False

    # Detect pytest: disable Sentry during test runs even without ENVIRONMENT=test
    if "pytest" in sys.modules or "PYTEST_CURRENT_TEST" in os.environ:
        logger.info("Pytest detected — Sentry disabled to prevent test noise.")
        return False

    # Get DSN from environment if not provided
    dsn = dsn or os.getenv("SENTRY_DSN")
    if not dsn:
        logger.info("No SENTRY_DSN configured. Error tracking disabled.")
        return False

    # Determine environment
    environment = environment or os.getenv("SENTRY_ENVIRONMENT", "development")

    # Get release version
    release = release or os.getenv("SENTRY_RELEASE", "strategy-investor@7.1.0")

    try:
        sentry_sdk.init(
            dsn=dsn,
            environment=environment,
            release=release,
            sample_rate=sample_rate,
            traces_sample_rate=traces_sample_rate,
            profiles_sample_rate=profiles_sample_rate,
            # Integrations
            integrations=[
                FastApiIntegration(
                    transaction_style="endpoint",
                ),
                SqlalchemyIntegration(),
                RedisIntegration(),
                LoggingIntegration(
                    level=logging.INFO,
                    event_level=logging.ERROR,
                ),
                AsyncioIntegration(),
            ],
            # Data scrubbing
            send_default_pii=False,
            # Before send hook for filtering
            before_send=_before_send,
            before_send_transaction=_before_send_transaction,
            # Additional context
            attach_stacktrace=True,
            include_local_variables=False,  # SEC-008: Prevent leaking secrets in stack traces
            # Ignore common non-issues
            ignore_errors=[
                KeyboardInterrupt,
                SystemExit,
                ConnectionResetError,
            ],
        )

        logger.info(f"✅ Sentry initialized: env={environment}, release={release}")
        return True

    except Exception as e:
        logger.error(f"Failed to initialize Sentry: {e}")
        return False


def _before_send(event: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any] | None:
    """
    Filter events before sending to Sentry.

    - Scrub sensitive data
    - Filter out noise
    - Add custom context
    """
    # Scrub sensitive headers
    if "request" in event and "headers" in event["request"]:
        headers = event["request"]["headers"]
        sensitive_headers = ["authorization", "cookie", "x-api-key"]
        for header in sensitive_headers:
            if header in headers:
                headers[header] = "[Filtered]"

    # Scrub sensitive data from request body
    if "request" in event and "data" in event["request"]:
        data = event["request"].get("data", "")
        if isinstance(data, str):
            # Filter password fields
            for field in ["password", "token", "secret", "api_key"]:
                if field in data.lower():
                    event["request"]["data"] = "[Filtered]"
                    break

    # Filter out health check errors (noise)
    if event.get("request", {}).get("url", "").endswith("/health"):
        return None

    # Filter out rate limit errors (expected behavior)
    exception = hint.get("exc_info")
    if exception:
        exc_type = exception[0]
        if exc_type and exc_type.__name__ == "RateLimitExceeded":
            return None

    # Drop yfinance logger events — it's a last-resort data fallback and our
    # code handles failures explicitly; its internal errors are expected noise.
    if event.get("logger", "").startswith("yfinance"):
        return None

    return event


def _before_send_transaction(event: dict[str, Any], hint: dict[str, Any]) -> dict[str, Any] | None:
    """Filter transactions before sending."""
    # Skip health check transactions
    transaction_name = event.get("transaction", "")
    if "/health" in transaction_name or "/metrics" in transaction_name:
        return None

    return event


def capture_exception(error: Exception, **context) -> str | None:
    """
    Capture an exception to Sentry with additional context.

    Args:
        error: The exception to capture
        **context: Additional context to attach

    Returns:
        Event ID if captured, None otherwise
    """
    if not SENTRY_AVAILABLE:
        return None

    try:
        with sentry_sdk.push_scope() as scope:
            for key, value in context.items():
                scope.set_extra(key, value)

            return sentry_sdk.capture_exception(error)
    except Exception:
        return None


def capture_message(message: str, level: str = "info", **context) -> str | None:
    """
    Capture a message to Sentry.

    Args:
        message: The message to capture
        level: Log level (debug, info, warning, error, fatal)
        **context: Additional context

    Returns:
        Event ID if captured, None otherwise
    """
    if not SENTRY_AVAILABLE:
        return None

    try:
        with sentry_sdk.push_scope() as scope:
            for key, value in context.items():
                scope.set_extra(key, value)

            return sentry_sdk.capture_message(message, level=level)
    except Exception:
        return None


def set_user(user_id: str, email: str | None = None, username: str | None = None):
    """Set user context for Sentry events."""
    if not SENTRY_AVAILABLE:
        return

    sentry_sdk.set_user(
        {
            "id": user_id,
            "email": email,
            "username": username,
        }
    )


def set_tag(key: str, value: str):
    """Set a tag for Sentry events."""
    if SENTRY_AVAILABLE:
        sentry_sdk.set_tag(key, value)


def set_context(name: str, data: dict[str, Any]):
    """Set additional context for Sentry events."""
    if SENTRY_AVAILABLE:
        sentry_sdk.set_context(name, data)


def track_performance(operation: str):
    """
    Decorator to track function performance in Sentry.

    Usage:
        @track_performance("analyze_portfolio")
        def analyze_portfolio(...):
            ...
    """

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        async def async_wrapper(*args, **kwargs):
            if not SENTRY_AVAILABLE:
                return await func(*args, **kwargs)

            with sentry_sdk.start_transaction(op="function", name=operation):
                return await func(*args, **kwargs)

        @wraps(func)
        def sync_wrapper(*args, **kwargs):
            if not SENTRY_AVAILABLE:
                return func(*args, **kwargs)

            with sentry_sdk.start_transaction(op="function", name=operation):
                return func(*args, **kwargs)

        if asyncio.iscoroutinefunction(func):
            return async_wrapper
        return sync_wrapper

    return decorator


# Import asyncio for the decorator
import asyncio
