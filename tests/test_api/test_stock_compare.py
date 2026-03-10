"""
Tests for Stock Comparison API Routes

Tests the /market/compare endpoint including:
- Validation (min/max symbols, period values)
- Parallel data fetching (profiles, metrics, prices)
- Price normalisation (base=100)
- Caching behaviour
- Error handling / edge cases

Updated to use centralized TTLCache API (Phase B removed the old
_get_cached / _set_cache private helpers).
"""

from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient

from src.api.routes.stock_compare import (
    _cache,
    _extract_metrics,
    _extract_profile,
    _normalise_prices,
    _period_to_dates,
    _safe_float,
    _safe_str,
    router,
)
from src.core.memory_cache import TTLCache

# ── Fixtures ─────────────────────────────────────────────────────────────────


@pytest.fixture
def app():
    """Create a test FastAPI app with the stock_compare router."""
    test_app = FastAPI()
    test_app.include_router(router, prefix="/api/v1")
    return test_app


@pytest.fixture
def client(app):
    return TestClient(app)


@pytest.fixture
def mock_user():
    """Mock authenticated user for dependency override."""
    return {"id": 1, "email": "test@example.com"}


@pytest.fixture
def auth_client(app, mock_user):
    """Client with authentication dependency overridden."""
    from src.api.dependencies import get_current_user

    app.dependency_overrides[get_current_user] = lambda: mock_user
    yield TestClient(app)
    app.dependency_overrides.clear()


# ── Sample data ──────────────────────────────────────────────────────────────

SAMPLE_PROFILE_AAPL = {
    "symbol": "AAPL",
    "companyName": "Apple Inc.",
    "sector": "Technology",
    "industry": "Consumer Electronics",
    "country": "US",
    "exchangeShortName": "NASDAQ",
    "mktCap": 2.8e12,
    "price": 268.75,
    "beta": 1.24,
    "volAvg": 65_000_000,
    "description": "Apple designs consumer electronics." * 5,
    "image": "https://example.com/aapl.png",
}

SAMPLE_PROFILE_MSFT = {
    "symbol": "MSFT",
    "companyName": "Microsoft Corp.",
    "sector": "Technology",
    "industry": "Software",
    "country": "US",
    "exchangeShortName": "NASDAQ",
    "mktCap": 3.1e12,
    "price": 420.50,
    "beta": 0.92,
    "volAvg": 30_000_000,
    "description": "Microsoft develops software.",
    "image": "https://example.com/msft.png",
}

SAMPLE_METRICS_AAPL = [
    {
        "peRatio": 28.5,
        "pbRatio": 35.2,
        "debtToEquity": 1.8,
        "currentRatio": 1.05,
        "roe": 0.15,
        "dividendYield": 0.005,
        "revenuePerShare": 25.0,
        "netIncomePerShare": 6.5,
        "freeCashFlowPerShare": 7.2,
        "earningsYield": 0.035,
        "enterpriseValueOverEBITDA": 22.0,
        "priceToSalesRatio": 7.5,
        "marketCap": 2.8e12,
        "date": "2025-09-30",
    }
]

SAMPLE_METRICS_MSFT = [
    {
        "peRatio": 35.0,
        "pbRatio": 12.0,
        "debtToEquity": 0.45,
        "currentRatio": 1.77,
        "roe": 0.38,
        "dividendYield": 0.008,
        "revenuePerShare": 30.0,
        "netIncomePerShare": 12.0,
        "freeCashFlowPerShare": 10.5,
        "earningsYield": 0.028,
        "enterpriseValueOverEBITDA": 26.0,
        "priceToSalesRatio": 13.0,
        "marketCap": 3.1e12,
        "date": "2025-06-30",
    }
]

SAMPLE_PRICES_AAPL = [
    {"date": "2025-01-02", "close": 200.0, "volume": 50_000_000},
    {"date": "2025-06-15", "close": 240.0, "volume": 45_000_000},
    {"date": "2025-12-31", "close": 268.75, "volume": 60_000_000},
]

SAMPLE_PRICES_MSFT = [
    {"date": "2025-01-02", "close": 350.0, "volume": 25_000_000},
    {"date": "2025-06-15", "close": 400.0, "volume": 28_000_000},
    {"date": "2025-12-31", "close": 420.50, "volume": 30_000_000},
]


# ── Unit tests: helper functions ─────────────────────────────────────────────


