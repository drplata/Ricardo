"""
File Tools

Tools for reading and writing files within the SDLC-managed repository.
All paths are resolved relative to SDLC_GIT_REPO_PATH to prevent
directory traversal attacks.

Tool definitions (for Claude tool_use API):
    read_file, write_file, search_code, apply_patch, list_directory
"""

import difflib
import os
import re
from pathlib import Path

from src.sdlc.exceptions import ToolExecutionError
from src.utils.logger import get_logger

logger = get_logger(__name__)


def _repo_path() -> Path:
    raw = os.environ.get("SDLC_GIT_REPO_PATH", "")
    if not raw:
        raise ToolExecutionError("file_tools", "SDLC_GIT_REPO_PATH is not configured.")
    return Path(raw).resolve()


def _project_root() -> Path:
    """Return the project root (parent of the repo dir, where .vscode/ lives)."""
    return _repo_path().parent


# Common path mistakes agents make → correct paths
_PATH_ALIASES: dict[str, str] = {
    # Flat model files (agents often add a models/ subdir that doesn't exist)
    "src/database/models/ai_models.py": "src/database/ai_models.py",
    "src/database/models/billing_models.py": "src/database/billing_models.py",
    "src/database/models/broker_models.py": "src/database/broker_models.py",
    "src/database/models/sdlc_models.py": "src/database/sdlc_models.py",
    "src/database/models/analytics_models.py": "src/database/analytics_models.py",
    "src/database/models/admin_models.py": "src/database/admin_models.py",
    "src/database/models/models.py": "src/database/models.py",
    "src/database/models.py": "src/database/models.py",
    # Migrations dir is called 'migrations', not 'alembic'
    "alembic/versions": "migrations/versions",
    "alembic/env.py": "migrations/env.py",
    # Main app entrypoint
    "src/main.py": "src/api/main.py",
    "main.py": "src/api/main.py",
    "app/main.py": "src/api/main.py",
    # Schemas live inside api/routes, not a top-level schemas dir
    "src/api/schemas": "src/api/routes",
    "src/schemas": "src/api/routes",
}

# Paths that live in the project root (parent of repo), not inside the repo itself.
# These are resolved against _project_root() instead of _repo_path().
_PROJECT_ROOT_PATHS: set[str] = {
    ".vscode/mcp.json",
    ".vscode",
    "CLAUDE.md",
    "conversation_summaries.md",
}


def _safe_resolve(relative_path: str) -> Path:
    """Resolve a relative path against the repo root, rejecting traversal.

    Applies known path aliases to correct common agent mistakes before resolving.
    Paths in _PROJECT_ROOT_PATHS are resolved against the project root (parent
    of the repo dir) where .vscode/, CLAUDE.md etc. live.
    """
    # Strip leading repo-name prefix agents sometimes prepend (e.g. "robo-advisor/src/…")
    for _prefix in ("robo-advisor/", "robo_advisor/"):
        if relative_path.startswith(_prefix):
            relative_path = relative_path[len(_prefix) :]
            logger.info("file_tools: stripped repo prefix → '%s'", relative_path)
            break

    # Check if this is a project-root-level path (e.g. .vscode/mcp.json)
    if relative_path in _PROJECT_ROOT_PATHS or any(
        relative_path.startswith(p + "/") for p in _PROJECT_ROOT_PATHS
    ):
        root = _project_root()
        target = (root / relative_path).resolve()
        if not str(target).startswith(str(root)):
            raise ToolExecutionError(
                "file_tools", f"Path traversal attempt rejected: '{relative_path}'"
            )
        return target

    # Apply alias if path or prefix matches
    corrected = _PATH_ALIASES.get(relative_path, relative_path)
    if corrected != relative_path:
        logger.info("file_tools: path alias '%s' → '%s'", relative_path, corrected)

    repo = _repo_path()
    target = (repo / corrected).resolve()
    if not str(target).startswith(str(repo)):
        raise ToolExecutionError(
            "file_tools", f"Path traversal attempt rejected: '{relative_path}'"
        )
    return target


# =============================================================================
# TOOL IMPLEMENTATIONS
# =============================================================================


