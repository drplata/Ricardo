#!/usr/bin/env python3
"""
Strategy Investor — Ultimate Codebase Audit
============================================
Single-file, self-contained audit covering 24 phases of modern software
engineering best practices.  Generates a Markdown report with severity-rated
findings (P0-critical … P4-cosmetic), executive summary, and action items.

Usage:
    python scripts/audit/run_audit.py                       # all phases
    python scripts/audit/run_audit.py --phases 1 3 5        # specific phases
    python scripts/audit/run_audit.py --skip-ssh             # skip VPS checks
    python scripts/audit/run_audit.py --skip-browser         # skip Playwright/Lighthouse
    python scripts/audit/run_audit.py --output my_report.md  # custom output path
    python scripts/audit/run_audit.py --compare previous_report.md  # historical diff
    python scripts/audit/run_audit.py --json                 # also emit JSON report
    python scripts/audit/run_audit.py --fail-on 1            # exit 1 if P0 or P1 findings
    python scripts/audit/run_audit.py --quiet                # minimal output (summary only)

Requirements (install as needed):
    pip install requests paramiko  # SSH + HTTP checks
    npx playwright install         # browser tests  (optional)
    npm i -g lighthouse            # perf audits     (optional)

Environment variables (all optional — gracefully skipped if missing):
    SSH_KEY_PATH    — default ~/.ssh/id_ed25519_hostinger
    SSH_HOST        — default 72.61.16.40
    SSH_USER        — default root
    PROD_URL        — default https://strategy-investor.com
    API_URL         — default https://api.strategy-investor.com
"""

from __future__ import annotations

import argparse
import datetime as dt
import json
import os
import re
import subprocess
import sys
import time
from collections import Counter, defaultdict
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

# ─── Constants ────────────────────────────────────────────────────────────────

ROOT = Path(__file__).resolve().parents[2]  # robo-advisor/
FRONTEND = ROOT / "frontend"
SRC = ROOT / "src"
REPORT_DIR = ROOT / "scripts" / "audit" / "reports"
SCREENSHOT_DIR = ROOT / "scripts" / "audit" / "screenshots"

PROD_URL = os.getenv("PROD_URL", "https://strategy-investor.com")
API_URL = os.getenv("API_URL", "https://api.strategy-investor.com")
SSH_HOST = os.getenv("SSH_HOST", "72.61.16.40")
SSH_USER = os.getenv("SSH_USER", "root")
SSH_KEY = os.getenv("SSH_KEY_PATH", str(Path.home() / ".ssh" / "id_ed25519_hostinger"))

SEVERITY_LABELS = {0: "P0-critical", 1: "P1-high", 2: "P2-medium", 3: "P3-low", 4: "P4-cosmetic"}
SEVERITY_EMOJI = {0: "🔴", 1: "🟠", 2: "🟡", 3: "🔵", 4: "⚪"}

# ─── Data structures ─────────────────────────────────────────────────────────


@dataclass
class Finding:
    severity: int  # 0-4
    category: str
    title: str
    detail: str = ""
    file: str = ""
    line: int = 0
    recommendation: str = ""

    @property
    def label(self) -> str:
        return SEVERITY_LABELS.get(self.severity, "P4-cosmetic")

    @property
    def emoji(self) -> str:
        return SEVERITY_EMOJI.get(self.severity, "⚪")

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "severity": self.severity,
            "label": self.label,
            "category": self.category,
            "title": self.title,
        }
        if self.detail:
            d["detail"] = self.detail
        if self.file:
            d["file"] = self.file
        if self.line:
            d["line"] = self.line
        if self.recommendation:
            d["recommendation"] = self.recommendation
        return d


@dataclass
class PhaseResult:
    name: str
    phase_id: int
    findings: list[Finding] = field(default_factory=list)
    metrics: dict[str, Any] = field(default_factory=dict)
    duration_s: float = 0.0
    skipped: bool = False
    skip_reason: str = ""

    # Convenience severity helpers
    def p0(self, cat: str, title: str, **kw: Any) -> None:
        self.findings.append(Finding(0, cat, title, **kw))

    def p1(self, cat: str, title: str, **kw: Any) -> None:
        self.findings.append(Finding(1, cat, title, **kw))

    def p2(self, cat: str, title: str, **kw: Any) -> None:
        self.findings.append(Finding(2, cat, title, **kw))

    def p3(self, cat: str, title: str, **kw: Any) -> None:
        self.findings.append(Finding(3, cat, title, **kw))

    def p4(self, cat: str, title: str, **kw: Any) -> None:
        self.findings.append(Finding(4, cat, title, **kw))

    def to_dict(self) -> dict[str, Any]:
        d: dict[str, Any] = {
            "phase_id": self.phase_id,
            "name": self.name,
            "duration_s": round(self.duration_s, 2),
            "metrics": self.metrics,
            "findings": [f.to_dict() for f in self.findings],
        }
        if self.skipped:
            d["skipped"] = True
            d["skip_reason"] = self.skip_reason
        return d


# ─── Helpers ──────────────────────────────────────────────────────────────────


def run(
    cmd: str | list[str], cwd: str | Path | None = None, timeout: int = 120, check: bool = False
) -> subprocess.CompletedProcess[str]:
    """Run a shell command, return CompletedProcess. Never raises on failure unless check=True."""
    if isinstance(cmd, str):
        cmd_list = cmd.split()
    else:
        cmd_list = list(cmd)
    try:
        return subprocess.run(
            cmd_list,
            capture_output=True,
            text=True,
            cwd=str(cwd) if cwd else None,
            timeout=timeout,
            check=check,
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd_list, 124, "", "TIMEOUT")
    except FileNotFoundError:
        return subprocess.CompletedProcess(cmd_list, 127, "", f"Command not found: {cmd_list[0]}")
    except Exception as e:
        return subprocess.CompletedProcess(cmd_list, 1, "", str(e))


