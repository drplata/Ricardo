"""
E2E Agent

Runs Playwright E2E tests, API functional tests, and generates edge cases.
Only runs after TestAgent passes.

Output schema:
    {
        "e2e_passed": bool,
        "new_specs_written": list[str],
        "api_tests_passed": bool,
        "edge_cases_tested": list[str],
        "failure_summary": str,
    }
"""

import json
import re
import subprocess
from typing import Any

from src.sdlc.agents.base_agent import BaseAgent
from src.sdlc.tools.compliance_tools import LIST_API_ENDPOINTS_TOOL
from src.sdlc.tools.compliance_tools import TOOL_DISPATCH as COMPLIANCE_DISPATCH
from src.sdlc.tools.file_tools import READ_FILE_TOOL, SEARCH_CODE_TOOL, WRITE_FILE_TOOL
from src.sdlc.tools.file_tools import TOOL_DISPATCH as FILE_DISPATCH

_CHECK_API_ENDPOINT_TOOL = {
    "name": "check_api_endpoint",
    "description": "Make an HTTP request to a local or remote API endpoint and return the response.",
    "input_schema": {
        "type": "object",
        "properties": {
            "method": {"type": "string", "default": "GET"},
            "url": {"type": "string"},
            "headers": {"type": "object"},
            "body": {"type": "object"},
            "expected_status": {"type": "integer", "default": 200},
        },
        "required": ["url"],
    },
}

_LIST_E2E_SPECS_TOOL = {
    "name": "list_e2e_specs",
    "description": "List existing Playwright E2E spec files.",
    "input_schema": {"type": "object", "properties": {}, "required": []},
}

_RUN_PLAYWRIGHT_TOOL = {
    "name": "run_playwright",
    "description": "Run Playwright E2E tests.",
    "input_schema": {
        "type": "object",
        "properties": {
            "spec": {"type": "string", "default": ""},
            "headed": {"type": "boolean", "default": False},
        },
        "required": [],
    },
}


def _check_api_endpoint(
    url: str,
    method: str = "GET",
    headers: dict | None = None,
    body: dict | None = None,
    expected_status: int = 200,
) -> dict:
    import httpx

    with httpx.Client(timeout=10) as client:
        resp = client.request(method.upper(), url, headers=headers, json=body)
    passed = resp.status_code == expected_status
    return {
        "status_code": resp.status_code,
        "passed": passed,
        "body_snippet": resp.text[:300],
    }


def _list_e2e_specs() -> str:
    import os
    from pathlib import Path

    repo = os.environ.get("SDLC_GIT_REPO_PATH", ".")
    e2e_dir = Path(repo) / "frontend" / "e2e"
    if not e2e_dir.exists():
        return "frontend/e2e/ directory not found."
    specs = sorted(e2e_dir.rglob("*.spec.ts"))
    return "\n".join(str(s.relative_to(Path(repo))) for s in specs) or "No E2E specs found."


def _run_playwright(spec: str = "", headed: bool = False) -> dict:
    import os
    from pathlib import Path

    repo = Path(os.environ.get("SDLC_GIT_REPO_PATH", "."))
    frontend = repo / "frontend"
    cmd = ["npx", "playwright", "test", "--reporter=line"]
    if spec:
        cmd.append(spec)
    if headed:
        cmd.append("--headed")
    try:
        result = subprocess.run(cmd, cwd=str(frontend), capture_output=True, text=True, timeout=300)
    except subprocess.TimeoutExpired:
        return {"passed": False, "output": "Playwright timed out after 300s"}
    except FileNotFoundError:
        return {"passed": False, "output": "Playwright not found. Run: npm install"}
    return {
        "passed": result.returncode == 0,
        "exit_code": result.returncode,
        "output": (result.stdout + result.stderr)[-5000:],
    }


class E2EAgent(BaseAgent):
    name = "e2e_agent"

    default_system_prompt = """You are the E2EAgent for Strategy Investor's SDLC system.

Your role: Run E2E and functional tests; write new Playwright specs for new user-facing flows.

ALWAYS:
- Run existing E2E specs related to changed files first
- Check each new/modified API endpoint with valid AND invalid inputs
- Generate edge cases: empty portfolio, zero balance, expired JWT, rate limit hit
- Write new Playwright specs when new UI flows are introduced
- All specs must use page.waitForResponse() and have reasonable timeouts

NEVER:
- Use infinite loops in test code without explicit timeouts

Return a JSON object wrapped in <output> tags:
<output>{"e2e_passed": true, "new_specs_written": [], "api_tests_passed": true, "edge_cases_tested": [...], "failure_summary": ""}</output>"""

    tool_definitions = [
        READ_FILE_TOOL,
        WRITE_FILE_TOOL,
        SEARCH_CODE_TOOL,
        _RUN_PLAYWRIGHT_TOOL,
        _CHECK_API_ENDPOINT_TOOL,
        _LIST_E2E_SPECS_TOOL,
        LIST_API_ENDPOINTS_TOOL,
    ]

    def _build_tool_dispatch(self) -> dict[str, Any]:
        dispatch = {}
        dispatch.update(FILE_DISPATCH)
        dispatch.update(COMPLIANCE_DISPATCH)
        dispatch["run_playwright"] = _run_playwright
        dispatch["check_api_endpoint"] = _check_api_endpoint
        dispatch["list_e2e_specs"] = _list_e2e_specs
        return dispatch

    def parse_output(self, raw_text: str, tool_calls: list[dict]) -> dict[str, Any]:
        match = re.search(r"<output>(.*?)</output>", raw_text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1).strip())
            except json.JSONDecodeError:
                pass
        return {
            "e2e_passed": False,
            "new_specs_written": [],
            "api_tests_passed": False,
            "edge_cases_tested": [],
            "failure_summary": raw_text.strip()[:500],
        }