def read_file(path: str, start_line: int = 1, end_line: int | None = None) -> str:
    """
    Read a file from the repository.

    Args:
        path: File path relative to SDLC_GIT_REPO_PATH.
        start_line: First line to return (1-indexed, default 1).
        end_line: Last line to return (inclusive). If None, reads to EOF.

    Returns:
        File content as a string with line numbers prefixed.
    """
    target = _safe_resolve(path)
    if not target.exists():
        raise ToolExecutionError("read_file", f"File not found: {path}")
    if not target.is_file():
        raise ToolExecutionError("read_file", f"Path is not a file: {path}")

    content = target.read_text(encoding="utf-8", errors="replace")
    lines = content.splitlines(keepends=True)

    start_idx = max(0, start_line - 1)
    end_idx = len(lines) if end_line is None else min(end_line, len(lines))
    selected = lines[start_idx:end_idx]

    numbered = "".join(f"{start_idx + i + 1:6d}  {line}" for i, line in enumerate(selected))
    return numbered


def write_file(path: str, content: str, create_dirs: bool = True) -> str:
    """
    Write content to a file in the repository.

    Creates the file if it does not exist. Creates parent directories if
    create_dirs is True. Overwrites existing content.

    Returns:
        Confirmation message with bytes written.
    """
    target = _safe_resolve(path)
    if create_dirs:
        target.parent.mkdir(parents=True, exist_ok=True)
    target.write_text(content, encoding="utf-8")
    logger.info("write_file: wrote %d bytes to %s", len(content), path)
    return f"Wrote {len(content)} bytes to {path}"


def search_code(
    pattern: str,
    directory: str = ".",
    file_glob: str = "*.py",
    max_results: int = 50,
) -> str:
    """
    Search for a regex pattern in source files within a directory.

    Args:
        pattern: Python regex pattern to search for.
        directory: Directory to search, relative to repo root.
        file_glob: Glob pattern for file selection (e.g. "*.py", "*.ts").
        max_results: Maximum number of matching lines to return.

    Returns:
        Matching lines formatted as "path:lineno: content".
    """
    base = _safe_resolve(directory)
    if not base.exists():
        raise ToolExecutionError("search_code", f"Directory not found: {directory}")

    try:
        compiled = re.compile(pattern, re.MULTILINE)
    except re.error as exc:
        raise ToolExecutionError("search_code", f"Invalid regex: {exc}") from exc

    results = []
    for filepath in sorted(base.rglob(file_glob)):
        if not filepath.is_file():
            continue
        # Skip common non-source dirs
        parts = filepath.parts
        if any(p in parts for p in (".venv", "__pycache__", "node_modules", ".git")):
            continue
        try:
            text = filepath.read_text(encoding="utf-8", errors="replace")
        except OSError:
            continue
        for lineno, line in enumerate(text.splitlines(), start=1):
            if compiled.search(line):
                rel = filepath.relative_to(_repo_path())
                results.append(f"{rel}:{lineno}: {line.rstrip()}")
                if len(results) >= max_results:
                    results.append(f"... (truncated at {max_results} results)")
                    return "\n".join(results)

    if not results:
        return f"No matches found for pattern '{pattern}' in {directory}/{file_glob}"
    return "\n".join(results)


def apply_patch(
    path: str,
    old_string: str,
    new_string: str,
    replace_all: bool = False,
) -> str:
    """
    Apply an exact string replacement to a file (like Claude Code's Edit tool).

    Args:
        path: File path relative to repo root.
        old_string: Exact string to replace (must be unique unless replace_all=True).
        new_string: Replacement string.
        replace_all: If True, replace all occurrences; otherwise exactly one.

    Returns:
        Diff of the change as a unified diff string.
    """
    target = _safe_resolve(path)
    if not target.exists():
        raise ToolExecutionError("apply_patch", f"File not found: {path}")

    original = target.read_text(encoding="utf-8")
    count = original.count(old_string)

    if count == 0:
        raise ToolExecutionError("apply_patch", f"old_string not found in {path}. No change made.")
    if count > 1 and not replace_all:
        raise ToolExecutionError(
            "apply_patch",
            f"old_string found {count} times in {path}. "
            "Use replace_all=True or provide more context to make it unique.",
        )

    if replace_all:
        modified = original.replace(old_string, new_string)
    else:
        modified = original.replace(old_string, new_string, 1)

    target.write_text(modified, encoding="utf-8")

    diff = "".join(
        difflib.unified_diff(
            original.splitlines(keepends=True),
            modified.splitlines(keepends=True),
            fromfile=f"a/{path}",
            tofile=f"b/{path}",
            n=3,
        )
    )
    logger.info("apply_patch: patched %s (%d occurrences)", path, count if replace_all else 1)
    return diff or "(no visible diff — only whitespace changed)"


