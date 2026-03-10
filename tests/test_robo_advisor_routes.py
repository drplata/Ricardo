"""
Tests for Robo-Advisor API Routes (Phase K.7a)

Covers all 5 endpoints:
- POST /robo-advisor/analyse
- GET  /robo-advisor/status
- GET  /robo-advisor/history
- PATCH /robo-advisor/preferences
- POST /robo-advisor/rebalance
"""

from __future__ import annotations

from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

# ── Fixtures ────────────────────────────────────────────────────────────────


@pytest.fixture
def mock_user():
    """Create a mock authenticated user."""
    user = MagicMock()
    user.id = 42
    user.username = "testuser"
    user.role = "user"
    return user


@pytest.fixture
def client(mock_user):
    """Create a TestClient with mocked dependencies."""
    from src.api.dependencies import get_current_user, get_db
    from src.api.main import app

    # Mock DB session
    mock_db = MagicMock()

    def override_db():
        yield mock_db

    def override_user():
        return mock_user

    app.dependency_overrides[get_db] = override_db
    app.dependency_overrides[get_current_user] = override_user

    with patch("src.database.connection.init_db"):
        with patch("src.database.connection.engine"):
            yield TestClient(app, raise_server_exceptions=False), mock_db

    app.dependency_overrides.clear()


# =============================================================================
# POST /robo-advisor/analyse
# =============================================================================


class TestAnalyseEndpoint:
    """Tests for POST /api/v1/robo-advisor/analyse."""

    @pytest.mark.timeout(10)
    def test_analyse_success(self, client):
        app_client, mock_db = client
        mock_result = {
            "regime": {"regime": "bull", "probability": 0.85},
            "allocation": {
                "raw": {"equities": 0.70},
                "adjusted": {"equities": 0.65},
            },
            "rebalance_plan": None,
            "snapshot_id": 1,
            "profile": {"risk_scale": 1.0},
        }

        with patch("src.services.adaptive_strategy_service.AdaptiveStrategyService") as MockSvc:
            instance = MockSvc.return_value
            instance.analyse = AsyncMock(return_value=mock_result)

            resp = app_client.post(
                "/api/v1/robo-advisor/analyse",
                json={"portfolio_id": None, "force_refresh": False},
            )

        assert resp.status_code == 200
        data = resp.json()
        assert data["regime"]["regime"] == "bull"

    @pytest.mark.timeout(10)
    def test_analyse_with_portfolio(self, client):
        app_client, mock_db = client
        mock_result = {
            "regime": {"regime": "bear"},
            "allocation": {"raw": {}, "adjusted": {}},
            "rebalance_plan": {
                "needs_rebalance": True,
                "actions": [{"asset_class": "equities", "action": "sell"}],
            },
            "snapshot_id": 2,
            "profile": {},
        }

        with patch("src.services.adaptive_strategy_service.AdaptiveStrategyService") as MockSvc:
            instance = MockSvc.return_value
            instance.analyse = AsyncMock(return_value=mock_result)

            resp = app_client.post(
                "/api/v1/robo-advisor/analyse",
                json={"portfolio_id": 7},
            )

        assert resp.status_code == 200
        assert resp.json()["rebalance_plan"]["needs_rebalance"] is True

    @pytest.mark.timeout(10)
    def test_analyse_value_error(self, client):
        app_client, mock_db = client

        with patch("src.services.adaptive_strategy_service.AdaptiveStrategyService") as MockSvc:
            instance = MockSvc.return_value
            instance.analyse = AsyncMock(side_effect=ValueError("User 999 not found"))

            resp = app_client.post(
                "/api/v1/robo-advisor/analyse",
                json={},
            )

        assert resp.status_code == 400
        body = resp.json()
        # FastAPI returns {"detail": "..."} for HTTPException
        detail = body.get("detail", str(body))
        assert "not found" in detail.lower()

    @pytest.mark.timeout(10)
    def test_analyse_server_error(self, client):
        app_client, mock_db = client

        with patch("src.services.adaptive_strategy_service.AdaptiveStrategyService") as MockSvc:
            instance = MockSvc.return_value
            instance.analyse = AsyncMock(side_effect=RuntimeError("Database down"))

            resp = app_client.post(
                "/api/v1/robo-advisor/analyse",
                json={},
            )

        assert resp.status_code == 500


# =============================================================================
# GET /robo-advisor/status
# =============================================================================


class TestStatusEndpoint:
    """Tests for GET /api/v1/robo-advisor/status."""

    @pytest.mark.timeout(10)
    def test_status_success(self, client):
        app_client, mock_db = client
        mock_result = {
            "profile": {"risk_scale": 1.0, "benchmark_symbol": "SPY"},
            "latest_snapshot": None,
        }

        with patch("src.services.adaptive_strategy_service.AdaptiveStrategyService") as MockSvc:
            instance = MockSvc.return_value
            instance.get_status = AsyncMock(return_value=mock_result)

            resp = app_client.get("/api/v1/robo-advisor/status")

        assert resp.status_code == 200
        assert resp.json()["latest_snapshot"] is None

    @pytest.mark.timeout(10)
    def test_status_with_snapshot(self, client):
        app_client, mock_db = client
        mock_result = {
            "profile": {"risk_scale": 1.3},
            "latest_snapshot": {
                "id": 10,
                "regime": "bull",
                "probability": 0.90,
            },
        }

        with patch("src.services.adaptive_strategy_service.AdaptiveStrategyService") as MockSvc:
            instance = MockSvc.return_value
            instance.get_status = AsyncMock(return_value=mock_result)

            resp = app_client.get("/api/v1/robo-advisor/status")

        assert resp.status_code == 200
        assert resp.json()["latest_snapshot"]["regime"] == "bull"


