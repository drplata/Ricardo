"""Tests for Phase 4 macro API endpoints — international, regime, providers."""

from unittest.mock import MagicMock, patch

import pytest
from fastapi.testclient import TestClient

# ── Fixtures ─────────────────────────────────────────────────────────


@pytest.fixture(autouse=True)
def _clear_macro_cache():
    """Flush the module-level TTL cache between tests to prevent bleed."""
    from src.api.routes.macro import _cache

    _cache.clear()
    yield
    _cache.clear()


@pytest.fixture
def client():
    """TestClient with auth bypass via FastAPI dependency_overrides."""
    from src.api.dependencies import get_current_user
    from src.api.main import app

    app.dependency_overrides[get_current_user] = lambda: {"id": 1, "user_id": 1}
    yield TestClient(app, raise_server_exceptions=False)
    app.dependency_overrides.pop(get_current_user, None)


# ── Helpers ──────────────────────────────────────────────────────────

SAMPLE_DBNOMICS_DASHBOARD = {
    "region": "eurozone",
    "indicators": {
        "ecb_rate": {
            "name": "ECB Main Refinancing Rate",
            "current": 4.25,
            "prev_month": 4.25,
            "prev_year": 3.75,
            "unit": "%",
            "frequency": "monthly",
            "last_date": "2026-02-01",
        },
        "eu_cpi": {
            "name": "Eurozone CPI YoY",
            "current": 2.8,
            "prev_month": 2.6,
            "prev_year": 3.1,
            "unit": "%",
            "frequency": "monthly",
            "last_date": "2026-01-01",
        },
    },
    "signals": [],
}

SAMPLE_MACRO_SNAPSHOT = {
    "yield_spread": 0.3,
    "inflation": 3.2,
    "fed_rate": 4.5,
    "vix": 22.0,
    "credit_spread": 4.1,
    "recession_probability": 35,
    "unemployment": 3.9,
}


# ── /macro/international ─────────────────────────────────────────────

# DBnomicsClient is imported via deferred import inside the handler,
# so we must patch at the source module with create=True.
_DBNOMICS_PATCH = "src.services.dbnomics_client.DBnomicsClient"
_MACRO_SVC_PATCH = "src.services.macro_data_service.MacroDataService"


class TestInternationalEndpoint:
    def test_returns_200(self, client):
        with patch(_DBNOMICS_PATCH, create=True) as MockClient:
            inst = MockClient.return_value
            inst.get_economic_dashboard = MagicMock(return_value=SAMPLE_DBNOMICS_DASHBOARD)

            resp = client.get("/api/v1/macro/international?region=eurozone")

        assert resp.status_code == 200
        data = resp.json()
        assert data["region"] == "eurozone"
        assert "indicators" in data
        assert "last_updated" in data

    def test_default_region_is_eurozone(self, client):
        with patch(_DBNOMICS_PATCH, create=True) as MockClient:
            inst = MockClient.return_value
            inst.get_economic_dashboard = MagicMock(return_value=SAMPLE_DBNOMICS_DASHBOARD)

            resp = client.get("/api/v1/macro/international")

        assert resp.status_code == 200
        assert resp.json()["region"] == "eurozone"

    def test_invalid_region_returns_400(self, client):
        """Unknown region key returns 400 — validated server-side."""
        resp = client.get("/api/v1/macro/international?region=mars")
        assert resp.status_code == 400

    def test_handles_dbnomics_error(self, client):
        with patch(_DBNOMICS_PATCH, create=True) as MockClient:
            inst = MockClient.return_value
            inst.get_economic_dashboard = MagicMock(side_effect=Exception("API down"))

            resp = client.get("/api/v1/macro/international?region=eurozone")

        assert resp.status_code == 500

    def test_serialises_indicator_fields(self, client):
        with patch(_DBNOMICS_PATCH, create=True) as MockClient:
            inst = MockClient.return_value
            inst.get_economic_dashboard = MagicMock(return_value=SAMPLE_DBNOMICS_DASHBOARD)

            resp = client.get("/api/v1/macro/international?region=eurozone")

        data = resp.json()
        indicators = data.get("indicators", {})
        if indicators:
            first = next(iter(indicators.values()))
            # Should have value/date aliases for frontend compatibility
            assert "value" in first or "current" in first
            assert "name" in first


# ── /macro/regime ────────────────────────────────────────────────────


