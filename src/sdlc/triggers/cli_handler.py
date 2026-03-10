"""
CLI Trigger Handler

Normalises a free-text CLI task description into an SDLC trigger context
dict that the orchestrator can consume directly.

Used by scripts/sdlc_cli.py and the /api/v1/sdlc/run REST endpoint.
"""

import os
from typing import Any

from src.sdlc.exceptions import SDLCDisabledError
from src.utils.logger import get_logger

logger = get_logger(__name__)


def build_task_from_cli(
    task: str,
    dry_run: bool = False,
    agent: str | None = None,
) -> dict[str, Any]:
    """
    Build an SDLC trigger context from a CLI command.

    Args:
        task:    Free-text task description (what the pipeline should do).
        dry_run: If True the orchestrator plans only — no commits or deploys.
        agent:   If provided, run only this single agent instead of the full pipeline.

    Returns:
        Dict with keys: task, source, dry_run, single_agent, raw_payload.

    Raises:
        SDLCDisabledError: SDLC system disabled via env.
        ValueError: Empty task string.
    """
    enabled = os.environ.get("SDLC_ENABLED", "false").lower() == "true"
    if not enabled:
        raise SDLCDisabledError()

    task = task.strip()
    if not task:
        raise ValueError("Task description must not be empty")

    if len(task) > 10_000:
        raise ValueError("Task description exceeds 10,000 character limit")

    logger.info("CLI trigger: task=%r dry_run=%s agent=%s", task[:80], dry_run, agent)

    return {
        "task": task,
        "source": "cli",
        "branch": None,
        "dry_run": dry_run,
        "single_agent": agent,
        "raw_payload": {
            "task": task,
            "dry_run": dry_run,
            "agent": agent,
        },
    }
