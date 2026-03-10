"""
SDLC Celery Tasks

Four scheduled tasks and one on-demand pipeline task:

1. sdlc_pipeline_task         — run the full 11-phase SDLC pipeline (on-demand)
2. sdlc_daily_health_task     — 03:00 UTC daily health review (MonitoringAgent)
3. sdlc_weekly_code_review    — Sunday 04:00 UTC code quality review (ReviewAgent)
4. sdlc_pattern_decay_task    — 05:00 UTC relevance decay + pattern promotion
5. sdlc_agent_improve_task    — Monday 02:00 UTC Opus agent prompt improvement

All tasks use deferred imports inside function bodies to prevent circular import
issues at Celery worker startup (same pattern as src/tasks/analysis_tasks.py).

NOTE: We avoid asyncio.run() because Celery workers using gevent/eventlet pools
already have a running event loop, causing "cannot run nested event loop" errors.
Instead we create a fresh loop per task invocation.
"""

import asyncio
import logging
from typing import Any

from src.core.celery_app import celery_task

logger = logging.getLogger(__name__)


# =============================================================================
# ON-DEMAND PIPELINE TASK
# =============================================================================


@celery_task(name="src.tasks.sdlc_tasks.sdlc_pipeline_task", bind=True, max_retries=0)
def sdlc_pipeline_task(
    self,
    task: str,
    trigger_source: str = "cli",
    dry_run: bool = False,
    agent: str | None = None,
    trigger_payload: dict[str, Any] | None = None,
) -> dict[str, Any]:
    """
    Run the full SDLC pipeline for a given task.

    Args:
        task:            Natural-language task description.
        trigger_source:  'cli' | 'github' | 'sentry' | 'scheduled'.
        dry_run:         Plan-only mode — no git commits or deploys.
        agent:           If set, run only this single agent.
        trigger_payload: Raw webhook/CLI payload for audit trail.

    Returns:
        Dict with: run_id, deploy_decision, memories_saved, error (if any).
    """
    from src.core.blackboard import Blackboard
    from src.database.connection import SessionLocal
    from src.sdlc.exceptions import SDLCDisabledError
    from src.sdlc.orchestrator import SDLCOrchestrator

    db = SessionLocal()
    try:
        blackboard = Blackboard()
        orchestrator = SDLCOrchestrator.from_env(db=db, blackboard=blackboard)

        loop = asyncio.new_event_loop()
        try:
            result = loop.run_until_complete(
                orchestrator.run(
                    task=task,
                    trigger_source=trigger_source,
                    trigger_payload=trigger_payload or {},
                    dry_run=dry_run,
                )
            )
        finally:
            loop.close()
        logger.info(
            "SDLC pipeline completed: run_id=%s decision=%s",
            result.get("run_id"),
            result.get("deploy_decision"),
        )
        return result

    except SDLCDisabledError:
        logger.warning("SDLC pipeline skipped: system disabled")
        return {"error": "SDLC system disabled", "run_id": None}
    except Exception as exc:
        logger.error("SDLC pipeline task failed: %s", exc, exc_info=True)
        return {"error": str(exc), "run_id": None}
    finally:
        db.close()


# =============================================================================
# SCHEDULED TASKS
# =============================================================================


# =============================================================================
# AUDIT TASKS
# =============================================================================


@celery_task(name="src.tasks.sdlc_tasks.sdlc_audit_task", bind=True, max_retries=0)
def sdlc_audit_task(
    self,
    triggered_by: str = "admin",
) -> dict[str, Any]:
    """
    Run a comprehensive codebase audit and persist the report.

    Returns:
        Dict with: report_id, status, findings_count, delta summary.
    """
    from src.database.connection import SessionLocal
    from src.services.audit_report_service import AuditReportService

    db = SessionLocal()
    try:
        service = AuditReportService(db)
        result = service.run_audit(triggered_by=triggered_by)
        logger.info(
            "Audit task completed: report_id=%s findings=%s",
            result.get("report_id"),
            result.get("findings_count"),
        )
        return result
    except Exception as exc:
        logger.error("Audit task failed: %s", exc, exc_info=True)
        return {"error": str(exc), "report_id": None}
    finally:
        db.close()


