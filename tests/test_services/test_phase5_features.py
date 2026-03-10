"""
Tests for Phase 5 Production Features.

Tests cover:
- Data Export/Import Service
- Caching Layer (Memory backend)
- Report Generation Service
"""

import json
from datetime import UTC, datetime
from unittest import mock

import pytest

# Caching
from src.core.cache import (
    CacheBackend,
    CacheConfig,
    CacheService,
    MemoryCacheBackend,
    cached,
    get_cache_service,
)

# Data Export/Import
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

# Report Generation
from src.services.report_service import (
    HTMLReportFormatter,
    ReportConfig,
    ReportDataGatherer,
    ReportFormat,
    ReportJob,
    ReportService,
    ReportType,
    get_report_service,
)

# =============================================================================
# Data Export Service Tests
# =============================================================================


class TestExportFormats:
    """Test export format enumeration."""

    def test_export_formats_exist(self):
        """Test all expected export formats exist."""
        assert ExportFormat.JSON == "json"
        assert ExportFormat.CSV == "csv"
        assert ExportFormat.EXCEL == "excel"

    def test_export_scopes_exist(self):
        """Test all expected export scopes exist."""
        assert ExportScope.FULL == "full"
        assert ExportScope.PORTFOLIOS == "portfolios"
        assert ExportScope.TRADES == "trades"
        assert ExportScope.SETTINGS == "settings"
        assert ExportScope.ACTIVITY == "activity"


class TestExportJob:
    """Test ExportJob dataclass."""

    def test_create_export_job(self):
        """Test creating an export job."""
        job = ExportJob(
            job_id="test-123",
            user_id="user-1",
            format=ExportFormat.JSON,
            scope=ExportScope.FULL,
            status="pending",
            created_at=datetime.now(UTC),
        )

        assert job.job_id == "test-123"
        assert job.user_id == "user-1"
        assert job.format == ExportFormat.JSON
        assert job.scope == ExportScope.FULL
        assert job.status == "pending"
        assert job.file_path is None
        assert job.error is None

    def test_export_job_to_dict(self):
        """Test converting export job to dictionary."""
        job = ExportJob(
            job_id="test-456",
            user_id="user-2",
            format=ExportFormat.CSV,
            scope=ExportScope.TRADES,
            status="completed",
            created_at=datetime.now(UTC),
            file_path="/tmp/export.csv",
        )

        result = job.to_dict()
        assert result["job_id"] == "test-456"
        assert result["format"] == "csv"
        assert result["scope"] == "trades"
        assert result["status"] == "completed"


class TestImportResult:
    """Test ImportResult dataclass."""

    def test_create_import_result(self):
        """Test creating an import result."""
        result = ImportResult(
            success=True,
            imported_count=10,
            skipped_count=2,
            error_count=0,
            errors=[],
            warnings=["Some field was ignored"],
        )

        assert result.success is True
        assert result.imported_count == 10
        assert result.skipped_count == 2
        assert result.error_count == 0

    def test_import_result_to_dict(self):
        """Test converting import result to dictionary."""
        result = ImportResult(
            success=True,
            imported_count=5,
            skipped_count=1,
            error_count=0,
            errors=[],
            warnings=[],
        )

        d = result.to_dict()
        assert d["success"] is True
        assert d["imported_count"] == 5


class TestDataExportService:
    """Test DataExportService functionality."""

    @pytest.fixture
    def export_service(self):
        """Create export service instance."""
        return DataExportService()

    def test_create_export(self, export_service):
        """Test creating an export job."""
        job = export_service.create_export(
            user_id="user-1",
            format=ExportFormat.JSON,
            scope=ExportScope.FULL,
        )

        assert job is not None
        assert job.user_id == "user-1"
        assert job.format == ExportFormat.JSON
        assert job.scope == ExportScope.FULL
        assert job.status == "pending"

    def test_get_job_no_db(self, export_service):
        """Test getting job returns None without a DB session."""
        result = export_service.get_job("nonexistent-id")
        assert result is None

    def test_get_user_jobs_no_db(self, export_service):
        """Test listing exports returns empty without a DB session."""
        assert export_service.get_user_jobs("user-1") == []

    def test_process_export_no_db(self, export_service):
        """Test processing returns None without a DB session (can't look up job)."""
        result = export_service.process_export("nonexistent-id")
        assert result is None

    def test_csv_format_produces_zip(self, export_service):
        """Test CSV formatter produces valid ZIP bytes."""
        data = export_service._gather_data("user-1", ExportScope.PORTFOLIOS)
        content = export_service._to_csv(data)
        assert content is not None
        assert len(content) > 0  # ZIP archive bytes

    def test_singleton_pattern(self):
        """Test that get_export_service returns singleton."""
        service1 = get_export_service()
        service2 = get_export_service()
        assert service1 is service2


