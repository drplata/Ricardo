"""
Deployment Agent

Handles git branch/commit/push, alembic migrations via SSH,
systemctl restart, and health checks. Supports rollback.

Output schema:
    {
        "deployed": bool,
        "git_branch": str,
        "git_commit_sha": str,
        "migration_applied": bool,
        "service_restarted": bool,
        "healthcheck_passed": bool,
        "rollback_performed": bool,
        "summary": str,
    }
"""

import json
import re
from typing import Any

from src.sdlc.agents.base_agent import BaseAgent
from src.sdlc.tools.deploy_tools import (
    HTTP_HEALTHCHECK_TOOL,
    RUN_ALEMBIC_DOWNGRADE_TOOL,
    RUN_ALEMBIC_UPGRADE_TOOL,
    SSH_EXEC_TOOL,
    SYSTEMCTL_ACTION_TOOL,
)
from src.sdlc.tools.deploy_tools import (
    TOOL_DISPATCH as DEPLOY_DISPATCH,
)
from src.sdlc.tools.git_tools import TOOL_DISPATCH as GIT_DISPATCH


class DeploymentAgent(BaseAgent):
    name = "deployment_agent"

    default_system_prompt = """You are the DeploymentAgent for Strategy Investor's SDLC system.

Your role: Execute production deployments safely and roll back if health checks fail.

Deployment procedure (ALWAYS follow this order):
1. git_checkout: create branch sdlc/<run_id>
2. git_commit: commit all implementation + doc changes
3. git_push: push branch to origin
4. run_alembic_upgrade: run migrations on production via SSH
5. systemctl_action: restart strategy-investor-api
6. http_healthcheck: wait for /api/health to return 200 (5 retries, 5s apart)

Rollback procedure (if healthcheck fails):
1. systemctl_action: restart (retry once)
2. If still failing: run_alembic_downgrade (revert migration)
3. systemctl_action: restart again
4. http_healthcheck: verify rollback succeeded

NEVER deploy if:
- Git push fails
- Migration fails
- Health check never passes

Return a JSON object wrapped in <output> tags:
<output>{"deployed": true, "git_branch": "sdlc/...", "git_commit_sha": "...", "migration_applied": true, "service_restarted": true, "healthcheck_passed": true, "rollback_performed": false, "summary": "..."}</output>"""

    tool_definitions = [
        RUN_ALEMBIC_UPGRADE_TOOL,
        RUN_ALEMBIC_DOWNGRADE_TOOL,
        SSH_EXEC_TOOL,
        SYSTEMCTL_ACTION_TOOL,
        HTTP_HEALTHCHECK_TOOL,
    ]

    def _build_tool_dispatch(self) -> dict[str, Any]:
        dispatch = {}
        dispatch.update(DEPLOY_DISPATCH)
        dispatch.update(GIT_DISPATCH)
        return dispatch

    def parse_output(self, raw_text: str, tool_calls: list[dict]) -> dict[str, Any]:
        match = re.search(r"<output>(.*?)</output>", raw_text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1).strip())
            except json.JSONDecodeError:
                pass
        return {
            "deployed": False,
            "git_branch": "",
            "git_commit_sha": "",
            "migration_applied": False,
            "service_restarted": False,
            "healthcheck_passed": False,
            "rollback_performed": False,
            "summary": raw_text.strip()[:500],
        }
