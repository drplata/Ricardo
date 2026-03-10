"""
Compliance Tools

Tools for regulatory checks used by ComplianceAgent.
These tools inspect code diffs and source files for compliance signals.

Tools:
    check_audit_trail_coverage — find functions that modify financial data
                                  without writing to ComplianceAuditLog
    scan_pii_exposure          — detect new PII-collecting fields in diffs/code
    run_pip_audit              — scan dependencies for known vulnerabilities
    run_secret_scan            — scan for hardcoded secrets/credentials
    list_orm_models            — list all SQLAlchemy model classes (for DesignAgent)
    list_migrations            — list all Alembic migration files
    list_api_endpoints         — list all FastAPI route registrations
"""

import json
import os
import re
import subprocess
from pathlib import Path

from src.sdlc.exceptions import ToolExecutionError
from src.utils.logger import get_logger

logger = get_logger(__name__)

# PII field name patterns per GDPR/CCPA
_PII_PATTERNS = re.compile(
    r"\b(email|phone|mobile|ssn|social_security|dob|date_of_birth|"
    r"birth_date|address|street|postal_code|zip_code|national_id|"
    r"passport|tax_id|ip_address|device_id|biometric)\b",
    re.IGNORECASE,
)

# Secret patterns (simplified Gitleaks-style)
_SECRET_PATTERNS = [
    (re.compile(r"sk-ant-[a-zA-Z0-9\-_]{20,}"), "Anthropic API key"),
    (re.compile(r"sk_live_[a-zA-Z0-9]{24,}"), "Stripe live key"),
    (re.compile(r"ghp_[a-zA-Z0-9]{36,}"), "GitHub personal access token"),
    (re.compile(r"AIza[0-9A-Za-z\-_]{35}"), "Google API key"),
    (re.compile(r"xai-[a-zA-Z0-9]{40,}"), "xAI API key"),
    (re.compile(r"(?i)password\s*=\s*['\"][^'\"]{8,}"), "Hardcoded password"),
    (re.compile(r"(?i)secret_key\s*=\s*['\"][^'\"]{8,}"), "Hardcoded secret key"),
]


def _repo() -> Path:
    raw = os.environ.get("SDLC_GIT_REPO_PATH", "")
    if not raw:
        raise ToolExecutionError("compliance_tools", "SDLC_GIT_REPO_PATH is not configured.")
    return Path(raw).resolve()


# =============================================================================
# TOOL IMPLEMENTATIONS
# =============================================================================


def check_audit_trail_coverage(diff_text: str) -> dict:
    """
    Analyse a git diff for functions that modify user financial data
    without a corresponding ComplianceAuditLog write.

    Financial data functions are identified by heuristic patterns:
    routes/functions that contain 'trade', 'order', 'rebalance',
    'recommendation', 'portfolio', 'strategy', 'payment', 'billing'.

    Returns:
        Dict with: compliant (bool), uncovered_functions (list[str]),
                   detail (str).
    """
    financial_keywords = re.compile(
        r"\b(trade|order|rebalance|recommendation|portfolio|payment|billing|strategy_alignment)\b",
        re.IGNORECASE,
    )
    audit_write = re.compile(r"ComplianceAuditLog|compliance_log|audit_event", re.IGNORECASE)

    # Find + functions in the diff
    added_lines = [
        line[1:]
        for line in diff_text.splitlines()
        if line.startswith("+") and not line.startswith("+++")
    ]
    diff_block = "\n".join(added_lines)

    # Extract function definitions
    func_pattern = re.compile(r"^\s*(?:async\s+)?def\s+(\w+)\s*\(", re.MULTILINE)
    funcs = func_pattern.findall(diff_block)

    uncovered = []
    for func in funcs:
        # Find function body in diff (simple heuristic: lines after def)
        func_re = re.compile(
            rf"(?:async\s+)?def\s+{re.escape(func)}\s*\(.*?(?=\ndef |\Z)", re.DOTALL
        )
        match = func_re.search(diff_block)
        if not match:
            continue
        body = match.group(0)
        if financial_keywords.search(body) and not audit_write.search(body):
            uncovered.append(func)

    compliant = len(uncovered) == 0
    return {
        "compliant": compliant,
        "uncovered_functions": uncovered,
        "detail": (
            "All financial functions write to ComplianceAuditLog."
            if compliant
            else f"Functions missing audit log: {', '.join(uncovered)}"
        ),
    }