class TestDataImportService:
    """Test DataImportService functionality."""

    @pytest.fixture
    def import_service(self):
        """Create import service instance."""
        return DataImportService()

    @pytest.fixture
    def sample_json_data(self):
        """Create sample JSON data for import."""
        return {
            "exported_at": datetime.now(UTC).isoformat(),
            "user_id": "user-1",
            "portfolios": [{"name": "Test Portfolio", "currency": "USD", "description": "Test"}],
            "settings": {"theme": "dark", "notifications": True},
        }

    def test_import_json_data(self, import_service, sample_json_data):
        """Test importing JSON data."""
        # Add export_info to sample data
        sample_json_data["export_info"] = {"version": "1.0"}
        content = json.dumps(sample_json_data).encode("utf-8")
        result = import_service.import_data(
            user_id="user-1",
            content=content,
            format=ExportFormat.JSON,
        )

        assert result is not None
        assert isinstance(result, ImportResult)
        assert result.imported_count >= 0

    def test_import_merge_mode(self, import_service, sample_json_data):
        """Test merge mode import."""
        # Add export_info to sample data
        sample_json_data["export_info"] = {"version": "1.0"}
        content = json.dumps(sample_json_data).encode("utf-8")
        result = import_service.import_data(
            user_id="user-1",
            content=content,
            format=ExportFormat.JSON,
            merge_mode="merge",
        )

        assert result is not None
        assert isinstance(result, ImportResult)

    def test_singleton_pattern(self):
        """Test that get_import_service returns singleton."""
        service1 = get_import_service()
        service2 = get_import_service()
        assert service1 is service2


# =============================================================================
# Caching Layer Tests
# =============================================================================


class TestCacheBackend:
    """Test cache backend enumeration."""

    def test_cache_backends_exist(self):
        """Test all expected cache backends exist."""
        assert CacheBackend.REDIS == "redis"
        assert CacheBackend.MEMORY == "memory"


class TestCacheConfig:
    """Test CacheConfig dataclass."""

    def test_default_config(self):
        """Test default cache configuration."""
        config = CacheConfig()
        assert config.backend == CacheBackend.MEMORY
        assert config.default_ttl == 300
        assert config.max_memory_items == 10000


class TestMemoryCacheBackend:
    """Test in-memory cache backend."""

    @pytest.fixture
    def cache(self):
        """Create memory cache instance."""
        return MemoryCacheBackend(max_items=100)

    def test_set_and_get(self, cache):
        """Test basic set and get operations."""
        cache.set("key1", "value1")
        result = cache.get("key1")
        assert result == "value1"

    def test_get_nonexistent_key(self, cache):
        """Test getting a key that doesn't exist."""
        result = cache.get("nonexistent")
        assert result is None

    def test_delete(self, cache):
        """Test deleting a key."""
        cache.set("key1", "value1")
        deleted = cache.delete("key1")
        assert deleted is True
        result = cache.get("key1")
        assert result is None

    def test_delete_nonexistent(self, cache):
        """Test deleting a key that doesn't exist."""
        deleted = cache.delete("nonexistent")
        assert deleted is False

    def test_exists(self, cache):
        """Test checking if key exists."""
        cache.set("key1", "value1")
        assert cache.exists("key1") is True
        assert cache.exists("nonexistent") is False

    def test_clear(self, cache):
        """Test clearing the cache."""
        cache.set("key1", "value1")
        cache.set("key2", "value2")
        cache.clear()
        assert cache.get("key1") is None
        assert cache.get("key2") is None

    def test_complex_values(self, cache):
        """Test caching complex values."""
        data = {
            "list": [1, 2, 3],
            "nested": {"a": 1, "b": 2},
            "number": 42.5,
        }
        cache.set("complex", data)
        result = cache.get("complex")
        assert result == data

    def test_stats(self, cache):
        """Test cache statistics."""
        cache.set("key1", "value1")
        cache.get("key1")  # Hit
        cache.get("key1")  # Hit
        cache.get("nonexistent")  # Miss

        stats = cache.get_stats()
        assert stats["hits"] >= 2
        assert stats["misses"] >= 1
        assert stats["items"] >= 1  # items, not size


