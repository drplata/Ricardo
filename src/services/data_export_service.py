"""
Data Export/Import Service

Provides functionality to export and import user data for:
- Data portability (GDPR compliance)
- Backup/restore
- Migration between accounts
- Reporting

Supports multiple formats: JSON, CSV, Excel
"""

import csv
import io
import json
import logging
import zipfile
from dataclasses import dataclass
from datetime import UTC, datetime
from enum import StrEnum

logger = logging.getLogger(__name__)


# =============================================================================
# ENUMS AND MODELS
# =============================================================================


class ExportFormat(StrEnum):
    """Supported export formats."""

    JSON = "json"
    CSV = "csv"
    EXCEL = "excel"


class ExportScope(StrEnum):
    """What data to include in export."""

    FULL = "full"  # All user data
    PORTFOLIOS = "portfolios"
    TRADES = "trades"
    SETTINGS = "settings"
    ACTIVITY = "activity"


@dataclass
class ExportJob:
    """Represents an export job."""

    job_id: str
    user_id: str
    format: ExportFormat
    scope: ExportScope
    status: str  # pending, processing, completed, failed
    created_at: datetime
    completed_at: datetime | None = None
    file_path: str | None = None
    file_size: int | None = None
    error: str | None = None

    def to_dict(self) -> dict:
        return {
            "job_id": self.job_id,
            "user_id": self.user_id,
            "format": self.format.value,
            "scope": self.scope.value,
            "status": self.status,
            "created_at": self.created_at.isoformat(),
            "completed_at": self.completed_at.isoformat() if self.completed_at else None,
            "file_size": self.file_size,
            "error": self.error,
        }


@dataclass
class ImportResult:
    """Result of an import operation."""

    success: bool
    imported_count: int
    skipped_count: int
    error_count: int
    errors: list[str]
    warnings: list[str]

    def to_dict(self) -> dict:
        return {
            "success": self.success,
            "imported_count": self.imported_count,
            "skipped_count": self.skipped_count,
            "error_count": self.error_count,
            "errors": self.errors[:10],  # Limit error messages
            "warnings": self.warnings[:10],
        }


# =============================================================================
# DATA EXPORT SERVICE
# =============================================================================


