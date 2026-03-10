"""
GitHub Tools

Tools for interacting with the GitHub API via httpx REST.
No GitHub MCP server dependency — direct REST calls.

SDLC_GITHUB_TOKEN env var must be set (ghp_... personal access token or
a GitHub App installation token with repo + issues scopes).

Tools:
    get_github_issue   — fetch issue details and comments
    list_github_issues — list open issues with labels/milestone
    create_github_issue — create a new issue (for backlog population)
    add_issue_comment  — add a comment to an existing issue
    close_github_issue — close an issue with a resolution comment
"""

import os
from typing import Any

import httpx

from src.sdlc.exceptions import ToolExecutionError
from src.utils.logger import get_logger

logger = get_logger(__name__)

_GITHUB_API = "https://api.github.com"
_REPO = "rgarcia1991/Robo-advisor"  # from CLAUDE.md


def _headers() -> dict[str, str]:
    token = os.environ.get("SDLC_GITHUB_TOKEN", "")
    if not token:
        raise ToolExecutionError("github_tools", "SDLC_GITHUB_TOKEN is not configured.")
    return {
        "Authorization": f"Bearer {token}",
        "Accept": "application/vnd.github+json",
        "X-GitHub-Api-Version": "2022-11-28",
    }


def _get(path: str, params: dict | None = None) -> Any:
    url = f"{_GITHUB_API}{path}"
    with httpx.Client(timeout=15) as client:
        resp = client.get(url, headers=_headers(), params=params)
    if resp.status_code not in (200, 201):
        raise ToolExecutionError(
            "github_tools", f"GET {url} → {resp.status_code}: {resp.text[:300]}"
        )
    return resp.json()


def _post(path: str, body: dict) -> Any:
    url = f"{_GITHUB_API}{path}"
    with httpx.Client(timeout=15) as client:
        resp = client.post(url, headers=_headers(), json=body)
    if resp.status_code not in (200, 201):
        raise ToolExecutionError(
            "github_tools", f"POST {url} → {resp.status_code}: {resp.text[:300]}"
        )
    return resp.json()


def _patch(path: str, body: dict) -> Any:
    url = f"{_GITHUB_API}{path}"
    with httpx.Client(timeout=15) as client:
        resp = client.patch(url, headers=_headers(), json=body)
    if resp.status_code not in (200, 201):
        raise ToolExecutionError(
            "github_tools", f"PATCH {url} → {resp.status_code}: {resp.text[:300]}"
        )
    return resp.json()


# =============================================================================
# TOOL IMPLEMENTATIONS
# =============================================================================


def get_github_issue(issue_number: int) -> dict:
    """
    Fetch a GitHub issue with its body and first 20 comments.

    Returns:
        Dict with: number, title, body, state, labels, created_at, comments.
    """
    issue = _get(f"/repos/{_REPO}/issues/{issue_number}")
    comments_raw = _get(f"/repos/{_REPO}/issues/{issue_number}/comments", {"per_page": 20})
    comments = [
        {"author": c["user"]["login"], "body": c["body"], "created_at": c["created_at"]}
        for c in comments_raw
    ]
    return {
        "number": issue["number"],
        "title": issue["title"],
        "body": issue.get("body", ""),
        "state": issue["state"],
        "labels": [lb["name"] for lb in issue.get("labels", [])],
        "created_at": issue["created_at"],
        "url": issue["html_url"],
        "comments": comments,
    }


def list_github_issues(
    state: str = "open",
    labels: str = "",
    per_page: int = 20,
) -> list[dict]:
    """
    List repository issues.

    Args:
        state: "open" | "closed" | "all".
        labels: Comma-separated label names to filter by.
        per_page: Max issues to return (max 100).

    Returns:
        List of issue summary dicts.
    """
    params: dict[str, Any] = {"state": state, "per_page": min(per_page, 100)}
    if labels:
        params["labels"] = labels
    issues = _get(f"/repos/{_REPO}/issues", params)
    return [
        {
            "number": i["number"],
            "title": i["title"],
            "state": i["state"],
            "labels": [lb["name"] for lb in i.get("labels", [])],
            "created_at": i["created_at"],
            "url": i["html_url"],
        }
        for i in issues
        if "pull_request" not in i  # exclude PRs from issue listing
    ]


