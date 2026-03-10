"""
Report Generation API Routes

Endpoints for generating and downloading reports.
Credits are gated via require_credits('report_generation') (2 credits each).
If report generation fails after credits are deducted, a refund is issued
automatically within the same request cycle.
"""

import io
import logging
from datetime import datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db, require_credits
from src.api.rate_limit import limiter
from src.database.models import User
from src.services.report_service import (
    ReportConfig,
    ReportFormat,
    ReportService,
    ReportType,
    get_report_service,
)

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Reports"])

from src.api.schemas.misc_schemas import CreateReportRequest, ReportJobResponse

# =============================================================================
# HELPERS
# =============================================================================


def _parse_report_type(value: str) -> ReportType:
    """Parse report type string, raising 400 on invalid value."""
    try:
        return ReportType(value)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid report_type. Supported: {[t.value for t in ReportType]}",
        )


def _parse_report_format(value: str) -> ReportFormat:
    """Parse report format string, raising 400 on invalid value."""
    try:
        return ReportFormat(value)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid format. Supported: {[f.value for f in ReportFormat]}",
        )


def _parse_iso_date(value: str, field_name: str) -> datetime:
    """Parse ISO date string, raising 400 on invalid value."""
    try:
        return datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid {field_name} format. Use ISO 8601.",
        )


def _issue_refund(user_id: int, action_id: str, reason: str, db: Session) -> None:
    """Issue a credit refund for a failed report operation."""
    try:
        from src.services.billing_service import BillingService

        billing = BillingService(db)
        result = billing.refund_credits(user_id, action_id, reason)
        if result.success:
            logger.info(
                "Refunded %.1f credits to user %d for %s",
                result.credits_deducted,
                user_id,
                action_id,
            )
        else:
            logger.error("Failed to refund credits for user %d action %s", user_id, action_id)
    except Exception as exc:
        logger.error("Credit refund error for user %d: %s", user_id, exc)


# =============================================================================
# ENDPOINTS
# =============================================================================


@router.get("", summary="List user's report jobs")
@limiter.limit("30/minute")
def list_reports(
    request: Request,
    current_user: User = Depends(get_current_user),
    service: ReportService = Depends(get_report_service),
) -> dict[str, Any]:
    """Return all report jobs for the current user, newest first."""
    user_id = str(current_user.id)
    jobs = [j.to_dict() for j in service._jobs.values() if j.user_id == user_id]
    jobs.sort(key=lambda x: x["created_at"], reverse=True)
    return {"reports": jobs}


@router.get("/types", response_model=dict[str, Any])
@limiter.limit("30/minute")
def list_report_types(request: Request) -> dict[str, Any]:
    """List available report types and formats."""
    return {
        "report_types": [
            {
                "id": "portfolio_summary",
                "name": "Portfolio Summary",
                "description": "Overview of all portfolios with positions and performance",
                "credit_cost": 2,
            },
            {
                "id": "performance",
                "name": "Performance Report",
                "description": "Detailed performance analysis with returns and risk metrics",
                "credit_cost": 2,
            },
            {
                "id": "tax_report",
                "name": "Tax Report",
                "description": "Realized gains/losses and dividends for tax reporting",
                "credit_cost": 2,
            },
            {
                "id": "trading_activity",
                "name": "Trading Activity",
                "description": "Complete history of all trades and transactions",
                "credit_cost": 2,
            },
            {
                "id": "holdings",
                "name": "Holdings Report",
                "description": "Current holdings across all portfolios",
                "credit_cost": 2,
            },
            {
                "id": "risk",
                "name": "Risk Report",
                "description": "Portfolio risk analysis and exposure breakdown",
                "credit_cost": 2,
            },
        ],
        "formats": ["html", "json", "pdf", "excel"],
    }


