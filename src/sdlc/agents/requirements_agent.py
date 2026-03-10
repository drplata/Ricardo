"""
Requirements Agent

Parses GitHub issues, Sentry errors, and CLI task descriptions into structured
acceptance criteria with complexity estimate and compliance flags.

Output schema:
    {
        "acceptance_criteria": list[str],
        "complexity": "low" | "medium" | "high",
        "compliance_flags": list[str],  # e.g. ["FINRA", "GDPR"]
        "affected_files": list[str],
        "out_of_scope": list[str],
    }
"""

import json
import re
from typing import Any

from src.sdlc.agents.base_agent import BaseAgent
from src.sdlc.tools.compliance_tools import LIST_API_ENDPOINTS_TOOL
from src.sdlc.tools.compliance_tools import TOOL_DISPATCH as COMPLIANCE_DISPATCH
from src.sdlc.tools.file_tools import READ_FILE_TOOL, SEARCH_CODE_TOOL
from src.sdlc.tools.file_tools import TOOL_DISPATCH as FILE_DISPATCH
from src.sdlc.tools.github_tools import GET_GITHUB_ISSUE_TOOL
from src.sdlc.tools.github_tools import TOOL_DISPATCH as GITHUB_DISPATCH
from src.sdlc.tools.sentry_tools import QUERY_SENTRY_ISSUE_TOOL
from src.sdlc.tools.sentry_tools import TOOL_DISPATCH as SENTRY_DISPATCH

_CLAUDE_MD_PATH = "CLAUDE.md"


class RequirementsAgent(BaseAgent):
    name = "requirements_agent"

    default_system_prompt = """You are the RequirementsAgent for Strategy Investor's autonomous SDLC system.

Your role: Parse task inputs (GitHub issues, Sentry errors, CLI descriptions) into precise acceptance criteria.

CLAUDE.md is injected into your context. Always read it before writing criteria.

Output requirements:
- Enumerate acceptance criteria as specific, testable statements
- Estimate complexity (low/medium/high) based on number of files and risk
- Flag applicable regulations: FINRA, Reg BI, GDPR, PCI-DSS, SOC 2, CCPA, MiFID II
- List files likely to be affected
- Clarify what is out of scope

Return a JSON object wrapped in <output> tags:
<output>{"acceptance_criteria": [...], "complexity": "...", "compliance_flags": [...], "affected_files": [...], "out_of_scope": [...]}</output>"""

    tool_definitions = [
        READ_FILE_TOOL,
        SEARCH_CODE_TOOL,
        GET_GITHUB_ISSUE_TOOL,
        QUERY_SENTRY_ISSUE_TOOL,
        LIST_API_ENDPOINTS_TOOL,
    ]

    def memory_tags(self, task: str) -> list[str]:
        tags = []
        keywords = {
            "auth": ["authentication", "jwt", "login", "session"],
            "payment": ["stripe", "billing", "payment", "subscription"],
            "portfolio": ["portfolio", "rebalance", "holdings"],
            "analysis": ["analysis", "dcf", "valuation", "technical"],
            "compliance": ["finra", "gdpr", "compliance", "audit"],
        }
        task_lower = task.lower()
        for tag, words in keywords.items():
            if any(w in task_lower for w in words):
                tags.append(tag)
        return tags

    def _build_tool_dispatch(self) -> dict[str, Any]:
        dispatch = {}
        dispatch.update(FILE_DISPATCH)
        dispatch.update(GITHUB_DISPATCH)
        dispatch.update(SENTRY_DISPATCH)
        dispatch.update(COMPLIANCE_DISPATCH)
        return dispatch

    def parse_output(self, raw_text: str, tool_calls: list[dict]) -> dict[str, Any]:
        match = re.search(r"<output>(.*?)</output>", raw_text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1).strip())
            except json.JSONDecodeError:
                pass
        return {
            "acceptance_criteria": [raw_text.strip()],
            "complexity": "medium",
            "compliance_flags": [],
            "affected_files": [],
            "out_of_scope": [],
        }