class TestSafeFloat:
    def test_normal_value(self):
        assert _safe_float(42.5) == 42.5

    def test_none_returns_default(self):
        assert _safe_float(None) == 0.0

    def test_nan_returns_default(self):
        assert _safe_float(float("nan")) == 0.0

    def test_inf_returns_default(self):
        assert _safe_float(float("inf")) == 0.0

    def test_string_number(self):
        assert _safe_float("123.45") == 123.45

    def test_invalid_string(self):
        assert _safe_float("abc") == 0.0

    def test_custom_default(self):
        assert _safe_float(None, default=99.0) == 99.0


class TestSafeStr:
    def test_normal(self):
        assert _safe_str("hello") == "hello"

    def test_none_returns_default(self):
        assert _safe_str(None) == ""

    def test_number_to_str(self):
        assert _safe_str(42) == "42"


class TestPeriodToDates:
    def test_1y_returns_valid_dates(self):
        from_date, to_date = _period_to_dates("1Y")
        assert len(from_date) == 10  # YYYY-MM-DD
        assert len(to_date) == 10

    def test_unknown_period_defaults_to_1y(self):
        from_date, to_date = _period_to_dates("UNKNOWN")
        from_1y, to_1y = _period_to_dates("1Y")
        assert from_date == from_1y

    def test_3m_period(self):
        from_date, to_date = _period_to_dates("3M")
        from datetime import datetime

        f = datetime.strptime(from_date, "%Y-%m-%d")
        t = datetime.strptime(to_date, "%Y-%m-%d")
        diff = (t - f).days
        assert 85 <= diff <= 95  # roughly 90 days


class TestExtractProfile:
    def test_extracts_fields(self):
        result = _extract_profile(SAMPLE_PROFILE_AAPL)
        assert result["symbol"] == "AAPL"
        assert result["companyName"] == "Apple Inc."
        assert result["sector"] == "Technology"
        assert result["mktCap"] == 2.8e12
        assert result["price"] == 268.75

    def test_truncates_description(self):
        long = {"description": "A" * 500}
        result = _extract_profile(long)
        assert len(result["description"]) <= 300

    def test_none_profile(self):
        assert _extract_profile(None) == {}

    def test_empty_profile(self):
        result = _extract_profile({})
        assert result["symbol"] == ""
        assert result["mktCap"] == 0.0


class TestExtractMetrics:
    def test_extracts_latest_metrics(self):
        result = _extract_metrics(SAMPLE_METRICS_AAPL)
        assert result["peRatio"] == 28.5
        assert result["roe"] == 0.15
        assert result["period"] == "2025-09-30"

    def test_empty_list(self):
        assert _extract_metrics([]) == {}

    def test_ev_ebitda_fallback(self):
        """Tests fallback from enterpriseValueOverEBITDA to evToEBITDA."""
        metrics = [{"evToEBITDA": 18.5}]
        result = _extract_metrics(metrics)
        assert result["evToEBITDA"] == 18.5


class TestNormalisePrices:
    def test_normalises_to_base_100(self):
        raw = {"AAPL": SAMPLE_PRICES_AAPL}
        result = _normalise_prices(raw)
        assert "AAPL" in result
        # First point should be normalised = 100
        assert result["AAPL"][0]["normalised"] == 100.0
        # Last point should reflect price increase
        last = result["AAPL"][-1]
        expected = round((268.75 / 200.0) * 100, 2)
        assert last["normalised"] == expected

    def test_empty_prices(self):
        result = _normalise_prices({"AAPL": []})
        assert result["AAPL"] == []

    def test_zero_base_price(self):
        """Handles edge case where first close is 0."""
        raw = {
            "TEST": [
                {"date": "2025-01-01", "close": 0, "volume": 100},
                {"date": "2025-01-02", "close": 10, "volume": 100},
            ]
        }
        result = _normalise_prices(raw)
        # Should not crash — base defaults to 1.0
        assert result["TEST"][0]["normalised"] == 0.0
        assert result["TEST"][1]["normalised"] == 1000.0

    def test_sorts_chronologically(self):
        """FMP returns newest-first; normalisation should sort oldest-first."""
        raw = {
            "AAPL": [
                {"date": "2025-12-31", "close": 268.75, "volume": 60_000_000},
                {"date": "2025-01-02", "close": 200.0, "volume": 50_000_000},
            ]
        }
        result = _normalise_prices(raw)
        assert result["AAPL"][0]["date"] == "2025-01-02"
        assert result["AAPL"][-1]["date"] == "2025-12-31"

    def test_multiple_symbols(self):
        raw = {
            "AAPL": SAMPLE_PRICES_AAPL,
            "MSFT": SAMPLE_PRICES_MSFT,
        }
        result = _normalise_prices(raw)
        assert "AAPL" in result
        assert "MSFT" in result
        # Both should start at base=100
        assert result["AAPL"][0]["normalised"] == 100.0
        assert result["MSFT"][0]["normalised"] == 100.0


