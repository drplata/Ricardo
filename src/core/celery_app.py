"""
Background Task Queue Configuration (Celery)

Provides asynchronous task processing for:
- Heavy analysis jobs
- Scheduled portfolio rebalancing checks
- Batch market data updates
- Email/notification delivery
- Report generation

Configuration:
    CELERY_BROKER_URL: Redis URL for message broker
    CELERY_RESULT_BACKEND: Redis URL for results
"""

import logging
import os
from datetime import UTC, datetime
from functools import wraps
from typing import Any

logger = logging.getLogger(__name__)

# Check if Celery is available
try:
    from celery import Celery
    from celery.schedules import crontab

    CELERY_AVAILABLE = True
except ImportError:
    CELERY_AVAILABLE = False
    Celery = None
    crontab = None

# =============================================================================
# CELERY APP CONFIGURATION
# =============================================================================


def create_celery_app() -> Any | None:
    """Create and configure Celery application."""
    if not CELERY_AVAILABLE:
        logger.warning("Celery not installed. Background tasks disabled.")
        return None

    broker_url = os.getenv("CELERY_BROKER_URL", "redis://localhost:6379/1")
    result_backend = os.getenv("CELERY_RESULT_BACKEND", "redis://localhost:6379/2")

    app = Celery(
        "robo_advisor",
        broker=broker_url,
        backend=result_backend,
        include=[
            "src.tasks.analysis_tasks",
            "src.tasks.notification_tasks",
            "src.tasks.portfolio_tasks",
            "src.tasks.market_tasks",
            "src.tasks.maintenance_tasks",
            "src.tasks.sdlc_tasks",
            "src.tasks.rl_tasks",
        ],
    )

    # Configuration
    app.conf.update(
        # Task settings
        task_serializer="json",
        accept_content=["json"],
        result_serializer="json",
        timezone="UTC",
        enable_utc=True,
        # Task execution
        task_acks_late=True,  # Acknowledge after task completion
        task_reject_on_worker_lost=True,
        worker_prefetch_multiplier=1,  # One task at a time per worker
        # Result backend
        result_expires=3600,  # Results expire after 1 hour
        # Task time limits
        task_soft_time_limit=300,  # 5 minute soft limit
        task_time_limit=600,  # 10 minute hard limit
        # Retry settings
        task_default_retry_delay=60,  # 1 minute retry delay
        task_max_retries=3,
        # Rate limiting
        task_annotations={
            "src.tasks.analysis_tasks.run_full_analysis": {
                "rate_limit": "10/m"  # Max 10 per minute
            },
            "src.tasks.market_tasks.fetch_market_data": {
                "rate_limit": "30/m"  # Max 30 per minute
            },
            "src.tasks.rl_tasks.train_rl_model": {
                "rate_limit": "2/m"  # Max 2 per minute (heavy compute)
            },
        },
        # Beat schedule (periodic tasks)
        beat_schedule={
            # Update market data every minute during market hours
            "update-market-quotes": {
                "task": "src.tasks.market_tasks.update_active_quotes",
                "schedule": 60.0,  # Every 60 seconds
            },
            # Check portfolio alerts every 5 minutes
            "check-portfolio-alerts": {
                "task": "src.tasks.portfolio_tasks.check_all_alerts",
                "schedule": 300.0,  # Every 5 minutes
            },
            # Refresh fundamental data daily at 6 AM UTC
            "refresh-fundamentals": {
                "task": "src.tasks.market_tasks.refresh_fundamental_cache",
                "schedule": crontab(hour=6, minute=0),
            },
            # Weekly strategy alignment refresh on Sundays at 2 AM UTC
            "refresh-alignments": {
                "task": "src.tasks.analysis_tasks.refresh_strategy_alignments",
                "schedule": crontab(day_of_week=0, hour=2, minute=0),
            },
            # C4: Check rebalancing for all portfolios every 4 hours
            "check-rebalancing": {
                "task": "src.tasks.portfolio_tasks.check_rebalancing_all",
                "schedule": crontab(hour="*/4", minute=15),
            },
            # ── Compliance Tasks (SEC/FINRA) ─────────────────────────────
            # Weekly audit log retention cleanup (Sundays 3 AM UTC)
            "compliance-cleanup-audit-logs": {
                "task": "src.tasks.compliance_tasks.cleanup_expired_audit_logs",
                "schedule": crontab(day_of_week=0, hour=3, minute=0),
            },
            # Daily stale recommendation purge (1 AM UTC)
            "compliance-purge-stale-recommendations": {
                "task": "src.tasks.compliance_tasks.purge_stale_recommendations",
                "schedule": crontab(hour=1, minute=0),
            },
            # Weekly compliance report (Mondays 6 AM UTC)
            "compliance-weekly-report": {
                "task": "src.tasks.compliance_tasks.generate_compliance_report",
                "schedule": crontab(day_of_week=1, hour=6, minute=0),
            },
            # Monthly suitability re-assessment check (1st of month, 7 AM UTC)
            "compliance-suitability-reassessment": {
                "task": "src.tasks.compliance_tasks.check_suitability_reassessment",
                "schedule": crontab(day_of_month=1, hour=7, minute=0),
            },
            # AUD-005: Purge expired idempotency keys daily at 4 AM UTC
            "cleanup-idempotency-keys": {
                "task": "src.tasks.maintenance_tasks.cleanup_idempotency_keys",
                "schedule": crontab(hour=4, minute=0),
            },
            # Expire stale paper trading orders hourly at :30
            "expire-stale-orders": {
                "task": "src.tasks.maintenance_tasks.expire_stale_orders",
                "schedule": crontab(minute=30),
            },
            # ── SDLC Agentic System ──────────────────────────────────────
            # Daily health review (MonitoringAgent) — 03:00 UTC
            "sdlc-daily-health-review": {
                "task": "src.tasks.sdlc_tasks.sdlc_daily_health_task",
                "schedule": crontab(hour=3, minute=0),
            },
            # Weekly code quality review (ReviewAgent) — Sunday 04:00 UTC
            "sdlc-weekly-code-review": {
                "task": "src.tasks.sdlc_tasks.sdlc_weekly_code_review",
                "schedule": crontab(day_of_week=0, hour=4, minute=0),
            },
            # Daily memory relevance decay + pattern promotion — 05:00 UTC
            "sdlc-pattern-decay": {
                "task": "src.tasks.sdlc_tasks.sdlc_pattern_decay_task",
                "schedule": crontab(hour=5, minute=0),
            },
            # Weekly agent prompt improvement (Opus) — Monday 02:00 UTC
            "sdlc-weekly-agent-improve": {
                "task": "src.tasks.sdlc_tasks.sdlc_agent_improve_task",
                "schedule": crontab(day_of_week=1, hour=2, minute=0),
            },
        },
    )

    return app


