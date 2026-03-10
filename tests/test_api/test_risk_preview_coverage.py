"""Tests for POST /api/v1/strategies/risk-preview and helper functions."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.api.main import app
from src.api.routes.strategies import (
    RiskPreviewRequest,
    _build_concentration_warnings,
    _find_high_correlation_pairs,
    _risk_score_label,
)

# ─── Fixtures ────────────────────────────────────────────────────────


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def mock_user():
    u = MagicMock()
    u.id = 1
    u.username = "tester"
    u.email = "tester@test.com"
    u.role = "user"
    u.is_active = True
    u.email_verified = True
    u.jurisdiction = MagicMock(value="US")
    u.totp_secret = None
    return u


@pytest.fixture(autouse=True)
def override_deps(mock_user):
    from src.api.dependencies import get_current_user
    from src.api.rate_limit import limiter

    limiter.enabled = False
    app.dependency_overrides[get_current_user] = lambda: mock_user
    yield
    app.dependency_overrides.clear()
    limiter.enabled = True


PREFIX = "/api/v1/strategies"

VALID_BODY = {
    "allocations": {"AAPL": 40, "MSFT": 30, "GOOGL": 30},
    "capital": 50000.0,
    "risk_tolerance": 5,
    "strategy_name": "Tech Growth",
}

RISK_AGENT_RESULT = {
    "risk_score": 6,
    "recommendation": "Moderate-growth portfolio with tech concentration.",
    "portfolio_volatility": 0.22,
    "portfolio_beta": 1.15,
    "sharpe_ratio": 0.85,
    "sortino_ratio": 1.10,
    "max_drawdown": -0.18,
    "var_95": -0.032,
    "cvar_95": -0.045,
    "calmar_ratio": 0.47,
    "r_squared": 0.88,
    "correlation_matrix": {
        "AAPL": {"AAPL": 1.0, "MSFT": 0.72, "GOOGL": 0.68},
        "MSFT": {"AAPL": 0.72, "MSFT": 1.0, "GOOGL": 0.65},
        "GOOGL": {"AAPL": 0.68, "MSFT": 0.65, "GOOGL": 1.0},
    },
    "stress_test_results": {"2008_crisis": -0.35, "covid_crash": -0.22},
}


# ─── Schema tests ────────────────────────────────────────────────────


class TestRiskPreviewRequestSchema:
    def test_valid(self):
        r = RiskPreviewRequest(**VALID_BODY)
        assert r.capital == 50000.0
        assert r.risk_tolerance == 5
        assert r.strategy_name == "Tech Growth"
        assert "AAPL" in r.allocations

    def test_defaults(self):
        r = RiskPreviewRequest(allocations={"AAPL": 100}, capital=1000)
        assert r.risk_tolerance == 5
        assert r.strategy_name is None

    def test_capital_too_low(self):
        with pytest.raises(Exception):
            RiskPreviewRequest(allocations={"AAPL": 100}, capital=10)

    def test_capital_too_high(self):
        with pytest.raises(Exception):
            RiskPreviewRequest(allocations={"AAPL": 100}, capital=999_999_999)

    def test_empty_allocations(self):
        with pytest.raises(Exception):
            RiskPreviewRequest(allocations={}, capital=1000)

    def test_risk_tolerance_bounds(self):
        with pytest.raises(Exception):
            RiskPreviewRequest(allocations={"AAPL": 100}, capital=1000, risk_tolerance=0)
        with pytest.raises(Exception):
            RiskPreviewRequest(allocations={"AAPL": 100}, capital=1000, risk_tolerance=11)


# ─── Helper function tests ───────────────────────────────────────────


class TestRiskScoreLabel:
    def test_conservative(self):
        assert _risk_score_label(1) == "Conservative"
        assert _risk_score_label(3) == "Conservative"

    def test_moderate(self):
        assert _risk_score_label(4) == "Moderate"
        assert _risk_score_label(5) == "Moderate"

    def test_elevated(self):
        assert _risk_score_label(6) == "Elevated"
        assert _risk_score_label(7) == "Elevated"

    def test_aggressive(self):
        assert _risk_score_label(8) == "Aggressive"
        assert _risk_score_label(10) == "Aggressive"


class TestFindHighCorrelationPairs:
    def test_none_input(self):
        assert _find_high_correlation_pairs(None) == []

    def test_empty_dict(self):
        assert _find_high_correlation_pairs({}) == []

    def test_no_high_correlation(self):
        corr = {
            "AAPL": {"AAPL": 1.0, "TSLA": 0.3},
            "TSLA": {"AAPL": 0.3, "TSLA": 1.0},
        }
        assert _find_high_correlation_pairs(corr) == []

    def test_high_correlation_found(self):
        corr = {
            "AAPL": {"AAPL": 1.0, "MSFT": 0.92},
            "MSFT": {"AAPL": 0.92, "MSFT": 1.0},
        }
        result = _find_high_correlation_pairs(corr)
        assert len(result) == 1
        assert "0.92" in result[0]

    def test_negative_high_correlation(self):
        corr = {
            "SPY": {"SPY": 1.0, "SH": -0.95},
            "SH": {"SPY": -0.95, "SH": 1.0},
        }
        result = _find_high_correlation_pairs(corr)
        assert len(result) == 1

    def test_invalid_value_skipped(self):
        corr = {"A": {"A": 1.0, "B": "bad"}, "B": {"A": "bad", "B": 1.0}}
        assert _find_high_correlation_pairs(corr) == []

    def test_non_dict_row_skipped(self):
        corr = {"A": "not_a_dict"}
        assert _find_high_correlation_pairs(corr) == []


class TestBuildConcentrationWarnings:
    def test_few_positions_warning(self):
        warnings = _build_concentration_warnings({"AAPL": 0.5, "MSFT": 0.5}, None)
        assert any("Only 2" in w for w in warnings)

    def test_single_position(self):
        warnings = _build_concentration_warnings({"AAPL": 1.0}, None)
        assert any("Only 1" in w for w in warnings)
        assert any("40%" in w for w in warnings)

    def test_no_concentration_warning(self):
        holdings = {"A": 0.2, "B": 0.2, "C": 0.2, "D": 0.2, "E": 0.2}
        warnings = _build_concentration_warnings(holdings, None)
        assert not any("40%" in w for w in warnings)

    def test_high_concentration_named(self):
        holdings = {"AAPL": 0.6, "MSFT": 0.2, "GOOGL": 0.2}
        warnings = _build_concentration_warnings(holdings, None)
        assert any("AAPL" in w and "60%" in w for w in warnings)

    def test_correlated_pairs_warning(self):
        holdings = {"AAPL": 0.25, "MSFT": 0.25, "GOOGL": 0.25, "AMZN": 0.25}
        corr = {
            "AAPL": {"AAPL": 1.0, "MSFT": 0.92, "GOOGL": 0.5, "AMZN": 0.5},
            "MSFT": {"AAPL": 0.92, "MSFT": 1.0, "GOOGL": 0.5, "AMZN": 0.5},
            "GOOGL": {"AAPL": 0.5, "MSFT": 0.5, "GOOGL": 1.0, "AMZN": 0.5},
            "AMZN": {"AAPL": 0.5, "MSFT": 0.5, "GOOGL": 0.5, "AMZN": 1.0},
        }
        warnings = _build_concentration_warnings(holdings, corr)
        assert any("correlated" in w.lower() for w in warnings)


# ─── Endpoint integration tests ──────────────────────────────────────


class TestRiskPreviewEndpoint:
    @patch("src.agents.risk_manager.RiskManager")
    def test_success(self, MockRM, client):
        inst = MagicMock()
        inst.assess_portfolio.return_value = RISK_AGENT_RESULT
        MockRM.return_value = inst

        resp = client.post(f"{PREFIX}/risk-preview", json=VALID_BODY)
        assert resp.status_code == 200
        data = resp.json()
        assert data["risk_score"] == 6
        assert data["risk_label"] == "Elevated"
        assert data["strategy_name"] == "Tech Growth"
        assert data["position_count"] == 3
        assert "metrics" in data
        assert data["metrics"]["sharpe_ratio"] == 0.85
        assert "stress_tests" in data

    @patch("src.agents.risk_manager.RiskManager")
    def test_normalises_weights(self, MockRM, client):
        inst = MagicMock()
        inst.assess_portfolio.return_value = {"risk_score": 5}
        MockRM.return_value = inst

        body = {"allocations": {"AAPL": 60, "MSFT": 40}, "capital": 10000}
        resp = client.post(f"{PREFIX}/risk-preview", json=body)
        assert resp.status_code == 200
        call_kwargs = inst.assess_portfolio.call_args
        holdings = call_kwargs.kwargs.get("holdings") or call_kwargs[1].get("holdings")
        assert abs(sum(holdings.values()) - 1.0) < 1e-9

    @patch("src.agents.risk_manager.RiskManager")
    def test_zero_allocations_rejected(self, MockRM, client):
        body = {"allocations": {"AAPL": 0, "MSFT": 0}, "capital": 10000}
        resp = client.post(f"{PREFIX}/risk-preview", json=body)
        assert resp.status_code == 400
        assert "greater than 0" in resp.json()["message"]

    @patch("src.agents.risk_manager.RiskManager")
    def test_risk_agent_failure_returns_503(self, MockRM, client):
        inst = MagicMock()
        inst.assess_portfolio.side_effect = RuntimeError("Model unavailable")
        MockRM.return_value = inst

        resp = client.post(f"{PREFIX}/risk-preview", json=VALID_BODY)
        assert resp.status_code == 503
        assert "temporarily unavailable" in resp.json()["message"]

    @patch("src.agents.risk_manager.RiskManager")
    def test_missing_metrics_default_to_none(self, MockRM, client):
        inst = MagicMock()
        inst.assess_portfolio.return_value = {"risk_score": 3}
        MockRM.return_value = inst

        resp = client.post(f"{PREFIX}/risk-preview", json=VALID_BODY)
        assert resp.status_code == 200
        data = resp.json()
        assert data["metrics"]["portfolio_volatility"] is None
        assert data["metrics"]["sharpe_ratio"] is None
        assert data["stress_tests"] == {}
        assert data["recommendation"] == ""

    def test_missing_body_returns_422(self, client):
        resp = client.post(f"{PREFIX}/risk-preview", json={})
        assert resp.status_code == 422

    def test_invalid_capital_returns_422(self, client):
        body = {"allocations": {"AAPL": 100}, "capital": 5}
        resp = client.post(f"{PREFIX}/risk-preview", json=body)
        assert resp.status_code == 422

    @patch("src.agents.risk_manager.RiskManager")
    def test_single_position_diversification(self, MockRM, client):
        inst = MagicMock()
        inst.assess_portfolio.return_value = {"risk_score": 8}
        MockRM.return_value = inst

        body = {"allocations": {"AAPL": 100}, "capital": 10000}
        resp = client.post(f"{PREFIX}/risk-preview", json=body)
        assert resp.status_code == 200
        data = resp.json()
        assert data["diversification_score"] == 0
        assert data["position_count"] == 1

    @patch("src.agents.risk_manager.RiskManager")
    def test_well_diversified_score(self, MockRM, client):
        inst = MagicMock()
        inst.assess_portfolio.return_value = {"risk_score": 4}
        MockRM.return_value = inst

        body = {
            "allocations": {"A": 20, "B": 20, "C": 20, "D": 20, "E": 20},
            "capital": 10000,
        }
        resp = client.post(f"{PREFIX}/risk-preview", json=body)
        assert resp.status_code == 200
        assert resp.json()["diversification_score"] == 80