@celery_task(name="src.tasks.sdlc_tasks.sdlc_audit_fix_task", bind=True, max_retries=0)
def sdlc_audit_fix_task(
    self,
    report_id: str,
    instructions: str = "",
    dry_run: bool = True,
) -> dict[str, Any]:
    """
    Trigger the SDLC pipeline to fix findings from an audit report.

    Reads findings from the specified audit report, builds a natural-language
    task description, and routes it through the SDLCOrchestrator.

    Args:
        report_id:    ID of the audit report whose findings should be fixed.
        instructions: Optional custom instructions from the admin.
        dry_run:      Plan-only mode — no git commits or deploys.

    Returns:
        Dict with: run_id, deploy_decision, error (if any).
    """
    from src.core.blackboard import Blackboard
    from src.database.connection import SessionLocal
    from src.sdlc.exceptions import SDLCDisabledError
    from src.sdlc.orchestrator import SDLCOrchestrator
    from src.services.audit_report_service import AuditReportService

    db = SessionLocal()
    try:
        service = AuditReportService(db)
        report = service.get_report(report_id)
        if not report:
            return {"error": f"Audit report '{report_id}' not found", "run_id": None}

        findings = report.findings or []
        if not findings:
            return {"error": "No findings to fix", "run_id": None}

        # Build task description from findings
        severity_counts: dict[str, int] = {}
        for f in findings:
            sev = f.get("severity", "info")
            severity_counts[sev] = severity_counts.get(sev, 0) + 1

        summary_parts = [f"{count} {sev}" for sev, count in severity_counts.items()]
        summary = ", ".join(summary_parts)

        # Build detailed finding list (top 20 by severity)
        top_findings = findings[:20]
        finding_lines = []
        for f in top_findings:
            line = f"- [{f.get('severity', '?').upper()}] {f['file']}"
            if f.get("line"):
                line += f" L{f['line']}"
            line += f": {f['description']}"
            if f.get("suggestion"):
                line += f" → {f['suggestion']}"
            finding_lines.append(line)

        task = (
            f"Fix audit findings from report {report_id}. "
            f"Total: {len(findings)} findings ({summary}). "
            f"Top findings:\n" + "\n".join(finding_lines)
        )

        if instructions:
            task += f"\n\nAdmin instructions: {instructions}"

        # Mark report as fix-in-progress
        service.mark_fix_started(report_id, fix_task_run_id=self.request.id or "unknown")

        # Run the pipeline
        blackboard = Blackboard()
        orchestrator = SDLCOrchestrator.from_env(db=db, blackboard=blackboard)

        loop = asyncio.new_event_loop()
        try:
            result = loop.run_until_complete(
                orchestrator.run(
                    task=task,
                    trigger_source="audit",
                    trigger_payload={
                        "audit_report_id": report_id,
                        "findings_count": len(findings),
                        "instructions": instructions,
                    },
                    dry_run=dry_run,
                )
            )
        finally:
            loop.close()

        # Mark fix completed
        service.mark_fix_completed(report_id)

        logger.info(
            "Audit fix completed: run_id=%s report=%s decision=%s",
            result.get("run_id"),
            report_id,
            result.get("deploy_decision"),
        )
        return result

    except SDLCDisabledError:
        logger.warning("Audit fix skipped: SDLC system disabled")
        return {"error": "SDLC system disabled", "run_id": None}
    except Exception as exc:
        logger.error("Audit fix task failed: %s", exc, exc_info=True)
        return {"error": str(exc), "run_id": None}
    finally:
        db.close()


# =============================================================================
# SCHEDULED TASKS
# =============================================================================


@celery_task(name="src.tasks.sdlc_tasks.sdlc_daily_health_task", bind=True, max_retries=0)
def sdlc_daily_health_task(self) -> dict[str, Any]:
    """
    Daily automated health review (03:00 UTC).

    Runs MonitoringAgent to check Sentry, systemd logs, and /health.
    Escalates to full pipeline if anomalies detected.
    """
    from src.core.blackboard import Blackboard
    from src.database.connection import SessionLocal
    from src.sdlc.exceptions import SDLCDisabledError
    from src.sdlc.orchestrator import SDLCOrchestrator
    from src.sdlc.triggers.scheduled_handler import build_daily_health_trigger

    db = SessionLocal()
    try:
        trigger = build_daily_health_trigger()
        blackboard = Blackboard()
        orchestrator = SDLCOrchestrator.from_env(db=db, blackboard=blackboard)

        loop = asyncio.new_event_loop()
        try:
            result = loop.run_until_complete(
                orchestrator.run(
                    task=trigger["task"],
                    trigger_source="scheduled",
                    trigger_payload=trigger,
                    dry_run=False,
                )
            )
        finally:
            loop.close()
        logger.info("SDLC daily health review completed: %s", result.get("deploy_decision"))
        return result

    except SDLCDisabledError:
        logger.info("SDLC daily health review skipped: system disabled")
        return {"skipped": True, "reason": "SDLC disabled"}
    except Exception as exc:
        logger.error("SDLC daily health task failed: %s", exc, exc_info=True)
        return {"error": str(exc)}
    finally:
        db.close()


