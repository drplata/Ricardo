"""Tests for src/services/data_export_service – enums, ExportJob, ImportResult, DataExportService."""

from __future__ import annotations

from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

from src.services.data_export_service import (
    DataExportService,
    DataImportService,
    ExportFormat,
    ExportJob,
    ExportScope,
    ImportResult,
    get_export_service,
    get_import_service,
)

# ── Enums ────────────────────────────────────────────────────


class TestExportFormat:
    def test_values(self):
        assert ExportFormat.JSON == "json"
        assert ExportFormat.CSV == "csv"
        assert ExportFormat.EXCEL == "excel"

    def test_count(self):
        assert len(ExportFormat) == 3


class TestExportScope:
    def test_values(self):
        assert ExportScope.FULL == "full"
        assert ExportScope.PORTFOLIOS == "portfolios"
        assert ExportScope.TRADES == "trades"
        assert ExportScope.SETTINGS == "settings"
        assert ExportScope.ACTIVITY == "activity"

    def test_count(self):
        assert len(ExportScope) == 5


# ── ExportJob ────────────────────────────────────────────────


class TestExportJob:
    def test_creation(self):
        job = ExportJob(
            job_id="j1",
            user_id="u1",
            format=ExportFormat.JSON,
            scope=ExportScope.FULL,
            status="pending",
            created_at=datetime.now(UTC),
        )
        assert job.job_id == "j1"
        assert job.status == "pending"
        assert job.completed_at is None
        assert job.file_path is None
        assert job.error is None

    def test_to_dict(self):
        now = datetime.now(UTC)
        job = ExportJob(
            job_id="j2",
            user_id="u2",
            format=ExportFormat.CSV,
            scope=ExportScope.PORTFOLIOS,
            status="completed",
            created_at=now,
            completed_at=now,
            file_size=1024,
        )
        d = job.to_dict()
        assert d["job_id"] == "j2"
        assert d["format"] == "csv"
        assert d["scope"] == "portfolios"
        assert d["status"] == "completed"
        assert d["file_size"] == 1024

    def test_to_dict_none_completed(self):
        job = ExportJob(
            job_id="j3",
            user_id="u3",
            format=ExportFormat.JSON,
            scope=ExportScope.FULL,
            status="pending",
            created_at=datetime.now(UTC),
        )
        d = job.to_dict()
        assert d["completed_at"] is None


# ── ImportResult ─────────────────────────────────────────────


class TestImportResult:
    def test_creation(self):
        r = ImportResult(
            success=True,
            imported_count=10,
            skipped_count=2,
            error_count=0,
            errors=[],
            warnings=["minor issue"],
        )
        assert r.success is True
        assert r.imported_count == 10

    def test_to_dict(self):
        r = ImportResult(
            success=False,
            imported_count=5,
            skipped_count=1,
            error_count=3,
            errors=["err1", "err2", "err3"],
            warnings=["w1"],
        )
        d = r.to_dict()
        assert d["success"] is False
        assert d["error_count"] == 3
        assert len(d["errors"]) == 3

    def test_to_dict_limits_errors(self):
        r = ImportResult(
            success=False,
            imported_count=0,
            skipped_count=0,
            error_count=20,
            errors=[f"e{i}" for i in range(20)],
            warnings=[f"w{i}" for i in range(20)],
        )
        d = r.to_dict()
        assert len(d["errors"]) == 10  # capped at 10
        assert len(d["warnings"]) == 10


# ── DataExportService ────────────────────────────────────────


class TestDataExportService:
    def test_init(self):
        svc = DataExportService()
        assert svc._db_session_factory is None

    def test_create_export_no_db(self):
        """create_export returns an ExportJob even without a DB session."""
        svc = DataExportService()
        job = svc.create_export("user_1")
        assert job.user_id == "user_1"
        assert job.format == ExportFormat.JSON
        assert job.scope == ExportScope.FULL
        assert job.status == "pending"

    def test_create_export_csv(self):
        svc = DataExportService()
        job = svc.create_export(
            "user_2",
            format=ExportFormat.CSV,
            scope=ExportScope.PORTFOLIOS,
        )
        assert job.format == ExportFormat.CSV
        assert job.scope == ExportScope.PORTFOLIOS

    def test_multiple_exports_unique_ids(self):
        svc = DataExportService()
        j1 = svc.create_export("u1")
        j2 = svc.create_export("u2")
        assert j1.job_id != j2.job_id

    def test_create_export_with_db(self):
        """create_export persists to DB when session is provided."""
        db = MagicMock()
        svc = DataExportService()

        with patch.object(svc, "_get_model") as mock_model:
            MockRow = MagicMock()
            mock_model.return_value = MockRow

            job = svc.create_export("42", db=db)

        db.add.assert_called_once()
        db.commit.assert_called_once()
        assert job.user_id == "42"

    def test_get_job_no_db(self):
        svc = DataExportService()
        assert svc.get_job("some-id") is None

    def test_get_user_jobs_no_db(self):
        svc = DataExportService()
        assert svc.get_user_jobs("42") == []

    def test_process_export_no_db(self):
        """process_export returns None when job can't be found without DB."""
        svc = DataExportService()
        assert svc.process_export("nonexistent") is None

    def test_row_to_job(self):
        """_row_to_job converts ORM row to ExportJob dataclass."""
        row = MagicMock()
        row.job_id = "j1"
        row.user_id = 42
        row.format = "json"
        row.scope = "full"
        row.status = "completed"
        row.created_at = datetime.now(UTC)
        row.completed_at = datetime.now(UTC)
        row.file_path = "/tmp/export.json"
        row.file_size = 2048
        row.error = None

        job = DataExportService._row_to_job(row)
        assert job.job_id == "j1"
        assert job.user_id == "42"
        assert job.format == ExportFormat.JSON
        assert job.scope == ExportScope.FULL
        assert job.file_size == 2048

    def test_to_json(self):
        svc = DataExportService()
        content = svc._to_json({"key": "value"})
        assert isinstance(content, bytes)
        assert b'"key"' in content

    def test_to_csv(self):
        svc = DataExportService()
        data = {
            "export_info": {},
            "items": [{"a": 1, "b": 2}],
        }
        content = svc._to_csv(data)
        assert isinstance(content, bytes)
        assert len(content) > 0  # ZIP file

    def test_list_to_csv_empty(self):
        svc = DataExportService()
        assert svc._list_to_csv([]) == ""


# ── DataImportService ────────────────────────────────────────


class TestDataImportService:
    def test_import_json(self):
        svc = DataImportService()
        data = b'{"export_info": {}, "settings": {"key": "value"}}'
        result = svc.import_data("u1", data, ExportFormat.JSON)
        assert result.success is True
        assert result.imported_count >= 1

    def test_import_invalid_json(self):
        svc = DataImportService()
        result = svc.import_data("u1", b"not json", ExportFormat.JSON)
        assert result.success is False
        assert result.error_count == 1

    def test_import_unsupported_format(self):
        svc = DataImportService()
        result = svc.import_data("u1", b"", ExportFormat.EXCEL)
        assert result.success is False


# ── Singletons ───────────────────────────────────────────────


class TestSingletons:
    def test_get_export_service(self):
        svc = get_export_service()
        assert isinstance(svc, DataExportService)

    def test_get_import_service(self):
        svc = get_import_service()
        assert isinstance(svc, DataImportService)