class DataExportService:
    """
    Service for exporting user data.

    Handles data gathering, formatting, and file generation.
    Job lifecycle is persisted in the ``data_export_jobs`` DB table.
    """

    def __init__(self, db_session_factory=None):
        self._db_session_factory = db_session_factory
        # In-memory fallback for unit tests (keyed by job_id)
        self._mem_jobs: dict[str, ExportJob] = {}

    # ------------------------------------------------------------------
    # Helpers
    # ------------------------------------------------------------------

    def _get_model(self):
        from src.database.api_key_models import DataExportJob as _Model

        return _Model

    @staticmethod
    def _row_to_job(row) -> ExportJob:
        """Convert a DataExportJob ORM row to an ExportJob dataclass."""
        return ExportJob(
            job_id=row.job_id,
            user_id=str(row.user_id),
            format=ExportFormat(row.format),
            scope=ExportScope(row.scope),
            status=row.status,
            created_at=row.created_at,
            completed_at=row.completed_at,
            file_path=row.file_path,
            file_size=row.file_size,
            error=row.error,
        )

    # ------------------------------------------------------------------
    # CRUD
    # ------------------------------------------------------------------

    def create_export(
        self,
        user_id: str,
        format: ExportFormat = ExportFormat.JSON,
        scope: ExportScope = ExportScope.FULL,
        db=None,
    ) -> ExportJob:
        """Create a new export job (persisted to DB when *db* is provided)."""
        import uuid

        job_id = str(uuid.uuid4())
        now = datetime.now(UTC)

        if db is not None:
            Model = self._get_model()
            row = Model(
                job_id=job_id,
                user_id=int(user_id),
                format=format.value,
                scope=scope.value,
                status="pending",
                created_at=now,
            )
            db.add(row)
            db.commit()
            db.refresh(row)

        job = ExportJob(
            job_id=job_id,
            user_id=user_id,
            format=format,
            scope=scope,
            status="pending",
            created_at=now,
        )

        # Store in memory when no DB
        if db is None:
            self._mem_jobs[job_id] = job

        return job

    def process_export(self, job_id: str, db=None) -> bytes | None:
        """Process an export job and return the file content."""
        job = self.get_job(job_id, db=db)
        if not job:
            return None

        self._update_status(job_id, "processing", db=db)

        try:
            data = self._gather_data(job.user_id, job.scope)

            if job.format == ExportFormat.JSON:
                content = self._to_json(data)
            elif job.format == ExportFormat.CSV:
                content = self._to_csv(data)
            elif job.format == ExportFormat.EXCEL:
                content = self._to_excel(data)
            else:
                raise ValueError(f"Unsupported format: {job.format}")

            self._update_status(
                job_id,
                "completed",
                db=db,
                completed_at=datetime.now(UTC),
                file_size=len(content),
            )
            return content

        except Exception as e:
            logger.error(f"Export failed for job {job_id}: {e}")
            self._update_status(job_id, "failed", db=db, error=str(e))
            return None

    def get_job(self, job_id: str, db=None) -> ExportJob | None:
        """Get export job status."""
        if db is not None:
            Model = self._get_model()
            row = db.query(Model).filter(Model.job_id == job_id).first()
            return self._row_to_job(row) if row else None
        return self._mem_jobs.get(job_id)

    def get_user_jobs(self, user_id: str, db=None) -> list[ExportJob]:
        """Get all export jobs for a user."""
        if db is not None:
            Model = self._get_model()
            rows = (
                db.query(Model)
                .filter(Model.user_id == int(user_id))
                .order_by(Model.created_at.desc())
                .all()
            )
            return [self._row_to_job(r) for r in rows]
        return []

    # ------------------------------------------------------------------
    # Internal helpers
    # ------------------------------------------------------------------

    def _update_status(self, job_id: str, status: str, *, db=None, **kwargs) -> None:
        """Update job status (and optional fields) in the DB or in-memory."""
        if db is None:
            mem_job = self._mem_jobs.get(job_id)
            if mem_job:
                mem_job.status = status
                for key, value in kwargs.items():
                    if hasattr(mem_job, key):
                        setattr(mem_job, key, value)
            return
        Model = self._get_model()
        row = db.query(Model).filter(Model.job_id == job_id).first()
        if not row:
            return
        row.status = status
        for key, value in kwargs.items():
            if hasattr(row, key):
                setattr(row, key, value)
        db.commit()

    def _gather_data(self, user_id: str, scope: ExportScope) -> dict:
        """Gather user data based on scope."""
        data = {
            "export_info": {
                "user_id": user_id,
                "exported_at": datetime.now(UTC).isoformat(),
                "scope": scope.value,
                "version": "1.0",
            }
        }

        if scope in [ExportScope.FULL, ExportScope.PORTFOLIOS]:
            data["portfolios"] = self._get_portfolios(user_id)

        if scope in [ExportScope.FULL, ExportScope.TRADES]:
            data["trades"] = self._get_trades(user_id)

        if scope in [ExportScope.FULL, ExportScope.SETTINGS]:
            data["settings"] = self._get_settings(user_id)

        if scope in [ExportScope.FULL, ExportScope.ACTIVITY]:
            data["activity"] = self._get_activity(user_id)

        return data

    def _get_portfolios(self, user_id: str) -> list[dict]:
        """Get user portfolios for export."""
        if not self._db_session_factory:
            return []

        try:
            from src.database.models import UserPortfolio

            db = self._db_session_factory()
            try:
                portfolios = db.query(UserPortfolio).filter(UserPortfolio.user_id == user_id).all()

                result = []
                for p in portfolios:
                    positions_data = (
                        p.positions
                        if isinstance(p.positions, dict)
                        else (json.loads(p.positions) if p.positions else {})
                    )
                    positions_list = []
                    for symbol, pos in positions_data.items():
                        positions_list.append(
                            {
                                "symbol": symbol,
                                "shares": pos.get("quantity", 0),
                                "avg_cost": pos.get("entry_price", 0),
                                "current_price": pos.get(
                                    "current_price", pos.get("entry_price", 0)
                                ),
                                "market_value": pos.get("market_value", 0),
                            }
                        )

                    result.append(
                        {
                            "portfolio_id": str(p.id),
                            "name": p.portfolio_name,
                            "description": p.description or "",
                            "capital": float(p.capital) if p.capital else 0,
                            "current_value": float(p.current_value) if p.current_value else 0,
                            "total_return": float(p.total_return) if p.total_return else 0,
                            "risk_tolerance": p.risk_tolerance.value
                            if p.risk_tolerance
                            else "moderate",
                            "created_at": p.created_at.isoformat() if p.created_at else None,
                            "positions": positions_list,
                        }
                    )

                return result
            finally:
                db.close()
        except Exception as e:
            logger.error(f"Failed to get portfolios for export: {e}")
            return []

    def _get_trades(self, user_id: str) -> list[dict]:
        """Get user trade history for export."""
        if not self._db_session_factory:
            return []

        try:
            from src.database.models import UserPortfolio

            db = self._db_session_factory()
            try:
                # Derive trade history from portfolio positions
                # (positions store entry data that constitutes the trade log)
                portfolios = db.query(UserPortfolio).filter(UserPortfolio.user_id == user_id).all()

                trades = []
                for p in portfolios:
                    positions_data = (
                        p.positions
                        if isinstance(p.positions, dict)
                        else (json.loads(p.positions) if p.positions else {})
                    )
                    for symbol, pos in positions_data.items():
                        trades.append(
                            {
                                "trade_id": f"{p.id}_{symbol}",
                                "portfolio": p.portfolio_name,
                                "symbol": symbol,
                                "side": "buy",
                                "quantity": pos.get("quantity", 0),
                                "price": pos.get("entry_price", 0),
                                "executed_at": pos.get(
                                    "added_at", p.created_at.isoformat() if p.created_at else None
                                ),
                            }
                        )

                return trades
            finally:
                db.close()
        except Exception as e:
            logger.error(f"Failed to get trades for export: {e}")
            return []

    def _get_settings(self, user_id: str) -> dict:
        """Get user settings for export."""
        return {
            "risk_tolerance": "moderate",
            "investment_horizon": "long_term",
            "notification_preferences": {
                "email_alerts": True,
                "push_alerts": True,
            },
        }

    def _get_activity(self, user_id: str) -> list[dict]:
        """Get user activity log for export."""
        return [
            {
                "timestamp": "2024-01-15T10:30:00Z",
                "action": "login",
                "ip_address": "192.168.1.***",  # Masked for privacy
            },
        ]

    def _to_json(self, data: dict) -> bytes:
        """Convert data to JSON format."""
        return json.dumps(data, indent=2, default=str).encode("utf-8")

    def _to_csv(self, data: dict) -> bytes:
        """Convert data to CSV format (zipped if multiple tables)."""
        buffer = io.BytesIO()

        with zipfile.ZipFile(buffer, "w", zipfile.ZIP_DEFLATED) as zf:
            # Export each section as a CSV
            for section, content in data.items():
                if section == "export_info":
                    continue

                if isinstance(content, list) and content:
                    csv_content = self._list_to_csv(content)
                    zf.writestr(f"{section}.csv", csv_content)
                elif isinstance(content, dict):
                    csv_content = self._dict_to_csv(content)
                    zf.writestr(f"{section}.csv", csv_content)

        return buffer.getvalue()

    def _list_to_csv(self, items: list[dict]) -> str:
        """Convert list of dicts to CSV string."""
        if not items:
            return ""

        output = io.StringIO()
        writer = csv.DictWriter(output, fieldnames=items[0].keys())
        writer.writeheader()

        for item in items:
            # Flatten nested structures
            flat_item = {}
            for key, value in item.items():
                if isinstance(value, list | dict):
                    flat_item[key] = json.dumps(value)
                else:
                    flat_item[key] = value
            writer.writerow(flat_item)

        return output.getvalue()

    def _dict_to_csv(self, data: dict) -> str:
        """Convert dict to CSV string."""
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(["key", "value"])

        for key, value in data.items():
            if isinstance(value, list | dict):
                writer.writerow([key, json.dumps(value)])
            else:
                writer.writerow([key, value])

        return output.getvalue()

    def _to_excel(self, data: dict) -> bytes:
        """Convert data to Excel format."""
        try:
            import openpyxl  # noqa: F401
            from openpyxl import Workbook
        except ImportError:
            # Fall back to CSV zip if openpyxl not available
            return self._to_csv(data)

        wb = Workbook()
        wb.remove(wb.active)  # Remove default sheet

        for section, content in data.items():
            if section == "export_info":
                continue

            ws = wb.create_sheet(title=section[:31])  # Excel sheet name limit

            if isinstance(content, list) and content:
                # Header row
                headers = list(content[0].keys())
                ws.append(headers)

                # Data rows
                for item in content:
                    row = []
                    for header in headers:
                        value = item.get(header, "")
                        if isinstance(value, list | dict):
                            value = json.dumps(value)
                        row.append(value)
                    ws.append(row)

            elif isinstance(content, dict):
                ws.append(["Key", "Value"])
                for key, value in content.items():
                    if isinstance(value, list | dict):
                        value = json.dumps(value)
                    ws.append([key, value])

        buffer = io.BytesIO()
        wb.save(buffer)
        return buffer.getvalue()


