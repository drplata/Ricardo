"""
Trading & Orders API Route Tests

Tests for order creation, listing, and execution (paper/live).
Uses TestClient with mocked auth and DB to test the route layer.
"""

from datetime import UTC, datetime
from unittest.mock import Mock

import pytest
from fastapi.testclient import TestClient

from src.api.dependencies import get_current_user
from src.api.main import app


@pytest.fixture
def client():
    """Unauthenticated client (no auth override)."""
    return TestClient(app)


@pytest.fixture
def auth_client(mock_user):
    """Authenticated client with mocked auth so all routes accept requests."""
    app.dependency_overrides[get_current_user] = lambda: mock_user
    yield TestClient(app)
    app.dependency_overrides.pop(get_current_user, None)


@pytest.fixture
def mock_user():
    user = Mock()
    user.id = "user-trade-001"
    user.username = "trader"
    user.email = "trader@example.com"
    user.role = "user"
    user.is_active = True
    user.email_verified = True
    user.jurisdiction = "US"
    user.risk_tolerance = Mock(value="moderate")
    user.trading_mode = "paper"
    user.created_at = datetime.now(UTC)
    user.totp_secret = None
    return user


# =============================================================================
# UNAUTHENTICATED TESTS
# =============================================================================


class TestTradingUnauthenticated:
    """All trading endpoints require auth."""

    def test_create_order_unauthenticated(self, client):
        response = client.post(
            "/api/v1/trading/orders",
            json={
                "symbol": "AAPL",
                "side": "buy",
                "quantity": 10,
                "order_type": "market",
            },
        )
        assert response.status_code == 401

    def test_list_orders_unauthenticated(self, client):
        response = client.get("/api/v1/trading/orders")
        assert response.status_code == 401

    def test_get_order_unauthenticated(self, client):
        response = client.get("/api/v1/trading/orders/order-123")
        assert response.status_code == 401

    def test_cancel_order_unauthenticated(self, client):
        response = client.delete("/api/v1/trading/orders/order-123")
        assert response.status_code == 401


# =============================================================================
# OPTIONS ROUTE TESTS (no auth required)
# =============================================================================


