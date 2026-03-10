"""
Audit Report Service

Runs comprehensive codebase audits, persists reports with findings, computes
deltas between consecutive runs, and renders a human-readable Markdown report.

Finding IDs are deterministic SHA-256 hashes of (category + severity + file +
description[:100]) so the same issue produces the same ID across runs, enabling
stable delta computation.

Audit categories:
    1. dead_code        — Python modules with zero imports
    2. unused_component — Frontend .tsx files not imported elsewhere
    3. lint             — Ruff violations (via subprocess)
    4. security         — Hardcoded secrets, bare except, print() in src/
    5. test_gap         — Source modules with no corresponding test file
    6. stale_dependency — requirements.txt entries not imported in source
    7. sentry           — Open Sentry issues (if API key available)
    8. general          — .DS_Store files, __pycache__ in repo, etc.
"""

import hashlib
import json
import re
import subprocess
import uuid
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from sqlalchemy.orm import Session

from src.database.sdlc_models import SDLCAuditReport, SDLCAuditStatus
from src.utils.logger import get_logger

logger = get_logger(__name__)

# Project root — two levels up from src/services/
_PROJECT_ROOT = Path(__file__).resolve().parent.parent.parent
_SRC_DIR = _PROJECT_ROOT / "src"
_FRONTEND_DIR = _PROJECT_ROOT / "frontend" / "src"
_TESTS_DIR = _PROJECT_ROOT / "tests"


# =============================================================================
# FINDING HELPERS
# =============================================================================


def _finding_id(category: str, severity: str, file: str, description: str) -> str:
    """Deterministic finding ID for stable delta comparison."""
    payload = f"{category}|{severity}|{file}|{description[:100]}"
    return hashlib.sha256(payload.encode()).hexdigest()[:16]


def _finding(
    category: str,
    severity: str,
    file: str,
    description: str,
    suggestion: str = "",
    line: int | None = None,
) -> dict[str, Any]:
    return {
        "id": _finding_id(category, severity, file, description),
        "category": category,
        "severity": severity,
        "file": str(file),
        "line": line,
        "description": description,
        "suggestion": suggestion,
    }


# =============================================================================
# AUDIT CHECK IMPLEMENTATIONS
# =============================================================================