# Create the Celery app instance
celery_app = create_celery_app()


# =============================================================================
# TASK DECORATORS AND HELPERS
# =============================================================================


def celery_task(name: str = None, **kwargs):
    """
    Decorator for defining Celery tasks with fallback for when Celery is unavailable.

    When Celery is not installed, tasks run synchronously.

    Usage:
        @celery_task(name="my_task", bind=True, max_retries=3)
        def my_task(self, arg1, arg2):
            ...
    """

    def decorator(func):
        if celery_app:
            # Register with Celery
            return celery_app.task(name=name, **kwargs)(func)
        else:
            # Fallback: run synchronously
            @wraps(func)
            def sync_wrapper(*args, **kw):
                # If 'bind=True', first arg should be self (the task)
                if kwargs.get("bind"):
                    # Create a mock task object
                    class MockTask:
                        request = type("Request", (), {"id": "sync-" + str(id(func))})()

                        def retry(self, **retry_kwargs):
                            raise Exception("Task retry not available in sync mode")

                    return func(MockTask(), *args, **kw)
                return func(*args, **kw)

            # Add delay method for compatibility
            sync_wrapper.delay = lambda *a, **kw: sync_wrapper(*a, **kw)
            sync_wrapper.apply_async = lambda args=None, kwargs=None, **opts: sync_wrapper(
                *(args or ()), **(kwargs or {})
            )

            return sync_wrapper

    return decorator


class TaskResult:
    """
    Wrapper for task results providing a consistent interface
    regardless of whether Celery is available.
    """

    def __init__(self, task_id: str, result: Any = None, status: str = "PENDING"):
        self.task_id = task_id
        self._result = result
        self._status = status

    @property
    def status(self) -> str:
        return self._status

    @property
    def result(self) -> Any:
        return self._result

    def ready(self) -> bool:
        return self._status in ("SUCCESS", "FAILURE")

    def successful(self) -> bool:
        return self._status == "SUCCESS"

    def failed(self) -> bool:
        return self._status == "FAILURE"

    def get(self, timeout: float = None) -> Any:
        """Get the result (blocking if not ready)."""
        return self._result


def get_task_result(task_id: str) -> TaskResult | None:
    """
    Get the result of a task by ID.

    Returns TaskResult object with status and result.
    """
    if celery_app:
        from celery.result import AsyncResult

        result = AsyncResult(task_id, app=celery_app)
        return TaskResult(
            task_id=task_id, result=result.result if result.ready() else None, status=result.status
        )
    else:
        # No result tracking in sync mode
        return None


# =============================================================================
# TASK STATUS TRACKING
# =============================================================================


