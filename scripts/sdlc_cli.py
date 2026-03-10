#!/usr/bin/env python3
"""
SDLC CLI — Autonomous SDLC Agentic System Command-Line Interface

Usage (run from robo-advisor/ directory with venv activated):

  Trigger pipeline:
    python scripts/sdlc_cli.py run "Fix the rate limiting bug in Sentry ISSUE-123"
    python scripts/sdlc_cli.py run --dry-run "Add pagination to /api/v1/portfolios"
    python scripts/sdlc_cli.py run --agent implementation "refactor analytics_service.py"

  Inspect state:
    python scripts/sdlc_cli.py status
    python scripts/sdlc_cli.py history
    python scripts/sdlc_cli.py history --run <run_id>
    python scripts/sdlc_cli.py agents
    python scripts/sdlc_cli.py patterns

  Memory management:
    python scripts/sdlc_cli.py memory list
    python scripts/sdlc_cli.py memory search "circuit breaker"
    python scripts/sdlc_cli.py memory show <id>

  Agent config management:
    python scripts/sdlc_cli.py agent-config show <agent_name>
    python scripts/sdlc_cli.py agent-config reset <agent_name>
    python scripts/sdlc_cli.py agent-improve now
"""

import argparse
import asyncio
import json
import os
import sys
from pathlib import Path

# Ensure the robo-advisor package root is on sys.path so `src.*` imports work
_REPO_ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(_REPO_ROOT))

# Load .env before importing anything else
from dotenv import load_dotenv

load_dotenv(_REPO_ROOT / ".env")


def _get_db():
    from src.database.connection import SessionLocal

    return SessionLocal()


def _get_orchestrator(db):
    from src.core.blackboard import Blackboard
    from src.sdlc.orchestrator import SDLCOrchestrator

    return SDLCOrchestrator.from_env(db=db, blackboard=Blackboard())


def _print_json(obj: object) -> None:
    print(json.dumps(obj, indent=2, default=str))


def _check_enabled() -> None:
    if os.environ.get("SDLC_ENABLED", "false").lower() != "true":
        print(
            "ERROR: SDLC system is disabled. Set SDLC_ENABLED=true in your .env file.",
            file=sys.stderr,
        )
        sys.exit(1)


# =============================================================================
# run
# =============================================================================


def cmd_run(args: argparse.Namespace) -> None:
    _check_enabled()
    db = _get_db()
    try:
        orchestrator = _get_orchestrator(db)
        result = asyncio.run(
            orchestrator.run(
                task=args.task,
                trigger_source="cli",
                trigger_payload={"task": args.task, "dry_run": args.dry_run, "agent": args.agent},
                dry_run=args.dry_run,
            )
        )
        print("\n=== SDLC Pipeline Result ===")
        print(f"  run_id          : {result.get('run_id')}")
        print(f"  deploy_decision : {result.get('deploy_decision')}")
        print(f"  memories_saved  : {result.get('reflection', {}).get('memories_saved', 0)}")
        if result.get("error"):
            print(f"  error           : {result['error']}")
        print()
    finally:
        db.close()


# =============================================================================
# status
# =============================================================================


def cmd_status(args: argparse.Namespace) -> None:
    _check_enabled()
    from sqlalchemy import text

    db = _get_db()
    try:
        last = db.execute(
            text(
                """
                SELECT run_id, trigger_source, task_description, deploy_decision,
                       started_at, completed_at, error_message
                FROM sdlc_task_runs
                ORDER BY started_at DESC
                LIMIT 1
                """
            )
        ).fetchone()
        active = db.execute(
            text("SELECT count(*) FROM sdlc_task_runs WHERE completed_at IS NULL")
        ).scalar()

        print("\n=== SDLC System Status ===")
        print(f"  SDLC_ENABLED : {os.environ.get('SDLC_ENABLED', 'false')}")
        print(f"  Active runs  : {active}")
        if last:
            print("\nLast run:")
            print(f"  run_id          : {last.run_id}")
            print(f"  trigger         : {last.trigger_source}")
            print(f"  task            : {(last.task_description or '')[:80]}")
            print(f"  decision        : {last.deploy_decision}")
            print(f"  started         : {last.started_at}")
            print(f"  completed       : {last.completed_at}")
            if last.error_message:
                print(f"  error           : {last.error_message[:120]}")
        else:
            print("\nNo pipeline runs recorded yet.")
        print()
    finally:
        db.close()


# =============================================================================
# history
# =============================================================================


