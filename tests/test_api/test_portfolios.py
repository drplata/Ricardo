"""
Portfolio API Tests

Tests for portfolio CRUD, performance, and export endpoints.
"""

import json
from datetime import UTC, datetime
from decimal import Decimal
from unittest.mock import MagicMock, Mock, patch

import pytest
from fastapi.testclient import TestClient

from src.api.main import app


@pytest.fixture
def client():
    """Create a test client."""
    return TestClient(app)


@pytest.fixture
def mock_user():
    """Create a mock authenticated user."""
    user = Mock()
    user.id = "user-123"
    user.username = "testuser"
    user.email = "test@example.com"
    user.role = "user"
    user.is_active = True
    user.email_verified = True
    user.jurisdiction = "US"
    user.risk_tolerance = Mock(value="moderate")
    user.created_at = datetime.now(UTC)
    user.totp_secret = None
    return user


@pytest.fixture(autouse=True)
def _fallback_to_json_blob():
    """Ensure routes fall back to JSON blob positions (pre-migration compat).

    PositionService.list_positions() returns [] so the dual-read pattern in
    portfolios.py falls through to the legacy JSON blob path.
    """
    with patch(
        "src.api.routes.portfolios.PositionService.list_positions",
        return_value=[],
    ):
        yield


@pytest.fixture
def mock_portfolio():
    """Create a mock portfolio with positions."""
    portfolio = Mock()
    portfolio.id = "port-001"
    portfolio.user_id = "user-123"
    portfolio.portfolio_name = "Growth Portfolio"
    portfolio.description = "Long-term growth"
    portfolio.capital = Decimal("10000.00")
    portfolio.current_value = Decimal("11500.00")
    portfolio.total_return = Decimal("1500.00")
    portfolio.risk_tolerance = Mock(value="moderate")
    portfolio.is_active = True
    portfolio.positions = {
        "AAPL": {
            "quantity": 10,
            "entry_price": 150.0,
            "current_price": 175.0,
            "market_value": 1750.0,
            "unrealized_pnl": 250.0,
            "unrealized_pnl_percent": 16.67,
            "weight": 15.22,
            "notes": "",
            "added_at": "2024-06-01T00:00:00Z",
        },
        "GOOGL": {
            "quantity": 5,
            "entry_price": 140.0,
            "current_price": 160.0,
            "market_value": 800.0,
            "unrealized_pnl": 100.0,
            "unrealized_pnl_percent": 14.29,
            "weight": 6.96,
            "notes": "",
            "added_at": "2024-06-15T00:00:00Z",
        },
    }
    portfolio.created_at = datetime(2024, 1, 1, tzinfo=UTC)
    portfolio.updated_at = datetime(2024, 6, 1, tzinfo=UTC)
    return portfolio


class TestListPortfolios:
    """Test GET /api/v1/portfolios."""

    def test_list_portfolios_unauthenticated(self, client):
        """Unauthenticated request returns 401."""
        response = client.get("/api/v1/portfolios")
        assert response.status_code == 401


class TestGetPortfolio:
    """Test GET /api/v1/portfolios/{id}."""

    def test_get_portfolio_unauthenticated(self, client):
        """Unauthenticated request returns 401."""
        response = client.get("/api/v1/portfolios/port-001")
        assert response.status_code == 401


class TestPortfolioPerformance:
    """Test GET /api/v1/portfolios/{id}/performance."""

    def test_performance_unauthenticated(self, client):
        """Unauthenticated request returns 401."""
        response = client.get("/api/v1/portfolios/port-001/performance")
        assert response.status_code == 401

    @patch("src.api.routes.portfolios.get_db")
    @patch("src.api.routes.portfolios.get_current_user")
    def test_performance_not_found(self, mock_get_user, mock_get_db, client, mock_user):
        """Non-existent portfolio returns 404."""
        mock_get_user.return_value = mock_user
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_get_db.return_value = mock_db

        # Use dependency override instead
        from src.api.dependencies import get_current_user, get_db

        app.dependency_overrides[get_current_user] = lambda: mock_user
        app.dependency_overrides[get_db] = lambda: mock_db

        try:
            response = client.get("/api/v1/portfolios/nonexistent/performance")
            assert response.status_code == 404
        finally:
            app.dependency_overrides.clear()

    @patch("src.api.routes.portfolios.get_db")
    @patch("src.api.routes.portfolios.get_current_user")
    def test_performance_success(
        self, mock_get_user, mock_get_db, client, mock_user, mock_portfolio
    ):
        """Successful performance response."""
        from src.api.dependencies import get_current_user, get_db

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_portfolio

        app.dependency_overrides[get_current_user] = lambda: mock_user
        app.dependency_overrides[get_db] = lambda: mock_db

        try:
            response = client.get("/api/v1/portfolios/port-001/performance?period=1M")
            assert response.status_code == 200
            data = response.json()

            assert data["portfolio_id"] == "port-001"
            assert data["period"] == "1M"
            assert data["capital"] == 10000.0
            assert data["current_value"] == 11500.0
            assert data["total_return"] == 1500.0
            assert data["total_return_percent"] == 15.0
            assert len(data["positions"]) == 2

            # Verify position data
            symbols = {p["symbol"] for p in data["positions"]}
            assert symbols == {"AAPL", "GOOGL"}

            aapl = next(p for p in data["positions"] if p["symbol"] == "AAPL")
            assert aapl["entry_price"] == 150.0
            assert aapl["current_price"] == 175.0
            assert aapl["quantity"] == 10
            assert aapl["market_value"] == 1750.0
        finally:
            app.dependency_overrides.clear()


