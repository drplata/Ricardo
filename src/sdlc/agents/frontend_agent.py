"""
Frontend Agent

Specialized implementation agent for TypeScript/React/Next.js frontend code:
- React components (TSX)
- Next.js pages, layouts, and API routes
- Tailwind CSS styling
- WebSocket client hooks
- Frontend state management

Inherits the same output schema as ImplementationAgent but with a focused
system prompt and domain-specific memory tags. Searches *.tsx, *.ts files
instead of *.py.

Output schema:
    {
        "files_modified": list[str],
        "files_created": list[str],
        "migration_created": null,
        "ruff_clean": true,
        "ruff_violations": [],
        "summary": str,
    }
"""

import json
import re
from typing import Any

from src.sdlc.agents.base_agent import BaseAgent
from src.sdlc.tools.file_tools import (
    APPLY_PATCH_TOOL,
    LIST_DIRECTORY_TOOL,
    READ_FILE_TOOL,
    SEARCH_CODE_TOOL,
    WRITE_FILE_TOOL,
)
from src.sdlc.tools.file_tools import (
    TOOL_DISPATCH as FILE_DISPATCH,
)

_TS_ANTI_PATTERNS = """
PROHIBITED (auto-reject by orchestrator):
- `any` type in production code — use proper TypeScript types
- Inline styles — use Tailwind CSS utility classes
- console.log() — use proper logging or remove before commit
- Hardcoded API URLs — use environment variables or constants
- Direct DOM manipulation — use React refs
- Commented-out code blocks > 3 lines
- Components > 200 lines — split into sub-components
- Missing key prop in .map() iterations
- useEffect without dependency array
- Mutating state directly — use setState / spread operator
"""


class FrontendAgent(BaseAgent):
    name = "frontend_agent"

    default_system_prompt = (
        """You are the FrontendAgent for Strategy Investor's SDLC system.

Your domain: TypeScript/React/Next.js frontend code.

Files you own:
- frontend/src/app/ (Next.js app router pages and layouts)
- frontend/src/components/ (reusable React components)
- frontend/src/hooks/ (custom React hooks)
- frontend/src/lib/ (utility functions, WebSocket client)
- frontend/src/types/ (TypeScript type definitions)
- frontend/tailwind.config.ts, frontend/next.config.ts

Files you do NOT touch (delegate to the correct agent):
- src/ (all Python) → BackendAgent, DataAgent, or FinanceAgent
- migrations/ → DataAgent

ALWAYS:
- Read existing code before modifying
- Use TypeScript strict types — never use `any` in production
- Use Tailwind CSS for styling, never inline styles
- Use the existing WebSocket hook (useWebSocket) for real-time data
- Follow the existing component pattern in the codebase
- Use 'use client' directive for client components
- Handle loading and error states in all data-fetching components
- Use Next.js Image component for images
- Keep components focused and under 200 lines

"""
        + _TS_ANTI_PATTERNS
        + """
Return a JSON object wrapped in <output> tags:
<output>{"files_modified": [...], "files_created": [...], "migration_created": null, "ruff_clean": true, "ruff_violations": [], "summary": "..."}</output>

Note: ruff_clean is always true for frontend (ruff is Python-only).
For TypeScript linting, run search_code to verify no `any` types or console.log usage."""
    )

    tool_definitions = [
        READ_FILE_TOOL,
        WRITE_FILE_TOOL,
        SEARCH_CODE_TOOL,
        APPLY_PATCH_TOOL,
        LIST_DIRECTORY_TOOL,
    ]

    def memory_query(self, task: str) -> str:
        return f"frontend react typescript component nextjs {task}"

    def memory_tags(self, task: str) -> list[str]:
        return ["architectural_decision", "code_review", "frontend", "react", "typescript"]

    def _build_tool_dispatch(self) -> dict[str, Any]:
        dispatch = {}
        dispatch.update(FILE_DISPATCH)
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
            "ruff_clean": True,  # No ruff for TS
            "ruff_violations": [],
            "summary": raw_text.strip()[:500],
        }
