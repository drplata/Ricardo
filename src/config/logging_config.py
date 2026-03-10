"""
Structured JSON logging configuration for production.

Provides machine-parseable JSON log output for observability tools
(Loki, Datadog, CloudWatch, etc.) while keeping human-readable
format available for development.

Usage:
    from src.config.logging_config import setup_logging
    setup_logging()  # Call once at startup
"""

import json
import logging
import sys
import traceback
from datetime import UTC, datetime
from typing import Any

from src.config.settings import config


class JSONFormatter(logging.Formatter):
    """
    Structured JSON log formatter.

    Each log line is a single JSON object with standard fields:
    - timestamp: ISO-8601 UTC
    - level: DEBUG/INFO/WARNING/ERROR/CRITICAL
    - logger: logger name (module path)
    - message: the log message
    - module: source module
    - function: source function
    - line: source line number
    - exception: traceback string (only if exc_info present)
    - extra: any additional fields passed via `extra={}` or LoggerAdapter
    """

    RESERVED_ATTRS = frozenset(
        {
            "name",
            "msg",
            "args",
            "created",
            "relativeCreated",
            "exc_info",
            "exc_text",
            "stack_info",
            "lineno",
            "funcName",
            "pathname",
            "filename",
            "module",
            "thread",
            "threadName",
            "processName",
            "process",
            "message",
            "levelname",
            "levelno",
            "msecs",
            "taskName",
        }
    )

    def format(self, record: logging.LogRecord) -> str:
        log_entry: dict[str, Any] = {
            "timestamp": datetime.fromtimestamp(record.created, tz=UTC).isoformat(),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
            "module": record.module,
            "function": record.funcName,
            "line": record.lineno,
        }

        # Include request_id if set by RequestIdLogFilter
        request_id = getattr(record, "request_id", None)
        if request_id is not None:
            log_entry["request_id"] = request_id

        # Include trace context if available (W3C traceparent propagation)
        try:
            from src.core.observability import get_span_id, get_trace_id

            trace_id = get_trace_id()
            span_id = get_span_id()
            if trace_id:
                log_entry["trace_id"] = trace_id
            if span_id:
                log_entry["span_id"] = span_id
        except Exception:
            pass  # Observability module not loaded yet

        # Include exception info if present
        if record.exc_info and record.exc_info[1]:
            log_entry["exception"] = {
                "type": record.exc_info[0].__name__ if record.exc_info[0] else "Unknown",
                "message": str(record.exc_info[1]),
                "traceback": traceback.format_exception(*record.exc_info),
            }

        # Include stack_info if present
        if record.stack_info:
            log_entry["stack_info"] = record.stack_info

        # Merge any extra fields passed by the caller
        for key, value in record.__dict__.items():
            if key not in self.RESERVED_ATTRS and not key.startswith("_"):
                log_entry.setdefault("extra", {})[key] = value

        return json.dumps(log_entry, default=str, ensure_ascii=False)


class HumanReadableFormatter(logging.Formatter):
    """
    Colored, human-readable formatter for development.
    """

    COLORS = {
        "DEBUG": "\033[36m",  # Cyan
        "INFO": "\033[32m",  # Green
        "WARNING": "\033[33m",  # Yellow
        "ERROR": "\033[31m",  # Red
        "CRITICAL": "\033[41m",  # Red background
    }
    RESET = "\033[0m"

    def format(self, record: logging.LogRecord) -> str:
        color = self.COLORS.get(record.levelname, "")
        timestamp = datetime.fromtimestamp(record.created, tz=UTC).strftime("%Y-%m-%d %H:%M:%S")

        # Include request_id prefix if available (set by RequestIdLogFilter)
        request_id = getattr(record, "request_id", None)
        rid_prefix = f" [{request_id}]" if request_id else ""

        msg = (
            f"{color}{timestamp} [{record.levelname:>8}]{self.RESET}"
            f"{rid_prefix} {record.name}: {record.getMessage()}"
        )

        if record.exc_info and record.exc_info[1]:
            msg += "\n" + "".join(traceback.format_exception(*record.exc_info))

        return msg


def setup_logging() -> None:
    """
    Configure structured logging for the application.

    - Production (ENVIRONMENT != 'development'): JSON to stdout
    - Development: Human-readable colored output to stderr

    Call this once at application startup, before any logging happens.
    """
    is_dev = config.ENVIRONMENT.lower() in ("development", "dev")
    log_level = getattr(logging, config.LOG_LEVEL.upper(), logging.INFO)

    # Choose formatter
    if is_dev:
        formatter = HumanReadableFormatter()
        stream = sys.stderr
    else:
        formatter = JSONFormatter()
        stream = sys.stdout  # JSON logs to stdout for container/systemd capture

    # Configure root logger
    root_logger = logging.getLogger()
    root_logger.setLevel(log_level)

    # Remove any existing handlers (avoid duplicate output)
    for handler in root_logger.handlers[:]:
        root_logger.removeHandler(handler)

    # Add our handler
    handler = logging.StreamHandler(stream)
    handler.setFormatter(formatter)
    handler.setLevel(log_level)

    # Attach RequestIdLogFilter so every log record carries the current request_id
    from src.core.request_context import RequestIdLogFilter

    handler.addFilter(RequestIdLogFilter())

    root_logger.addHandler(handler)

    # Quiet down noisy third-party loggers
    for noisy_logger in (
        "uvicorn.access",
        "httpcore",
        "httpx",
        "urllib3",
        "sqlalchemy.engine",
        "asyncio",
        "watchfiles",
    ):
        logging.getLogger(noisy_logger).setLevel(logging.WARNING)

    # Suppress yfinance ERROR-level logs — it's a last-resort fallback and our
    # code handles failures gracefully; its internal errors create Sentry noise.
    logging.getLogger("yfinance").setLevel(logging.CRITICAL)

    # Keep uvicorn error logger at INFO
    logging.getLogger("uvicorn.error").setLevel(log_level)

    logging.getLogger(__name__).info(
        "Logging configured",
        extra={
            "format": "json" if not is_dev else "human",
            "level": config.LOG_LEVEL,
            "environment": config.ENVIRONMENT,
        },
    )
