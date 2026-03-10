"""
Data Export/Import API Routes

Endpoints for exporting and importing user data.
GDPR-compliant data portability.
"""

import io
from typing import Any

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    File,
    HTTPException,
    Request,
    UploadFile,
    status,
)
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db
from src.api.rate_limit import limiter
from src.database.models import User
from src.services.data_export_service import (
    DataExportService,
    DataImportService,
    ExportFormat,
    ExportScope,
    get_export_service,
    get_import_service,
)

router = APIRouter(tags=["Data Export/Import"])

from src.api.schemas.misc_schemas import (
    CreateExportRequest,
    ExportJobResponse,
    ImportResultResponse,
)

# =============================================================================
# EXPORT ENDPOINTS
# =============================================================================


@router.post("/export", response_model=ExportJobResponse, status_code=status.HTTP_201_CREATED)
@limiter.limit("3/minute")
def create_export(
    body: CreateExportRequest,
    request: Request,
    background_tasks: BackgroundTasks,
    current_user: User = Depends(get_current_user),
    service: DataExportService = Depends(get_export_service),
):
    """
    Create a new data export job.

    **Formats:**
    - `json`: Single JSON file with all data
    - `csv`: ZIP file with CSV files for each data type
    - `excel`: Excel workbook with sheets for each data type

    **Scopes:**
    - `full`: Export all user data
    - `portfolios`: Only portfolios and positions
    - `trades`: Only trade history
    - `settings`: Only user settings
    - `activity`: Only activity log
    """
    user_id = current_user.id

    # Validate format
    try:
        export_format = ExportFormat(body.format)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid format. Supported: {[f.value for f in ExportFormat]}",
        )

    # Validate scope
    try:
        export_scope = ExportScope(body.scope)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid scope. Supported: {[s.value for s in ExportScope]}",
        )

    # Create export job
    job = service.create_export(
        user_id=user_id,
        format=export_format,
        scope=export_scope,
    )

    return ExportJobResponse(
        job_id=job.job_id,
        status=job.status,
        format=job.format.value,
        scope=job.scope.value,
        created_at=job.created_at.isoformat(),
    )


@router.get("/export/{job_id}", response_model=ExportJobResponse)
def get_export_status(
    job_id: str,
    current_user: User = Depends(get_current_user),
    service: DataExportService = Depends(get_export_service),
):
    """Get the status of an export job."""
    user_id = current_user.id

    job = service.get_job(job_id)
    if not job or job.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Export job not found",
        )

    return ExportJobResponse(
        job_id=job.job_id,
        status=job.status,
        format=job.format.value,
        scope=job.scope.value,
        created_at=job.created_at.isoformat(),
        completed_at=job.completed_at.isoformat() if job.completed_at else None,
        file_size=job.file_size,
        error=job.error,
    )


@router.get("/export/{job_id}/download")
def download_export(
    job_id: str,
    current_user: User = Depends(get_current_user),
    service: DataExportService = Depends(get_export_service),
):
    """
    Download the exported data file.

    Processes the export synchronously and returns the file.
    """
    user_id = current_user.id

    job = service.get_job(job_id)
    if not job or job.user_id != user_id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Export job not found",
        )

    # Process export
    content = service.process_export(job_id)
    if content is None:
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=job.error or "Export failed",
        )

    # Determine content type and filename
    if job.format == ExportFormat.JSON:
        media_type = "application/json"
        filename = f"export_{job_id}.json"
    elif job.format == ExportFormat.CSV:
        media_type = "application/zip"
        filename = f"export_{job_id}.zip"
    elif job.format == ExportFormat.EXCEL:
        media_type = "application/vnd.openxmlformats-officedocument.spreadsheetml.sheet"
        filename = f"export_{job_id}.xlsx"
    else:
        media_type = "application/octet-stream"
        filename = f"export_{job_id}"

    return StreamingResponse(
        io.BytesIO(content),
        media_type=media_type,
        headers={"Content-Disposition": f"attachment; filename={filename}"},
    )


@router.get("/export", response_model=list[ExportJobResponse])
def list_exports(
    current_user: User = Depends(get_current_user),
    service: DataExportService = Depends(get_export_service),
):
    """List all export jobs for the current user."""
    user_id = current_user.id
    jobs = service.get_user_jobs(user_id)

    return [
        ExportJobResponse(
            job_id=job.job_id,
            status=job.status,
            format=job.format.value,
            scope=job.scope.value,
            created_at=job.created_at.isoformat(),
            completed_at=job.completed_at.isoformat() if job.completed_at else None,
            file_size=job.file_size,
            error=job.error,
        )
        for job in jobs
    ]