def scan_pii_exposure(diff_text: str) -> dict:
    """
    Scan a git diff for new PII-collecting database fields or API fields.

    Returns:
        Dict with: findings (list[dict]), has_new_pii (bool).
    """
    findings = []
    added_lines = [
        (i + 1, line[1:])
        for i, line in enumerate(diff_text.splitlines())
        if line.startswith("+") and not line.startswith("+++")
    ]
    for lineno, line in added_lines:
        match = _PII_PATTERNS.search(line)
        if match:
            findings.append(
                {
                    "line": lineno,
                    "field": match.group(0),
                    "context": line.strip()[:120],
                }
            )

    return {
        "has_new_pii": len(findings) > 0,
        "findings": findings,
        "detail": (
            f"Found {len(findings)} potential new PII field(s). "
            "Verify GDPR/CCPA compliance: data minimisation, purpose limitation, deletion capability."
            if findings
            else "No new PII fields detected."
        ),
    }


def run_pip_audit(path: str = ".") -> dict:
    """
    Run pip-audit to detect vulnerable dependencies.

    Returns:
        Dict with: passed (bool), vulnerability_count (int),
                   vulnerabilities (list[dict]).
    """
    try:
        result = subprocess.run(
            ["pip-audit", "--format=json", "--strict"],
            cwd=str(_repo() / path),
            capture_output=True,
            text=True,
            timeout=120,
        )
    except FileNotFoundError:
        raise ToolExecutionError(
            "run_pip_audit", "pip-audit not found. Install: pip install pip-audit"
        )
    except subprocess.TimeoutExpired:
        raise ToolExecutionError("run_pip_audit", "pip-audit timed out after 120s")

    vulns = []
    if result.stdout:
        try:
            data = json.loads(result.stdout)
            for dep in data.get("dependencies", []):
                for vuln in dep.get("vulns", []):
                    vulns.append(
                        {
                            "package": dep["name"],
                            "version": dep["version"],
                            "id": vuln["id"],
                            "description": vuln.get("description", "")[:200],
                            "fix_versions": vuln.get("fix_versions", []),
                        }
                    )
        except json.JSONDecodeError:
            pass

    passed = len(vulns) == 0
    logger.info("run_pip_audit: %d vulnerabilities found", len(vulns))
    return {
        "passed": passed,
        "vulnerability_count": len(vulns),
        "vulnerabilities": vulns[:20],
        "stderr": result.stderr.strip()[:500],
    }


def run_secret_scan(diff_text: str = "", paths: list[str] | None = None) -> dict:
    """
    Scan a diff or list of files for hardcoded secrets/credentials.

    Args:
        diff_text: Git diff output to scan (takes priority over paths).
        paths: List of file paths (relative to repo root) to scan if no diff.

    Returns:
        Dict with: passed (bool), findings (list[dict]).
    """
    findings = []

    if diff_text:
        lines_to_scan = [
            (i + 1, line[1:])
            for i, line in enumerate(diff_text.splitlines())
            if line.startswith("+") and not line.startswith("+++")
        ]
        source = "diff"
    else:
        lines_to_scan = []
        for rel_path in paths or []:
            full_path = _repo() / rel_path
            if full_path.exists() and full_path.is_file():
                for lineno, line in enumerate(
                    full_path.read_text(encoding="utf-8", errors="replace").splitlines(), start=1
                ):
                    lines_to_scan.append((lineno, line))
        source = "files"

    for lineno, line in lines_to_scan:
        for pattern, label in _SECRET_PATTERNS:
            if pattern.search(line):
                findings.append(
                    {
                        "line": lineno,
                        "label": label,
                        "context": line.strip()[:80] + "...",  # Never log full secret
                    }
                )

    passed = len(findings) == 0
    logger.info("run_secret_scan (%s): %d findings", source, len(findings))
    return {
        "passed": passed,
        "finding_count": len(findings),
        "findings": findings,
        "detail": (
            "No hardcoded secrets detected."
            if passed
            else f"{len(findings)} potential secret(s) found. Remove immediately."
        ),
    }