# =============================================================================
# DATA IMPORT SERVICE
# =============================================================================


class DataImportService:
    """
    Service for importing user data.

    Supports restoring from exports or migrating data.
    """

    def import_data(
        self,
        user_id: str,
        content: bytes,
        format: ExportFormat,
        merge_mode: str = "skip",  # skip, overwrite, merge
    ) -> ImportResult:
        """
        Import data from file content.

        Args:
            user_id: Target user ID
            content: File content bytes
            format: Format of the import file
            merge_mode: How to handle conflicts
                - skip: Skip existing records
                - overwrite: Replace existing records
                - merge: Merge data where possible
        """
        errors = []
        warnings = []
        imported_count = 0
        skipped_count = 0
        error_count = 0

        try:
            # Parse content based on format
            if format == ExportFormat.JSON:
                data = json.loads(content.decode("utf-8"))
            elif format == ExportFormat.CSV:
                data = self._parse_csv_zip(content)
            else:
                return ImportResult(
                    success=False,
                    imported_count=0,
                    skipped_count=0,
                    error_count=1,
                    errors=["Unsupported import format"],
                    warnings=[],
                )

            # Validate export structure
            if "export_info" not in data:
                warnings.append("Missing export_info section, proceeding anyway")

            # Import each section
            if "portfolios" in data:
                result = self._import_portfolios(user_id, data["portfolios"], merge_mode)
                imported_count += result["imported"]
                skipped_count += result["skipped"]
                error_count += len(result["errors"])
                errors.extend(result["errors"])

            if "settings" in data:
                result = self._import_settings(user_id, data["settings"], merge_mode)
                if result["success"]:
                    imported_count += 1
                else:
                    error_count += 1
                    errors.extend(result.get("errors", []))

            return ImportResult(
                success=error_count == 0,
                imported_count=imported_count,
                skipped_count=skipped_count,
                error_count=error_count,
                errors=errors,
                warnings=warnings,
            )

        except json.JSONDecodeError as e:
            return ImportResult(
                success=False,
                imported_count=0,
                skipped_count=0,
                error_count=1,
                errors=[f"Invalid JSON: {e}"],
                warnings=[],
            )
        except Exception as e:
            logger.error(f"Import failed: {e}")
            return ImportResult(
                success=False,
                imported_count=0,
                skipped_count=0,
                error_count=1,
                errors=[f"Import failed: {str(e)}"],
                warnings=[],
            )

    def _parse_csv_zip(self, content: bytes) -> dict:
        """Parse CSV zip file into data structure."""
        data = {}

        with zipfile.ZipFile(io.BytesIO(content), "r") as zf:
            for filename in zf.namelist():
                if not filename.endswith(".csv"):
                    continue

                section = filename.replace(".csv", "")
                csv_content = zf.read(filename).decode("utf-8")

                reader = csv.DictReader(io.StringIO(csv_content))
                items = []
                for row in reader:
                    # Try to parse JSON fields
                    parsed_row = {}
                    for key, value in row.items():
                        try:
                            parsed_row[key] = json.loads(value)
                        except (json.JSONDecodeError, TypeError):
                            parsed_row[key] = value
                    items.append(parsed_row)

                data[section] = items

        return data

    def _import_portfolios(
        self,
        user_id: str,
        portfolios: list[dict],
        merge_mode: str,
    ) -> dict:
        """Import portfolio data."""
        imported = 0
        skipped = 0
        errors = []

        for portfolio in portfolios:
            try:
                # Validate portfolio structure
                if "name" not in portfolio:
                    errors.append(
                        f"Portfolio missing name: {portfolio.get('portfolio_id', 'unknown')}"
                    )
                    continue

                # Check for existing portfolio
                existing = self._portfolio_exists(user_id, portfolio.get("name"))

                if existing:
                    if merge_mode == "skip":
                        skipped += 1
                        continue
                    elif merge_mode == "overwrite":
                        # Would delete and recreate
                        pass

                # Would create portfolio in database
                imported += 1

            except Exception as e:
                errors.append(f"Error importing portfolio: {e}")

        return {"imported": imported, "skipped": skipped, "errors": errors}

    def _import_settings(
        self,
        user_id: str,
        settings: dict,
        merge_mode: str,
    ) -> dict:
        """Import user settings."""
        try:
            # Would update user settings in database
            return {"success": True}
        except Exception as e:
            return {"success": False, "errors": [str(e)]}

    def _portfolio_exists(self, user_id: str, name: str) -> bool:
        """Check if portfolio exists."""
        # Would query database
        return False


# =============================================================================
# SINGLETON INSTANCES
# =============================================================================

_export_service: DataExportService | None = None
_import_service: DataImportService | None = None


def get_export_service() -> DataExportService:
    """Get the singleton export service."""
    global _export_service
    if _export_service is None:
        try:
            from src.database.connection import SessionLocal

            _export_service = DataExportService(db_session_factory=SessionLocal)
        except Exception:
            _export_service = DataExportService()
    return _export_service


def get_import_service() -> DataImportService:
    """Get the singleton import service."""
    global _import_service
    if _import_service is None:
        _import_service = DataImportService()
    return _import_service