class TestCacheService:
    """Test CacheService wrapper."""

    @pytest.fixture
    def cache_service(self):
        """Create cache service with memory backend."""
        return CacheService()

    def test_basic_operations(self, cache_service):
        """Test basic cache operations."""
        cache_service.set("key1", "value1")
        result = cache_service.get("key1")
        assert result == "value1"

    def test_delete(self, cache_service):
        """Test deleting keys."""
        cache_service.set("key1", "value1")
        cache_service.delete("key1")
        result = cache_service.get("key1")
        assert result is None

    def test_singleton_pattern(self):
        """Test that get_cache_service returns singleton."""
        service1 = get_cache_service()
        service2 = get_cache_service()
        assert service1 is service2


class TestCachedDecorator:
    """Test @cached decorator."""

    def test_cached_function(self):
        """Test caching function results."""
        call_count = 0

        @cached(ttl=60, namespace="test")
        def expensive_operation(x: int) -> int:
            nonlocal call_count
            call_count += 1
            return x * 2

        # First call
        result1 = expensive_operation(5)
        assert result1 == 10

        # Second call with same args should use cache
        result2 = expensive_operation(5)
        assert result2 == 10

    def test_cached_with_different_args(self):
        """Test cache with different arguments."""

        @cached(ttl=60, namespace="test2")
        def compute(a: int, b: int) -> int:
            return a + b

        result1 = compute(1, 2)
        assert result1 == 3

        result2 = compute(3, 4)
        assert result2 == 7


# =============================================================================
# Report Generation Tests
# =============================================================================


class TestReportEnums:
    """Test report-related enumerations."""

    def test_report_types_exist(self):
        """Test all expected report types exist."""
        assert ReportType.PORTFOLIO_SUMMARY == "portfolio_summary"
        assert ReportType.PERFORMANCE == "performance"
        assert ReportType.TAX_REPORT == "tax_report"
        assert ReportType.TRADING_ACTIVITY == "trading_activity"
        assert ReportType.HOLDINGS == "holdings"
        assert ReportType.ANALYSIS == "analysis"
        assert ReportType.RISK == "risk"

    def test_report_formats_exist(self):
        """Test all expected report formats exist."""
        assert ReportFormat.PDF == "pdf"
        assert ReportFormat.HTML == "html"
        assert ReportFormat.EXCEL == "excel"
        assert ReportFormat.JSON == "json"


class TestReportConfig:
    """Test ReportConfig dataclass."""

    def test_create_report_config(self):
        """Test creating a report configuration."""
        config = ReportConfig(
            report_type=ReportType.PORTFOLIO_SUMMARY,
            format=ReportFormat.HTML,
        )

        assert config.report_type == ReportType.PORTFOLIO_SUMMARY
        assert config.format == ReportFormat.HTML
        assert config.include_charts is True
        assert config.include_details is True

    def test_config_with_dates(self):
        """Test config with custom date range."""
        start = datetime(2024, 1, 1)
        end = datetime(2024, 12, 31)

        config = ReportConfig(
            report_type=ReportType.PERFORMANCE,
            format=ReportFormat.PDF,
            start_date=start,
            end_date=end,
        )

        assert config.start_date == start
        assert config.end_date == end