def list_directory(directory: str = ".", depth: int = 2) -> str:
    """
    List files and directories up to a given depth.

    Returns:
        Tree-formatted directory listing.
    """
    base = _safe_resolve(directory)
    if not base.exists():
        raise ToolExecutionError("list_directory", f"Directory not found: {directory}")

    lines = [str(base.relative_to(_repo_path()))]
    _walk_tree(base, _repo_path(), lines, prefix="", current_depth=0, max_depth=depth)
    return "\n".join(lines)


def _walk_tree(
    path: Path,
    repo_root: Path,
    lines: list[str],
    prefix: str,
    current_depth: int,
    max_depth: int,
) -> None:
    if current_depth >= max_depth:
        return
    skip_dirs = {".venv", "__pycache__", "node_modules", ".git", ".mypy_cache"}
    children = sorted(path.iterdir(), key=lambda p: (p.is_file(), p.name))
    for i, child in enumerate(children):
        if child.name in skip_dirs:
            continue
        connector = "└── " if i == len(children) - 1 else "├── "
        lines.append(f"{prefix}{connector}{child.name}")
        if child.is_dir():
            extension = "    " if i == len(children) - 1 else "│   "
            _walk_tree(child, repo_root, lines, prefix + extension, current_depth + 1, max_depth)


# =============================================================================
# CLAUDE TOOL DEFINITIONS (passed via tool_use API)
# =============================================================================

READ_FILE_TOOL = {
    "name": "read_file",
    "description": "Read a file from the repository with optional line range.",
    "input_schema": {
        "type": "object",
        "properties": {
            "path": {"type": "string", "description": "File path relative to repo root."},
            "start_line": {"type": "integer", "description": "First line (1-indexed)."},
            "end_line": {"type": "integer", "description": "Last line (inclusive)."},
        },
        "required": ["path"],
    },
}

WRITE_FILE_TOOL = {
    "name": "write_file",
    "description": "Write or overwrite a file in the repository.",
    "input_schema": {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "content": {"type": "string"},
            "create_dirs": {"type": "boolean", "default": True},
        },
        "required": ["path", "content"],
    },
}

SEARCH_CODE_TOOL = {
    "name": "search_code",
    "description": "Search for a regex pattern in source files.",
    "input_schema": {
        "type": "object",
        "properties": {
            "pattern": {"type": "string"},
            "directory": {"type": "string", "default": "."},
            "file_glob": {"type": "string", "default": "*.py"},
            "max_results": {"type": "integer", "default": 50},
        },
        "required": ["pattern"],
    },
}

APPLY_PATCH_TOOL = {
    "name": "apply_patch",
    "description": "Apply an exact string replacement to a file.",
    "input_schema": {
        "type": "object",
        "properties": {
            "path": {"type": "string"},
            "old_string": {"type": "string"},
            "new_string": {"type": "string"},
            "replace_all": {"type": "boolean", "default": False},
        },
        "required": ["path", "old_string", "new_string"],
    },
}

LIST_DIRECTORY_TOOL = {
    "name": "list_directory",
    "description": "List files and directories in a tree view.",
    "input_schema": {
        "type": "object",
        "properties": {
            "directory": {"type": "string", "default": "."},
            "depth": {"type": "integer", "default": 2},
        },
        "required": [],
    },
}


TOOL_DISPATCH: dict[str, callable] = {
    "read_file": read_file,
    "write_file": write_file,
    "search_code": search_code,
    "apply_patch": apply_patch,
    "list_directory": list_directory,
}
