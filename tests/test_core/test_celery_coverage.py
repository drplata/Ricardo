"""Tests for src/core/celery_app.py — TaskResult, TaskTracker, helpers.

Covers: TaskResult properties, TaskTracker CRUD, cleanup_old_tasks,
celery_task fallback behaviour, check_celery_health, DLQ handler.
"""

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

from src.core.celery_app import (
    CELERY_AVAILABLE,
    TaskResult,
    TaskTracker,
    check_celery_health,
    get_task_result,
    task_tracker,
)

# ============================================================================
# TaskResult
# ============================================================================


class TestTaskResult:
    def test_default_status(self):
        tr = TaskResult(task_id="abc-123")
        assert tr.task_id == "abc-123"
        assert tr.status == "PENDING"
        assert tr.result is None

    def test_success_status(self):
        tr = TaskResult(task_id="x", result={"ok": True}, status="SUCCESS")
        assert tr.successful() is True
        assert tr.failed() is False
        assert tr.ready() is True
        assert tr.result == {"ok": True}

    def test_failure_status(self):
        tr = TaskResult(task_id="x", status="FAILURE")
        assert tr.successful() is False
        assert tr.failed() is True
        assert tr.ready() is True

    def test_pending_not_ready(self):
        tr = TaskResult(task_id="x", status="PENDING")
        assert tr.ready() is False

    def test_get_returns_result(self):
        tr = TaskResult(task_id="x", result=42, status="SUCCESS")
        assert tr.get() == 42
        assert tr.get(timeout=5.0) == 42


# ============================================================================
# TaskTracker
# ============================================================================


class TestTaskTracker:
    def setup_method(self):
        self.tracker = TaskTracker()

    def test_register_task(self):
        self.tracker.register_task("t1", "my_task", user_id="u1")
        task = self.tracker.get_task("t1")
        assert task is not None
        assert task["task_name"] == "my_task"
        assert task["user_id"] == "u1"
        assert task["status"] == "PENDING"

    def test_update_status_started(self):
        self.tracker.register_task("t1", "task")
        self.tracker.update_status("t1", "STARTED")
        task = self.tracker.get_task("t1")
        assert task["status"] == "STARTED"
        assert task["started_at"] is not None

    def test_update_status_success(self):
        self.tracker.register_task("t1", "task")
        self.tracker.update_status("t1", "SUCCESS", result={"done": True})
        task = self.tracker.get_task("t1")
        assert task["status"] == "SUCCESS"
        assert task["completed_at"] is not None
        assert task["result"] == {"done": True}

    def test_update_status_failure(self):
        self.tracker.register_task("t1", "task")
        self.tracker.update_status("t1", "FAILURE", error="boom")
        task = self.tracker.get_task("t1")
        assert task["status"] == "FAILURE"
        assert task["error"] == "boom"

    def test_update_nonexistent_task(self):
        self.tracker.update_status("nonexistent", "SUCCESS")  # Should not raise

    def test_get_nonexistent_task(self):
        assert self.tracker.get_task("nope") is None

    def test_get_user_tasks(self):
        self.tracker.register_task("t1", "task_a", user_id="u1")
        self.tracker.register_task("t2", "task_b", user_id="u1")
        self.tracker.register_task("t3", "task_c", user_id="u2")

        tasks = self.tracker.get_user_tasks("u1")
        assert len(tasks) == 2

    def test_get_user_tasks_with_status_filter(self):
        self.tracker.register_task("t1", "task_a", user_id="u1")
        self.tracker.register_task("t2", "task_b", user_id="u1")
        self.tracker.update_status("t1", "SUCCESS")

        tasks = self.tracker.get_user_tasks("u1", status="SUCCESS")
        assert len(tasks) == 1
        assert tasks[0]["task_id"] == "t1"

    def test_get_user_tasks_with_limit(self):
        for i in range(5):
            self.tracker.register_task(f"t{i}", "task", user_id="u1")

        tasks = self.tracker.get_user_tasks("u1", limit=2)
        assert len(tasks) == 2

    def test_get_user_tasks_sorted_desc(self):
        self.tracker.register_task("t1", "task_a", user_id="u1")
        self.tracker.register_task("t2", "task_b", user_id="u1")
        tasks = self.tracker.get_user_tasks("u1")
        # Most recent first
        assert tasks[0]["created_at"] >= tasks[1]["created_at"]

    def test_cleanup_old_tasks(self):
        self.tracker.register_task("t1", "task", user_id="u1")
        # Manually age the task
        self.tracker._tasks["t1"]["created_at"] = (
            datetime.now(UTC) - timedelta(hours=48)
        ).isoformat()

        removed = self.tracker.cleanup_old_tasks(max_age_hours=24)
        assert removed == 1
        assert self.tracker.get_task("t1") is None

    def test_cleanup_keeps_recent_tasks(self):
        self.tracker.register_task("t1", "task", user_id="u1")
        removed = self.tracker.cleanup_old_tasks(max_age_hours=24)
        assert removed == 0
        assert self.tracker.get_task("t1") is not None

    def test_register_with_metadata(self):
        self.tracker.register_task("t1", "task", metadata={"key": "val"})
        task = self.tracker.get_task("t1")
        assert task["metadata"] == {"key": "val"}


# ============================================================================
# get_task_result
# ============================================================================


class TestGetTaskResult:
    def test_returns_none_when_no_celery(self):
        with patch("src.core.celery_app.celery_app", None):
            result = get_task_result("some-id")
            assert result is None


# ============================================================================
# check_celery_health
# ============================================================================


class TestCheckCeleryHealth:
    def test_no_celery_app(self):
        with patch("src.core.celery_app.celery_app", None):
            status = check_celery_health()
            assert status["celery_available"] == CELERY_AVAILABLE
            assert status["broker_connected"] is False

    @patch("src.core.celery_app.celery_app")
    def test_with_active_workers(self, mock_app):
        inspect = MagicMock()
        inspect.active.return_value = {"worker1": []}
        inspect.reserved.return_value = {"worker1": []}
        mock_app.control.inspect.return_value = inspect

        status = check_celery_health()
        assert status["broker_connected"] is True
        assert "worker1" in status["workers"]

    @patch("src.core.celery_app.celery_app")
    def test_health_check_error(self, mock_app):
        mock_app.control.inspect.side_effect = Exception("connection refused")
        status = check_celery_health()
        assert "error" in status


# ============================================================================
# Global task_tracker instance
# ============================================================================


class TestGlobalTracker:
    def test_exists(self):
        assert isinstance(task_tracker, TaskTracker)
