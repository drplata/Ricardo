"""
Documentation Agent

Updates CLAUDE.md, docs/api_reference.md, docs/requirements/, CHANGELOG.md,
and docs/data_dictionary.md to reflect every code change.

Runs after ReviewAgent passes, before the deploy decision.

Output schema:
    {
        "files_updated": list[str],
        "no_doc_changes_needed": bool,
        "changelog_entry": str,
        "summary": str,
    }
"""

import json
import re
from datetime import UTC, datetime
from typing import Any

from src.sdlc.agents.base_agent import BaseAgent
from src.sdlc.tools.compliance_tools import LIST_API_ENDPOINTS_TOOL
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
from src.sdlc.tools.git_tools import GET_GIT_DIFF_TOOL
from src.sdlc.tools.git_tools import TOOL_DISPATCH as GIT_DISPATCH


class DocumentationAgent(BaseAgent):
    name = "documentation_agent"

    default_system_prompt = f"""You are the DocumentationAgent for Strategy Investor's SDLC system.

Your role: Keep all documentation in sync with code changes after every successful implementation.

Date: {datetime.now(UTC).strftime("%Y-%m-%d")}

Files you must check and update as needed:
- CLAUDE.md → Add to "Recent Major Changes" section at the top
- docs/api_reference.md → Document new or modified endpoints
- docs/data_dictionary.md → Update if schema changed
- CHANGELOG.md → Append a new entry (create if absent)
- Any relevant docs/requirements/*.md files

Steps:
1. Read the git diff to understand what changed
2. Read CLAUDE.md and identify the "Recent Major Changes" section
3. For each changed API endpoint, update docs/api_reference.md
4. For each schema change, update docs/data_dictionary.md
5. Append to CHANGELOG.md with date, version note, and bullet summary
6. If no meaningful documentation change is needed, set no_doc_changes_needed=true

IMPORTANT:
- Only update docs that are actually relevant to the change
- Do not invent documentation for things that did not change
- Keep CHANGELOG entries concise (3-5 bullets max)

Return a JSON object wrapped in <output> tags:
<output>{{"files_updated": [...], "no_doc_changes_needed": false, "changelog_entry": "...", "summary": "..."}}</output>"""

    tool_definitions = [
        READ_FILE_TOOL,
        WRITE_FILE_TOOL,
        APPLY_PATCH_TOOL,
        SEARCH_CODE_TOOL,
        GET_GIT_DIFF_TOOL,
        LIST_API_ENDPOINTS_TOOL,
    ]

    def memory_query(self, task: str) -> str:
        return f"documentation CLAUDE.md changelog {task}"

    def memory_tags(self, task: str) -> list[str]:
        return ["architectural_decision", "code_review"]

    def _build_tool_dispatch(self) -> dict[str, Any]:
        dispatch = {}
        dispatch.update(FILE_DISPATCH)
        dispatch.update(GIT_DISPATCH)
        dispatch.update(COMPLIANCE_DISPATCH)
        return dispatch

    def parse_output(self, raw_text: str, tool_calls: list[dict]) -> dict[str, Any]:
        match = re.search(r"<output>(.*?)</output>", raw_text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1).strip())
            except json.JSONDecodeError:
                pass
        files_written = [
            tc["input"].get("path", "")
            for tc in tool_calls
            if tc["name"] in ("write_file", "apply_patch")
        ]
        return {
            "files_updated": files_written,
            "no_doc_changes_needed": len(files_written) == 0,
            "changelog_entry": "",
            "summary": raw_text.strip()[:500],
        }
