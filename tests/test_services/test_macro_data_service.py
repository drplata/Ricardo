"""
Tests for MacroDataService — Unified macro data interface.

All FRED / DBnomics calls are mocked at the service boundary.
"""

from __future__ import annotations

from datetime import datetime
from unittest.mock import MagicMock

import pandas as pd
import pytest

# Clear module-level cache between tests
import src.services.macro_data_service as mds_module
from src.services.macro_data_service import MacroDataService


@pytest.fixture(autouse=True)
def _clear_cache():
    """Reset module-level TTL cache between tests."""
    mds_module._cache.clear()
    yield
    mds_module._cache.clear()


def _mock_fred(series_data: dict[str, list] | None = None):
    """Create a mock FREDClient."""
    fred = MagicMock()

    def get_series(series_id, start_date=None, end_date=None, frequency=None):
        if series_data and series_id in series_data:
            values = series_data[series_id]
            dates = pd.date_range("2024-01-01", periods=len(values), freq="ME")
            return pd.Series(values, index=dates, name=series_id)
        return pd.Series(name=series_id, dtype=float)

    fred.get_series = MagicMock(side_effect=get_series)
    return fred


def _mock_dbnomics(series_data: dict[str, list] | None = None):
    """Create a mock DBnomicsClient."""
    dbn = MagicMock()

    def get_series(key, start_date=None, end_date=None):
        if series_data and key in series_data:
            values = series_data[key]
            dates = pd.date_range("2024-01-01", periods=len(values), freq="ME")
            return pd.Series(values, index=dates, name=key)
        return pd.Series(name=key, dtype=float)

    dbn.get_series = MagicMock(side_effect=get_series)
    dbn.get_provider_status.return_value = {"status": "healthy"}
    return dbn


def _make_service(fred_data=None, dbn_data=None):
    """Create a MacroDataService with mocked providers."""
    svc = MacroDataService()
    svc._fred = _mock_fred(fred_data)
    svc._dbnomics = _mock_dbnomics(dbn_data)
    return svc


# ─── get_risk_free_rate ────────────────────────────────────────────────────


class TestGetRiskFreeRate:
    def test_returns_fred_value_as_decimal(self):
        svc = _make_service(fred_data={"DGS10": [4.3]})
        rate = svc.get_risk_free_rate("US")
        assert rate == pytest.approx(0.043)

    def test_already_decimal_not_double_divided(self):
        svc = _make_service(fred_data={"DGS10": [0.043]})
        rate = svc.get_risk_free_rate("US")
        # Value ≤ 1.0, so not divided by 100
        assert rate == pytest.approx(0.043)

    def test_dbnomics_fallback_for_eu(self):
        svc = _make_service(dbn_data={"ECB_RATE": [3.75]})
        rate = svc.get_risk_free_rate("EU")
        assert rate == pytest.approx(0.0375)

    def test_falls_back_to_constant(self):
        svc = _make_service()  # No data → empty series
        rate = svc.get_risk_free_rate("US")
        # Should return RISK_FREE_RATE from constants
        assert isinstance(rate, float)
        assert rate > 0

    def test_caching(self):
        svc = _make_service(fred_data={"DGS10": [4.3]})
        svc.get_risk_free_rate("US")
        svc.get_risk_free_rate("US")
        # FRED called only once (second call cached)
        assert svc._fred.get_series.call_count == 1


# ─── get_inflation_rate ────────────────────────────────────────────────────


class TestGetInflationRate:
    def test_us_cpi_yoy_computation(self):
        # 13 monthly values: index goes from 300 to 312 (+4%)
        values = [300.0 + i for i in range(13)]
        svc = _make_service(fred_data={"CPIAUCSL": values})
        rate = svc.get_inflation_rate("US")
        # (312 - 300) / 300 = 0.04
        assert rate == pytest.approx(0.04)

    def test_eu_cpi_dbnomics(self):
        svc = _make_service(dbn_data={"EU_CPI": [2.5]})
        rate = svc.get_inflation_rate("EU")
        assert rate == pytest.approx(0.025)

    def test_fallback(self):
        svc = _make_service()
        rate = svc.get_inflation_rate("US")
        assert rate == pytest.approx(0.025)


# ─── get_yield_curve_spread ────────────────────────────────────────────────