@router.post("", response_model=ReportJobResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("20/minute")
def create_report(
    request: Request,
    body: CreateReportRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: ReportService = Depends(get_report_service),
    _credit_check: dict = Depends(require_credits("report_generation")),
) -> ReportJobResponse:
    """
    Create a new report generation job.

    **Cost: 2 credits**

    Credits are deducted upfront. If generation fails, they are refunded.
    """
    report_type = _parse_report_type(body.report_type)
    report_format = _parse_report_format(body.format)

    start_date = _parse_iso_date(body.start_date, "start_date") if body.start_date else None
    end_date = _parse_iso_date(body.end_date, "end_date") if body.end_date else None

    config = ReportConfig(
        report_type=report_type,
        format=report_format,
        start_date=start_date,
        end_date=end_date,
        portfolio_id=body.portfolio_id,
        include_charts=body.include_charts,
        include_details=body.include_details,
    )

    job = service.create_report_job(str(current_user.id), config)
    logger.info(
        "Report job %s created for user %d (type=%s)",
        job.job_id,
        current_user.id,
        report_type.value,
    )

    # Process the report immediately (synchronous — fast DB queries + formatting).
    # Without this, the job stays "pending" forever because no background worker
    # exists to process it, and the frontend only shows the download button once
    # status is "completed".
    content = service.process_job(job.job_id, db=db)
    if content is None:
        _issue_refund(current_user.id, "report_generation", "report_generation_failed", db)
        logger.warning("Report job %s failed immediately: %s", job.job_id, job.error)

    return ReportJobResponse(
        job_id=job.job_id,
        report_type=job.config.report_type.value,
        format=job.config.format.value,
        status=job.status,
        created_at=job.created_at.isoformat(),
        completed_at=job.completed_at.isoformat() if job.completed_at else None,
        file_size=job.file_size,
        error=job.error,
    )


@router.get("/{job_id}", response_model=ReportJobResponse)
@limiter.limit("30/minute")
def get_report_status(
    request: Request,
    job_id: str,
    current_user: User = Depends(get_current_user),
    service: ReportService = Depends(get_report_service),
) -> ReportJobResponse:
    """Get the status of a report generation job."""
    job = service.get_job(job_id)
    if not job or job.user_id != str(current_user.id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report job not found",
        )

    return ReportJobResponse(
        job_id=job.job_id,
        report_type=job.config.report_type.value,
        format=job.config.format.value,
        status=job.status,
        created_at=job.created_at.isoformat(),
        completed_at=job.completed_at.isoformat() if job.completed_at else None,
        file_size=job.file_size,
        error=job.error,
    )


@router.get("/{job_id}/download")
@limiter.limit("30/minute")
def download_report(
    request: Request,
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: ReportService = Depends(get_report_service),
) -> StreamingResponse:
    """
    Download a generated report.

    Processes the report if not already done.  If generation fails, credits
    charged at job creation are refunded automatically.
    """
    job = service.get_job(job_id)
    if not job or job.user_id != str(current_user.id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report job not found",
        )

    content = service.process_job(job_id, db=db)
    if content is None:
        _issue_refund(current_user.id, "report_generation", "report_generation_failed", db)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=job.error or "Report generation failed",
        )

    format_config: dict[ReportFormat, tuple[str, str]] = {
        ReportFormat.HTML: ("text/html", "html"),
        ReportFormat.JSON: ("application/json", "json"),
        ReportFormat.PDF: ("application/pdf", "pdf"),
        ReportFormat.EXCEL: (
            "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet",
            "xlsx",
        ),
    }

    media_type, ext = format_config.get(job.config.format, ("application/octet-stream", "bin"))
    filename = f"{job.config.report_type.value}_{job_id[:8]}.{ext}"

    return StreamingResponse(
        io.BytesIO(content),
        media_type=media_type,
        headers={
            "Content-Disposition": f"attachment; filename={filename}",
            "Content-Length": str(len(content)),
        },
    )


@router.get("/{job_id}/preview")
@limiter.limit("30/minute")
def preview_report(
    request: Request,
    job_id: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: ReportService = Depends(get_report_service),
) -> StreamingResponse:
    """
    Preview a report inline (HTML only).

    Returns the report content for direct browser viewing.
    """
    job = service.get_job(job_id)
    if not job or job.user_id != str(current_user.id):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Report job not found",
        )

    if job.config.format != ReportFormat.HTML:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Only HTML reports can be previewed. Use download for other formats.",
        )

    content = service.process_job(job_id, db=db)
    if content is None:
        _issue_refund(current_user.id, "report_generation", "report_preview_failed", db)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=job.error or "Report generation failed",
        )

    return StreamingResponse(io.BytesIO(content), media_type="text/html")


# =============================================================================
# QUICK REPORT ENDPOINTS
# =============================================================================


@router.get("/quick/portfolio-summary")
@limiter.limit("30/minute")
def quick_portfolio_summary(
    request: Request,
    portfolio_id: str | None = None,
    format: str = Query(default="html", description="Output format"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: ReportService = Depends(get_report_service),
    _credit_check: dict = Depends(require_credits("report_generation")),
) -> StreamingResponse:
    """
    Generate and download a portfolio summary report immediately.

    **Cost: 2 credits**
    """
    try:
        report_format = ReportFormat(format)
    except ValueError:
        report_format = ReportFormat.HTML

    config = ReportConfig(
        report_type=ReportType.PORTFOLIO_SUMMARY,
        format=report_format,
        portfolio_id=portfolio_id,
    )

    content = service.generate_report(str(current_user.id), config, db=db)
    media_type = "text/html" if report_format == ReportFormat.HTML else "application/json"
    return StreamingResponse(io.BytesIO(content), media_type=media_type)


@router.get("/quick/tax-report")
@limiter.limit("30/minute")
def quick_tax_report(
    request: Request,
    tax_year: int = Query(default=2025, description="Tax year"),
    format: str = Query(default="html", description="Output format"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    service: ReportService = Depends(get_report_service),
    _credit_check: dict = Depends(require_credits("report_generation")),
) -> StreamingResponse:
    """
    Generate and download a tax report immediately.

    **Cost: 2 credits**
    """
    try:
        report_format = ReportFormat(format)
    except ValueError:
        report_format = ReportFormat.HTML

    config = ReportConfig(
        report_type=ReportType.TAX_REPORT,
        format=report_format,
        end_date=datetime(tax_year, 12, 31),
    )

    content = service.generate_report(str(current_user.id), config, db=db)
    media_type = "text/html" if report_format == ReportFormat.HTML else "application/json"
    return StreamingResponse(io.BytesIO(content), media_type=media_type)
