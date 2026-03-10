"""
SDLC Agentic System — REST API Routes

All endpoints require admin role (JWT). Webhook endpoints are HMAC-verified instead.

Endpoints:
    POST   /api/v1/sdlc/run                    — start a pipeline run
    GET    /api/v1/sdlc/runs                   — paginated run history
    GET    /api/v1/sdlc/runs/{run_id}          — full run detail
    GET    /api/v1/sdlc/agents                 — agent performance metrics
    GET    /api/v1/sdlc/memories               — memory search
    GET    /api/v1/sdlc/patterns               — active pattern alerts
    POST   /api/v1/sdlc/agent-improve          — trigger weekly agent improvement
    POST   /api/v1/sdlc/webhooks/github        — GitHub webhook (HMAC only)
    POST   /api/v1/sdlc/webhooks/sentry        — Sentry webhook (HMAC only)
"""

import os
from typing import Any

from fastapi import APIRouter, BackgroundTasks, Depends, Header, HTTPException, Request, status
from sqlalchemy.orm import Session

from src.api.dependencies import get_db, require_admin
from src.database.models import User
from src.sdlc.exceptions import SDLCDisabledError, WebhookVerificationError
from src.utils.logger import get_logger

logger = get_logger(__name__)

router = APIRouter(tags=["SDLC Agentic System"])

from src.api.schemas.misc_schemas import (
    SDLCAgentImproveResponse as AgentImproveResponse,
)
from src.api.schemas.misc_schemas import (
    SDLCAuditFixRequest as AuditFixRequest,
)
from src.api.schemas.misc_schemas import (
    SDLCAuditFixResponse as AuditFixResponse,
)
from src.api.schemas.misc_schemas import (
    SDLCRunRequest as RunRequest,
)
from src.api.schemas.misc_schemas import (
    SDLCRunResponse as RunResponse,
)

# =============================================================================
# HELPERS
# =============================================================================


def _get_orchestrator(db: Session):
    """Lazily import and build the orchestrator to avoid circular import at module load."""
    from src.core.blackboard import Blackboard
    from src.sdlc.orchestrator import SDLCOrchestrator

    blackboard = Blackboard()
    return SDLCOrchestrator.from_env(db=db, blackboard=blackboard)


def _check_sdlc_enabled() -> None:
    if os.environ.get("SDLC_ENABLED", "false").lower() != "true":
        raise HTTPException(status_code=503, detail="SDLC system is not enabled")


# =============================================================================
# PIPELINE TRIGGER
# =============================================================================