# =============================================================================
# IMPORT ENDPOINTS
# =============================================================================


@router.post("/import", response_model=ImportResultResponse)
@limiter.limit("3/minute")
async def import_data(
    request: Request,
    file: UploadFile = File(..., description="Data file to import"),
    merge_mode: str = "skip",
    current_user: User = Depends(get_current_user),
    service: DataImportService = Depends(get_import_service),
):
    """
    Import data from a previously exported file.

    **Merge Modes:**
    - `skip`: Skip records that already exist
    - `overwrite`: Replace existing records with imported data
    - `merge`: Attempt to merge data where possible

    **Supported Formats:**
    - JSON files (.json)
    - ZIP files with CSVs (.zip)
    """
    user_id = current_user.id

    # Validate merge mode
    if merge_mode not in ["skip", "overwrite", "merge"]:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Invalid merge_mode. Supported: skip, overwrite, merge",
        )

    # Determine format from filename
    filename = file.filename or ""
    if filename.endswith(".json"):
        format = ExportFormat.JSON
    elif filename.endswith(".zip"):
        format = ExportFormat.CSV
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Unsupported file format. Use .json or .zip",
        )

    # Read file content
    content = await file.read()

    # Limit file size (10MB)
    if len(content) > 10 * 1024 * 1024:
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail="File too large. Maximum size is 10MB",
        )

    # Validate content matches declared format (magic-byte check)
    if format == ExportFormat.JSON:
        stripped = content.lstrip()
        if not stripped or chr(stripped[0]) not in ("{", "["):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File content is not valid JSON",
            )
    elif format == ExportFormat.CSV:
        if not content.startswith(b"PK"):
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="File content is not a valid ZIP archive",
            )

    # Import data
    result = service.import_data(
        user_id=user_id,
        content=content,
        format=format,
        merge_mode=merge_mode,
    )

    return ImportResultResponse(
        success=result.success,
        imported_count=result.imported_count,
        skipped_count=result.skipped_count,
        error_count=result.error_count,
        errors=result.errors,
        warnings=result.warnings,
    )


# =============================================================================
# GDPR DATA PORTABILITY
# =============================================================================


@router.post(
    "/gdpr/request-data", status_code=status.HTTP_202_ACCEPTED, response_model=dict[str, Any]
)
@limiter.limit("2/hour")
def request_gdpr_data_export(
    request: Request,
    current_user: User = Depends(get_current_user),
    service: DataExportService = Depends(get_export_service),
):
    """
    Request a full data export under GDPR Article 20 (Data Portability).

    This creates a comprehensive export of all user data in a
    machine-readable format (JSON).

    The export will be available for download within 30 days as
    required by GDPR.
    """
    user_id = current_user.id

    # Create full export in JSON format
    job = service.create_export(
        user_id=user_id,
        format=ExportFormat.JSON,
        scope=ExportScope.FULL,
    )

    return {
        "message": "Data export request received",
        "job_id": job.job_id,
        "estimated_completion": "Data will be ready for download shortly",
        "download_url": f"/api/v1/data/export/{job.job_id}/download",
    }


@router.delete(
    "/gdpr/delete-account", status_code=status.HTTP_200_OK, response_model=dict[str, Any]
)
@limiter.limit("1/hour")
def request_account_deletion(
    request: Request,
    confirm: bool = False,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Permanently delete account under GDPR Article 17 (Right to Erasure).

    This will **immediately**:
    1. Cancel any active Stripe subscriptions
    2. Delete all community signals and follows
    3. Delete the user row (CASCADE removes 29 related tables)
    4. Record the deletion in the audit log

    **This action cannot be undone.**

    Set `confirm=true` to proceed.
    """
    if not confirm:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="You must set confirm=true to proceed with account deletion",
        )

    from src.services.gdpr_deletion_service import AccountDeletionService

    service = AccountDeletionService(db)
    summary = service.delete_account(current_user)

    return {
        "message": "Account and all associated data have been permanently deleted",
        "deleted_records": summary,
    }
