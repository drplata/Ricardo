"""
Log Rotation Configuration

Adds RotatingFileHandler alongside the existing StreamHandler
so JSON logs are also written to disk with automatic rotation.

Usage:
    from src.config.log_rotation import setup_file_logging
    setup_file_logging()  # Call after setup_logging()
"""

import logging
import os
from logging.handlers import RotatingFileHandler

from src.config.logging_config import JSONFormatter
from src.core.request_context import RequestIdLogFilter


def setup_file_logging(
    log_dir: str = "logs",
    filename: str = "app.jsonl",
    max_bytes: int = 50 * 1024 * 1024,  # 50 MB per file
    backup_count: int = 5,  # Keep 5 rotated files = 300 MB max
) -> None:
    """
    Add a RotatingFileHandler that writes JSON-line logs to disk.

    Creates ``logs/app.jsonl`` with automatic rotation at 50 MB.
    Each line is a valid JSON object (JSON Lines format) for easy
    parsing with ``jq``, ``grep``, or the companion ``trace_grep.sh``.

    Args:
        log_dir: Directory for log files (created if missing).
        filename: Log file name.
        max_bytes: Max file size before rotation.
        backup_count: Number of rotated files to keep.
    """
    os.makedirs(log_dir, exist_ok=True)
    filepath = os.path.join(log_dir, filename)

    handler = RotatingFileHandler(
        filepath,
        maxBytes=max_bytes,
        backupCount=backup_count,
        encoding="utf-8",
    )
    handler.setFormatter(JSONFormatter())
    handler.addFilter(RequestIdLogFilter())
    handler.setLevel(logging.INFO)

    root = logging.getLogger()
    root.addHandler(handler)

    logging.getLogger(__name__).info(
        "File logging configured",
        extra={
            "log_file": filepath,
            "max_mb": max_bytes // (1024 * 1024),
            "backup_count": backup_count,
        },
    )
