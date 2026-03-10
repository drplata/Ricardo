"""
Security Agent

Performs OWASP Top-10 checks, secret scanning, auth auditing, and
dependency vulnerability scanning.

Output schema:
    {
        "findings": list[{"category": str, "severity": str, "detail": str, "location": str}],
        "has_critical": bool,
        "has_high": bool,
        "secrets_found": bool,
        "vulnerable_deps": list[str],
        "overall_severity": "clean" | "low" | "medium" | "high" | "critical",
        "summary": str,
    }
"""

import json
import re
from typing import Any

from src.sdlc.agents.base_agent import BaseAgent
from src.sdlc.tools.compliance_tools import RUN_PIP_AUDIT_TOOL, RUN_SECRET_SCAN_TOOL
from src.sdlc.tools.compliance_tools import TOOL_DISPATCH as COMPLIANCE_DISPATCH
from src.sdlc.tools.file_tools import READ_FILE_TOOL, SEARCH_CODE_TOOL
from src.sdlc.tools.file_tools import TOOL_DISPATCH as FILE_DISPATCH
from src.sdlc.tools.git_tools import GET_GIT_DIFF_TOOL
from src.sdlc.tools.git_tools import TOOL_DISPATCH as GIT_DISPATCH

_OWASP_CHECK_TOOL = {
    "name": "check_owasp",
    "description": "Scan code diff for OWASP Top-10 vulnerability patterns.",
    "input_schema": {
        "type": "object",
        "properties": {"diff_text": {"type": "string"}},
        "required": ["diff_text"],
    },
}


def _check_owasp(diff_text: str) -> dict:
    """
    Heuristic OWASP Top-10 scan on a git diff.
    Returns findings list with category, severity, line number, context.
    """
    findings = []
    added_lines = [
        (i + 1, line[1:])
        for i, line in enumerate(diff_text.splitlines())
        if line.startswith("+") and not line.startswith("+++")
    ]

    checks = [
        # A01 Broken Access Control
        (
            re.compile(r"allow_all|skip_auth|bypass|is_admin\s*=\s*True", re.I),
            "A01",
            "high",
            "Possible access control bypass",
        ),
        # A02 Cryptographic Failures
        (re.compile(r"md5|sha1\s*\(|DES|RC4|ECB", re.I), "A02", "high", "Weak cryptography"),
        # A03 Injection
        (
            re.compile(r"f\".*SELECT|f\".*INSERT|f\".*DELETE|execute\(f\"", re.I),
            "A03",
            "critical",
            "SQL injection via f-string",
        ),
        # A05 Security Misconfiguration
        (
            re.compile(r"DEBUG\s*=\s*True|allow_all_origins|cors.*\*", re.I),
            "A05",
            "medium",
            "Security misconfiguration",
        ),
        # A07 Auth failures
        (
            re.compile(r"password\s*==\s*['\"]|token\s*==\s*['\"]", re.I),
            "A07",
            "high",
            "Plaintext credential comparison",
        ),
        # A09 Security Logging
        (re.compile(r"except.*:\s*pass$", re.M), "A09", "medium", "Silent exception — no logging"),
    ]

    for lineno, line in added_lines:
        for pattern, category, severity, desc in checks:
            if pattern.search(line):
                findings.append(
                    {
                        "category": category,
                        "severity": severity,
                        "detail": desc,
                        "location": f"line {lineno}",
                        "context": line.strip()[:100],
                    }
                )

    return {"findings": findings, "count": len(findings)}


class SecurityAgent(BaseAgent):
    name = "security_agent"

    default_system_prompt = """You are the SecurityAgent for Strategy Investor's SDLC system.

Your role: Perform security analysis on all code changes before deployment.

Steps (always in this order):
1. Get git diff of staged/branch changes
2. Run run_secret_scan on the diff — any finding is CRITICAL
3. Run check_owasp on the diff
4. Run run_pip_audit for dependency vulnerabilities
5. Manually inspect: auth on new endpoints, rate limiting, input validation, SQL safety

CRITICAL findings block deployment unconditionally.

Return a JSON object wrapped in <output> tags:
<output>{"findings": [...], "has_critical": false, "has_high": false, "secrets_found": false, "vulnerable_deps": [], "overall_severity": "clean", "summary": "..."}</output>"""

    tool_definitions = [
        READ_FILE_TOOL,
        SEARCH_CODE_TOOL,
        GET_GIT_DIFF_TOOL,
        RUN_PIP_AUDIT_TOOL,
        RUN_SECRET_SCAN_TOOL,
        _OWASP_CHECK_TOOL,
    ]

    def memory_query(self, task: str) -> str:
        return f"security vulnerability OWASP {task}"

    def memory_tags(self, task: str) -> list[str]:
        return ["security_finding"]

    def _build_tool_dispatch(self) -> dict[str, Any]:
        dispatch = {}
        dispatch.update(FILE_DISPATCH)
        dispatch.update(GIT_DISPATCH)
        dispatch.update(COMPLIANCE_DISPATCH)
        dispatch["check_owasp"] = _check_owasp
        return dispatch

    def parse_output(self, raw_text: str, tool_calls: list[dict]) -> dict[str, Any]:
        match = re.search(r"<output>(.*?)</output>", raw_text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1).strip())
            except json.JSONDecodeError:
                pass
        return {
            "findings": [],
            "has_critical": False,
            "has_high": False,
            "secrets_found": False,
            "vulnerable_deps": [],
            "overall_severity": "unknown",
            "summary": raw_text.strip()[:500],
        }