@celery_task(name="src.tasks.sdlc_tasks.sdlc_weekly_code_review", bind=True, max_retries=0)
def sdlc_weekly_code_review(self) -> dict[str, Any]:
    """
    Weekly automated code review (Sunday 04:00 UTC).

    ReviewAgent scans recent commits and creates GitHub issues.
    dry_run=True — no commits or deploys.
    """
    from src.core.blackboard import Blackboard
    from src.database.connection import SessionLocal
    from src.sdlc.exceptions import SDLCDisabledError
    from src.sdlc.orchestrator import SDLCOrchestrator
    from src.sdlc.triggers.scheduled_handler import build_weekly_code_review_trigger

    db = SessionLocal()
    try:
        trigger = build_weekly_code_review_trigger()
        blackboard = Blackboard()
        orchestrator = SDLCOrchestrator.from_env(db=db, blackboard=blackboard)

        loop = asyncio.new_event_loop()
        try:
            result = loop.run_until_complete(
                orchestrator.run(
                    task=trigger["task"],
                    trigger_source="scheduled",
                    trigger_payload=trigger,
                    dry_run=True,
                )
            )
        finally:
            loop.close()
        logger.info("SDLC weekly code review completed")
        return result

    except SDLCDisabledError:
        logger.info("SDLC weekly code review skipped: system disabled")
        return {"skipped": True, "reason": "SDLC disabled"}
    except Exception as exc:
        logger.error("SDLC weekly code review task failed: %s", exc, exc_info=True)
        return {"error": str(exc)}
    finally:
        db.close()


@celery_task(name="src.tasks.sdlc_tasks.sdlc_pattern_decay_task", bind=True, max_retries=0)
def sdlc_pattern_decay_task(self) -> dict[str, Any]:
    """
    Daily memory relevance decay and pattern promotion (05:00 UTC).

    Calls memory_store.run_relevance_decay() directly — no pipeline run.
    """
    import os

    from src.database.connection import SessionLocal
    from src.sdlc.memory.memory_store import run_relevance_decay

    if os.environ.get("SDLC_ENABLED", "false").lower() != "true":
        return {"skipped": True, "reason": "SDLC disabled"}

    db = SessionLocal()
    try:
        result = run_relevance_decay(db=db)
        logger.info(
            "SDLC pattern decay: decayed=%d soft_deleted=%d",
            result.get("decayed", 0),
            result.get("soft_deleted", 0),
        )
        return result
    except Exception as exc:
        logger.error("SDLC pattern decay task failed: %s", exc, exc_info=True)
        return {"error": str(exc)}
    finally:
        db.close()


@celery_task(name="src.tasks.sdlc_tasks.sdlc_agent_improve_task", bind=True, max_retries=0)
def sdlc_agent_improve_task(self) -> dict[str, Any]:
    """
    Weekly agent prompt improvement (Monday 02:00 UTC).

    Calls ReflectionEngine.run_agent_improvement() directly.
    Reads 30 days of sdlc_agent_runs, identifies underperformers,
    asks Opus to generate improved system prompts, and updates sdlc_agent_configs.
    """
    import os

    if os.environ.get("SDLC_ENABLED", "false").lower() != "true":
        return {"skipped": True, "reason": "SDLC disabled"}

    from src.database.connection import SessionLocal
    from src.sdlc.reflection import ReflectionEngine
    from src.sdlc.sdlc_ai_service import SDLCAIService

    db = SessionLocal()
    try:
        ai_service = SDLCAIService.from_env()
        engine = ReflectionEngine(ai_service=ai_service, db=db)
        loop = asyncio.new_event_loop()
        try:
            result = loop.run_until_complete(
                engine.run_agent_improvement(triggered_by_run_id="scheduled")
            )
        finally:
            loop.close()
        logger.info(
            "SDLC agent improvement: updated=%s skipped=%s",
            result.get("agents_updated"),
            result.get("skipped_reason"),
        )
        return result
    except Exception as exc:
        logger.error("SDLC agent improvement task failed: %s", exc, exc_info=True)
        return {"error": str(exc)}
    finally:
        db.close()
