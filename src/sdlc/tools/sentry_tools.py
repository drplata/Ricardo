"""
Sentry Tools

Tools for querying Sentry error tracking via the Sentry REST API.
Used by MonitoringAgent to detect post-deploy error spikes and by
RequirementsAgent to understand auto-fixable issues.

SENTRY_DSN and MCP_SENTRY_TOKEN env vars are reused from CLAUDE.md config.

Tools:
    query_sentry_errors  — list new errors since a timestamp
    query_sentry_issue   — fetch a single Sentry issue by ID
    get_service_metrics  — basic health metrics (error rate, throughput)
"""

import os
from datetime import UTC, datetime, timedelta
from typing import Any

import httpx

from src.sdlc.exceptions import ToolExecutionError
from src.utils.logger import get_logger

logger = get_logger(__name__)

_SENTRY_ORG = "tbd-eu"
_SENTRY_PROJECT = "strategy-investor-api"
_SENTRY_API = "https://sentry.io/api/0"


def _token() -> str:
    # Try SDLC-specific key first, fall back to MCP token from CLAUDE.md
    token = os.environ.get("SDLC_SENTRY_TOKEN") or os.environ.get("SENTRY_AUTH_TOKEN")
    if not token:
        raise ToolExecutionError("sentry_tools", "Sentry token not configured.")
    return token


def _headers() -> dict[str, str]:
    return {"Authorization": f"Bearer {_token()}"}


def _get(path: str, params: dict | None = None) -> Any:
    url = f"{_SENTRY_API}{path}"
    with httpx.Client(timeout=15) as client:
        resp = client.get(url, headers=_headers(), params=params)
    if resp.status_code != 200:
        raise ToolExecutionError(
            "sentry_tools", f"GET {url} → {resp.status_code}: {resp.text[:300]}"
        )
    return resp.json()


# =============================================================================
# TOOL IMPLEMENTATIONS
# =============================================================================


def query_sentry_errors(
    minutes_back: int = 15,
    min_count: int = 1,
    max_issues: int = 20,
) -> list[dict]:
    """
    List Sentry issues that have new events in the past N minutes.
    Used by MonitoringAgent to detect post-deploy error spikes.

    Args:
        minutes_back: Look-back window in minutes.
        min_count: Minimum event count to include.
        max_issues: Maximum number of issues to return.

    Returns:
        List of issue dicts: id, title, count, firstSeen, lastSeen, permalink.
    """
    since = (datetime.now(UTC) - timedelta(minutes=minutes_back)).strftime("%Y-%m-%dT%H:%M:%SZ")
    params = {
        "query": f"times_seen:>{min_count - 1} firstSeen:>{since}",
        "sort": "date",
        "limit": max_issues,
        "environment": "production",
    }
    issues = _get(f"/projects/{_SENTRY_ORG}/{_SENTRY_PROJECT}/issues/", params)
    return [
        {
            "id": i["id"],
            "title": i["title"],
            "count": i.get("count", 0),
            "firstSeen": i.get("firstSeen", ""),
            "lastSeen": i.get("lastSeen", ""),
            "permalink": i.get("permalink", ""),
            "tags": {t["key"]: t["value"] for t in i.get("tags", [])},
        }
        for i in issues
    ]


def query_sentry_issue(issue_id: str) -> dict:
    """
    Fetch full details for a single Sentry issue.

    Returns:
        Dict with: id, title, culprit, count, firstSeen, lastSeen,
                   permalink, metadata, latestEvent (stacktrace snippet).
    """
    issue = _get(f"/issues/{issue_id}/")
    latest_event = _get(f"/issues/{issue_id}/events/latest/")

    # Extract simplified stacktrace
    stacktrace_lines = []
    for entry in latest_event.get("entries", []):
        if entry.get("type") == "exception":
            values = entry.get("data", {}).get("values", [])
            for exc_val in values[:1]:  # first exception
                frames = exc_val.get("stacktrace", {}).get("frames", [])
                for frame in frames[-5:]:  # last 5 frames
                    stacktrace_lines.append(
                        f"  {frame.get('filename', '?')}:{frame.get('lineno', '?')} "
                        f"in {frame.get('function', '?')}"
                    )

    return {
        "id": issue["id"],
        "title": issue["title"],
        "culprit": issue.get("culprit", ""),
        "count": issue.get("count", 0),
        "firstSeen": issue.get("firstSeen", ""),
        "lastSeen": issue.get("lastSeen", ""),
        "permalink": issue.get("permalink", ""),
        "metadata": issue.get("metadata", {}),
        "stacktrace": "\n".join(stacktrace_lines) if stacktrace_lines else "No stacktrace",
        "tags": {t["key"]: t["value"] for t in issue.get("tags", [])},
    }


