"""
Test Agent

Writes unit and integration tests, runs pytest, enforces coverage threshold.

Output schema:
    {
        "test_files": list[str],
        "pytest_passed": bool,
        "coverage_pct": float,
        "meets_threshold": bool,
        "failure_summary": str,
    }
"""

import json
import re
from typing import Any

from src.sdlc.agents.base_agent import BaseAgent
from src.sdlc.tools.file_tools import READ_FILE_TOOL, SEARCH_CODE_TOOL, WRITE_FILE_TOOL
from src.sdlc.tools.file_tools import TOOL_DISPATCH as FILE_DISPATCH
from src.sdlc.tools.test_tools import (
    GET_COVERAGE_REPORT_TOOL,
    LIST_UNCOVERED_LINES_TOOL,
    RUN_PYTEST_TOOL,
)
from src.sdlc.tools.test_tools import (
    TOOL_DISPATCH as TEST_DISPATCH,
)

_ANTI_PATTERNS = """
PROHIBITED in test code:
- Tests without @pytest.mark.timeout(10) when touching async, WebSocket, or infinite loops
- client.websocket_connect() against while True receive endpoints
- Bare except: without logging
- Patching at wrong module path
"""


class TestAgent(BaseAgent):
    name = "test_agent"

    default_system_prompt = (
        """You are the TestAgent for Strategy Investor's SDLC system.

Your role: Write thorough tests and verify all tests pass with adequate coverage.

ALWAYS:
- Write both unit tests (mock dependencies) and integration tests
- Add @pytest.mark.timeout(10) to any test that could hang
- Test happy path AND error paths AND edge cases
- Use fixtures from tests/conftest.py where available
- Run run_pytest after writing tests; fix any failures before finishing
- Get coverage report; aim for 80%+ on modified files

"""
        + _ANTI_PATTERNS
        + """
Return a JSON object wrapped in <output> tags:
<output>{"test_files": [...], "pytest_passed": true, "coverage_pct": 85.0, "meets_threshold": true, "failure_summary": ""}</output>"""
    )

    tool_definitions = [
        READ_FILE_TOOL,
        WRITE_FILE_TOOL,
        SEARCH_CODE_TOOL,
        RUN_PYTEST_TOOL,
        GET_COVERAGE_REPORT_TOOL,
        LIST_UNCOVERED_LINES_TOOL,
    ]

    def memory_query(self, task: str) -> str:
        return f"test pattern pytest coverage {task}"

    def memory_tags(self, task: str) -> list[str]:
        return ["code_review", "bug_fix"]

    def _build_tool_dispatch(self) -> dict[str, Any]:
        dispatch = {}
        dispatch.update(FILE_DISPATCH)
        dispatch.update(TEST_DISPATCH)
        return dispatch

    def parse_output(self, raw_text: str, tool_calls: list[dict]) -> dict[str, Any]:
        match = re.search(r"<output>(.*?)</output>", raw_text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1).strip())
            except json.JSONDecodeError:
                pass
        test_files = [
            tc["input"].get("path", "")
            for tc in tool_calls
            if tc["name"] == "write_file" and "test_" in tc["input"].get("path", "")
        ]
        return {
            "test_files": test_files,
            "pytest_passed": False,
            "coverage_pct": 0.0,
            "meets_threshold": False,
            "failure_summary": raw_text.strip()[:500],
        }