def cmd_history(args: argparse.Namespace) -> None:
    _check_enabled()
    from sqlalchemy import text

    db = _get_db()
    try:
        if args.run:
            row = db.execute(
                text("SELECT * FROM sdlc_task_runs WHERE run_id = :rid"),
                {"rid": args.run},
            ).fetchone()
            if not row:
                print(f"Run '{args.run}' not found.", file=sys.stderr)
                sys.exit(1)
            agents = db.execute(
                text(
                    """
                    SELECT agent_name, model_used, invocation_number,
                           input_tokens, output_tokens, cost_usd,
                           success, error_message, started_at, completed_at,
                           self_assessment
                    FROM sdlc_agent_runs
                    WHERE task_run_id = :tid
                    ORDER BY started_at
                    """
                ),
                {"tid": row.id},
            ).fetchall()
            print("\n=== Run Detail ===")
            _print_json(dict(row._mapping))
            print("\n=== Agent Runs ===")
            _print_json([dict(a._mapping) for a in agents])
        else:
            rows = db.execute(
                text(
                    """
                    SELECT run_id, trigger_source, deploy_decision,
                           total_cost_usd, started_at, completed_at
                    FROM sdlc_task_runs
                    ORDER BY started_at DESC
                    LIMIT 10
                    """
                )
            ).fetchall()
            print("\n=== Last 10 SDLC Runs ===")
            for r in rows:
                status_icon = "✓" if r.deploy_decision in ("approved", "dry_run") else "✗"
                print(
                    f"  {status_icon} {r.run_id[:8]}.. | {str(r.started_at)[:16]} | "
                    f"{r.trigger_source:8} | {str(r.deploy_decision):12} | "
                    f"${float(r.total_cost_usd or 0):.3f}"
                )
            print()
    finally:
        db.close()


# =============================================================================
# agents
# =============================================================================


def cmd_agents(args: argparse.Namespace) -> None:
    _check_enabled()
    from sqlalchemy import text

    db = _get_db()
    try:
        rows = db.execute(
            text(
                """
                SELECT
                    agent_name,
                    count(*) as runs,
                    round(avg((self_assessment->>'quality_score')::float)::numeric, 2) as avg_quality,
                    max(started_at) as last_run
                FROM sdlc_agent_runs
                WHERE self_assessment IS NOT NULL
                GROUP BY agent_name
                ORDER BY avg_quality ASC
                """
            )
        ).fetchall()
        configs = db.execute(
            text("SELECT agent_name, version, updated_at FROM sdlc_agent_configs")
        ).fetchall()
        config_map = {r.agent_name: r.version for r in configs}

        print("\n=== Agent Performance (all time) ===")
        print(f"  {'Agent':<30} {'Runs':>5} {'Avg Quality':>12} {'Config v':>9} {'Last Run'}")
        print("  " + "-" * 75)
        for r in rows:
            print(
                f"  {r.agent_name:<30} {r.runs:>5} {str(r.avg_quality or '?'):>12} "
                f"{config_map.get(r.agent_name, 0):>9} {str(r.last_run)[:16]}"
            )
        print()
    finally:
        db.close()


# =============================================================================
# patterns
# =============================================================================


def cmd_patterns(args: argparse.Namespace) -> None:
    _check_enabled()
    from sqlalchemy import text

    db = _get_db()
    try:
        rows = db.execute(
            text(
                """
                SELECT id, pattern_type, title, severity, occurrence_count, is_resolved, created_at
                FROM sdlc_patterns
                WHERE is_resolved = false
                ORDER BY severity, occurrence_count DESC
                """
            )
        ).fetchall()
        print("\n=== Active Pattern Alerts ===")
        if not rows:
            print("  No active patterns.")
        for r in rows:
            print(
                f"  [{r.severity:8}] #{r.id} {r.pattern_type}: {r.title} "
                f"(×{r.occurrence_count}) — {str(r.created_at)[:10]}"
            )
        print()
    finally:
        db.close()


# =============================================================================
# memory
# =============================================================================


def cmd_memory(args: argparse.Namespace) -> None:
    _check_enabled()
    db = _get_db()
    try:
        if args.memory_cmd == "list":
            from src.sdlc.memory.memory_retriever import retrieve_memories

            mems = retrieve_memories(db=db, query_text="deployment security review", top_k=20)
            print(f"\n=== Recent Memories ({len(mems)}) ===")
            for m in mems:
                print(
                    f"  #{m['id']:4} [{m['memory_type']:25}] score={m['composite_score']:.3f} "
                    f"| {m['title'][:60]}"
                )
            print()

        elif args.memory_cmd == "search":
            from src.sdlc.memory.memory_retriever import search_memories

            query = " ".join(args.query)
            mems = search_memories(db=db, query=query, limit=20)
            print(f"\n=== Memory Search: {query!r} ({len(mems)} results) ===")
            for m in mems:
                print(
                    f"  #{m['id']:4} [{m['memory_type']:25}] score={m['composite_score']:.3f} "
                    f"| {m['title'][:60]}"
                )
            print()

        elif args.memory_cmd == "show":
            from src.sdlc.memory.memory_retriever import get_memory

            mem = get_memory(db=db, memory_id=int(args.memory_id))
            if not mem:
                print(f"Memory {args.memory_id} not found.", file=sys.stderr)
                sys.exit(1)
            _print_json(mem)

        else:
            print(f"Unknown memory command: {args.memory_cmd}", file=sys.stderr)
            sys.exit(1)
    finally:
        db.close()


# =============================================================================
# agent-config
# =============================================================================