def get_service_metrics(minutes_back: int = 60) -> dict:
    """
    Get high-level service health metrics from Sentry for the past N minutes.

    Returns:
        Dict with: error_count (int), unique_errors (int), period_minutes (int).
    """
    since = (datetime.now(UTC) - timedelta(minutes=minutes_back)).strftime("%Y-%m-%dT%H:%M:%SZ")
    params = {
        "query": f"firstSeen:>{since}",
        "limit": 1,
        "environment": "production",
    }
    try:
        issues = _get(f"/projects/{_SENTRY_ORG}/{_SENTRY_PROJECT}/issues/", params)
        # Sentry doesn't give aggregate counts directly in this endpoint;
        # use X-Hits header if available or count returned issues
        total_events = sum(int(i.get("count", 0)) for i in issues)
        unique_errors = len(issues)
    except Exception as exc:
        logger.warning("get_service_metrics failed: %s", exc)
        return {"error": str(exc), "period_minutes": minutes_back}

    return {
        "error_count": total_events,
        "unique_errors": unique_errors,
        "period_minutes": minutes_back,
        "since": since,
    }


def read_systemd_logs(service: str = "strategy-investor-api", lines: int = 100) -> str:
    """
    Read recent systemd journal logs via SSH.
    Delegates to deploy_tools.ssh_exec to avoid duplicating SSH logic.

    Returns:
        Last N lines of journal output as a string.
    """
    from src.sdlc.tools.deploy_tools import ssh_exec

    cmd = f"journalctl -u {service} --no-pager -n {lines} 2>&1"
    result = ssh_exec(cmd, timeout=30)
    return result.get("stdout", "") or result.get("stderr", "")


# =============================================================================
# CLAUDE TOOL DEFINITIONS
# =============================================================================

QUERY_SENTRY_ERRORS_TOOL = {
    "name": "query_sentry_errors",
    "description": "List Sentry errors seen in the last N minutes. Used for post-deploy monitoring.",
    "input_schema": {
        "type": "object",
        "properties": {
            "minutes_back": {"type": "integer", "default": 15},
            "min_count": {"type": "integer", "default": 1},
            "max_issues": {"type": "integer", "default": 20},
        },
        "required": [],
    },
}

QUERY_SENTRY_ISSUE_TOOL = {
    "name": "query_sentry_issue",
    "description": "Fetch full details for a Sentry issue by ID.",
    "input_schema": {
        "type": "object",
        "properties": {"issue_id": {"type": "string"}},
        "required": ["issue_id"],
    },
}

GET_SERVICE_METRICS_TOOL = {
    "name": "get_service_metrics",
    "description": "Get high-level error count and unique errors from Sentry.",
    "input_schema": {
        "type": "object",
        "properties": {"minutes_back": {"type": "integer", "default": 60}},
        "required": [],
    },
}

READ_SYSTEMD_LOGS_TOOL = {
    "name": "read_systemd_logs",
    "description": "Read recent systemd journal logs for a service.",
    "input_schema": {
        "type": "object",
        "properties": {
            "service": {"type": "string", "default": "strategy-investor-api"},
            "lines": {"type": "integer", "default": 100},
        },
        "required": [],
    },
}


TOOL_DISPATCH: dict[str, callable] = {
    "query_sentry_errors": query_sentry_errors,
    "query_sentry_issue": query_sentry_issue,
    "get_service_metrics": get_service_metrics,
    "read_systemd_logs": read_systemd_logs,
}
