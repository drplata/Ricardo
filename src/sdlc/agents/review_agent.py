"""
Review Agent

Reviews code quality, requirements coverage, and CLAUDE.md compliance.
Produces a scored quality report for the orchestrator.

Output schema:
    {
        "quality_score": int (0-100),
        "requirements_met": list[str],
        "requirements_missed": list[str],
        "violations": list[{"type": str, "location": str, "detail": str}],
        "anti_patterns_found": list[str],
        "recommendation": "approve" | "revise" | "reject",
        "summary": str,
    }
"""

import json
import re
from typing import Any

from src.sdlc.agents.base_agent import BaseAgent
from src.sdlc.tools.file_tools import READ_FILE_TOOL, SEARCH_CODE_TOOL
from src.sdlc.tools.file_tools import TOOL_DISPATCH as FILE_DISPATCH
from src.sdlc.tools.git_tools import GET_GIT_DIFF_TOOL, GIT_STATUS_TOOL
from src.sdlc.tools.git_tools import TOOL_DISPATCH as GIT_DISPATCH
from src.sdlc.tools.lint_tools import CHECK_RUFF_TOOL
from src.sdlc.tools.lint_tools import TOOL_DISPATCH as LINT_DISPATCH


def _get_memory_tool_def() -> dict:
    return {
        "name": "get_memory",
        "description": "Retrieve a specific memory by ID.",
        "input_schema": {
            "type": "object",
            "properties": {"memory_id": {"type": "integer"}},
            "required": ["memory_id"],
        },
    }


class ReviewAgent(BaseAgent):
    name = "review_agent"

    default_system_prompt = """You are the ReviewAgent for Strategy Investor's SDLC system.

Your role: Score code quality (0-100) and flag any violations before deployment.

Check in order:
1. Run check_ruff on modified files — any violation subtracts from score
2. Read the git diff and check against CLAUDE.md conventions
3. Verify all acceptance criteria from requirements phase are addressed
4. Flag any anti-pattern violations (see below)
5. Check for missing auth on new endpoints, missing rate limiting, missing type hints

Anti-patterns to flag:
- while True without timeout
- Bare except without logging
- print() instead of logger
- Hardcoded credentials
- Relative imports
- Functions > 80 lines
- Lines > 100 chars
- Missing @pytest.mark.timeout on risky tests
- Deferred imports patched at wrong path

Scoring:
- Start at 100
- -10 per ruff lint violation
- -15 per anti-pattern found
- -20 per acceptance criterion missed
- -5 per soft prohibition found

quality_score >= 80 = approve; 60-79 = revise; < 60 = reject

Return a JSON object wrapped in <output> tags:
<output>{"quality_score": 90, "requirements_met": [...], "requirements_missed": [...], "violations": [...], "anti_patterns_found": [], "recommendation": "approve", "summary": "..."}</output>"""

    tool_definitions = [
        READ_FILE_TOOL,
        SEARCH_CODE_TOOL,
        GET_GIT_DIFF_TOOL,
        GIT_STATUS_TOOL,
        CHECK_RUFF_TOOL,
        _get_memory_tool_def(),
    ]

    def memory_query(self, task: str) -> str:
        return f"code review best practice {task}"

    def memory_tags(self, task: str) -> list[str]:
        return ["code_review", "architectural_decision"]

    def _build_tool_dispatch(self) -> dict[str, Any]:
        from src.sdlc.memory.memory_retriever import get_memory

        dispatch = {}
        dispatch.update(FILE_DISPATCH)
        dispatch.update(GIT_DISPATCH)
        dispatch.update(LINT_DISPATCH)

        def _get_memory(memory_id: int) -> dict:
            return get_memory(self._db, memory_id) or {"error": f"Memory {memory_id} not found"}

        dispatch["get_memory"] = _get_memory
        return dispatch

    def parse_output(self, raw_text: str, tool_calls: list[dict]) -> dict[str, Any]:
        match = re.search(r"<output>(.*?)</output>", raw_text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1).strip())
            except json.JSONDecodeError:
                pass
        return {
            "quality_score": 0,
            "requirements_met": [],
            "requirements_missed": [],
            "violations": [],
            "anti_patterns_found": [],
            "recommendation": "revise",
            "summary": raw_text.strip()[:500],
        }