def create_github_issue(
    title: str,
    body: str,
    labels: list[str] | None = None,
) -> dict:
    """
    Create a new GitHub issue (for backlog population by ReviewAgent).

    Returns:
        Dict with: number, title, url.
    """
    payload: dict[str, Any] = {"title": title, "body": body}
    if labels:
        payload["labels"] = labels
    issue = _post(f"/repos/{_REPO}/issues", payload)
    logger.info("create_github_issue: #%d %s", issue["number"], title[:60])
    return {"number": issue["number"], "title": issue["title"], "url": issue["html_url"]}


def add_issue_comment(issue_number: int, body: str) -> dict:
    """Add a comment to an existing issue."""
    comment = _post(f"/repos/{_REPO}/issues/{issue_number}/comments", {"body": body})
    return {"comment_id": comment["id"], "url": comment["html_url"]}


def close_github_issue(issue_number: int, resolution_comment: str = "") -> dict:
    """
    Close a GitHub issue with an optional resolution comment.

    Returns:
        Dict with: number, state, url.
    """
    if resolution_comment:
        add_issue_comment(issue_number, resolution_comment)
    issue = _patch(f"/repos/{_REPO}/issues/{issue_number}", {"state": "closed"})
    logger.info("close_github_issue: #%d closed", issue_number)
    return {"number": issue["number"], "state": issue["state"], "url": issue["html_url"]}


# =============================================================================
# CLAUDE TOOL DEFINITIONS
# =============================================================================

GET_GITHUB_ISSUE_TOOL = {
    "name": "get_github_issue",
    "description": "Fetch a GitHub issue with comments.",
    "input_schema": {
        "type": "object",
        "properties": {"issue_number": {"type": "integer"}},
        "required": ["issue_number"],
    },
}

LIST_GITHUB_ISSUES_TOOL = {
    "name": "list_github_issues",
    "description": "List repository GitHub issues by state and labels.",
    "input_schema": {
        "type": "object",
        "properties": {
            "state": {"type": "string", "default": "open"},
            "labels": {"type": "string", "default": ""},
            "per_page": {"type": "integer", "default": 20},
        },
        "required": [],
    },
}

CREATE_GITHUB_ISSUE_TOOL = {
    "name": "create_github_issue",
    "description": "Create a new GitHub issue.",
    "input_schema": {
        "type": "object",
        "properties": {
            "title": {"type": "string"},
            "body": {"type": "string"},
            "labels": {"type": "array", "items": {"type": "string"}},
        },
        "required": ["title", "body"],
    },
}

ADD_ISSUE_COMMENT_TOOL = {
    "name": "add_issue_comment",
    "description": "Add a comment to an existing GitHub issue.",
    "input_schema": {
        "type": "object",
        "properties": {
            "issue_number": {"type": "integer"},
            "body": {"type": "string"},
        },
        "required": ["issue_number", "body"],
    },
}

CLOSE_GITHUB_ISSUE_TOOL = {
    "name": "close_github_issue",
    "description": "Close a GitHub issue with an optional resolution comment.",
    "input_schema": {
        "type": "object",
        "properties": {
            "issue_number": {"type": "integer"},
            "resolution_comment": {"type": "string", "default": ""},
        },
        "required": ["issue_number"],
    },
}


TOOL_DISPATCH: dict[str, callable] = {
    "get_github_issue": get_github_issue,
    "list_github_issues": list_github_issues,
    "create_github_issue": create_github_issue,
    "add_issue_comment": add_issue_comment,
    "close_github_issue": close_github_issue,
}