class TestReportJob:
    """Test ReportJob dataclass."""

    def test_create_report_job(self):
        """Test creating a report job."""
        config = ReportConfig(
            report_type=ReportType.PORTFOLIO_SUMMARY,
            format=ReportFormat.HTML,
        )
        job = ReportJob(
            job_id="rpt-123",
            user_id="user-1",
            config=config,
        )

        assert job.job_id == "rpt-123"
        assert job.user_id == "user-1"
        assert job.config.report_type == ReportType.PORTFOLIO_SUMMARY
        assert job.status == "pending"
        assert job.file_path is None
        assert job.error is None

    def test_report_job_to_dict(self):
        """Test converting report job to dictionary."""
        config = ReportConfig(
            report_type=ReportType.TAX_REPORT,
            format=ReportFormat.JSON,
        )
        job = ReportJob(
            job_id="rpt-456",
            user_id="user-2",
            config=config,
            status="completed",
            file_path="/tmp/report.json",
        )

        result = job.to_dict()
        assert result["job_id"] == "rpt-456"
        assert result["report_type"] == "tax_report"
        assert result["format"] == "json"
        assert result["status"] == "completed"


class TestReportDataGatherer:
    """Test ReportDataGatherer functionality."""

    @pytest.fixture
    def gatherer(self):
        """Create data gatherer instance."""
        return ReportDataGatherer()

    @pytest.fixture
    def mock_db(self):
        """Mock database session returning empty results for all queries."""
        db = mock.MagicMock()
        # Make the query chain return itself so arbitrary .filter().filter().order_by() etc. works,
        # and terminal operations (.all(), .one_or_none()) return safe empty values.
        mock_q = db.query.return_value
        mock_q.filter.return_value = mock_q
        mock_q.order_by.return_value = mock_q
        mock_q.limit.return_value = mock_q
        mock_q.all.return_value = []
        mock_q.one_or_none.return_value = None
        return db

    def test_gather_portfolio_summary(self, gatherer, mock_db):
        """Test gathering portfolio summary data."""
        data = gatherer.get_portfolio_summary(user_id="1", db=mock_db)

        assert data is not None
        assert "portfolios" in data
        assert "generated_at" in data

    def test_gather_performance(self, gatherer, mock_db):
        """Test gathering performance data."""
        config = ReportConfig(
            report_type=ReportType.PERFORMANCE,
            format=ReportFormat.HTML,
        )
        data = gatherer.get_performance_data(
            user_id="1", db=mock_db, start_date=config.start_date, end_date=config.end_date
        )

        assert data is not None

    def test_gather_tax_data(self, gatherer, mock_db):
        """Test gathering tax report data."""
        data = gatherer.get_tax_data(user_id="1", db=mock_db, tax_year=2024)

        assert data is not None
        assert "tax_year" in data


class TestHTMLReportFormatter:
    """Test HTML report formatting."""

    @pytest.fixture
    def formatter(self):
        """Create HTML formatter instance."""
        return HTMLReportFormatter()

    def test_format_portfolio_summary(self, formatter):
        """Test formatting portfolio summary as HTML."""
        config = ReportConfig(
            report_type=ReportType.PORTFOLIO_SUMMARY,
            format=ReportFormat.HTML,
        )
        data = {
            "portfolios": [
                {
                    "name": "Main",
                    "total_value": 100000,
                    "currency": "USD",
                    "total_gain": 5000,
                    "total_gain_pct": 5.0,
                    "positions": [
                        {
                            "symbol": "AAPL",
                            "shares": 10,
                            "avg_cost": 150.0,
                            "current_price": 175.0,
                            "market_value": 1750.0,
                            "cost_basis": 1500.0,
                            "gain": 250.0,
                            "gain_pct": 16.67,
                            "weight": 1.75,
                        }
                    ],
                }
            ],
            "generated_at": datetime.now().isoformat(),
        }

        html_bytes = formatter.format(data, config)
        html = html_bytes.decode("utf-8")

        assert html is not None
        assert "<html" in html.lower()

    def test_format_tax_report(self, formatter):
        """Test formatting tax report as HTML."""
        config = ReportConfig(
            report_type=ReportType.TAX_REPORT,
            format=ReportFormat.HTML,
        )
        data = {
            "tax_year": 2024,
            "gains": {"short_term": 1000, "long_term": 5000, "total": 6000},
            "losses": {"short_term": 200, "long_term": 100, "total": 300},
            "transactions": [],
        }

        html_bytes = formatter.format(data, config)
        html = html_bytes.decode("utf-8")

        assert html is not None
        assert "<html" in html.lower()


