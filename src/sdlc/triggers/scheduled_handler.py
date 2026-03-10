"""
Scheduled Trigger Handler

Builds SDLC trigger contexts for the four Celery beat schedules:

1. daily_health_review    — 03:00 UTC daily
   MonitoringAgent checks pattern alerts; escalates to full pipeline if anomalies found.

2. weekly_code_review     — Sunday 04:00 UTC
   ReviewAgent scans recent commits; creates GitHub issues for any findings.

3. pattern_decay          — 05:00 UTC daily
   Decays memory relevance scores; promotes recurring patterns.

4. weekly_agent_improve   — Monday 02:00 UTC
   ReflectionEngine.run_agent_improvement() evolves underperforming agent prompts.

Each handler returns either a trigger context dict (to pass to SDLCOrchestrator.run())
or None if no pipeline run is needed.
"""

import os
from typing import Any

from src.sdlc.exceptions import SDLCDisabledError
from src.utils.logger import get_logger

logger = get_logger(__name__)


def _check_enabled() -> None:
    if os.environ.get("SDLC_ENABLED", "false").lower() != "true":
        raise SDLCDisabledError()


# ---------------------------------------------------------------------------
# Daily health review
# ---------------------------------------------------------------------------


def build_daily_health_trigger() -> dict[str, Any]:
    """
    Build trigger context for the daily health review.

    The orchestrator runs MonitoringAgent in standalone mode:
    checks Sentry error trends, systemd logs, and /health endpoint.
    If an anomaly is found it escalates to a full pipeline run targeting
    the module with the most errors.
    """
    _check_enabled()
    logger.info("Scheduled trigger: daily_health_review")
    return {
        "task": (
            "Daily automated health review. "
            "Check Sentry for error spikes in the last 24 hours, read systemd logs for "
            "CRITICAL/ERROR lines, and query /health endpoint. "
            "If you detect a recurring error pattern (>3 occurrences in 24h) on any module, "
            "run the full SDLC pipeline to investigate and fix it. "
            "If everything is healthy, just log a summary and exit without deploying."
        ),
        "source": "scheduled",
        "branch": None,
        "schedule_type": "daily_health_review",
        "dry_run": False,
        "raw_payload": {"schedule_type": "daily_health_review"},
    }


# ---------------------------------------------------------------------------
# Weekly code review
# ---------------------------------------------------------------------------


def build_weekly_code_review_trigger() -> dict[str, Any]:
    """
    Build trigger context for the weekly code quality review.

    ReviewAgent reads the last 7 days of commits, scores code quality,
    and creates GitHub issues for any findings with severity >= medium.
    No deployment is made — this is a review-only pass.
    """
    _check_enabled()
    logger.info("Scheduled trigger: weekly_code_review")
    return {
        "task": (
            "Weekly automated code review. "
            "Analyse all commits pushed in the last 7 days. "
            "For each commit: check for anti-pattern violations, missing tests, "
            "security smells, and compliance gaps. "
            "Create a prioritised GitHub issue for each finding with severity >= medium. "
            "Group related findings into a single issue where possible. "
            "Do NOT deploy — this is review and issue-creation only."
        ),
        "source": "scheduled",
        "branch": None,
        "schedule_type": "weekly_code_review",
        "dry_run": True,
        "raw_payload": {"schedule_type": "weekly_code_review"},
    }


# ---------------------------------------------------------------------------
# Pattern decay (memory maintenance)
# ---------------------------------------------------------------------------


def build_pattern_decay_trigger() -> dict[str, Any]:
    """
    Build a trigger context for the daily pattern-decay maintenance job.

    This does NOT start a full pipeline — the Celery task calls
    memory_store.run_relevance_decay() directly without going through
    the orchestrator. This context is returned for logging purposes only.
    """
    _check_enabled()
    logger.info("Scheduled trigger: pattern_decay")
    return {
        "task": "Daily memory relevance decay and pattern promotion.",
        "source": "scheduled",
        "branch": None,
        "schedule_type": "pattern_decay",
        "dry_run": True,
        "raw_payload": {"schedule_type": "pattern_decay"},
    }


# ---------------------------------------------------------------------------
# Weekly agent improvement
# ---------------------------------------------------------------------------


def build_agent_improvement_trigger() -> dict[str, Any]:
    """
    Build trigger context for the weekly agent improvement run.

    This does NOT start a full pipeline — the Celery task calls
    ReflectionEngine.run_agent_improvement() directly.
    This context is returned for logging purposes only.
    """
    _check_enabled()
    logger.info("Scheduled trigger: weekly_agent_improve")
    return {
        "task": "Weekly agent performance review and system prompt evolution.",
        "source": "scheduled",
        "branch": None,
        "schedule_type": "weekly_agent_improve",
        "dry_run": True,
        "raw_payload": {"schedule_type": "weekly_agent_improve"},
    }