def list_orm_models() -> str:
    """
    List all SQLAlchemy model class names from the database package.
    Used by DesignAgent to understand the existing schema.
    """
    db_dir = _repo() / "src" / "database"
    results = []
    for py_file in sorted(db_dir.glob("*.py")):
        try:
            content = py_file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        classes = re.findall(r"^class\s+(\w+)\s*\(", content, re.MULTILINE)
        if classes:
            results.append(f"{py_file.name}: {', '.join(classes)}")
    return "\n".join(results) if results else "No ORM models found."


def list_migrations() -> str:
    """
    List all Alembic migration files sorted by creation order.
    Used by DesignAgent to determine the next migration number.
    """
    migrations_dir = _repo() / "migrations" / "versions"
    if not migrations_dir.exists():
        return "migrations/versions/ directory not found."
    files = sorted(migrations_dir.glob("*.py"), key=lambda p: p.name)
    return "\n".join(f.name for f in files) if files else "No migrations found."


def list_api_endpoints(filter_prefix: str = "") -> str:
    """
    Find all FastAPI route registrations in the routes package.
    Used by DocumentationAgent.
    """
    routes_dir = _repo() / "src" / "api" / "routes"
    endpoint_pattern = re.compile(
        r'@router\.(get|post|put|delete|patch)\s*\(\s*["\']([^"\']+)["\']', re.MULTILINE
    )
    results = []
    for py_file in sorted(routes_dir.glob("*.py")):
        try:
            content = py_file.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for method, path in endpoint_pattern.findall(content):
            if not filter_prefix or path.startswith(filter_prefix):
                results.append(f"{method.upper():6s}  {path}  ({py_file.name})")
    return "\n".join(results) if results else "No endpoints found."


# =============================================================================
# CLAUDE TOOL DEFINITIONS
# =============================================================================

CHECK_AUDIT_TRAIL_COVERAGE_TOOL = {
    "name": "check_audit_trail_coverage",
    "description": ("Check if functions modifying financial data write to ComplianceAuditLog."),
    "input_schema": {
        "type": "object",
        "properties": {"diff_text": {"type": "string"}},
        "required": ["diff_text"],
    },
}

SCAN_PII_EXPOSURE_TOOL = {
    "name": "scan_pii_exposure",
    "description": "Detect new PII-collecting fields in a git diff.",
    "input_schema": {
        "type": "object",
        "properties": {"diff_text": {"type": "string"}},
        "required": ["diff_text"],
    },
}

RUN_PIP_AUDIT_TOOL = {
    "name": "run_pip_audit",
    "description": "Scan Python dependencies for known vulnerabilities.",
    "input_schema": {
        "type": "object",
        "properties": {"path": {"type": "string", "default": "."}},
        "required": [],
    },
}

RUN_SECRET_SCAN_TOOL = {
    "name": "run_secret_scan",
    "description": "Scan a diff or files for hardcoded secrets.",
    "input_schema": {
        "type": "object",
        "properties": {
            "diff_text": {"type": "string", "default": ""},
            "paths": {"type": "array", "items": {"type": "string"}},
        },
        "required": [],
    },
}

LIST_ORM_MODELS_TOOL = {
    "name": "list_orm_models",
    "description": "List all SQLAlchemy model classes in the database package.",
    "input_schema": {"type": "object", "properties": {}, "required": []},
}

LIST_MIGRATIONS_TOOL = {
    "name": "list_migrations",
    "description": "List all Alembic migration files.",
    "input_schema": {"type": "object", "properties": {}, "required": []},
}

LIST_API_ENDPOINTS_TOOL = {
    "name": "list_api_endpoints",
    "description": "List all FastAPI route registrations.",
    "input_schema": {
        "type": "object",
        "properties": {"filter_prefix": {"type": "string", "default": ""}},
        "required": [],
    },
}


TOOL_DISPATCH: dict[str, callable] = {
    "check_audit_trail_coverage": check_audit_trail_coverage,
    "scan_pii_exposure": scan_pii_exposure,
    "run_pip_audit": run_pip_audit,
    "run_secret_scan": run_secret_scan,
    "list_orm_models": list_orm_models,
    "list_migrations": list_migrations,
    "list_api_endpoints": list_api_endpoints,
}
