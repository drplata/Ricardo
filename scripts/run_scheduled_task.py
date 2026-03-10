#!/usr/bin/env python3
"""
Cron-compatible task runner for scheduled tasks.

Runs Celery-defined tasks synchronously without requiring
a Celery worker. Used as a lightweight alternative for VPS
deployments where Celery overhead is unnecessary.

Usage:
    python scripts/run_scheduled_task.py <task_name>

Available tasks:
    purge_stale_recommendations   — Daily at 1:00 AM UTC
    cleanup_expired_audit_logs    — Weekly Sunday 3:00 AM UTC
    generate_compliance_report    — Weekly Monday 6:00 AM UTC
    check_suitability             — Monthly 1st at 7:00 AM UTC
    check_rebalancing             — Every 4 hours at :15

See crontab for scheduling.
"""

import logging
import os
import sys

# Ensure project root is on the path
project_root = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
sys.path.insert(0, project_root)

# Load environment
from dotenv import load_dotenv

load_dotenv(os.path.join(project_root, ".env"))

# Configure logging
logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
    handlers=[logging.StreamHandler(sys.stdout)],
)
logger = logging.getLogger("scheduled_task_runner")

TASKS = {
    "purge_stale_recommendations": "src.tasks.compliance_tasks.purge_stale_recommendations",
    "cleanup_expired_audit_logs": "src.tasks.compliance_tasks.cleanup_expired_audit_logs",
    "generate_compliance_report": "src.tasks.compliance_tasks.generate_compliance_report",
    "check_suitability": "src.tasks.compliance_tasks.check_suitability_reassessment",
    "check_rebalancing": "src.tasks.portfolio_tasks.check_rebalancing_all",
}


class MockSelf:
    """Mock Celery task self for sync execution."""

    class request:
        id = "cron-sync"

    @staticmethod
    def retry(**kwargs):
        raise RuntimeError("Retry not supported in cron mode")


def run_task(task_name: str) -> None:
    """Import and run a task by name."""
    if task_name not in TASKS:
        logger.error(f"Unknown task: {task_name}")
        logger.info(f"Available tasks: {', '.join(sorted(TASKS.keys()))}")
        sys.exit(1)

    module_path = TASKS[task_name]
    module_name, func_name = module_path.rsplit(".", 1)

    logger.info(f"Running task: {task_name} ({module_path})")

    try:
        import importlib

        module = importlib.import_module(module_name)
        func = getattr(module, func_name)

        # The @celery_task decorator wraps functions — when Celery is
        # not available, they already run synchronously. If Celery IS
        # installed but no broker is running, we call the underlying
        # function directly with a mock self.
        if hasattr(func, "__wrapped__"):
            result = func.__wrapped__(
                MockSelf(),
            )
        elif callable(func):
            # Try calling with mock self (for bind=True tasks)
            try:
                result = func(MockSelf())
            except TypeError:
                result = func()
        else:
            raise TypeError(f"{func_name} is not callable")

        logger.info(f"Task completed: {result}")

    except Exception as e:
        logger.error(f"Task failed: {e}", exc_info=True)
        sys.exit(1)


if __name__ == "__main__":
    if len(sys.argv) < 2:
        print(__doc__)
        sys.exit(1)

    run_task(sys.argv[1])
