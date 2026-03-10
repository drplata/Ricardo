"""
GitHub Webhook Handler

Receives GitHub push / PR / issue events and triggers the SDLC pipeline.

Verification: HMAC-SHA256 using SDLC_GITHUB_WEBHOOK_SECRET (same pattern as Stripe webhooks).

Supported event types:
    - push           → full pipeline on main/develop branch pushes
    - issues.opened  → full pipeline to address the issue
    - pull_request.closed + merged → full pipeline on merge to main/develop
    - issues.labeled with 'sdlc-run' → manual trigger via GitHub label

All other event types are acknowledged but ignored.
"""

import hashlib
import hmac
import json
import os
from typing import Any

from src.sdlc.exceptions import SDLCDisabledError, WebhookVerificationError
from src.utils.logger import get_logger

logger = get_logger(__name__)

_SDLC_BRANCHES = {"main", "develop", "master"}


def verify_github_signature(payload: bytes, x_hub_signature_256: str) -> None:
    """
    Verify GitHub webhook HMAC-SHA256 signature.

    Args:
        payload: Raw request body bytes.
        x_hub_signature_256: Value of the X-Hub-Signature-256 header.

    Raises:
        WebhookVerificationError: If signature is missing or invalid.
    """
    secret = os.environ.get("SDLC_GITHUB_WEBHOOK_SECRET", "")
    if not secret:
        raise WebhookVerificationError("github", detail="SDLC_GITHUB_WEBHOOK_SECRET not configured")

    if not x_hub_signature_256 or not x_hub_signature_256.startswith("sha256="):
        raise WebhookVerificationError("github", detail="Missing or malformed X-Hub-Signature-256")

    expected = (
        "sha256="
        + hmac.new(
            secret.encode(),
            payload,
            hashlib.sha256,
        ).hexdigest()
    )

    if not hmac.compare_digest(expected, x_hub_signature_256):
        raise WebhookVerificationError("github", detail="Signature mismatch")


def parse_github_event(
    event_type: str,
    payload: dict[str, Any],
) -> dict[str, Any] | None:
    """
    Parse a GitHub webhook payload into a normalised SDLC trigger context.

    Returns None if the event should be ignored.

    Returns dict with keys:
        task        : str — human-readable task description for the orchestrator
        source      : "github"
        branch      : str | None
        repo        : str
        event_type  : str
        raw_payload : dict (original payload, truncated to 10K chars when serialised)
    """
    enabled = os.environ.get("SDLC_ENABLED", "false").lower() == "true"
    if not enabled:
        raise SDLCDisabledError()

    repo = payload.get("repository", {}).get("full_name", "unknown")

    # -----------------------------------------------------------------
    # push event
    # -----------------------------------------------------------------
    if event_type == "push":
        ref = payload.get("ref", "")
        branch = ref.replace("refs/heads/", "")
        if branch not in _SDLC_BRANCHES:
            logger.debug("GitHub push on non-tracked branch %s — ignored", branch)
            return None

        commits = payload.get("commits", [])
        commit_messages = "; ".join(c.get("message", "")[:120] for c in commits[:5])
        pusher = payload.get("pusher", {}).get("name", "unknown")

        task = (
            f"Review and integrate the following code push to {branch} by {pusher}. "
            f"Commits: {commit_messages or 'No commit messages available'}. "
            f"Run the full SDLC pipeline: verify tests pass, check for regressions, "
            f"and deploy if all checks pass."
        )
        return {
            "task": task,
            "source": "github",
            "branch": branch,
            "repo": repo,
            "event_type": event_type,
            "raw_payload": payload,
        }

    # -----------------------------------------------------------------
    # issues event
    # -----------------------------------------------------------------
    if event_type == "issues":
        action = payload.get("action", "")
        issue = payload.get("issue", {})

        if action == "opened":
            title = issue.get("title", "")
            body = issue.get("body", "")[:500]
            issue_number = issue.get("number", "?")
            labels = [lbl.get("name", "") for lbl in issue.get("labels", [])]

            task = (
                f"Implement a fix or feature for GitHub issue #{issue_number}: {title}. "
                f"Description: {body}. "
                f"Labels: {', '.join(labels) or 'none'}. "
                f"Run the full SDLC pipeline including tests and deploy if approved."
            )
            return {
                "task": task,
                "source": "github",
                "branch": None,
                "repo": repo,
                "event_type": event_type,
                "issue_number": issue_number,
                "raw_payload": payload,
            }

        if action == "labeled":
            label_name = payload.get("label", {}).get("name", "")
            if label_name == "sdlc-run":
                title = issue.get("title", "")
                body = issue.get("body", "")[:500]
                issue_number = issue.get("number", "?")
                task = (
                    f"Manual SDLC trigger via 'sdlc-run' label on issue #{issue_number}: {title}. "
                    f"Description: {body}."
                )
                return {
                    "task": task,
                    "source": "github",
                    "branch": None,
                    "repo": repo,
                    "event_type": event_type,
                    "issue_number": issue_number,
                    "raw_payload": payload,
                }

        logger.debug("GitHub issues action '%s' — ignored", action)
        return None

    # -----------------------------------------------------------------
    # pull_request event
    # -----------------------------------------------------------------
    if event_type == "pull_request":
        action = payload.get("action", "")
        pr = payload.get("pull_request", {})
        merged = pr.get("merged", False)
        base_branch = pr.get("base", {}).get("ref", "")

        if action == "closed" and merged and base_branch in _SDLC_BRANCHES:
            title = pr.get("title", "")
            body = pr.get("body", "")[:400]
            pr_number = pr.get("number", "?")
            author = pr.get("user", {}).get("login", "unknown")

            task = (
                f"PR #{pr_number} by {author} was merged into {base_branch}: {title}. "
                f"Description: {body}. "
                f"Run post-merge pipeline: verify integration tests, check security, "
                f"and deploy to production if all gates pass."
            )
            return {
                "task": task,
                "source": "github",
                "branch": base_branch,
                "repo": repo,
                "event_type": event_type,
                "pr_number": pr_number,
                "raw_payload": payload,
            }

        logger.debug(
            "GitHub PR action '%s' merged=%s base=%s — ignored", action, merged, base_branch
        )
        return None

    logger.debug("GitHub event '%s' — not handled", event_type)
    return None


def build_task_from_github_payload(
    event_type: str,
    raw_body: bytes,
    x_hub_signature_256: str,
) -> dict[str, Any] | None:
    """
    Full GitHub webhook processing:
    1. Verify HMAC signature
    2. Parse JSON
    3. Convert to SDLC trigger context

    Returns None if the event should be silently acknowledged without starting a pipeline.

    Raises:
        WebhookVerificationError: Signature invalid.
        SDLCDisabledError: SDLC system disabled via env.
        ValueError: Malformed JSON payload.
    """
    verify_github_signature(raw_body, x_hub_signature_256)
    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Malformed GitHub webhook JSON: {exc}") from exc

    return parse_github_event(event_type, payload)