class TaskTracker:
    """
    In-memory task tracking for monitoring background jobs.

    In production, this would use Redis or the database.
    """

    def __init__(self):
        self._tasks: dict[str, dict] = {}

    def register_task(
        self,
        task_id: str,
        task_name: str,
        user_id: str | None = None,
        metadata: dict | None = None,
    ) -> None:
        """Register a new task."""
        self._tasks[task_id] = {
            "task_id": task_id,
            "task_name": task_name,
            "user_id": user_id,
            "status": "PENDING",
            "created_at": datetime.now(UTC).isoformat(),
            "started_at": None,
            "completed_at": None,
            "result": None,
            "error": None,
            "metadata": metadata or {},
        }

    def update_status(
        self,
        task_id: str,
        status: str,
        result: Any = None,
        error: str = None,
    ) -> None:
        """Update task status."""
        if task_id not in self._tasks:
            return

        self._tasks[task_id]["status"] = status

        if status == "STARTED":
            self._tasks[task_id]["started_at"] = datetime.now(UTC).isoformat()
        elif status in ("SUCCESS", "FAILURE"):
            self._tasks[task_id]["completed_at"] = datetime.now(UTC).isoformat()
            if result is not None:
                self._tasks[task_id]["result"] = result
            if error:
                self._tasks[task_id]["error"] = error

    def get_task(self, task_id: str) -> dict | None:
        """Get task info."""
        return self._tasks.get(task_id)

    def get_user_tasks(
        self,
        user_id: str,
        status: str | None = None,
        limit: int = 20,
    ) -> list[dict]:
        """Get tasks for a user."""
        tasks = [t for t in self._tasks.values() if t["user_id"] == user_id]

        if status:
            tasks = [t for t in tasks if t["status"] == status]

        # Sort by created_at descending
        tasks.sort(key=lambda t: t["created_at"], reverse=True)

        return tasks[:limit]

    def cleanup_old_tasks(self, max_age_hours: int = 24) -> int:
        """Remove tasks older than max_age_hours."""
        from datetime import timedelta

        cutoff = datetime.now(UTC) - timedelta(hours=max_age_hours)
        cutoff_str = cutoff.isoformat()

        old_tasks = [tid for tid, t in self._tasks.items() if t["created_at"] < cutoff_str]

        for tid in old_tasks:
            del self._tasks[tid]

        return len(old_tasks)


# Global task tracker instance
task_tracker = TaskTracker()


# =============================================================================
# HEALTH CHECK
# =============================================================================


def check_celery_health() -> dict:
    """
    Check Celery health status.

    Returns status dict with broker connectivity and worker info.
    """
    status = {
        "celery_available": CELERY_AVAILABLE,
        "broker_connected": False,
        "workers": [],
        "queues": [],
    }

    if not celery_app:
        return status

    try:
        # Check broker connection
        inspect = celery_app.control.inspect()

        # Get active workers
        active = inspect.active()
        if active:
            status["broker_connected"] = True
            status["workers"] = list(active.keys())

        # Get queue info
        reserved = inspect.reserved()
        if reserved:
            status["queues"] = list(reserved.keys())

    except Exception as e:
        logger.warning(f"Celery health check failed: {e}")
        status["error"] = str(e)

    return status


# =============================================================================
# DEAD LETTER QUEUE  (AUD-006)
# =============================================================================
# When a Celery task exhausts all retries, the failure signal fires.
# We persist the failed task details to the ``dead_letter_queue`` table
# so ops can inspect, retry, or resolve them via admin endpoints.
# =============================================================================


def _setup_dlq_signal():
    """Register the task_failure signal handler for dead letter queue."""
    if not CELERY_AVAILABLE or not celery_app:
        return

    from celery.signals import task_failure

    @task_failure.connect
    def on_task_failure(
        sender=None,
        task_id=None,
        exception=None,
        args=None,
        kwargs=None,
        traceback=None,
        einfo=None,
        **kw,
    ):
        """Persist permanently-failed tasks to the dead letter queue."""
        import traceback as tb_module

        task_name = sender.name if sender else "unknown"
        exc_type = type(exception).__name__ if exception else "Unknown"
        exc_msg = str(exception) if exception else ""
        tb_str = (
            "".join(tb_module.format_tb(traceback)) if traceback else (str(einfo) if einfo else "")
        )

        logger.warning(
            "DLQ: task %s [%s] failed permanently — %s: %s",
            task_name,
            task_id,
            exc_type,
            exc_msg,
        )

        try:
            from src.database.connection import SessionLocal
            from src.database.models import DeadLetterEntry

            db = SessionLocal()
            try:
                entry = DeadLetterEntry(
                    task_name=task_name,
                    task_id=task_id or "unknown",
                    args=list(args) if args else [],
                    kwargs=dict(kwargs) if kwargs else {},
                    exception_type=exc_type,
                    exception_message=exc_msg[:2000],  # Truncate long messages
                    traceback=tb_str[:10000],  # Truncate long tracebacks
                    failed_at=datetime.now(UTC),
                )
                db.add(entry)
                db.commit()
            except Exception:
                db.rollback()
                logger.exception("DLQ: failed to persist dead letter entry")
            finally:
                db.close()
        except Exception:
            logger.exception("DLQ: could not import DB modules")


# Wire up the DLQ signal handler at module load time
_setup_dlq_signal()
