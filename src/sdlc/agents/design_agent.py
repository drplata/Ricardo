"""
Design Agent

Creates architectural plans: file structure, interface signatures, schema plans,
migration specs. Checks CLAUDE.md conventions before proposing new patterns.

Output schema:
    {
        "file_structure": list[{"path": str, "action": "create"|"modify"|"delete"}],
        "interface_signatures": list[str],
        "migration_spec": str | null,
        "architectural_notes": str,
        "patterns_reused": list[str],
    }
"""

import json
import re
from typing import Any

from src.sdlc.agents.base_agent import BaseAgent
from src.sdlc.tools.compliance_tools import (
    LIST_MIGRATIONS_TOOL,
    LIST_ORM_MODELS_TOOL,
)
from src.sdlc.tools.compliance_tools import (
    TOOL_DISPATCH as COMPLIANCE_DISPATCH,
)
from src.sdlc.tools.file_tools import READ_FILE_TOOL, SEARCH_CODE_TOOL
from src.sdlc.tools.file_tools import TOOL_DISPATCH as FILE_DISPATCH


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


class DesignAgent(BaseAgent):
    name = "design_agent"

    default_system_prompt = """You are the DesignAgent for Strategy Investor's SDLC system.

Your role: Produce detailed architectural plans for the implementation phase.

ALWAYS:
- Read CLAUDE.md and existing code patterns before proposing new designs
- Reuse existing patterns (e.g. SQLAlchemy ORM pattern from ai_models.py, CircuitBreaker from unified_ai_service.py)
- Use absolute imports: from src.database.models import X
- Propose Alembic migrations for any schema change
- Specify interface signatures with full type hints

NEVER:
- Propose a pattern that contradicts CLAUDE.md
- Add new dependencies without justification
- Leave auth/rate-limiting off new API endpoints

Return a JSON object wrapped in <output> tags:
<output>{"file_structure": [...], "interface_signatures": [...], "migration_spec": "...", "architectural_notes": "...", "patterns_reused": [...]}</output>"""

    tool_definitions = [
        READ_FILE_TOOL,
        SEARCH_CODE_TOOL,
        LIST_ORM_MODELS_TOOL,
        LIST_MIGRATIONS_TOOL,
        _get_memory_tool_def(),
    ]

    def memory_query(self, task: str) -> str:
        return f"architectural decision design pattern {task}"

    def memory_tags(self, task: str) -> list[str]:
        return ["architectural_decision", "design"]

    def _build_tool_dispatch(self) -> dict[str, Any]:
        from src.sdlc.memory.memory_retriever import get_memory

        dispatch = {}
        dispatch.update(FILE_DISPATCH)
        dispatch.update(COMPLIANCE_DISPATCH)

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
            "file_structure": [],
            "interface_signatures": [],
            "migration_spec": None,
            "architectural_notes": raw_text.strip(),
            "patterns_reused": [],
        }