class TestGetYieldCurveSpread:
    def test_fred_direct(self):
        svc = _make_service(fred_data={"T10Y2Y": [-0.5]})
        spread = svc.get_yield_curve_spread()
        assert spread == pytest.approx(-0.5)

    def test_dbnomics_fallback_computation(self):
        svc = _make_service(
            dbn_data={
                "IMF/IFS/M.US.FIGB_PA": [4.3],
                "OECD/MEI/USA.IRSTCI01.ST.M": [3.8],
            }
        )
        # FRED fails → compute from DBnomics 10Y - 2Y
        svc._fred.get_series.side_effect = Exception("FRED down")
        spread = svc.get_yield_curve_spread()
        assert spread == pytest.approx(0.5)

    def test_fallback_to_zero(self):
        svc = _make_service()
        svc._fred.get_series.side_effect = Exception("down")
        spread = svc.get_yield_curve_spread()
        assert spread == 0.0


# ─── get_vix ───────────────────────────────────────────────────────────────


class TestGetVix:
    def test_returns_fred_vix(self):
        svc = _make_service(fred_data={"VIXCLS": [22.5]})
        assert svc.get_vix() == pytest.approx(22.5)

    def test_fallback(self):
        svc = _make_service()
        svc._fred.get_series.side_effect = Exception("fail")
        assert svc.get_vix() == pytest.approx(20.0)


# ─── get_credit_spread ─────────────────────────────────────────────────────


class TestGetCreditSpread:
    def test_returns_spread(self):
        svc = _make_service(fred_data={"BAMLH0A0HYM2": [3.8]})
        assert svc.get_credit_spread() == pytest.approx(3.8)

    def test_fallback(self):
        svc = _make_service()
        svc._fred.get_series.side_effect = Exception("fail")
        assert svc.get_credit_spread() == pytest.approx(4.0)


# ─── get_unemployment_rate ─────────────────────────────────────────────────


class TestGetUnemploymentRate:
    def test_returns_rate(self):
        svc = _make_service(fred_data={"UNRATE": [3.7]})
        assert svc.get_unemployment_rate("US") == pytest.approx(3.7)

    def test_fallback(self):
        svc = _make_service()
        assert svc.get_unemployment_rate("US") == pytest.approx(4.0)


# ─── get_recession_probability ─────────────────────────────────────────────


class TestGetRecessionProbability:
    def test_all_signals_triggered(self):
        """All 5 signals active → score = 100."""
        fred_data = {
            "T10Y2Y": [-0.5],  # inverted → +30
            "VIXCLS": [35.0],  # > 30 → +15
            "BAMLH0A0HYM2": [6.0],  # > 5 → +15
            # UNRATE: rising → +20 (needs 13+ values)
            "UNRATE": [3.5] * 12 + [4.0],
        }
        svc = _make_service(fred_data=fred_data, dbn_data={"OECD_CLI_US": [97.0]})
        prob = svc.get_recession_probability()
        assert prob == pytest.approx(100.0)

    def test_no_signals_triggered(self):
        fred_data = {
            "T10Y2Y": [1.5],  # positive → no points
            "VIXCLS": [15.0],  # < 30 → no points
            "BAMLH0A0HYM2": [3.0],  # < 5 → no points
            "UNRATE": [4.0] * 12 + [3.8],  # declining → no points
        }
        svc = _make_service(fred_data=fred_data, dbn_data={"OECD_CLI_US": [101.0]})
        prob = svc.get_recession_probability()
        assert prob == 0.0

    def test_partial_signals(self):
        fred_data = {
            "T10Y2Y": [-0.2],  # inverted → +30
            "VIXCLS": [20.0],  # no trigger
            "BAMLH0A0HYM2": [3.5],  # no trigger
        }
        svc = _make_service(fred_data=fred_data)
        svc._fred.get_series = MagicMock(
            side_effect=lambda sid, **kw: pd.Series(
                [-0.2]
                if sid == "T10Y2Y"
                else [20.0]
                if sid == "VIXCLS"
                else [3.5]
                if sid == "BAMLH0A0HYM2"
                else [],
                index=pd.date_range("2024-01-01", periods=1, freq="ME")
                if sid in ("T10Y2Y", "VIXCLS", "BAMLH0A0HYM2")
                else pd.DatetimeIndex([]),
                dtype=float,
            )
        )
        prob = svc.get_recession_probability()
        assert 0 < prob <= 100


# ─── get_macro_snapshot ────────────────────────────────────────────────────


