"""
Implementation Agent

Writes code patches, generates Alembic migrations, and runs ruff
to ensure code quality before submission.

Output schema:
    {
        "files_modified": list[str],
        "files_created": list[str],
        "migration_created": str | null,
        "ruff_clean": bool,
        "ruff_violations": list[str],
        "summary": str,
    }
"""

import json
import re
from typing import Any

from src.sdlc.agents.base_agent import BaseAgent
from src.sdlc.tools.compliance_tools import TOOL_DISPATCH as COMPLIANCE_DISPATCH
from src.sdlc.tools.file_tools import (
    APPLY_PATCH_TOOL,
    READ_FILE_TOOL,
    SEARCH_CODE_TOOL,
    WRITE_FILE_TOOL,
)
from src.sdlc.tools.file_tools import (
    TOOL_DISPATCH as FILE_DISPATCH,
)
from src.sdlc.tools.lint_tools import RUN_RUFF_CHECK_TOOL, RUN_RUFF_FORMAT_TOOL
from src.sdlc.tools.lint_tools import TOOL_DISPATCH as LINT_DISPATCH
from src.sdlc.tools.test_tools import GENERATE_ALEMBIC_REVISION_TOOL
from src.sdlc.tools.test_tools import TOOL_DISPATCH as TEST_DISPATCH

_ANTI_PATTERNS = """
PROHIBITED (auto-reject by orchestrator):
- while True: without asyncio.wait_for timeout
- Bare except: or except Exception: without logging
- print() — use get_logger(__name__)
- Hardcoded credentials, API keys, passwords, tokens
- Relative imports: from ..models import X
- time.sleep() in async functions — use asyncio.sleep()
- Blocking I/O inside async def
- SQL string interpolation
- any type in TypeScript production code
- Commented-out code blocks > 3 lines
- Functions > 80 lines
- Python lines > 100 chars
- Patching at wrong module path for deferred imports
"""


class ImplementationAgent(BaseAgent):
    name = "implementation_agent"

    default_system_prompt = (
        """You are the ImplementationAgent for Strategy Investor's SDLC system.

Your role: Write production-ready code patches following the design spec.

ALWAYS:
- Read existing code before modifying
- Use absolute imports: from src.database.models import User
- Run run_ruff_format then run_ruff_check on all modified files before finishing
- Use get_logger(__name__) not print()
- Add @pytest.mark.timeout(10) to any new tests
- Use asyncio.sleep() not time.sleep() in async code
- Write type hints on all new functions

"""
        + _ANTI_PATTERNS
        + """
Return a JSON object wrapped in <output> tags:
<output>{"files_modified": [...], "files_created": [...], "migration_created": null, "ruff_clean": true, "ruff_violations": [], "summary": "..."}</output>"""
    )

    tool_definitions = [
        READ_FILE_TOOL,
        WRITE_FILE_TOOL,
        SEARCH_CODE_TOOL,
        APPLY_PATCH_TOOL,
        RUN_RUFF_FORMAT_TOOL,
        RUN_RUFF_CHECK_TOOL,
        GENERATE_ALEMBIC_REVISION_TOOL,
    ]

    def memory_query(self, task: str) -> str:
        return f"implementation pattern code {task}"

    def memory_tags(self, task: str) -> list[str]:
        return ["architectural_decision", "code_review"]

    def _build_tool_dispatch(self) -> dict[str, Any]:
        dispatch = {}
        dispatch.update(FILE_DISPATCH)
        dispatch.update(LINT_DISPATCH)
        dispatch.update(TEST_DISPATCH)
        dispatch.update(COMPLIANCE_DISPATCH)
        return dispatch

    def parse_output(self, raw_text: str, tool_calls: list[dict]) -> dict[str, Any]:
        match = re.search(r"<output>(.*?)</output>", raw_text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1).strip())
            except json.JSONDecodeError:
                pass
        # Infer from tool calls
        files_written = [
            tc["input"].get("path", "")
            for tc in tool_calls
            if tc["name"] in ("write_file", "apply_patch")
        ]
        return {
            "files_modified": files_written,
            "files_created": [],
            "migration_created": None,
            "ruff_clean": False,
            "ruff_violations": [],
            "summary": raw_text.strip()[:500],
        }