class TestReportService:
    """Test ReportService functionality."""

    @pytest.fixture
    def report_service(self):
        """Create report service instance."""
        service = ReportService()
        service._jobs = {}  # Reset jobs
        return service

    def test_create_report_job(self, report_service):
        """Test creating a report job."""
        config = ReportConfig(
            report_type=ReportType.PORTFOLIO_SUMMARY,
            format=ReportFormat.HTML,
        )
        job = report_service.create_report_job(
            user_id="user-1",
            config=config,
        )

        assert job is not None
        assert job.user_id == "user-1"
        assert job.config.report_type == ReportType.PORTFOLIO_SUMMARY
        assert job.config.format == ReportFormat.HTML
        assert job.status == "pending"

    def test_get_job(self, report_service):
        """Test getting report job status."""
        config = ReportConfig(
            report_type=ReportType.PERFORMANCE,
            format=ReportFormat.JSON,
        )
        job = report_service.create_report_job(
            user_id="user-1",
            config=config,
        )

        retrieved = report_service.get_job(job.job_id)
        assert retrieved is not None
        assert retrieved.job_id == job.job_id

    def test_get_nonexistent_job(self, report_service):
        """Test getting a job that doesn't exist."""
        result = report_service.get_job("nonexistent-id")
        assert result is None

    def test_process_html_report(self, report_service):
        """Test processing HTML report."""
        config = ReportConfig(
            report_type=ReportType.PORTFOLIO_SUMMARY,
            format=ReportFormat.HTML,
        )
        job = report_service.create_report_job(
            user_id="user-1",
            config=config,
        )

        stub_data = {"portfolios": [], "generated_at": datetime.now(UTC).isoformat()}
        with mock.patch.object(report_service, "_gather_data", return_value=stub_data):
            result = report_service.process_job(job.job_id)

        updated = report_service.get_job(job.job_id)
        assert updated.status == "completed"
        assert result is not None

    def test_singleton_pattern(self):
        """Test that get_report_service returns singleton."""
        service1 = get_report_service()
        service2 = get_report_service()
        assert service1 is service2


# =============================================================================
# Integration Tests
# =============================================================================


class TestPhase5Integration:
    """Integration tests for Phase 5 features."""

    def test_cache_operations(self):
        """Test basic caching operations."""
        cache = get_cache_service()
        cache.set("test:integration", {"value": 100000})

        result = cache.get("test:integration")
        assert result is not None
        assert result["value"] == 100000

        # Cleanup
        cache.delete("test:integration")

    def test_export_workflow(self):
        """Test export workflow."""
        export_service = get_export_service()

        # Create export
        job = export_service.create_export(
            user_id="integration-user",
            format=ExportFormat.JSON,
            scope=ExportScope.FULL,
        )
        assert job is not None

        # Process export
        content = export_service.process_export(job.job_id)
        assert content is not None

        # Verify JSON - exported_at is in export_info
        data = json.loads(content.decode("utf-8"))
        assert "export_info" in data
        assert "exported_at" in data["export_info"]

    def test_report_generation_workflow(self):
        """Test full report generation workflow."""
        report_service = get_report_service()

        # Create report job
        config = ReportConfig(
            report_type=ReportType.PORTFOLIO_SUMMARY,
            format=ReportFormat.HTML,
        )
        job = report_service.create_report_job(
            user_id="integration-user",
            config=config,
        )
        assert job.status == "pending"

        # Process report (mock DB-dependent data gathering)
        stub_data = {"portfolios": [], "generated_at": datetime.now(UTC).isoformat()}
        with mock.patch.object(report_service, "_gather_data", return_value=stub_data):
            result = report_service.process_job(job.job_id)

        # Check completion
        completed = report_service.get_job(job.job_id)
        assert completed.status == "completed"
        assert result is not None


# =============================================================================
# API Route Tests
# =============================================================================


class TestAPIRouteImports:
    """Test that API routes can be imported."""

    def test_data_export_routes_import(self):
        """Test data export routes import."""
        from src.api.routes.data_export import router

        assert router is not None

    def test_reports_routes_import(self):
        """Test reports routes import."""
        from src.api.routes.reports import router

        assert router is not None

    def test_main_app_import(self):
        """Test main app imports all routers."""
        from src.api.main import app

        assert app is not None

        # Check route count increased
        route_count = len(app.routes)
        assert route_count > 100  # We had 159 routes