class TestPortfolioExport:
    """Test GET /api/v1/portfolios/{id}/export."""

    def test_export_unauthenticated(self, client):
        """Unauthenticated request returns 401."""
        response = client.get("/api/v1/portfolios/port-001/export?format=csv")
        assert response.status_code == 401

    @patch("src.api.routes.portfolios.get_db")
    @patch("src.api.routes.portfolios.get_current_user")
    def test_export_not_found(self, mock_get_user, mock_get_db, client, mock_user):
        """Non-existent portfolio returns 404."""
        from src.api.dependencies import get_current_user, get_db

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None

        app.dependency_overrides[get_current_user] = lambda: mock_user
        app.dependency_overrides[get_db] = lambda: mock_db

        try:
            response = client.get("/api/v1/portfolios/nonexistent/export?format=csv")
            assert response.status_code == 404
        finally:
            app.dependency_overrides.clear()

    @patch("src.api.routes.portfolios.get_db")
    @patch("src.api.routes.portfolios.get_current_user")
    def test_export_invalid_format(
        self, mock_get_user, mock_get_db, client, mock_user, mock_portfolio
    ):
        """Invalid format returns 400."""
        from src.api.dependencies import get_current_user, get_db

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_portfolio

        app.dependency_overrides[get_current_user] = lambda: mock_user
        app.dependency_overrides[get_db] = lambda: mock_db

        try:
            response = client.get("/api/v1/portfolios/port-001/export?format=xml")
            assert response.status_code == 400
            assert "Invalid format" in response.json()["message"]
        finally:
            app.dependency_overrides.clear()

    @patch("src.api.routes.portfolios.get_db")
    @patch("src.api.routes.portfolios.get_current_user")
    def test_export_csv(self, mock_get_user, mock_get_db, client, mock_user, mock_portfolio):
        """CSV export returns valid file."""
        from src.api.dependencies import get_current_user, get_db

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_portfolio

        app.dependency_overrides[get_current_user] = lambda: mock_user
        app.dependency_overrides[get_db] = lambda: mock_db

        try:
            response = client.get("/api/v1/portfolios/port-001/export?format=csv")
            assert response.status_code == 200
            assert "text/csv" in response.headers.get("content-type", "")
            assert "attachment" in response.headers.get("content-disposition", "")
        finally:
            app.dependency_overrides.clear()

    @patch("src.api.routes.portfolios.get_db")
    @patch("src.api.routes.portfolios.get_current_user")
    def test_export_excel(self, mock_get_user, mock_get_db, client, mock_user, mock_portfolio):
        """Excel export returns valid file."""
        from src.api.dependencies import get_current_user, get_db

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_portfolio

        app.dependency_overrides[get_current_user] = lambda: mock_user
        app.dependency_overrides[get_db] = lambda: mock_db

        try:
            response = client.get("/api/v1/portfolios/port-001/export?format=excel")
            assert response.status_code == 200
            assert "spreadsheetml" in response.headers.get("content-type", "")
            assert "attachment" in response.headers.get("content-disposition", "")
        finally:
            app.dependency_overrides.clear()

    @patch("src.api.routes.portfolios.get_db")
    @patch("src.api.routes.portfolios.get_current_user")
    def test_export_pdf(self, mock_get_user, mock_get_db, client, mock_user, mock_portfolio):
        """PDF export returns file."""
        from src.api.dependencies import get_current_user, get_db

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_portfolio

        app.dependency_overrides[get_current_user] = lambda: mock_user
        app.dependency_overrides[get_db] = lambda: mock_db

        try:
            response = client.get("/api/v1/portfolios/port-001/export?format=pdf")
            assert response.status_code == 200
            disp = response.headers.get("content-disposition", "")
            assert "attachment" in disp
            assert ".pdf" in disp
        finally:
            app.dependency_overrides.clear()


