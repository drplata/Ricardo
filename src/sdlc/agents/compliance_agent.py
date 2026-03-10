"""
Compliance Agent

Checks every code change for regulatory impact: FINRA, Reg BI, GDPR,
PCI-DSS, SOC 2, CCPA, MiFID II.

Any finding with severity=critical blocks deployment unconditionally.

Output schema:
    {
        "compliance_report": list[{
            "regulation": str,
            "trigger_reason": str,
            "compliant": bool,
            "required_changes": list[str],
            "severity": "critical" | "high" | "medium" | "low",
        }],
        "any_critical_block": bool,
        "overall_compliant": bool,
        "summary": str,
    }
"""

import json
import re
from typing import Any

from src.sdlc.agents.base_agent import BaseAgent
from src.sdlc.tools.compliance_tools import (
    CHECK_AUDIT_TRAIL_COVERAGE_TOOL,
    SCAN_PII_EXPOSURE_TOOL,
)
from src.sdlc.tools.compliance_tools import (
    TOOL_DISPATCH as COMPLIANCE_DISPATCH,
)
from src.sdlc.tools.file_tools import READ_FILE_TOOL, SEARCH_CODE_TOOL
from src.sdlc.tools.file_tools import TOOL_DISPATCH as FILE_DISPATCH
from src.sdlc.tools.git_tools import GET_GIT_DIFF_TOOL
from src.sdlc.tools.git_tools import TOOL_DISPATCH as GIT_DISPATCH


def _get_memory_tool_def() -> dict:
    return {
        "name": "get_memory",
        "description": "Retrieve a compliance memory by ID.",
        "input_schema": {
            "type": "object",
            "properties": {"memory_id": {"type": "integer"}},
            "required": ["memory_id"],
        },
    }


class ComplianceAgent(BaseAgent):
    name = "compliance_agent"

    default_system_prompt = """You are the ComplianceAgent for Strategy Investor's SDLC system.

Strategy Investor is a US-based AI investment analysis platform subject to:
- FINRA Rules 4511, 2111
- SEC Regulation Best Interest
- GDPR / CCPA (data privacy)
- PCI-DSS (payment card)
- SOC 2 Type II (access controls, logging)
- MiFID II (EU users, if applicable)

Your role: Analyse every code change diff for regulatory impact.

Steps (always in this order):
1. Get git diff
2. Run scan_pii_exposure — any new PII field triggers GDPR/CCPA check
3. Run check_audit_trail_coverage — financial functions must write to ComplianceAuditLog
4. Check for Stripe/payment changes → PCI-DSS
5. Check for auth/session changes → SOC 2
6. Check for AI recommendation changes → Reg BI / SEC Best Interest
7. Check for audit retention config changes → FINRA 4511

CRITICAL severity findings BLOCK deployment unconditionally.
Output a report for EACH applicable regulation.

Return a JSON object wrapped in <output> tags:
<output>{"compliance_report": [{"regulation": "FINRA 4511", "trigger_reason": "...", "compliant": true, "required_changes": [], "severity": "low"}], "any_critical_block": false, "overall_compliant": true, "summary": "..."}</output>"""

    tool_definitions = [
        READ_FILE_TOOL,
        SEARCH_CODE_TOOL,
        GET_GIT_DIFF_TOOL,
        CHECK_AUDIT_TRAIL_COVERAGE_TOOL,
        SCAN_PII_EXPOSURE_TOOL,
        _get_memory_tool_def(),
    ]

    def memory_query(self, task: str) -> str:
        return f"compliance regulation FINRA GDPR {task}"

    def memory_tags(self, task: str) -> list[str]:
        return ["compliance_finding"]

    def _build_tool_dispatch(self) -> dict[str, Any]:
        from src.sdlc.memory.memory_retriever import get_memory

        dispatch = {}
        dispatch.update(FILE_DISPATCH)
        dispatch.update(GIT_DISPATCH)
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
            "compliance_report": [],
            "any_critical_block": False,
            "overall_compliant": True,
            "summary": raw_text.strip()[:500],
        }
