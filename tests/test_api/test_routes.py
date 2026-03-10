"""
API Routes Tests

Tests for the FastAPI route endpoints.
"""

from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

# Import the app
from src.api.main import app


@pytest.fixture
def client():
    """Create a test client."""
    return TestClient(app)


@pytest.fixture
def mock_user():
    """Create a mock user."""
    user = Mock()
    user.id = 1
    user.username = "testuser"
    user.email = "test@example.com"
    user.role = "user"
    user.is_active = True
    user.email_verified = True
    user.jurisdiction = "US"
    user.created_at = datetime.now(UTC)
    user.totp_secret = None
    return user


class TestHealthEndpoints:
    """Test health check endpoints."""

    def test_health_check(self, client):
        """Test the main health endpoint."""
        response = client.get("/health")
        assert response.status_code == 200
        data = response.json()
        assert data["status"] == "healthy"
        assert "timestamp" in data


class TestAuthEndpoints:
    """Test authentication endpoints."""

    def test_login_missing_credentials(self, client):
        """Test login with missing credentials."""
        response = client.post("/api/v1/auth/login", json={})
        assert response.status_code in (400, 422)  # 400 from route validation, 422 from Pydantic

    def test_register_invalid_email(self, client):
        """Test registration with invalid email."""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "username": "testuser",
                "email": "invalid-email",
                "password": "TestPass123!",
                "confirm_password": "TestPass123!",
                "jurisdiction": "US",
            },
        )
        assert response.status_code == 422

    def test_register_password_mismatch(self, client):
        """Test registration with password mismatch."""
        response = client.post(
            "/api/v1/auth/register",
            json={
                "username": "testuser",
                "email": "test@example.com",
                "password": "TestPass123!",
                "confirm_password": "DifferentPass123!",
                "jurisdiction": "US",
            },
        )
        assert response.status_code == 422


class TestProtectedEndpoints:
    """Test endpoints that require authentication."""

    def test_get_portfolios_unauthorized(self, client):
        """Test accessing portfolios without token."""
        response = client.get("/api/v1/portfolios/")
        assert response.status_code == 401

    def test_get_watchlists_unauthorized(self, client):
        """Test accessing watchlists without token."""
        response = client.get("/api/v1/market/watchlists")
        assert response.status_code == 401

    def test_get_orders_unauthorized(self, client):
        """Test accessing orders without token."""
        response = client.get("/api/v1/trading/orders")
        assert response.status_code == 401

    def test_get_subscription_unauthorized(self, client):
        """Test accessing subscription without token."""
        response = client.get("/api/v1/billing/subscription")
        assert response.status_code == 401


class TestBillingEndpoints:
    """Test billing endpoints."""

    def test_get_credit_costs(self, client):
        """Test getting credit costs."""
        response = client.get("/api/v1/billing/credits/costs")
        assert response.status_code == 200
        data = response.json()
        assert "categories" in data
        assert "category_info" in data


class TestAdminEndpoints:
    """Test admin endpoints require proper authorization."""

    def test_admin_users_unauthorized(self, client):
        """Test admin users endpoint without auth."""
        response = client.get("/api/v1/admin/users")
        assert response.status_code == 401
