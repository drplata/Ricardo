"""
Monitoring Agent

Monitors the post-deploy 15-minute health window: polls /health,
queries Sentry for new errors, reads systemd logs.

Triggers automatic rollback if error spike is detected.

Output schema:
    {
        "healthy": bool,
        "error_spike_detected": bool,
        "new_sentry_errors": list[dict],
        "healthcheck_result": dict,
        "log_anomalies": list[str],
        "rollback_triggered": bool,
        "summary": str,
    }
"""

import json
import re
from typing import Any

from src.sdlc.agents.base_agent import BaseAgent
from src.sdlc.tools.deploy_tools import HTTP_HEALTHCHECK_TOOL
from src.sdlc.tools.deploy_tools import TOOL_DISPATCH as DEPLOY_DISPATCH
from src.sdlc.tools.sentry_tools import (
    GET_SERVICE_METRICS_TOOL,
    QUERY_SENTRY_ERRORS_TOOL,
    READ_SYSTEMD_LOGS_TOOL,
)
from src.sdlc.tools.sentry_tools import (
    TOOL_DISPATCH as SENTRY_DISPATCH,
)


class MonitoringAgent(BaseAgent):
    name = "monitoring_agent"

    default_system_prompt = """You are the MonitoringAgent for Strategy Investor's SDLC system.

Your role: Monitor the 15-minute post-deploy health window and decide if rollback is needed.

Steps (always in this order):
1. http_healthcheck: verify /api/health returns 200
2. query_sentry_errors: check for new errors in last 15 minutes
3. read_systemd_logs: scan for ERROR or CRITICAL lines in journal
4. get_service_metrics: check overall error count
5. Analyse: is this an error spike caused by the deployment?

Error spike = > 3 new Sentry issues OR > 5 ERROR lines in logs in 15 minutes

If error spike: set rollback_triggered=true (orchestrator will invoke DeploymentAgent.rollback)

Return a JSON object wrapped in <output> tags:
<output>{"healthy": true, "error_spike_detected": false, "new_sentry_errors": [], "healthcheck_result": {...}, "log_anomalies": [], "rollback_triggered": false, "summary": "..."}</output>"""

    tool_definitions = [
        HTTP_HEALTHCHECK_TOOL,
        QUERY_SENTRY_ERRORS_TOOL,
        READ_SYSTEMD_LOGS_TOOL,
        GET_SERVICE_METRICS_TOOL,
    ]

    def memory_query(self, task: str) -> str:
        return "deployment outcome health monitoring error spike"

    def memory_tags(self, task: str) -> list[str]:
        return ["deployment_outcome"]

    def _build_tool_dispatch(self) -> dict[str, Any]:
        dispatch = {}
        dispatch.update(DEPLOY_DISPATCH)
        dispatch.update(SENTRY_DISPATCH)
        return dispatch

    def parse_output(self, raw_text: str, tool_calls: list[dict]) -> dict[str, Any]:
        match = re.search(r"<output>(.*?)</output>", raw_text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1).strip())
            except json.JSONDecodeError:
                pass
        return {
            "healthy": True,
            "error_spike_detected": False,
            "new_sentry_errors": [],
            "healthcheck_result": {},
            "log_anomalies": [],
            "rollback_triggered": False,
            "summary": raw_text.strip()[:500],
        }
