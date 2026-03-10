"""
Logging Utilities

Provides consistent logging across the application with:
- Console output for development
- Rotating file logs to prevent disk exhaustion
- Configurable log levels
- PII auto-redaction via SensitiveDataFilter
"""

import logging
import logging.handlers
import os
import re
import sys
from pathlib import Path

# Configuration from environment
LOG_LEVEL = os.environ.get("LOG_LEVEL", "INFO").upper()
LOG_MAX_BYTES = int(os.environ.get("LOG_MAX_BYTES", 10 * 1024 * 1024))  # 10MB default
LOG_BACKUP_COUNT = int(os.environ.get("LOG_BACKUP_COUNT", 5))  # Keep 5 backups


# ── PII Redaction ────────────────────────────────────────────────────────


def mask_email(email: str) -> str:
    """Mask email for safe logging (GDPR/CCPA).

    Example: "alice@example.com" → "al***@example.com"
    """
    try:
        local, domain = email.split("@", 1)
        return f"{local[:2]}***@{domain}"
    except (ValueError, AttributeError):
        return "***"


class SensitiveDataFilter(logging.Filter):
    """Auto-redact common PII patterns from log messages.

    Installed on all handlers created by ``get_logger()`` so that emails, IP
    addresses, JWTs, and key=value secrets never reach log files or stdout.
    """

    _PATTERNS: list[tuple[re.Pattern, str]] = [
        # Email addresses → [EMAIL]
        (re.compile(r"[a-zA-Z0-9._%+-]+@[a-zA-Z0-9.-]+\.[a-zA-Z]{2,}"), "[EMAIL]"),
        # IPv4 addresses → [IP]  (skip common non-PII like 0.0.0.0, 127.0.0.1)
        (
            re.compile(r"\b(?!0\.0\.0\.0\b)(?!127\.0\.0\.1\b)\d{1,3}\.\d{1,3}\.\d{1,3}\.\d{1,3}\b"),
            "[IP]",
        ),
        # JWT tokens (eyJ...) → [JWT]
        (re.compile(r"eyJ[a-zA-Z0-9_-]{20,}\.?[a-zA-Z0-9_.-]*"), "[JWT]"),
        # key=value for sensitive keys → key=[REDACTED]
        (
            re.compile(
                r"(?i)(password|secret|token|api_key|apikey|access_key|private_key)"
                r"\s*[=:]\s*\S+"
            ),
            r"\1=[REDACTED]",
        ),
    ]

    def filter(self, record: logging.LogRecord) -> bool:
        record.msg = self._redact(str(record.msg))
        if record.args:
            if isinstance(record.args, dict):
                record.args = {
                    k: self._redact(str(v)) if isinstance(v, str) else v
                    for k, v in record.args.items()
                }
            elif isinstance(record.args, tuple):
                record.args = tuple(
                    self._redact(str(a)) if isinstance(a, str) else a for a in record.args
                )
        return True

    def _redact(self, text: str) -> str:
        for pattern, replacement in self._PATTERNS:
            text = pattern.sub(replacement, text)
        return text


def get_logger(name: str = None, level: int = None) -> logging.Logger:
    """
    Get a configured logger instance.

    Args:
        name: Logger name (defaults to root robo_advisor logger)
        level: Logging level (defaults to LOG_LEVEL env var or INFO)

    Returns:
        Configured logger instance
    """
    logger_name = name or "robo_advisor"
    logger = logging.getLogger(logger_name)

    # Determine log level
    if level is None:
        level = getattr(logging, LOG_LEVEL, logging.INFO)

    # Only configure if no handlers exist
    if not logger.handlers:
        logger.setLevel(level)

        # PII redaction filter — applied to all handlers
        pii_filter = SensitiveDataFilter()

        # Console handler
        console_handler = logging.StreamHandler(sys.stdout)
        console_handler.setLevel(level)
        console_handler.addFilter(pii_filter)
        console_format = logging.Formatter(
            "%(asctime)s - %(name)s - %(levelname)s - %(message)s", datefmt="%Y-%m-%d %H:%M:%S"
        )
        console_handler.setFormatter(console_format)
        logger.addHandler(console_handler)

        # Rotating file handler (prevents disk exhaustion)
        try:
            log_dir = Path(__file__).parent.parent.parent / "logs"
            log_dir.mkdir(exist_ok=True)

            # Use RotatingFileHandler instead of FileHandler
            file_handler = logging.handlers.RotatingFileHandler(
                log_dir / "robo_advisor.log",
                maxBytes=LOG_MAX_BYTES,
                backupCount=LOG_BACKUP_COUNT,
                encoding="utf-8",
            )
            file_handler.setLevel(logging.DEBUG)
            file_handler.addFilter(pii_filter)
            file_format = logging.Formatter(
                "%(asctime)s - %(name)s - %(levelname)s - %(filename)s:%(lineno)d - %(message)s"
            )
            file_handler.setFormatter(file_format)
            logger.addHandler(file_handler)
        except (OSError, PermissionError) as e:
            # Log to console if file logging fails
            logger.warning(f"Could not set up file logging: {e}")

    return logger


# Create default logger
logger = get_logger()


def log_info(message: str):
    """Log an info message."""
    logger.info(message)


def log_warning(message: str):
    """Log a warning message."""
    logger.warning(message)


def log_error(message: str):
    """Log an error message."""
    logger.error(message)


def log_debug(message: str):
    """Log a debug message."""
    logger.debug(message)


def log_event(message: str):
    """Log an event (alias for log_info)."""
    logger.info(message)


class Logger:
    """
    Logger class for backward compatibility.

    Wraps the module-level logger functions in a class interface.
    """

    def __init__(self, name: str = None):
        self._logger = get_logger(name)

    def info(self, message: str):
        self._logger.info(message)

    def warning(self, message: str):
        self._logger.warning(message)

    def error(self, message: str):
        self._logger.error(message)

    def debug(self, message: str):
        self._logger.debug(message)