class TestGetMacroSnapshot:
    def test_returns_all_keys(self):
        svc = _make_service(
            fred_data={
                "DGS10": [4.0],
                "T10Y2Y": [0.5],
                "VIXCLS": [18.0],
                "BAMLH0A0HYM2": [3.5],
                "UNRATE": [3.7],
                "CPIAUCSL": [300.0 + i for i in range(13)],
            }
        )
        snap = svc.get_macro_snapshot()
        expected_keys = {
            "risk_free_rate",
            "inflation",
            "yield_spread",
            "vix",
            "credit_spread",
            "unemployment",
            "recession_probability",
        }
        assert set(snap.keys()) == expected_keys

    def test_all_values_are_floats(self):
        svc = _make_service(fred_data={"DGS10": [4.0], "VIXCLS": [20.0]})
        snap = svc.get_macro_snapshot()
        for key, value in snap.items():
            assert isinstance(value, float), f"{key} is not float: {type(value)}"


# ─── get_dynamic_wacc ──────────────────────────────────────────────────────


class TestGetDynamicWacc:
    def test_basic_computation(self):
        svc = _make_service(fred_data={"DGS10": [4.0], "BAMLH0A0HYM2": [3.5]})
        wacc = svc.get_dynamic_wacc(beta=1.0, equity_risk_premium=0.055)
        # Rf = 0.04, Cost_equity = 0.04 + 1.0*0.055 = 0.095
        # Cost_debt = 0.04 + 3.5/100 = 0.075
        # WACC = 0.7*0.095 + 0.3*0.075*(1-0.21) = 0.0665 + 0.01778 = 0.08428
        assert 0.01 < wacc < 0.30

    def test_explicit_cost_of_debt(self):
        svc = _make_service(fred_data={"DGS10": [4.0]})
        wacc = svc.get_dynamic_wacc(cost_of_debt=0.06)
        assert 0.01 < wacc < 0.30

    def test_insane_wacc_falls_back(self):
        svc = _make_service()
        svc._fred.get_series.side_effect = Exception("fail")
        wacc = svc.get_dynamic_wacc()
        # Falls back to DEFAULT_WACC
        assert isinstance(wacc, float)
        assert wacc > 0


# ─── get_dynamic_growth_rate ───────────────────────────────────────────────


class TestGetDynamicGrowthRate:
    def test_basic(self):
        # Inflation = 3%, real GDP growth (US) = 2% → 5%
        values = [300.0 + i * 0.5 for i in range(13)]
        svc = _make_service(fred_data={"CPIAUCSL": values})
        growth = svc.get_dynamic_growth_rate("US")
        assert 0.005 < growth < 0.08

    def test_fallback(self):
        svc = _make_service()
        svc._fred.get_series.side_effect = Exception("fail")
        growth = svc.get_dynamic_growth_rate()
        assert isinstance(growth, float)
        assert growth > 0


# ─── get_historical_rate ───────────────────────────────────────────────────


class TestGetHistoricalRate:
    def test_fred_primary(self):
        svc = _make_service(fred_data={"DFF": [4.5, 4.6, 4.7]})
        start = datetime(2024, 1, 1)
        end = datetime(2024, 12, 31)
        result = svc.get_historical_rate("DFF", start, end)
        assert not result.empty

    def test_dbnomics_fallback(self):
        svc = _make_service(dbn_data={"IMF/IFS/M.US.FPOLM_PA": [4.5, 4.6]})
        svc._fred.get_series.side_effect = Exception("fail")
        start = datetime(2024, 1, 1)
        end = datetime(2024, 12, 31)
        result = svc.get_historical_rate("DFF", start, end)
        # Should try FRED→DBnomics mapping
        assert isinstance(result, pd.Series)

    def test_returns_empty_on_complete_failure(self):
        svc = _make_service()
        svc._fred.get_series.side_effect = Exception("fail")
        start = datetime(2024, 1, 1)
        end = datetime(2024, 12, 31)
        result = svc.get_historical_rate("UNKNOWN_SERIES", start, end)
        assert result.empty


# ─── Provider status ───────────────────────────────────────────────────────


class TestProviderStatus:
    def test_both_healthy(self):
        svc = _make_service(fred_data={"DFF": [4.5]})
        status = svc.get_provider_status()
        assert "fred" in status
        assert "dbnomics" in status

    def test_fred_unhealthy(self):
        svc = _make_service()
        svc._fred.get_series.side_effect = Exception("timeout")
        status = svc.get_provider_status()
        assert "unhealthy" in status["fred"]