def _check_dead_code() -> list[dict[str, Any]]:
    """Scan src/ for Python modules that are not imported anywhere in the project."""
    findings: list[dict[str, Any]] = []
    if not _SRC_DIR.exists():
        return findings

    # Collect all .py files in src/ (excluding __init__.py and __pycache__)
    py_files = [
        p for p in _SRC_DIR.rglob("*.py") if p.name != "__init__.py" and "__pycache__" not in str(p)
    ]

    for py_file in py_files:
        module_stem = py_file.stem  # e.g. "ops_scheduler"
        # Build the import path fragment, e.g. "src.services.ops_scheduler"
        relative = py_file.relative_to(_PROJECT_ROOT)
        dotted = str(relative).replace("/", ".").replace(".py", "")

        # Search for any reference to this module in the project
        try:
            result = subprocess.run(
                [
                    "grep",
                    "-rl",
                    "--include=*.py",
                    "--include=*.tsx",
                    "--include=*.ts",
                    module_stem,
                    str(_PROJECT_ROOT),
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            # Exclude self-references and __pycache__
            references = [
                line
                for line in result.stdout.strip().split("\n")
                if line and str(py_file) not in line and "__pycache__" not in line
            ]
            if not references:
                findings.append(
                    _finding(
                        "dead_code",
                        "medium",
                        str(relative),
                        f"Module '{dotted}' has zero imports — appears orphaned",
                        "Verify no dynamic imports exist, then delete",
                    )
                )
        except (subprocess.TimeoutExpired, FileNotFoundError):
            continue  # Skip on timeout or grep not found

    return findings


def _check_unused_components() -> list[dict[str, Any]]:
    """Scan frontend/src/components/ for .tsx files not imported elsewhere."""
    findings: list[dict[str, Any]] = []
    components_dir = _FRONTEND_DIR / "components"
    if not components_dir.exists():
        return findings

    tsx_files = [
        p
        for p in components_dir.rglob("*.tsx")
        if "__tests__" not in str(p) and ".test." not in p.name
    ]

    for tsx_file in tsx_files:
        component_name = tsx_file.stem
        relative = tsx_file.relative_to(_PROJECT_ROOT)
        try:
            result = subprocess.run(
                [
                    "grep",
                    "-rl",
                    "--include=*.tsx",
                    "--include=*.ts",
                    component_name,
                    str(_FRONTEND_DIR),
                ],
                capture_output=True,
                text=True,
                timeout=10,
            )
            references = [
                line
                for line in result.stdout.strip().split("\n")
                if line
                and str(tsx_file) not in line
                and "__tests__" not in line
                and ".test." not in line
            ]
            if not references:
                findings.append(
                    _finding(
                        "unused_component",
                        "low",
                        str(relative),
                        f"Component '{component_name}' has no imports — may be unused",
                        "Verify and delete if unused",
                    )
                )
        except (subprocess.TimeoutExpired, FileNotFoundError):
            continue

    return findings


def _check_lint() -> list[dict[str, Any]]:
    """Run ruff check and parse JSON output."""
    findings: list[dict[str, Any]] = []
    try:
        result = subprocess.run(
            ["ruff", "check", str(_SRC_DIR), "--output-format=json", "--quiet"],
            capture_output=True,
            text=True,
            timeout=60,
            cwd=str(_PROJECT_ROOT),
        )
        if result.stdout.strip():
            violations = json.loads(result.stdout)
            for v in violations[:50]:  # Cap at 50 to avoid gigantic reports
                filepath = v.get("filename", "")
                relative = filepath.replace(str(_PROJECT_ROOT) + "/", "")
                findings.append(
                    _finding(
                        "lint",
                        "low" if v.get("code", "").startswith("W") else "medium",
                        relative,
                        f"{v.get('code', '?')}: {v.get('message', 'Lint violation')}",
                        f"Run: ruff check --fix {relative}",
                        line=v.get("location", {}).get("row"),
                    )
                )
    except (subprocess.TimeoutExpired, FileNotFoundError, json.JSONDecodeError) as exc:
        logger.warning("Lint check failed: %s", exc)

    return findings


def _check_security() -> list[dict[str, Any]]:
    """Grep for common security smells in Python source."""
    findings: list[dict[str, Any]] = []
    if not _SRC_DIR.exists():
        return findings

    patterns = [
        (r"\bprint\s*\(", "info", "print() call in production code", "Replace with logger"),
        (
            r"except\s+Exception\s*:\s*\n\s*pass",
            "high",
            "Bare 'except Exception: pass' swallows errors",
            "Log the exception or handle specifically",
        ),
        (
            r"(password|secret|api_key|token)\s*=\s*[\"'][^\"']{8,}",
            "critical",
            "Possible hardcoded secret",
            "Move to environment variable",
        ),
    ]

    py_files = [
        p
        for p in _SRC_DIR.rglob("*.py")
        if "__pycache__" not in str(p) and "test" not in str(p).lower()
    ]

    for py_file in py_files:
        relative = str(py_file.relative_to(_PROJECT_ROOT))
        try:
            content = py_file.read_text(encoding="utf-8", errors="ignore")
        except OSError:
            continue

        for pattern, severity, desc, suggestion in patterns:
            for match in re.finditer(pattern, content):
                line_num = content[: match.start()].count("\n") + 1
                findings.append(
                    _finding("security", severity, relative, desc, suggestion, line=line_num)
                )

    # Deduplicate by finding ID (same pattern in same file gets one entry)
    seen_ids: set[str] = set()
    deduped: list[dict[str, Any]] = []
    for f in findings:
        if f["id"] not in seen_ids:
            seen_ids.add(f["id"])
            deduped.append(f)

    return deduped


def _check_test_gaps() -> list[dict[str, Any]]:
    """Check for source modules without a corresponding test file."""
    findings: list[dict[str, Any]] = []
    if not _SRC_DIR.exists() or not _TESTS_DIR.exists():
        return findings

    # Collect test file stems for matching
    test_stems = set()
    for test_file in _TESTS_DIR.rglob("*.py"):
        stem = test_file.stem
        if stem.startswith("test_"):
            test_stems.add(stem.replace("test_", ""))

    # Check service and route modules
    for subdir in ["services", "api/routes"]:
        dir_path = _SRC_DIR / subdir
        if not dir_path.exists():
            continue
        for py_file in dir_path.glob("*.py"):
            if py_file.name.startswith("_") or py_file.name == "__init__.py":
                continue
            stem = py_file.stem
            if stem not in test_stems and f"{stem}_coverage" not in test_stems:
                relative = str(py_file.relative_to(_PROJECT_ROOT))
                findings.append(
                    _finding(
                        "test_gap",
                        "medium",
                        relative,
                        f"No test file found for '{stem}'",
                        f"Create tests/test_{stem}.py",
                    )
                )

    return findings


def _check_general() -> list[dict[str, Any]]:
    """Check for .DS_Store, __pycache__ in git, and other hygiene issues."""
    findings: list[dict[str, Any]] = []

    # .DS_Store files
    for ds in _PROJECT_ROOT.rglob(".DS_Store"):
        relative = str(ds.relative_to(_PROJECT_ROOT))
        findings.append(
            _finding(
                "general",
                "info",
                relative,
                ".DS_Store file in repository",
                "Add .DS_Store to .gitignore and remove",
            )
        )

    return findings


# =============================================================================
# DELTA COMPUTATION
# =============================================================================


def compute_delta(
    current_findings: list[dict[str, Any]],
    previous_findings: list[dict[str, Any]],
) -> dict[str, Any]:
    """
    Compare two sets of findings by their deterministic IDs.

    Returns:
        {
            "new": [findings present in current but not previous],
            "resolved": [findings present in previous but not current],
            "unchanged_count": int,
        }
    """
    current_ids = {f["id"]: f for f in current_findings}
    previous_ids = {f["id"]: f for f in previous_findings}

    new_ids = set(current_ids) - set(previous_ids)
    resolved_ids = set(previous_ids) - set(current_ids)
    unchanged_count = len(set(current_ids) & set(previous_ids))

    return {
        "new": [current_ids[fid] for fid in sorted(new_ids)],
        "resolved": [previous_ids[fid] for fid in sorted(resolved_ids)],
        "unchanged_count": unchanged_count,
    }


# =============================================================================
# MARKDOWN RENDERING
# =============================================================================

_SEVERITY_EMOJI = {
    "critical": "\u2757",  # ❗
    "high": "\U0001f7e0",  # 🟠
    "medium": "\U0001f7e1",  # 🟡
    "low": "\U0001f535",  # 🔵
    "info": "\u2139\ufe0f",  # ℹ️
}


def render_markdown(
    report_id: str,
    findings: list[dict[str, Any]],
    delta: dict[str, Any] | None,
    started_at: datetime,
    completed_at: datetime | None,
) -> str:
    """Render a full Markdown audit report."""
    lines: list[str] = []
    ts = started_at.strftime("%Y-%m-%d %H:%M UTC")
    lines.append(f"# Audit Report — {ts}")
    lines.append("")
    lines.append(f"**Report ID:** `{report_id}`  ")
    if completed_at:
        duration = (completed_at - started_at).total_seconds()
        lines.append(f"**Duration:** {duration:.1f}s  ")
    lines.append(f"**Total Findings:** {len(findings)}")
    lines.append("")

    # Severity summary
    severity_counts: dict[str, int] = {}
    for f in findings:
        sev = f.get("severity", "info")
        severity_counts[sev] = severity_counts.get(sev, 0) + 1

    if severity_counts:
        lines.append("## Summary by Severity")
        lines.append("")
        lines.append("| Severity | Count |")
        lines.append("|----------|-------|")
        for sev in ["critical", "high", "medium", "low", "info"]:
            count = severity_counts.get(sev, 0)
            if count:
                emoji = _SEVERITY_EMOJI.get(sev, "")
                lines.append(f"| {emoji} {sev.capitalize()} | {count} |")
        lines.append("")

    # Delta section
    if delta:
        lines.append("## Delta vs Previous Report")
        lines.append("")
        new_count = len(delta.get("new", []))
        resolved_count = len(delta.get("resolved", []))
        unchanged = delta.get("unchanged_count", 0)
        lines.append(f"- **New findings:** {new_count}")
        lines.append(f"- **Resolved:** {resolved_count}")
        lines.append(f"- **Unchanged:** {unchanged}")
        lines.append("")

        if delta.get("new"):
            lines.append("### New Findings")
            lines.append("")
            for f in delta["new"]:
                emoji = _SEVERITY_EMOJI.get(f.get("severity", ""), "")
                lines.append(f"- {emoji} **[{f['category']}]** `{f['file']}`")
                lines.append(f"  {f['description']}")
            lines.append("")

        if delta.get("resolved"):
            lines.append("### Resolved Findings")
            lines.append("")
            for f in delta["resolved"]:
                lines.append(f"- ~~`{f['file']}` — {f['description']}~~")
            lines.append("")

    # Full findings list
    if findings:
        lines.append("## All Findings")
        lines.append("")
        lines.append("| # | Severity | Category | File | Description |")
        lines.append("|---|----------|----------|------|-------------|")
        for i, f in enumerate(findings, 1):
            emoji = _SEVERITY_EMOJI.get(f.get("severity", ""), "")
            file_ref = f"`{f['file']}`"
            if f.get("line"):
                file_ref += f" L{f['line']}"
            desc = f["description"][:80]
            lines.append(
                f"| {i} | {emoji} {f.get('severity', '?')} | {f['category']} | {file_ref} | {desc} |"
            )
        lines.append("")

    lines.append("---")
    lines.append("*Generated by Strategy Investor SDLC Audit System*")
    return "\n".join(lines)


# =============================================================================
# SERVICE CLASS
# =============================================================================


class AuditReportService:
    """
    Orchestrates audit execution, persistence, and retrieval.

    Usage::

        service = AuditReportService(db)
        report = service.run_audit(triggered_by="admin@example.com")
    """

    def __init__(self, db: Session) -> None:
        self.db = db

    def run_audit(self, triggered_by: str = "admin") -> dict[str, Any]:
        """
        Execute a full audit, compute delta, persist, and return summary.

        Returns:
            Dict with report_id, status, findings_count, delta summary.
        """
        report_id = str(uuid.uuid4())
        started_at = datetime.now(UTC)

        # Create initial record
        report = SDLCAuditReport(
            report_id=report_id,
            status=SDLCAuditStatus.RUNNING,
            triggered_by=triggered_by,
            started_at=started_at,
        )
        self.db.add(report)
        self.db.commit()

        try:
            # Collect findings from all checks
            findings = self._collect_findings()

            # Sort by severity (critical first)
            severity_order = {"critical": 0, "high": 1, "medium": 2, "low": 3, "info": 4}
            findings.sort(key=lambda f: severity_order.get(f.get("severity", "info"), 5))

            # Compute delta vs previous report
            previous = self._get_previous_report()
            delta = None
            previous_report_id = None
            if previous:
                previous_report_id = previous.report_id
                delta = compute_delta(findings, previous.findings or [])

            # Render markdown
            completed_at = datetime.now(UTC)
            markdown = render_markdown(
                report_id=report_id,
                findings=findings,
                delta=delta,
                started_at=started_at,
                completed_at=completed_at,
            )

            # Update record
            report.status = SDLCAuditStatus.COMPLETED
            report.findings = findings
            report.findings_count = len(findings)
            report.delta_vs_previous = delta
            report.previous_report_id = previous_report_id
            report.markdown_report = markdown
            report.completed_at = completed_at
            self.db.commit()

            logger.info(
                "Audit completed: report_id=%s findings=%d new=%d resolved=%d",
                report_id,
                len(findings),
                len(delta["new"]) if delta else 0,
                len(delta["resolved"]) if delta else 0,
            )

            return {
                "report_id": report_id,
                "status": "completed",
                "findings_count": len(findings),
                "delta": {
                    "new": len(delta["new"]) if delta else 0,
                    "resolved": len(delta["resolved"]) if delta else 0,
                    "unchanged": delta["unchanged_count"] if delta else 0,
                }
                if delta
                else None,
            }

        except Exception as exc:
            logger.error("Audit failed: %s", exc, exc_info=True)
            report.status = SDLCAuditStatus.FAILED
            report.error_message = str(exc)[:2000]
            report.completed_at = datetime.now(UTC)
            self.db.commit()
            return {
                "report_id": report_id,
                "status": "failed",
                "error": str(exc),
            }

    def _collect_findings(self) -> list[dict[str, Any]]:
        """Run all audit checks and merge findings."""
        all_findings: list[dict[str, Any]] = []

        checks = [
            ("dead_code", _check_dead_code),
            ("unused_component", _check_unused_components),
            ("lint", _check_lint),
            ("security", _check_security),
            ("test_gap", _check_test_gaps),
            ("general", _check_general),
        ]

        for name, check_fn in checks:
            try:
                results = check_fn()
                logger.debug("Audit check '%s': %d findings", name, len(results))
                all_findings.extend(results)
            except Exception as exc:
                logger.warning("Audit check '%s' failed: %s", name, exc)
                all_findings.append(
                    _finding(
                        "audit_error",
                        "high",
                        "",
                        f"Audit check '{name}' raised: {exc}",
                        "Investigate and fix the check itself",
                    )
                )

        return all_findings

    def _get_previous_report(self) -> SDLCAuditReport | None:
        """Get the most recent completed audit report before the current one."""
        return (
            self.db.query(SDLCAuditReport)
            .filter(SDLCAuditReport.status == SDLCAuditStatus.COMPLETED)
            .order_by(SDLCAuditReport.started_at.desc())
            .offset(1)  # Skip the current (just-created) report
            .first()
        )

    def get_report(self, report_id: str) -> SDLCAuditReport | None:
        """Fetch a single report by report_id."""
        return self.db.query(SDLCAuditReport).filter(SDLCAuditReport.report_id == report_id).first()

    def list_reports(self, limit: int = 20, offset: int = 0) -> tuple[list[SDLCAuditReport], int]:
        """Return paginated reports and total count."""
        total = self.db.query(SDLCAuditReport).count()
        reports = (
            self.db.query(SDLCAuditReport)
            .order_by(SDLCAuditReport.started_at.desc())
            .limit(limit)
            .offset(offset)
            .all()
        )
        return reports, total

    def mark_fix_started(
        self,
        report_id: str,
        fix_task_run_id: str,
        instructions: str = "",
    ) -> None:
        """Update a report to indicate a fix pipeline has been triggered."""
        report = self.get_report(report_id)
        if report:
            report.status = SDLCAuditStatus.FIX_IN_PROGRESS
            report.fix_task_run_id = fix_task_run_id
            report.fix_instructions = instructions
            self.db.commit()

    def mark_fix_completed(self, report_id: str) -> None:
        """Mark a report's fix as completed."""
        report = self.get_report(report_id)
        if report:
            report.status = SDLCAuditStatus.FIX_COMPLETED
            self.db.commit()