def cmd_agent_config(args: argparse.Namespace) -> None:
    _check_enabled()
    from sqlalchemy import text

    db = _get_db()
    try:
        if args.config_cmd == "show":
            row = db.execute(
                text("SELECT * FROM sdlc_agent_configs WHERE agent_name = :name"),
                {"name": args.agent_name},
            ).fetchone()
            if not row:
                print(f"No evolved config for agent '{args.agent_name}'. Using hardcoded default.")
            else:
                print(f"\n=== Agent Config: {args.agent_name} (v{row.version}) ===")
                print(f"Updated: {row.updated_at}")
                print(f"Rationale: {row.improvement_rationale}")
                print(f"\nSystem Prompt:\n{row.system_prompt}")

        elif args.config_cmd == "reset":
            from src.database.sdlc_models import SDLCAgentConfig

            existing = (
                db.query(SDLCAgentConfig)
                .filter(SDLCAgentConfig.agent_name == args.agent_name)
                .first()
            )
            if existing:
                db.delete(existing)
                db.commit()
                print(f"Agent config for '{args.agent_name}' deleted. Will use hardcoded default.")
            else:
                print(f"No evolved config found for '{args.agent_name}'. Nothing to reset.")

        else:
            print(f"Unknown agent-config command: {args.config_cmd}", file=sys.stderr)
            sys.exit(1)
    finally:
        db.close()


# =============================================================================
# agent-improve
# =============================================================================


def cmd_agent_improve(args: argparse.Namespace) -> None:
    _check_enabled()
    if args.improve_cmd != "now":
        print(f"Unknown agent-improve command: {args.improve_cmd}", file=sys.stderr)
        sys.exit(1)

    db = _get_db()
    try:
        from src.sdlc.reflection import ReflectionEngine
        from src.sdlc.sdlc_ai_service import SDLCAIService

        ai_service = SDLCAIService.from_env()
        engine = ReflectionEngine(ai_service=ai_service, db=db)
        result = asyncio.run(engine.run_agent_improvement(triggered_by_run_id="cli"))
        print("\n=== Agent Improvement Result ===")
        if result.get("agents_updated"):
            print(f"  Updated agents: {', '.join(result['agents_updated'])}")
        else:
            print(f"  Skipped: {result.get('skipped_reason')}")
        print()
    finally:
        db.close()


# =============================================================================
# ARG PARSER
# =============================================================================


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="sdlc_cli.py",
        description="SDLC Agentic System CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    sub = parser.add_subparsers(dest="command", required=True)

    # run
    p_run = sub.add_parser("run", help="Trigger a full SDLC pipeline run")
    p_run.add_argument("task", help="Task description")
    p_run.add_argument("--dry-run", action="store_true", help="Plan only, no commits or deploys")
    p_run.add_argument("--agent", default=None, help="Run only this single agent")

    # status
    sub.add_parser("status", help="Show system status and last run result")

    # history
    p_hist = sub.add_parser("history", help="Show run history")
    p_hist.add_argument("--run", default=None, metavar="RUN_ID", help="Show detail for one run")

    # agents
    sub.add_parser("agents", help="Show per-agent performance metrics")

    # patterns
    sub.add_parser("patterns", help="Show active recurring pattern alerts")

    # memory
    p_mem = sub.add_parser("memory", help="Memory management")
    mem_sub = p_mem.add_subparsers(dest="memory_cmd", required=True)
    mem_sub.add_parser("list", help="List 20 most recent memories")
    p_search = mem_sub.add_parser("search", help="Full-text search memories")
    p_search.add_argument("query", nargs="+", help="Search terms")
    p_show = mem_sub.add_parser("show", help="Show a single memory by ID")
    p_show.add_argument("memory_id", help="Memory ID")

    # agent-config
    p_cfg = sub.add_parser("agent-config", help="Agent config management")
    cfg_sub = p_cfg.add_subparsers(dest="config_cmd", required=True)
    p_cfg_show = cfg_sub.add_parser("show", help="Show current evolved system prompt")
    p_cfg_show.add_argument("agent_name", help="Agent name (e.g. implementation_agent)")
    p_cfg_reset = cfg_sub.add_parser("reset", help="Revert to hardcoded default prompt")
    p_cfg_reset.add_argument("agent_name", help="Agent name")

    # agent-improve
    p_imp = sub.add_parser("agent-improve", help="Trigger agent prompt improvement")
    imp_sub = p_imp.add_subparsers(dest="improve_cmd", required=True)
    imp_sub.add_parser("now", help="Run agent improvement immediately")

    return parser


def main() -> None:
    parser = build_parser()
    args = parser.parse_args()

    dispatch = {
        "run": cmd_run,
        "status": cmd_status,
        "history": cmd_history,
        "agents": cmd_agents,
        "patterns": cmd_patterns,
        "memory": cmd_memory,
        "agent-config": cmd_agent_config,
        "agent-improve": cmd_agent_improve,
    }

    fn = dispatch.get(args.command)
    if fn is None:
        parser.print_help()
        sys.exit(1)
    fn(args)


if __name__ == "__main__":
    main()