class TestPositionsFieldMapping:
    """Verify position response field names match frontend expectations."""

    @patch("src.api.routes.portfolios.get_db")
    @patch("src.api.routes.portfolios.get_current_user")
    def test_positions_response_fields(
        self, mock_get_user, mock_get_db, client, mock_user, mock_portfolio
    ):
        """Position response includes all fields the frontend needs."""
        from src.api.dependencies import get_current_user, get_db

        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = mock_portfolio

        app.dependency_overrides[get_current_user] = lambda: mock_user
        app.dependency_overrides[get_db] = lambda: mock_db

        try:
            response = client.get("/api/v1/portfolios/port-001/positions")
            assert response.status_code == 200
            data = response.json()
            assert "positions" in data

            for pos in data["positions"]:
                # These fields must exist — frontend reads them
                assert "symbol" in pos, "Missing 'symbol' field"
                assert "quantity" in pos, "Missing 'quantity' field"
                assert "entry_price" in pos, "Missing 'entry_price' field"
                assert "current_price" in pos, "Missing 'current_price' field"
                assert "market_value" in pos, "Missing 'market_value' field"
                assert "unrealized_pnl_percent" in pos, "Missing 'unrealized_pnl_percent' field"
        finally:
            app.dependency_overrides.clear()


class TestDataExportService:
    """Test the DataExportService formatting methods."""

    def test_export_json_formatting(self):
        """JSON export produces valid JSON bytes with expected structure."""
        from src.services.data_export_service import DataExportService, ExportScope

        service = DataExportService(db_session_factory=None)
        data = service._gather_data("user-123", ExportScope.FULL)
        content = service._to_json(data)

        assert content is not None
        parsed = json.loads(content.decode("utf-8"))
        assert "export_info" in parsed
        assert parsed["portfolios"] == []
        assert parsed["trades"] == []

    def test_export_csv_formatting(self):
        """CSV export produces valid zip bytes."""
        from src.services.data_export_service import DataExportService, ExportScope

        service = DataExportService(db_session_factory=None)
        data = service._gather_data("user-123", ExportScope.FULL)
        content = service._to_csv(data)
        assert content is not None
        assert len(content) > 0

    def test_export_excel_formatting(self):
        """Excel export produces valid bytes."""
        from src.services.data_export_service import DataExportService, ExportScope

        service = DataExportService(db_session_factory=None)
        data = service._gather_data("user-123", ExportScope.FULL)
        content = service._to_excel(data)
        assert content is not None
        assert len(content) > 0

    def test_create_export_returns_job(self):
        """create_export returns an ExportJob even without DB."""
        from src.services.data_export_service import DataExportService, ExportFormat, ExportScope

        service = DataExportService(db_session_factory=None)
        job = service.create_export(
            user_id="user-123",
            format=ExportFormat.JSON,
            scope=ExportScope.FULL,
        )
        assert job.status == "pending"
        assert job.user_id == "user-123"

    def test_get_user_jobs_no_db(self):
        """List jobs returns empty without DB session."""
        from src.services.data_export_service import DataExportService

        service = DataExportService(db_session_factory=None)
        assert service.get_user_jobs("user-A") == []


class TestReportExporter:
    """Test the ReportExporter utility."""

    @pytest.fixture
    def sample_results(self):
        return {
            "portfolio_value": 50000.0,
            "holdings": [
                {
                    "ticker": "AAPL",
                    "name": "Apple",
                    "shares": 10,
                    "current_price": 175.0,
                    "market_value": 1750.0,
                    "weight": 0.035,
                    "sector": "Technology",
                    "verdict": "BUY",
                    "confidence": 0.85,
                },
                {
                    "ticker": "GOOGL",
                    "name": "Alphabet",
                    "shares": 5,
                    "current_price": 160.0,
                    "market_value": 800.0,
                    "weight": 0.016,
                    "sector": "Technology",
                    "verdict": "HOLD",
                    "confidence": 0.70,
                },
            ],
            "status": "completed",
            "risk_profile": "moderate",
            "risk_metrics": {
                "volatility": 0.18,
                "sharpe_ratio": 1.25,
                "max_drawdown": -0.12,
                "beta": 1.1,
            },
            "allocation": {},
            "recommendations": [],
        }

    def test_to_excel(self, sample_results):
        """Excel export produces non-empty bytes."""
        from src.utils.exports import ReportExporter

        exporter = ReportExporter(sample_results)
        data = exporter.to_excel()
        assert isinstance(data, bytes)
        assert len(data) > 100  # Not empty

    def test_to_csv(self, sample_results):
        """CSV export produces dict of file bytes."""
        from src.utils.exports import ReportExporter

        exporter = ReportExporter(sample_results)
        csv_files = exporter.to_csv()
        assert isinstance(csv_files, dict)
        assert "holdings.csv" in csv_files

    def test_to_json(self, sample_results):
        """JSON export produces valid JSON string."""
        from src.utils.exports import ReportExporter

        exporter = ReportExporter(sample_results)
        result = exporter.to_json()
        parsed = json.loads(result)
        assert "analysis" in parsed
        assert parsed["analysis"]["portfolio_value"] == 50000.0

    def test_to_pdf(self, sample_results):
        """PDF export produces bytes."""
        from src.utils.exports import ReportExporter

        exporter = ReportExporter(sample_results)
        data = exporter.to_pdf()
        assert isinstance(data, bytes)
        assert len(data) > 50