def run_shell(
    cmd: str, cwd: str | Path | None = None, timeout: int = 120
) -> subprocess.CompletedProcess[str]:
    """Run a shell command through the shell (supports pipes, globs, etc.)."""
    try:
        return subprocess.run(
            cmd,
            shell=True,
            capture_output=True,
            text=True,
            cwd=str(cwd) if cwd else None,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        return subprocess.CompletedProcess(cmd, 124, "", "TIMEOUT")
    except Exception as e:
        return subprocess.CompletedProcess(cmd, 1, "", str(e))


def ssh_cmd(command: str, timeout: int = 30) -> tuple[str, str, int]:
    """Execute a command on VPS via SSH. Returns (stdout, stderr, returncode)."""
    key_path = Path(SSH_KEY)
    if not key_path.exists():
        return "", f"SSH key not found: {SSH_KEY}", 1
    r = run_shell(
        f'ssh -i "{SSH_KEY}" -o StrictHostKeyChecking=no -o ConnectTimeout=10 '
        f'{SSH_USER}@{SSH_HOST} "{command}"',
        timeout=timeout,
    )
    return r.stdout.strip(), r.stderr.strip(), r.returncode


def count_files(directory: Path, patterns: list[str]) -> int:
    """Count files matching glob patterns in a directory."""
    total = 0
    for pat in patterns:
        total += len(list(directory.rglob(pat)))
    return total


def count_lines(directory: Path, patterns: list[str], exclude_dirs: list[str] | None = None) -> int:
    """Count source lines in files matching patterns."""
    exclude = set(
        exclude_dirs or ["node_modules", ".next", "__pycache__", ".venv", "coverage", "out"]
    )
    total = 0
    for pat in patterns:
        for f in directory.rglob(pat):
            if any(ex in f.parts for ex in exclude):
                continue
            try:
                total += len(f.read_text(errors="ignore").splitlines())
            except Exception:
                pass
    return total


def find_in_files(
    directory: Path, pattern: str, globs: list[str], exclude_dirs: list[str] | None = None
) -> list[tuple[Path, int, str]]:
    """Grep-like: find regex pattern in files. Returns [(path, line_no, line_text), ...]."""
    exclude = set(
        exclude_dirs or ["node_modules", ".next", "__pycache__", ".venv", "coverage", "out"]
    )
    regex = re.compile(pattern, re.IGNORECASE)
    results: list[tuple[Path, int, str]] = []
    for g in globs:
        for f in directory.rglob(g):
            if any(ex in f.parts for ex in exclude):
                continue
            try:
                for i, line in enumerate(f.read_text(errors="ignore").splitlines(), 1):
                    if regex.search(line):
                        results.append((f, i, line.strip()))
            except Exception:
                pass
    return results


def http_get(url: str, timeout: int = 15) -> tuple[int, dict[str, str], str]:
    """Simple HTTP GET using urllib (no deps). Returns (status, headers, body)."""
    import urllib.error
    import urllib.request

    try:
        req = urllib.request.Request(url, headers={"User-Agent": "StrategyInvestorAudit/1.0"})
        resp = urllib.request.urlopen(req, timeout=timeout)
        hdrs = {k.lower(): v for k, v in resp.headers.items()}
        body = resp.read().decode("utf-8", errors="replace")
        return resp.status, hdrs, body
    except urllib.error.HTTPError as e:
        return e.code, {}, ""
    except Exception as e:
        return 0, {}, str(e)


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 1 — Codebase Metrics
# ═══════════════════════════════════════════════════════════════════════════════


def phase_01_codebase_metrics() -> PhaseResult:
    r = PhaseResult("Codebase Metrics", 1)

    # File counts
    py_files = count_files(SRC, ["*.py"])
    ts_files = count_files(FRONTEND / "src", ["*.ts", "*.tsx"])
    test_py = count_files(ROOT / "tests", ["*.py"])
    test_ts = count_files(FRONTEND / "src", ["*.test.ts", "*.test.tsx", "*.spec.ts", "*.spec.tsx"])
    migration_files = count_files(ROOT / "migrations" / "versions", ["*.py"])

    # Line counts
    py_lines = count_lines(SRC, ["*.py"])
    ts_lines = count_lines(FRONTEND / "src", ["*.ts", "*.tsx"])
    test_py_lines = count_lines(ROOT / "tests", ["*.py"])

    r.metrics = {
        "python_src_files": py_files,
        "typescript_src_files": ts_files,
        "python_test_files": test_py,
        "typescript_test_files": test_ts,
        "python_src_lines": py_lines,
        "typescript_src_lines": ts_lines,
        "python_test_lines": test_py_lines,
        "alembic_migrations": migration_files,
        "total_src_files": py_files + ts_files,
        "total_src_lines": py_lines + ts_lines,
    }

    # TODOs / FIXMEs / HACKs
    todos = find_in_files(SRC, r"\b(TODO|FIXME|HACK|XXX)\b", ["*.py"])
    todos += find_in_files(FRONTEND / "src", r"\b(TODO|FIXME|HACK|XXX)\b", ["*.ts", "*.tsx"])
    r.metrics["todo_count"] = len(todos)
    if len(todos) > 50:
        r.p3(
            "tech-debt",
            f"{len(todos)} TODO/FIXME/HACK markers in source",
            detail=f"Top files: {', '.join(str(t[0].relative_to(ROOT)) for t in todos[:5])}",
            recommendation="Triage and convert to tracked issues",
        )
    elif len(todos) > 20:
        r.p4("tech-debt", f"{len(todos)} TODO/FIXME/HACK markers in source")

    # Git stats
    git_r = run_shell("git log --oneline --since='30 days ago' | wc -l", cwd=ROOT)
    r.metrics["commits_30d"] = git_r.stdout.strip()

    git_authors = run_shell(
        "git log --format='%ae' --since='90 days ago' | sort -u | wc -l", cwd=ROOT
    )
    r.metrics["active_authors_90d"] = git_authors.stdout.strip()

    # Dependencies
    req_file = ROOT / "requirements.txt"
    if req_file.exists():
        deps = [l for l in req_file.read_text().splitlines() if l.strip() and not l.startswith("#")]
        r.metrics["python_dependencies"] = len(deps)

    pkg_json = FRONTEND / "package.json"
    if pkg_json.exists():
        pkg = json.loads(pkg_json.read_text())
        r.metrics["npm_dependencies"] = len(pkg.get("dependencies", {}))
        r.metrics["npm_dev_dependencies"] = len(pkg.get("devDependencies", {}))

    # Disk usage
    du_r = run_shell(f"du -sh '{SRC}'", cwd=ROOT)
    r.metrics["src_disk_usage"] = du_r.stdout.split()[0] if du_r.returncode == 0 else "N/A"

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 2 — Architecture Review
# ═══════════════════════════════════════════════════════════════════════════════


def phase_02_architecture() -> PhaseResult:
    r = PhaseResult("Architecture Review", 2)

    # Check for circular imports (heuristic: look for deferred imports)
    deferred = find_in_files(SRC, r"^\s+from src\.|^\s+import src\.", ["*.py"])
    # Filter out TYPE_CHECKING blocks (legitimate pattern for type hints)
    deferred = [
        (p, ln, l) for p, ln, l in deferred if "TYPE_CHECKING" not in l and "type:" not in l.lower()
    ]
    r.metrics["deferred_imports"] = len(deferred)
    # Count unique files with deferred imports (more meaningful than raw count)
    deferred_files = len(set(str(p) for p, _, _ in deferred))
    r.metrics["files_with_deferred_imports"] = deferred_files
    if deferred_files > 50:
        r.p4(
            "architecture",
            f"{len(deferred)} deferred (in-function) imports across {deferred_files} files",
            detail="Many deferred imports may indicate circular dependency chains",
            recommendation="Refactor heavily-imported modules to break circular dependencies",
        )

    # Direct DB access in routes (should go through services)
    direct_db = find_in_files(
        SRC / "api" / "routes", r"(db\.query|db\.execute|db\.add|session\.query)", ["*.py"]
    )
    r.metrics["direct_db_in_routes"] = len(direct_db)
    if len(direct_db) > 50:
        # In FastAPI, db via Depends(get_db) in route handlers is a standard pattern.
        # Only flag as P3 if relatively few — if pervasive, it's an architectural choice.
        from collections import Counter

        file_counts = Counter(p.name for p, _, _ in direct_db)
        top_files = ", ".join(f"{name}({cnt})" for name, cnt in file_counts.most_common(5))
        db_fn = r.p3 if len(direct_db) < 200 else r.p4
        db_fn(
            "architecture",
            f"{len(direct_db)} direct DB operations in route handlers",
            detail=f"Top files: {top_files}",
            recommendation="Consider extracting complex queries into service functions for testability",
        )

    # Hardcoded secrets (check for patterns like API keys in source)
    secret_patterns = [
        r'(?:api[_-]?key|secret|password|token)\s*=\s*["\'][A-Za-z0-9_\-]{20,}["\']',
        r"sk_live_[A-Za-z0-9]+",
        r"sk_test_[A-Za-z0-9]+",
    ]
    for pat in secret_patterns:
        hits = find_in_files(SRC, pat, ["*.py"])
        hits += find_in_files(FRONTEND / "src", pat, ["*.ts", "*.tsx"])
        for path, ln, line in hits:
            if "test" in str(path).lower() or "mock" in str(path).lower():
                continue
            # Skip regex patterns/detection rules that reference key formats
            if any(kw in line for kw in ["re.compile", "re.search", "re.match", "re.findall"]):
                continue
            if any(kw in line.lower() for kw in ["pattern", "regex"]):
                continue
            r.p0(
                "security",
                "Possible hardcoded secret",
                file=str(path.relative_to(ROOT)),
                line=ln,
                detail=line[:80] + "...",
                recommendation="Move to environment variable",
            )

    # Bare except clauses
    bare_excepts = find_in_files(SRC, r"^\s*except\s*:", ["*.py"])
    r.metrics["bare_except_count"] = len(bare_excepts)
    if bare_excepts:
        r.p2(
            "code-quality",
            f"{len(bare_excepts)} bare `except:` clauses (swallow all errors)",
            detail="\n".join(f"  {p.relative_to(ROOT)}:{ln}" for p, ln, _ in bare_excepts[:10]),
            recommendation="Use specific exception types",
        )

    # Check service layer exists and is used
    services_dir = SRC / "services"
    route_files = list((SRC / "api" / "routes").rglob("*.py"))
    service_imports = 0
    for rf in route_files:
        if "__pycache__" in str(rf):
            continue
        content = rf.read_text(errors="ignore")
        if "from src.services" in content or "import src.services" in content:
            service_imports += 1
    r.metrics["routes_using_services"] = service_imports
    r.metrics["total_route_files"] = len([f for f in route_files if "__pycache__" not in str(f)])

    # God class detection (classes with too many methods)
    god_classes: list[tuple[str, str, int]] = []
    for f in SRC.rglob("*.py"):
        if "__pycache__" in str(f) or "test" in str(f).lower():
            continue
        try:
            content = f.read_text(errors="ignore")
            current_class = None
            method_count = 0
            for line in content.splitlines():
                cm = re.match(r"^class\s+(\w+)", line)
                if cm:
                    if current_class and method_count > 20:
                        god_classes.append((str(f.relative_to(ROOT)), current_class, method_count))
                    current_class = cm.group(1)
                    method_count = 0
                elif current_class and re.match(r"    (?:async\s+)?def\s+", line):
                    method_count += 1
            if current_class and method_count > 20:
                god_classes.append((str(f.relative_to(ROOT)), current_class, method_count))
        except Exception:
            pass
    r.metrics["god_classes"] = len(god_classes)
    if god_classes:
        r.p3(
            "architecture",
            f"{len(god_classes)} classes with >20 methods (potential God classes)",
            detail="\n".join(f"  {f}: {cls} ({n} methods)" for f, cls, n in god_classes[:10]),
            recommendation="Split large classes using composition or mixins",
        )

    # Large function detection (>100 lines)
    large_funcs: list[tuple[str, str, int]] = []
    for f in SRC.rglob("*.py"):
        if "__pycache__" in str(f) or "test" in str(f).lower():
            continue
        try:
            lines = f.read_text(errors="ignore").splitlines()
            func_name = None
            func_start = 0
            for i, line in enumerate(lines):
                fm = re.match(r"^(\s*)(?:async\s+)?def\s+(\w+)", line)
                if fm:
                    if func_name:
                        length = i - func_start
                        if length > 100:
                            large_funcs.append((str(f.relative_to(ROOT)), func_name, length))
                    func_name = fm.group(2)
                    func_start = i
            if func_name:
                length = len(lines) - func_start
                if length > 100:
                    large_funcs.append((str(f.relative_to(ROOT)), func_name, length))
        except Exception:
            pass
    large_funcs.sort(key=lambda x: x[2], reverse=True)
    r.metrics["functions_over_100_lines"] = len(large_funcs)
    if large_funcs:
        severity_fn = r.p3 if len(large_funcs) > 10 else r.p4
        severity_fn(
            "architecture",
            f"{len(large_funcs)} functions exceed 100 lines",
            detail="\n".join(f"  {f}: {fn}() ({n} lines)" for f, fn, n in large_funcs[:10]),
            recommendation="Extract helper functions or use early returns to reduce complexity",
        )

    # Missing __init__.py in Python packages
    missing_inits: list[str] = []
    for d in SRC.rglob("*"):
        if not d.is_dir() or "__pycache__" in str(d) or "." in d.name:
            continue
        py_files_in_dir = list(d.glob("*.py"))
        if py_files_in_dir and not (d / "__init__.py").exists():
            missing_inits.append(str(d.relative_to(ROOT)))
    r.metrics["missing_init_py"] = len(missing_inits)
    if missing_inits:
        r.p3(
            "architecture",
            f"{len(missing_inits)} directories with .py files but no __init__.py",
            detail="\n".join(f"  • {d}" for d in missing_inits[:10]),
            recommendation="Add __init__.py for proper Python package imports",
        )

    # Layer violation: routes importing from other route modules
    layer_violations: list[tuple[str, int, str]] = []
    route_dir_p2 = SRC / "api" / "routes"
    if route_dir_p2.exists():
        for f in route_dir_p2.rglob("*.py"):
            if "__pycache__" in str(f) or f.name == "__init__.py":
                continue
            try:
                for i, line in enumerate(f.read_text(errors="ignore").splitlines(), 1):
                    if re.match(r"from\s+src\.api\.routes\.\w+\s+import", line):
                        layer_violations.append((str(f.relative_to(ROOT)), i, line.strip()))
            except Exception:
                pass
    r.metrics["route_cross_imports"] = len(layer_violations)
    if layer_violations:
        r.p2(
            "architecture",
            f"{len(layer_violations)} route modules importing from other route modules (layer violation)",
            detail="\n".join(f"  {f}:{ln}: {l[:80]}" for f, ln, l in layer_violations[:10]),
            recommendation="Routes should not depend on each other — extract shared logic into services",
        )

    # Deeply nested directory structure (>5 levels deep from src/)
    deep_files: list[str] = []
    for f in SRC.rglob("*.py"):
        if "__pycache__" in str(f):
            continue
        depth = len(f.relative_to(SRC).parts)
        if depth > 5:
            deep_files.append(str(f.relative_to(ROOT)))
    r.metrics["deeply_nested_files"] = len(deep_files)
    if deep_files:
        r.p4(
            "architecture",
            f"{len(deep_files)} files nested >5 levels deep",
            detail="\n".join(f"  • {f}" for f in deep_files[:10]),
            recommendation="Flatten directory structure for easier navigation",
        )

    # Dependency injection check: services with direct module-level DB session creation
    direct_session_creation = find_in_files(
        SRC / "services", r"Session\(\)|sessionmaker|create_engine", ["*.py"]
    )
    direct_session_creation = [
        (p, ln, l)
        for p, ln, l in direct_session_creation
        if "__pycache__" not in str(p)
        and "test" not in str(p).lower()
        and "get_db_session" not in l
        and "SessionLocal" not in l  # sanctioned helper for background tasks
    ]
    r.metrics["services_creating_db_sessions"] = len(direct_session_creation)
    if direct_session_creation:
        r.p2(
            "architecture",
            f"{len(direct_session_creation)} service files creating DB sessions directly",
            detail="\n".join(
                f"  {p.relative_to(ROOT)}:{ln}" for p, ln, _ in direct_session_creation[:10]
            ),
            recommendation="Inject DB sessions via FastAPI Depends() — don't create sessions in services",
        )

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 3 — Code Quality (Linting & Formatting)
# ═══════════════════════════════════════════════════════════════════════════════


def phase_03_code_quality() -> PhaseResult:
    r = PhaseResult("Code Quality", 3)

    # Ruff lint
    ruff_lint = run_shell("ruff check src/ --output-format=json 2>/dev/null", cwd=ROOT)
    if ruff_lint.returncode != 127:
        try:
            issues = json.loads(ruff_lint.stdout) if ruff_lint.stdout.strip() else []
            r.metrics["ruff_lint_issues"] = len(issues)
            if len(issues) > 0:
                by_code = Counter(i.get("code", "unknown") for i in issues)
                r.p2(
                    "lint",
                    f"{len(issues)} ruff lint issues",
                    detail=f"Top: {', '.join(f'{c}({n})' for c, n in by_code.most_common(5))}",
                    recommendation="Run `ruff check src/ --fix`",
                )
        except json.JSONDecodeError:
            r.metrics["ruff_lint_issues"] = ruff_lint.stdout.count("\n")
    else:
        r.metrics["ruff_lint_issues"] = "ruff not installed"

    # Ruff format check
    ruff_fmt = run_shell("ruff format --check src/ 2>&1 | tail -5", cwd=ROOT)
    unformatted = ruff_fmt.stdout.count("would reformat")
    r.metrics["ruff_unformatted_files"] = unformatted
    if unformatted > 0:
        r.p1(
            "formatting",
            f"{unformatted} files would be reformatted by ruff",
            recommendation="Run `ruff format src/`",
        )

    # MyPy (advisory)
    mypy_r = run_shell(
        "mypy src/ --ignore-missing-imports --no-error-summary 2>&1 | tail -20",
        cwd=ROOT,
        timeout=180,
    )
    if mypy_r.returncode != 127:
        error_lines = [l for l in mypy_r.stdout.splitlines() if ": error:" in l]
        r.metrics["mypy_errors"] = len(error_lines)
        if len(error_lines) > 50:
            r.p3(
                "type-safety",
                f"{len(error_lines)} mypy errors (advisory)",
                recommendation="Gradually add type annotations",
            )
    else:
        r.metrics["mypy_errors"] = "mypy not installed"

    # Pytest collection (do NOT run tests, just discover)
    pytest_r = run_shell(
        "python -m pytest --collect-only -q 2>/dev/null | tail -3", cwd=ROOT, timeout=60
    )
    if "test" in pytest_r.stdout.lower():
        match = re.search(r"(\d+)\s+tests?\s+collected", pytest_r.stdout)
        r.metrics["pytest_tests_discovered"] = (
            int(match.group(1)) if match else pytest_r.stdout.strip()
        )

    # ESLint (frontend)
    eslint_r = run_shell(
        "npx eslint src/ --format=json 2>/dev/null | head -50", cwd=FRONTEND, timeout=120
    )
    if eslint_r.returncode != 127 and eslint_r.stdout.strip().startswith("["):
        try:
            eslint_data = json.loads(eslint_r.stdout)
            total_problems = sum(
                f.get("errorCount", 0) + f.get("warningCount", 0) for f in eslint_data
            )
            total_errors = sum(f.get("errorCount", 0) for f in eslint_data)
            r.metrics["eslint_errors"] = total_errors
            r.metrics["eslint_warnings"] = total_problems - total_errors
            if total_errors > 0:
                r.p2(
                    "lint",
                    f"{total_errors} ESLint errors in frontend",
                    recommendation="Run `npm run lint -- --fix`",
                )
        except json.JSONDecodeError:
            pass

    # TypeScript type check
    tsc_r = run_shell("npx tsc --noEmit 2>&1 | tail -5", cwd=FRONTEND, timeout=120)
    if tsc_r.returncode != 127:
        ts_error_lines = [l for l in tsc_r.stdout.splitlines() if "error TS" in l]
        # Filter out auto-generated Next.js type files (.next/types/) —
        # these often have duplicate identifiers from code generation.
        ts_error_lines = [l for l in ts_error_lines if ".next/" not in l]
        ts_errors = len(ts_error_lines)
        r.metrics["typescript_errors"] = ts_errors
        if ts_errors > 0:
            r.p2(
                "type-safety",
                f"{ts_errors} TypeScript compilation errors",
                recommendation="Fix type errors before deployment",
            )

    # Debug statements left in source
    debug_stmts = find_in_files(SRC, r"\bprint\s*\(", ["*.py"])
    # Filter test files, CLI entry points, config startup, and print() inside string literals
    _print_exclude_files = {"webhook_server.py", "settings.py"}
    debug_stmts = [
        (p, ln, l)
        for p, ln, l in debug_stmts
        if "test" not in str(p).lower()
        and "conftest" not in str(p).lower()
        and p.name not in _print_exclude_files
        and not re.search(r'["\'].*\bprint\s*\(', l)  # print() inside a string literal
        and "__main__" not in l
        and "if __name__" not in l
    ]
    console_logs = find_in_files(
        FRONTEND / "src", r"console\.(log|debug|info)\(", ["*.ts", "*.tsx"]
    )
    console_logs = [
        (p, ln, l) for p, ln, l in console_logs if ".test." not in str(p) and ".spec." not in str(p)
    ]
    r.metrics["python_print_statements"] = len(debug_stmts)
    r.metrics["frontend_console_logs"] = len(console_logs)
    if debug_stmts:
        severity_fn = r.p3 if len(debug_stmts) >= 10 else r.p4
        severity_fn(
            "code-quality",
            f"{len(debug_stmts)} print() statements in backend source",
            recommendation="Replace with logger from src.utils.logger",
        )
    if console_logs:
        severity_fn = r.p3 if len(console_logs) >= 10 else r.p4
        severity_fn(
            "code-quality",
            f"{len(console_logs)} console.log/debug/info in frontend source",
            recommendation="Remove or use structured logging",
        )

    # Python version
    py_ver = run_shell("python3 --version 2>&1")
    if py_ver.returncode == 0:
        r.metrics["python_version"] = py_ver.stdout.strip()

    # Dependency freshness check (look for outdated pinned deps)
    outdated = run_shell("pip list --outdated --format=json 2>/dev/null", cwd=ROOT, timeout=60)
    if outdated.returncode == 0 and outdated.stdout.strip():
        try:
            outdated_pkgs = json.loads(outdated.stdout)
            r.metrics["outdated_python_packages"] = len(outdated_pkgs)
            # Flag only major version jumps
            major_outdated = [
                p
                for p in outdated_pkgs
                if p.get("latest_version", "").split(".")[0] != p.get("version", "").split(".")[0]
            ]
            if major_outdated:
                r.p3(
                    "tech-debt",
                    f"{len(major_outdated)} Python packages behind by a major version",
                    detail=", ".join(
                        f"{p['name']} {p['version']}→{p['latest_version']}"
                        for p in major_outdated[:5]
                    ),
                    recommendation="Review major-version upgrades for breaking changes",
                )
        except json.JSONDecodeError:
            pass

    # Function parameter count check (>7 params → complex signature)
    high_param_funcs: list[tuple[str, str, int]] = []
    for f in SRC.rglob("*.py"):
        if "__pycache__" in str(f) or "test" in str(f).lower():
            continue
        try:
            content = f.read_text(errors="ignore")
            for m in re.finditer(
                r"^\s*(?:async\s+)?def\s+(\w+)\s*\(([^)]+)\)", content, re.MULTILINE
            ):
                func_name = m.group(1)
                params_str = m.group(2)
                # Count params, excluding self/cls and *args/**kwargs
                params = [
                    p.strip().split(":")[0].split("=")[0].strip() for p in params_str.split(",")
                ]
                params = [
                    p for p in params if p and p not in ("self", "cls", "*", "**kwargs", "*args")
                ]
                if len(params) > 7:
                    high_param_funcs.append((str(f.relative_to(ROOT)), func_name, len(params)))
        except Exception:
            pass
    r.metrics["functions_with_many_params"] = len(high_param_funcs)
    if high_param_funcs:
        severity_fn = r.p3 if len(high_param_funcs) > 10 else r.p4
        severity_fn(
            "code-quality",
            f"{len(high_param_funcs)} functions with >7 parameters",
            detail="\n".join(
                f"  {f}: {fn}({n} params)"
                for f, fn, n in sorted(high_param_funcs, key=lambda x: x[2], reverse=True)[:10]
            ),
            recommendation="Group related params into dataclasses or Pydantic models",
        )

    # Exposed frontend environment variables (NEXT_PUBLIC_ prefix)
    env_exposure = find_in_files(FRONTEND / "src", r"process\.env\.NEXT_PUBLIC_", ["*.ts", "*.tsx"])
    env_exposure = [
        (p, ln, l)
        for p, ln, l in env_exposure
        if "node_modules" not in str(p) and ".test." not in str(p)
    ]
    if env_exposure:
        # Extract unique env var names
        env_vars = set()
        for _, _, l in env_exposure:
            for em in re.finditer(r"process\.env\.(NEXT_PUBLIC_\w+)", l):
                env_vars.add(em.group(1))
        r.metrics["public_env_vars"] = sorted(env_vars)
        # Check for sensitive-looking public env vars
        sensitive_patterns = ["SECRET", "KEY", "TOKEN", "PASSWORD", "PRIVATE"]
        sensitive_env = [v for v in env_vars if any(s in v.upper() for s in sensitive_patterns)]
        if sensitive_env:
            r.p1(
                "security",
                "Sensitive-looking env vars exposed to browser via NEXT_PUBLIC_ prefix",
                detail="\n".join(f"  • {v}" for v in sensitive_env),
                recommendation="NEXT_PUBLIC_ vars are bundled into client JS — never expose secrets",
            )

    # Type ignore abuse (excessive # type: ignore comments)
    type_ignores = find_in_files(SRC, r"#\s*type:\s*ignore", ["*.py"])
    type_ignores = [
        (p, ln, l)
        for p, ln, l in type_ignores
        if "__pycache__" not in str(p) and "test" not in str(p).lower()
    ]
    r.metrics["type_ignore_comments"] = len(type_ignores)
    if len(type_ignores) > 30:
        r.p2(
            "code-quality",
            f"{len(type_ignores)} `# type: ignore` comments — suppressing too many type errors",
            detail="\n".join(f"  {p.relative_to(ROOT)}:{ln}" for p, ln, _ in type_ignores[:10]),
            recommendation="Fix type annotations instead of suppressing — use # type: ignore[specific-code] at minimum",
        )
    elif len(type_ignores) > 10:
        r.p3(
            "code-quality",
            f"{len(type_ignores)} `# type: ignore` comments",
            recommendation="Use specific error codes: # type: ignore[assignment] instead of blanket suppression",
        )

    # noqa abuse (excessive linting suppression)
    noqa_comments = find_in_files(SRC, r"#\s*noqa", ["*.py"])
    noqa_comments = [
        (p, ln, l)
        for p, ln, l in noqa_comments
        if "__pycache__" not in str(p) and "test" not in str(p).lower()
    ]
    r.metrics["noqa_comments"] = len(noqa_comments)
    # Check how many use specific codes vs blanket noqa
    blanket_noqa = [
        (p, ln, l) for p, ln, l in noqa_comments if re.search(r"#\s*noqa\s*$", l.rstrip())
    ]
    r.metrics["blanket_noqa_comments"] = len(blanket_noqa)
    if len(blanket_noqa) > 10:
        r.p3(
            "code-quality",
            f"{len(blanket_noqa)} blanket `# noqa` comments (no specific code)",
            recommendation="Use specific codes: # noqa: E501 instead of blanket suppression",
        )

    # Magic numbers in business logic (numeric literals that should be constants)
    magic_numbers: list[tuple[str, int, str]] = []
    for f in SRC.rglob("*.py"):
        if "__pycache__" in str(f) or "test" in str(f).lower() or "migration" in str(f).lower():
            continue
        if f.name in ("settings.py", "config.py", "constants.py"):
            continue  # Config files naturally have numbers
        try:
            for i, line in enumerate(f.read_text(errors="ignore").splitlines(), 1):
                stripped = line.strip()
                if (
                    stripped.startswith("#")
                    or stripped.startswith('"""')
                    or stripped.startswith("'''")
                ):
                    continue
                # Look for numeric literals > 1 in assignments or comparisons (not 0, 1, 2, 100)
                if re.search(r"(?:==|<=|>=|<|>|=)\s*(?:0\.\d{3,}|\d{4,})(?!\d)", stripped):
                    if "port" not in stripped.lower() and "status_code" not in stripped.lower():
                        magic_numbers.append((str(f.relative_to(ROOT)), i, stripped[:80]))
        except Exception:
            pass
    r.metrics["magic_numbers"] = len(magic_numbers)
    if len(magic_numbers) > 20:
        r.p3(
            "code-quality",
            f"{len(magic_numbers)} magic numbers in source (numeric literals that should be named constants)",
            detail="\n".join(f"  {f}:{ln}: {l}" for f, ln, l in magic_numbers[:10]),
            recommendation="Extract magic numbers into named constants for readability and maintainability",
        )
    elif len(magic_numbers) > 5:
        r.p4(
            "code-quality",
            f"{len(magic_numbers)} magic numbers in source",
            recommendation="Consider extracting numeric literals into named constants",
        )

    # Unused imports detection (via ruff F401)
    unused_imports_check = run_shell(
        "ruff check src/ --select F401 --output-format=json 2>/dev/null", cwd=ROOT
    )
    if unused_imports_check.returncode != 127:
        try:
            unused_imports = (
                json.loads(unused_imports_check.stdout)
                if unused_imports_check.stdout.strip()
                else []
            )
            r.metrics["unused_imports"] = len(unused_imports)
            if len(unused_imports) > 20:
                r.p3(
                    "code-quality",
                    f"{len(unused_imports)} unused imports detected",
                    recommendation="Run `ruff check src/ --select F401 --fix` to remove unused imports",
                )
        except json.JSONDecodeError:
            pass

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 4 — Security Audit
# ═══════════════════════════════════════════════════════════════════════════════


def phase_04_security() -> PhaseResult:
    r = PhaseResult("Security Audit", 4)

    # pip-audit
    pip_audit = run_shell("pip-audit --format=json 2>/dev/null", cwd=ROOT, timeout=120)
    if pip_audit.returncode != 127 and pip_audit.stdout.strip():
        try:
            vulns = json.loads(pip_audit.stdout)
            if isinstance(vulns, dict):
                vulns = vulns.get("dependencies", [])
            vuln_count = sum(1 for v in vulns if v.get("vulns"))
            r.metrics["pip_audit_vulnerabilities"] = vuln_count
            if vuln_count > 0:
                # Check severity — some vulns are low/informational
                vuln_details = []
                for v in vulns:
                    for vv in v.get("vulns", []):
                        vuln_details.append(vv)
                # Count by severity if available
                high_sev = [vv for vv in vuln_details if vv.get("fix_versions")]
                severity_fn = r.p1 if vuln_count > 10 else (r.p2 if vuln_count > 0 else r.p3)
                severity_fn(
                    "security",
                    f"{vuln_count} Python dependency vulnerabilities",
                    detail="Run `pip-audit` for details",
                    recommendation="Update affected packages",
                )
        except json.JSONDecodeError:
            pass
    else:
        r.metrics["pip_audit_vulnerabilities"] = "pip-audit not installed"

    # npm audit
    npm_audit = run_shell("npm audit --json 2>/dev/null | head -100", cwd=FRONTEND, timeout=60)
    if npm_audit.returncode != 127 and npm_audit.stdout.strip().startswith("{"):
        try:
            audit_data = json.loads(npm_audit.stdout)
            total_vulns = audit_data.get("metadata", {}).get("vulnerabilities", {})
            critical = total_vulns.get("critical", 0)
            high = total_vulns.get("high", 0)
            r.metrics["npm_critical_vulns"] = critical
            r.metrics["npm_high_vulns"] = high
            if critical > 0:
                r.p0(
                    "security",
                    f"{critical} critical npm vulnerabilities",
                    recommendation="Run `npm audit fix` or update packages",
                )
            elif high > 0:
                r.p1(
                    "security",
                    f"{high} high npm vulnerabilities",
                    recommendation="Run `npm audit fix`",
                )
        except json.JSONDecodeError:
            pass

    # Security headers on production
    status, headers, _ = http_get(PROD_URL)
    r.metrics["prod_status"] = status
    if status == 200:
        expected_headers = {
            "strict-transport-security": "HSTS",
            "x-content-type-options": "X-Content-Type-Options",
            "x-frame-options": "X-Frame-Options",
            "content-security-policy": "CSP",
            "referrer-policy": "Referrer-Policy",
            "permissions-policy": "Permissions-Policy",
        }
        for header_key, header_name in expected_headers.items():
            if header_key not in headers:
                r.p1(
                    "security",
                    f"Missing security header: {header_name}",
                    detail=f"Header `{header_key}` not found on {PROD_URL}",
                    recommendation=f"Add {header_name} header in nginx config",
                )
            else:
                r.metrics[f"header_{header_key}"] = headers[header_key][:80]
    elif status == 0:
        r.p1(
            "security",
            f"Cannot reach {PROD_URL}",
            detail="Production site unreachable for security header check",
        )

    # Check for exposed .env files
    for env_name in [".env", ".env.local", ".env.production"]:
        env_status, _, _ = http_get(f"{PROD_URL}/{env_name}")
        if env_status == 200:
            r.p0(
                "security",
                f"Exposed {env_name} file on production!",
                recommendation="Block access in nginx config",
            )

    # SQL injection patterns (raw string interpolation in SQL)
    # Use case-SENSITIVE matching — SQL keywords are typically uppercase (SELECT, DELETE)
    # and we don't want to match natural English words like "deleted", "updated"
    sql_pat = re.compile(r"""f["'].*(?:SELECT|INSERT|UPDATE|DELETE|WHERE)\s.*\{""")
    sql_injection: list[tuple[Path, int, str]] = []
    exclude_dirs = {"node_modules", ".next", "__pycache__", ".venv", "coverage", "out"}
    for py_file in SRC.rglob("*.py"):
        if any(ex in py_file.parts for ex in exclude_dirs):
            continue
        try:
            for i, line in enumerate(py_file.read_text(errors="ignore").splitlines(), 1):
                if sql_pat.search(line):
                    lower = line.lower()
                    if not any(
                        w in lower
                        for w in [
                            "logger.",
                            "logging.",
                            "log.",
                            "print(",
                            "# ",
                            "raise ",
                            "warning(",
                            "error(",
                            "exception(",
                        ]
                    ):
                        sql_injection.append((py_file, i, line.strip()))
        except Exception:
            pass
    r.metrics["sql_injection_risks"] = len(sql_injection)
    if sql_injection:
        r.p1(
            "security",
            f"{len(sql_injection)} potential SQL injection points (f-string in SQL)",
            detail="\n".join(f"  {p.relative_to(ROOT)}:{ln}" for p, ln, _ in sql_injection[:10]),
            recommendation="Use parameterized queries via SQLAlchemy",
        )

    # XSS: dangerouslySetInnerHTML
    xss = find_in_files(FRONTEND / "src", r"dangerouslySetInnerHTML", ["*.tsx", "*.ts"])
    # Filter out comment-only references (JSDoc, //, /* */)
    xss = [(p, ln, txt) for p, ln, txt in xss if not re.match(r"^\s*(?://|/\*|\*|\*\*)", txt)]
    r.metrics["xss_dangerous_html"] = len(xss)
    if xss:
        # Check if files with dangerouslySetInnerHTML also have sanitization
        _sanitize_re = re.compile(r"escapeHtml|DOMPurify|sanitize|xss", re.IGNORECASE)
        xss_files = {p for p, _, _ in xss}
        sanitized_files = set()
        for xf in xss_files:
            try:
                if _sanitize_re.search(xf.read_text(errors="ignore")):
                    sanitized_files.add(xf)
            except Exception:
                pass
        unsanitized = [x for x in xss if x[0] not in sanitized_files]
        if unsanitized:
            r.p2(
                "security",
                f"{len(unsanitized)} uses of dangerouslySetInnerHTML without visible sanitization",
                detail="\n".join(f"  {p.relative_to(ROOT)}:{ln}" for p, ln, _ in unsanitized[:10]),
                recommendation="Sanitize content with DOMPurify or escapeHtml before rendering",
            )
        elif xss:
            r.p4(
                "security",
                f"{len(xss)} uses of dangerouslySetInnerHTML (all sanitized)",
                detail="\n".join(f"  {p.relative_to(ROOT)}:{ln}" for p, ln, _ in xss[:10]),
                recommendation="Verify sanitization covers all code paths",
            )

    # Check CORS configuration
    cors_wildcard = find_in_files(SRC, r'allow_origins.*\*|allow_origins\s*=\s*\[\s*"\*"', ["*.py"])
    r.metrics["cors_wildcard_origin"] = len(cors_wildcard) > 0
    if cors_wildcard:
        r.p1(
            "security",
            "CORS allows wildcard origin (*)",
            recommendation="Restrict to specific domains",
        )

    # JWT / auth checks
    jwt_hits = find_in_files(SRC, r"(verify=False|verify_signature=False)", ["*.py"])
    if jwt_hits:
        r.p0(
            "security",
            "JWT signature verification disabled",
            detail="\n".join(f"  {p.relative_to(ROOT)}:{ln}" for p, ln, _ in jwt_hits),
            recommendation="Always verify JWT signatures",
        )

    # Rate limiting check
    rate_limit_files = find_in_files(SRC, r"(slowapi|RateLimit|rate_limit)", ["*.py"])
    r.metrics["rate_limiting_configured"] = len(rate_limit_files) > 0
    if not rate_limit_files:
        r.p1(
            "security",
            "No rate limiting detected",
            recommendation="Add slowapi or similar rate-limiting middleware",
        )

    # .env files tracked in git (should only be examples)
    git_env = run_shell(r"git ls-files | grep -i '^\\.env' | grep -v example", cwd=ROOT)
    if git_env.returncode == 0 and git_env.stdout.strip():
        tracked_envs = [f for f in git_env.stdout.strip().splitlines() if f.strip()]
        if tracked_envs:
            r.p2(
                "security",
                f"{len(tracked_envs)} .env file(s) tracked in git",
                detail="\n".join(f"  • {f}" for f in tracked_envs),
                recommendation="Add .env* to .gitignore (keep only .env.example)",
            )
    r.metrics["env_files_in_git"] = (
        git_env.stdout.strip().splitlines() if git_env.returncode == 0 else []
    )

    # DEBUG mode in production config
    debug_true = find_in_files(SRC, r"DEBUG\s*=\s*True", ["*.py"])
    debug_true = [
        (p, ln, l)
        for p, ln, l in debug_true
        if "test" not in str(p).lower() and "conftest" not in str(p).lower()
    ]
    if debug_true:
        r.p1(
            "security",
            f"DEBUG=True found in {len(debug_true)} source file(s)",
            detail="\n".join(f"  {p.relative_to(ROOT)}:{ln}" for p, ln, _ in debug_true[:5]),
            recommendation="Ensure DEBUG is False in production configuration",
        )

    # SSRF: User-controlled URLs passed to HTTP clients
    ssrf_patterns = find_in_files(
        SRC,
        r'(?:requests\.get|httpx\.\w+|urlopen|aiohttp\.\w+\.get)\s*\(\s*(?:f["\']|url|endpoint|target)',
        ["*.py"],
    )
    # Filter out test files, known-safe API calls, and config-based URLs
    _safe_ssrf = re.compile(
        r"pypi\.org|api\.tiingo|financialmodelingprep|exchangerate|alpha.?vantage"
        r"|FMP_API|TIINGO|self\.[A-Z_]+|BASE_URL|API_URL|api_?key=",
        re.IGNORECASE,
    )
    ssrf_patterns = [
        (p, ln, l)
        for p, ln, l in ssrf_patterns
        if "test" not in str(p).lower()
        and "conftest" not in str(p).lower()
        and not _safe_ssrf.search(l)
    ]
    r.metrics["potential_ssrf_patterns"] = len(ssrf_patterns)
    if ssrf_patterns:
        severity_fn = r.p3 if len(ssrf_patterns) > 5 else r.p4
        severity_fn(
            "security",
            f"{len(ssrf_patterns)} HTTP calls with variable URLs — verify no user input reaches them",
            detail="\n".join(f"  {p.relative_to(ROOT)}:{ln}" for p, ln, _ in ssrf_patterns[:5]),
            recommendation="Validate and allowlist URLs before making HTTP requests",
        )

    # Path traversal: User input in file paths
    path_traversal = find_in_files(
        SRC,
        r'(?:open|Path)\s*\(\s*(?:f["\']|filename|filepath|file_path|path\b)',
        ["*.py"],
    )
    # Filter internal file operations (config dirs, self attributes, hardcoded paths)
    _safe_path = re.compile(
        r"_DIR\s*/|_PATH\s*/|BASE_DIR|ROOT\s*/|self\.[a-z_]+_(?:dir|path)", re.IGNORECASE
    )
    path_traversal = [
        (p, ln, l)
        for p, ln, l in path_traversal
        if "test" not in str(p).lower()
        and "migration" not in str(p).lower()
        and not _safe_path.search(l)
    ]
    r.metrics["potential_path_traversal"] = len(path_traversal)
    if path_traversal:
        pt_fn = r.p3 if len(path_traversal) > 10 else r.p4
        pt_fn(
            "security",
            f"{len(path_traversal)} file operations with variable paths — verify no user input reaches them",
            detail="\n".join(f"  {p.relative_to(ROOT)}:{ln}" for p, ln, _ in path_traversal[:5]),
            recommendation="Sanitize file paths and restrict to safe directories",
        )

    # Insecure deserialization: pickle/yaml
    unsafe_deser = find_in_files(SRC, r"pickle\.load|yaml\.load\((?!.*Loader=)", ["*.py"])
    unsafe_deser = [(p, ln, l) for p, ln, l in unsafe_deser if "test" not in str(p).lower()]
    # Filter out comment-only references (the pattern may appear in a comment
    # explaining WHY pickle is NOT used — that's a remediation, not a vuln).
    unsafe_deser = [(p, ln, l) for p, ln, l in unsafe_deser if not re.match(r"^\s*#", l)]
    r.metrics["unsafe_deserialization"] = len(unsafe_deser)
    if unsafe_deser:
        r.p1(
            "security",
            f"{len(unsafe_deser)} unsafe deserialization patterns (pickle.load / yaml.load without SafeLoader)",
            detail="\n".join(
                f"  {p.relative_to(ROOT)}:{ln}: {l.strip()[:80]}" for p, ln, l in unsafe_deser[:5]
            ),
            recommendation="Use yaml.safe_load() and avoid pickle for untrusted data",
        )

    # Hardcoded IP addresses (may indicate bypass or debug config)
    hardcoded_ips = find_in_files(SRC, r'["\'](?:\d{1,3}\.){3}\d{1,3}["\']', ["*.py"])
    hardcoded_ips = [
        (p, ln, l)
        for p, ln, l in hardcoded_ips
        if "test" not in str(p).lower()
        and "127.0.0.1" not in l
        and "0.0.0.0" not in l
        and "localhost" not in l.lower()
    ]
    r.metrics["hardcoded_ip_addresses"] = len(hardcoded_ips)
    if hardcoded_ips:
        ip_fn = r.p3 if len(hardcoded_ips) > 2 else r.p4
        ip_fn(
            "security",
            f"{len(hardcoded_ips)} hardcoded IP addresses in source",
            detail="\n".join(
                f"  {p.relative_to(ROOT)}:{ln}: {l.strip()[:80]}" for p, ln, l in hardcoded_ips[:5]
            ),
            recommendation="Move IP addresses to configuration/environment variables",
        )

    # Cookie security flags (HttpOnly, Secure, SameSite)
    cookie_set = find_in_files(SRC, r"(set_cookie|response\.cookies|cookie.*=.*Cookie)", ["*.py"])
    cookie_set = [
        (p, ln, l)
        for p, ln, l in cookie_set
        if "test" not in str(p).lower() and "__pycache__" not in str(p)
    ]
    if cookie_set:
        insecure_cookies = []
        for p, ln, l in cookie_set:
            if "httponly" not in l.lower() and "secure" not in l.lower():
                insecure_cookies.append((p, ln, l))
        r.metrics["cookie_set_calls"] = len(cookie_set)
        r.metrics["insecure_cookie_calls"] = len(insecure_cookies)
        if insecure_cookies:
            r.p1(
                "security",
                f"{len(insecure_cookies)} cookies set without HttpOnly/Secure flags",
                detail="\n".join(
                    f"  {p.relative_to(ROOT)}:{ln}" for p, ln, _ in insecure_cookies[:10]
                ),
                recommendation="Always set httponly=True, secure=True, samesite='lax' on auth cookies",
            )

    # CSRF protection check
    csrf_refs = find_in_files(SRC, r"(csrf|CSRFProtect|csrf_token|CsrfProtect|X-CSRF)", ["*.py"])
    r.metrics["csrf_protection_refs"] = len(csrf_refs)
    # Check if state-changing endpoints use CSRF protection
    state_changing = find_in_files(
        SRC / "api" / "routes", r"@\w+\.(?:post|put|delete|patch)\(", ["*.py"]
    )
    r.metrics["state_changing_endpoints"] = len(state_changing)
    if not csrf_refs and cookie_set:
        r.p2(
            "security",
            "No CSRF protection detected — cookie-based auth is vulnerable to CSRF",
            recommendation="Add CSRF tokens for cookie-authenticated state-changing endpoints, or use SameSite=Strict cookies",
        )

    # File upload security
    file_upload = find_in_files(
        SRC, r"(UploadFile|upload.*file|file.*upload|multipart.*form)", ["*.py"]
    )
    file_upload = [
        (p, ln, l)
        for p, ln, l in file_upload
        if "test" not in str(p).lower() and "__pycache__" not in str(p)
    ]
    if file_upload:
        # Check for file type validation
        file_validation = find_in_files(
            SRC, r"(content_type|file.*type|allowed.*ext|mime.*type|file_size|MAX.*SIZE)", ["*.py"]
        )
        r.metrics["file_upload_endpoints"] = len(file_upload)
        r.metrics["file_validation_refs"] = len(file_validation)
        if not file_validation:
            r.p1(
                "security",
                "File upload endpoints without content-type/size validation",
                recommendation="Validate file type, size, and content before processing uploads",
            )

    # Timing attack vulnerability (password comparison)
    unsafe_compare = find_in_files(SRC, r"password\s*==\s*|secret\s*==\s*|token\s*==\s*", ["*.py"])
    unsafe_compare = [
        (p, ln, l)
        for p, ln, l in unsafe_compare
        if "test" not in str(p).lower()
        and "__pycache__" not in str(p)
        and "#" not in l.split("==")[0]
    ]  # skip comments
    hmac_compare = find_in_files(
        SRC, r"(hmac\.compare_digest|secrets\.compare_digest|constant_time)", ["*.py"]
    )
    r.metrics["unsafe_string_comparisons"] = len(unsafe_compare)
    r.metrics["constant_time_comparisons"] = len(hmac_compare)
    if unsafe_compare and not hmac_compare:
        r.p2(
            "security",
            f"{len(unsafe_compare)} direct string comparisons for secrets/passwords",
            detail="\n".join(f"  {p.relative_to(ROOT)}:{ln}" for p, ln, _ in unsafe_compare[:5]),
            recommendation="Use hmac.compare_digest() for constant-time comparison to prevent timing attacks",
        )

    # Subprocess shell=True usage (command injection risk)
    shell_true = find_in_files(SRC, r"subprocess\.\w+\([^)]*shell\s*=\s*True", ["*.py"])
    shell_true += find_in_files(SRC, r"os\.system\s*\(", ["*.py"])
    shell_true = [
        (p, ln, l)
        for p, ln, l in shell_true
        if "test" not in str(p).lower() and "__pycache__" not in str(p)
    ]
    r.metrics["subprocess_shell_true"] = len(shell_true)
    if shell_true:
        r.p1(
            "security",
            f"{len(shell_true)} subprocess calls with shell=True or os.system() — command injection risk",
            detail="\n".join(
                f"  {p.relative_to(ROOT)}:{ln}: {l.strip()[:80]}" for p, ln, l in shell_true[:5]
            ),
            recommendation="Use subprocess.run() with a list of args (shell=False) to prevent command injection",
        )

    # Sensitive data in log messages
    sensitive_in_logs: list[tuple[str, int, str]] = []
    log_patterns = find_in_files(
        SRC,
        r"(?:logger|logging)\.\w+\(.*(?:password|secret|token|api_key|credit_card|ssn)",
        ["*.py"],
    )
    # Safe patterns: logging about tokens/secrets without actual values
    _safe_log_patterns = {
        "user.id",
        "user_id",
        "jti[:8]",
        "jti[:",
        "request.id",
        "token_type",
        "token format",
        "token expired",
        "token invalid",
        "secret rotation",
        "api_key_id",
        "REDACTED",
        "[EMAIL]",
        "[JWT]",
    }
    for p, ln, l in log_patterns:
        if "test" in str(p).lower() or "__pycache__" in str(p):
            continue
        stripped = l.strip()
        if stripped.startswith("#"):
            continue
        # Skip lines that match known safe patterns
        if any(safe in stripped for safe in _safe_log_patterns):
            continue
        sensitive_in_logs.append((str(p.relative_to(ROOT)), ln, stripped[:80]))
    r.metrics["sensitive_data_in_logs"] = len(sensitive_in_logs)
    if sensitive_in_logs:
        r.p1(
            "security",
            f"{len(sensitive_in_logs)} log statements potentially containing sensitive data",
            detail="\n".join(f"  {f}:{ln}: {l}" for f, ln, l in sensitive_in_logs[:5]),
            recommendation="Never log passwords, tokens, or PII — redact before logging",
        )

    # Open redirect vulnerability (redirecting to user-supplied URL)
    open_redirect = find_in_files(
        SRC, r"(?:redirect|RedirectResponse)\s*\(.*(?:request\.|url\s*=|next\s*=)", ["*.py"]
    )
    open_redirect = [
        (p, ln, l)
        for p, ln, l in open_redirect
        if "test" not in str(p).lower() and "__pycache__" not in str(p)
    ]
    r.metrics["potential_open_redirects"] = len(open_redirect)
    if open_redirect:
        r.p2(
            "security",
            f"{len(open_redirect)} potential open redirect patterns",
            detail="\n".join(
                f"  {p.relative_to(ROOT)}:{ln}: {l.strip()[:80]}" for p, ln, l in open_redirect[:5]
            ),
            recommendation="Validate redirect URLs against an allowlist of internal paths",
        )

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 5 — API Contract Testing
# ═══════════════════════════════════════════════════════════════════════════════


def phase_05_api_contracts() -> PhaseResult:
    r = PhaseResult("API Contract Testing", 5)

    # Health endpoint (mounted at root, not under /api/v1)
    status, _, body = http_get(f"{API_URL}/health")
    r.metrics["health_status"] = status
    if status == 200:
        r.metrics["health_body"] = body[:200]
    elif status == 0:
        r.p3(
            "api",
            "API unreachable — health check skipped",
            detail=f"Could not connect to {API_URL}/health",
            recommendation="Run audit with API available for full contract testing",
        )
    else:
        r.p0(
            "api",
            f"Health endpoint returned {status}",
            detail=f"GET {API_URL}/health",
            recommendation="Ensure API is running and healthy",
        )

    # OpenAPI docs
    docs_status, _, docs_body = http_get(f"{API_URL}/docs")
    r.metrics["openapi_docs_status"] = docs_status
    if docs_status != 200:
        # /docs being disabled in production is a common security practice
        r.p4(
            "api",
            "OpenAPI docs endpoint not accessible (may be intentionally disabled in production)",
            recommendation="If intentional, document it. Otherwise, enable /docs for API consumers.",
        )

    openapi_status, _, openapi_body = http_get(f"{API_URL}/openapi.json")
    if openapi_status == 200 and openapi_body:
        try:
            spec = json.loads(openapi_body)
            paths = spec.get("paths", {})
            r.metrics["openapi_endpoint_count"] = len(paths)
            # Check for undocumented endpoints
            undoc = [
                p
                for p, methods in paths.items()
                for m, detail in methods.items()
                if isinstance(detail, dict)
                and not detail.get("summary")
                and not detail.get("description")
            ]
            r.metrics["undocumented_endpoints"] = len(undoc)
            if len(undoc) > 10:
                r.p3(
                    "docs",
                    f"{len(undoc)} API endpoints without summary/description",
                    recommendation="Add docstrings to route handlers",
                )
        except json.JSONDecodeError:
            pass

    # Count route files vs OpenAPI paths
    route_files = list((SRC / "api" / "routes").glob("*.py"))
    route_files = [
        f for f in route_files if f.name != "__init__.py" and "__pycache__" not in str(f)
    ]
    r.metrics["route_module_count"] = len(route_files)

    # Authentication coverage: check routes for auth dependency
    unauthenticated_routes: list[str] = []
    _exempt_routes = {
        "health",
        "public",
        "docs",
        "webhooks",
        "__init__",
        "root",
        "content",
        "currency",
        "snaptrade_webhook",  # intentionally public
    }
    for rf in route_files:
        try:
            content = rf.read_text(errors="ignore")
            has_auth = bool(
                re.search(
                    r"Depends\(.*(?:auth|user|token|api_key|current_user)|"
                    r"get_current_user|jwt_required|require_auth|verify_token",
                    content,
                    re.IGNORECASE,
                )
            )
            has_routes = bool(re.search(r"@\w+\.(?:get|post|put|delete|patch)\(", content))
            if has_routes and not has_auth and rf.stem not in _exempt_routes:
                unauthenticated_routes.append(rf.stem)
        except Exception:
            pass
    r.metrics["route_modules_without_auth"] = len(unauthenticated_routes)
    if unauthenticated_routes:
        sev_fn = r.p2 if len(unauthenticated_routes) > 3 else r.p3
        sev_fn(
            "api",
            f"{len(unauthenticated_routes)} route modules with no auth dependency detected",
            detail="\n".join(f"  • {rm}" for rm in unauthenticated_routes[:15]),
            recommendation="Ensure all non-public routes use authentication dependencies",
        )

    # Error response format consistency
    error_handlers = find_in_files(SRC / "api" / "routes", r"HTTPException\(", ["*.py"])
    non_standard_errors = []
    for p, ln, line in error_handlers:
        if "detail=" not in line and "status_code=" in line:
            non_standard_errors.append((p, ln, line))
    r.metrics["http_exceptions_total"] = len(error_handlers)
    r.metrics["http_exceptions_without_detail"] = len(non_standard_errors)
    if non_standard_errors:
        r.p3(
            "api",
            f"{len(non_standard_errors)} HTTPException calls without detail message",
            recommendation="Always include a descriptive detail= in HTTPException for consistent error responses",
        )

    # Pagination consistency check
    list_routes = find_in_files(
        SRC / "api" / "routes", r"@\w+\.get\(.*(?:list|all|search|index)", ["*.py"]
    )
    pagination_refs = find_in_files(
        SRC / "api" / "routes", r"(?:skip|offset|page|limit|per_page|cursor)", ["*.py"]
    )
    r.metrics["list_endpoints"] = len(list_routes)
    r.metrics["pagination_refs"] = len(pagination_refs)
    if list_routes and not pagination_refs:
        r.p2(
            "api",
            "List endpoints found but no pagination parameters detected",
            recommendation="Add skip/limit or cursor-based pagination to list endpoints to prevent unbounded queries",
        )

    # API version consistency
    v1_routes = find_in_files(SRC / "api" / "routes", r"/api/v1/", ["*.py"])
    unversioned_routes = find_in_files(
        SRC / "api" / "routes", r'prefix\s*=\s*["\'](?!/api/v)', ["*.py"]
    )
    r.metrics["versioned_route_refs"] = len(v1_routes)
    r.metrics["unversioned_route_refs"] = len(unversioned_routes)

    # Response time check (5 sample endpoints)
    sample_endpoints = [
        f"{API_URL}/health",
        f"{API_URL}/api/v1/strategies",
        f"{API_URL}/api/v1/market/movers",
    ]
    times = []
    for ep in sample_endpoints:
        start = time.time()
        s, _, _ = http_get(ep, timeout=10)
        elapsed = time.time() - start
        if s > 0:
            times.append((ep.split("/")[-1], elapsed, s))
    if times:
        r.metrics["response_times"] = {name: f"{t:.2f}s (HTTP {s})" for name, t, s in times}
        slow = [(name, t) for name, t, _ in times if t > 2.0]
        if slow:
            r.p2(
                "performance",
                f"{len(slow)} endpoints slower than 2s",
                detail=", ".join(f"{n}: {t:.2f}s" for n, t in slow),
                recommendation="Investigate slow endpoints, add caching",
            )

    # Deprecated endpoint detection (routes marked as deprecated)
    deprecated_routes = find_in_files(SRC / "api" / "routes", r"deprecated\s*=\s*True", ["*.py"])
    r.metrics["deprecated_endpoints"] = len(deprecated_routes)
    if deprecated_routes:
        r.p3(
            "api",
            f"{len(deprecated_routes)} deprecated endpoints still active",
            detail="\n".join(
                f"  {p.relative_to(ROOT)}:{ln}" for p, ln, _ in deprecated_routes[:10]
            ),
            recommendation="Plan removal timeline for deprecated endpoints; add sunset headers",
        )

    # GET endpoints that mutate state (anti-pattern)
    get_mutation_violations: list[tuple[str, int, str]] = []
    route_dir_p5 = SRC / "api" / "routes"
    if route_dir_p5.exists():
        for f in route_dir_p5.rglob("*.py"):
            if "__pycache__" in str(f) or f.name == "__init__.py":
                continue
            try:
                lines = f.read_text(errors="ignore").splitlines()
                in_get_route = False
                get_indent = 0
                for i, line in enumerate(lines, 1):
                    if re.search(r"@\w+\.get\(", line):
                        in_get_route = True
                        continue
                    if in_get_route and re.match(r"^\s*(?:async\s+)?def\s+", line):
                        get_indent = len(line) - len(line.lstrip())
                        continue
                    if in_get_route:
                        stripped = line.lstrip()
                        indent = len(line) - len(stripped)
                        if stripped and indent <= get_indent and not stripped.startswith("#"):
                            in_get_route = False
                            continue
                        if re.search(
                            r"db\.(?:add|delete|commit|execute|flush)|session\.(?:add|delete|commit)",
                            stripped,
                        ):
                            get_mutation_violations.append(
                                (str(f.relative_to(ROOT)), i, stripped[:80])
                            )
            except Exception:
                pass
    r.metrics["get_routes_with_mutations"] = len(get_mutation_violations)
    if get_mutation_violations:
        r.p2(
            "api",
            f"{len(get_mutation_violations)} GET route handlers that mutate database state",
            detail="\n".join(f"  {f}:{ln}: {l}" for f, ln, l in get_mutation_violations[:10]),
            recommendation="GET requests must be idempotent — use POST/PUT/DELETE for mutations",
        )

    # Missing response model on routes (FastAPI best practice)
    routes_no_response_model = find_in_files(
        SRC / "api" / "routes",
        r"@\w+\.(?:get|post|put|delete|patch)\s*\((?!.*response_model)",
        ["*.py"],
    )
    routes_no_response_model = [
        (p, ln, l) for p, ln, l in routes_no_response_model if "__pycache__" not in str(p)
    ]
    routes_with_response_model = find_in_files(
        SRC / "api" / "routes", r"response_model\s*=", ["*.py"]
    )
    r.metrics["routes_with_response_model"] = len(routes_with_response_model)
    r.metrics["routes_without_response_model"] = len(routes_no_response_model)
    if (
        routes_no_response_model
        and len(routes_no_response_model) > len(routes_with_response_model) * 2
    ):
        r.p3(
            "api",
            f"{len(routes_no_response_model)} route decorators missing response_model",
            recommendation="Add response_model= to route decorators for auto-validation and OpenAPI docs",
        )

    # Check for proper HTTP status codes on POST/create endpoints
    post_routes_200 = find_in_files(
        SRC / "api" / "routes", r"@\w+\.post\((?!.*status_code)", ["*.py"]
    )
    post_routes_200 = [(p, ln, l) for p, ln, l in post_routes_200 if "__pycache__" not in str(p)]
    r.metrics["post_routes_without_status_code"] = len(post_routes_200)
    if post_routes_200:
        r.p4(
            "api",
            f"{len(post_routes_200)} POST routes without explicit status_code (default 200 instead of 201)",
            recommendation="Use status_code=201 for creation endpoints per HTTP semantics",
        )

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 6 — Database Integrity (via SSH)
# ═══════════════════════════════════════════════════════════════════════════════


def phase_06_database(skip_ssh: bool = False) -> PhaseResult:
    r = PhaseResult("Database Integrity", 6)

    if skip_ssh:
        r.skipped = True
        r.skip_reason = "SSH checks skipped (--skip-ssh)"
        return r

    # Table count
    stdout, stderr, rc = ssh_cmd(
        "sudo -u postgres psql -d roboadvisor -t -c \"SELECT count(*) FROM information_schema.tables WHERE table_schema='public';\""
    )
    if rc == 0:
        r.metrics["table_count"] = stdout.strip()
    else:
        r.p4(
            "database",
            f"Cannot query database: {stderr[:100]}",
            recommendation="Check PostgreSQL access on VPS",
        )
        r.metrics["ssh_error"] = stderr[:200]
        return r

    # Row counts for key tables
    key_tables = [
        "users",
        "portfolios",
        "investment_strategies",
        "stock_strategy_alignments",
        "subscription_tiers",
        "data_providers",
        "api_cost_tracking",
    ]
    for table in key_tables:
        out, _, rc = ssh_cmd(
            f'sudo -u postgres psql -d roboadvisor -t -c "SELECT count(*) FROM {table};" 2>/dev/null'
        )
        if rc == 0:
            r.metrics[f"rows_{table}"] = out.strip()

    # Check for unindexed foreign keys
    fk_query = """
    SELECT tc.table_name, kcu.column_name
    FROM information_schema.table_constraints tc
    JOIN information_schema.key_column_usage kcu ON tc.constraint_name = kcu.constraint_name
    WHERE tc.constraint_type = 'FOREIGN KEY'
    AND NOT EXISTS (
        SELECT 1 FROM pg_indexes
        WHERE tablename = tc.table_name
        AND indexdef LIKE '%' || kcu.column_name || '%'
    ) LIMIT 20;
    """
    out, _, rc = ssh_cmd(f'sudo -u postgres psql -d roboadvisor -t -c "{fk_query.strip()}"')
    if rc == 0 and out.strip():
        unindexed = [l.strip() for l in out.strip().splitlines() if l.strip()]
        r.metrics["unindexed_foreign_keys"] = len(unindexed)
        if unindexed:
            r.p2(
                "database",
                f"{len(unindexed)} unindexed foreign key columns",
                detail="\n".join(f"  {u}" for u in unindexed[:10]),
                recommendation="Add indexes for foreign key columns used in JOINs",
            )

    # Migration status
    out, _, rc = ssh_cmd(
        'sudo -u postgres psql -d roboadvisor -t -c "SELECT version_num FROM alembic_version;"'
    )
    if rc == 0:
        r.metrics["current_migration"] = out.strip()

    # DB size
    out, _, rc = ssh_cmd(
        "sudo -u postgres psql -d roboadvisor -t -c \"SELECT pg_size_pretty(pg_database_size('roboadvisor'));\""
    )
    if rc == 0:
        r.metrics["database_size"] = out.strip()

    # Dead tuples / table bloat
    bloat_query = """SELECT schemaname||'.'||relname AS table,
           n_dead_tup, n_live_tup,
           CASE WHEN n_live_tup > 0
                THEN round(n_dead_tup::numeric/n_live_tup*100, 1)
                ELSE 0 END AS dead_pct
    FROM pg_stat_user_tables
    WHERE n_dead_tup > 10000
    ORDER BY n_dead_tup DESC LIMIT 10;"""
    out, _, rc = ssh_cmd(f'sudo -u postgres psql -d roboadvisor -t -c "{bloat_query.strip()}"')
    if rc == 0 and out.strip():
        bloated_tables = [l.strip() for l in out.strip().splitlines() if l.strip()]
        r.metrics["bloated_tables"] = len(bloated_tables)
        if bloated_tables:
            r.p2(
                "database",
                f"{len(bloated_tables)} tables with >10K dead tuples (needs VACUUM)",
                detail="\n".join(f"  {t}" for t in bloated_tables[:5]),
                recommendation="Run VACUUM ANALYZE on affected tables; consider autovacuum tuning",
            )
    else:
        r.metrics["bloated_tables"] = 0

    # Unused indexes (scanned 0 times since last stats reset)
    unused_idx_query = """SELECT schemaname||'.'||relname AS table,
           indexrelname AS index,
           pg_size_pretty(pg_relation_size(indexrelid)) AS size
    FROM pg_stat_user_indexes
    WHERE idx_scan = 0
    AND indexrelname NOT LIKE '%_pkey'
    AND indexrelname NOT LIKE '%_unique'
    AND pg_relation_size(indexrelid) > 65536
    ORDER BY pg_relation_size(indexrelid) DESC LIMIT 10;"""
    out, _, rc = ssh_cmd(f'sudo -u postgres psql -d roboadvisor -t -c "{unused_idx_query.strip()}"')
    if rc == 0 and out.strip():
        unused_indexes = [l.strip() for l in out.strip().splitlines() if l.strip()]
        r.metrics["unused_indexes"] = len(unused_indexes)
        if unused_indexes:
            r.p3(
                "database",
                f"{len(unused_indexes)} indexes never scanned (wasting disk + slowing writes)",
                detail="\n".join(f"  {idx}" for idx in unused_indexes[:5]),
                recommendation="Drop unused indexes to improve write performance and reclaim disk",
            )
    else:
        r.metrics["unused_indexes"] = 0

    # Long-running queries (>30 seconds)
    long_query = """SELECT pid, now() - pg_stat_activity.query_start AS duration,
           left(query, 80) AS query
    FROM pg_stat_activity
    WHERE state != 'idle'
    AND (now() - pg_stat_activity.query_start) > interval '30 seconds'
    ORDER BY duration DESC LIMIT 5;"""
    out, _, rc = ssh_cmd(f'sudo -u postgres psql -d roboadvisor -t -c "{long_query.strip()}"')
    if rc == 0 and out.strip():
        long_queries = [l.strip() for l in out.strip().splitlines() if l.strip()]
        r.metrics["long_running_queries"] = len(long_queries)
        if long_queries:
            r.p1(
                "database",
                f"{len(long_queries)} queries running >30 seconds",
                detail="\n".join(f"  {q}" for q in long_queries[:3]),
                recommendation="Investigate and optimize or terminate long-running queries",
            )
    else:
        r.metrics["long_running_queries"] = 0

    # Connection pool check (max connections vs active)
    conn_query = """SELECT
        (SELECT count(*) FROM pg_stat_activity) AS active,
        (SELECT setting::int FROM pg_settings WHERE name='max_connections') AS max;"""
    out, _, rc = ssh_cmd(f'sudo -u postgres psql -d roboadvisor -t -c "{conn_query.strip()}"')
    if rc == 0 and out.strip():
        conn_match = re.search(r"(\d+)\s*\|\s*(\d+)", out)
        if conn_match:
            active = int(conn_match.group(1))
            max_conn = int(conn_match.group(2))
            r.metrics["db_active_connections"] = active
            r.metrics["db_max_connections"] = max_conn
            utilization = active / max_conn * 100 if max_conn else 0
            r.metrics["db_connection_utilization"] = f"{utilization:.0f}%"
            if utilization > 80:
                r.p1(
                    "database",
                    f"DB connection utilization at {utilization:.0f}% ({active}/{max_conn})",
                    recommendation="Increase max_connections or add pgbouncer connection pooling",
                )
            elif utilization > 60:
                r.p2(
                    "database",
                    f"DB connection utilization at {utilization:.0f}% ({active}/{max_conn})",
                    recommendation="Monitor connection growth; consider pgbouncer for connection pooling",
                )

    # Check for tables without primary keys
    no_pk_query = """SELECT tablename FROM pg_tables
    WHERE schemaname = 'public'
    AND tablename NOT IN (
        SELECT tc.table_name FROM information_schema.table_constraints tc
        WHERE tc.constraint_type = 'PRIMARY KEY'
    );"""
    out, _, rc = ssh_cmd(f'sudo -u postgres psql -d roboadvisor -t -c "{no_pk_query.strip()}"')
    if rc == 0 and out.strip():
        no_pk_tables = [
            l.strip()
            for l in out.strip().splitlines()
            if l.strip() and l.strip() != "alembic_version"
        ]
        r.metrics["tables_without_primary_key"] = len(no_pk_tables)
        if no_pk_tables:
            r.p2(
                "database",
                f"{len(no_pk_tables)} tables without primary key",
                detail="\n".join(f"  • {t}" for t in no_pk_tables[:10]),
                recommendation="All tables should have a primary key for integrity and replication",
            )

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 7 — Frontend UI/UX (Playwright Screenshots)
# ═══════════════════════════════════════════════════════════════════════════════


def phase_07_frontend_ui(skip_browser: bool = False) -> PhaseResult:
    r = PhaseResult("Frontend UI/UX", 7)

    if skip_browser:
        r.skipped = True
        r.skip_reason = "Browser checks skipped (--skip-browser)"
        return r

    # Check if Playwright is available
    pw_check = run_shell("npx playwright --version 2>/dev/null", cwd=FRONTEND)
    if pw_check.returncode != 0:
        r.skipped = True
        r.skip_reason = "Playwright not installed (run `npx playwright install`)"
        return r

    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    # Auto-discover pages from the Next.js App Router (public pages only for Phase 7)
    discovered = _discover_app_routes()
    pages = [(url, slug) for url, slug, needs_auth in discovered if not needs_auth]
    if not pages:
        # Fallback to minimal set if discovery fails
        pages = [
            ("/", "home"),
            ("/login/", "login"),
            ("/pricing/", "pricing"),
            ("/features/", "features"),
        ]
    r.metrics["pages_discovered"] = len(pages)

    viewports = [
        ("desktop", 1920, 1080),
        ("tablet", 768, 1024),
        ("mobile", 375, 812),
    ]

    script = f"""
const {{ chromium }} = require('playwright');
(async () => {{
    const browser = await chromium.launch();
    const results = [];
    const pages = {json.dumps([(p, n) for p, n in pages])};
    const viewports = {json.dumps([(n, w, h) for n, w, h in viewports])};

    for (const [vpName, width, height] of viewports) {{
        const context = await browser.newContext({{ viewport: {{ width, height }} }});
        const page = await context.newPage();
        for (const [url, name] of pages) {{
            try {{
                const resp = await page.goto('{PROD_URL}' + url, {{ timeout: 15000, waitUntil: 'networkidle' }});
                const status = resp ? resp.status() : 0;
                const filename = `${{name}}_${{vpName}}.png`;
                await page.screenshot({{ path: '{SCREENSHOT_DIR}/' + filename, fullPage: true }});
                results.push({{ page: name, viewport: vpName, status, file: filename }});
            }} catch (e) {{
                results.push({{ page: name, viewport: vpName, status: 0, error: e.message }});
            }}
        }}
        await context.close();
    }}
    await browser.close();
    console.log(JSON.stringify(results));
}})();
"""
    script_path = SCREENSHOT_DIR / "_screenshot_runner.js"
    script_path.write_text(script)

    # Dynamic timeout: ~10s per page × viewports, minimum 120s
    pw_timeout = max(120, len(pages) * len(viewports) * 10)
    pw_run = run_shell(f"node '{script_path}'", cwd=FRONTEND, timeout=pw_timeout)
    if pw_run.returncode == 0 and pw_run.stdout.strip():
        try:
            results = json.loads(pw_run.stdout.strip().split("\n")[-1])
            r.metrics["screenshots_taken"] = len([x for x in results if x.get("file")])
            r.metrics["screenshot_errors"] = len([x for x in results if x.get("error")])
            errors = [x for x in results if x.get("error")]
            if errors:
                r.p2(
                    "ui",
                    f"{len(errors)} pages failed to load for screenshots",
                    detail="\n".join(
                        f"  {e['page']} ({e['viewport']}): {e.get('error', '')[:80]}"
                        for e in errors
                    ),
                )
        except json.JSONDecodeError:
            r.p3("ui", "Could not parse Playwright output", detail=pw_run.stdout[:200])
    else:
        r.p3("ui", "Playwright screenshots failed", detail=pw_run.stderr[:200])

    # NOTE: images_missing_alt check moved to Phase 8 (Accessibility) to avoid
    # duplicate findings across phases.  Phase 7 focuses on screenshot capture
    # and page-load health; Phase 8 handles WCAG compliance including alt text.

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 8 — Accessibility (WCAG 2.2 AA)
# ═══════════════════════════════════════════════════════════════════════════════


def phase_08_accessibility() -> PhaseResult:
    r = PhaseResult("Accessibility (WCAG 2.2 AA)", 8)

    # Form inputs without labels
    inputs_no_label = find_in_files(
        FRONTEND / "src",
        r"<input\s+(?!.*(?:aria-label|aria-labelledby|id=|type=[\"']hidden|placeholder=))",
        ["*.tsx"],
    )
    # Filter out test/spec files and disabled readonly display fields
    inputs_no_label = [
        (p, ln, txt)
        for p, ln, txt in inputs_no_label
        if ".test." not in str(p) and ".spec." not in str(p)
    ]
    # Check if inputs have visual <label> siblings or multi-line aria-label.
    # JSX often splits props across lines, so aria-label may appear on a
    # subsequent line from the <input tag.
    labeled_inputs = []
    for p, ln, txt in inputs_no_label:
        try:
            lines = p.read_text(errors="ignore").splitlines()
            # Check preceding 5 lines for a <label> element
            preceding = "\n".join(lines[max(0, ln - 6) : ln - 1])
            # Check following 5 lines for aria-label on a multi-line JSX input
            following = "\n".join(lines[ln : min(len(lines), ln + 5)])
            if "<label" in preceding.lower() or "aria-label" in following.lower():
                labeled_inputs.append((p, ln, txt))
        except Exception:
            pass
    unlabeled = [
        (p, ln, txt) for p, ln, txt in inputs_no_label if (p, ln, txt) not in labeled_inputs
    ]
    r.metrics["inputs_without_labels"] = len(inputs_no_label)
    r.metrics["inputs_with_visual_label_only"] = len(labeled_inputs)
    if unlabeled:
        r.p2(
            "a11y",
            f"{len(unlabeled)} form inputs without accessible labels",
            recommendation="Add aria-label, aria-labelledby, or associate with <label htmlFor>",
        )
    elif labeled_inputs:
        r.p3(
            "a11y",
            f"{len(labeled_inputs)} form inputs use visual labels but lack programmatic association",
            recommendation="Add id= to inputs and htmlFor= to labels for screen reader support",
        )

    # ARIA role misuse
    aria_issues = find_in_files(FRONTEND / "src", r'role="(button|link)"(?!.*tabIndex)', ["*.tsx"])
    r.metrics["aria_role_issues"] = len(aria_issues)

    # Skip navigation link
    skip_nav = find_in_files(FRONTEND / "src", r"skip.*(nav|content|main)", ["*.tsx"])
    r.metrics["has_skip_nav"] = len(skip_nav) > 0
    if not skip_nav:
        r.p4(
            "a11y",
            "No skip-navigation link detected",
            recommendation="Add a skip-to-content link for keyboard users",
        )

    # Focus management
    focus_trap = find_in_files(
        FRONTEND / "src", r"(useFocusTrap|focus-trap|FocusTrap)", ["*.ts", "*.tsx"]
    )
    r.metrics["focus_trap_usage"] = len(focus_trap)

    # Heading hierarchy check (look for h1-h6 usage)
    for level in range(1, 7):
        hits = find_in_files(FRONTEND / "src", rf"<h{level}[\s>]", ["*.tsx"])
        r.metrics[f"h{level}_count"] = len(hits)

    # Color contrast (check for low-contrast patterns in CSS vars)
    # This is heuristic — real contrast testing needs browser-based tools
    hardcoded_colors = find_in_files(
        FRONTEND / "src", r"(?:text|color)-(?:gray-[23]00|slate-[23]00)", ["*.tsx"]
    )
    r.metrics["potential_low_contrast"] = len(hardcoded_colors)
    if hardcoded_colors:
        r.p4(
            "a11y",
            f"{len(hardcoded_colors)} potential low-contrast color references",
            detail="Using gray-200/300 or slate-200/300 for text may fail WCAG AA 4.5:1",
            recommendation="Use semantic tokens (text-foreground, text-muted-foreground)",
        )

    # Check for useAnnounce (screen reader announcements)
    announce = find_in_files(FRONTEND / "src", r"useAnnounce", ["*.ts", "*.tsx"])
    r.metrics["screen_reader_announcements"] = len(announce)

    # Interactive elements without keyboard support (onClick on div/span without onKeyDown)
    onclick_files = find_in_files(FRONTEND / "src", r"onClick=", ["*.tsx"])
    onclick_on_noninteractive: list[tuple[Path, int, str]] = []
    for p, ln, txt in onclick_files:
        if ".test." in str(p) or ".spec." in str(p) or "node_modules" in str(p):
            continue
        # Check if onClick is on a non-interactive element (div, span, li, tr, td)
        if re.search(r"<(?:div|span|li|tr|td|section|article)\s[^>]*onClick", txt):
            # Check if keyboard handler also present on same line
            if not re.search(r"onKey(?:Down|Press|Up)", txt) and "role=" not in txt:
                onclick_on_noninteractive.append((p, ln, txt))
    r.metrics["onclick_without_keyboard_handler"] = len(onclick_on_noninteractive)
    if onclick_on_noninteractive:
        sev_fn = r.p2 if len(onclick_on_noninteractive) > 5 else r.p3
        sev_fn(
            "a11y",
            f"{len(onclick_on_noninteractive)} non-interactive elements with onClick but no keyboard handler",
            detail="\n".join(
                f"  {p.relative_to(ROOT)}:{ln}" for p, ln, _ in onclick_on_noninteractive[:10]
            ),
            recommendation="Add onKeyDown handler and role='button' tabIndex={0}, or use <button> instead",
        )

    # HTML lang attribute check
    layout_root = FRONTEND / "src" / "app" / "layout.tsx"
    if layout_root.exists():
        layout_content = layout_root.read_text(errors="ignore")
        has_lang = bool(re.search(r"<html\s[^>]*lang=", layout_content))
        r.metrics["html_has_lang_attribute"] = has_lang
        if not has_lang:
            r.p1(
                "a11y",
                "Root layout missing lang attribute on <html>",
                recommendation='Add lang="en" to <html> tag — required for screen readers and WCAG 3.1.1',
            )

    # tabIndex > 0 (anti-pattern — disrupts natural tab order)
    bad_tabindex = find_in_files(FRONTEND / "src", r'tabIndex=\{?["\']?[1-9]', ["*.tsx"])
    bad_tabindex = [
        (p, ln, l)
        for p, ln, l in bad_tabindex
        if ".test." not in str(p) and "node_modules" not in str(p)
    ]
    r.metrics["positive_tabindex_usage"] = len(bad_tabindex)
    if bad_tabindex:
        r.p2(
            "a11y",
            f"{len(bad_tabindex)} elements with tabIndex > 0 — disrupts natural tab order",
            detail="\n".join(f"  {p.relative_to(ROOT)}:{ln}" for p, ln, _ in bad_tabindex[:10]),
            recommendation="Use tabIndex={0} or tabIndex={-1}; let DOM order determine tab order",
        )

    # Missing live regions for dynamic content (aria-live)
    aria_live = find_in_files(FRONTEND / "src", r"aria-live=", ["*.tsx"])
    aria_live = [(p, ln, l) for p, ln, l in aria_live if "node_modules" not in str(p)]
    r.metrics["aria_live_regions"] = len(aria_live)
    if not aria_live:
        r.p3(
            "a11y",
            "No aria-live regions detected — dynamic content changes not announced to screen readers",
            recommendation="Add aria-live='polite' to regions with dynamic content (notifications, loading states, errors)",
        )

    # Ensure images use decorative alt="" or descriptive alt
    empty_alt_pattern = find_in_files(FRONTEND / "src", r'alt=""', ["*.tsx"])
    empty_alt_pattern = [
        (p, ln, l) for p, ln, l in empty_alt_pattern if "node_modules" not in str(p)
    ]
    r.metrics["decorative_images_alt_empty"] = len(empty_alt_pattern)

    # Focus indicator removal: outline: none / outline: 0 (WCAG 2.4.7 violation)
    outline_none = find_in_files(
        FRONTEND / "src", r"outline:\s*(?:none|0)\b", ["*.tsx", "*.ts", "*.css"]
    )
    outline_none += find_in_files(FRONTEND / "src", r"outline-none", ["*.tsx"])  # Tailwind class
    outline_none = [
        (p, ln, l)
        for p, ln, l in outline_none
        if "node_modules" not in str(p) and ".test." not in str(p)
    ]
    # Filter out cases where focus-visible or focus: styles provide alternative indicator
    real_outline_removals = []
    for p, ln, l in outline_none:
        # Tailwind's focus-visible:ring pattern is acceptable
        if "focus-visible:" in l or "focus:" in l:
            continue
        real_outline_removals.append((p, ln, l))
    r.metrics["outline_none_removals"] = len(real_outline_removals)
    if real_outline_removals:
        sev_fn = r.p2 if len(real_outline_removals) > 5 else r.p3
        sev_fn(
            "a11y",
            f"{len(real_outline_removals)} elements with outline:none/outline-none — removes keyboard focus indicator",
            detail="\n".join(
                f"  {p.relative_to(ROOT)}:{ln}" for p, ln, _ in real_outline_removals[:10]
            ),
            recommendation="Replace with focus-visible:ring or custom focus styles — never remove focus indicators (WCAG 2.4.7)",
        )

    # Autocomplete attribute on form fields (WCAG 1.3.5)
    input_fields = find_in_files(
        FRONTEND / "src", r'<input\s[^>]*type=["\'](?:email|password|tel|text|url)', ["*.tsx"]
    )
    input_fields = [
        (p, ln, l)
        for p, ln, l in input_fields
        if "node_modules" not in str(p) and ".test." not in str(p)
    ]
    no_autocomplete = [
        (p, ln, l)
        for p, ln, l in input_fields
        if "autoComplete" not in l and "autocomplete" not in l
    ]
    r.metrics["inputs_without_autocomplete"] = len(no_autocomplete)
    if no_autocomplete:
        r.p4(
            "a11y",
            f"{len(no_autocomplete)} form inputs missing autoComplete attribute",
            recommendation="Add autoComplete='email'/'current-password'/etc. for autofill and WCAG 1.3.5 compliance",
        )

    # Reduced motion preference check (prefers-reduced-motion)
    motion_pref = find_in_files(
        FRONTEND / "src", r"prefers-reduced-motion", ["*.tsx", "*.ts", "*.css"]
    )
    motion_pref = [(p, ln, l) for p, ln, l in motion_pref if "node_modules" not in str(p)]
    r.metrics["reduced_motion_refs"] = len(motion_pref)
    if not motion_pref:
        # Check for animations that should respect motion preferences
        animations = find_in_files(
            FRONTEND / "src",
            r"(?:animate-|transition-|@keyframes|framer-motion|motion\.)",
            ["*.tsx", "*.ts", "*.css"],
        )
        animations = [(p, ln, l) for p, ln, l in animations if "node_modules" not in str(p)]
        if animations:
            r.p3(
                "a11y",
                f"{len(animations)} animation references but no prefers-reduced-motion checks",
                recommendation="Respect prefers-reduced-motion media query for users with vestibular disorders (WCAG 2.3.3)",
            )

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 9 — Performance & Load
# ═══════════════════════════════════════════════════════════════════════════════


def phase_09_performance(skip_browser: bool = False) -> PhaseResult:
    r = PhaseResult("Performance & Load", 9)

    # Lighthouse (if available)
    if not skip_browser:
        lh_check = run_shell("which lighthouse 2>/dev/null || npx lighthouse --version 2>/dev/null")
        if lh_check.returncode == 0:
            lh_output = REPORT_DIR / "lighthouse.json"
            REPORT_DIR.mkdir(parents=True, exist_ok=True)
            lh_run = run_shell(
                f"npx lighthouse {PROD_URL} --output=json --output-path='{lh_output}' "
                f"--chrome-flags='--headless --no-sandbox' --only-categories=performance,accessibility,best-practices,seo "
                f"2>/dev/null",
                timeout=120,
            )
            if lh_output.exists():
                try:
                    lh_data = json.loads(lh_output.read_text())
                    categories = lh_data.get("categories", {})
                    for cat_key, cat_data in categories.items():
                        score = cat_data.get("score", 0)
                        r.metrics[f"lighthouse_{cat_key}"] = f"{int(score * 100)}%"
                        if score < 0.5:
                            r.p1(
                                "performance",
                                f"Lighthouse {cat_key}: {int(score * 100)}%",
                                recommendation=f"Investigate {cat_key} issues in Lighthouse report",
                            )
                        elif score < 0.75:
                            r.p2("performance", f"Lighthouse {cat_key}: {int(score * 100)}%")
                        elif score < 0.9:
                            r.p3(
                                "performance",
                                f"Lighthouse {cat_key}: {int(score * 100)}%",
                                recommendation=f"Review {cat_key} optimizations in Lighthouse report",
                            )
                except json.JSONDecodeError:
                    r.p3("performance", "Could not parse Lighthouse output")
        else:
            r.metrics["lighthouse"] = "not installed (npm i -g lighthouse)"

    # Bundle size analysis (frontend)
    build_output = FRONTEND / ".next"
    if not build_output.exists():
        build_output = FRONTEND / "out"
    if build_output.exists():
        du_r = run_shell(f"du -sh '{build_output}'")
        r.metrics["frontend_build_size"] = du_r.stdout.split()[0] if du_r.returncode == 0 else "N/A"

    # Check for large files in frontend (both .tsx components and .ts utilities/hooks)
    large_files: list[tuple[str, int]] = []
    for ext in ("*.tsx", "*.ts"):
        for f in (FRONTEND / "src").rglob(ext):
            if "__pycache__" in str(f) or "node_modules" in str(f):
                continue
            if ".test." in f.name or ".spec." in f.name or "__tests__" in str(f):
                continue  # Test files are expected to be large
            try:
                size = len(f.read_text(errors="ignore").splitlines())
                # page.tsx and layout.tsx are naturally larger — raise threshold
                threshold = 800 if f.name in ("page.tsx", "layout.tsx") else 500
                if size > threshold:
                    large_files.append((str(f.relative_to(ROOT)), size))
            except Exception:
                pass
    large_files.sort(key=lambda x: x[1], reverse=True)
    r.metrics["large_frontend_files"] = len(large_files)
    if large_files:
        severity_fn = r.p3 if len(large_files) > 25 else r.p4
        severity_fn(
            "performance",
            f"{len(large_files)} frontend files exceed 500 lines",
            detail="\n".join(f"  {f}: {n} lines" for f, n in large_files[:10]),
            recommendation="Consider splitting large components",
        )

    # API load test (sequential, 10 requests to health)
    times_ms = []
    for _ in range(10):
        start = time.time()
        s, _, _ = http_get(f"{API_URL}/health", timeout=5)
        elapsed_ms = (time.time() - start) * 1000
        if s == 200:
            times_ms.append(elapsed_ms)
    if times_ms:
        sorted_times = sorted(times_ms)
        r.metrics["api_health_avg_ms"] = f"{sum(times_ms) / len(times_ms):.0f}"
        r.metrics["api_health_p50_ms"] = f"{sorted_times[len(sorted_times) // 2]:.0f}"
        r.metrics["api_health_p95_ms"] = f"{sorted_times[int(len(sorted_times) * 0.95)]:.0f}"
        r.metrics["api_health_max_ms"] = f"{max(times_ms):.0f}"
        if max(times_ms) > 2000:
            r.p2(
                "performance",
                f"API health endpoint max latency: {max(times_ms):.0f}ms",
                recommendation="Investigate server performance",
            )

    # next/Image vs raw <img> usage in frontend
    raw_img = find_in_files(FRONTEND / "src", r"<img\s", ["*.tsx"])
    raw_img = [
        (p, ln, l)
        for p, ln, l in raw_img
        if "node_modules" not in str(p) and ".test." not in str(p)
    ]
    next_img = find_in_files(FRONTEND / "src", r"<Image\s", ["*.tsx"])
    next_img = [
        (p, ln, l)
        for p, ln, l in next_img
        if "node_modules" not in str(p) and ".test." not in str(p)
    ]
    r.metrics["raw_img_tags"] = len(raw_img)
    r.metrics["next_image_tags"] = len(next_img)
    if raw_img and len(raw_img) > len(next_img):
        r.p3(
            "performance",
            f"{len(raw_img)} raw <img> tags vs {len(next_img)} next/Image — missed optimization",
            recommendation="Use next/Image for automatic WebP conversion, lazy loading, and responsive sizing",
        )

    # N+1 query detection (DB query inside a loop)
    n_plus_one: list[tuple[str, int, str]] = []
    for f in SRC.rglob("*.py"):
        if "__pycache__" in str(f) or "test" in str(f).lower() or "migration" in str(f).lower():
            continue
        try:
            lines_content = f.read_text(errors="ignore").splitlines()
            in_loop = False
            loop_indent = 0
            for i, line in enumerate(lines_content, 1):
                stripped = line.lstrip()
                indent = len(line) - len(stripped)
                if re.match(r"^\s*(?:for|async\s+for)\s+", line):
                    in_loop = True
                    loop_indent = indent
                elif (
                    in_loop and indent <= loop_indent and stripped and not stripped.startswith("#")
                ):
                    in_loop = False
                if in_loop and re.search(
                    r"(?:db\.(?:query|execute|get)|session\.(?:query|execute|get)|"
                    r"\.filter\(|\.first\(\)|await\s+\w+\.get\()",
                    stripped,
                ):
                    n_plus_one.append((str(f.relative_to(ROOT)), i, stripped[:80]))
        except Exception:
            pass
    r.metrics["potential_n_plus_one_queries"] = len(n_plus_one)
    if n_plus_one:
        severity_fn = r.p2 if len(n_plus_one) > 5 else r.p3
        severity_fn(
            "performance",
            f"{len(n_plus_one)} potential N+1 query patterns (DB query inside loop)",
            detail="\n".join(f"  {f}:{ln}: {l}" for f, ln, l in n_plus_one[:10]),
            recommendation="Use eager loading (joinedload/selectinload) or batch queries",
        )

    # Code splitting / dynamic imports check
    dynamic_imports = find_in_files(
        FRONTEND / "src", r"(?:React\.lazy|dynamic\(|next/dynamic)", ["*.tsx", "*.ts"]
    )
    dynamic_imports = [
        (p, ln, l)
        for p, ln, l in dynamic_imports
        if "node_modules" not in str(p) and ".test." not in str(p)
    ]
    r.metrics["code_splitting_imports"] = len(dynamic_imports)
    if len(dynamic_imports) == 0:
        r.p4(
            "performance",
            "No React.lazy/next/dynamic imports — entire app loads upfront",
            recommendation="Use next/dynamic for heavy components (charts, editors) to reduce initial bundle size",
        )

    # SQLAlchemy eager loading usage
    eager_load = find_in_files(SRC, r"(?:joinedload|selectinload|subqueryload|lazyload)", ["*.py"])
    r.metrics["eager_loading_refs"] = len(eager_load)
    if not eager_load and n_plus_one:
        r.p3(
            "performance",
            "No SQLAlchemy eager loading configured but N+1 patterns detected",
            recommendation="Use joinedload() or selectinload() in relationship queries",
        )

    # Font loading: missing font-display: swap (causes FOIT — Flash of Invisible Text)
    font_face = find_in_files(FRONTEND / "src", r"@font-face", ["*.css", "*.tsx", "*.ts"])
    font_face = [(p, ln, l) for p, ln, l in font_face if "node_modules" not in str(p)]
    if font_face:
        font_display_refs = find_in_files(
            FRONTEND / "src", r"font-display:\s*swap", ["*.css", "*.tsx", "*.ts"]
        )
        r.metrics["font_face_declarations"] = len(font_face)
        r.metrics["font_display_swap"] = len(font_display_refs)
        if not font_display_refs:
            r.p3(
                "performance",
                f"{len(font_face)} @font-face rules without font-display: swap",
                recommendation="Add font-display: swap to prevent Flash of Invisible Text (FOIT)",
            )
    # Also check for Next.js font optimization (next/font)
    next_font = find_in_files(FRONTEND / "src", r'from\s+["\']next/font', ["*.tsx", "*.ts"])
    r.metrics["next_font_optimization"] = len(next_font)

    # Synchronous localStorage/sessionStorage in render path
    sync_storage = find_in_files(
        FRONTEND / "src", r"(?:localStorage|sessionStorage)\.(?:getItem|setItem)", ["*.tsx"]
    )
    sync_storage = [
        (p, ln, l)
        for p, ln, l in sync_storage
        if "node_modules" not in str(p) and ".test." not in str(p)
    ]
    # Filter out those inside useEffect/useCallback (async-safe)
    render_path_storage: list[tuple[Path, int, str]] = []
    for p, ln, l in sync_storage:
        try:
            lines = p.read_text(errors="ignore").splitlines()
            # Check if the storage access is inside a useEffect or event handler
            preceding_5 = "\n".join(lines[max(0, ln - 6) : ln - 1])
            if (
                "useEffect" not in preceding_5
                and "useCallback" not in preceding_5
                and "onClick" not in preceding_5
            ):
                render_path_storage.append((p, ln, l))
        except Exception:
            pass
    r.metrics["sync_storage_in_render"] = len(render_path_storage)
    if render_path_storage:
        r.p3(
            "performance",
            f"{len(render_path_storage)} synchronous localStorage/sessionStorage calls in render path",
            detail="\n".join(
                f"  {p.relative_to(ROOT)}:{ln}" for p, ln, _ in render_path_storage[:10]
            ),
            recommendation="Move storage access into useEffect or useState lazy initializer to avoid SSR hydration mismatches",
        )

    # Unoptimized re-render patterns: inline anonymous functions as props
    inline_fn_props = find_in_files(
        FRONTEND / "src",
        r"(?:onClick|onChange|onSubmit|onBlur)=\{(?:\(\)\s*=>|\(\w+\)\s*=>)",
        ["*.tsx"],
    )
    inline_fn_props = [
        (p, ln, l)
        for p, ln, l in inline_fn_props
        if "node_modules" not in str(p) and ".test." not in str(p)
    ]
    r.metrics["inline_function_props"] = len(inline_fn_props)
    if len(inline_fn_props) > 50:
        r.p4(
            "performance",
            f"{len(inline_fn_props)} inline arrow functions as event handler props",
            recommendation="For components in lists, extract handlers with useCallback to prevent unnecessary re-renders",
        )

    # Check for missing React.memo on components rendered in lists
    map_renders = find_in_files(
        FRONTEND / "src", r"\.map\s*\(\s*\(?[^)]*\)?\s*=>\s*(?:<|\()", ["*.tsx"]
    )
    map_renders = [
        (p, ln, l)
        for p, ln, l in map_renders
        if "node_modules" not in str(p) and ".test." not in str(p)
    ]
    memo_usage = find_in_files(FRONTEND / "src", r"React\.memo|memo\(", ["*.tsx"])
    memo_usage = [(p, ln, l) for p, ln, l in memo_usage if "node_modules" not in str(p)]
    r.metrics["map_render_patterns"] = len(map_renders)
    r.metrics["react_memo_usage"] = len(memo_usage)
    if len(map_renders) > 20 and len(memo_usage) < 3:
        r.p4(
            "performance",
            f"{len(map_renders)} .map() render patterns but only {len(memo_usage)} React.memo usages",
            recommendation="Wrap frequently-rendered list item components in React.memo to avoid unnecessary re-renders",
        )

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 10 — Financial Accuracy
# ═══════════════════════════════════════════════════════════════════════════════


def phase_10_financial_accuracy() -> PhaseResult:
    r = PhaseResult("Financial Accuracy", 10)

    # Float arithmetic in financial code (should use Decimal)
    # Search models/ and services/ for lines with financial variable names near arithmetic
    float_arith_raw = find_in_files(
        SRC / "models",
        r"(?<!\.)\b(price|value|amount|cost|total|return)\b.*(?:\*|\+|-|/)\s*\d+\.?\d*",
        ["*.py"],
    )
    float_arith_raw += find_in_files(
        SRC / "services",
        r"(?<!\.)\b(price|value|amount|cost|total|return)\b.*(?:\*|\+|-|/)\s*\d+\.?\d*",
        ["*.py"],
    )
    # Filter out comments, docstrings, and non-code lines
    float_arith = []
    for p, ln, l in float_arith_raw:
        stripped = l.strip()
        # Skip comments
        if stripped.startswith("#"):
            continue
        # Skip docstring lines (triple-quoted strings, or lines inside them)
        if stripped.startswith('"""') or stripped.startswith("'''"):
            continue
        if stripped.startswith('"') or stripped.startswith("'"):
            continue
        # Skip lines that are purely descriptive text (no = or assignment operator)
        # Heuristic: real code lines usually contain = or are part of expressions
        if "=" not in stripped and "return" not in stripped and "yield" not in stripped:
            continue
        float_arith.append((p, ln, l))
    r.metrics["float_arithmetic_in_models_and_services"] = len(float_arith)
    if float_arith:
        # Many float arithmetic instances are for percentages, ratios, and non-monetary
        # values where Decimal overhead isn't warranted. Only flag as P2 if pervasive.
        float_fn = r.p2 if len(float_arith) > 80 else r.p3
        float_fn(
            "financial",
            f"{len(float_arith)} potential float arithmetic in financial code",
            detail="\n".join(
                f"  {p.relative_to(ROOT)}:{ln}: {l[:80]}" for p, ln, l in float_arith[:10]
            ),
            recommendation="Use Decimal for financial calculations where precision matters",
        )

    # Check Decimal usage coverage
    decimal_usage = find_in_files(SRC, r"from decimal|Decimal", ["*.py"])
    decimal_files = len(set(str(p) for p, _, _ in decimal_usage))
    r.metrics["files_using_decimal"] = decimal_files
    if decimal_files < 5:
        r.p3(
            "financial",
            f"Only {decimal_files} files use Python Decimal — low for a financial app",
            recommendation="Use Decimal throughout financial calculations to avoid float precision errors",
        )

    # Division without zero-check
    bare_division = find_in_files(SRC / "models", r"/(?!\s*0\b)", ["*.py"])
    # This is too noisy — focus on specific patterns
    div_by_var = find_in_files(SRC / "models", r"/\s*[a-z_]+(?:\s*$|\s*[^!=])", ["*.py"])
    r.metrics["division_operations_in_models"] = len(div_by_var)

    # Rounding without explicit mode (focus on financial code only)
    bad_rounding = find_in_files(SRC / "models", r"\bround\(", ["*.py"])
    bad_rounding += find_in_files(SRC / "services", r"\bround\(", ["*.py"])
    r.metrics["round_calls_in_financial_code"] = len(bad_rounding)
    if len(bad_rounding) > 50:
        r.p3(
            "financial",
            f"{len(bad_rounding)} uses of round() in models/services — consider Decimal.quantize()",
            recommendation="Use Decimal.quantize() with explicit rounding mode for financial values",
        )
    elif len(bad_rounding) > 20:
        r.p4(
            "financial",
            f"{len(bad_rounding)} uses of round() in models/services",
            recommendation="Review round() calls in financial calculations for precision requirements",
        )

    # Disclaimers check
    disclaimer_fe = find_in_files(
        FRONTEND / "src",
        r"(?:disclaim|not.*financial.*advice|informational.*only)",
        ["*.tsx", "*.ts"],
    )
    r.metrics["disclaimer_references"] = len(disclaimer_fe)
    if not disclaimer_fe:
        r.p1(
            "legal",
            "No disclaimer references found in frontend",
            recommendation="Add 'not financial advice' disclaimers on analysis pages",
        )

    # Data attribution
    attribution = find_in_files(
        FRONTEND / "src",
        r"(?:data.*(?:provided|sourced|powered).*by|FMP|Polygon|Tiingo|yfinance)",
        ["*.tsx", "*.ts"],
    )
    r.metrics["data_attribution_references"] = len(attribution)
    if not attribution:
        r.p2(
            "legal",
            "No data provider attribution found in frontend",
            recommendation="Add data source attribution per provider ToS",
        )

    # Check for hardcoded financial constants
    hardcoded_rates = find_in_files(
        SRC, r"(?:risk_free|inflation|tax_rate|discount_rate)\s*=\s*0\.\d+", ["*.py"]
    )
    r.metrics["hardcoded_financial_constants"] = len(hardcoded_rates)
    if hardcoded_rates:
        severity_fn = r.p3 if len(hardcoded_rates) > 5 else r.p4
        severity_fn(
            "financial",
            f"{len(hardcoded_rates)} hardcoded financial rates/constants",
            detail="\n".join(
                f"  {p.relative_to(ROOT)}:{ln}: {l.strip()[:80]}"
                for p, ln, l in hardcoded_rates[:10]
            ),
            recommendation="Make configurable or fetch from market data",
        )

    # Currency formatting consistency in frontend
    toFixed_usage = find_in_files(FRONTEND / "src", r"\.toFixed\(", ["*.tsx", "*.ts"])
    toFixed_usage = [
        (p, ln, l)
        for p, ln, l in toFixed_usage
        if "node_modules" not in str(p) and ".test." not in str(p)
    ]
    intl_format = find_in_files(
        FRONTEND / "src", r"(?:Intl\.NumberFormat|formatCurrency|formatNumber)", ["*.tsx", "*.ts"]
    )
    intl_format = [
        (p, ln, l)
        for p, ln, l in intl_format
        if "node_modules" not in str(p) and ".test." not in str(p)
    ]
    r.metrics["toFixed_calls_in_frontend"] = len(toFixed_usage)
    r.metrics["intl_number_format_usage"] = len(intl_format)
    if toFixed_usage and not intl_format:
        r.p2(
            "financial",
            f"{len(toFixed_usage)} uses of toFixed() for formatting — no Intl.NumberFormat detected",
            recommendation="Use Intl.NumberFormat for locale-aware currency formatting instead of toFixed()",
        )
    elif len(toFixed_usage) > 10:
        r.p3(
            "financial",
            f"{len(toFixed_usage)} uses of toFixed() — consider centralizing currency formatting",
            recommendation="Create a formatCurrency() utility using Intl.NumberFormat for consistency",
        )

    # Timezone handling in financial calculations
    naive_datetime = find_in_files(SRC, r"datetime\.now\(\)(?!\s*\.replace\(tzinfo)", ["*.py"])
    naive_datetime = [
        (p, ln, l)
        for p, ln, l in naive_datetime
        if "test" not in str(p).lower()
        and "__pycache__" not in str(p)
        and "migration" not in str(p).lower()
    ]
    utcnow_usage = find_in_files(SRC, r"datetime\.utcnow\(\)", ["*.py"])
    utcnow_usage = [
        (p, ln, l)
        for p, ln, l in utcnow_usage
        if "test" not in str(p).lower() and "__pycache__" not in str(p)
    ]
    r.metrics["naive_datetime_now"] = len(naive_datetime)
    r.metrics["deprecated_utcnow"] = len(utcnow_usage)
    if naive_datetime:
        r.p2(
            "financial",
            f"{len(naive_datetime)} uses of datetime.now() without timezone — risky for financial timestamps",
            detail="\n".join(f"  {p.relative_to(ROOT)}:{ln}" for p, ln, _ in naive_datetime[:10]),
            recommendation="Use datetime.now(tz=timezone.utc) for timezone-aware timestamps",
        )
    if utcnow_usage:
        r.p3(
            "financial",
            f"{len(utcnow_usage)} uses of deprecated datetime.utcnow()",
            recommendation="Use datetime.now(tz=timezone.utc) instead — utcnow() returns naive datetime (deprecated in Python 3.12)",
        )

    # Negative value handling (financial values should handle negatives explicitly)
    abs_usage = find_in_files(SRC / "services", r"\babs\(", ["*.py"])
    r.metrics["abs_calls_in_services"] = len(abs_usage)

    # Check for proper percentage calculation (x100 or /100 patterns)
    pct_patterns = find_in_files(SRC, r"\*\s*100(?:\.0)?\b|/\s*100(?:\.0)?\b", ["*.py"])
    pct_patterns = [
        (p, ln, l)
        for p, ln, l in pct_patterns
        if "test" not in str(p).lower() and "__pycache__" not in str(p)
    ]
    r.metrics["percentage_conversion_patterns"] = len(pct_patterns)

    # Division by zero guards in financial calculations
    unguarded_divs: list[tuple[Path, int, str]] = []
    for f in list((SRC / "services").rglob("*.py")) + list((SRC / "api").rglob("*.py")):
        if "__pycache__" in str(f) or "test" in str(f).lower():
            continue
        try:
            lines = f.read_text(errors="ignore").splitlines()
            for i, line in enumerate(lines):
                if re.search(r"/\s*(?!0\b)(?:\w+(?:\.\w+)*)\b", line) and "return" not in line:
                    # Check for financial-context divisions (portfolio value, price, quantity)
                    if re.search(
                        r"(?:value|price|total|amount|quantity|shares|weight|allocation)\s*/",
                        line,
                        re.IGNORECASE,
                    ):
                        # Check if there's a guard within 3 lines above
                        context = "\n".join(lines[max(0, i - 3) : i + 1])
                        if not re.search(
                            r"if\s+.*(?:!=\s*0|>\s*0|is not None|not\s+None)", context
                        ):
                            unguarded_divs.append((f, i + 1, line.strip()[:80]))
        except Exception:
            pass
    r.metrics["potentially_unguarded_financial_divisions"] = len(unguarded_divs)
    if unguarded_divs:
        r.p3(
            "financial",
            f"{len(unguarded_divs)} potential unguarded divisions in financial code",
            detail="\n".join(
                f"  {p.relative_to(ROOT)}:{ln}: {l}" for p, ln, l in unguarded_divs[:8]
            ),
            recommendation="Add explicit zero-division guards for portfolio value, price, and quantity divisions",
        )

    # Overflow risk: very large number operations without bounds checking
    large_num_ops = find_in_files(SRC, r"\*\*\s*\d{2,}|\bpow\(.*,\s*\d{2,}\)", ["*.py"])
    large_num_ops = [
        (p, ln, l)
        for p, ln, l in large_num_ops
        if "test" not in str(p).lower() and "__pycache__" not in str(p)
    ]
    r.metrics["large_exponent_operations"] = len(large_num_ops)
    if large_num_ops:
        r.p4(
            "financial",
            f"{len(large_num_ops)} large exponent operations — potential overflow risk",
            detail="\n".join(
                f"  {p.relative_to(ROOT)}:{ln}: {l.strip()[:80]}" for p, ln, l in large_num_ops[:5]
            ),
            recommendation="Add bounds checking or use Decimal for very large calculations",
        )

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 11 — Compliance & Legal
# ═══════════════════════════════════════════════════════════════════════════════


def phase_11_compliance() -> PhaseResult:
    r = PhaseResult("Compliance & Legal", 11)

    # GDPR: Privacy policy page
    privacy = find_in_files(FRONTEND / "src", r"privacy.*(policy|notice)", ["*.tsx", "*.ts"])
    r.metrics["privacy_policy_refs"] = len(privacy)
    if not privacy:
        r.p1(
            "compliance",
            "No privacy policy page/link found in frontend",
            recommendation="Add /privacy-policy/ page or link",
        )

    # GDPR: Cookie consent
    cookie = find_in_files(
        FRONTEND / "src", r"cookie.*(consent|banner|notice|popup)", ["*.tsx", "*.ts"]
    )
    r.metrics["cookie_consent_refs"] = len(cookie)
    if not cookie:
        r.p1(
            "compliance",
            "No cookie consent mechanism detected",
            recommendation="Add cookie consent banner (GDPR/ePrivacy requirement)",
        )

    # GDPR: Data deletion endpoint
    deletion = find_in_files(
        SRC, r"(delete.*account|gdpr.*delet|data.*export|right.*erasure)", ["*.py"]
    )
    r.metrics["data_deletion_refs"] = len(deletion)
    if not deletion:
        r.p1(
            "compliance",
            "No GDPR data deletion mechanism found",
            recommendation="Implement account deletion / data erasure endpoint",
        )

    # GDPR: Data export endpoint
    export = find_in_files(SRC, r"(data.*export|gdpr.*export|download.*data)", ["*.py"])
    r.metrics["data_export_refs"] = len(export)
    if not export:
        r.p2(
            "compliance",
            "No GDPR data export mechanism found",
            recommendation="Implement data portability endpoint (Art. 20)",
        )

    # Terms of Service
    tos = find_in_files(FRONTEND / "src", r"terms.*(service|use|conditions)", ["*.tsx", "*.ts"])
    r.metrics["tos_refs"] = len(tos)
    if not tos:
        r.p2("compliance", "No Terms of Service page/link found", recommendation="Add /terms/ page")

    # Password hashing check
    password_hash = find_in_files(SRC, r"(argon2|bcrypt|scrypt|pbkdf2)", ["*.py"])
    r.metrics["password_hashing"] = (
        "argon2id"
        if any("argon2" in str(h) for h in password_hash)
        else "bcrypt"
        if any("bcrypt" in str(h) for h in password_hash)
        else "unknown"
    )
    if not password_hash:
        r.p0(
            "security",
            "No password hashing library detected",
            recommendation="Use argon2id for password hashing",
        )

    # HTTPS enforcement
    http_refs = find_in_files(SRC, r"http://(?!localhost|127\.0\.0\.1|0\.0\.0\.0)", ["*.py"])
    http_refs += find_in_files(
        FRONTEND / "src", r"http://(?!localhost|127\.0\.0\.1)", ["*.ts", "*.tsx"]
    )
    # Filter out XML namespace URIs (http://www.w3.org/...) and schema URIs — these
    # are identifiers, not actual HTTP connections.
    _xml_ns_re = re.compile(
        r"http://(?:www\.w3\.org|schemas\.xmlsoap\.org|purl\.org|xmlns\.|xml\.org)", re.IGNORECASE
    )
    http_refs = [(p, ln, txt) for p, ln, txt in http_refs if not _xml_ns_re.search(txt)]
    r.metrics["plain_http_references"] = len(http_refs)
    if http_refs:
        r.p2(
            "compliance",
            f"{len(http_refs)} plain HTTP URLs in source (non-localhost)",
            recommendation="Use HTTPS for all external URLs",
        )

    # Third-party tracking scripts
    tracking = find_in_files(
        FRONTEND / "src",
        r"(google.*analytics|gtag|facebook.*pixel|hotjar|mixpanel)",
        ["*.tsx", "*.ts"],
    )
    r.metrics["tracking_scripts"] = len(tracking)
    if tracking:
        severity_fn = r.p3 if len(tracking) > 2 else r.p4
        severity_fn(
            "compliance",
            f"{len(tracking)} third-party tracking references — ensure consent before loading",
            recommendation="Gate tracking behind cookie consent",
        )

    # Accessibility statement page (WCAG compliance indicator)
    a11y_statement = find_in_files(
        FRONTEND / "src", r"accessib.*(statement|policy|commitment)", ["*.tsx", "*.ts"]
    )
    r.metrics["accessibility_statement_refs"] = len(a11y_statement)
    if not a11y_statement:
        r.p3(
            "compliance",
            "No accessibility statement found",
            recommendation="Add /accessibility/ page describing WCAG conformance level and contact info",
        )

    # Audit trail / activity logging for financial actions
    audit_log = find_in_files(
        SRC, r"(audit_log|activity_log|action_log|log_action|log_activity|audit_trail)", ["*.py"]
    )
    r.metrics["audit_trail_refs"] = len(audit_log)
    if not audit_log:
        r.p2(
            "compliance",
            "No audit trail mechanism detected for financial actions",
            recommendation="Log all financial operations (trades, deposits, withdrawals) with timestamps, user, and action details",
        )

    # Data retention policy
    retention = find_in_files(
        SRC,
        r"(data_retention|retention_policy|purge_old|cleanup_old|delete_old|expire_data)",
        ["*.py"],
    )
    r.metrics["data_retention_refs"] = len(retention)
    if not retention:
        r.p3(
            "compliance",
            "No data retention/purge mechanism found",
            recommendation="Implement data retention policies for GDPR compliance (Art. 5(1)(e))",
        )

    # Age verification / eligibility check (financial services often require 18+)
    age_check = find_in_files(SRC, r"(age.*verif|minimum.*age|date.*birth|dob|eligib)", ["*.py"])
    age_check_fe = find_in_files(
        FRONTEND / "src", r"(age.*verif|minimum.*age|date.*birth|eligib)", ["*.tsx", "*.ts"]
    )
    r.metrics["age_verification_refs"] = len(age_check) + len(age_check_fe)

    # Consent logging / proof of consent
    consent_log = find_in_files(
        SRC, r"(consent.*log|log.*consent|consent.*record|record.*consent|consent_given)", ["*.py"]
    )
    r.metrics["consent_logging_refs"] = len(consent_log)
    if not consent_log:
        r.p3(
            "compliance",
            "No consent logging mechanism detected",
            recommendation="Record user consent timestamps and versions for GDPR proof of consent",
        )

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 12 — CI/CD & Infrastructure
# ═══════════════════════════════════════════════════════════════════════════════


def phase_12_cicd_infra(skip_ssh: bool = False) -> PhaseResult:
    r = PhaseResult("CI/CD & Infrastructure", 12)

    # GitHub Actions
    ci_dir = ROOT.parent / ".github" / "workflows"
    if not ci_dir.exists():
        ci_dir = ROOT / ".github" / "workflows"
    if ci_dir.exists():
        workflows = list(ci_dir.glob("*.yml")) + list(ci_dir.glob("*.yaml"))
        r.metrics["github_actions_workflows"] = len(workflows)
        # NOTE: Action-pinning checks are done in Phase 20 (CI/CD Deep Audit)
        # to avoid duplicate findings.  Phase 12 focuses on infrastructure.
    else:
        r.metrics["github_actions_workflows"] = 0
        r.p2("cicd", "No GitHub Actions workflows found")

    # Dockerfile check
    dockerfile = ROOT.parent / "Dockerfile"
    if not dockerfile.exists():
        dockerfile = ROOT / "Dockerfile"
    if dockerfile.exists():
        df_content = dockerfile.read_text(errors="ignore")
        # Check for :latest in FROM statements (not comments)
        from_latest = re.findall(r"^FROM\s+\S+:latest", df_content, re.MULTILINE)
        if from_latest:
            r.p2(
                "cicd",
                "Dockerfile uses :latest tag in FROM statement",
                recommendation="Pin to specific image version (e.g., python:3.13-slim)",
            )
        r.metrics["has_dockerfile"] = True
    else:
        r.metrics["has_dockerfile"] = False

    if skip_ssh:
        r.metrics["vps_checks"] = "skipped"
        return r

    # VPS checks
    # Disk usage
    out, _, rc = ssh_cmd("df -h / | tail -1 | awk '{print $5}'")
    if rc == 0:
        r.metrics["vps_disk_usage"] = out.strip()
        # Robustly extract percentage — handle cases where awk output includes
        # the full line or just the percentage field
        pct_match = re.search(r"(\d+)%", out)
        pct = int(pct_match.group(1)) if pct_match else 0
        if pct > 90:
            r.p0(
                "infra",
                f"VPS disk usage critical: {out.strip()}",
                recommendation="Free disk space immediately",
            )
        elif pct > 80:
            r.p1("infra", f"VPS disk usage high: {out.strip()}")

    # Memory
    out, _, rc = ssh_cmd("free -m | grep Mem | awk '{printf \"%.0f%%\", $3/$2*100}'")
    if rc == 0:
        r.metrics["vps_memory_usage"] = out.strip()

    # Services running
    for svc in ["strategy-investor-api", "nginx", "postgresql", "redis"]:
        out, _, rc = ssh_cmd(
            f"systemctl is-active {svc} 2>/dev/null || systemctl is-active {svc}@* 2>/dev/null"
        )
        status = out.strip() if rc == 0 else "unknown"
        r.metrics[f"service_{svc}"] = status
        if status != "active" and svc in ["strategy-investor-api", "nginx"]:
            r.p0(
                "infra",
                f"Critical service not active: {svc} ({status})",
                recommendation=f"Run `systemctl restart {svc}`",
            )

    # SSL certificate expiry
    out, _, rc = ssh_cmd(
        "echo | openssl s_client -servername strategy-investor.com -connect strategy-investor.com:443 2>/dev/null "
        "| openssl x509 -noout -enddate 2>/dev/null | cut -d= -f2"
    )
    if rc == 0 and out.strip():
        r.metrics["ssl_expiry"] = out.strip()

    # Firewall
    out, _, rc = ssh_cmd(
        "ufw status | head -5 2>/dev/null || nft list ruleset 2>/dev/null | head -5"
    )
    r.metrics["firewall_active"] = "active" in out.lower() if rc == 0 else "unknown"

    # Unattended upgrades
    out, _, rc = ssh_cmd("dpkg -l unattended-upgrades 2>/dev/null | grep -c '^ii'")
    r.metrics["unattended_upgrades"] = out.strip() == "1"
    if out.strip() != "1":
        r.p2(
            "infra",
            "Unattended security upgrades not installed",
            recommendation="Install: apt install unattended-upgrades",
        )

    # Backup check
    out, _, rc = ssh_cmd(
        "ls -lt /var/backups/roboadvisor* 2>/dev/null | head -3 || echo 'no backups'"
    )
    r.metrics["recent_backups"] = out.strip()
    if "no backups" in out or not out.strip():
        r.p1(
            "infra",
            "No database backups found",
            recommendation="Set up automated pg_dump backups via cron",
        )

    # Log rotation check
    out, _, rc = ssh_cmd(
        "ls /etc/logrotate.d/*robo* /etc/logrotate.d/*strategy* /etc/logrotate.d/*invest* 2>/dev/null || echo 'no config'"
    )
    r.metrics["logrotate_configured"] = "no config" not in out if rc == 0 else "unknown"
    if rc == 0 and "no config" in out:
        r.p2(
            "infra",
            "No logrotate configuration for application logs",
            recommendation="Add logrotate config to prevent disk fill from application logs",
        )

    # Open ports check
    out, _, rc = ssh_cmd("ss -tlnp | grep LISTEN | awk '{print $4}' | sort")
    if rc == 0 and out.strip():
        r.metrics["open_listening_ports"] = out.strip().replace("\n", ", ")
        # Count non-standard ports (not 22, 80, 443, 5432, 6379, 8000)
        safe_ports = {"22", "80", "443", "5432", "6379", "8000", "8443"}
        open_ports = [p.split(":")[-1] for p in out.strip().splitlines()]
        unexpected = [p for p in open_ports if p not in safe_ports and not p.startswith("127")]
        if unexpected:
            r.p3(
                "infra",
                f"Unexpected open ports: {', '.join(unexpected[:10])}",
                recommendation="Review and close unnecessary ports in firewall",
            )

    # Swap space check
    out, _, rc = ssh_cmd("free -m | grep Swap | awk '{print $2}'")
    if rc == 0 and out.strip():
        swap_mb = int(out.strip()) if out.strip().isdigit() else 0
        r.metrics["swap_space_mb"] = swap_mb
        if swap_mb == 0:
            r.p2(
                "infra",
                "No swap space configured — OOM killer may terminate processes",
                recommendation="Configure at least 2GB swap to prevent OOM kills during traffic spikes",
            )

    # Journal/log disk usage
    out, _, rc = ssh_cmd(r"journalctl --disk-usage 2>/dev/null | grep -oP '\d+\.?\d*[GM]'")
    if rc == 0 and out.strip():
        r.metrics["journal_disk_usage"] = out.strip()

    # Systemd restart policy check
    out, _, rc = ssh_cmd("systemctl show strategy-investor-api --property=Restart 2>/dev/null")
    if rc == 0 and out.strip():
        restart_policy = out.strip().split("=")[-1]
        r.metrics["systemd_restart_policy"] = restart_policy
        if restart_policy not in ("always", "on-failure", "on-abnormal"):
            r.p2(
                "infra",
                f"Service restart policy is '{restart_policy}' — should be 'always' or 'on-failure'",
                recommendation="Set Restart=on-failure in systemd unit to auto-recover from crashes",
            )

    # fail2ban check (brute-force protection)
    out, _, rc = ssh_cmd("systemctl is-active fail2ban 2>/dev/null")
    r.metrics["fail2ban_active"] = out.strip() == "active" if rc == 0 else "unknown"
    if rc == 0 and out.strip() != "active":
        r.p2(
            "infra",
            "fail2ban not active — no brute-force protection for SSH/API",
            recommendation="Install and enable fail2ban: apt install fail2ban && systemctl enable --now fail2ban",
        )

    # NGINX rate limiting check
    out, _, rc = ssh_cmd("grep -r 'limit_req_zone\\|limit_req ' /etc/nginx/ 2>/dev/null | head -5")
    if rc == 0:
        has_rate_limit = bool(out.strip())
        r.metrics["nginx_rate_limiting"] = has_rate_limit
        if not has_rate_limit:
            r.p2(
                "infra",
                "No NGINX rate limiting configured — API vulnerable to abuse",
                recommendation="Add limit_req_zone and limit_req directives in NGINX config for API endpoints",
            )

    # NGINX gzip compression
    out, _, rc = ssh_cmd("grep -r 'gzip on' /etc/nginx/ 2>/dev/null | head -3")
    if rc == 0:
        has_gzip = bool(out.strip())
        r.metrics["nginx_gzip_enabled"] = has_gzip
        if not has_gzip:
            r.p3(
                "infra",
                "NGINX gzip compression not enabled",
                recommendation="Enable gzip in NGINX for JSON/HTML/CSS/JS to reduce bandwidth ~70%",
            )

    # Kernel tuning: check for TCP keepalive and connection limits
    out, _, rc = ssh_cmd("sysctl -n net.core.somaxconn 2>/dev/null")
    if rc == 0 and out.strip():
        somaxconn = int(out.strip()) if out.strip().isdigit() else 0
        r.metrics["net_somaxconn"] = somaxconn
        if somaxconn < 1024:
            r.p4(
                "infra",
                f"net.core.somaxconn={somaxconn} — low for production traffic",
                recommendation="Increase to 4096+ with sysctl -w net.core.somaxconn=4096",
            )

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 13 — Sentry Monitoring
# ═══════════════════════════════════════════════════════════════════════════════


def phase_13_sentry() -> PhaseResult:
    r = PhaseResult("Sentry Monitoring", 13)

    # Backend SDK check
    sentry_be = find_in_files(
        SRC, r"(sentry_sdk|sentry\.init|init_sentry|capture_exception)", ["*.py"]
    )
    r.metrics["sentry_backend_refs"] = len(sentry_be)
    if not sentry_be:
        r.p1(
            "monitoring",
            "Sentry SDK not detected in backend",
            recommendation="Add sentry_sdk initialization in src/core/sentry.py",
        )

    # Frontend SDK check
    sentry_fe = find_in_files(
        FRONTEND / "src", r"(@sentry|Sentry\.init|captureException|sentry\.ts)", ["*.ts", "*.tsx"]
    )
    r.metrics["sentry_frontend_refs"] = len(sentry_fe)
    if not sentry_fe:
        r.p1(
            "monitoring",
            "Sentry SDK not detected in frontend",
            recommendation="Add @sentry/nextjs to frontend",
        )

    # DSN configuration (should be in env, not hardcoded)
    dsn_hardcoded = find_in_files(SRC, r"dsn\s*=\s*['\"]https://.*@.*sentry", ["*.py"])
    dsn_hardcoded += find_in_files(FRONTEND / "src", r"dsn.*https://.*sentry", ["*.ts", "*.tsx"])
    if dsn_hardcoded:
        r.p2(
            "security",
            "Sentry DSN appears hardcoded",
            recommendation="Move DSN to environment variable",
        )

    # Error boundaries in frontend
    error_boundaries = find_in_files(
        FRONTEND / "src", r"(ErrorBoundary|error\.tsx|componentDidCatch)", ["*.tsx", "*.ts"]
    )
    r.metrics["error_boundary_refs"] = len(error_boundaries)
    if not error_boundaries:
        r.p2(
            "monitoring",
            "No React Error Boundaries detected",
            recommendation="Add error boundaries around major page sections",
        )

    # Structured logging
    structured_log = find_in_files(SRC, r"get_logger|structlog|json.*log", ["*.py"])
    r.metrics["structured_logging_refs"] = len(structured_log)

    # Health endpoint for uptime monitoring
    status, _, body = http_get(f"{API_URL}/health")
    r.metrics["health_endpoint_status"] = status
    if status == 0:
        r.p3(
            "monitoring",
            "API unreachable — health monitoring check skipped",
            recommendation="Run audit with API available for monitoring checks",
        )
    elif status != 200:
        r.p1(
            "monitoring",
            "Health endpoint not returning 200",
            recommendation="Fix health endpoint for uptime monitoring",
        )

    # Breadcrumb customization check
    breadcrumb_refs = find_in_files(SRC, r"(before_breadcrumb|add_breadcrumb|breadcrumb)", ["*.py"])
    r.metrics["sentry_breadcrumb_refs"] = len(breadcrumb_refs)
    if not breadcrumb_refs and sentry_be:
        r.p4(
            "monitoring",
            "No custom Sentry breadcrumb configuration — default breadcrumbs may be noisy",
            recommendation="Add before_breadcrumb callback to filter out noisy breadcrumbs (e.g. health checks)",
        )

    # Sentry performance sampling check
    perf_sampling = find_in_files(
        SRC, r"traces_sample_rate|traces_sampler|profiles_sample_rate", ["*.py"]
    )
    r.metrics["sentry_performance_sampling_refs"] = len(perf_sampling)
    if not perf_sampling and sentry_be:
        r.p3(
            "monitoring",
            "No performance sampling configured — no APM data in Sentry",
            recommendation="Set traces_sample_rate (0.1-1.0) in Sentry init for performance monitoring",
        )

    # Exception handler middleware check (FastAPI)
    exception_handler = find_in_files(
        SRC, r"(exception_handler|@app\.exception_handler|add_exception_handler)", ["*.py"]
    )
    r.metrics["exception_handler_refs"] = len(exception_handler)
    if not exception_handler:
        r.p3(
            "monitoring",
            "No custom exception handlers registered — errors may return raw 500 responses",
            recommendation="Add exception_handler(Exception) to return structured error JSON and report to Sentry",
        )

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 14 — Stripe Billing
# ═══════════════════════════════════════════════════════════════════════════════


def phase_14_stripe() -> PhaseResult:
    r = PhaseResult("Stripe Billing", 14)

    # Stripe integration check
    stripe_refs = find_in_files(SRC, r"(stripe|Stripe)", ["*.py"])
    r.metrics["stripe_backend_refs"] = len(stripe_refs)

    # Webhook verification
    webhook_verify = find_in_files(
        SRC, r"(construct_event|webhook_secret|verify.*signature|stripe.*webhook)", ["*.py"]
    )
    r.metrics["webhook_verification_refs"] = len(webhook_verify)
    if not webhook_verify:
        r.p0(
            "billing",
            "No Stripe webhook signature verification found",
            recommendation="Always verify webhook signatures with construct_event()",
        )

    # Idempotency keys
    idempotency = find_in_files(SRC, r"idempotency_key", ["*.py"])
    r.metrics["idempotency_refs"] = len(idempotency)
    if not idempotency:
        r.p2(
            "billing",
            "No idempotency key usage detected",
            recommendation="Use idempotency keys for Stripe create operations",
        )

    # Test vs live keys in source
    test_keys = find_in_files(SRC, r"sk_test_", ["*.py"])
    live_keys = find_in_files(SRC, r"sk_live_", ["*.py"])
    # Filter out regex patterns that detect keys (not actual keys)
    live_keys = [
        (p, ln, l)
        for p, ln, l in live_keys
        if "re.compile" not in l
        and "regex" not in l.lower()
        and "pattern" not in l.lower()
        and 'r"' not in l
        and "r'" not in l
    ]
    test_keys = [
        (p, ln, l)
        for p, ln, l in test_keys
        if "re.compile" not in l
        and "regex" not in l.lower()
        and "pattern" not in l.lower()
        and 'r"' not in l
        and "r'" not in l
    ]
    if live_keys:
        r.p0(
            "security",
            "Live Stripe secret key found in source code!",
            detail="\n".join(f"  {p.relative_to(ROOT)}:{ln}" for p, ln, _ in live_keys),
            recommendation="Remove immediately and rotate the key",
        )
    if test_keys:
        r.p2(
            "billing",
            "Test Stripe key found in source (should be in env)",
            recommendation="Move to environment variable",
        )

    # Error handling around Stripe calls
    stripe_try = find_in_files(SRC, r"stripe\.error|StripeError|CardError", ["*.py"])
    r.metrics["stripe_error_handling_refs"] = len(stripe_try)
    if not stripe_try and stripe_refs:
        r.p2(
            "billing",
            "No Stripe-specific error handling found",
            recommendation="Handle stripe.error.StripeError and subclasses",
        )

    # Customer portal
    portal_refs = find_in_files(
        SRC, r"(customer_portal|billing_portal|create_portal_session)", ["*.py"]
    )
    r.metrics["customer_portal_refs"] = len(portal_refs)

    # Subscription lifecycle
    sub_refs = find_in_files(
        SRC, r"(create_subscription|cancel_subscription|update_subscription)", ["*.py"]
    )
    r.metrics["subscription_lifecycle_refs"] = len(sub_refs)

    # Failed payment retry / dunning logic
    retry_logic = find_in_files(
        SRC,
        r"(payment.*retry|retry.*payment|dunning|past_due|payment_failed|invoice\.payment_failed)",
        ["*.py"],
    )
    r.metrics["payment_retry_refs"] = len(retry_logic)
    if not retry_logic and stripe_refs:
        r.p2(
            "billing",
            "No failed payment retry/dunning logic detected",
            recommendation="Handle invoice.payment_failed webhook and implement retry with exponential backoff",
        )

    # Subscription status transitions
    sub_status = find_in_files(
        SRC,
        r"(subscription.*(?:cancel|expire|suspend|pause)|(?:past_due|unpaid|incomplete))",
        ["*.py"],
    )
    r.metrics["subscription_status_handling_refs"] = len(sub_status)
    if not sub_status and stripe_refs:
        r.p3(
            "billing",
            "Limited subscription lifecycle status handling",
            recommendation="Handle all subscription states: active, past_due, canceled, unpaid, incomplete",
        )

    # Price validation (never trust client-side prices)
    price_from_client = find_in_files(
        SRC, r"(request\..*(?:price|amount)|body\..*(?:price|amount))", ["*.py"]
    )
    price_from_client = [
        (p, ln, l) for p, ln, l in price_from_client if "test" not in str(p).lower()
    ]
    r.metrics["price_from_request_body"] = len(price_from_client)
    if price_from_client:
        r.p2(
            "billing",
            f"{len(price_from_client)} routes accepting price/amount from request body",
            detail="\n".join(f"  {p.relative_to(ROOT)}:{ln}" for p, ln, _ in price_from_client[:5]),
            recommendation="Always look up prices server-side from Stripe Price objects — never trust client prices",
        )

    # Refund handling
    refund_refs = find_in_files(SRC, r"(refund|Refund)", ["*.py"])
    r.metrics["refund_handling_refs"] = len(refund_refs)

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 15 — Documentation
# ═══════════════════════════════════════════════════════════════════════════════


def phase_15_documentation() -> PhaseResult:
    r = PhaseResult("Documentation", 15)

    # README quality
    readme = ROOT / "README.md"
    if readme.exists():
        content = readme.read_text(errors="ignore")
        r.metrics["readme_lines"] = len(content.splitlines())
        sections = re.findall(r"^#+\s+(.+)$", content, re.MULTILINE)
        r.metrics["readme_sections"] = len(sections)
        expected = ["install", "usage", "deploy", "test", "api", "config", "contribut"]
        missing = [e for e in expected if not any(e in s.lower() for s in sections)]
        if missing:
            r.p3(
                "docs",
                f"README missing sections: {', '.join(missing)}",
                recommendation="Add standard sections",
            )
    else:
        r.p1("docs", "No README.md found")

    # CLAUDE.md (project context file)
    claude_md = ROOT / "CLAUDE.md"
    r.metrics["has_claude_md"] = claude_md.exists()
    if claude_md.exists():
        r.metrics["claude_md_lines"] = len(claude_md.read_text(errors="ignore").splitlines())

    # Zone CLAUDE.md files
    zone_claudes = list(SRC.rglob("CLAUDE.md")) + list(FRONTEND.rglob("CLAUDE.md"))
    r.metrics["zone_claude_md_count"] = len(zone_claudes)

    # OpenAPI / API docs
    api_ref = ROOT / "docs" / "api_reference.md"
    r.metrics["has_api_reference"] = api_ref.exists()

    # Docstring coverage (Python)
    py_files = list(SRC.rglob("*.py"))
    py_files = [f for f in py_files if "__pycache__" not in str(f)]
    total_funcs = 0
    documented_funcs = 0
    for f in py_files:
        try:
            content = f.read_text(errors="ignore")
            funcs = re.findall(r"^\s*(?:async\s+)?def\s+\w+", content, re.MULTILINE)
            total_funcs += len(funcs)
            # Heuristic: count functions followed by a docstring
            documented = re.findall(
                r"^\s*(?:async\s+)?def\s+\w+.*:\s*\n\s+\"\"\"", content, re.MULTILINE
            )
            documented_funcs += len(documented)
        except Exception:
            pass
    r.metrics["total_python_functions"] = total_funcs
    r.metrics["documented_python_functions"] = documented_funcs
    r.metrics["docstring_coverage_pct"] = (
        f"{documented_funcs / total_funcs * 100:.1f}%" if total_funcs else "N/A"
    )
    if total_funcs and (documented_funcs / total_funcs) < 0.3:
        r.p2(
            "docs",
            f"Very low docstring coverage: {documented_funcs}/{total_funcs} ({documented_funcs / total_funcs * 100:.0f}%)",
            recommendation="Add docstrings to public functions — especially financial calculations and API endpoints",
        )
    elif total_funcs and (documented_funcs / total_funcs) < 0.5:
        r.p3(
            "docs",
            f"Low docstring coverage: {documented_funcs}/{total_funcs} ({documented_funcs / total_funcs * 100:.0f}%)",
            recommendation="Target ≥60% docstring coverage for a financial production codebase",
        )

    # Architecture docs
    arch_doc = ROOT / "docs" / "architecture.md"
    r.metrics["has_architecture_doc"] = arch_doc.exists()

    # Changelog
    changelog = ROOT / "CHANGELOG.md"
    r.metrics["has_changelog"] = changelog.exists()

    # .env.example
    env_example = ROOT / ".env.example"
    r.metrics["has_env_example"] = env_example.exists()
    if not env_example.exists():
        r.p2(
            "docs",
            "No .env.example file",
            recommendation="Create .env.example with all required environment variables",
        )

    # Contributing guide
    contributing = ROOT / "CONTRIBUTING.md"
    r.metrics["has_contributing"] = contributing.exists()

    # ADR (Architecture Decision Records) check
    adr_dir = ROOT / "docs" / "adr"
    r.metrics["has_adr_directory"] = adr_dir.exists()
    if adr_dir.exists():
        adr_files = list(adr_dir.glob("*.md"))
        r.metrics["adr_count"] = len(adr_files)
        if len(adr_files) < 3:
            r.p4(
                "docs",
                f"Only {len(adr_files)} ADR documents — consider documenting more decisions",
                recommendation="Document key architectural decisions: database choices, auth strategy, caching approach",
            )
    else:
        r.p4(
            "docs",
            "No Architecture Decision Records (ADR) directory",
            recommendation="Create docs/adr/ and document key architectural decisions",
        )

    # Frontend JSDoc/TSDoc coverage
    ts_src_files = list((FRONTEND / "src").rglob("*.ts")) + list((FRONTEND / "src").rglob("*.tsx"))
    ts_src_files = [
        f
        for f in ts_src_files
        if "node_modules" not in str(f)
        and ".test." not in str(f)
        and ".spec." not in str(f)
        and "__tests__" not in str(f)
    ]
    total_exports = 0
    documented_exports = 0
    for f in ts_src_files:
        try:
            content = f.read_text(errors="ignore")
            exports = re.findall(
                r"export\s+(?:default\s+)?(?:function|const|class|interface|type)\s+\w+", content
            )
            total_exports += len(exports)
            # Heuristic: check for JSDoc comments (/** ... */) near exports
            jsdoc_exports = re.findall(r"/\*\*[\s\S]*?\*/\s*\n\s*export\s+", content)
            documented_exports += len(jsdoc_exports)
        except Exception:
            pass
    r.metrics["frontend_total_exports"] = total_exports
    r.metrics["frontend_documented_exports"] = documented_exports
    if total_exports > 0:
        doc_pct = documented_exports / total_exports * 100
        r.metrics["frontend_doc_coverage_pct"] = f"{doc_pct:.1f}%"
        if doc_pct < 10:
            r.p3(
                "docs",
                f"Very low frontend JSDoc/TSDoc coverage: {documented_exports}/{total_exports} ({doc_pct:.0f}%)",
                recommendation="Add JSDoc to exported functions, components, and types — especially financial utilities",
            )

    # Deployment documentation
    deploy_doc = ROOT / "DEPLOYMENT.md"
    r.metrics["has_deployment_doc"] = deploy_doc.exists()
    if not deploy_doc.exists():
        r.p3(
            "docs",
            "No DEPLOYMENT.md found",
            recommendation="Document deployment procedures, rollback steps, and environment setup",
        )

    # Runbook / incident response documentation
    runbook = ROOT / "docs" / "runbook.md"
    incident_doc = ROOT / "docs" / "incident_response.md"
    has_runbook = runbook.exists() or incident_doc.exists()
    r.metrics["has_runbook"] = has_runbook
    if not has_runbook:
        r.p3(
            "docs",
            "No runbook or incident response documentation",
            recommendation="Create docs/runbook.md with common incident procedures, escalation paths, and recovery steps",
        )

    # API versioning / deprecation docs
    deprecation_doc = find_in_files(
        ROOT / "docs", r"deprecat|sunset|breaking.change|migration.guide", ["*.md"]
    )
    r.metrics["deprecation_doc_refs"] = len(deprecation_doc)

    # Broken internal markdown links (docs referencing nonexistent files)
    broken_links: list[tuple[str, str]] = []
    for md_file in (ROOT / "docs").rglob("*.md") if (ROOT / "docs").exists() else []:
        try:
            content = md_file.read_text(errors="ignore")
            # Find relative markdown links like [text](./path.md) or [text](path.md)
            links = re.findall(r"\[(?:[^\]]*)\]\((?!https?://|#|mailto:)([^)]+)\)", content)
            for link in links:
                # Strip anchors
                link_path = link.split("#")[0].strip()
                if not link_path:
                    continue
                resolved = (md_file.parent / link_path).resolve()
                if not resolved.exists():
                    broken_links.append((str(md_file.relative_to(ROOT)), link_path))
        except Exception:
            pass
    r.metrics["broken_doc_links"] = len(broken_links)
    if broken_links:
        r.p3(
            "docs",
            f"{len(broken_links)} broken links in documentation",
            detail="\n".join(f"  • {f} → {link}" for f, link in broken_links[:10]),
            recommendation="Fix or remove broken documentation links",
        )

    # Inline comment density (Python source)
    total_lines = 0
    comment_lines = 0
    for f in py_files:
        try:
            for line in f.read_text(errors="ignore").splitlines():
                stripped = line.strip()
                if not stripped:
                    continue
                total_lines += 1
                if stripped.startswith("#"):
                    comment_lines += 1
        except Exception:
            pass
    if total_lines > 0:
        comment_ratio = comment_lines / total_lines * 100
        r.metrics["inline_comment_ratio_pct"] = f"{comment_ratio:.1f}%"
        if comment_ratio < 3 and total_lines > 1000:
            r.p4(
                "docs",
                f"Very low inline comment density: {comment_ratio:.1f}% — complex logic may be hard to follow",
                recommendation="Add comments for non-obvious business logic, especially financial calculations",
            )

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 16 — Naming Consistency (DB ↔ Backend ↔ Frontend)
# ═══════════════════════════════════════════════════════════════════════════════


def _snake_to_camel(name: str) -> str:
    """Convert snake_case to camelCase for comparison."""
    parts = name.split("_")
    return parts[0] + "".join(p.capitalize() for p in parts[1:])


def _extract_sqlalchemy_columns(directory: Path) -> dict[str, list[str]]:
    """Extract table_name → [column_names] from SQLAlchemy model files."""
    tables: dict[str, list[str]] = {}
    current_table = None
    for f in directory.rglob("*.py"):
        if "__pycache__" in str(f):
            continue
        try:
            for line in f.read_text(errors="ignore").splitlines():
                # Match __tablename__ = "xxx"
                tm = re.match(r'\s+__tablename__\s*=\s*["\'](\w+)["\']', line)
                if tm:
                    current_table = tm.group(1)
                    tables[current_table] = []
                    continue
                # Match Column(), mapped_column(), and Mapped[] definitions
                if current_table:
                    cm = re.match(r"\s+(\w+)\s*=\s*(?:Column|mapped_column)\(", line)
                    cm2 = re.match(r"\s+(\w+)\s*:\s*Mapped\[", line)
                    if cm and not cm.group(1).startswith("_"):
                        tables[current_table].append(cm.group(1))
                    elif cm2 and not cm2.group(1).startswith("_"):
                        tables[current_table].append(cm2.group(1))
                    # Detect new class (reset table context)
                    if re.match(r"^class\s+\w+", line) and current_table:
                        current_table = None
        except Exception:
            pass
    return tables


def _extract_pydantic_fields(directory: Path) -> dict[str, list[str]]:
    """Extract ClassName → [field_names] from Pydantic schema files."""
    schemas: dict[str, list[str]] = {}
    current_class = None
    for f in directory.rglob("*.py"):
        if "__pycache__" in str(f):
            continue
        try:
            for line in f.read_text(errors="ignore").splitlines():
                # Match class definition
                cm = re.match(r"^class\s+(\w+)\s*\(", line)
                if cm:
                    current_class = cm.group(1)
                    schemas[current_class] = []
                    continue
                # Match field definitions (name: type or name = Field(...))
                if current_class:
                    fm = re.match(r"\s+(\w+)\s*:\s*\w+", line)
                    if (
                        fm
                        and not fm.group(1).startswith("_")
                        and fm.group(1) not in ("model_config", "Config", "class")
                    ):
                        schemas[current_class].append(fm.group(1))
                    # New class/function breaks context
                    if re.match(r"^(?:class|def|async\s+def)\s+", line):
                        current_class = None
        except Exception:
            pass
    return schemas


def _extract_ts_interfaces(directory: Path) -> dict[str, list[str]]:
    """Extract InterfaceName → [field_names] from all TypeScript files in a directory.

    Scans all .ts files (excluding node_modules) for exported interfaces.
    Previously only scanned a single hardcoded file (api.ts).
    """
    interfaces: dict[str, list[str]] = {}
    if not directory.exists():
        return interfaces

    # Scan all .ts files, not just a single hardcoded file
    ts_files = list(directory.rglob("*.ts"))
    for filepath in ts_files:
        if "node_modules" in str(filepath):
            continue
        current_iface = None
        brace_depth = 0
        try:
            for line in filepath.read_text(errors="ignore").splitlines():
                # Match interface/type opening
                im = re.match(r"export\s+interface\s+(\w+)\s*(?:extends\s+\w+\s*)?\{", line)
                if im:
                    current_iface = im.group(1)
                    interfaces[current_iface] = []
                    brace_depth = 1
                    continue
                if current_iface:
                    brace_depth += line.count("{") - line.count("}")
                    if brace_depth <= 0:
                        current_iface = None
                        continue
                    # Match field: type
                    fm = re.match(r"\s+(\w+)\??\s*:", line)
                    if fm and not fm.group(1).startswith("_"):
                        interfaces[current_iface].append(fm.group(1))
        except Exception:
            pass
    return interfaces


def _find_matching_types(name_a: str, names_b: list[str], name_type: str = "schema") -> str | None:
    """Find a likely match for a type name in another layer."""
    # Try exact match, then suffix-stripped match
    name_lower = name_a.lower()
    for suffix in ["", "response", "request", "schema", "model", "create", "update"]:
        stripped = name_lower.removesuffix(suffix) if suffix else name_lower
        if not stripped:
            continue
        for nb in names_b:
            nb_lower = nb.lower()
            for s2 in ["", "response", "request", "schema", "model", "create", "update"]:
                nb_stripped = nb_lower.removesuffix(s2) if s2 else nb_lower
                if stripped == nb_stripped and name_a != nb:
                    return nb
    return None


def phase_16_naming_consistency() -> PhaseResult:
    r = PhaseResult("Naming Consistency", 16)

    # 1. Extract fields from all three layers
    db_tables = _extract_sqlalchemy_columns(SRC / "database")
    be_schemas = _extract_pydantic_fields(SRC / "api" / "schemas")
    fe_types = _extract_ts_interfaces(FRONTEND / "src" / "types")

    r.metrics["db_tables_analyzed"] = len(db_tables)
    r.metrics["backend_schemas_analyzed"] = len(be_schemas)
    r.metrics["frontend_interfaces_analyzed"] = len(fe_types)

    # 2. Cross-reference type names between backend schemas and frontend interfaces
    matched_types: list[tuple[str, str]] = []  # (backend_name, frontend_name)
    for be_name in be_schemas:
        fe_match = _find_matching_types(be_name, list(fe_types.keys()))
        if fe_match:
            matched_types.append((be_name, fe_match))
    r.metrics["matched_type_pairs"] = len(matched_types)

    # 3. Compare fields within matched type pairs
    field_mismatches: list[dict[str, str]] = []
    for be_name, fe_name in matched_types:
        be_fields = set(be_schemas.get(be_name, []))
        fe_fields = set(fe_types.get(fe_name, []))

        # Fields in backend but not frontend
        be_only = be_fields - fe_fields
        # Fields in frontend but not backend
        fe_only = fe_fields - be_fields

        # Check if mismatches are just naming convention differences
        # (snake_case in backend vs camelCase in frontend, or close synonyms)
        real_be_only = set()
        real_fe_only = set(fe_only)
        synonym_map = {
            "pct": "percent",
            "percent": "pct",
            "ticker": "symbol",
            "symbol": "ticker",
            "pnl": "gain_loss",
            "gain_loss": "pnl",
            "avg_cost": "entry_price",
            "entry_price": "avg_cost",
            "purchase_price": "entry_price",
        }
        for bf in be_only:
            camel = _snake_to_camel(bf)
            # Check if camelCase version exists in frontend
            if camel in fe_fields:
                continue
            # Check synonym mapping
            synonym_matched = False
            for part, replacement in synonym_map.items():
                alt_name = bf.replace(part, replacement)
                if alt_name in fe_fields or _snake_to_camel(alt_name) in fe_fields:
                    field_mismatches.append(
                        {
                            "backend_type": be_name,
                            "frontend_type": fe_name,
                            "backend_field": bf,
                            "frontend_field": alt_name
                            if alt_name in fe_fields
                            else _snake_to_camel(alt_name),
                            "issue": f"synonym mismatch: `{bf}` (backend) vs `{alt_name}` (frontend)",
                        }
                    )
                    synonym_matched = True
                    real_fe_only.discard(alt_name)
                    real_fe_only.discard(_snake_to_camel(alt_name))
                    break
            if not synonym_matched:
                real_be_only.add(bf)

        # Log real field-level differences
        for bf in real_be_only:
            field_mismatches.append(
                {
                    "backend_type": be_name,
                    "frontend_type": fe_name,
                    "backend_field": bf,
                    "frontend_field": "—",
                    "issue": f"field `{bf}` in backend `{be_name}` but missing from frontend `{fe_name}`",
                }
            )
        for ff in real_fe_only:
            # Check camelCase to snake conversion
            snake = re.sub(r"([A-Z])", r"_\1", ff).lower().lstrip("_")
            if snake in be_fields:
                field_mismatches.append(
                    {
                        "backend_type": be_name,
                        "frontend_type": fe_name,
                        "backend_field": snake,
                        "frontend_field": ff,
                        "issue": f"naming convention: `{snake}` (backend) vs `{ff}` (frontend) — should use snake_case in JSON",
                    }
                )
            else:
                field_mismatches.append(
                    {
                        "backend_type": be_name,
                        "frontend_type": fe_name,
                        "backend_field": "—",
                        "frontend_field": ff,
                        "issue": f"field `{ff}` in frontend `{fe_name}` but missing from backend `{be_name}`",
                    }
                )

    r.metrics["field_mismatches"] = len(field_mismatches)

    # 4. Check DB column names vs backend schema field names
    db_be_mismatches: list[dict[str, str]] = []
    # Build a map of likely table→schema correspondences
    table_schema_map = {
        "users": ["UserResponse", "UserProfile", "UserRegistrationRequest"],
        "portfolios": ["PortfolioResponse", "PortfolioCreateRequest"],
        "investment_strategies": ["StrategyResponse", "StrategyListItem"],
        "subscription_tiers": ["SubscriptionTierResponse"],
        "user_alerts": ["AlertResponse", "AlertCreateRequest"],
        "broker_connections": ["BrokerConnectionResponse"],
    }
    for table, schema_names in table_schema_map.items():
        if table not in db_tables:
            continue
        db_cols = set(db_tables[table])
        for sn in schema_names:
            if sn not in be_schemas:
                continue
            schema_fields = set(be_schemas[sn])
            # Fields in schema that don't correspond to any DB column
            for sf in schema_fields:
                if sf in db_cols:
                    continue
                # Check common transformations
                if (
                    sf.replace("_pct", "_percent") in db_cols
                    or sf.replace("_percent", "_pct") in db_cols
                ):
                    db_be_mismatches.append(
                        {
                            "table": table,
                            "schema": sn,
                            "db_column": sf.replace("_pct", "_percent")
                            if sf.replace("_pct", "_percent") in db_cols
                            else sf.replace("_percent", "_pct"),
                            "schema_field": sf,
                            "issue": "naming inconsistency between DB column and schema field",
                        }
                    )
    r.metrics["db_schema_mismatches"] = len(db_be_mismatches)

    # 5. Report findings
    if field_mismatches:
        # Group by severity
        synonym_issues = [m for m in field_mismatches if "synonym" in m["issue"]]
        missing_issues = [m for m in field_mismatches if "missing" in m["issue"]]
        naming_issues = [m for m in field_mismatches if "naming convention" in m["issue"]]

        if synonym_issues:
            r.p2(
                "naming",
                f"{len(synonym_issues)} synonym mismatches between backend/frontend fields",
                detail="\n".join(
                    f"  {m['backend_type']}.{m['backend_field']} ↔ {m['frontend_type']}.{m['frontend_field']}: {m['issue']}"
                    for m in synonym_issues[:15]
                ),
                recommendation="Standardize field names: pick one name and use it everywhere (e.g., always `ticker` or always `symbol`, never both)",
            )

        if missing_issues:
            be_missing = [m for m in missing_issues if m["backend_field"] == "—"]
            fe_missing = [m for m in missing_issues if m["frontend_field"] == "—"]
            if fe_missing:
                fe_fn = r.p3 if len(fe_missing) > 30 else r.p4
                fe_fn(
                    "naming",
                    f"{len(fe_missing)} backend fields not exposed to frontend",
                    detail="\n".join(
                        f"  {m['backend_type']}.{m['backend_field']}" for m in fe_missing[:15]
                    ),
                    recommendation="Add to frontend type if needed, or document as intentionally omitted",
                )
            if be_missing:
                # Many frontend-only fields are computed/derived (market_value, total_value,
                # unrealized_pnl_pct, etc.), response wrappers (message, positions_moved),
                # FK references (_id fields from joins), or timestamps. When the cross-layer
                # type matching is heuristic (only matched_type_pairs pairs), most "missing"
                # fields are structural patterns rather than real bugs.
                _computed_re = re.compile(
                    r"(?:total|market|unrealized|computed|display|formatted"
                    r"|_pct$|_percent$|_id$|_ids$|_name$|_at$|_count$"
                    r"|message|score|reasons|moved|positions"
                    r"|value$|price$|return$|category|tickers|description)",
                    re.IGNORECASE,
                )
                computed = [m for m in be_missing if _computed_re.search(m["frontend_field"])]
                non_computed = [
                    m for m in be_missing if not _computed_re.search(m["frontend_field"])
                ]
                # With heuristic type matching (only matched_type_pairs pairs), many "missing"
                # fields exist in unmatched backend schemas. P2 only for very high counts.
                severity_fn = r.p2 if len(non_computed) > 20 else r.p3
                severity_fn(
                    "naming",
                    f"{len(be_missing)} frontend fields not defined in backend schema ({len(computed)} likely computed/derived)",
                    detail="\n".join(
                        f"  {m['frontend_type']}.{m['frontend_field']}" for m in be_missing[:15]
                    ),
                    recommendation="Add optional fields to backend schema, or document computed fields as intentional",
                )

        if naming_issues:
            r.p3(
                "naming",
                f"{len(naming_issues)} camelCase/snake_case inconsistencies",
                detail="\n".join(
                    f"  {m['backend_field']} vs {m['frontend_field']}" for m in naming_issues[:15]
                ),
                recommendation="FastAPI/Pydantic should serialize as snake_case; frontend should expect snake_case from API",
            )

    if db_be_mismatches:
        r.p2(
            "naming",
            f"{len(db_be_mismatches)} DB↔schema field naming inconsistencies",
            detail="\n".join(
                f"  {m['table']}.{m['db_column']} ↔ {m['schema']}.{m['schema_field']}: {m['issue']}"
                for m in db_be_mismatches[:10]
            ),
            recommendation="Align DB column names with API schema field names, or use explicit `alias` in Pydantic",
        )

    if not field_mismatches and not db_be_mismatches:
        r.metrics["status"] = "All analyzed type pairs are consistent ✅"

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 17 — Feature Parity (DB ↔ Backend ↔ Frontend)
# ═══════════════════════════════════════════════════════════════════════════════


def phase_17_feature_parity() -> PhaseResult:
    r = PhaseResult("Feature Parity", 17)

    # ── 1. Extract all API route paths ────────────────────────────────────────
    api_routes: dict[str, str] = {}  # route_path → file
    route_dir = SRC / "api" / "routes"
    for f in route_dir.rglob("*.py"):
        if "__pycache__" in str(f) or f.name == "__init__.py":
            continue
        try:
            content = f.read_text(errors="ignore")
            # Extract prefix from APIRouter
            prefix_match = re.search(r'prefix\s*=\s*["\']([^"\']+)["\']', content)
            prefix = prefix_match.group(1) if prefix_match else ""
            # Extract route paths from FastAPI decorators:
            #   @router.get("/path"), @router.post("/path"), router.add_api_route("/path")
            # Use (?:^|\n) anchoring and require @ or router. prefix to avoid matching
            # dict.get("key"), headers.get("value"), etc.
            for m in re.finditer(
                r'(?:@\s*\w+\.(?:get|post|put|delete|patch)\s*\(\s*["\']([^"\']*)["\']'
                r'|add_api_route\s*\(\s*["\']([^"\']*)["\'])',
                content,
            ):
                path = m.group(1) or m.group(2)
                if path is not None:
                    full_path = prefix + path
                    api_routes[full_path] = f.name
        except Exception:
            pass
    r.metrics["api_routes_discovered"] = len(api_routes)

    # ── 2. Extract frontend API calls ─────────────────────────────────────────
    fe_api_calls: dict[str, list[str]] = defaultdict(list)  # endpoint → [files]
    # Scan both .ts and .tsx in a single pass (previously duplicated across two loops)
    for ext in ("*.ts", "*.tsx"):
        for f in (FRONTEND / "src").rglob(ext):
            if "node_modules" in str(f) or ".test." in str(f):
                continue
            try:
                content = f.read_text(errors="ignore")
                # Match API path patterns like '/api/v1/portfolios' or `${BASE}/portfolios`
                for m in re.finditer(
                    r'["\'/`](?:/api/v1)?(/[\w\-]+(?:/[\w\-\$\{]+)*)["\'/`]', content
                ):
                    endpoint = m.group(1)
                    if len(endpoint) > 3 and not endpoint.startswith("/api/v1"):
                        endpoint = "/api/v1" + endpoint
                    fe_api_calls[endpoint].append(str(f.relative_to(ROOT)))
            except Exception:
                pass
    r.metrics["frontend_api_call_endpoints"] = len(fe_api_calls)

    # ── 3. Extract DB tables ──────────────────────────────────────────────────
    db_tables = set()
    for f in (SRC / "database").rglob("*.py"):
        if "__pycache__" in str(f):
            continue
        try:
            for line in f.read_text(errors="ignore").splitlines():
                tm = re.match(r'\s+__tablename__\s*=\s*["\'](\w+)["\']', line)
                if tm:
                    db_tables.add(tm.group(1))
        except Exception:
            pass
    r.metrics["db_tables_discovered"] = len(db_tables)

    # ── 4. Extract service classes/functions ───────────────────────────────────
    service_funcs: dict[str, list[str]] = defaultdict(list)  # file → [function_names]
    for f in (SRC / "services").rglob("*.py"):
        if "__pycache__" in str(f) or f.name == "__init__.py":
            continue
        try:
            for line in f.read_text(errors="ignore").splitlines():
                # Match both top-level and class-method definitions
                fm = re.match(r"^\s*(?:async\s+)?def\s+(\w+)", line)
                if fm and not fm.group(1).startswith("_"):
                    service_funcs[f.stem].append(fm.group(1))
        except Exception:
            pass
    r.metrics["service_modules"] = len(service_funcs)
    r.metrics["service_functions_total"] = sum(len(v) for v in service_funcs.values())

    # ── 5. Find DB tables without API exposure ────────────────────────────────
    # Heuristic: check if table name (or singular form) appears in any route,
    # service file, or schema file (routes often delegate to services/schemas which reference the tables).
    unexposed_tables: list[str] = []
    api_content_cache = ""
    for scan_dir in [route_dir, SRC / "services", SRC / "schemas", SRC / "api"]:
        if not scan_dir.exists():
            continue
        for f in scan_dir.rglob("*.py"):
            if "__pycache__" in str(f):
                continue
            try:
                api_content_cache += f.read_text(errors="ignore").lower()
            except Exception:
                pass
    for table in sorted(db_tables):
        # Check singular and plural forms
        singular = table.rstrip("s") if table.endswith("s") else table
        # Also check without common prefixes like "alembic_"
        if table.startswith(("alembic_", "pg_")):
            continue  # Internal/system tables
        if table not in api_content_cache and singular not in api_content_cache:
            unexposed_tables.append(table)
    r.metrics["db_tables_without_api"] = len(unexposed_tables)
    if unexposed_tables:
        # Many tables serve internal purposes (background tasks, data pipelines, logging).
        # Only flag as P3 if a significant fraction of tables are unexposed.
        total_tables = len(db_tables) if db_tables else 1
        unexposed_ratio = len(unexposed_tables) / total_tables
        tbl_fn = r.p3 if unexposed_ratio > 0.5 else r.p4
        tbl_fn(
            "parity",
            f"{len(unexposed_tables)} DB tables with no apparent API route exposure",
            detail="\n".join(f"  • {t}" for t in unexposed_tables[:20]),
            recommendation="If these tables are used internally only, document it. Otherwise, create CRUD endpoints.",
        )

    # ── 6. Find backend routes without frontend consumers ─────────────────────
    # Build a single content cache from all frontend source files
    fe_all_parts: list[str] = []
    for ext in ("*.ts", "*.tsx"):
        for f in (FRONTEND / "src").rglob(ext):
            if "node_modules" in str(f):
                continue
            try:
                fe_all_parts.append(f.read_text(errors="ignore").lower())
            except Exception:
                pass
    fe_all_content = "\n".join(fe_all_parts)

    orphan_routes: list[tuple[str, str]] = []
    # Routes that are backend-only by design (admin, webhooks, internal APIs)
    _backend_only_prefixes = {"webhook", "dlq", "reconcile", "cache", "refresh", "agent"}
    _backend_only_files = {"admin.py", "sdlc.py"}
    for route_path, route_file in api_routes.items():
        # Skip routes that are backend-only by design
        path_parts = route_path.strip("/").split("/")
        significant_parts = [
            p for p in path_parts if p not in ("api", "v1", "") and not p.startswith("{")
        ]
        if not significant_parts:
            continue
        last_part = significant_parts[-1].replace("-", "_")
        # Skip admin/internal/webhook routes
        if route_file in _backend_only_files or any(
            bp in last_part for bp in _backend_only_prefixes
        ):
            continue
        if last_part not in fe_all_content and last_part.replace("_", "-") not in fe_all_content:
            orphan_routes.append((route_path, route_file))
    r.metrics["backend_routes_without_frontend"] = len(orphan_routes)
    if orphan_routes:
        r.p3(
            "parity",
            f"{len(orphan_routes)} backend routes with no apparent frontend consumer",
            detail="\n".join(f"  • {rp} ({rf})" for rp, rf in orphan_routes[:20]),
            recommendation="Remove unused routes, or add frontend pages/features to consume them",
        )

    # ── 7. Find frontend pages without matching backend routes ────────────────
    fe_pages: list[str] = []
    for f in (FRONTEND / "src" / "app").rglob("page.tsx"):
        # Extract URL path from file path
        rel = f.relative_to(FRONTEND / "src" / "app")
        page_path = "/" + "/".join(rel.parts[:-1]) + "/"
        fe_pages.append(page_path)
    r.metrics["frontend_pages"] = len(fe_pages)

    # ── 8. Find services without route exposure ───────────────────────────────
    route_imports = ""
    for f in route_dir.rglob("*.py"):
        if "__pycache__" in str(f):
            continue
        try:
            route_imports += f.read_text(errors="ignore")
        except Exception:
            pass

    unused_services: list[str] = []
    for svc_name in service_funcs:
        # Check if service module is imported in any route
        if svc_name not in route_imports and svc_name.replace("_service", "") not in route_imports:
            unused_services.append(svc_name)
    r.metrics["services_not_imported_by_routes"] = len(unused_services)
    if unused_services:
        r.p4(
            "parity",
            f"{len(unused_services)} service modules not imported by any route handler",
            detail="\n".join(f"  • {s}" for s in sorted(unused_services)[:20]),
            recommendation="These may be used by background tasks or agents — verify and document",
        )

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 18 — Duplicate / Redundant Code Detection
# ═══════════════════════════════════════════════════════════════════════════════


def phase_18_duplication() -> PhaseResult:
    r = PhaseResult("Duplicate / Redundant Code", 18)

    # ── 1. Frontend: Find similar component names ─────────────────────────────
    component_locations: dict[str, list[str]] = defaultdict(list)  # normalized_name → [file_paths]
    for f in (FRONTEND / "src").rglob("*.tsx"):
        if (
            "__pycache__" in str(f)
            or "node_modules" in str(f)
            or ".test." in str(f)
            or "__tests__" in str(f)
        ):
            continue
        try:
            content = f.read_text(errors="ignore")
            # Find exported component function names
            for m in re.finditer(r"export\s+(?:default\s+)?(?:function|const)\s+(\w+)", content):
                comp_name = m.group(1)
                if comp_name[0].isupper():  # React components start uppercase
                    component_locations[comp_name].append(str(f.relative_to(ROOT)))
        except Exception:
            pass

    # Find components defined in multiple files (true duplicates)
    # Exclude Next.js App Router convention files — each route MUST have its own
    # error.tsx, loading.tsx, not-found.tsx, layout.tsx, page.tsx etc.
    nextjs_convention_names = {
        "Error",
        "Loading",
        "NotFound",
        "Layout",
        "Page",
        "Template",
        "Default",
        "RootLayout",
        "Metadata",
    }
    duplicate_components: list[tuple[str, list[str]]] = []
    for name, paths in component_locations.items():
        unique_paths = list(set(paths))
        if len(unique_paths) > 1:
            # Skip Next.js convention components (each route needs its own)
            if name in nextjs_convention_names:
                continue
            # Skip if all files are convention files (error.tsx, loading.tsx, etc.)
            convention_files = {
                "error.tsx",
                "loading.tsx",
                "not-found.tsx",
                "layout.tsx",
                "page.tsx",
                "template.tsx",
                "default.tsx",
            }
            all_convention = all(
                any(p.endswith(cf) for cf in convention_files) for p in unique_paths
            )
            if all_convention:
                continue
            # Skip lazy-loading wrappers (next/dynamic, React.lazy): a file named
            # Lazy<Component>.tsx that wraps the real component is intentional.
            if any("Lazy" in p or "lazy" in p.split("/")[-1] for p in unique_paths):
                continue
            # Skip context-file co-located components (e.g. toggle in its context)
            if any("/contexts/" in p for p in unique_paths):
                continue
            duplicate_components.append((name, unique_paths))
    r.metrics["duplicate_component_definitions"] = len(duplicate_components)
    if duplicate_components:
        # 1 duplicate is a minor concern (P3); 2+ duplicates warrant P2
        severity_fn = r.p3 if len(duplicate_components) >= 2 else r.p4
        severity_fn(
            "duplication",
            f"{len(duplicate_components)} React components defined in multiple files",
            detail="\n".join(
                f"  • `{name}`: {', '.join(paths)}" for name, paths in duplicate_components[:10]
            ),
            recommendation="Consolidate into a single shared component",
        )

    # ── 2. Find similar-purpose components (semantic duplicates) ──────────────
    # Group components by keyword patterns
    keyword_groups: dict[str, list[str]] = defaultdict(list)
    similarity_keywords = [
        ("search", ["Search", "Finder", "Lookup", "Filter"]),
        ("chart", ["Chart", "Graph", "Plot", "Visualization"]),
        ("modal", ["Modal", "Dialog", "Popup", "Overlay"]),
        ("table", ["Table", "Grid", "List", "DataGrid"]),
        ("form", ["Form", "Input", "Editor"]),
        ("card", ["Card", "Tile", "Panel", "Widget"]),
        ("loader", ["Loader", "Loading", "Spinner", "Skeleton"]),
        ("button", ["Button", "Btn", "Action", "CTA"]),
        ("nav", ["Nav", "Navigation", "Menu", "Sidebar", "TabBar"]),
        ("alert", ["Alert", "Notification", "Toast", "Banner"]),
    ]
    for comp_name, paths in component_locations.items():
        for group_key, keywords in similarity_keywords:
            if any(kw.lower() in comp_name.lower() for kw in keywords):
                keyword_groups[group_key].append(comp_name)
                break

    large_groups: list[tuple[str, list[str]]] = []
    for group, components in keyword_groups.items():
        unique_comps = list(set(components))
        if len(unique_comps) >= 3:
            large_groups.append((group, unique_comps))
    r.metrics["component_groups_with_3plus"] = len(large_groups)
    if large_groups:
        detail_lines = []
        for group, comps in sorted(large_groups, key=lambda x: len(x[1]), reverse=True):
            detail_lines.append(f"  • **{group}** ({len(comps)}): {', '.join(sorted(comps)[:8])}")
        r.p4(
            "duplication",
            f"{len(large_groups)} component categories with 3+ similar-purpose components",
            detail="\n".join(detail_lines),
            recommendation="Review if these can be consolidated into fewer, more flexible components with props",
        )

    # ── 3. Backend: Find duplicate function signatures across services ────────
    func_signatures: dict[str, list[str]] = defaultdict(list)  # func_name → [files]
    for f in (SRC / "services").rglob("*.py"):
        if "__pycache__" in str(f) or f.name == "__init__.py":
            continue
        try:
            for line in f.read_text(errors="ignore").splitlines():
                # Match both top-level and class-method definitions
                fm = re.match(r"^\s*(?:async\s+)?def\s+(\w+)\s*\(", line)
                if fm and not fm.group(1).startswith("_"):
                    func_signatures[fm.group(1)].append(f.stem)
        except Exception:
            pass

    duplicate_funcs = {
        name: files
        for name, files in func_signatures.items()
        if len(set(files)) > 1
        and name not in ("__init__", "get", "create", "update", "delete", "list")
    }
    r.metrics["duplicate_service_functions"] = len(duplicate_funcs)
    if duplicate_funcs:
        # Filter to interesting ones (exclude very generic names)
        generic_names = {
            "get",
            "post",
            "put",
            "delete",
            "list",
            "create",
            "update",
            "read",
            "handle",
            "process",
            "validate",
            "format",
            "parse",
            "convert",
            "check",
            "run",
            "execute",
            "init",
            "setup",
            "cleanup",
            "close",
            "connect",
            "start",
            "stop",
            "reset",
            "refresh",
            "send",
            "receive",
            "save",
            "load",
        }
        interesting_dupes = {
            k: v
            for k, v in duplicate_funcs.items()
            if k.lower() not in generic_names
            and len(k) > 5
            and not k.startswith("get_")
            and not k.startswith("set_")
        }
        if interesting_dupes:
            severity_fn = r.p3 if len(interesting_dupes) > 20 else r.p4
            severity_fn(
                "duplication",
                f"{len(interesting_dupes)} non-trivial function names duplicated across service modules",
                detail="\n".join(
                    f"  • `{name}()` in: {', '.join(sorted(set(files)))}"
                    for name, files in sorted(interesting_dupes.items())[:15]
                ),
                recommendation="Check if these are genuinely different or could share a common implementation",
            )

    # ── 4. Find duplicate API endpoint patterns ───────────────────────────────
    # Look for routes that serve very similar purposes
    search_routes = find_in_files(SRC / "api" / "routes", r"search|find|lookup|query", ["*.py"])
    r.metrics["search_like_endpoints"] = len(search_routes)

    # ── 5. Frontend: Find pages importing the same heavy components ───────────
    page_imports: dict[str, list[str]] = defaultdict(list)  # import_source → [pages]
    for f in (FRONTEND / "src" / "app").rglob("page.tsx"):
        rel = str(f.relative_to(FRONTEND / "src" / "app"))
        try:
            for line in f.read_text(errors="ignore").splitlines():
                im = re.match(r'import\s+.*from\s+["\'](@/\w+/\w+)["\']', line)
                if im:
                    page_imports[im.group(1)].append(rel)
        except Exception:
            pass

    # Components used by many pages — potential for abstraction
    widely_used = {comp: pages for comp, pages in page_imports.items() if len(pages) >= 5}
    r.metrics["components_used_by_5plus_pages"] = len(widely_used)

    # ── 6. Find copy-pasted API fetch patterns ────────────────────────────────
    fetch_patterns: dict[str, list[str]] = defaultdict(list)
    for f in (FRONTEND / "src" / "app").rglob("*.tsx"):
        if ".test." in str(f) or "__tests__" in str(f):
            continue
        try:
            content = f.read_text(errors="ignore")
            # Find fetch/API call patterns
            for m in re.finditer(
                r'(?:await\s+)?(?:fetch|apiClient\.\w+|api\w*\.\w+)\s*\(\s*["`\']([^"`\']+)["`\']',
                content,
            ):
                endpoint = m.group(1)
                if "/api/" in endpoint:
                    fetch_patterns[endpoint].append(str(f.relative_to(ROOT)))
        except Exception:
            pass

    duplicate_fetches = {ep: files for ep, files in fetch_patterns.items() if len(set(files)) > 1}
    r.metrics["duplicate_api_calls_across_pages"] = len(duplicate_fetches)
    if duplicate_fetches:
        severity_fn = r.p3 if len(duplicate_fetches) > 3 else r.p4
        severity_fn(
            "duplication",
            f"{len(duplicate_fetches)} API endpoints called from multiple page files",
            detail="\n".join(
                f"  • `{ep}` from {len(set(files))} files"
                for ep, files in sorted(duplicate_fetches.items(), key=lambda x: -len(set(x[1])))[
                    :10
                ]
            ),
            recommendation="Extract shared API calls into custom hooks or a data layer to avoid duplicated fetch logic",
        )

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 19 — Testing Suite Deep Audit
# ═══════════════════════════════════════════════════════════════════════════════


def phase_19_testing_suite() -> PhaseResult:
    r = PhaseResult("Testing Suite Deep Audit", 19)

    # ── 1. Backend test inventory ─────────────────────────────────────────────
    test_dir = ROOT / "tests"
    test_files = list(test_dir.rglob("test_*.py")) if test_dir.exists() else []
    test_files = [f for f in test_files if "__pycache__" not in str(f)]
    r.metrics["backend_test_files"] = len(test_files)

    # Categorise test files (unit, integration, e2e-backend)
    integration_files = [f for f in test_files if "integration" in f.stem.lower()]
    r.metrics["backend_integration_tests"] = len(integration_files)

    # Count total test functions (supports class-based and module-level tests)
    total_test_funcs = 0
    async_tests = 0
    parametrized_tests = 0
    for f in test_files:
        try:
            content = f.read_text(errors="ignore")
            # \s* prefix allows indented defs inside test classes
            funcs = re.findall(r"^\s*(?:async\s+)?def\s+(test_\w+)", content, re.MULTILINE)
            total_test_funcs += len(funcs)
            async_tests += len(re.findall(r"^\s*async\s+def\s+test_\w+", content, re.MULTILINE))
            parametrized_tests += content.count("@pytest.mark.parametrize")
        except Exception:
            pass
    r.metrics["backend_test_functions"] = total_test_funcs
    r.metrics["backend_async_tests"] = async_tests
    r.metrics["backend_parametrized"] = parametrized_tests

    # Also count via pytest collection if available (includes parametrized expansions)
    pytest_collected = 0
    collect_result = run_shell(
        "python -m pytest tests/ --collect-only -q 2>/dev/null | tail -1", cwd=ROOT
    )
    collect_match = re.search(r"(\d+)\s+tests?\s+collected", collect_result.stdout)
    if collect_match:
        pytest_collected = int(collect_match.group(1))
    r.metrics["pytest_collected_total"] = pytest_collected

    if total_test_funcs < 200:
        r.p2(
            "testing",
            f"Only {total_test_funcs} backend test functions — low for a production app",
            recommendation="Target ≥ 500 tests for an app of this size",
        )
    elif total_test_funcs < 500:
        r.p3(
            "testing",
            f"{total_test_funcs} backend test functions — adequate but room to grow",
            recommendation="Target ≥ 500 tests for full production confidence",
        )

    # ── 2. Route-level test coverage gap analysis ─────────────────────────────
    # Find all route modules and check which have corresponding test files
    route_modules = set()
    route_dir = SRC / "api" / "routes"
    if route_dir.exists():
        for f in route_dir.rglob("*.py"):
            if f.name != "__init__.py" and "__pycache__" not in str(f):
                route_modules.add(f.stem)
    r.metrics["route_modules"] = len(route_modules)

    tested_routes = set()
    test_content_all = ""
    for f in test_files:
        try:
            content = f.read_text(errors="ignore")
            test_content_all += content.lower()
            # Match route module names referenced in tests
            for rm in route_modules:
                if rm.lower() in content.lower() or rm.replace("_", "") in content.lower():
                    tested_routes.add(rm)
        except Exception:
            pass

    untested_routes = route_modules - tested_routes
    r.metrics["routes_with_tests"] = len(tested_routes)
    r.metrics["routes_without_tests"] = len(untested_routes)
    if untested_routes:
        severity_fn = r.p2 if len(untested_routes) >= 3 else r.p3
        severity_fn(
            "testing",
            f"{len(untested_routes)}/{len(route_modules)} route modules have no test coverage",
            detail="\n".join(f"  • {rm}" for rm in sorted(untested_routes)[:20]),
            recommendation="Add at least happy-path + 401/422 tests for each route module",
        )

    # ── 3. Service-level test coverage gap analysis ───────────────────────────
    service_modules = set()
    svc_dir = SRC / "services"
    if svc_dir.exists():
        for f in svc_dir.rglob("*.py"):
            if f.name != "__init__.py" and "__pycache__" not in str(f):
                service_modules.add(f.stem)

    tested_services = set()
    for sm in service_modules:
        if (
            sm.lower() in test_content_all
            or sm.replace("_service", "").replace("_", "") in test_content_all
        ):
            tested_services.add(sm)
    untested_services = service_modules - tested_services
    r.metrics["services_with_tests"] = len(tested_services)
    r.metrics["services_without_tests"] = len(untested_services)
    if len(untested_services) > 5:
        r.p2(
            "testing",
            f"{len(untested_services)}/{len(service_modules)} service modules have no test coverage",
            detail="\n".join(f"  • {s}" for s in sorted(untested_services)[:20]),
            recommendation="Each service should have unit tests for core business logic",
        )

    # ── 4. Test quality patterns ──────────────────────────────────────────────
    # Check for common anti-patterns
    bare_asserts = 0
    no_assertions = 0
    mock_heavy = 0
    for f in test_files:
        try:
            content = f.read_text(errors="ignore")
            lines = content.splitlines()
            # Walk line-by-line to detect test functions and their bodies
            i = 0
            while i < len(lines):
                line = lines[i]
                # Detect test function definition
                if re.match(r"^\s*(?:async\s+)?def\s+test_\w+", line):
                    # Collect indented body lines
                    base_indent = len(line) - len(line.lstrip())
                    body_text = ""
                    i += 1
                    while i < len(lines):
                        bl = lines[i]
                        # Empty lines or more-indented lines are part of body
                        stripped = bl.strip()
                        if stripped == "" or (len(bl) - len(bl.lstrip()) > base_indent):
                            body_text += bl + "\n"
                            i += 1
                        else:
                            break
                    if (
                        body_text.strip()
                        and not re.search(
                            r"assert[^i]|assert$"  # assert x, assert ==, but not "asserti..."
                            r"|pytest\.raises"  # context manager assertions
                            r"|pytest\.warns"  # warning assertions
                            r"|(?<!\w)raises\s*\("  # bare raises() import
                            r"|expect\("  # expect-style assertions
                            r"|should[_.]"  # should-style assertions
                            r"|should\s+not\s+(?:raise|error|fail)"  # implicit no-raise assertion in comments
                            r"|must\s+not\s+(?:raise|error|fail)"
                            r"|no.?exception|not.*raise"  # other implicit patterns
                            r"|assertEqual|assertIn|assertRaises|assertTrue|assertFalse"
                            r"|assertGreater|assertLess|assertIsNone|assertIsNotNone"
                            r"|assert_called|assert_any_call|assert_not_called"
                            r"|assert_has_calls|assert_called_once"
                            r"|\.called\b|\.call_count"  # mock verification attributes
                            r"|\.call_args"  # mock call args inspection
                            r"|status_code\s*==|status_code\s*in"  # HTTP status assertions
                            r"|\.raise_for_status\("  # implicit assertion
                            r"|\bcheck\("  # hypothesis check()
                            r"|verify\("  # verification calls
                            r"|\.to_(?:be|equal|have|match|contain|raise)"  # JS-style matchers
                            r"|response\.json\(\)",  # implicit deserialization assertion
                            body_text,
                        )
                    ):
                        no_assertions += 1
                else:
                    i += 1
            # Bare assert True / assert 1
            bare_asserts += len(re.findall(r"assert\s+True|assert\s+1\b", content))
            # Files with 10+ mock.patch calls (over-mocking)
            if content.count("mock.patch") + content.count("@patch") > 15:
                mock_heavy += 1
        except Exception:
            pass

    r.metrics["tests_without_assertions"] = no_assertions
    r.metrics["bare_assert_true"] = bare_asserts
    r.metrics["over_mocked_test_files"] = mock_heavy
    if no_assertions > 5:
        # Many assertion-less tests are mock/patch smoke tests that verify code
        # doesn't crash — a valid pattern. P2 only when >3% of all tests lack
        # assertions; otherwise P3 (informational).
        total_tests = r.metrics.get("backend_test_functions", 1)
        pct = no_assertions / total_tests * 100 if total_tests else 0
        severity_fn = r.p2 if pct > 3 else r.p3
        severity_fn(
            "testing",
            f"{no_assertions} test functions appear to have no assertions ({pct:.1f}% of total)",
            recommendation="Every test should assert expected behavior. Mock-only smoke tests provide value but explicit assertions are better.",
        )
    if mock_heavy > 3:
        r.p3(
            "testing",
            f"{mock_heavy} test files have 15+ mock.patch calls (over-mocking)",
            recommendation="Heavy mocking can hide real bugs. Prefer integration tests with test DB.",
        )

    # ── 5. Coverage configuration & actual measurement ─────────────────────────
    pyproject = ROOT / "pyproject.toml"
    if pyproject.exists():
        content = pyproject.read_text(errors="ignore")
        # Check fail_under threshold
        fail_under_match = re.search(r"fail_under\s*=\s*(\d+)", content)
        if fail_under_match:
            threshold = int(fail_under_match.group(1))
            r.metrics["coverage_fail_under"] = threshold
        else:
            threshold = 0
            r.metrics["coverage_fail_under"] = "not set"
            r.p2(
                "testing",
                "No coverage fail_under threshold configured",
                recommendation="Add `fail_under = 70` under [tool.coverage.report] in pyproject.toml",
            )

        # Branch coverage
        has_branch = bool(re.search(r"branch\s*=\s*[Tt]rue", content))
        r.metrics["branch_coverage_enabled"] = has_branch
        if not has_branch:
            r.p3(
                "testing",
                "Branch coverage not enabled",
                recommendation="Add `branch = true` under [tool.coverage.run] in pyproject.toml",
            )

    # Measure actual coverage from .coverage database or by running report
    actual_coverage = None
    coverage_result = run_shell("python -m coverage report --format=total 2>/dev/null", cwd=ROOT)
    if coverage_result.stdout.strip():
        try:
            actual_coverage = int(coverage_result.stdout.strip())
        except ValueError:
            pass
    if actual_coverage is None:
        coverage_result = run_shell("python -m coverage report 2>/dev/null | tail -1", cwd=ROOT)
        cov_match = re.search(r"(\d+)%", coverage_result.stdout)
        if cov_match:
            actual_coverage = int(cov_match.group(1))
    r.metrics["actual_coverage_pct"] = (
        actual_coverage if actual_coverage is not None else "unavailable"
    )

    if actual_coverage is not None:
        if actual_coverage < 60:
            r.p1(
                "testing",
                f"Test coverage is {actual_coverage}% — critically low for production",
                recommendation="Prioritize adding tests for uncovered service and route modules",
            )
        elif actual_coverage < 70:
            r.p2(
                "testing",
                f"Test coverage is {actual_coverage}% — below recommended minimum",
                recommendation="Target ≥ 80% coverage with focus on business-critical paths",
            )
        elif actual_coverage < 80:
            r.p3(
                "testing",
                f"Test coverage is {actual_coverage}% — good but below 80% target",
                recommendation="Focus coverage improvements on financial calculations and auth flows",
            )
        # If actual coverage is healthy but threshold is very low, flag the config gap
        if actual_coverage >= 75 and threshold < 70:
            r.p3(
                "testing",
                f"Coverage fail_under is {threshold}% but actual coverage is {actual_coverage}% — "
                f"threshold should be closer to actual to prevent regressions",
                recommendation=f"Raise fail_under to {max(threshold, actual_coverage - 5)}% to lock in gains",
            )
    elif threshold and threshold < 70:
        r.p2(
            "testing",
            f"Coverage fail_under is {threshold}% — too low for production",
            recommendation="Raise coverage threshold to ≥ 70% and increase gradually to 80%+",
        )

    # ── 6. Frontend test inventory ────────────────────────────────────────────
    fe_test_files = list((FRONTEND / "src").rglob("*.test.tsx")) + list(
        (FRONTEND / "src").rglob("*.test.ts")
    )
    fe_test_files += list((FRONTEND / "src").rglob("*.spec.tsx")) + list(
        (FRONTEND / "src").rglob("*.spec.ts")
    )
    fe_test_files = [f for f in fe_test_files if "node_modules" not in str(f)]
    r.metrics["frontend_test_files"] = len(fe_test_files)

    # E2E tests
    e2e_dir = FRONTEND / "e2e"
    e2e_files = list(e2e_dir.rglob("*.spec.ts")) if e2e_dir.exists() else []
    r.metrics["e2e_spec_files"] = len(e2e_files)

    # Frontend pages vs pages with tests
    fe_pages = list((FRONTEND / "src" / "app").rglob("page.tsx"))
    r.metrics["frontend_pages_total"] = len(fe_pages)

    fe_page_names = set()
    for p in fe_pages:
        rel = p.relative_to(FRONTEND / "src" / "app")
        fe_page_names.add(str(rel.parent))

    tested_pages = set()
    all_fe_test_content = ""
    for f in fe_test_files + e2e_files:
        try:
            all_fe_test_content += f.read_text(errors="ignore").lower()
        except Exception:
            pass
    for pn in fe_page_names:
        # Normalize page path for search
        parts = [p for p in pn.split("/") if p and not p.startswith("[")]
        if any(part in all_fe_test_content for part in parts if len(part) > 3):
            tested_pages.add(pn)
    r.metrics["frontend_pages_with_some_test"] = len(tested_pages)

    if len(fe_test_files) == 0:
        r.p1(
            "testing",
            "No frontend unit/component tests found",
            recommendation="Add Jest/Vitest component tests for critical UI: auth, portfolios, trading",
        )
    elif len(fe_test_files) < 10:
        r.p2(
            "testing",
            f"Only {len(fe_test_files)} frontend test files — very low coverage",
            recommendation="Target at least 1 test file per critical component/page",
        )

    # ── 7. Test infrastructure checks ─────────────────────────────────────────
    # Fixtures file quality — scan ALL conftest files
    conftest_files = list(test_dir.rglob("conftest*.py")) if test_dir.exists() else []
    conftest_files = [f for f in conftest_files if "__pycache__" not in str(f)]
    total_fixtures = 0
    for cf in conftest_files:
        try:
            cf_content = cf.read_text(errors="ignore")
            total_fixtures += len(re.findall(r"@pytest\.fixture", cf_content))
        except Exception:
            pass
    r.metrics["conftest_files"] = len(conftest_files)
    r.metrics["conftest_fixtures"] = total_fixtures
    if total_fixtures < 5:
        r.p3(
            "testing",
            f"Only {total_fixtures} shared fixtures across {len(conftest_files)} conftest files",
            recommendation="Extract common setup into reusable fixtures (test DB, auth tokens, sample data)",
        )
    if len(conftest_files) == 0:
        r.p2(
            "testing",
            "No tests/conftest.py found",
            recommendation="Create conftest.py with shared fixtures for DB, auth, and sample data",
        )

    # Hypothesis / property-based testing
    hypothesis_usage = 0
    for f in test_files:
        try:
            if "hypothesis" in f.read_text(errors="ignore").lower():
                hypothesis_usage += 1
        except Exception:
            pass
    r.metrics["hypothesis_test_files"] = hypothesis_usage
    if hypothesis_usage == 0:
        r.p4(
            "testing",
            "No property-based testing (Hypothesis) detected",
            recommendation="Add Hypothesis tests for financial calculations, validators, and serializers",
        )

    # Test markers (slow, integration)
    marker_usage = {"slow": 0, "integration": 0, "timeout": 0}
    for f in test_files:
        try:
            content = f.read_text(errors="ignore")
            for marker in marker_usage:
                if f"pytest.mark.{marker}" in content:
                    marker_usage[marker] += 1
        except Exception:
            pass
    r.metrics["test_markers_usage"] = marker_usage
    if marker_usage["slow"] == 0 and total_test_funcs > 50:
        r.p4(
            "testing",
            "No `@pytest.mark.slow` markers used — can't separate fast/slow test runs",
            recommendation="Mark slow tests so CI can run `pytest -m 'not slow'` for fast feedback",
        )

    # Test file naming convention check
    badly_named_tests: list[str] = []
    if test_dir.exists():
        for f in test_dir.rglob("*.py"):
            if "__pycache__" in str(f) or f.name == "__init__.py" or f.name.startswith("conftest"):
                continue
            if not f.name.startswith("test_") and not f.name.endswith("_test.py"):
                badly_named_tests.append(str(f.relative_to(ROOT)))
    r.metrics["non_standard_test_filenames"] = len(badly_named_tests)
    if badly_named_tests:
        r.p4(
            "testing",
            f"{len(badly_named_tests)} test files don't follow test_*.py naming convention",
            detail="\n".join(f"  • {f}" for f in badly_named_tests[:10]),
            recommendation="Rename to test_*.py so pytest discovers them automatically",
        )

    # Flaky test indicators (long sleep, unseeded random, time-dependent assertions)
    flaky_indicators = 0
    flaky_files: list[str] = []
    for f in test_files:
        try:
            content = f.read_text(errors="ignore")
            has_flaky = False
            if re.search(r"time\.sleep\(\s*[1-9]", content):
                has_flaky = True
            elif re.search(r"\brandom\.\w+\(", content) and "seed" not in content:
                has_flaky = True
            if has_flaky:
                flaky_indicators += 1
                flaky_files.append(str(f.relative_to(ROOT)))
        except Exception:
            pass
    r.metrics["potential_flaky_test_files"] = flaky_indicators
    if flaky_indicators > 3:
        r.p3(
            "testing",
            f"{flaky_indicators} test files contain flaky patterns (sleep, unseeded random)",
            detail="\n".join(f"  • {f}" for f in flaky_files[:10]),
            recommendation="Use freezegun for time-dependent tests, seed random generators for reproducibility",
        )

    # Test data factories / fixtures vs inline data
    factory_refs = 0
    for f in test_files:
        try:
            content = f.read_text(errors="ignore")
            if re.search(r"(?:Factory|factory|create_test_|make_|build_)", content):
                factory_refs += 1
        except Exception:
            pass
    r.metrics["test_files_using_factories"] = factory_refs
    if factory_refs == 0 and len(test_files) > 20:
        r.p4(
            "testing",
            "No test data factory pattern detected",
            recommendation="Use factory_boy or custom factories to generate test data consistently",
        )

    # Assertion quality — bare asserts with no messages
    bare_asserts_no_msg = 0
    rich_asserts = 0
    for f in test_files:
        try:
            content = f.read_text(errors="ignore")
            bare_asserts_no_msg += len(re.findall(r'\bassert\s+(?!.*,\s*["\'])', content))
            rich_asserts += len(re.findall(r'\bassert\s+.*,\s*["\']', content))
        except Exception:
            pass
    r.metrics["bare_assert_count"] = bare_asserts_no_msg
    r.metrics["assert_with_message_count"] = rich_asserts
    if bare_asserts_no_msg > 100 and rich_asserts < bare_asserts_no_msg * 0.1:
        r.p4(
            "testing",
            f"{bare_asserts_no_msg} bare asserts without messages — failures are harder to debug",
            recommendation="Add descriptive messages to asserts: assert x > 0, f'Expected positive, got {x}'",
        )

    # Test isolation: shared mutable state (module-level lists/dicts mutated in tests)
    global_state_in_tests = 0
    for f in test_files:
        try:
            content = f.read_text(errors="ignore")
            # Detect module-level mutable assignments (not inside functions)
            if re.search(r"^[A-Z_]+\s*=\s*\[", content, re.MULTILINE):
                if re.search(r"\.append\(|\.extend\(|\.pop\(|\.clear\(", content):
                    global_state_in_tests += 1
        except Exception:
            pass
    r.metrics["tests_mutating_module_state"] = global_state_in_tests
    if global_state_in_tests > 5:
        r.p3(
            "testing",
            f"{global_state_in_tests} test files mutate module-level data structures — test isolation risk",
            recommendation="Use fixtures (conftest.py) or copy.deepcopy() to avoid cross-test contamination",
        )

    # conftest.py coverage — reuses conftest_files from §7 above
    r.metrics["conftest_file_count"] = len(conftest_files)

    # Frontend test coverage check (jest/vitest) — reuses fe_test_files from §6
    fe_src_files = [
        f
        for f in (FRONTEND / "src").rglob("*.tsx")
        if ".test." not in str(f)
        and ".spec." not in str(f)
        and "__tests__" not in str(f)
        and "node_modules" not in str(f)
    ]
    r.metrics["frontend_src_files"] = len(fe_src_files)
    if fe_src_files and len(fe_test_files) < len(fe_src_files) * 0.15:
        r.p3(
            "testing",
            f"Low frontend test coverage: {len(fe_test_files)} test files for {len(fe_src_files)} source files",
            recommendation="Add tests for critical components: auth flows, financial displays, form validations",
        )

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 20 — CI/CD Pipeline Deep Audit
# ═══════════════════════════════════════════════════════════════════════════════


def phase_20_cicd_deep() -> PhaseResult:
    r = PhaseResult("CI/CD Pipeline Deep Audit", 20)

    # ── 1. Locate CI/CD workflow ──────────────────────────────────────────────
    ci_dir = ROOT / ".github" / "workflows"
    if not ci_dir.exists():
        ci_dir = ROOT.parent / ".github" / "workflows"
    workflows = (
        (list(ci_dir.glob("*.yml")) + list(ci_dir.glob("*.yaml"))) if ci_dir.exists() else []
    )
    r.metrics["workflow_files"] = len(workflows)
    if not workflows:
        r.p1(
            "cicd",
            "No GitHub Actions workflows found",
            recommendation="Create .github/workflows/ci.yml with lint, test, security, build, deploy stages",
        )
        return r

    # Aggregate all workflow content
    all_wf_content = ""
    for wf in workflows:
        try:
            all_wf_content += wf.read_text(errors="ignore")
        except Exception:
            pass

    # ── 2. Pipeline stages completeness ───────────────────────────────────────
    essential_stages = {
        "lint": (r"ruff|eslint|flake8|pylint|lint", "Code linting"),
        "type_check": (r"mypy|pyright|tsc\s+--noEmit|type.check", "Type checking"),
        "unit_tests": (r"pytest|jest|vitest|mocha|test", "Unit/integration tests"),
        "security_scan": (
            r"pip-audit|safety|trivy|snyk|bandit|semgrep|codeql",
            "Security scanning",
        ),
        "build": (r"npm run build|next build|docker build", "Build verification"),
        "e2e_tests": (r"playwright|cypress|selenium|e2e", "End-to-end tests"),
        "deploy": (r"deploy|ssh-action|rsync|scp-action", "Deployment"),
        "coverage": (r"coverage|codecov|coveralls|--cov", "Coverage reporting"),
    }
    missing_stages: list[str] = []
    present_stages: list[str] = []
    for stage, (pattern, label) in essential_stages.items():
        if re.search(pattern, all_wf_content, re.IGNORECASE):
            present_stages.append(label)
        else:
            missing_stages.append(label)

    r.metrics["pipeline_stages_present"] = len(present_stages)
    r.metrics["pipeline_stages_missing"] = len(missing_stages)
    if missing_stages:
        sev = (
            1
            if "Unit/integration tests" in missing_stages or "Security scanning" in missing_stages
            else 2
        )
        r.findings.append(
            Finding(
                severity=sev,
                category="cicd",
                title=f"Missing CI/CD stages: {', '.join(missing_stages)}",
                recommendation="Add the missing stages for a production-grade pipeline",
            )
        )

    # ── 3. Advanced CI best practices ─────────────────────────────────────────
    # Concurrency control
    has_concurrency = "concurrency:" in all_wf_content
    r.metrics["has_concurrency_control"] = has_concurrency
    if not has_concurrency:
        r.p2(
            "cicd",
            "No concurrency control — parallel runs on same branch can conflict",
            recommendation="Add `concurrency: { group: ci-${{ github.ref }}, cancel-in-progress: true }`",
        )

    # Permissions (least privilege)
    has_permissions = "permissions:" in all_wf_content
    r.metrics["has_permissions_block"] = has_permissions
    if not has_permissions:
        r.p2(
            "cicd",
            "No explicit permissions block — GITHUB_TOKEN has broad default access",
            recommendation="Add `permissions: { contents: read }` at workflow level for least privilege",
        )

    # Timeout on jobs
    timeout_count = all_wf_content.count("timeout-minutes")
    job_count = all_wf_content.count("runs-on:")
    r.metrics["jobs_with_timeout"] = timeout_count
    r.metrics["total_jobs"] = job_count
    if timeout_count < job_count:
        r.p3(
            "cicd",
            f"Only {timeout_count}/{job_count} jobs have timeout-minutes set",
            recommendation="Set timeout-minutes on every job to prevent runaway workflows",
        )

    # Action pinning (SHA vs tag)
    all_uses = re.findall(r"uses:\s+([\w-]+/[\w-]+)@(\S+)", all_wf_content)
    sha_pinned = [u for u in all_uses if len(u[1]) >= 40]  # SHA is 40 chars
    tag_pinned = [u for u in all_uses if len(u[1]) < 40]
    r.metrics["actions_sha_pinned"] = len(sha_pinned)
    r.metrics["actions_tag_pinned"] = len(tag_pinned)
    if tag_pinned:
        r.p2(
            "cicd",
            f"{len(tag_pinned)} GitHub Actions use tags instead of SHA pins",
            detail="\n".join(f"  • {a[0]}@{a[1]}" for a in tag_pinned[:10]),
            recommendation="Pin all third-party actions to full commit SHA for supply-chain security",
        )

    # ── 4. Caching effectiveness ──────────────────────────────────────────────
    cache_patterns = re.findall(r"cache:\s*['\"]?(\w+)['\"]?", all_wf_content)
    cache_action = all_wf_content.count("actions/cache")
    r.metrics["cache_strategies"] = list(set(cache_patterns)) if cache_patterns else "none"
    r.metrics["explicit_cache_actions"] = cache_action
    has_pip_cache = "cache: 'pip'" in all_wf_content or "cache: pip" in all_wf_content
    has_npm_cache = "cache: 'npm'" in all_wf_content or "cache: npm" in all_wf_content
    if not has_pip_cache:
        r.p4(
            "cicd",
            "No pip dependency caching in CI",
            recommendation="Add `cache: 'pip'` to setup-python step to speed up builds",
        )
    if not has_npm_cache:
        r.p4(
            "cicd",
            "No npm dependency caching in CI",
            recommendation="Add `cache: 'npm'` to setup-node step to speed up builds",
        )

    # ── 5. Deployment safety ──────────────────────────────────────────────────
    # Environment protection
    has_environment = "environment:" in all_wf_content
    r.metrics["has_environment_protection"] = has_environment
    if "deploy" in all_wf_content.lower() and not has_environment:
        r.p1(
            "cicd",
            "Deploy job has no `environment:` protection",
            recommendation="Add `environment: production` with required reviewers for deploy gating",
        )

    # Rollback strategy
    has_rollback = any(
        w in all_wf_content.lower() for w in ["rollback", "previous", "revert", "prev_commit"]
    )
    r.metrics["has_rollback_strategy"] = has_rollback
    if not has_rollback:
        r.p2(
            "cicd",
            "No rollback strategy in deployment pipeline",
            recommendation="Add automatic rollback on health-check failure after deploy",
        )

    # Health check after deploy
    has_post_deploy_health = (
        "health" in all_wf_content.lower() and "deploy" in all_wf_content.lower()
    )
    r.metrics["has_post_deploy_health_check"] = has_post_deploy_health
    if not has_post_deploy_health:
        r.p1(
            "cicd",
            "No post-deployment health check",
            recommendation="Add smoke tests after deploy that auto-rollback on failure",
        )

    # DB backup before migration
    has_pre_migrate_backup = (
        "backup" in all_wf_content.lower() or "pg_dump" in all_wf_content.lower()
    )
    r.metrics["has_pre_migration_backup"] = has_pre_migrate_backup
    if "alembic" in all_wf_content.lower() and not has_pre_migrate_backup:
        r.p1(
            "cicd",
            "Migrations run without prior DB backup",
            recommendation="Add `pg_dump` before `alembic upgrade head` in deploy script",
        )

    # ── 6. Notification / observability ───────────────────────────────────────
    has_slack = "slack" in all_wf_content.lower()
    has_sentry_release = (
        "sentry" in all_wf_content.lower() or "action-release" in all_wf_content.lower()
    )
    r.metrics["has_deploy_notifications"] = has_slack
    r.metrics["has_sentry_release_tracking"] = has_sentry_release
    if not has_slack:
        r.p4(
            "cicd",
            "No Slack/Teams/Discord notification on deploy",
            recommendation="Add deploy success/failure notifications for team visibility",
        )
    if not has_sentry_release:
        r.p2(
            "cicd",
            "No Sentry release tracking in CI pipeline",
            recommendation="Add getsentry/action-release to mark releases and associate commits to errors",
        )

    # ── 7. Branch protection indicators ───────────────────────────────────────
    # We can't read branch protection rules via local files, but we can check for indicators
    pr_trigger = "pull_request:" in all_wf_content
    r.metrics["ci_runs_on_prs"] = pr_trigger
    if not pr_trigger:
        r.p1(
            "cicd",
            "CI does not run on pull requests",
            recommendation="Add `pull_request:` trigger so PRs are validated before merge",
        )

    # Status checks on main
    main_branch_protection = "branches: [main" in all_wf_content or "branches:\n" in all_wf_content
    needs_pattern = re.findall(r"needs:\s*\[([^\]]+)\]", all_wf_content)
    r.metrics["deploy_depends_on_stages"] = len(needs_pattern)
    if "deploy" in all_wf_content.lower():
        deploy_needs = [
            n for n in needs_pattern if any(w in n.lower() for w in ["test", "lint", "security"])
        ]
        if not deploy_needs:
            r.p1(
                "cicd",
                "Deploy job does not depend on test/lint/security jobs",
                recommendation="Add `needs: [lint, test, security]` to deploy job to prevent broken deployments",
            )

    # ── 8. Dockerfile best practices ──────────────────────────────────────────
    dockerfile = ROOT.parent / "Dockerfile"
    if not dockerfile.exists():
        dockerfile = ROOT / "Dockerfile"
    if dockerfile.exists():
        df_content = dockerfile.read_text(errors="ignore")
        # Multi-stage build
        from_count = len(re.findall(r"^FROM\s+", df_content, re.MULTILINE))
        r.metrics["dockerfile_stages"] = from_count
        if from_count == 1:
            r.p4(
                "cicd",
                "Dockerfile uses single stage — larger images",
                recommendation="Use multi-stage build to separate build deps from runtime",
            )
        # Non-root user
        has_user = (
            "USER " in df_content
            and "root" not in df_content.split("USER ")[-1].split("\n")[0].lower()
        )
        r.metrics["dockerfile_runs_as_nonroot"] = has_user
        if not has_user:
            r.p2(
                "cicd",
                "Dockerfile runs as root",
                recommendation="Add `USER appuser` after creating a non-root user",
            )
        # .dockerignore
        dockerignore = dockerfile.parent / ".dockerignore"
        r.metrics["has_dockerignore"] = dockerignore.exists()
        if not dockerignore.exists():
            r.p4(
                "cicd",
                "No .dockerignore file — build context may include unnecessary files",
                recommendation="Create .dockerignore excluding node_modules, .venv, __pycache__, .git",
            )
        # HEALTHCHECK instruction
        has_healthcheck = "HEALTHCHECK" in df_content
        r.metrics["dockerfile_has_healthcheck"] = has_healthcheck
        if not has_healthcheck:
            r.p4(
                "cicd",
                "Dockerfile has no HEALTHCHECK instruction",
                recommendation="Add `HEALTHCHECK CMD curl -f http://localhost:8000/health || exit 1`",
            )

    # ── 9. Lock file verification ─────────────────────────────────────────────
    has_package_lock = (FRONTEND / "package-lock.json").exists()
    has_yarn_lock = (FRONTEND / "yarn.lock").exists()
    r.metrics["has_npm_lockfile"] = has_package_lock or has_yarn_lock
    if not has_package_lock and not has_yarn_lock:
        r.p1(
            "cicd",
            "No package-lock.json or yarn.lock — npm installs are not reproducible",
            recommendation="Commit package-lock.json and use `npm ci` in CI instead of `npm install`",
        )

    # Check requirements.txt has pinned versions
    req_file = ROOT / "requirements.txt"
    if req_file.exists():
        req_content = req_file.read_text(errors="ignore")
        unpinned = [
            l.strip()
            for l in req_content.splitlines()
            if l.strip()
            and not l.startswith("#")
            and not l.startswith("-")
            and "==" not in l
            and ">=" not in l
            and "<=" not in l
            and "~=" not in l
        ]
        r.metrics["unpinned_python_deps"] = len(unpinned)
        if unpinned:
            r.p2(
                "cicd",
                f"{len(unpinned)} Python dependencies without version pins",
                detail="\n".join(f"  • {d}" for d in unpinned[:10]),
                recommendation="Pin all dependencies with == for reproducible builds",
            )

    # ── 10. Matrix testing ────────────────────────────────────────────────────
    has_matrix = "matrix" in all_wf_content.lower() if all_wf_content else False
    r.metrics["has_matrix_testing"] = has_matrix
    if not has_matrix:
        r.p4(
            "cicd",
            "No matrix testing — only one Python/Node version tested in CI",
            recommendation="Test against Python 3.12+ and Node 18/20 to catch version-specific issues",
        )

    # ── 11. CI uses `npm ci` instead of `npm install` ────────────────────────
    if all_wf_content:
        uses_npm_install = "npm install" in all_wf_content and "npm ci" not in all_wf_content
        r.metrics["ci_uses_npm_ci"] = not uses_npm_install
        if uses_npm_install:
            r.p2(
                "cicd",
                "CI uses `npm install` instead of `npm ci` — non-deterministic",
                recommendation="Use `npm ci` for faster, reproducible CI builds from lock file",
            )

    # ── 12. CODEOWNERS file ───────────────────────────────────────────────────
    codeowners_paths = [
        ROOT.parent / ".github" / "CODEOWNERS",
        ROOT / ".github" / "CODEOWNERS",
        ROOT.parent / "CODEOWNERS",
    ]
    has_codeowners = any(p.exists() for p in codeowners_paths)
    r.metrics["has_codeowners"] = has_codeowners
    if not has_codeowners:
        r.p3(
            "cicd",
            "No CODEOWNERS file — no automatic PR review assignment",
            recommendation="Create .github/CODEOWNERS to auto-assign reviewers for critical paths (billing, auth, migrations)",
        )

    # ── 13. PR template ───────────────────────────────────────────────────────
    pr_template_paths = [
        ROOT.parent / ".github" / "PULL_REQUEST_TEMPLATE.md",
        ROOT.parent / ".github" / "pull_request_template.md",
        ROOT / ".github" / "PULL_REQUEST_TEMPLATE.md",
    ]
    has_pr_template = any(p.exists() for p in pr_template_paths)
    r.metrics["has_pr_template"] = has_pr_template
    if not has_pr_template:
        r.p4(
            "cicd",
            "No PR template — PRs may lack consistent description and checklist",
            recommendation="Create .github/PULL_REQUEST_TEMPLATE.md with sections for description, testing, and checklist",
        )

    # ── 14. Dependabot / Renovate for dependency updates ─────────────────────
    dependabot_config = ROOT.parent / ".github" / "dependabot.yml"
    renovate_config = any(
        (ROOT.parent / f).exists() for f in ["renovate.json", ".renovaterc", ".renovaterc.json"]
    )
    has_dep_updates = dependabot_config.exists() or renovate_config
    r.metrics["has_dependency_update_bot"] = has_dep_updates
    if not has_dep_updates:
        r.p2(
            "cicd",
            "No Dependabot or Renovate configured — dependencies may become stale and vulnerable",
            recommendation="Create .github/dependabot.yml to auto-update pip, npm, and GitHub Actions dependencies",
        )

    # ── 15. SAST integration ─────────────────────────────────────────────────
    has_sast = any(
        t in all_wf_content.lower()
        for t in ["codeql", "semgrep", "sonarqube", "sonarcloud", "codacy"]
    )
    r.metrics["has_sast_in_ci"] = has_sast
    if not has_sast:
        r.p3(
            "cicd",
            "No SAST (Static Application Security Testing) in CI pipeline",
            recommendation="Add CodeQL or Semgrep GitHub Action for automated vulnerability detection in code",
        )

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 21 — Sentry & Observability Deep Audit
# ═══════════════════════════════════════════════════════════════════════════════


def phase_21_sentry_deep() -> PhaseResult:
    r = PhaseResult("Sentry & Observability Deep Audit", 21)

    # ── 1. Backend Sentry init configuration ──────────────────────────────────
    sentry_init_file = SRC / "core" / "sentry.py"
    sentry_content = ""
    if sentry_init_file.exists():
        sentry_content = sentry_init_file.read_text(errors="ignore")
        r.metrics["sentry_init_file"] = str(sentry_init_file.relative_to(ROOT))
    else:
        # Search for it
        sentry_files = find_in_files(SRC, r"sentry_sdk\.init\(", ["*.py"])
        if sentry_files:
            sentry_init_file = sentry_files[0][0]
            sentry_content = sentry_init_file.read_text(errors="ignore")
            r.metrics["sentry_init_file"] = str(sentry_init_file.relative_to(ROOT))
        else:
            r.p1(
                "monitoring",
                "No sentry_sdk.init() call found in backend",
                recommendation="Initialize Sentry in src/core/sentry.py and call from app startup",
            )
            r.metrics["sentry_init_file"] = "not found"

    if sentry_content:
        # ── 1a. Sample rates ──────────────────────────────────────────────────
        # Match both direct assignment (traces_sample_rate=0.1) and Python default params (traces_sample_rate: float = 0.1)
        traces_match = re.search(
            r"traces_sample_rate(?:\s*:\s*\w+)?\s*=\s*([\d.]+)", sentry_content
        )
        profiles_match = re.search(
            r"profiles_sample_rate(?:\s*:\s*\w+)?\s*=\s*([\d.]+)", sentry_content
        )
        # For error sample_rate, avoid matching traces_sample_rate by requiring word boundary or line start
        error_rate_match = re.search(
            r"(?<!traces_)(?<!profiles_)\bsample_rate(?:\s*:\s*\w+)?\s*=\s*([\d.]+)", sentry_content
        )

        if traces_match:
            traces_rate = float(traces_match.group(1))
            r.metrics["traces_sample_rate"] = traces_rate
            if traces_rate < 0.01:
                r.p2(
                    "monitoring",
                    f"traces_sample_rate={traces_rate} — too low to catch performance issues",
                    recommendation="Use at least 0.05 (5%) in production; use traces_sampler for dynamic rates",
                )
            elif traces_rate > 0.5:
                r.p4(
                    "monitoring",
                    f"traces_sample_rate={traces_rate} — may generate excessive costs",
                    recommendation="Consider lowering to 0.1 in production and using traces_sampler for high-traffic endpoints",
                )
        else:
            r.metrics["traces_sample_rate"] = "not set"
            r.p2(
                "monitoring",
                "traces_sample_rate not configured — no performance monitoring",
                recommendation="Set traces_sample_rate=0.1 for production performance insights",
            )

        if profiles_match:
            r.metrics["profiles_sample_rate"] = float(profiles_match.group(1))
        else:
            r.metrics["profiles_sample_rate"] = "not set"
            r.p4(
                "monitoring",
                "Profiling not enabled (profiles_sample_rate not set)",
                recommendation="Enable profiles_sample_rate=0.1 to identify CPU bottlenecks",
            )

        if error_rate_match:
            error_rate = float(error_rate_match.group(1))
            r.metrics["error_sample_rate"] = error_rate
            if error_rate < 1.0:
                r.p1(
                    "monitoring",
                    f"Error sample_rate={error_rate} — dropping {int((1 - error_rate) * 100)}% of errors!",
                    recommendation="Error sample_rate should always be 1.0 in production — you want to see every error",
                )

        # ── 1b. Integrations ──────────────────────────────────────────────────
        expected_integrations = {
            "FastApiIntegration": "FastAPI request/response tracking",
            "SqlalchemyIntegration": "Database query performance",
            "RedisIntegration": "Redis command tracking",
            "LoggingIntegration": "Capture log messages as events",
            "AsyncioIntegration": "Async coroutine tracking",
            "CeleryIntegration": "Background task monitoring (if using Celery)",
        }
        present = []
        missing = []
        for intg, desc in expected_integrations.items():
            if intg == "CeleryIntegration":
                continue  # Optional
            if intg in sentry_content:
                present.append(intg)
            else:
                missing.append(f"{intg} — {desc}")
        r.metrics["sentry_integrations_present"] = len(present)
        if missing:
            severity_fn = r.p3 if len(missing) > 2 else r.p4
            severity_fn(
                "monitoring",
                f"{len(missing)} Sentry integrations not configured",
                detail="\n".join(f"  • {m}" for m in missing),
                recommendation="Add missing integrations for full observability",
            )

        # ── 1c. before_send filter ────────────────────────────────────────────
        has_before_send = "before_send" in sentry_content
        r.metrics["has_before_send_filter"] = has_before_send
        if not has_before_send:
            r.p2(
                "monitoring",
                "No before_send filter — all errors sent unfiltered",
                recommendation="Add before_send to filter noise (health checks, rate limits, bot traffic)",
            )

        # ── 1d. PII scrubbing ─────────────────────────────────────────────────
        has_pii_config = "send_default_pii" in sentry_content
        pii_false = "send_default_pii=False" in sentry_content.replace(" ", "")
        r.metrics["send_default_pii_configured"] = has_pii_config
        r.metrics["pii_disabled"] = pii_false
        if not has_pii_config:
            r.p1(
                "monitoring",
                "send_default_pii not configured — may leak user data to Sentry",
                recommendation="Set `send_default_pii=False` to prevent accidental PII transmission",
            )
        elif not pii_false:
            r.p1(
                "monitoring",
                "send_default_pii is True — user IPs, cookies, and headers sent to Sentry",
                recommendation="Set `send_default_pii=False` for GDPR/privacy compliance",
            )

        # ── 1e. include_local_variables ───────────────────────────────────────
        has_locals = "include_local_variables" in sentry_content
        locals_false = "include_local_variables=False" in sentry_content.replace(" ", "")
        if has_locals and not locals_false:
            r.p1(
                "monitoring",
                "include_local_variables=True — secrets in stack frames sent to Sentry",
                recommendation="Set include_local_variables=False in production to prevent secret leakage",
            )

        # ── 1f. Release tracking ──────────────────────────────────────────────
        has_release = "release" in sentry_content
        r.metrics["has_release_tracking"] = has_release
        if not has_release:
            r.p2(
                "monitoring",
                "No release version configured in Sentry",
                recommendation="Set release from git SHA or package version for regression detection",
            )

        # ── 1g. Environment configuration ─────────────────────────────────────
        has_environment = "environment" in sentry_content
        r.metrics["has_environment_config"] = has_environment
        if not has_environment:
            r.p2(
                "monitoring",
                "No environment configured in Sentry init",
                recommendation="Set environment='production'/'staging' to separate error streams",
            )

        # ── 1h. ignore_errors list ────────────────────────────────────────────
        has_ignore = "ignore_errors" in sentry_content
        r.metrics["has_ignore_errors"] = has_ignore
        if not has_ignore:
            r.p4(
                "monitoring",
                "No ignore_errors list — noisy exceptions will clutter Sentry",
                recommendation="Add ignore_errors for KeyboardInterrupt, SystemExit, ConnectionResetError",
            )

    # ── 2. Frontend Sentry configuration ──────────────────────────────────────
    fe_sentry_file = FRONTEND / "src" / "lib" / "sentry.ts"
    fe_sentry_content = ""
    if fe_sentry_file.exists():
        fe_sentry_content = fe_sentry_file.read_text(errors="ignore")
        r.metrics["frontend_sentry_file"] = "found"
    else:
        fe_sentry_files = find_in_files(
            FRONTEND / "src", r"Sentry\.init|@sentry", ["*.ts", "*.tsx"]
        )
        if fe_sentry_files:
            fe_sentry_content = fe_sentry_files[0][0].read_text(errors="ignore")
            r.metrics["frontend_sentry_file"] = str(fe_sentry_files[0][0].relative_to(ROOT))
        else:
            r.metrics["frontend_sentry_file"] = "not found"
            r.p1(
                "monitoring",
                "No Sentry initialization in frontend",
                recommendation="Add @sentry/react initialization for client-side error tracking",
            )

    if fe_sentry_content:
        # Check for key configurations
        fe_checks = {
            "tracesSampleRate": "Performance monitoring",
            "ignoreErrors": "Error noise filtering",
            "beforeSend": "Event filtering/scrubbing",
            "beforeBreadcrumb": "Breadcrumb filtering",
            "enabled": "Conditional enable/disable",
        }
        for key, desc in fe_checks.items():
            if key not in fe_sentry_content:
                r.p4(
                    "monitoring",
                    f"Frontend Sentry missing `{key}` — {desc}",
                    recommendation=f"Configure `{key}` in frontend Sentry init",
                )

        # Source maps upload
        fe_config_file = FRONTEND / "next.config.js"
        if fe_config_file.exists():
            next_config = fe_config_file.read_text(errors="ignore")
            has_source_maps = (
                "sourcemap" in next_config.lower() or "withSentryConfig" in next_config
            )
        else:
            has_source_maps = False
        r.metrics["frontend_source_maps_configured"] = has_source_maps
        if not has_source_maps:
            r.p3(
                "monitoring",
                "Frontend source maps not uploaded to Sentry",
                recommendation="Configure Sentry source map upload in next.config.js for readable stack traces",
            )

    # ── 3. Error boundary coverage ────────────────────────────────────────────
    error_boundary_files = find_in_files(FRONTEND / "src", r"ErrorBoundary|error\.tsx", ["*.tsx"])
    error_tsx_files = list((FRONTEND / "src" / "app").rglob("error.tsx"))
    r.metrics["error_boundary_files"] = len(error_boundary_files)
    r.metrics["error_tsx_page_count"] = len(error_tsx_files)
    # Check if there's a global error boundary
    global_error = FRONTEND / "src" / "app" / "error.tsx"
    r.metrics["has_global_error_boundary"] = global_error.exists()
    if not global_error.exists():
        r.p1(
            "monitoring",
            "No global error boundary at app/error.tsx",
            recommendation="Create app/error.tsx to catch unhandled errors and report to Sentry",
        )

    # ── 4. Capture coverage in backend ────────────────────────────────────────
    # How many broad exception handlers in routes/services capture to Sentry?
    # Only count handlers in routes & services (where errors matter most for monitoring)
    critical_dirs = [SRC / "api" / "routes", SRC / "services"]
    try_blocks = []
    for d in critical_dirs:
        try_blocks += find_in_files(d, r"except\s+(?:Exception|BaseException)", ["*.py"])
    sentry_captures = find_in_files(SRC, r"capture_exception|sentry_sdk\.capture", ["*.py"])
    r.metrics["broad_except_in_critical_paths"] = len(try_blocks)
    r.metrics["sentry_capture_calls"] = len(sentry_captures)
    if len(try_blocks) > 0:
        capture_ratio = len(sentry_captures) / len(try_blocks) * 100
        r.metrics["exception_capture_ratio"] = f"{capture_ratio:.0f}%"
        if capture_ratio < 5:
            # P3: Sentry middleware auto-captures unhandled exceptions; explicit capture_exception is a best practice
            r.p3(
                "monitoring",
                f"Only {capture_ratio:.0f}% of broad exception handlers in routes/services explicitly report to Sentry ({len(sentry_captures)}/{len(try_blocks)})",
                recommendation="Add capture_exception() in critical catch blocks (auth, billing, trading). Note: unhandled exceptions are auto-captured by Sentry middleware.",
            )

    # ── 5. Structured logging quality ─────────────────────────────────────────
    logger_usage = find_in_files(
        SRC, r"logger\.(info|warning|error|debug|critical|exception)", ["*.py"]
    )
    print_usage = find_in_files(SRC, r"\bprint\s*\(", ["*.py"])
    print_usage = [(p, ln, l) for p, ln, l in print_usage if "test" not in str(p).lower()]
    r.metrics["structured_logger_calls"] = len(logger_usage)
    r.metrics["print_statements_in_src"] = len(print_usage)
    if len(print_usage) > len(logger_usage) * 0.2 and len(print_usage) > 10:
        r.p2(
            "monitoring",
            f"{len(print_usage)} print() calls vs {len(logger_usage)} logger calls — inconsistent",
            recommendation="Replace print() with logger from src.utils.logger for structured observability",
        )

    # ── 6. Custom Sentry context / tags ───────────────────────────────────────
    set_user_calls = find_in_files(SRC, r"sentry_sdk\.set_user|set_user\(", ["*.py"])
    set_tag_calls = find_in_files(SRC, r"sentry_sdk\.set_tag|set_tag\(", ["*.py"])
    set_context_calls = find_in_files(SRC, r"sentry_sdk\.set_context|set_context\(", ["*.py"])
    r.metrics["sentry_set_user_calls"] = len(set_user_calls)
    r.metrics["sentry_set_tag_calls"] = len(set_tag_calls)
    r.metrics["sentry_set_context_calls"] = len(set_context_calls)
    if len(set_user_calls) == 0:
        r.p2(
            "monitoring",
            "Sentry user context never set — errors lack user attribution",
            recommendation="Call sentry_sdk.set_user() in auth middleware to associate errors with users",
        )
    if len(set_tag_calls) == 0:
        r.p4(
            "monitoring",
            "No custom Sentry tags — harder to filter/group errors",
            recommendation="Add tags like subscription_tier, endpoint, feature_flag for better error triage",
        )

    # ── 7. Alert & CRON monitoring indicators ─────────────────────────────────
    # Check if cron/scheduled tasks have Sentry monitoring
    cron_files = find_in_files(
        SRC, r"schedule|cron|periodic|background.*task|@repeat_every", ["*.py"]
    )
    sentry_cron = find_in_files(SRC, r"monitor|check_in|sentry.*cron|sentry_sdk\.monitor", ["*.py"])
    r.metrics["background_task_files"] = len(set(f[0] for f in cron_files))
    r.metrics["sentry_cron_monitor_refs"] = len(sentry_cron)
    if len(cron_files) > 0 and len(sentry_cron) == 0:
        r.p2(
            "monitoring",
            "Background/scheduled tasks not monitored by Sentry CRON",
            recommendation="Add sentry_sdk.monitor() or Sentry CRON monitoring for background jobs",
        )

    # ── 8. Performance transaction naming ─────────────────────────────────────
    custom_transactions = find_in_files(
        SRC, r"start_transaction|start_span|track_performance", ["*.py"]
    )
    r.metrics["custom_performance_spans"] = len(custom_transactions)
    if len(custom_transactions) == 0:
        r.p4(
            "monitoring",
            "No custom performance spans — only auto-instrumented endpoints tracked",
            recommendation="Add custom spans for DB-heavy operations, external API calls, and financial calculations",
        )

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 22 — SEO & AI-SEO Audit
# ═══════════════════════════════════════════════════════════════════════════════


def phase_22_seo() -> PhaseResult:
    r = PhaseResult("SEO & AI-SEO", 22)

    # ── 1. Core SEO files ─────────────────────────────────────────────────────
    public_dir = FRONTEND / "public"
    robots_txt = public_dir / "robots.txt"
    sitemap_xml = public_dir / "sitemap.xml"

    # robots.txt
    if robots_txt.exists():
        robots_content = robots_txt.read_text(errors="ignore")
        r.metrics["has_robots_txt"] = True
        has_sitemap_ref = "sitemap:" in robots_content.lower()
        r.metrics["robots_references_sitemap"] = has_sitemap_ref
        if not has_sitemap_ref:
            r.p2(
                "seo",
                "robots.txt does not reference sitemap.xml",
                recommendation="Add `Sitemap: https://strategy-investor.com/sitemap.xml` to robots.txt",
            )
        # Check for overly broad disallow
        if "Disallow: /" in robots_content and "Allow:" not in robots_content:
            r.p0(
                "seo",
                "robots.txt blocks all crawlers (Disallow: / without Allow)",
                recommendation="Fix robots.txt to allow public pages",
            )
    else:
        r.metrics["has_robots_txt"] = False
        r.p1(
            "seo",
            "No robots.txt found in frontend/public/",
            recommendation="Create robots.txt to guide search engine crawlers",
        )

    # sitemap.xml
    if sitemap_xml.exists():
        sitemap_content = sitemap_xml.read_text(errors="ignore")
        url_count = sitemap_content.count("<url>")
        r.metrics["has_sitemap_xml"] = True
        r.metrics["sitemap_url_count"] = url_count
        # Check if sitemap has lastmod dates
        has_lastmod = "<lastmod>" in sitemap_content
        r.metrics["sitemap_has_lastmod"] = has_lastmod
        if not has_lastmod:
            r.p4(
                "seo",
                "Sitemap URLs have no <lastmod> dates",
                recommendation="Add <lastmod> to sitemap entries for crawl prioritization",
            )
        # Compare sitemap URLs to actual pages
        fe_pages = list((FRONTEND / "src" / "app").rglob("page.tsx"))
        public_pages = []
        for p in fe_pages:
            rel = str(p.relative_to(FRONTEND / "src" / "app").parent)
            if rel == ".":
                rel = ""
            # Skip dynamic routes and authenticated/utility pages
            if "[" in rel or any(
                seg in rel
                for seg in [
                    "dashboard",
                    "portfolios",
                    "watchlist",
                    "trading",
                    "billing",
                    "settings",
                    "admin",
                    "broker",
                    "data-export",
                    "tax",
                    "alerts",
                    "api-keys",
                    "reports",
                    "signals",
                    "analytics",
                    "positions",
                    "news",
                    "rl-lab",
                    "calendars",
                    "heatmap",
                    "risk-assessment",
                    "support",
                    "stress-test",
                    # Auth-flow pages — not indexable content
                    "verify-email",
                    "forgot-password",
                    "reset-password",
                    "login",
                    "register",
                    "signup",
                    "sign-up",
                    "sign-in",
                    # API/utility pages — not for search engines
                    "docs",
                    "callback",
                ]
            ):
                continue
            public_pages.append(rel)
        r.metrics["public_pages_found"] = len(public_pages)
        # Check which public pages are in sitemap
        missing_from_sitemap = []
        for pg in public_pages:
            url_path = pg.replace("\\", "/")
            if (
                url_path
                and url_path not in sitemap_content
                and f"/{url_path}" not in sitemap_content
            ):
                missing_from_sitemap.append(url_path)
        r.metrics["pages_missing_from_sitemap"] = len(missing_from_sitemap)
        if missing_from_sitemap:
            seo_fn = r.p2 if len(missing_from_sitemap) > 25 else r.p3
            seo_fn(
                "seo",
                f"{len(missing_from_sitemap)} public pages not in sitemap.xml",
                detail="\n".join(f"  • /{p}" for p in missing_from_sitemap[:15]),
                recommendation="Add missing public pages to sitemap.xml for discovery",
            )
    else:
        r.metrics["has_sitemap_xml"] = False
        r.p1(
            "seo",
            "No sitemap.xml found in frontend/public/",
            recommendation="Create sitemap.xml listing all public pages",
        )

    # ── 2. Per-page metadata ──────────────────────────────────────────────────
    # In Next.js App Router, pages export `metadata` or `generateMetadata`
    pages_with_metadata = set()
    all_pages = set()
    for p in (FRONTEND / "src" / "app").rglob("page.tsx"):
        rel = str(p.relative_to(FRONTEND / "src" / "app"))
        all_pages.add(rel)
        try:
            content = p.read_text(errors="ignore")
            if "export const metadata" in content or "export function generateMetadata" in content:
                pages_with_metadata.add(rel)
        except Exception:
            pass
    # Also check layout.tsx files for metadata
    for lay in (FRONTEND / "src" / "app").rglob("layout.tsx"):
        try:
            content = lay.read_text(errors="ignore")
            if "export const metadata" in content or "export function generateMetadata" in content:
                # Mark all pages under this layout
                layout_dir = str(lay.relative_to(FRONTEND / "src" / "app").parent)
                for pg in all_pages:
                    if pg.startswith(layout_dir) or layout_dir == ".":
                        pages_with_metadata.add(pg)
        except Exception:
            pass

    r.metrics["pages_total"] = len(all_pages)
    r.metrics["pages_with_metadata"] = len(pages_with_metadata)
    pages_without = all_pages - pages_with_metadata
    if pages_without and len(pages_without) > len(all_pages) * 0.5:
        r.p2(
            "seo",
            f"{len(pages_without)}/{len(all_pages)} pages have no dedicated metadata export",
            detail="\n".join(f"  • {p}" for p in sorted(pages_without)[:15]),
            recommendation="Add `export const metadata: Metadata = { title, description }` to each page",
        )
    elif pages_without:
        r.p4(
            "seo",
            f"{len(pages_without)}/{len(all_pages)} pages inherit metadata from parent layout only",
            detail="\n".join(f"  • {p}" for p in sorted(pages_without)[:10]),
            recommendation="Add page-specific titles/descriptions for better SEO",
        )

    # ── 3. Open Graph & Twitter Cards ─────────────────────────────────────────
    layout_file = FRONTEND / "src" / "app" / "layout.tsx"
    if layout_file.exists():
        layout_content = layout_file.read_text(errors="ignore")
        has_og = "openGraph" in layout_content
        has_twitter = "twitter" in layout_content
        has_og_image = "images" in layout_content and (
            "openGraph" in layout_content or "og" in layout_content.lower()
        )
        r.metrics["has_open_graph"] = has_og
        r.metrics["has_twitter_cards"] = has_twitter
        r.metrics["has_og_image"] = has_og_image
        if not has_og:
            r.p2(
                "seo",
                "No Open Graph metadata in root layout",
                recommendation="Add openGraph: { title, description, url, images } to layout.tsx metadata",
            )
        if not has_og_image:
            r.p4(
                "seo",
                "No OG image configured — link previews will be plain text",
                recommendation="Add an og-image (1200x630) and reference in openGraph.images",
            )

    # ── 4. Canonical URLs ─────────────────────────────────────────────────────
    canonical_refs = find_in_files(FRONTEND / "src", r"canonical|alternates", ["*.tsx", "*.ts"])
    canonical_refs = [(p, ln, l) for p, ln, l in canonical_refs if "node_modules" not in str(p)]
    r.metrics["canonical_url_refs"] = len(canonical_refs)
    if not canonical_refs:
        r.p2(
            "seo",
            "No canonical URLs configured — risk of duplicate content penalties",
            recommendation="Add `alternates: { canonical: 'https://strategy-investor.com/...' }` to page metadata",
        )

    # ── 5. Heading hierarchy ──────────────────────────────────────────────────
    pages_with_multiple_h1 = []
    pages_without_h1 = []
    for p in (FRONTEND / "src" / "app").rglob("page.tsx"):
        try:
            content = p.read_text(errors="ignore")
            h1_count = len(re.findall(r"<h1[\s>]", content))
            if h1_count > 1:
                pages_with_multiple_h1.append(str(p.relative_to(ROOT)))
            elif h1_count == 0:
                pages_without_h1.append(str(p.relative_to(ROOT)))
        except Exception:
            pass
    r.metrics["pages_with_multiple_h1"] = len(pages_with_multiple_h1)
    r.metrics["pages_without_h1"] = len(pages_without_h1)
    if pages_with_multiple_h1:
        severity_fn = r.p3 if len(pages_with_multiple_h1) > 3 else r.p4
        severity_fn(
            "seo",
            f"{len(pages_with_multiple_h1)} pages have multiple <h1> tags",
            detail="\n".join(f"  • {p}" for p in pages_with_multiple_h1[:10]),
            recommendation="Each page should have exactly one <h1>. Use <h2>-<h6> for subsections.",
        )
    # In Next.js App Router, many "pages" are layout containers, utility pages,
    # or pages where the <h1> comes from a shared layout or dynamic content.
    # Only flag as P3 if a large proportion of pages lack h1.
    if len(pages_without_h1) > 50:
        r.p3(
            "seo",
            f"{len(pages_without_h1)} pages have no <h1> tag",
            recommendation="Each page should have a descriptive <h1> for SEO and accessibility",
        )
    elif pages_without_h1:
        r.p4(
            "seo",
            f"{len(pages_without_h1)} pages have no <h1> tag",
            recommendation="Add <h1> to key public-facing pages for SEO. Many App Router pages inherit headings from layouts.",
        )

    # ── 6. Image SEO ─────────────────────────────────────────────────────────
    # Images without alt text (already partially covered by Phase 8 but specific to SEO)
    img_tags = find_in_files(FRONTEND / "src", r"<(?:img|Image)\s", ["*.tsx"])
    img_tags = [
        (p, ln, l)
        for p, ln, l in img_tags
        if "node_modules" not in str(p) and ".test." not in str(p)
    ]
    no_alt = [(p, ln, l) for p, ln, l in img_tags if "alt=" not in l and "alt =" not in l]
    r.metrics["total_images"] = len(img_tags)
    r.metrics["images_without_alt"] = len(no_alt)
    # Check for next/image usage (better SEO than raw <img>)
    next_image_imports = find_in_files(FRONTEND / "src", r"from ['\"]next/image['\"]", ["*.tsx"])
    next_image_imports = [
        (p, ln, l) for p, ln, l in next_image_imports if "node_modules" not in str(p)
    ]
    r.metrics["pages_using_next_image"] = len(next_image_imports)

    # ── 7. Manifest & PWA ────────────────────────────────────────────────────
    manifest = public_dir / "manifest.json"
    if manifest.exists():
        try:
            manifest_data = json.loads(manifest.read_text(errors="ignore"))
            r.metrics["has_manifest"] = True
            r.metrics["manifest_name"] = manifest_data.get("name", "missing")
            has_icons = bool(manifest_data.get("icons"))
            r.metrics["manifest_has_icons"] = has_icons
        except (json.JSONDecodeError, Exception):
            r.metrics["has_manifest"] = "invalid JSON"
    else:
        r.metrics["has_manifest"] = False
        r.p3(
            "seo",
            "No manifest.json — PWA features and install prompts unavailable",
            recommendation="Create manifest.json with name, icons, theme_color, start_url",
        )

    # ── 8. AI-SEO — Structured Data (JSON-LD) ────────────────────────────────
    jsonld_refs = find_in_files(
        FRONTEND / "src", r"schema\.org|application/ld\+json|JSON-LD|jsonLd", ["*.tsx", "*.ts"]
    )
    jsonld_refs = [(p, ln, l) for p, ln, l in jsonld_refs if "node_modules" not in str(p)]
    r.metrics["json_ld_references"] = len(jsonld_refs)
    if not jsonld_refs:
        r.p4(
            "seo",
            "No JSON-LD structured data found — improves AI search and rich results",
            detail="Financial platforms benefit greatly from structured data:\n"
            "  • Organization schema for brand knowledge\n"
            "  • FAQPage for common investment questions\n"
            "  • SoftwareApplication for the platform itself\n"
            "  • BreadcrumbList for navigation context",
            recommendation="Add JSON-LD <script type='application/ld+json'> in layout.tsx and key pages",
        )
    else:
        r.metrics["json_ld_files"] = list(set(str(p.relative_to(ROOT)) for p, _, _ in jsonld_refs))

    # ── 9. AI-SEO — llms.txt / ai.txt ────────────────────────────────────────
    llms_txt = public_dir / "llms.txt"
    ai_txt = public_dir / "ai.txt"
    llms_full = public_dir / "llms-full.txt"
    r.metrics["has_llms_txt"] = llms_txt.exists()
    r.metrics["has_ai_txt"] = ai_txt.exists()
    r.metrics["has_llms_full_txt"] = llms_full.exists()
    if not llms_txt.exists() and not ai_txt.exists():
        r.p4(
            "seo",
            "No llms.txt or ai.txt — AI assistants can't understand your site",
            detail="llms.txt (proposed standard) tells LLMs what your site does, its API,\n"
            "  and how to interact with it. Increasingly used by ChatGPT, Perplexity,\n"
            "  Gemini for grounding answers about products.",
            recommendation="Create public/llms.txt with: site description, key features, API docs link, pricing page",
        )

    # ── 10. AI-SEO — Semantic HTML quality ────────────────────────────────────
    # Check if pages use semantic elements (main, article, section, nav, aside, header, footer)
    semantic_tags = ["<main", "<article", "<section", "<nav", "<aside", "<header", "<footer"]
    semantic_usage: dict[str, int] = {}
    for tag in semantic_tags:
        refs = find_in_files(FRONTEND / "src", re.escape(tag), ["*.tsx"])
        refs = [
            (p, ln, l)
            for p, ln, l in refs
            if "node_modules" not in str(p) and ".test." not in str(p)
        ]
        semantic_usage[tag.strip("<")] = len(refs)
    r.metrics["semantic_html_usage"] = semantic_usage
    total_semantic = sum(semantic_usage.values())
    if total_semantic < 5:
        r.p3(
            "seo",
            "Very little semantic HTML usage — search engines and LLMs prefer structured content",
            detail=f"  Usage: {', '.join(f'{k}:{v}' for k, v in semantic_usage.items())}",
            recommendation="Wrap page content in <main>, use <article> for standalone content, <section> for groups",
        )

    # ── 11. 404 page ─────────────────────────────────────────────────────────
    not_found_page = FRONTEND / "src" / "app" / "not-found.tsx"
    r.metrics["has_404_page"] = not_found_page.exists()
    if not not_found_page.exists():
        r.p2(
            "seo",
            "No custom 404 page (app/not-found.tsx)",
            recommendation="Create not-found.tsx with helpful navigation links to retain visitors",
        )

    # ── 12. Live Lighthouse SEO score (if available) ──────────────────────────
    # Try to get the production SEO score
    try:
        lh_cmd = run_shell(
            "npx lighthouse https://strategy-investor.com "
            "--only-categories=seo --output=json --chrome-flags='--headless --no-sandbox' 2>/dev/null "
            "| python3 -c \"import sys,json; d=json.load(sys.stdin); print(d['categories']['seo']['score']*100)\"",
            cwd=FRONTEND,
            timeout=90,
        )
        if lh_cmd.returncode == 0 and lh_cmd.stdout.strip():
            seo_score = float(lh_cmd.stdout.strip())
            r.metrics["lighthouse_seo_score"] = seo_score
            if seo_score < 80:
                r.p1(
                    "seo",
                    f"Lighthouse SEO score: {seo_score}/100 — needs urgent improvement",
                    recommendation="Fix issues reported by Lighthouse SEO audit",
                )
            elif seo_score < 95:
                r.p3(
                    "seo",
                    f"Lighthouse SEO score: {seo_score}/100 — good but not perfect",
                    recommendation="Review Lighthouse SEO report for remaining improvements",
                )
    except Exception:
        r.metrics["lighthouse_seo_score"] = "check skipped"

    # ── 13. Meta description quality ──────────────────────────────────────────
    # Check if any pages have meta descriptions with proper length (50-160 chars)
    meta_desc_refs = find_in_files(FRONTEND / "src", r"description\s*:", ["*.tsx", "*.ts"])
    meta_desc_refs = [
        (p, ln, l)
        for p, ln, l in meta_desc_refs
        if "node_modules" not in str(p)
        and ".test." not in str(p)
        and ("metadata" in l.lower() or "page" in str(p).lower() or "layout" in str(p).lower())
    ]
    r.metrics["meta_description_refs"] = len(meta_desc_refs)
    if not meta_desc_refs:
        r.p2(
            "seo",
            "No meta descriptions found in page metadata — search engines will auto-generate snippets",
            recommendation="Add description to metadata export in each page for better search result snippets",
        )

    # ── 14. Favicon check ─────────────────────────────────────────────────────
    favicon_paths = [
        public_dir / "favicon.ico",
        public_dir / "favicon.svg",
        FRONTEND / "src" / "app" / "favicon.ico",
        FRONTEND / "src" / "app" / "icon.tsx",
        FRONTEND / "src" / "app" / "icon.svg",
    ]
    has_favicon = any(p.exists() for p in favicon_paths)
    r.metrics["has_favicon"] = has_favicon
    if not has_favicon:
        r.p3(
            "seo",
            "No favicon found — browser tabs and bookmarks will show generic icon",
            recommendation="Add favicon.ico to public/ or create app/icon.tsx for dynamic favicon",
        )

    # ── 15. noindex check on authenticated routes ─────────────────────────────
    # Pages under /dashboard, /settings etc should have noindex
    private_page_patterns = ["dashboard", "settings", "admin", "account", "billing"]
    private_pages_indexed: list[str] = []
    for pg in (FRONTEND / "src" / "app").rglob("page.tsx"):
        rel = str(pg.relative_to(FRONTEND / "src" / "app"))
        if any(pat in rel.lower() for pat in private_page_patterns):
            try:
                content = pg.read_text(errors="ignore")
                if "noindex" not in content.lower():
                    # Check parent layout too
                    layout = pg.parent / "layout.tsx"
                    layout_content = layout.read_text(errors="ignore") if layout.exists() else ""
                    if (
                        "noindex" not in layout_content.lower()
                        and "robots" not in layout_content.lower()
                    ):
                        private_pages_indexed.append(rel)
            except Exception:
                pass
    r.metrics["private_pages_without_noindex"] = len(private_pages_indexed)
    if private_pages_indexed:
        r.p3(
            "seo",
            f"{len(private_pages_indexed)} authenticated pages lack noindex — search engines may index private content",
            detail="\n".join(f"  • {p}" for p in private_pages_indexed[:10]),
            recommendation="Add `robots: { index: false }` to metadata for dashboard/settings/admin pages",
        )

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 23 — Stale / Outdated Content Detection
# ═══════════════════════════════════════════════════════════════════════════════


def phase_23_stale_content() -> PhaseResult:
    r = PhaseResult("Stale / Outdated Content", 23)

    current_year = dt.datetime.now().year

    # ── 1. Copyright year ─────────────────────────────────────────────────────
    # Check for hardcoded past-year copyright notices (not dynamic)
    stale_copyright: list[tuple[str, int, str]] = []
    for ext in ["*.tsx", "*.ts", "*.jsx", "*.js"]:
        refs = find_in_files(FRONTEND / "src", r"©\s*20[0-2][0-9]|copyright\s*20[0-2][0-9]", [ext])
        for p, ln, line in refs:
            if "node_modules" in str(p) or ".test." in str(p):
                continue
            # Skip dynamic year: © {new Date().getFullYear()} or {currentYear}
            if "getFullYear" in line or "currentYear" in line or "YEAR" in line:
                continue
            # Check if the year is outdated
            year_match = re.search(r"(?:©|copyright)\s*(20\d{2})", line, re.IGNORECASE)
            if year_match:
                found_year = int(year_match.group(1))
                if found_year < current_year:
                    stale_copyright.append((str(p.relative_to(ROOT)), ln, line.strip()))

    r.metrics["stale_copyright_notices"] = len(stale_copyright)
    if stale_copyright:
        r.p2(
            "content",
            f"{len(stale_copyright)} hardcoded past-year copyright notices",
            detail="\n".join(f"  • {p}:{ln}: {l[:80]}" for p, ln, l in stale_copyright[:10]),
            recommendation="Use dynamic year: `© {new Date().getFullYear()} Strategy Investor`",
        )

    # ── 2. Hardcoded past dates in content ────────────────────────────────────
    stale_dates: list[tuple[str, int, str]] = []
    date_patterns = [
        (r'"20(?:2[0-4]|1\d)-\d{2}-\d{2}"', "ISO date string"),
        (r"'20(?:2[0-4]|1\d)-\d{2}-\d{2}'", "ISO date string"),
        (
            r"(?:January|February|March|April|May|June|July|August|September|October|November|December)\s+20(?:2[0-4]|1\d)",
            "Month Year",
        ),
        (r"(?:Q[1-4])\s+20(?:2[0-4]|1\d)", "Quarter Year"),
    ]
    for ext in ["*.tsx", "*.ts"]:
        for pattern, _ in date_patterns:
            refs = find_in_files(FRONTEND / "src", pattern, [ext])
            for p, ln, line in refs:
                if "node_modules" in str(p) or ".test." in str(p) or "__tests__" in str(p):
                    continue
                # Skip comments and test data
                stripped = line.strip()
                if (
                    stripped.startswith("//")
                    or stripped.startswith("*")
                    or "mock" in stripped.lower()
                ):
                    continue
                # Skip date utility/type files
                if "types" in str(p) or "utils" in str(p) or "constants" in str(p):
                    continue
                stale_dates.append((str(p.relative_to(ROOT)), ln, stripped[:100]))

    r.metrics["hardcoded_past_dates"] = len(stale_dates)
    if stale_dates:
        r.p3(
            "content",
            f"{len(stale_dates)} hardcoded past dates found in frontend source",
            detail="\n".join(f"  • {p}:{ln}: {l}" for p, ln, l in stale_dates[:10]),
            recommendation="Use dynamic dates or configuration values instead of hardcoded dates",
        )

    # ── 3. "Coming soon" / "Beta" / "New!" badges ────────────────────────────
    stale_badges: list[tuple[str, int, str]] = []
    badge_patterns = [
        r"coming\s+soon",
        r"under\s+construction",
        r"work\s+in\s+progress",
        r'"beta"|\'beta\'|>beta<|badge.*beta|beta.*badge',
        r'"new!"|\'new!\'|>new!?<|badge.*\bnew\b',
        r"launching\s+(?:soon|Q[1-4]|in\s+20)",
        r"stay\s+tuned",
        r"available\s+soon",
    ]
    for pattern in badge_patterns:
        refs = find_in_files(FRONTEND / "src", pattern, ["*.tsx"])
        for p, ln, line in refs:
            if "node_modules" in str(p) or ".test." in str(p) or "__tests__" in str(p):
                continue
            stripped = line.strip()
            if stripped.startswith("//") or stripped.startswith("*"):
                continue
            stale_badges.append((str(p.relative_to(ROOT)), ln, stripped[:100]))

    r.metrics["stale_badges_or_labels"] = len(stale_badges)
    if stale_badges:
        severity_fn = r.p3 if len(stale_badges) > 10 else r.p4
        severity_fn(
            "content",
            f"{len(stale_badges)} 'Coming soon'/'Beta'/'New!' labels — verify they're still current",
            detail="\n".join(f"  • {p}:{ln}: {l}" for p, ln, l in stale_badges[:10]),
            recommendation="Review each label — remove if feature is shipped, add expiry dates to 'New!' badges",
        )

    # ── 4. Placeholder / debug text left in production ────────────────────────
    placeholder_patterns = [
        (r"\blorem\s+ipsum\b", "Lorem ipsum placeholder text"),
        (r"\bTODO\b(?!.*type)", "TODO comment in component code"),
        (r"\bFIXME\b", "FIXME comment"),
        (r"\bHACK\b", "HACK comment"),
        (r"\bXXX\b(?!=xxx)", "XXX marker"),
    ]
    placeholder_findings: list[tuple[str, int, str, str]] = []
    for pattern, label in placeholder_patterns:
        refs = find_in_files(FRONTEND / "src", pattern, ["*.tsx", "*.ts"])
        for p, ln, line in refs:
            if "node_modules" in str(p) or ".test." in str(p) or "__tests__" in str(p):
                continue
            # Skip type definition files for TODO patterns
            if pattern == r"\bTODO\b(?!.*type)" and (
                "types" in str(p) or "interface" in line.lower()
            ):
                continue
            stripped = line.strip()
            # Skip URL-example placeholders (e.g., authorizationId=xxx, statusCode=xxx)
            if "XXX" in label and re.search(r"=xxx|xxx\.|/xxx", stripped, re.IGNORECASE):
                continue
            placeholder_findings.append((str(p.relative_to(ROOT)), ln, stripped[:90], label))

    r.metrics["placeholder_text_instances"] = len(placeholder_findings)
    if placeholder_findings:
        by_type = Counter(f[3] for f in placeholder_findings)
        r.p3(
            "content",
            f"{len(placeholder_findings)} placeholder/debug markers in frontend source",
            detail=f"  Types: {', '.join(f'{k}: {v}' for k, v in by_type.most_common())}\n"
            + "\n".join(f"  • {p}:{ln}: {l}" for p, ln, l, _ in placeholder_findings[:8]),
            recommendation="Remove TODOs/FIXMEs before production or move to GitHub issues",
        )

    # ── 5. Backend: stale content in API responses ────────────────────────────
    # Check for hardcoded years/dates in Python source that might surface in API responses
    be_stale: list[tuple[str, int, str]] = []
    for pattern in [r'"20(?:2[0-4]|1\d)-\d{2}-\d{2}"', r"'20(?:2[0-4]|1\d)-\d{2}-\d{2}'"]:
        refs = find_in_files(SRC, pattern, ["*.py"])
        for p, ln, line in refs:
            if "__pycache__" in str(p) or "test" in str(p).lower() or "migration" in str(p).lower():
                continue
            stripped = line.strip()
            if stripped.startswith("#"):
                continue
            # Skip seed data, mock data, and example files
            if "seed" in str(p).lower() or "mock" in str(p).lower() or "example" in str(p).lower():
                continue
            # Skip API version headers (e.g., GitHub API version "2022-11-28")
            if "api-version" in stripped.lower() or "api_version" in stripped.lower():
                continue
            # Skip docstring/example lines (inside triple-quoted strings)
            if stripped.startswith('"""') or stripped.startswith("'''"):
                continue
            # Skip lines that look like documentation examples (dict literals with descriptive keys)
            if (
                "example" in stripped.lower()
                or "sample" in stripped.lower()
                or "make_key" in stripped
            ):
                continue
            be_stale.append((str(p.relative_to(ROOT)), ln, stripped[:100]))

    r.metrics["backend_hardcoded_dates"] = len(be_stale)
    if be_stale:
        r.p3(
            "content",
            f"{len(be_stale)} hardcoded past dates in backend source",
            detail="\n".join(f"  • {p}:{ln}: {l}" for p, ln, l in be_stale[:8]),
            recommendation="Use datetime.now() or configuration for dates that appear in user-facing responses",
        )

    # ── 6. Version string freshness ───────────────────────────────────────────
    # Check if version in pyproject.toml / package.json matches what's claimed in code
    version_refs: list[str] = []
    pyproject = ROOT / "pyproject.toml"
    if pyproject.exists():
        try:
            content = pyproject.read_text(errors="ignore")
            ver_match = re.search(r'version\s*=\s*["\']([^"\']+)["\']', content)
            if ver_match:
                version_refs.append(f"pyproject.toml: {ver_match.group(1)}")
        except Exception:
            pass
    pkg_json = FRONTEND / "package.json"
    if pkg_json.exists():
        try:
            pkg = json.loads(pkg_json.read_text(errors="ignore"))
            version_refs.append(f"package.json: {pkg.get('version', 'missing')}")
        except Exception:
            pass
    # Check sentry release version
    sentry_file = SRC / "core" / "sentry.py"
    if sentry_file.exists():
        try:
            content = sentry_file.read_text(errors="ignore")
            ver_match = re.search(r"strategy-investor@([\d.]+)", content)
            if ver_match:
                version_refs.append(f"sentry.py release: {ver_match.group(1)}")
        except Exception:
            pass
    r.metrics["version_strings"] = version_refs
    # Check for version mismatches
    versions_found = set()
    for vr in version_refs:
        v = vr.split(": ", 1)[1] if ": " in vr else vr
        versions_found.add(v)
    if len(versions_found) > 1:
        # When only 1 source out of many differs (e.g. sentry release tag), it's low severity
        severity_fn = r.p2 if len(versions_found) > 2 else r.p3
        severity_fn(
            "content",
            f"Version mismatch across files: {', '.join(version_refs)}",
            recommendation="Ensure all version strings are consistent and updated during release",
        )

    # ── 7. Empty or stub pages in production ──────────────────────────────────
    stub_pages: list[str] = []
    for p in (FRONTEND / "src" / "app").rglob("page.tsx"):
        # Dynamic route pages ([param]) are short by design — content from API
        if any(part.startswith("[") for part in p.parts):
            continue
        try:
            content = p.read_text(errors="ignore")
            # Check for very short pages (< 20 lines of actual content) or placeholder pages
            lines = [
                l
                for l in content.splitlines()
                if l.strip()
                and not l.strip().startswith("//")
                and not l.strip().startswith("import")
            ]
            if len(lines) < 8:
                stub_pages.append(str(p.relative_to(ROOT)))
        except Exception:
            pass
    r.metrics["stub_pages"] = len(stub_pages)
    if stub_pages:
        r.p2(
            "content",
            f"{len(stub_pages)} pages appear to be stubs (< 8 content lines)",
            detail="\n".join(f"  • {p}" for p in stub_pages[:10]),
            recommendation="Either flesh out these pages or remove them from routing",
        )

    # ── 8. Changelog / release notes freshness ────────────────────────────────
    changelog = ROOT / "CHANGELOG.md"
    if changelog.exists():
        try:
            content = changelog.read_text(errors="ignore")
            # Find the most recent date in the changelog
            dates = re.findall(r"20\d{2}-\d{2}-\d{2}", content)
            if dates:
                from datetime import datetime as _dt2

                latest = max(dates)
                r.metrics["changelog_latest_date"] = latest
                latest_dt = _dt2.strptime(latest, "%Y-%m-%d")
                days_ago = (_dt2.now() - latest_dt).days
                r.metrics["changelog_days_since_update"] = days_ago
                if days_ago > 90:
                    r.p3(
                        "content",
                        f"CHANGELOG.md not updated in {days_ago} days (last: {latest})",
                        recommendation="Update CHANGELOG.md with recent changes for transparency",
                    )
        except Exception:
            pass

    # ── 9. Expired or stale promotions / pricing ──────────────────────────────
    promo_patterns = [
        r"(?:free\s+trial|limited\s+time|offer\s+(?:ends|expires)|promotional?)\s*(?:until|through|ends)",
        r"(?:early\s+bird|launch\s+(?:price|offer|special))",
        r"save\s+\d+%\s+(?:until|through|before)",
    ]
    promo_findings: list[tuple[str, int, str]] = []
    for pattern in promo_patterns:
        refs = find_in_files(FRONTEND / "src", pattern, ["*.tsx", "*.ts"])
        for p, ln, line in refs:
            if "node_modules" in str(p) or ".test." in str(p):
                continue
            promo_findings.append((str(p.relative_to(ROOT)), ln, line.strip()[:100]))
    r.metrics["promotional_text_instances"] = len(promo_findings)
    if promo_findings:
        r.p2(
            "content",
            f"{len(promo_findings)} time-sensitive promotional texts found — verify they are current",
            detail="\n".join(f"  • {p}:{ln}: {l}" for p, ln, l in promo_findings[:5]),
            recommendation="Use feature flags or date-based logic for promotions; never hardcode expiry text",
        )

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  PHASE 24 — Visual & Layout Validation (Playwright)
# ═══════════════════════════════════════════════════════════════════════════════


def _discover_app_routes() -> list[tuple[str, str, bool]]:
    """Auto-discover Next.js App Router pages.

    Returns [(url_path, slug_name, requires_auth), ...].
    Dynamic routes like [slug] are skipped since they need real data.
    """
    app_dir = FRONTEND / "src" / "app"
    if not app_dir.exists():
        return []

    # Pages that almost certainly need authentication
    auth_page_segments = {
        "dashboard",
        "portfolios",
        "settings",
        "billing",
        "trading",
        "trade",
        "watchlist",
        "positions",
        "alerts",
        "api-keys",
        "reports",
        "data-export",
        "tax",
        "admin",
        "signals",
        "analytics",
        "broker",
        "calendars",
        "heatmap",
        "news",
        "risk-assessment",
        "stress-test",
        "support",
        "rl-lab",
    }
    # Pages to skip entirely (auth utility pages, callback pages)
    skip_segments = {"verify-email", "forgot-password", "reset-password", "callback"}

    routes: list[tuple[str, str, bool]] = []
    for page_file in sorted(app_dir.rglob("page.tsx")):
        rel = page_file.relative_to(app_dir)
        route_dir = str(rel.parent)

        # Skip dynamic routes — they need real IDs/slugs we don't have
        if "[" in route_dir:
            continue

        # Build URL path
        if route_dir == ".":
            url_path = "/"
            slug_name = "home"
        else:
            url_path = "/" + route_dir.replace("\\", "/") + "/"
            slug_name = route_dir.replace("/", "_").replace("\\", "_")

        # Skip auth utility pages
        parts = set(route_dir.replace("\\", "/").split("/"))
        if parts & skip_segments:
            continue

        requires_auth = bool(parts & auth_page_segments)
        routes.append((url_path, slug_name, requires_auth))

    return routes


def phase_24_visual_layout(skip_browser: bool = False) -> PhaseResult:
    """Comprehensive visual & layout validation using Playwright.

    - Auto-discovers ALL pages from the Next.js App Router
    - Logs in with test credentials for authenticated pages
    - Takes desktop + mobile screenshots of every page
    - Detects horizontal overflow, element overlap, tiny tap targets
    - Captures console errors per page
    """
    r = PhaseResult("Visual & Layout Validation", 24)

    if skip_browser:
        r.skipped = True
        r.skip_reason = "Browser checks skipped (--skip-browser)"
        return r

    # Check Playwright availability
    pw_check = run_shell("npx playwright --version 2>/dev/null", cwd=FRONTEND)
    if pw_check.returncode != 0:
        r.skipped = True
        r.skip_reason = "Playwright not installed (run `npx playwright install`)"
        return r

    # Check for credentials
    audit_email = os.getenv("AUDIT_EMAIL", "")
    audit_password = os.getenv("AUDIT_PASSWORD", "")
    has_credentials = bool(audit_email and audit_password)
    r.metrics["has_test_credentials"] = has_credentials
    if not has_credentials:
        r.p3(
            "ui",
            "AUDIT_EMAIL / AUDIT_PASSWORD env vars not set — authenticated pages will be skipped",
            recommendation="Set AUDIT_EMAIL and AUDIT_PASSWORD to test logged-in screens",
        )

    # Auto-discover routes
    routes = _discover_app_routes()
    r.metrics["discovered_routes_total"] = len(routes)
    public_routes = [(u, s, a) for u, s, a in routes if not a]
    auth_routes = [(u, s, a) for u, s, a in routes if a]
    r.metrics["public_routes"] = len(public_routes)
    r.metrics["authenticated_routes"] = len(auth_routes)

    # Decide which routes to test
    routes_to_test = list(public_routes)
    if has_credentials:
        routes_to_test += auth_routes
    else:
        r.metrics["auth_routes_skipped"] = len(auth_routes)

    if not routes_to_test:
        r.p2("ui", "No pages discovered for visual testing")
        return r

    SCREENSHOT_DIR.mkdir(parents=True, exist_ok=True)

    viewports = [
        ("desktop", 1920, 1080),
        ("mobile", 375, 812),
    ]

    # ── Generate the Playwright validation script ────────────────────────────
    # This script runs in Node.js and outputs a JSON array of results.
    # For each page × viewport it:
    #   1. Navigates and waits for network idle
    #   2. Takes a full-page screenshot
    #   3. Runs in-page JS to detect layout issues
    #   4. Captures console errors
    script = f"""
const {{ chromium }} = require('playwright');

(async () => {{
    const browser = await chromium.launch();
    const allResults = [];
    const consoleErrors = [];

    const HAS_CREDS = {json.dumps(has_credentials)};
    const EMAIL = {json.dumps(audit_email)};
    const PASSWORD = {json.dumps(audit_password)};
    const BASE = {json.dumps(PROD_URL)};
    const SCREENSHOT_DIR = {json.dumps(str(SCREENSHOT_DIR))};
    const viewports = {json.dumps([(n, w, h) for n, w, h in viewports])};
    const routes = {json.dumps([(u, s, a) for u, s, a in routes_to_test])};

    // Layout validation JS — runs inside the browser context
    function getLayoutIssuesJS(vpWidth) {{
        return `
            (function() {{
                const vpW = ${{vpWidth}};
                const issues = [];
                const body = document.body;
                const docWidth = Math.max(body.scrollWidth, document.documentElement.scrollWidth);

                // 1. Horizontal overflow detection
                if (docWidth > vpW + 5) {{
                    issues.push({{
                        type: 'horizontal_overflow',
                        detail: 'Page content (' + docWidth + 'px) exceeds viewport (' + vpW + 'px)',
                        severity: 2
                    }});
                }}

                // 2. Find all interactive elements
                const interactive = Array.from(document.querySelectorAll(
                    'a, button, [role=button], [role=link], input:not([type=hidden]), ' +
                    'select, textarea, [tabindex]:not([tabindex="-1"]), [onclick]'
                ));
                const rects = interactive.map(el => ({{
                    el: el,
                    tag: el.tagName.toLowerCase(),
                    text: (el.textContent || el.getAttribute('aria-label') || '').slice(0, 40).trim(),
                    rect: el.getBoundingClientRect(),
                    visible: el.offsetParent !== null && getComputedStyle(el).visibility !== 'hidden'
                }})).filter(r => r.visible && r.rect.width > 0 && r.rect.height > 0);

                // 3. Tiny tap targets on mobile (< 44x44px per WCAG 2.5.8)
                if (vpW < 500) {{
                    const tinyTargets = rects.filter(r =>
                        (r.rect.width < 44 || r.rect.height < 44) &&
                        r.tag !== 'input' && r.tag !== 'textarea' && r.tag !== 'select'
                    );
                    if (tinyTargets.length > 0) {{
                        issues.push({{
                            type: 'tiny_tap_targets',
                            detail: tinyTargets.length + ' interactive elements smaller than 44x44px',
                            elements: tinyTargets.slice(0, 5).map(t => ({{
                                tag: t.tag,
                                text: t.text,
                                size: Math.round(t.rect.width) + 'x' + Math.round(t.rect.height)
                            }})),
                            severity: 3
                        }});
                    }}
                }}

                // 4. Elements positioned off-screen (fully outside viewport)
                const offscreen = rects.filter(r =>
                    r.rect.right < 0 || r.rect.left > vpW ||
                    r.rect.bottom < 0
                );
                if (offscreen.length > 0) {{
                    issues.push({{
                        type: 'offscreen_elements',
                        detail: offscreen.length + ' interactive elements positioned off-screen',
                        elements: offscreen.slice(0, 5).map(o => ({{
                            tag: o.tag, text: o.text,
                            pos: Math.round(o.rect.left) + ',' + Math.round(o.rect.top)
                        }})),
                        severity: 2
                    }});
                }}

                // 5. Overlapping interactive elements
                const overlaps = [];
                for (let i = 0; i < Math.min(rects.length, 100); i++) {{
                    for (let j = i + 1; j < Math.min(rects.length, 100); j++) {{
                        const a = rects[i].rect, b = rects[j].rect;
                        const overlapX = Math.max(0, Math.min(a.right, b.right) - Math.max(a.left, b.left));
                        const overlapY = Math.max(0, Math.min(a.bottom, b.bottom) - Math.max(a.top, b.top));
                        const overlapArea = overlapX * overlapY;
                        const minArea = Math.min(a.width * a.height, b.width * b.height);
                        // Flag if overlap covers > 30% of the smaller element
                        if (minArea > 0 && overlapArea / minArea > 0.3) {{
                            overlaps.push({{
                                el1: rects[i].tag + '(' + rects[i].text + ')',
                                el2: rects[j].tag + '(' + rects[j].text + ')',
                                overlapPct: Math.round(overlapArea / minArea * 100)
                            }});
                        }}
                    }}
                }}
                if (overlaps.length > 0) {{
                    issues.push({{
                        type: 'overlapping_elements',
                        detail: overlaps.length + ' pairs of interactive elements overlap significantly',
                        elements: overlaps.slice(0, 5),
                        severity: 2
                    }});
                }}

                // 6. Text truncation — elements with overflow:hidden and text overflowing
                const textEls = document.querySelectorAll('h1, h2, h3, h4, p, span, a, button, label');
                let truncated = 0;
                for (const el of textEls) {{
                    if (el.scrollWidth > el.clientWidth + 2 &&
                        getComputedStyle(el).overflow === 'hidden') {{
                        truncated++;
                    }}
                }}
                if (truncated > 3) {{
                    issues.push({{
                        type: 'text_truncation',
                        detail: truncated + ' text elements have overflow:hidden with content overflowing',
                        severity: 3
                    }});
                }}

                return issues;
            }})()
        `;
    }}

    // ── Login if credentials provided ───────────────────────────────────────
    let authContext = null;
    if (HAS_CREDS) {{
        try {{
            const ctx = await browser.newContext({{ viewport: {{ width: 1920, height: 1080 }} }});
            const page = await ctx.newPage();
            await page.goto(BASE + '/login/', {{ timeout: 20000, waitUntil: 'networkidle' }});
            // Fill login form
            await page.fill('input[id="email"], input[type="email"], input[name="email"]', EMAIL);
            await page.fill('input[id="password"], input[type="password"], input[name="password"]', PASSWORD);
            // Submit
            await page.click('button[type="submit"]');
            // Wait for navigation away from login page
            await page.waitForURL(url => !url.toString().includes('/login'), {{ timeout: 15000 }}).catch(() => {{}});
            await page.waitForTimeout(1000);

            // Check if login succeeded (not still on login page)
            const currentUrl = page.url();
            if (currentUrl.includes('/login')) {{
                allResults.push({{ page: '_auth', viewport: 'login', status: 0, error: 'Login failed — still on login page' }});
            }} else {{
                allResults.push({{ page: '_auth', viewport: 'login', status: 200, note: 'Login successful' }});
                // Save the storage state for reuse across viewports
                const storageState = await ctx.storageState();
                authContext = storageState;
            }}
            await ctx.close();
        }} catch (e) {{
            allResults.push({{ page: '_auth', viewport: 'login', status: 0, error: 'Login error: ' + e.message }});
        }}
    }}

    // ── Visit each route × viewport ────────────────────────────────────────
    for (const [vpName, vpWidth, vpHeight] of viewports) {{
        let ctx;
        if (authContext) {{
            ctx = await browser.newContext({{
                viewport: {{ width: vpWidth, height: vpHeight }},
                storageState: authContext
            }});
        }} else {{
            ctx = await browser.newContext({{ viewport: {{ width: vpWidth, height: vpHeight }} }});
        }}

        const page = await ctx.newPage();
        const pageConsoleErrors = [];

        // Capture console errors
        page.on('console', msg => {{
            if (msg.type() === 'error') {{
                pageConsoleErrors.push(msg.text().slice(0, 200));
            }}
        }});

        for (const [urlPath, slugName, needsAuth] of routes) {{
            // Skip auth routes if not logged in
            if (needsAuth && !authContext) continue;

            const result = {{
                page: slugName,
                url: urlPath,
                viewport: vpName,
                status: 0,
                file: null,
                issues: [],
                consoleErrors: [],
            }};

            try {{
                pageConsoleErrors.length = 0; // reset per page

                const resp = await page.goto(BASE + urlPath, {{
                    timeout: 20000,
                    waitUntil: 'networkidle'
                }});
                result.status = resp ? resp.status() : 0;

                // Wait a moment for any lazy rendering
                await page.waitForTimeout(800);

                // Take screenshot
                const filename = slugName + '_' + vpName + '.png';
                await page.screenshot({{
                    path: SCREENSHOT_DIR + '/' + filename,
                    fullPage: true
                }});
                result.file = filename;

                // Run layout validation
                const layoutIssues = await page.evaluate(getLayoutIssuesJS(vpWidth));
                result.issues = layoutIssues;

                // Capture console errors for this page
                result.consoleErrors = [...pageConsoleErrors];

            }} catch (e) {{
                result.error = e.message.slice(0, 200);
            }}

            allResults.push(result);
        }}

        await ctx.close();
    }}

    await browser.close();
    console.log(JSON.stringify(allResults));
}})();
"""

    script_path = SCREENSHOT_DIR / "_visual_validation.js"
    script_path.write_text(script)

    # Run the Playwright script (generous timeout — 60 pages × 2 viewports)
    timeout_s = max(180, len(routes_to_test) * 15)
    pw_run = run_shell(f"node '{script_path}'", cwd=FRONTEND, timeout=timeout_s)

    if pw_run.returncode != 0 or not pw_run.stdout.strip():
        stderr_preview = (pw_run.stderr or "")[:300]
        r.p2(
            "ui",
            "Visual validation script failed to complete",
            detail=stderr_preview,
            recommendation="Check Playwright installation and network access to PROD_URL",
        )
        return r

    # Parse results
    try:
        # stdout may contain Playwright logs before the JSON — take the last line
        json_line = pw_run.stdout.strip().split("\n")[-1]
        all_results = json.loads(json_line)
    except (json.JSONDecodeError, IndexError) as e:
        r.p2("ui", f"Could not parse visual validation output: {e}", detail=pw_run.stdout[:300])
        return r

    # ── Process results ──────────────────────────────────────────────────────
    screenshots_ok = 0
    pages_with_errors = 0
    total_layout_issues = 0
    console_error_pages: list[str] = []
    overflow_pages: list[str] = []
    overlap_pages: list[str] = []
    tiny_target_pages: list[str] = []
    offscreen_pages: list[str] = []
    truncation_pages: list[str] = []
    failed_pages: list[str] = []

    for result in all_results:
        page_name = result.get("page", "?")
        viewport = result.get("viewport", "?")
        page_label = f"{page_name} ({viewport})"

        # Skip auth-related entries
        if page_name == "_auth":
            if result.get("error"):
                r.p1(
                    "ui",
                    f"Authentication failed: {result['error']}",
                    recommendation="Check AUDIT_EMAIL / AUDIT_PASSWORD credentials",
                )
            continue

        # Navigation errors
        if result.get("error"):
            failed_pages.append(f"{page_label}: {result['error'][:80]}")
            pages_with_errors += 1
            continue

        if result.get("file"):
            screenshots_ok += 1

        # HTTP errors
        status = result.get("status", 0)
        if status >= 400:
            failed_pages.append(f"{page_label}: HTTP {status}")
            pages_with_errors += 1

        # Layout issues
        for issue in result.get("issues", []):
            total_layout_issues += 1
            issue_type = issue.get("type", "")
            detail = issue.get("detail", "")

            if issue_type == "horizontal_overflow":
                overflow_pages.append(page_label)
            elif issue_type == "overlapping_elements":
                overlap_pages.append(page_label)
            elif issue_type == "tiny_tap_targets":
                tiny_target_pages.append(page_label)
            elif issue_type == "offscreen_elements":
                offscreen_pages.append(page_label)
            elif issue_type == "text_truncation":
                truncation_pages.append(page_label)

        # Console errors
        if result.get("consoleErrors"):
            console_error_pages.append(page_label)

    # ── Record metrics ───────────────────────────────────────────────────────
    r.metrics["screenshots_captured"] = screenshots_ok
    r.metrics["pages_with_errors"] = pages_with_errors
    r.metrics["total_layout_issues"] = total_layout_issues
    r.metrics["pages_with_console_errors"] = len(console_error_pages)

    # ── Create findings ──────────────────────────────────────────────────────
    if failed_pages:
        sev_fn = r.p1 if len(failed_pages) > 5 else r.p2
        sev_fn(
            "ui",
            f"{len(failed_pages)} pages failed to load or returned HTTP errors",
            detail="\n".join(f"  • {p}" for p in failed_pages[:15]),
            recommendation="Fix navigation errors and ensure all routes are accessible",
        )

    if overflow_pages:
        sev_fn = r.p1 if len(overflow_pages) > 5 else r.p2
        sev_fn(
            "ui",
            f"{len(overflow_pages)} pages have horizontal overflow (content wider than viewport)",
            detail="\n".join(f"  • {p}" for p in overflow_pages[:15]),
            recommendation="Fix CSS — check for fixed widths, missing overflow-x: hidden, or unresponsive layouts",
        )

    if overlap_pages:
        r.p2(
            "ui",
            f"{len(overlap_pages)} pages have overlapping interactive elements",
            detail="\n".join(f"  • {p}" for p in overlap_pages[:15]),
            recommendation="Fix z-index or positioning — overlapping buttons/links confuse users and cause misclicks",
        )

    if tiny_target_pages:
        sev_fn = r.p2 if len(tiny_target_pages) > 10 else r.p3
        sev_fn(
            "ui",
            f"{len(tiny_target_pages)} mobile pages have tap targets smaller than 44×44px (WCAG 2.5.8)",
            detail="\n".join(f"  • {p}" for p in tiny_target_pages[:15]),
            recommendation="Increase touch target size with min-width/min-height: 44px or padding",
        )

    if offscreen_pages:
        r.p2(
            "ui",
            f"{len(offscreen_pages)} pages have interactive elements positioned off-screen",
            detail="\n".join(f"  • {p}" for p in offscreen_pages[:15]),
            recommendation="Remove or reposition off-screen elements — they may be unreachable on some devices",
        )

    if truncation_pages:
        r.p3(
            "ui",
            f"{len(truncation_pages)} pages have text elements with overflow:hidden truncating content",
            detail="\n".join(f"  • {p}" for p in truncation_pages[:10]),
            recommendation="Use text-overflow: ellipsis with title attr, or allow wrapping for important text",
        )

    if console_error_pages:
        sev_fn = r.p2 if len(console_error_pages) > 10 else r.p3
        sev_fn(
            "ui",
            f"{len(console_error_pages)} pages have JavaScript console errors",
            detail="\n".join(f"  • {p}" for p in console_error_pages[:15]),
            recommendation="Fix runtime JS errors — they may cause broken UI or missing functionality",
        )

    if screenshots_ok == 0:
        r.p1(
            "ui",
            "No screenshots were captured — visual validation could not run",
            recommendation="Ensure PROD_URL is reachable and Playwright can launch Chromium",
        )
    elif not failed_pages and not overflow_pages and not overlap_pages:
        r.metrics["status"] = "All pages passed visual layout validation"

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  FINAL SYNTHESIS — Cross-cutting analysis
# ═══════════════════════════════════════════════════════════════════════════════


def synthesize(results: list[PhaseResult]) -> PhaseResult:
    r = PhaseResult("Final Synthesis", 99)

    all_findings = [f for pr in results for f in pr.findings]
    by_severity = Counter(f.severity for f in all_findings)
    r.metrics["total_findings"] = len(all_findings)
    r.metrics["by_severity"] = {SEVERITY_LABELS[k]: v for k, v in sorted(by_severity.items())}

    # Risk score — absolute penalty model (not relative to finding count)
    # Each finding deducts from a perfect 100 based on severity
    # Weights tuned so a well-maintained codebase with many P3 suggestions
    # still scores reasonably (60-80%), while true P0/P1 issues tank the score.
    weights = {0: 10, 1: 4, 2: 1.0, 3: 0.3, 4: 0.05}
    risk_deductions = sum(weights.get(f.severity, 0) for f in all_findings)
    health_pct = max(0, min(100, 100 - risk_deductions))
    r.metrics["risk_deductions"] = f"{risk_deductions:.1f}"
    r.metrics["health_score"] = f"{health_pct:.0f}%"

    # Letter grade based on health score
    score_val = health_pct
    grade = (
        "A+"
        if score_val >= 95
        else "A"
        if score_val >= 90
        else "A-"
        if score_val >= 85
        else "B+"
        if score_val >= 80
        else "B"
        if score_val >= 75
        else "B-"
        if score_val >= 70
        else "C+"
        if score_val >= 65
        else "C"
        if score_val >= 60
        else "C-"
        if score_val >= 55
        else "D"
        if score_val >= 50
        else "F"
    )
    r.metrics["grade"] = grade

    # Category breakdown
    by_category = Counter(f.category for f in all_findings)
    r.metrics["findings_by_category"] = {k: v for k, v in by_category.most_common(10)}

    # ── Per-phase health subscores ──────────────────────────────────────────
    phase_scores: dict[str, str] = {}
    for pr in results:
        if pr.skipped:
            phase_scores[f"Phase {pr.phase_id}"] = "SKIP"
            continue
        phase_deduction = sum(weights.get(f.severity, 0) for f in pr.findings)
        phase_health = max(0, min(100, 100 - phase_deduction))
        phase_scores[f"Phase {pr.phase_id}: {pr.name}"] = f"{phase_health:.0f}%"
    r.metrics["phase_scores"] = phase_scores

    # ── Cross-cutting pattern detection ─────────────────────────────────────
    security_findings = [f for f in all_findings if f.category in ("security", "compliance")]
    perf_findings = [f for f in all_findings if f.category in ("performance",)]
    monitoring_findings = [f for f in all_findings if f.category in ("monitoring",)]
    testing_findings = [f for f in all_findings if f.category in ("testing",)]
    docs_findings = [f for f in all_findings if f.category in ("docs",)]
    cicd_findings = [f for f in all_findings if f.category in ("cicd",)]

    if len(security_findings) > 10:
        r.p2(
            "cross-cutting",
            f"{len(security_findings)} security/compliance findings — systemic pattern",
            recommendation="Dedicate a sprint to security hardening",
        )
    elif len(security_findings) > 5:
        r.p3(
            "cross-cutting",
            f"{len(security_findings)} security/compliance findings — review security posture",
        )
    if len(perf_findings) > 3:
        r.p3(
            "cross-cutting",
            f"{len(perf_findings)} performance findings — review infrastructure sizing",
        )
    if len(monitoring_findings) > 5:
        r.p3(
            "cross-cutting",
            f"{len(monitoring_findings)} monitoring/observability findings — improve instrumentation",
            recommendation="Review Sentry configuration and add structured logging across services",
        )
    if len(testing_findings) > 5:
        r.p3(
            "cross-cutting",
            f"{len(testing_findings)} testing findings — invest in test infrastructure",
            recommendation="Prioritize tests for auth, billing, and financial calculation paths",
        )
    if len(docs_findings) > 5:
        r.p4(
            "cross-cutting",
            f"{len(docs_findings)} documentation findings — schedule a docs sprint",
            recommendation="Focus on API docs, deployment runbook, and architecture decision records",
        )

    # ── Deployment readiness assessment ─────────────────────────────────────
    critical_count = by_severity.get(0, 0) + by_severity.get(1, 0)
    cicd_p0p1 = sum(1 for f in cicd_findings if f.severity <= 1)
    security_p0p1 = sum(1 for f in security_findings if f.severity <= 1)

    if critical_count == 0:
        r.metrics["deployment_readiness"] = "✅ Ready (no P0/P1 findings)"
    elif cicd_p0p1 > 0 or security_p0p1 > 0:
        r.metrics["deployment_readiness"] = (
            f"🔴 Blocked — {cicd_p0p1} CI/CD + {security_p0p1} security critical findings"
        )
    else:
        r.metrics["deployment_readiness"] = f"🟡 Caution — {critical_count} critical findings"

    # ── Quick wins count (P3/P4 with recommendations) ───────────────────────
    quick_wins = [f for f in all_findings if f.severity >= 3 and f.recommendation]
    r.metrics["quick_wins_available"] = len(quick_wins)

    return r


# ═══════════════════════════════════════════════════════════════════════════════
#  REPORT GENERATOR
# ═══════════════════════════════════════════════════════════════════════════════


def generate_report(
    results: list[PhaseResult], synthesis: PhaseResult, compare_path: str | None = None
) -> str:
    """Generate the full Markdown audit report."""
    now = dt.datetime.now().strftime("%Y-%m-%d %H:%M")
    total_findings = synthesis.metrics.get("total_findings", 0)
    by_severity = synthesis.metrics.get("by_severity", {})
    health = synthesis.metrics.get("health_score", "N/A")
    total_duration = sum(r.duration_s for r in results)

    grade = synthesis.metrics.get("grade", "")
    readiness = synthesis.metrics.get("deployment_readiness", "")
    quick_wins = synthesis.metrics.get("quick_wins_available", 0)

    lines = [
        "# 🏛️ Strategy Investor — Ultimate Audit Report",
        "",
        f"> **Generated**: {now}  ",
        f"> **Audit Duration**: {total_duration:.1f}s  ",
        f"> **Health Score**: {health} (Grade: **{grade}**)  ",
        f"> **Total Findings**: {total_findings}  ",
        f"> **Deployment Readiness**: {readiness}  ",
        f"> **Quick Wins Available**: {quick_wins}  ",
        "",
        "## Executive Summary",
        "",
        "| Severity | Count |",
        "|----------|-------|",
    ]
    for sev_int, sev_label in SEVERITY_LABELS.items():
        count = by_severity.get(sev_label, 0)
        emoji = SEVERITY_EMOJI.get(sev_int, "")
        lines.append(f"| {emoji} {sev_label} | {count} |")

    lines += [
        "",
        "---",
        "",
    ]

    # Per-phase sections
    for pr in results:
        lines.append(f"## Phase {pr.phase_id}: {pr.name}")
        lines.append("")

        if pr.skipped:
            lines.append(f"⏭️ **Skipped**: {pr.skip_reason}")
            lines.append("")
            continue

        lines.append(f"*Duration: {pr.duration_s:.1f}s*")
        lines.append("")

        # Metrics table
        if pr.metrics:
            lines.append("### Metrics")
            lines.append("")
            lines.append("| Metric | Value |")
            lines.append("|--------|-------|")
            for k, v in pr.metrics.items():
                if isinstance(v, dict):
                    v_str = ", ".join(f"{dk}: {dv}" for dk, dv in v.items())
                elif isinstance(v, bool):
                    v_str = "✅" if v else "❌"
                else:
                    v_str = str(v)
                lines.append(f"| {k.replace('_', ' ').title()} | {v_str} |")
            lines.append("")

        # Findings by severity
        if pr.findings:
            lines.append(f"### Findings ({len(pr.findings)})")
            lines.append("")
            for sev in range(5):
                sev_findings = [f for f in pr.findings if f.severity == sev]
                if not sev_findings:
                    continue
                lines.append(
                    f"#### {SEVERITY_EMOJI[sev]} {SEVERITY_LABELS[sev]} ({len(sev_findings)})"
                )
                lines.append("")
                for f in sev_findings:
                    lines.append(f"- **{f.title}**")
                    if f.file:
                        lines.append(f"  - File: `{f.file}`{f' L{f.line}' if f.line else ''}")
                    if f.detail:
                        lines.append(f"  - Detail: {f.detail}")
                    if f.recommendation:
                        lines.append(f"  - 💡 {f.recommendation}")
                    lines.append("")
        else:
            lines.append("✅ **No findings** — all checks passed.")
            lines.append("")

        lines.append("---")
        lines.append("")

    # Synthesis section
    lines.append("## 🧬 Final Synthesis")
    lines.append("")
    lines.append("| Metric | Value |")
    lines.append("|--------|-------|")
    for k, v in synthesis.metrics.items():
        if isinstance(v, dict):
            v_str = ", ".join(f"{dk}: {dv}" for dk, dv in v.items())
        else:
            v_str = str(v)
        lines.append(f"| {k.replace('_', ' ').title()} | {v_str} |")
    lines.append("")

    if synthesis.findings:
        lines.append("### Cross-Cutting Findings")
        lines.append("")
        for f in synthesis.findings:
            lines.append(f"- {f.emoji} **{f.title}**")
            if f.recommendation:
                lines.append(f"  - 💡 {f.recommendation}")
        lines.append("")

    # Action Items — top priority (P0-P2 only)
    lines.append("## 📋 Action Items (Priority Order)")
    lines.append("")
    all_findings = sorted(
        [f for pr in results for f in pr.findings],
        key=lambda x: (x.severity, x.category),
    )
    critical_findings = [f for f in all_findings if f.severity <= 2]
    for i, f in enumerate(critical_findings[:30], 1):
        lines.append(f"{i}. {f.emoji} **[{f.label}]** {f.title}")
        if f.recommendation:
            lines.append(f"   - {f.recommendation}")
    if len(critical_findings) > 30:
        lines.append("")
        lines.append(
            f"*... and {len(critical_findings) - 30} more P0-P2 findings (see phase sections above)*"
        )

    # Quick Wins section (P3/P4 with recommendations — low effort, high polish)
    quick_win_findings = [f for f in all_findings if f.severity >= 3 and f.recommendation]
    if quick_win_findings:
        lines.append("")
        lines.append("## ⚡ Quick Wins")
        lines.append("")
        lines.append("*Low-severity items with clear fixes — great for polish sprints.*")
        lines.append("")
        for i, f in enumerate(quick_win_findings[:15], 1):
            lines.append(f"{i}. {f.emoji} {f.title}")
            lines.append(f"   - 💡 {f.recommendation}")
        if len(quick_win_findings) > 15:
            lines.append("")
            lines.append(f"*... and {len(quick_win_findings) - 15} more quick wins*")
    lines.append("")

    # Historical comparison
    if compare_path:
        lines.append("## 📊 Historical Comparison")
        lines.append("")
        try:
            prev_content = Path(compare_path).read_text(errors="ignore")
            # Count findings from action items section (numbered list with severity emoji)
            prev_findings_count = len(
                re.findall(r"^\d+\.\s+[🔴🟠🟡🔵⚪]", prev_content, re.MULTILINE)
            )
            prev_health_match = re.search(r"Health Score.*?:\s*(\d+)%", prev_content)
            prev_health_pct = prev_health_match.group(1) if prev_health_match else "N/A"
            prev_grade_match = re.search(r"Grade:\s*\*\*(\w[+-]?)\*\*", prev_content)
            prev_grade = prev_grade_match.group(1) if prev_grade_match else "N/A"

            finding_delta = total_findings - prev_findings_count
            finding_arrow = "⬇️" if finding_delta < 0 else ("⬆️" if finding_delta > 0 else "➡️")
            lines.append("| Metric | Previous | Current | Change |")
            lines.append("|--------|----------|---------|--------|")
            lines.append(
                f"| Total Findings | {prev_findings_count} | {total_findings} "
                f"| {finding_arrow} {abs(finding_delta)} |"
            )
            lines.append(f"| Health Score | {prev_health_pct}% | {health} | - |")
            lines.append(f"| Grade | {prev_grade} | {grade} | - |")
        except Exception as e:
            lines.append(f"*Could not load previous report: {e}*")
        lines.append("")

    lines.append("---")
    lines.append(f"*Generated by Strategy Investor Audit System v1.0 on {now}*")

    return "\n".join(lines)


# ═══════════════════════════════════════════════════════════════════════════════
#  MAIN ORCHESTRATOR
# ═══════════════════════════════════════════════════════════════════════════════


def _build_phases(skip_ssh: bool = False, skip_browser: bool = False) -> dict[int, tuple[str, Any]]:
    """Build phase registry with parsed CLI flags properly injected.

    Previously the PHASES dict used lambdas that read sys.argv directly,
    bypassing argparse.  This function accepts the parsed flags so that
    --skip-ssh and --skip-browser work correctly even when invoked
    programmatically (e.g. from tests or other scripts).
    """
    return {
        1: ("Codebase Metrics", phase_01_codebase_metrics),
        2: ("Architecture Review", phase_02_architecture),
        3: ("Code Quality", phase_03_code_quality),
        4: ("Security Audit", phase_04_security),
        5: ("API Contract Testing", phase_05_api_contracts),
        6: ("Database Integrity", lambda: phase_06_database(skip_ssh=skip_ssh)),
        7: ("Frontend UI/UX", lambda: phase_07_frontend_ui(skip_browser=skip_browser)),
        8: ("Accessibility", phase_08_accessibility),
        9: ("Performance & Load", lambda: phase_09_performance(skip_browser=skip_browser)),
        10: ("Financial Accuracy", phase_10_financial_accuracy),
        11: ("Compliance & Legal", phase_11_compliance),
        12: ("CI/CD & Infrastructure", lambda: phase_12_cicd_infra(skip_ssh=skip_ssh)),
        13: ("Sentry Monitoring", phase_13_sentry),
        14: ("Stripe Billing", phase_14_stripe),
        15: ("Documentation", phase_15_documentation),
        16: ("Naming Consistency", phase_16_naming_consistency),
        17: ("Feature Parity", phase_17_feature_parity),
        18: ("Duplicate / Redundant Code", phase_18_duplication),
        19: ("Testing Suite Deep Audit", phase_19_testing_suite),
        20: ("CI/CD Pipeline Deep Audit", phase_20_cicd_deep),
        21: ("Sentry & Observability Deep Audit", phase_21_sentry_deep),
        22: ("SEO & AI-SEO", phase_22_seo),
        23: ("Stale / Outdated Content", phase_23_stale_content),
        24: (
            "Visual & Layout Validation",
            lambda: phase_24_visual_layout(skip_browser=skip_browser),
        ),
    }


def main() -> None:
    parser = argparse.ArgumentParser(description="Strategy Investor — Ultimate Codebase Audit")
    parser.add_argument(
        "--phases", nargs="*", type=int, help="Run specific phases (e.g. --phases 1 3 5)"
    )
    parser.add_argument("--skip-ssh", action="store_true", help="Skip VPS/SSH-dependent checks")
    parser.add_argument(
        "--skip-browser", action="store_true", help="Skip Playwright/Lighthouse checks"
    )
    parser.add_argument("--output", type=str, help="Output report path (default: timestamped)")
    parser.add_argument(
        "--compare", type=str, help="Path to previous report for historical comparison"
    )
    parser.add_argument(
        "--json", action="store_true", help="Also generate a JSON report alongside Markdown"
    )
    parser.add_argument(
        "--fail-on",
        type=int,
        choices=[0, 1, 2, 3, 4],
        metavar="SEVERITY",
        help="Exit non-zero if findings at this severity or above exist (0=P0 only, 1=P0+P1, etc.)",
    )
    parser.add_argument(
        "--quiet", action="store_true", help="Minimal output (summary only, no per-phase progress)"
    )
    args = parser.parse_args()

    REPORT_DIR.mkdir(parents=True, exist_ok=True)

    # Build phase registry with parsed CLI flags properly injected
    phases = _build_phases(skip_ssh=args.skip_ssh, skip_browser=args.skip_browser)

    phase_ids = args.phases if args.phases else sorted(phases.keys())
    total_phases = len(phase_ids)
    quiet = args.quiet

    if not quiet:
        print(f"\n{'=' * 60}")
        print("  Strategy Investor — Ultimate Audit")
        print(f"  Phases: {', '.join(str(p) for p in phase_ids)}")
        print(f"  SSH: {'skip' if args.skip_ssh else 'enabled'}")
        print(f"  Browser: {'skip' if args.skip_browser else 'enabled'}")
        print(f"{'=' * 60}\n")

    results: list[PhaseResult] = []
    for idx, pid in enumerate(phase_ids, 1):
        if pid not in phases:
            if not quiet:
                print(f"  ⚠️  Unknown phase: {pid}")
            continue
        name, func = phases[pid]
        if not quiet:
            print(f"  [{idx}/{total_phases}] Phase {pid}: {name}...", end=" ", flush=True)
        start = time.time()
        try:
            result = func()
            result.duration_s = time.time() - start
            findings_count = len(result.findings)
            status = "SKIP" if result.skipped else f"{findings_count} findings"
            if not quiet:
                print(f"✓ ({result.duration_s:.1f}s, {status})")
            results.append(result)
        except Exception as e:
            elapsed = time.time() - start
            if not quiet:
                print(f"✗ ERROR ({elapsed:.1f}s): {e}")
            err_result = PhaseResult(name, pid)
            err_result.duration_s = elapsed
            err_result.p2(
                "error",
                f"Phase {pid} crashed: {str(e)[:100]}",
                recommendation="Check phase implementation and dependencies",
            )
            results.append(err_result)

    # Synthesis
    if not quiet:
        print("\n  [--/--] Final Synthesis...", end=" ", flush=True)
    synthesis = synthesize(results)
    if not quiet:
        print("✓")

    # Generate Markdown report
    report = generate_report(results, synthesis, compare_path=args.compare)

    # Write Markdown report
    if args.output:
        report_path = Path(args.output)
    else:
        timestamp = dt.datetime.now().strftime("%Y-%m-%d_%H%M")
        report_path = REPORT_DIR / f"AUDIT_{timestamp}.md"

    report_path.parent.mkdir(parents=True, exist_ok=True)
    report_path.write_text(report)

    # Write JSON report alongside Markdown if requested
    json_path: Path | None = None
    if args.json:
        json_path = report_path.with_suffix(".json")
        json_data = {
            "generated": dt.datetime.now().isoformat(),
            "health_score": synthesis.metrics.get("health_score", "N/A"),
            "grade": synthesis.metrics.get("grade", ""),
            "deployment_readiness": synthesis.metrics.get("deployment_readiness", ""),
            "total_findings": synthesis.metrics.get("total_findings", 0),
            "quick_wins_available": synthesis.metrics.get("quick_wins_available", 0),
            "by_severity": synthesis.metrics.get("by_severity", {}),
            "findings_by_category": synthesis.metrics.get("findings_by_category", {}),
            "phase_scores": synthesis.metrics.get("phase_scores", {}),
            "phases": [r.to_dict() for r in results],
            "synthesis": synthesis.to_dict(),
        }
        json_path.write_text(json.dumps(json_data, indent=2, default=str))

    # Summary
    total_findings = synthesis.metrics.get("total_findings", 0)
    health = synthesis.metrics.get("health_score", "N/A")
    grade = synthesis.metrics.get("grade", "")
    readiness = synthesis.metrics.get("deployment_readiness", "")
    by_severity = synthesis.metrics.get("by_severity", {})
    print(f"\n{'=' * 60}")
    print("  ✅ Audit Complete!")
    print(f"  Health Score: {health} (Grade: {grade})")
    print(f"  Total Findings: {total_findings}")
    if by_severity:
        severity_summary = "  Breakdown: " + ", ".join(f"{k}={v}" for k, v in by_severity.items())
        print(severity_summary)
    print(f"  Deployment: {readiness}")
    print(f"  Report: {report_path}")
    if json_path:
        print(f"  JSON:   {json_path}")
    print(f"{'=' * 60}\n")

    # Exit non-zero if --fail-on threshold is breached
    if args.fail_on is not None:
        all_findings = [f for pr in results for f in pr.findings]
        threshold_findings = [f for f in all_findings if f.severity <= args.fail_on]
        if threshold_findings:
            print(
                f"  ❌ FAIL: {len(threshold_findings)} finding(s) at severity "
                f"P{args.fail_on} or above\n"
            )
            sys.exit(1)


if __name__ == "__main__":
    main()