class TestOptionsRoutes:
    """Test /api/v1/options endpoints."""

    def test_price_call(self, auth_client):
        response = auth_client.post(
            "/api/v1/options/price",
            json={
                "option_type": "call",
                "stock_price": 100,
                "strike": 100,
                "days_to_expiry": 30,
                "volatility": 0.25,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["option_type"] == "call"
        assert data["theoretical_price"] > 0
        assert "greeks" in data
        assert "delta" in data["greeks"]

    def test_price_put(self, auth_client):
        response = auth_client.post(
            "/api/v1/options/price",
            json={
                "option_type": "put",
                "stock_price": 100,
                "strike": 100,
                "days_to_expiry": 30,
                "volatility": 0.25,
            },
        )
        assert response.status_code == 200
        assert response.json()["option_type"] == "put"

    def test_price_invalid_type(self, auth_client):
        response = auth_client.post(
            "/api/v1/options/price",
            json={
                "option_type": "straddle",
                "stock_price": 100,
                "strike": 100,
                "days_to_expiry": 30,
                "volatility": 0.25,
            },
        )
        assert response.status_code == 422

    def test_price_negative_stock_price(self, auth_client):
        response = auth_client.post(
            "/api/v1/options/price",
            json={
                "option_type": "call",
                "stock_price": -10,
                "strike": 100,
                "days_to_expiry": 30,
                "volatility": 0.25,
            },
        )
        assert response.status_code == 422

    def test_price_zero_days(self, auth_client):
        response = auth_client.post(
            "/api/v1/options/price",
            json={
                "option_type": "call",
                "stock_price": 100,
                "strike": 100,
                "days_to_expiry": 0,
                "volatility": 0.25,
            },
        )
        assert response.status_code == 422  # ge=1

    def test_implied_volatility(self, auth_client):
        response = auth_client.post(
            "/api/v1/options/implied-volatility",
            json={
                "option_type": "call",
                "market_price": 5.0,
                "stock_price": 100,
                "strike": 100,
                "days_to_expiry": 30,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert "implied_volatility" in data
        assert "annualized_percentage" in data

    def test_build_strategy(self, auth_client):
        response = auth_client.post(
            "/api/v1/options/strategy/build",
            json={
                "strategy_type": "long_call",
                "underlying_symbol": "AAPL",
                "underlying_price": 175.0,
                "volatility": 0.30,
                "expiration_days": 30,
                "strike": 175,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["strategy_type"] == "long_call"
        assert len(data["legs"]) == 1

    def test_analyze_strategy(self, auth_client):
        response = auth_client.post(
            "/api/v1/options/strategy/analyze",
            json={
                "strategy_type": "bull_call_spread",
                "underlying_symbol": "AAPL",
                "underlying_price": 175.0,
                "volatility": 0.30,
                "expiration_days": 30,
                "strike": 175,
                "width": 5,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["strategy_type"] == "bull_call_spread"
        assert "max_profit" in data
        assert "max_loss" in data
        assert "breakeven_points" in data
        assert "pnl_curve" in data

    def test_strategy_recommendations(self, auth_client):
        response = auth_client.get(
            "/api/v1/options/strategy/recommendations",
            params={"outlook": "bullish", "risk_tolerance": "moderate", "stock_price": 100},
        )
        assert response.status_code == 200
        data = response.json()
        assert isinstance(data, list)
        assert len(data) >= 1
        assert "strategy" in data[0]

    def test_greeks_explain(self, auth_client):
        response = auth_client.get("/api/v1/options/greeks/explain")
        assert response.status_code == 200
        data = response.json()
        assert "greeks" in data
        assert len(data["greeks"]) == 5
        names = {g["name"] for g in data["greeks"]}
        assert names == {"Delta", "Gamma", "Theta", "Vega", "Rho"}

    def test_list_strategies(self, auth_client):
        response = auth_client.get("/api/v1/options/strategies/list")
        assert response.status_code == 200
        data = response.json()
        assert "strategies" in data
        assert len(data["strategies"]) >= 8
        for s in data["strategies"]:
            assert "type" in s
            assert "name" in s
            assert "outlook" in s

    def test_invalid_strategy_type(self, auth_client):
        response = auth_client.post(
            "/api/v1/options/strategy/build",
            json={
                "strategy_type": "calendar_spread",
                "underlying_symbol": "AAPL",
                "underlying_price": 175.0,
                "volatility": 0.30,
                "expiration_days": 30,
            },
        )
        assert response.status_code in (400, 422)  # FastAPI returns 422 for validation errors

    def test_iron_condor_build(self, auth_client):
        response = auth_client.post(
            "/api/v1/options/strategy/build",
            json={
                "strategy_type": "iron_condor",
                "underlying_symbol": "SPY",
                "underlying_price": 500.0,
                "volatility": 0.15,
                "expiration_days": 45,
                "put_strike": 480,
                "call_strike": 520,
                "width": 10,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert len(data["legs"]) == 4


# =============================================================================
# CRYPTO ROUTE TESTS (no auth required)
# =============================================================================


class TestCryptoRoutes:
    """Test /api/v1/crypto endpoints."""

    def test_get_asset(self, auth_client):
        response = auth_client.get("/api/v1/crypto/asset/BTC")
        assert response.status_code == 200
        data = response.json()
        assert data["symbol"] == "BTC"
        assert data["name"] == "Bitcoin"
        assert data["price_usd"] > 0

    def test_get_asset_case_insensitive(self, auth_client):
        response = auth_client.get("/api/v1/crypto/asset/btc")
        assert response.status_code == 200
        assert response.json()["symbol"] == "BTC"

    def test_get_asset_not_found(self, auth_client):
        response = auth_client.get("/api/v1/crypto/asset/XXXYZ")
        assert response.status_code == 404

    def test_get_multiple_assets(self, auth_client):
        response = auth_client.get("/api/v1/crypto/assets", params={"symbols": "BTC,ETH,SOL"})
        assert response.status_code == 200
        data = response.json()
        assert data["count"] == 3
        assert data["requested"] == 3

    def test_top_assets(self, auth_client):
        response = auth_client.get("/api/v1/crypto/top", params={"limit": 5})
        assert response.status_code == 200
        data = response.json()
        assert data["count"] <= 5

    def test_top_assets_by_category(self, auth_client):
        response = auth_client.get("/api/v1/crypto/top", params={"category": "layer_1"})
        assert response.status_code == 200
        data = response.json()
        assert data["category"] == "layer_1"
        for asset in data["assets"]:
            assert asset["category"] == "layer_1"

    def test_market_overview(self, auth_client):
        response = auth_client.get("/api/v1/crypto/market-overview")
        assert response.status_code == 200
        data = response.json()
        assert "total_market_cap" in data
        assert "btc_dominance" in data
        assert "top_gainers" in data

    def test_on_chain_metrics(self, auth_client):
        response = auth_client.get("/api/v1/crypto/on-chain/BTC")
        assert response.status_code == 200
        data = response.json()
        assert data["symbol"] == "BTC"
        assert data["active_addresses_24h"] > 0

    def test_on_chain_not_found(self, auth_client):
        response = auth_client.get("/api/v1/crypto/on-chain/XXXYZ")
        assert response.status_code == 404

    def test_recommendations(self, auth_client):
        response = auth_client.get(
            "/api/v1/crypto/recommendations",
            params={"risk_tolerance": "moderate", "investment_amount": 10000},
        )
        assert response.status_code == 200
        data = response.json()
        assert data["risk_tolerance"] == "moderate"
        assert data["investment_amount"] == 10000
        assert len(data["recommendations"]) > 0

    def test_categories(self, auth_client):
        response = auth_client.get("/api/v1/crypto/categories")
        assert response.status_code == 200
        data = response.json()
        assert len(data["categories"]) == 10  # all CryptoCategory values

    def test_networks(self, auth_client):
        response = auth_client.get("/api/v1/crypto/networks")
        assert response.status_code == 200
        data = response.json()
        assert len(data["networks"]) == 10  # all CryptoNetwork values

    def test_education(self, auth_client):
        response = auth_client.get("/api/v1/crypto/education")
        assert response.status_code == 200
        data = response.json()
        assert "topics" in data
        assert "risks" in data
        assert "best_practices" in data

    def test_portfolio_metrics(self, auth_client):
        response = auth_client.post(
            "/api/v1/crypto/portfolio/metrics",
            json={
                "holdings": [
                    {
                        "symbol": "BTC",
                        "name": "Bitcoin",
                        "quantity": 0.5,
                        "average_cost": 60000,
                        "current_price": 67500,
                        "network": "bitcoin",
                    },
                    {
                        "symbol": "ETH",
                        "name": "Ethereum",
                        "quantity": 5,
                        "average_cost": 3000,
                        "current_price": 3450,
                        "network": "ethereum",
                    },
                ]
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert "portfolio" in data
        assert "metrics" in data
        assert data["metrics"]["holding_count"] == 2


# =============================================================================
# TAX HARVESTING ROUTE TESTS (no auth required)
# =============================================================================


class TestTaxHarvestingRoutes:
    """Test /api/v1/tax-harvesting endpoints."""

    def _make_lot(
        self,
        lot_id="lot-1",
        symbol="AAPL",
        shares=10,
        cost_basis=200,
        current_price=150,
        days_ago=100,
    ):
        return {
            "lot_id": lot_id,
            "symbol": symbol,
            "shares": shares,
            "cost_basis": cost_basis,
            "purchase_date": (
                datetime.now() - __import__("datetime").timedelta(days=days_ago)
            ).isoformat(),
            "current_price": current_price,
        }

    def test_identify_opportunities(self, auth_client):
        response = auth_client.post(
            "/api/v1/tax-harvesting/opportunities",
            json={
                "tax_lots": [self._make_lot()],
                "tax_bracket": "15",
                "min_loss_threshold": 100,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert "opportunities" in data
        assert "total_harvestable_loss" in data
        assert "total_estimated_savings" in data
        assert data["total_harvestable_loss"] > 0

    def test_identify_opportunities_no_losses(self, auth_client):
        response = auth_client.post(
            "/api/v1/tax-harvesting/opportunities",
            json={
                "tax_lots": [self._make_lot(cost_basis=100, current_price=200)],
                "tax_bracket": "15",
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["total_harvestable_loss"] == 0

    def test_record_harvest(self, auth_client):
        response = auth_client.post(
            "/api/v1/tax-harvesting/record-harvest",
            json={
                "symbol": "AAPL",
                "shares_sold": 10,
                "loss_amount": 500.0,
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["message"] == "Harvest recorded successfully"
        assert "wash_sale_window" in data

    def test_check_wash_sale_no_history(self, auth_client):
        response = auth_client.post(
            "/api/v1/tax-harvesting/check-wash-sale",
            json={
                "symbol": "TSLA",  # Use a symbol unlikely to have history
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert data["is_violation"] is False

    def test_wash_sale_calendar(self, auth_client):
        response = auth_client.get("/api/v1/tax-harvesting/wash-sale-calendar")
        assert response.status_code == 200
        data = response.json()
        assert "period" in data
        assert "events" in data
        assert "active_count" in data

    def test_year_end_strategy(self, auth_client):
        response = auth_client.post(
            "/api/v1/tax-harvesting/year-end-strategy",
            json={
                "tax_lots": [self._make_lot()],
                "realized_gains": 5000.0,
                "tax_bracket": "20",
            },
        )
        assert response.status_code == 200
        data = response.json()
        assert "realized_gains_to_offset" in data
        assert "total_harvestable_losses" in data
        assert "notes" in data

    def test_replacement_securities_known(self, auth_client):
        response = auth_client.get("/api/v1/tax-harvesting/replacement-securities/SPY")
        assert response.status_code == 200
        data = response.json()
        assert data["symbol"] == "SPY"
        assert len(data["replacements"]) > 0

    def test_replacement_securities_unknown(self, auth_client):
        response = auth_client.get("/api/v1/tax-harvesting/replacement-securities/ZZZZZ")
        assert response.status_code == 200
        data = response.json()
        assert data["replacements"] == []

    def test_tax_rules(self, auth_client):
        response = auth_client.get("/api/v1/tax-harvesting/rules")
        assert response.status_code == 200
        data = response.json()
        assert "wash_sale_rule" in data
        assert "annual_limits" in data
        assert "holding_periods" in data
        assert "best_practices" in data

    def test_validation_lot_id_required(self, auth_client):
        response = auth_client.post(
            "/api/v1/tax-harvesting/opportunities",
            json={
                "tax_lots": [
                    {
                        "lot_id": "",  # Empty
                        "symbol": "AAPL",
                        "shares": 10,
                        "cost_basis": 200,
                        "purchase_date": datetime.now().isoformat(),
                        "current_price": 150,
                    }
                ],
            },
        )
        assert response.status_code == 422

    def test_validation_shares_positive(self, auth_client):
        response = auth_client.post(
            "/api/v1/tax-harvesting/opportunities",
            json={
                "tax_lots": [
                    {
                        "lot_id": "x",
                        "symbol": "AAPL",
                        "shares": -5,  # Invalid
                        "cost_basis": 200,
                        "purchase_date": datetime.now().isoformat(),
                        "current_price": 150,
                    }
                ],
            },
        )
        assert response.status_code == 422