class TestRegimeEndpoint:
    def test_returns_200(self, client):
        with patch(_MACRO_SVC_PATCH, create=True) as MockSvc:
            inst = MockSvc.return_value
            inst.get_macro_snapshot = MagicMock(return_value=SAMPLE_MACRO_SNAPSHOT)

            resp = client.get("/api/v1/macro/regime")

        assert resp.status_code == 200
        data = resp.json()
        assert data["regime"] in ("bull", "bear", "neutral")
        assert isinstance(data["signals"], list)
        assert "snapshot" in data
        assert "last_updated" in data

    def test_bull_regime_classification(self, client):
        calm_snapshot = {
            "yield_spread": 1.5,
            "inflation": 2.0,
            "fed_rate": 3.0,
            "vix": 14.0,
            "credit_spread": 3.0,
            "recession_probability": 10,
            "unemployment": 3.5,
        }
        with patch(_MACRO_SVC_PATCH, create=True) as MockSvc:
            inst = MockSvc.return_value
            inst.get_macro_snapshot = MagicMock(return_value=calm_snapshot)

            resp = client.get("/api/v1/macro/regime")

        assert resp.status_code == 200
        assert resp.json()["regime"] == "bull"

    def test_bear_regime_classification(self, client):
        stressed_snapshot = {
            "yield_spread": -0.5,
            "inflation": 5.0,
            "fed_rate": 5.5,
            "vix": 35.0,
            "credit_spread": 6.0,
            "recession_probability": 70,
            "unemployment": 5.0,
        }
        with patch(_MACRO_SVC_PATCH, create=True) as MockSvc:
            inst = MockSvc.return_value
            inst.get_macro_snapshot = MagicMock(return_value=stressed_snapshot)

            resp = client.get("/api/v1/macro/regime")

        assert resp.status_code == 200
        assert resp.json()["regime"] == "bear"

    def test_signals_contain_required_fields(self, client):
        with patch(_MACRO_SVC_PATCH, create=True) as MockSvc:
            inst = MockSvc.return_value
            inst.get_macro_snapshot = MagicMock(return_value=SAMPLE_MACRO_SNAPSHOT)

            resp = client.get("/api/v1/macro/regime")

        signals = resp.json()["signals"]
        for s in signals:
            assert "indicator" in s
            assert "signal" in s
            assert "detail" in s


# ── /macro/providers ─────────────────────────────────────────────────


class TestProvidersEndpoint:
    def test_returns_200(self, client):
        mock_status = {"fred": "healthy", "dbnomics": "healthy"}
        with patch(_MACRO_SVC_PATCH, create=True) as MockSvc:
            inst = MockSvc.return_value
            inst.get_provider_status = MagicMock(return_value=mock_status)

            resp = client.get("/api/v1/macro/providers")

        assert resp.status_code == 200
        data = resp.json()
        assert "fred" in data
        assert "dbnomics" in data
        assert data["fred"] == "healthy"
        assert data["dbnomics"] == "healthy"

    def test_fred_unhealthy_on_error(self, client):
        mock_status = {"fred": "unhealthy", "dbnomics": "healthy"}
        with patch(_MACRO_SVC_PATCH, create=True) as MockSvc:
            inst = MockSvc.return_value
            inst.get_provider_status = MagicMock(return_value=mock_status)

            resp = client.get("/api/v1/macro/providers")

        assert resp.status_code == 200
        assert resp.json()["fred"] == "unhealthy"


# ── _classify_regime unit tests ──────────────────────────────────────


class TestClassifyRegime:
    def _classify(self, snap):
        from src.api.routes.macro import _classify_regime

        return _classify_regime(snap)

    def test_high_vix_and_inverted_curve_is_bear(self):
        regime, signals = self._classify(
            {
                "vix": 35,
                "yield_spread": -0.5,
                "recession_probability": 60,
                "credit_spread": 6.0,
            }
        )
        assert regime == "bear"
        assert len(signals) >= 2

    def test_calm_market_is_bull(self):
        regime, signals = self._classify(
            {
                "vix": 13,
                "yield_spread": 1.5,
                "recession_probability": 10,
                "credit_spread": 3.0,
            }
        )
        assert regime == "bull"

    def test_mixed_signals_is_neutral(self):
        regime, signals = self._classify(
            {
                "vix": 25,
                "yield_spread": 0.5,
                "recession_probability": 30,
                "credit_spread": 4.5,
            }
        )
        assert regime == "neutral"

    def test_recession_probability_above_50_is_bear(self):
        regime, _ = self._classify(
            {
                "vix": 20,
                "yield_spread": 0.3,
                "recession_probability": 55,
                "credit_spread": 4.0,
            }
        )
        assert regime == "bear"

    def test_empty_snapshot_uses_defaults(self):
        regime, signals = self._classify({})
        # With all defaults (vix=20, spread=0.5, prob=0, credit=4.0)
        assert regime in ("bull", "neutral")

    def test_signals_include_vix_indicator(self):
        _, signals = self._classify(
            {"vix": 35, "yield_spread": 0.5, "recession_probability": 20, "credit_spread": 4.0}
        )
        indicator_names = [s["indicator"] for s in signals]
        assert "VIX" in indicator_names

    def test_signals_include_yield_curve(self):
        _, signals = self._classify(
            {"vix": 20, "yield_spread": -0.5, "recession_probability": 20, "credit_spread": 4.0}
        )
        indicator_names = [s["indicator"] for s in signals]
        assert "Yield Curve" in indicator_names

    def test_signals_include_credit_indicator(self):
        _, signals = self._classify(
            {"vix": 20, "yield_spread": 0.5, "recession_probability": 20, "credit_spread": 6.0}
        )
        indicator_names = [s["indicator"] for s in signals]
        assert "Credit" in indicator_names
