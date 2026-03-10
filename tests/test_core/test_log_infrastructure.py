"""
Tests for log rotation and trace grep infrastructure.
"""

import json
import logging
import os
import tempfile


class TestLogRotationSetup:
    """Test that file logging can be configured."""

    def test_setup_creates_log_dir(self):
        """Log directory is created if it doesn't exist."""
        from src.config.log_rotation import setup_file_logging

        with tempfile.TemporaryDirectory() as tmp:
            log_dir = os.path.join(tmp, "subdir", "logs")
            setup_file_logging(log_dir=log_dir, filename="test.jsonl")
            assert os.path.isdir(log_dir)

    def test_setup_adds_handler_to_root(self):
        """A RotatingFileHandler is added to the root logger."""
        from logging.handlers import RotatingFileHandler

        from src.config.log_rotation import setup_file_logging

        root = logging.getLogger()
        initial_count = len(root.handlers)

        with tempfile.TemporaryDirectory() as tmp:
            setup_file_logging(log_dir=tmp, filename="test.jsonl")
            # Should have added exactly one handler
            assert len(root.handlers) == initial_count + 1
            new_handler = root.handlers[-1]
            assert isinstance(new_handler, RotatingFileHandler)

            # Cleanup: remove the handler we added
            root.removeHandler(new_handler)
            new_handler.close()

    def test_json_lines_written_to_file(self):
        """Log messages are written as valid JSON lines."""
        from logging.handlers import RotatingFileHandler

        from src.config.log_rotation import setup_file_logging

        root = logging.getLogger()

        with tempfile.TemporaryDirectory() as tmp:
            setup_file_logging(log_dir=tmp, filename="test.jsonl")
            handler = root.handlers[-1]
            assert isinstance(handler, RotatingFileHandler)

            # Write a test log entry — ensure logger level allows INFO
            test_logger = logging.getLogger("test.log_rotation")
            test_logger.setLevel(logging.DEBUG)
            test_logger.info("rotation test message", extra={"custom_field": "value123"})

            # Flush and read
            handler.flush()
            filepath = os.path.join(tmp, "test.jsonl")
            with open(filepath) as f:
                lines = [line.strip() for line in f.readlines() if line.strip()]

            # At least one line should be our test message
            found = False
            for line in lines:
                entry = json.loads(line)  # Must be valid JSON
                if "rotation test message" in entry.get("message", ""):
                    found = True
                    assert entry["level"] == "INFO"
                    assert "timestamp" in entry
                    break
            assert found, "Test log message not found in log file"

            # Cleanup
            root.removeHandler(handler)
            handler.close()

    def test_rotation_parameters(self):
        """Handler is configured with correct rotation params."""
        from logging.handlers import RotatingFileHandler

        from src.config.log_rotation import setup_file_logging

        root = logging.getLogger()

        with tempfile.TemporaryDirectory() as tmp:
            setup_file_logging(
                log_dir=tmp,
                filename="test.jsonl",
                max_bytes=10 * 1024 * 1024,  # 10 MB
                backup_count=3,
            )
            handler = root.handlers[-1]
            assert isinstance(handler, RotatingFileHandler)
            assert handler.maxBytes == 10 * 1024 * 1024
            assert handler.backupCount == 3

            # Cleanup
            root.removeHandler(handler)
            handler.close()


class TestJSONFormatterFields:
    """Test that JSONFormatter includes all expected fields."""

    def test_includes_trace_and_request_id(self):
        """JSON entries include request_id and trace_id when available."""
        from src.config.logging_config import JSONFormatter

        formatter = JSONFormatter()
        record = logging.LogRecord(
            name="test",
            level=logging.INFO,
            pathname="test.py",
            lineno=1,
            msg="test message",
            args=(),
            exc_info=None,
        )
        # Simulate filter injection
        record.request_id = "req_abc123"  # type: ignore[attr-defined]

        output = formatter.format(record)
        entry = json.loads(output)

        assert entry["message"] == "test message"
        assert entry["level"] == "INFO"
        assert entry["request_id"] == "req_abc123"
        assert "timestamp" in entry

    def test_includes_exception_info(self):
        """Exception info is captured in structured format."""
        from src.config.logging_config import JSONFormatter

        formatter = JSONFormatter()

        try:
            raise ValueError("test error")
        except ValueError:
            import sys

            exc_info = sys.exc_info()

        record = logging.LogRecord(
            name="test",
            level=logging.ERROR,
            pathname="test.py",
            lineno=1,
            msg="error occurred",
            args=(),
            exc_info=exc_info,
        )

        output = formatter.format(record)
        entry = json.loads(output)

        assert "exception" in entry
        assert entry["exception"]["type"] == "ValueError"
        assert entry["exception"]["message"] == "test error"
        assert isinstance(entry["exception"]["traceback"], list)
