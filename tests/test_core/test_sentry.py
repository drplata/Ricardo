"""Tests for src/core/sentry – init_sentry, _before_send, capture helpers, set helpers."""

from unittest.mock import patch

import pytest

from src.core.sentry import (
    SENTRY_AVAILABLE,
    _before_send,
    _before_send_transaction,
    capture_exception,
    capture_message,
    init_sentry,
    set_context,
    set_tag,
    set_user,
)

# ── Module-level ─────────────────────────────────────────────


class TestSentryAvailability:
    def test_is_bool(self):
        assert isinstance(SENTRY_AVAILABLE, bool)


# ── init_sentry ──────────────────────────────────────────────


class TestInitSentry:
    @patch("src.core.sentry.SENTRY_AVAILABLE", False)
    def test_returns_false_without_sdk(self):
        assert init_sentry() is False

    @patch("src.core.sentry.SENTRY_AVAILABLE", True)
    @patch.dict("os.environ", {"SENTRY_DSN": ""}, clear=False)
    def test_returns_false_without_dsn(self):
        assert init_sentry(dsn=None) is False

    @pytest.mark.skipif(not SENTRY_AVAILABLE, reason="sentry_sdk not installed")
    @patch("src.core.sentry.sentry_sdk")
    @patch.dict("os.environ", {"ENVIRONMENT": "production"}, clear=False)
    def test_returns_true_with_dsn(self, mock_sdk):
        import os
        import sys

        # Temporarily hide pytest from sys.modules and env so init_sentry
        # doesn't short-circuit with the "pytest detected" guard.
        saved_mod = sys.modules.pop("pytest", None)
        saved_env = os.environ.pop("PYTEST_CURRENT_TEST", None)
        try:
            result = init_sentry(dsn="https://key@sentry.io/123")
            assert result is True
            mock_sdk.init.assert_called_once()
        finally:
            if saved_mod is not None:
                sys.modules["pytest"] = saved_mod
            if saved_env is not None:
                os.environ["PYTEST_CURRENT_TEST"] = saved_env

    @pytest.mark.skipif(not SENTRY_AVAILABLE, reason="sentry_sdk not installed")
    @patch.dict("os.environ", {"ENVIRONMENT": "test"}, clear=False)
    def test_returns_false_in_test_environment(self):
        result = init_sentry(dsn="https://key@sentry.io/123")
        assert result is False


# ── _before_send ─────────────────────────────────────────────


class TestBeforeSend:
    def test_filters_health_check(self):
        event = {"request": {"url": "https://api.example.com/health"}}
        assert _before_send(event, {}) is None

    def test_passes_normal_event(self):
        event = {"request": {"url": "https://api.example.com/analysis"}}
        result = _before_send(event, {})
        assert result is not None

    def test_scrubs_auth_header(self):
        event = {
            "request": {
                "url": "https://api.example.com/data",
                "headers": {
                    "authorization": "Bearer secret123",
                    "content-type": "application/json",
                },
            }
        }
        result = _before_send(event, {})
        assert result["request"]["headers"]["authorization"] == "[Filtered]"

    def test_scrubs_password_in_body(self):
        event = {
            "request": {
                "url": "https://api.example.com/login",
                "data": '{"email": "test@test.com", "password": "secret"}',
            }
        }
        result = _before_send(event, {})
        assert result["request"]["data"] == "[Filtered]"

    def test_filters_rate_limit_error(self):
        class RateLimitExceeded(Exception):
            pass

        event = {"request": {"url": "https://api.example.com/data"}}
        hint = {"exc_info": (RateLimitExceeded, None, None)}
        result = _before_send(event, hint)
        assert result is None

    def test_no_request_key(self):
        event = {"message": "test error"}
        result = _before_send(event, {})
        assert result is not None

    def test_filters_yfinance_logger_events(self):
        """yfinance internal ERROR logs should be dropped — our code handles failures."""
        event = {
            "logger": "yfinance",
            "message": "['SPY']: YFTzMissingError",
            "request": {"url": "https://api.example.com/strategies/backtest"},
        }
        assert _before_send(event, {}) is None

    def test_filters_yfinance_sublogger_events(self):
        """Sub-loggers like yfinance.utils should also be filtered."""
        event = {"logger": "yfinance.utils", "message": "GOOGL: possibly delisted"}
        assert _before_send(event, {}) is None

    def test_passes_non_yfinance_logger(self):
        """Events from other loggers should pass through."""
        event = {"logger": "src.services.backtest_service", "message": "Backtest completed"}
        result = _before_send(event, {})
        assert result is not None


# ── _before_send_transaction ─────────────────────────────────


class TestBeforeSendTransaction:
    def test_filters_health_transaction(self):
        event = {"transaction": "/health"}
        assert _before_send_transaction(event, {}) is None

    def test_filters_metrics_transaction(self):
        event = {"transaction": "/metrics"}
        assert _before_send_transaction(event, {}) is None

    def test_passes_normal_transaction(self):
        event = {"transaction": "/api/v1/analysis"}
        result = _before_send_transaction(event, {})
        assert result is not None


# ── capture helpers ──────────────────────────────────────────


class TestCaptureHelpers:
    @patch("src.core.sentry.SENTRY_AVAILABLE", False)
    def test_capture_exception_disabled(self):
        assert capture_exception(ValueError("test")) is None

    @patch("src.core.sentry.SENTRY_AVAILABLE", False)
    def test_capture_message_disabled(self):
        assert capture_message("test") is None


# ── set helpers ──────────────────────────────────────────────


class TestSetHelpers:
    @patch("src.core.sentry.SENTRY_AVAILABLE", False)
    def test_set_user_disabled(self):
        # Should not raise
        set_user("123", email="test@test.com")

    @patch("src.core.sentry.SENTRY_AVAILABLE", False)
    def test_set_tag_disabled(self):
        set_tag("env", "test")

    @patch("src.core.sentry.SENTRY_AVAILABLE", False)
    def test_set_context_disabled(self):
        set_context("extra", {"key": "value"})
