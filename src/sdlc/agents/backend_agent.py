"""
Backend Agent

Specialized implementation agent for Python backend code:
- FastAPI routes, middleware, dependencies
- Service layer (src/services/)
- API schemas and validation
- Configuration and constants
- Utility modules

Inherits the same output schema as ImplementationAgent but with a focused
system prompt, narrower tool set, and domain-specific memory tags that
reduce context size from ~80K to ~40-60K tokens.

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
- Commented-out code blocks > 3 lines
- Functions > 80 lines
- Python lines > 100 chars
- Patching at wrong module path for deferred imports
"""


class BackendAgent(BaseAgent):
    name = "backend_agent"

    default_system_prompt = (
        """You are the BackendAgent for Strategy Investor's SDLC system.

Your domain: Python backend code — FastAPI routes, services, middleware,
dependencies, API schemas, configuration, and utility modules.

Files you own:
- src/api/ (routes, middleware, dependencies, main.py)
- src/services/ (all service modules)
- src/config/ (constants, settings)
- src/utils/ (logger, helpers)
- src/core/ (blackboard, event bus)

Files you do NOT touch (delegate to the correct agent):
- src/database/, migrations/ → DataAgent
- src/models/, src/agents/ → FinanceAgent
- frontend/ → FrontendAgent

ALWAYS:
- Read existing code before modifying
- Use absolute imports: from src.database.models import User
- Run run_ruff_format then run_ruff_check on all modified files before finishing
- Use get_logger(__name__) not print()
- Write type hints on all new functions
- Use asyncio.sleep() not time.sleep() in async code
- Use Depends() for FastAPI dependency injection
- Validate inputs with Pydantic models
- Return proper HTTP status codes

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
    ]

    def memory_query(self, task: str) -> str:
        return f"backend api route service fastapi {task}"

    def memory_tags(self, task: str) -> list[str]:
        return ["architectural_decision", "code_review", "backend", "api", "service"]

    def _build_tool_dispatch(self) -> dict[str, Any]:
        dispatch = {}
        dispatch.update(FILE_DISPATCH)
        dispatch.update(LINT_DISPATCH)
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
