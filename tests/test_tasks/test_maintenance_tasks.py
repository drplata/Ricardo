"""Tests for src/tasks/maintenance_tasks.py — periodic housekeeping.

Covers: cleanup_idempotency_keys, expire_stale_orders.
"""

from unittest.mock import MagicMock, patch

import pytest


class TestCleanupIdempotencyKeys:
    def test_calls_cleanup_and_returns_count(self):
        """Test the inner logic by importing and calling directly."""
        with patch(
            "src.api.middleware.idempotency.cleanup_expired_keys", return_value=5
        ) as mock_cleanup:
            # Call the underlying function directly (unwrapped from celery decorator)
            from src.tasks.maintenance_tasks import cleanup_idempotency_keys

            # The celery_task decorator wraps the function; call the original
            result = cleanup_idempotency_keys()
            assert result == {"purged": 5}
            mock_cleanup.assert_called_once()

    def test_returns_zero_when_no_keys(self):
        with patch("src.api.middleware.idempotency.cleanup_expired_keys", return_value=0):
            from src.tasks.maintenance_tasks import cleanup_idempotency_keys

            result = cleanup_idempotency_keys()
            assert result == {"purged": 0}


class TestExpireStaleOrders:
    def test_expires_stale_orders_success(self):
        mock_db = MagicMock()
        mock_svc = MagicMock()
        mock_svc.expire_stale_orders.return_value = ["order_1", "order_2"]

        with (
            patch("src.database.connection.SessionLocal", return_value=mock_db),
            patch(
                "src.services.order_lifecycle.OrderExpirationService",
                return_value=mock_svc,
                create=True,
            ),
        ):
            from src.tasks.maintenance_tasks import expire_stale_orders

            result = expire_stale_orders()
            assert result["expired_count"] == 2
            assert result["orders"] == ["order_1", "order_2"]
            mock_db.close.assert_called_once()

    def test_expire_stale_orders_exception_rolls_back(self):
        mock_db = MagicMock()
        mock_svc = MagicMock()
        mock_svc.expire_stale_orders.side_effect = RuntimeError("db error")

        with (
            patch("src.database.connection.SessionLocal", return_value=mock_db),
            patch(
                "src.services.order_lifecycle.OrderExpirationService",
                return_value=mock_svc,
                create=True,
            ),
        ):
            from src.tasks.maintenance_tasks import expire_stale_orders

            with pytest.raises(RuntimeError, match="db error"):
                expire_stale_orders()
            mock_db.rollback.assert_called_once()
            mock_db.close.assert_called_once()

    def test_expire_stale_orders_empty_list(self):
        mock_db = MagicMock()
        mock_svc = MagicMock()
        mock_svc.expire_stale_orders.return_value = []

        with (
            patch("src.database.connection.SessionLocal", return_value=mock_db),
            patch(
                "src.services.order_lifecycle.OrderExpirationService",
                return_value=mock_svc,
                create=True,
            ),
        ):
            from src.tasks.maintenance_tasks import expire_stale_orders

            result = expire_stale_orders()
            assert result["expired_count"] == 0
            assert result["orders"] == []
