"""
Git Tools

Tools for git operations within the SDLC-managed repository.
All commands run via subprocess against SDLC_GIT_REPO_PATH.

Available tools:
    get_git_diff    — diff of staged or branch changes
    git_status      — current working tree status
    git_log         — recent commit history
    git_checkout    — create and switch to a new branch
    git_commit      — stage files and create a commit
    git_push        — push branch to remote origin
"""

import os
import subprocess
from pathlib import Path

from src.sdlc.exceptions import ToolExecutionError
from src.utils.logger import get_logger

logger = get_logger(__name__)


def _repo() -> Path:
    raw = os.environ.get("SDLC_GIT_REPO_PATH", "")
    if not raw:
        raise ToolExecutionError("git_tools", "SDLC_GIT_REPO_PATH is not configured.")
    return Path(raw).resolve()


def _run_git(*args: str, timeout: int = 60) -> str:
    """Run a git command in the repo directory. Returns stdout as string."""
    cmd = ["git"] + list(args)
    try:
        result = subprocess.run(
            cmd,
            cwd=str(_repo()),
            capture_output=True,
            text=True,
            timeout=timeout,
        )
    except subprocess.TimeoutExpired:
        raise ToolExecutionError("git_tools", f"git command timed out: {' '.join(cmd)}")
    except FileNotFoundError:
        raise ToolExecutionError("git_tools", "git binary not found on PATH")

    if result.returncode != 0:
        raise ToolExecutionError(
            "git_tools",
            f"git {' '.join(args)} exited {result.returncode}: {result.stderr.strip()}",
        )
    return result.stdout.strip()


# =============================================================================
# TOOL IMPLEMENTATIONS
# =============================================================================


def get_git_diff(
    base: str = "HEAD",
    target: str = "",
    paths: list[str] | None = None,
    staged: bool = False,
) -> str:
    """
    Get a unified diff.

    Args:
        base: Base commit/branch (default HEAD).
        target: Target commit/branch. If empty, compares working tree to base.
        paths: Limit diff to these paths (relative to repo root).
        staged: If True, show staged changes (git diff --cached).

    Returns:
        Unified diff string.
    """
    args = ["diff", "--unified=5"]
    if staged:
        args.append("--cached")
    if target:
        args += [f"{base}...{target}"]
    elif not staged:
        args.append(base)
    if paths:
        args.append("--")
        args.extend(paths)
    return _run_git(*args) or "(no changes)"


def git_status() -> str:
    """Return current working tree status (git status --short)."""
    return _run_git("status", "--short") or "(clean working tree)"


def git_log(max_count: int = 10, oneline: bool = True) -> str:
    """Return recent commit log."""
    args = ["log", f"--max-count={max_count}"]
    if oneline:
        args.append("--oneline")
    return _run_git(*args)


def git_checkout(branch: str, create: bool = True) -> str:
    """
    Switch to a branch, creating it if requested.

    Args:
        branch: Branch name.
        create: If True, create with -b flag.

    Returns:
        Confirmation message.
    """
    args = ["checkout", "-b", branch] if create else ["checkout", branch]
    _run_git(*args)
    logger.info("git_checkout: switched to branch '%s' (created=%s)", branch, create)
    return f"Switched to branch '{branch}'"


def git_add(paths: list[str]) -> str:
    """Stage specific files for commit."""
    _run_git("add", "--", *paths)
    return f"Staged: {', '.join(paths)}"


def git_commit(message: str, paths: list[str] | None = None) -> str:
    """
    Create a commit. Stages specified paths first if provided.

    Args:
        message: Commit message (author line added automatically).
        paths: Files to stage. If None, commits all already-staged changes.

    Returns:
        Commit hash and message.
    """
    if paths:
        git_add(paths)
    full_message = f"{message}\n\nCo-Authored-By: SDLC Agent <sdlc@strategy-investor.com>"
    _run_git("commit", "-m", full_message)
    latest = _run_git("log", "--oneline", "-1")
    logger.info("git_commit: %s", latest)
    return f"Committed: {latest}"


def git_push(branch: str, remote: str = "origin") -> str:
    """
    Push branch to remote.

    Returns:
        Confirmation with remote URL.
    """
    _run_git("push", "-u", remote, branch, timeout=120)
    logger.info("git_push: pushed '%s' to '%s'", branch, remote)
    return f"Pushed branch '{branch}' to '{remote}'"


def git_current_branch() -> str:
    """Return the name of the current branch."""
    return _run_git("rev-parse", "--abbrev-ref", "HEAD")


def git_current_sha() -> str:
    """Return the current HEAD commit SHA (short)."""
    return _run_git("rev-parse", "--short", "HEAD")


# =============================================================================
# CLAUDE TOOL DEFINITIONS
# =============================================================================

GET_GIT_DIFF_TOOL = {
    "name": "get_git_diff",
    "description": "Get a unified diff of code changes.",
    "input_schema": {
        "type": "object",
        "properties": {
            "base": {"type": "string", "default": "HEAD"},
            "target": {"type": "string", "default": ""},
            "paths": {"type": "array", "items": {"type": "string"}},
            "staged": {"type": "boolean", "default": False},
        },
        "required": [],
    },
}

GIT_STATUS_TOOL = {
    "name": "git_status",
    "description": "Get current git working tree status.",
    "input_schema": {"type": "object", "properties": {}, "required": []},
}


TOOL_DISPATCH: dict[str, callable] = {
    "get_git_diff": get_git_diff,
    "git_status": git_status,
    "git_log": git_log,
    "git_checkout": git_checkout,
    "git_add": git_add,
    "git_commit": git_commit,
    "git_push": git_push,
    "git_current_branch": git_current_branch,
    "git_current_sha": git_current_sha,
}
