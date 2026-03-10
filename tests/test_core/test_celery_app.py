"""Tests for src/core/celery_app – create_celery_app, celery_task decorator, task_tracker."""

from unittest.mock import MagicMock, patch

from src.core.celery_app import (
    CELERY_AVAILABLE,
    create_celery_app,
)


class TestCeleryAvailability:
    def test_celery_available_is_bool(self):
        assert isinstance(CELERY_AVAILABLE, bool)


class TestCreateCeleryApp:
    @patch("src.core.celery_app.CELERY_AVAILABLE", False)
    def test_returns_none_when_unavailable(self):
        result = create_celery_app()
        assert result is None

    @patch("src.core.celery_app.CELERY_AVAILABLE", True)
    @patch("src.core.celery_app.crontab", MagicMock())
    @patch("src.core.celery_app.Celery")
    def test_creates_app_when_available(self, mock_celery_cls):
        mock_app = MagicMock()
        mock_celery_cls.return_value = mock_app
        result = create_celery_app()
        mock_celery_cls.assert_called_once()
        assert result is mock_app


# ── celery_task and task_tracker ─────────────────────────────


class TestCeleryTask:
    def test_celery_task_importable(self):
        from src.core.celery_app import celery_task

        assert callable(celery_task)

    def test_task_tracker_importable(self):
        from src.core.celery_app import task_tracker

        assert task_tracker is not None

    def test_celery_task_decorator_no_celery(self):
        """When Celery is not available, celery_task should return a passthrough."""
        from src.core.celery_app import celery_task

        @celery_task(name="test.task", bind=True)
        def my_task(self):
            return "result"

        # The decorator should not crash even without Celery running
        assert callable(my_task)

    def test_task_tracker_update_status(self):
        from src.core.celery_app import task_tracker

        task_tracker.update_status("task-1", "STARTED")
        task_tracker.update_status("task-1", "SUCCESS", result={"ok": True})
        # Should not raise