@router.post("/run", response_model=RunResponse, status_code=status.HTTP_202_ACCEPTED)
async def trigger_run(
    body: RunRequest,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> RunResponse:
    """
    Trigger a full SDLC pipeline run.

    The pipeline runs asynchronously via a Celery task.
    Returns the run_id immediately — poll /runs/{run_id} for status.
    """
    _check_sdlc_enabled()

    from src.tasks.sdlc_tasks import sdlc_pipeline_task

    result = sdlc_pipeline_task.delay(
        task=body.task,
        trigger_source="cli",
        dry_run=body.dry_run,
        agent=body.agent,
    )

    logger.info("SDLC run queued: task_id=%s initiated_by=%s", result.id, current_user.email)

    return RunResponse(
        run_id=result.id,
        status="queued",
        message="Pipeline run queued successfully. Poll /sdlc/runs/{run_id} for status.",
    )


# =============================================================================
# RUN HISTORY
# =============================================================================


@router.get("/runs")
async def list_runs(
    limit: int = 20,
    offset: int = 0,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> dict[str, Any]:
    """Return paginated SDLC run history."""
    _check_sdlc_enabled()
    from sqlalchemy import text

    rows = db.execute(
        text(
            """
            SELECT run_id, trigger_source, task_description, deploy_decision,
                   total_tokens_used, total_cost_usd, error_message,
                   started_at, completed_at
            FROM sdlc_task_runs
            ORDER BY started_at DESC
            LIMIT :limit OFFSET :offset
            """
        ),
        {"limit": limit, "offset": offset},
    ).fetchall()

    total = db.execute(text("SELECT count(*) FROM sdlc_task_runs")).scalar() or 0

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "runs": [dict(r._mapping) for r in rows],
    }


@router.get("/runs/{run_id}")
async def get_run(
    run_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> dict[str, Any]:
    """Return full detail for a single SDLC run including per-agent logs."""
    _check_sdlc_enabled()
    from sqlalchemy import text

    run_row = db.execute(
        text("SELECT * FROM sdlc_task_runs WHERE run_id = :run_id"),
        {"run_id": run_id},
    ).fetchone()
    if not run_row:
        raise HTTPException(status_code=404, detail=f"Run '{run_id}' not found")

    agent_rows = db.execute(
        text(
            """
            SELECT agent_name, model_used, invocation_number, input_tokens, output_tokens,
                   cost_usd, self_assessment, tools_called, success, error_message,
                   started_at, completed_at
            FROM sdlc_agent_runs
            WHERE task_run_id = :task_run_id
            ORDER BY started_at
            """
        ),
        {"task_run_id": run_row.id},
    ).fetchall()

    return {
        "run": dict(run_row._mapping),
        "agent_runs": [dict(r._mapping) for r in agent_rows],
    }


# =============================================================================
# AGENT METRICS
# =============================================================================


@router.get("/agents")
async def list_agent_metrics(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> dict[str, Any]:
    """Return per-agent performance metrics and current config version."""
    _check_sdlc_enabled()
    from sqlalchemy import text

    metrics = db.execute(
        text(
            """
            SELECT
                agent_name,
                count(*) as total_runs,
                count(*) FILTER (WHERE success = true) as successful_runs,
                round(avg((self_assessment->>'quality_score')::float)::numeric, 2) as avg_quality,
                max(started_at) as last_invoked_at
            FROM sdlc_agent_runs
            WHERE started_at >= now() - interval '30 days'
              AND self_assessment IS NOT NULL
            GROUP BY agent_name
            ORDER BY avg_quality ASC
            """
        )
    ).fetchall()

    configs = db.execute(
        text("SELECT agent_name, version, updated_at FROM sdlc_agent_configs")
    ).fetchall()
    config_map = {
        r.agent_name: {"version": r.version, "updated_at": str(r.updated_at)} for r in configs
    }

    return {
        "metrics": [
            {
                **dict(r._mapping),
                "config": config_map.get(r.agent_name, {"version": 0, "updated_at": None}),
            }
            for r in metrics
        ]
    }


# =============================================================================
# MEMORY
# =============================================================================


@router.get("/memories")
async def search_memories(
    q: str = "",
    limit: int = 20,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> dict[str, Any]:
    """Full-text search over the SDLC memory store."""
    _check_sdlc_enabled()
    from src.sdlc.memory.memory_retriever import search_memories as _search

    memories = _search(db=db, query=q or "deployment code review security", limit=limit)
    return {"total": len(memories), "memories": memories}


# =============================================================================
# PATTERNS
# =============================================================================


@router.get("/patterns")
async def list_patterns(
    include_resolved: bool = False,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> dict[str, Any]:
    """Return active recurring pattern alerts."""
    _check_sdlc_enabled()
    from sqlalchemy import text

    rows = db.execute(
        text(
            """
            SELECT id, pattern_type, title, description, severity,
                   occurrence_count, tags, is_resolved, created_at
            FROM sdlc_patterns
            WHERE (:include_resolved OR is_resolved = false)
            ORDER BY severity, occurrence_count DESC
            """
        ),
        {"include_resolved": include_resolved},
    ).fetchall()
    return {"patterns": [dict(r._mapping) for r in rows]}


# =============================================================================
# AGENT IMPROVEMENT (MANUAL TRIGGER)
# =============================================================================


@router.post("/agent-improve", response_model=AgentImproveResponse)
async def trigger_agent_improvement(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> AgentImproveResponse:
    """Manually trigger the weekly agent improvement run (Opus analyses metrics and evolves prompts)."""
    _check_sdlc_enabled()
    from src.tasks.sdlc_tasks import sdlc_agent_improve_task

    result = sdlc_agent_improve_task.delay()
    logger.info("Agent improvement task queued: %s", result.id)
    return AgentImproveResponse(
        agents_updated=[],
        skipped_reason=f"Agent improvement queued as task {result.id}",
    )


# =============================================================================
# AUDIT SYSTEM
# =============================================================================


@router.post("/audit", status_code=status.HTTP_202_ACCEPTED)
async def trigger_audit(
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> dict[str, str]:
    """
    Trigger a comprehensive codebase audit.

    Runs asynchronously via Celery. Returns the report_id immediately —
    poll /audit/reports/{report_id} for status and results.
    """
    _check_sdlc_enabled()
    from src.tasks.sdlc_tasks import sdlc_audit_task

    result = sdlc_audit_task.delay(triggered_by=current_user.email)
    logger.info("Audit task queued: task_id=%s initiated_by=%s", result.id, current_user.email)
    return {"report_id": result.id, "status": "queued"}


@router.get("/audit/reports")
async def list_audit_reports(
    limit: int = 20,
    offset: int = 0,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> dict[str, Any]:
    """Return paginated audit report summaries."""
    _check_sdlc_enabled()
    from src.services.audit_report_service import AuditReportService

    service = AuditReportService(db)
    reports, total = service.list_reports(limit=limit, offset=offset)

    return {
        "total": total,
        "limit": limit,
        "offset": offset,
        "reports": [
            {
                "report_id": r.report_id,
                "status": r.status.value if r.status else "unknown",
                "findings_count": r.findings_count or 0,
                "triggered_by": r.triggered_by,
                "started_at": str(r.started_at) if r.started_at else None,
                "completed_at": str(r.completed_at) if r.completed_at else None,
            }
            for r in reports
        ],
    }


@router.get("/audit/reports/{report_id}")
async def get_audit_report(
    report_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> dict[str, Any]:
    """Return full audit report with findings, delta, and markdown."""
    _check_sdlc_enabled()
    from src.services.audit_report_service import AuditReportService

    service = AuditReportService(db)
    report = service.get_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail=f"Audit report '{report_id}' not found")

    return {
        "report_id": report.report_id,
        "status": report.status.value if report.status else "unknown",
        "findings_count": report.findings_count or 0,
        "triggered_by": report.triggered_by,
        "started_at": str(report.started_at) if report.started_at else None,
        "completed_at": str(report.completed_at) if report.completed_at else None,
        "findings": report.findings or [],
        "delta_vs_previous": report.delta_vs_previous,
        "previous_report_id": report.previous_report_id,
        "fix_task_run_id": report.fix_task_run_id,
        "fix_instructions": report.fix_instructions,
        "markdown_report": report.markdown_report,
        "error_message": report.error_message,
    }


@router.get("/audit/reports/{report_id}/delta")
async def get_audit_delta(
    report_id: str,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> dict[str, Any]:
    """Return only the delta comparison for a report."""
    _check_sdlc_enabled()
    from src.services.audit_report_service import AuditReportService

    service = AuditReportService(db)
    report = service.get_report(report_id)
    if not report:
        raise HTTPException(status_code=404, detail=f"Audit report '{report_id}' not found")

    return {
        "report_id": report.report_id,
        "delta_vs_previous": report.delta_vs_previous,
        "previous_report_id": report.previous_report_id,
    }


@router.post("/audit/fix", response_model=AuditFixResponse)
async def trigger_audit_fix(
    body: AuditFixRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(require_admin),
) -> AuditFixResponse:
    """
    Trigger SDLC agents to fix findings from an audit report.

    The pipeline runs asynchronously. Returns the Celery task_id.
    """
    _check_sdlc_enabled()
    from src.services.audit_report_service import AuditReportService

    service = AuditReportService(db)
    report = service.get_report(body.report_id)
    if not report:
        raise HTTPException(status_code=404, detail=f"Audit report '{body.report_id}' not found")

    if not report.findings:
        raise HTTPException(status_code=400, detail="Report has no findings to fix")

    from src.tasks.sdlc_tasks import sdlc_audit_fix_task

    result = sdlc_audit_fix_task.delay(
        report_id=body.report_id,
        instructions=body.instructions,
        dry_run=body.dry_run,
    )

    logger.info(
        "Audit fix task queued: task_id=%s report=%s initiated_by=%s",
        result.id,
        body.report_id,
        current_user.email,
    )

    return AuditFixResponse(
        task_id=result.id,
        status="queued",
        message=(
            f"Fix pipeline queued for report '{body.report_id}'. "
            f"{'Dry-run mode — no commits.' if body.dry_run else 'Live mode — will commit and deploy.'}"
        ),
    )


# =============================================================================
# WEBHOOKS
# =============================================================================


@router.post(
    "/webhooks/github",
    status_code=status.HTTP_200_OK,
    include_in_schema=True,
    dependencies=[],
)
async def github_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    x_hub_signature_256: str | None = Header(None, alias="X-Hub-Signature-256"),
    x_github_event: str | None = Header(None, alias="X-GitHub-Event"),
) -> dict[str, str]:
    """
    Receive GitHub push/PR/issue webhooks.
    Verified with HMAC-SHA256. No JWT required.
    """
    raw_body = await request.body()

    try:
        from src.sdlc.triggers.github_handler import build_task_from_github_payload

        trigger_ctx = build_task_from_github_payload(
            event_type=x_github_event or "",
            raw_body=raw_body,
            x_hub_signature_256=x_hub_signature_256 or "",
        )
    except WebhookVerificationError as exc:
        logger.warning("GitHub webhook verification failed: %s", exc)
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except SDLCDisabledError:
        return {"status": "ignored", "reason": "SDLC disabled"}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if trigger_ctx is None:
        return {"status": "ignored", "reason": "Event not handled"}

    from src.tasks.sdlc_tasks import sdlc_pipeline_task

    result = sdlc_pipeline_task.delay(
        task=trigger_ctx["task"],
        trigger_source="github",
        dry_run=False,
        trigger_payload=trigger_ctx,
    )
    logger.info("SDLC run queued from GitHub webhook: task_id=%s", result.id)
    return {"status": "queued", "task_id": result.id}


@router.post(
    "/webhooks/sentry",
    status_code=status.HTTP_200_OK,
    include_in_schema=True,
    dependencies=[],
)
async def sentry_webhook(
    request: Request,
    background_tasks: BackgroundTasks,
    sentry_hook_signature: str | None = Header(None, alias="sentry-hook-signature"),
) -> dict[str, str]:
    """
    Receive Sentry issue-alert webhooks.
    Verified with HMAC-SHA256. No JWT required.
    """
    raw_body = await request.body()

    try:
        from src.sdlc.triggers.sentry_handler import build_task_from_sentry_payload

        trigger_ctx = build_task_from_sentry_payload(
            raw_body=raw_body,
            sentry_hook_signature=sentry_hook_signature or "",
        )
    except WebhookVerificationError as exc:
        logger.warning("Sentry webhook verification failed: %s", exc)
        raise HTTPException(status_code=401, detail=str(exc)) from exc
    except SDLCDisabledError:
        return {"status": "ignored", "reason": "SDLC disabled"}
    except ValueError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc

    if trigger_ctx is None:
        return {"status": "ignored", "reason": "Event not handled"}

    from src.tasks.sdlc_tasks import sdlc_pipeline_task

    result = sdlc_pipeline_task.delay(
        task=trigger_ctx["task"],
        trigger_source="sentry",
        dry_run=False,
        trigger_payload=trigger_ctx,
    )
    logger.info("SDLC run queued from Sentry webhook: task_id=%s", result.id)
    return {"status": "queued", "task_id": result.id}