# =============================================================================
# GET /robo-advisor/history
# =============================================================================


class TestHistoryEndpoint:
    """Tests for GET /api/v1/robo-advisor/history."""

    @pytest.mark.timeout(10)
    def test_history_default_pagination(self, client):
        app_client, mock_db = client
        mock_result = {
            "total": 50,
            "limit": 30,
            "offset": 0,
            "snapshots": [],
        }

        with patch("src.services.adaptive_strategy_service.AdaptiveStrategyService") as MockSvc:
            instance = MockSvc.return_value
            instance.get_history = AsyncMock(return_value=mock_result)

            resp = app_client.get("/api/v1/robo-advisor/history")

        assert resp.status_code == 200
        assert resp.json()["total"] == 50

    @pytest.mark.timeout(10)
    def test_history_custom_pagination(self, client):
        app_client, mock_db = client
        mock_result = {
            "total": 50,
            "limit": 10,
            "offset": 5,
            "snapshots": [],
        }

        with patch("src.services.adaptive_strategy_service.AdaptiveStrategyService") as MockSvc:
            instance = MockSvc.return_value
            instance.get_history = AsyncMock(return_value=mock_result)

            resp = app_client.get("/api/v1/robo-advisor/history?limit=10&offset=5")

        assert resp.status_code == 200
        assert resp.json()["limit"] == 10
        assert resp.json()["offset"] == 5


# =============================================================================
# PATCH /robo-advisor/preferences
# =============================================================================


class TestPreferencesEndpoint:
    """Tests for PATCH /api/v1/robo-advisor/preferences."""

    @pytest.mark.timeout(10)
    def test_update_risk_scale(self, client):
        app_client, mock_db = client
        mock_result = {"risk_scale": 1.5, "benchmark_symbol": "SPY"}

        with patch("src.services.adaptive_strategy_service.AdaptiveStrategyService") as MockSvc:
            instance = MockSvc.return_value
            instance.update_preferences = MagicMock(return_value=mock_result)

            resp = app_client.patch(
                "/api/v1/robo-advisor/preferences",
                json={"risk_scale": 1.5},
            )

        assert resp.status_code == 200
        assert resp.json()["risk_scale"] == 1.5

    @pytest.mark.timeout(10)
    def test_update_invalid_frequency(self, client):
        app_client, mock_db = client

        with patch("src.services.adaptive_strategy_service.AdaptiveStrategyService") as MockSvc:
            instance = MockSvc.return_value
            instance.update_preferences = MagicMock(side_effect=ValueError("Invalid frequency"))

            resp = app_client.patch(
                "/api/v1/robo-advisor/preferences",
                json={"rebalance_frequency": "hourly"},
            )

        assert resp.status_code == 400

    @pytest.mark.timeout(10)
    def test_update_multiple_fields(self, client):
        app_client, mock_db = client
        mock_result = {
            "risk_scale": 0.8,
            "auto_rebalance": True,
            "benchmark_symbol": "QQQ",
        }

        with patch("src.services.adaptive_strategy_service.AdaptiveStrategyService") as MockSvc:
            instance = MockSvc.return_value
            instance.update_preferences = MagicMock(return_value=mock_result)

            resp = app_client.patch(
                "/api/v1/robo-advisor/preferences",
                json={
                    "risk_scale": 0.8,
                    "auto_rebalance": True,
                    "benchmark_symbol": "QQQ",
                },
            )

        assert resp.status_code == 200

    @pytest.mark.timeout(10)
    def test_update_risk_scale_validation(self, client):
        """Pydantic validation should reject out-of-range risk_scale."""
        app_client, mock_db = client

        resp = app_client.patch(
            "/api/v1/robo-advisor/preferences",
            json={"risk_scale": 5.0},  # Max is 2.0
        )

        assert resp.status_code == 422  # Validation error


# =============================================================================
# POST /robo-advisor/rebalance
# =============================================================================


class TestRebalanceEndpoint:
    """Tests for POST /api/v1/robo-advisor/rebalance."""

    @pytest.mark.timeout(10)
    def test_rebalance_success(self, client):
        app_client, mock_db = client
        mock_result = {
            "regime": {"regime": "correction"},
            "allocation": {"raw": {}, "adjusted": {}},
            "rebalance_plan": {
                "needs_rebalance": True,
                "actions": [
                    {"asset_class": "equities", "action": "sell", "trade_value": 1500},
                ],
                "max_drift": 0.12,
                "total_trade_value": 1500,
            },
            "snapshot_id": 5,
            "profile": {},
        }

        with patch("src.services.adaptive_strategy_service.AdaptiveStrategyService") as MockSvc:
            instance = MockSvc.return_value
            instance.analyse = AsyncMock(return_value=mock_result)

            resp = app_client.post(
                "/api/v1/robo-advisor/rebalance",
                json={"portfolio_id": 7},
            )

        assert resp.status_code == 200
        assert resp.json()["rebalance_plan"]["needs_rebalance"] is True

    @pytest.mark.timeout(10)
    def test_rebalance_missing_portfolio_id(self, client):
        """portfolio_id is required for rebalance."""
        app_client, mock_db = client

        resp = app_client.post(
            "/api/v1/robo-advisor/rebalance",
            json={},
        )

        assert resp.status_code == 422  # Missing required field

    @pytest.mark.timeout(10)
    def test_rebalance_value_error(self, client):
        app_client, mock_db = client

        with patch("src.services.adaptive_strategy_service.AdaptiveStrategyService") as MockSvc:
            instance = MockSvc.return_value
            instance.analyse = AsyncMock(side_effect=ValueError("Portfolio not found"))

            resp = app_client.post(
                "/api/v1/robo-advisor/rebalance",
                json={"portfolio_id": 999},
            )

        assert resp.status_code == 400
