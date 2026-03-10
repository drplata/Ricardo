"""
Sentry Webhook Handler

Receives Sentry issue-alert webhooks and triggers the SDLC pipeline
only when auto-fix is enabled AND the issue carries the 'auto-fixable' tag.

Verification: HMAC-SHA256 using SDLC_SENTRY_WEBHOOK_SECRET
(Sentry signs with sentry-hook-signature header).

Guard: SDLC_SENTRY_AUTO_FIX_ENABLED must be 'true' (default: false — safe default).
"""

import hashlib
import hmac
import json
import os
from typing import Any

from src.sdlc.exceptions import SDLCDisabledError, WebhookVerificationError
from src.utils.logger import get_logger

logger = get_logger(__name__)

_AUTO_FIXABLE_TAG = "auto-fixable"


def verify_sentry_signature(payload: bytes, sentry_hook_signature: str) -> None:
    """
    Verify Sentry webhook HMAC-SHA256 signature.

    Sentry sends the hex digest (no 'sha256=' prefix) in the
    sentry-hook-signature header.

    Raises:
        WebhookVerificationError: If secret not configured or signature invalid.
    """
    secret = os.environ.get("SDLC_SENTRY_WEBHOOK_SECRET", "")
    if not secret:
        # Allow unsigned webhooks only in non-production with explicit opt-out
        env = os.environ.get("ENVIRONMENT", "development").lower()
        if env in ("production", "prod", "staging"):
            raise WebhookVerificationError(
                "sentry", detail="SDLC_SENTRY_WEBHOOK_SECRET not configured in production"
            )
        logger.warning(
            "SDLC_SENTRY_WEBHOOK_SECRET not configured — skipping verification (non-prod)"
        )
        return

    expected = hmac.new(secret.encode(), payload, hashlib.sha256).hexdigest()
    if not hmac.compare_digest(expected, sentry_hook_signature or ""):
        raise WebhookVerificationError("sentry", detail="Sentry signature mismatch")


def parse_sentry_event(payload: dict[str, Any]) -> dict[str, Any] | None:
    """
    Parse a Sentry issue-alert payload into a normalised SDLC trigger context.

    Returns None if the event should be ignored (not auto-fixable or wrong action).

    Checks:
    1. SDLC_SENTRY_AUTO_FIX_ENABLED == 'true'
    2. action == 'triggered' (new issue alert)
    3. Issue has 'auto-fixable' tag set to 'yes' or 'true'
    """
    enabled = os.environ.get("SDLC_ENABLED", "false").lower() == "true"
    if not enabled:
        raise SDLCDisabledError()

    auto_fix = os.environ.get("SDLC_SENTRY_AUTO_FIX_ENABLED", "false").lower() == "true"
    if not auto_fix:
        logger.debug("SDLC_SENTRY_AUTO_FIX_ENABLED=false — ignoring Sentry webhook")
        return None

    action = payload.get("action", "")
    if action != "triggered":
        logger.debug("Sentry webhook action '%s' — ignored (only 'triggered' handled)", action)
        return None

    data = payload.get("data", {})
    issue = data.get("issue", {})
    tags = {t.get("key"): t.get("value") for t in issue.get("tags", []) if isinstance(t, dict)}

    is_auto_fixable = tags.get(_AUTO_FIXABLE_TAG, "").lower() in ("yes", "true", "1")
    if not is_auto_fixable:
        logger.debug("Sentry issue missing 'auto-fixable' tag — ignored")
        return None

    issue_id = issue.get("id", "unknown")
    title = issue.get("title", "Unknown error")
    culprit = issue.get("culprit", "")
    level = issue.get("level", "error")
    project = issue.get("project", {}).get("slug", "unknown")
    permalink = issue.get("permalink", "")
    first_seen = issue.get("firstSeen", "")
    count = issue.get("count", 1)

    task = (
        f"Fix Sentry {level} in project '{project}': {title}. "
        f"Culprit: {culprit or 'unknown'}. "
        f"Issue ID: {issue_id}. First seen: {first_seen}. Occurrence count: {count}. "
        f"Reference: {permalink}. "
        f"Diagnose the root cause, implement a fix, write a regression test, "
        f"and deploy if all pipeline checks pass."
    )

    return {
        "task": task,
        "source": "sentry",
        "branch": None,
        "sentry_issue_id": issue_id,
        "sentry_project": project,
        "sentry_level": level,
        "event_type": "issue_alert",
        "raw_payload": payload,
    }


def build_task_from_sentry_payload(
    raw_body: bytes,
    sentry_hook_signature: str,
) -> dict[str, Any] | None:
    """
    Full Sentry webhook processing:
    1. Verify HMAC signature
    2. Parse JSON
    3. Convert to SDLC trigger context

    Returns None if the event should be silently acknowledged without starting a pipeline.

    Raises:
        WebhookVerificationError: Signature invalid.
        SDLCDisabledError: SDLC system disabled via env.
        ValueError: Malformed JSON payload.
    """
    verify_sentry_signature(raw_body, sentry_hook_signature)
    try:
        payload = json.loads(raw_body)
    except json.JSONDecodeError as exc:
        raise ValueError(f"Malformed Sentry webhook JSON: {exc}") from exc

    return parse_sentry_event(payload)