# ── Route tests ──────────────────────────────────────────────────────────────


class TestCompareRoute:
    """Tests for GET /market/compare endpoint."""

    def setup_method(self):
        _cache.clear()

    def _mock_fmp(self):
        """Set up mock FMP client returning sample data."""
        mock = MagicMock()

        def mock_profile(symbol):
            if symbol == "AAPL":
                return SAMPLE_PROFILE_AAPL
            if symbol == "MSFT":
                return SAMPLE_PROFILE_MSFT
            return None

        def mock_metrics(symbol, period="annual", limit=1):
            if symbol == "AAPL":
                return SAMPLE_METRICS_AAPL
            if symbol == "MSFT":
                return SAMPLE_METRICS_MSFT
            return []

        def mock_prices(symbol, from_date=None, to_date=None):
            if symbol == "AAPL":
                return SAMPLE_PRICES_AAPL
            if symbol == "MSFT":
                return SAMPLE_PRICES_MSFT
            return []

        mock.get_profile = MagicMock(side_effect=mock_profile)
        mock.get_key_metrics = MagicMock(side_effect=mock_metrics)
        mock.get_historical_prices = MagicMock(side_effect=mock_prices)
        return mock

    @patch("src.api.routes.stock_compare._fmp")
    def test_compare_two_stocks(self, mock_fmp_mod, auth_client):
        fmp = self._mock_fmp()
        mock_fmp_mod.get_profile = fmp.get_profile
        mock_fmp_mod.get_key_metrics = fmp.get_key_metrics
        mock_fmp_mod.get_historical_prices = fmp.get_historical_prices

        resp = auth_client.get("/api/v1/market/compare?symbols=AAPL,MSFT&period=1Y")
        assert resp.status_code == 200
        data = resp.json()
        assert data["symbols"] == ["AAPL", "MSFT"]
        assert data["count"] == 2
        assert len(data["stocks"]) == 2

        # Verify AAPL stock data
        aapl = next(s for s in data["stocks"] if s["symbol"] == "AAPL")
        assert aapl["profile"]["companyName"] == "Apple Inc."
        assert aapl["metrics"]["peRatio"] == 28.5
        assert len(aapl["prices"]) == 3

    @patch("src.api.routes.stock_compare._fmp")
    def test_period_return_calculated(self, mock_fmp_mod, auth_client):
        fmp = self._mock_fmp()
        mock_fmp_mod.get_profile = fmp.get_profile
        mock_fmp_mod.get_key_metrics = fmp.get_key_metrics
        mock_fmp_mod.get_historical_prices = fmp.get_historical_prices

        resp = auth_client.get("/api/v1/market/compare?symbols=AAPL,MSFT")
        data = resp.json()

        aapl = next(s for s in data["stocks"] if s["symbol"] == "AAPL")
        # AAPL: 200 → 268.75 = +34.375%
        expected = round(((268.75 - 200.0) / 200.0) * 100, 2)
        assert aapl["periodReturn"] == expected

    def test_too_few_symbols(self, auth_client):
        resp = auth_client.get("/api/v1/market/compare?symbols=AAPL")
        assert resp.status_code == 400
        assert "At least 2" in resp.json()["detail"]

    def test_too_many_symbols(self, auth_client):
        resp = auth_client.get("/api/v1/market/compare?symbols=AAPL,MSFT,GOOGL,AMZN,NVDA,META")
        assert resp.status_code == 400
        assert "Maximum 5" in resp.json()["detail"]

    def test_invalid_period(self, auth_client):
        resp = auth_client.get("/api/v1/market/compare?symbols=AAPL,MSFT&period=99Y")
        assert resp.status_code == 400
        assert "Invalid period" in resp.json()["detail"]

    def test_deduplicates_symbols(self, auth_client):
        """Duplicate symbols should be deduplicated."""
        # Will fail with "At least 2" since AAPL,AAPL deduplicates to just AAPL
        resp = auth_client.get("/api/v1/market/compare?symbols=AAPL,AAPL")
        assert resp.status_code == 400
        assert "At least 2" in resp.json()["detail"]

    def test_missing_symbols_param(self, auth_client):
        resp = auth_client.get("/api/v1/market/compare")
        assert resp.status_code == 422  # FastAPI validation error

    def test_returns_cached_data(self, auth_client):
        # Pre-populate cache with the key the route will generate
        key = TTLCache.make_key("compare", symbols="AAPL,MSFT", period="1Y")
        cached_data = {"symbols": ["AAPL", "MSFT"], "stocks": [], "count": 0}
        _cache.set(key, cached_data)

        resp = auth_client.get("/api/v1/market/compare?symbols=AAPL,MSFT")
        assert resp.status_code == 200
        assert resp.json() == cached_data

    @patch("src.api.routes.stock_compare._fmp")
    def test_normalised_prices_in_response(self, mock_fmp_mod, auth_client):
        fmp = self._mock_fmp()
        mock_fmp_mod.get_profile = fmp.get_profile
        mock_fmp_mod.get_key_metrics = fmp.get_key_metrics
        mock_fmp_mod.get_historical_prices = fmp.get_historical_prices

        resp = auth_client.get("/api/v1/market/compare?symbols=AAPL,MSFT&period=1Y")
        data = resp.json()

        aapl = next(s for s in data["stocks"] if s["symbol"] == "AAPL")
        prices = aapl["prices"]
        assert prices[0]["normalised"] == 100.0  # base=100

    @patch("src.api.routes.stock_compare._fmp")
    def test_period_3m(self, mock_fmp_mod, auth_client):
        fmp = self._mock_fmp()
        mock_fmp_mod.get_profile = fmp.get_profile
        mock_fmp_mod.get_key_metrics = fmp.get_key_metrics
        mock_fmp_mod.get_historical_prices = fmp.get_historical_prices

        resp = auth_client.get("/api/v1/market/compare?symbols=AAPL,MSFT&period=3M")
        data = resp.json()
        assert data["period"] == "3M"

    @patch("src.api.routes.stock_compare._fmp")
    def test_uppercase_normalisation(self, mock_fmp_mod, auth_client):
        """Lowercase symbols should be uppercased."""
        fmp = self._mock_fmp()
        mock_fmp_mod.get_profile = fmp.get_profile
        mock_fmp_mod.get_key_metrics = fmp.get_key_metrics
        mock_fmp_mod.get_historical_prices = fmp.get_historical_prices

        resp = auth_client.get("/api/v1/market/compare?symbols=aapl,msft")
        data = resp.json()
        assert data["symbols"] == ["AAPL", "MSFT"]

    def test_requires_authentication(self, client):
        """Unauthenticated requests should fail."""
        resp = client.get("/api/v1/market/compare?symbols=AAPL,MSFT")
        # Depends on how get_current_user handles missing auth — typically 401 or 403
        assert resp.status_code in (401, 403, 422)

    @patch("src.api.routes.stock_compare._fmp")
    def test_handles_partial_data_gracefully(self, mock_fmp_mod, auth_client):
        """If one symbol has no data, it should still return with empty fields."""

        def mock_profile(symbol):
            if symbol == "AAPL":
                return SAMPLE_PROFILE_AAPL
            return None  # UNKNOWN has no profile

        def mock_metrics(symbol, period="annual", limit=1):
            if symbol == "AAPL":
                return SAMPLE_METRICS_AAPL
            return []

        def mock_prices(symbol, from_date=None, to_date=None):
            if symbol == "AAPL":
                return SAMPLE_PRICES_AAPL
            return []

        mock_fmp_mod.get_profile = MagicMock(side_effect=mock_profile)
        mock_fmp_mod.get_key_metrics = MagicMock(side_effect=mock_metrics)
        mock_fmp_mod.get_historical_prices = MagicMock(side_effect=mock_prices)

        resp = auth_client.get("/api/v1/market/compare?symbols=AAPL,UNKNOWN")
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 2
        unknown = next(s for s in data["stocks"] if s["symbol"] == "UNKNOWN")
        assert unknown["profile"] == {}
        assert unknown["metrics"] == {}
        assert unknown["prices"] == []

    def teardown_method(self):
        _cache.clear()
