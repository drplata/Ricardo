"""
Deploy Tools

Tools for SSH-based deployment operations: alembic migrations,
systemctl service management, and HTTP health checks.

These tools are used exclusively by DeploymentAgent and MonitoringAgent.
SSH key path comes from SDLC_DEPLOY_SSH_KEY_PATH env var.
"""

import os
import subprocess
import time

import httpx

from src.sdlc.exceptions import ToolExecutionError
from src.utils.logger import get_logger

logger = get_logger(__name__)


def _deploy_host() -> str:
    host = os.environ.get("SDLC_DEPLOY_HOST", "")
    if not host:
        raise ToolExecutionError("deploy_tools", "SDLC_DEPLOY_HOST is not configured.")
    return host


def _ssh_key() -> str:
    return os.environ.get("SDLC_DEPLOY_SSH_KEY_PATH", "~/.ssh/id_ed25519")


def _healthcheck_url() -> str:
    return os.environ.get("SDLC_HEALTHCHECK_URL", "https://api.strategy-investor.com/api/health")


# =============================================================================
# TOOL IMPLEMENTATIONS
# =============================================================================


def ssh_exec(command: str, timeout: int = 120) -> dict:
    """
    Execute a command on the production server via SSH.

    Args:
        command: Shell command to run on the remote host.
        timeout: Seconds before SSH command is killed.

    Returns:
        Dict with: stdout (str), stderr (str), exit_code (int), success (bool).
    """
    host = _deploy_host()
    key = os.path.expanduser(_ssh_key())
    cmd = [
        "ssh",
        "-i",
        key,
        "-o",
        "StrictHostKeyChecking=accept-new",
        "-o",
        "ConnectTimeout=15",
        f"root@{host}",
        command,
    ]
    try:
        result = subprocess.run(
            cmd,
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise ToolExecutionError("ssh_exec", f"SSH command timed out after {timeout}s: {command}")
    except FileNotFoundError:
        raise ToolExecutionError("ssh_exec", "ssh binary not found on PATH")

    success = result.returncode == 0
    logger.info("ssh_exec: exit=%d cmd=%r", result.returncode, command[:80])
    return {
        "stdout": result.stdout.strip(),
        "stderr": result.stderr.strip(),
        "exit_code": result.returncode,
        "success": success,
    }


def run_alembic_upgrade(revision: str = "head") -> dict:
    """
    Run alembic upgrade on the production server via SSH.

    Returns:
        Dict with ssh_exec result.
    """
    cmd = (
        f"cd /var/www/robo-advisor && source .venv/bin/activate && alembic upgrade {revision} 2>&1"
    )
    result = ssh_exec(cmd, timeout=180)
    if not result["success"]:
        raise ToolExecutionError(
            "run_alembic_upgrade",
            f"Migration failed: {result['stderr'] or result['stdout']}",
        )
    logger.info("run_alembic_upgrade: completed to %s", revision)
    return result


def run_alembic_downgrade(revision: str = "-1") -> dict:
    """
    Run alembic downgrade on the production server via SSH.
    Used for rollback. revision is typically '-1' (one step back).
    """
    cmd = (
        "cd /var/www/robo-advisor && "
        "source .venv/bin/activate && "
        f"alembic downgrade {revision} 2>&1"
    )
    result = ssh_exec(cmd, timeout=180)
    logger.info("run_alembic_downgrade: completed to %s", revision)
    return result


def systemctl_action(action: str, service: str = "strategy-investor-api") -> dict:
    """
    Run a systemctl command on the production server.

    Args:
        action: One of: start | stop | restart | status | is-active.
        service: Systemd service name.

    Returns:
        Dict with ssh_exec result.
    """
    valid_actions = {"start", "stop", "restart", "status", "is-active", "reload"}
    if action not in valid_actions:
        raise ToolExecutionError(
            "systemctl_action",
            f"Invalid action '{action}'. Must be one of: {valid_actions}",
        )
    cmd = f"systemctl {action} {service}"
    result = ssh_exec(cmd, timeout=60)
    logger.info("systemctl_action: %s %s → exit=%d", action, service, result["exit_code"])
    return result


def http_healthcheck(
    url: str = "",
    retries: int = 5,
    retry_delay_seconds: float = 5.0,
    timeout_seconds: float = 10.0,
) -> dict:
    """
    Check that a URL returns HTTP 200. Retries on failure.

    Args:
        url: URL to check. Defaults to SDLC_HEALTHCHECK_URL.
        retries: Number of attempts.
        retry_delay_seconds: Seconds to wait between retries.
        timeout_seconds: Per-request timeout.

    Returns:
        Dict with: healthy (bool), status_code (int | None),
                   attempts (int), url (str), body_snippet (str).
    """
    target = url or _healthcheck_url()
    last_status: int | None = None
    body_snippet = ""

    for attempt in range(1, retries + 1):
        try:
            with httpx.Client(timeout=timeout_seconds) as client:
                resp = client.get(target)
            last_status = resp.status_code
            body_snippet = resp.text[:200]
            if resp.status_code == 200:
                logger.info(
                    "http_healthcheck: %s returned 200 on attempt %d/%d", target, attempt, retries
                )
                return {
                    "healthy": True,
                    "status_code": 200,
                    "attempts": attempt,
                    "url": target,
                    "body_snippet": body_snippet,
                }
        except httpx.RequestError as exc:
            logger.warning("http_healthcheck: attempt %d/%d failed: %s", attempt, retries, exc)
            last_status = None
            body_snippet = str(exc)

        if attempt < retries:
            time.sleep(retry_delay_seconds)

    logger.error(
        "http_healthcheck: %s UNHEALTHY after %d attempts (last status=%s)",
        target,
        retries,
        last_status,
    )
    return {
        "healthy": False,
        "status_code": last_status,
        "attempts": retries,
        "url": target,
        "body_snippet": body_snippet,
    }


# =============================================================================
# CLAUDE TOOL DEFINITIONS
# =============================================================================

SSH_EXEC_TOOL = {
    "name": "ssh_exec",
    "description": "Execute a shell command on the production server via SSH.",
    "input_schema": {
        "type": "object",
        "properties": {
            "command": {"type": "string"},
            "timeout": {"type": "integer", "default": 120},
        },
        "required": ["command"],
    },
}

RUN_ALEMBIC_UPGRADE_TOOL = {
    "name": "run_alembic_upgrade",
    "description": "Run alembic upgrade on production via SSH.",
    "input_schema": {
        "type": "object",
        "properties": {"revision": {"type": "string", "default": "head"}},
        "required": [],
    },
}

RUN_ALEMBIC_DOWNGRADE_TOOL = {
    "name": "run_alembic_downgrade",
    "description": "Run alembic downgrade on production via SSH (rollback).",
    "input_schema": {
        "type": "object",
        "properties": {"revision": {"type": "string", "default": "-1"}},
        "required": [],
    },
}

SYSTEMCTL_ACTION_TOOL = {
    "name": "systemctl_action",
    "description": "Run systemctl start/stop/restart/status on the production service.",
    "input_schema": {
        "type": "object",
        "properties": {
            "action": {"type": "string"},
            "service": {"type": "string", "default": "strategy-investor-api"},
        },
        "required": ["action"],
    },
}

HTTP_HEALTHCHECK_TOOL = {
    "name": "http_healthcheck",
    "description": "Check that the API health endpoint returns 200. Retries on failure.",
    "input_schema": {
        "type": "object",
        "properties": {
            "url": {"type": "string", "default": ""},
            "retries": {"type": "integer", "default": 5},
            "retry_delay_seconds": {"type": "number", "default": 5.0},
        },
        "required": [],
    },
}


TOOL_DISPATCH: dict[str, callable] = {
    "ssh_exec": ssh_exec,
    "run_alembic_upgrade": run_alembic_upgrade,
    "run_alembic_downgrade": run_alembic_downgrade,
    "systemctl_action": systemctl_action,
    "http_healthcheck": http_healthcheck,
}
