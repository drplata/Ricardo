"""
Lint Tools

Tools for running ruff linter/formatter and reporting results.
Used by ImplementationAgent to validate code before submitting.

Tools:
    run_ruff_check   — lint with ruff check
    run_ruff_format  — format with ruff format
    check_ruff       — lint + format check (dry-run)
"""

import json
import os
import subprocess
from pathlib import Path

from src.sdlc.exceptions import ToolExecutionError
from src.utils.logger import get_logger

logger = get_logger(__name__)


def _repo() -> Path:
    raw = os.environ.get("SDLC_GIT_REPO_PATH", "")
    if not raw:
        raise ToolExecutionError("lint_tools", "SDLC_GIT_REPO_PATH is not configured.")
    return Path(raw).resolve()


def _run_ruff(args: list[str], timeout: int = 60) -> tuple[int, str, str]:
    """Run ruff with given args. Returns (returncode, stdout, stderr)."""
    try:
        result = subprocess.run(
            ["ruff"] + args,
            cwd=str(_repo()),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
        return result.returncode, result.stdout.strip(), result.stderr.strip()
    except subprocess.TimeoutExpired:
        raise ToolExecutionError("lint_tools", "ruff timed out")
    except FileNotFoundError:
        raise ToolExecutionError("lint_tools", "ruff binary not found. Install: pip install ruff")


# =============================================================================
# TOOL IMPLEMENTATIONS
# =============================================================================


def run_ruff_check(path: str = "src/", fix: bool = False) -> dict:
    """
    Run ruff check on a path or file.

    Args:
        path: File or directory to lint (relative to repo root).
        fix: If True, auto-fix safe violations.

    Returns:
        Dict with keys: passed (bool), violation_count (int), output (str).
    """
    args = ["check", path, "--output-format=json"]
    if fix:
        args.append("--fix")

    returncode, stdout, stderr = _run_ruff(args)
    violations = []
    if stdout:
        try:
            violations = json.loads(stdout)
        except json.JSONDecodeError:
            pass

    passed = returncode == 0
    count = len(violations)
    logger.info("ruff check %s: %d violations, passed=%s", path, count, passed)

    summary_lines = []
    for v in violations[:30]:
        loc = f"{v.get('filename', '')}:{v.get('location', {}).get('row', '?')}"
        code = v.get("code", "?")
        msg = v.get("message", "")
        summary_lines.append(f"  {loc}: [{code}] {msg}")
    if len(violations) > 30:
        summary_lines.append(f"  ... and {len(violations) - 30} more")

    return {
        "passed": passed,
        "violation_count": count,
        "violations": violations[:30],
        "output": "\n".join(summary_lines) if summary_lines else "No violations found.",
        "stderr": stderr,
    }


def run_ruff_format(path: str = "src/", check_only: bool = False) -> dict:
    """
    Run ruff format on a path or file.

    Args:
        path: File or directory to format.
        check_only: If True, dry-run (report without writing).

    Returns:
        Dict with keys: passed (bool), files_changed (int), output (str).
    """
    args = ["format", path]
    if check_only:
        args.append("--check")

    returncode, stdout, stderr = _run_ruff(args)
    passed = returncode == 0

    # Count files mentioned in output
    files_changed = stdout.count("\n") if not passed else 0
    logger.info("ruff format %s: passed=%s", path, passed)

    return {
        "passed": passed,
        "files_changed": files_changed,
        "output": stdout
        or ("Format check passed — no changes needed." if check_only else "Formatted."),
        "stderr": stderr,
    }


def check_ruff(path: str = "src/") -> dict:
    """
    Run both ruff check and ruff format --check.
    Used by ReviewAgent for pre-submission validation.

    Returns:
        Dict with keys: all_passed (bool), lint (dict), format (dict).
    """
    lint_result = run_ruff_check(path, fix=False)
    format_result = run_ruff_format(path, check_only=True)
    all_passed = lint_result["passed"] and format_result["passed"]
    return {
        "all_passed": all_passed,
        "lint": lint_result,
        "format": format_result,
    }


# =============================================================================
# CLAUDE TOOL DEFINITIONS
# =============================================================================

RUN_RUFF_CHECK_TOOL = {
    "name": "run_ruff_check",
    "description": "Run ruff linter on a path. Returns violations and pass/fail.",
    "input_schema": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "default": "src/"},
            "fix": {"type": "boolean", "default": False},
        },
        "required": [],
    },
}

RUN_RUFF_FORMAT_TOOL = {
    "name": "run_ruff_format",
    "description": "Run ruff formatter on a path.",
    "input_schema": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "default": "src/"},
            "check_only": {"type": "boolean", "default": False},
        },
        "required": [],
    },
}

CHECK_RUFF_TOOL = {
    "name": "check_ruff",
    "description": "Run both ruff check and ruff format --check for pre-submission validation.",
    "input_schema": {
        "type": "object",
        "properties": {"path": {"type": "string", "default": "src/"}},
        "required": [],
    },
}


TOOL_DISPATCH: dict[str, callable] = {
    "run_ruff_check": run_ruff_check,
    "run_ruff_format": run_ruff_format,
    "check_ruff": check_ruff,
}
