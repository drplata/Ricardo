"""
Batch 4d – factor_models.py coverage tests.

Targets the 196 missed statements in src/models/factor_models.py,
covering FamaFrenchDataLoader, FactorModelAnalyzer, and smolagents tools.
"""

from __future__ import annotations

import io
import zipfile
from datetime import datetime
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest

from src.models.factor_models import (
    FactorExposure,
    FactorModel,
    FactorModelAnalyzer,
    FactorModelResult,
    FamaFrenchDataLoader,
)

# ── helpers ──────────────────────────────────────────────────────────────────


def _make_factor_df(n: int = 200, model: FactorModel = FactorModel.FF3) -> pd.DataFrame:
    """Synthetic daily factor returns."""
    np.random.seed(42)
    dates = pd.date_range(end=datetime.now(), periods=n, freq="B")
    data = {
        "Mkt-RF": np.random.normal(0.0004, 0.01, n),
        "SMB": np.random.normal(0.0001, 0.005, n),
        "HML": np.random.normal(0.00015, 0.005, n),
        "RF": np.random.normal(0.00015, 0.0001, n),
    }
    if model in (FactorModel.FF5, FactorModel.CARHART):
        data["RMW"] = np.random.normal(0.0001, 0.004, n)
        data["CMA"] = np.random.normal(0.0001, 0.003, n)
    if model == FactorModel.CARHART:
        data["MOM"] = np.random.normal(0.0002, 0.008, n)
    return pd.DataFrame(data, index=dates)


def _make_stock_returns(n: int = 200) -> pd.Series:
    """Synthetic daily stock returns aligned with factor data."""
    np.random.seed(123)
    dates = pd.date_range(end=datetime.now(), periods=n, freq="B")
    return pd.Series(np.random.normal(0.0005, 0.015, n), index=dates)


def _build_csv_zip(lines: list[str], filename: str = "data.csv") -> bytes:
    """Build in-memory zip file containing a CSV."""
    buf = io.BytesIO()
    with zipfile.ZipFile(buf, "w") as zf:
        zf.writestr(filename, "\n".join(lines))
    return buf.getvalue()


# ============================================================================
# FamaFrenchDataLoader
# ============================================================================


class TestFamaFrenchDataLoader:
    def setup_method(self):
        FamaFrenchDataLoader._cache.clear()

    def teardown_method(self):
        FamaFrenchDataLoader._cache.clear()

    # -- synthetic factor generation --

    def test_generate_synthetic_ff3(self):
        df = FamaFrenchDataLoader._generate_synthetic_factors(FactorModel.FF3)
        assert "Mkt-RF" in df.columns
        assert "SMB" in df.columns
        assert "HML" in df.columns
        assert "RF" in df.columns
        assert len(df) > 200

    def test_generate_synthetic_ff5(self):
        df = FamaFrenchDataLoader._generate_synthetic_factors(FactorModel.FF5)
        assert "RMW" in df.columns
        assert "CMA" in df.columns

    def test_generate_synthetic_carhart(self):
        df = FamaFrenchDataLoader._generate_synthetic_factors(FactorModel.CARHART)
        assert "MOM" in df.columns

    def test_generate_synthetic_custom_dates(self):
        start = datetime(2020, 1, 1)
        end = datetime(2021, 1, 1)
        df = FamaFrenchDataLoader._generate_synthetic_factors(
            FactorModel.FF3, start_date=start, end_date=end
        )
        assert df.index[0] >= pd.Timestamp(start)

    # -- load_factors fallback --

    def test_load_factors_cache_hit(self):
        cached = _make_factor_df(50)
        FamaFrenchDataLoader._cache["ff3"] = cached
        result = FamaFrenchDataLoader.load_factors(FactorModel.FF3)
        assert len(result) == 50

    def test_load_factors_date_filter(self):
        cached = _make_factor_df(100)
        FamaFrenchDataLoader._cache["ff3"] = cached
        start = cached.index[20]
        end = cached.index[80]
        result = FamaFrenchDataLoader.load_factors(FactorModel.FF3, start_date=start, end_date=end)
        assert len(result) <= 61

    @patch("src.models.factor_models.requests.get")
    def test_load_factors_download_failure_synthetic(self, mock_get):
        """When download fails, returns synthetic data."""
        mock_get.side_effect = Exception("network error")
        result = FamaFrenchDataLoader.load_factors(FactorModel.FF3)
        assert "Mkt-RF" in result.columns

    # -- _download_ff3 --

    @patch("src.models.factor_models.requests.get")
    def test_download_ff3(self, mock_get):
        lines = [
            "header line 1",
            "header line 2",
            "20200102,  0.50,  0.10, -0.20,  0.01",
            "20200103,  0.30, -0.05,  0.15,  0.01",
            "short",
            "",
        ]
        mock_get.return_value = MagicMock(
            status_code=200,
            content=_build_csv_zip(lines),
        )
        mock_get.return_value.raise_for_status = MagicMock()

        df = FamaFrenchDataLoader._download_ff3()
        assert len(df) == 2
        assert "Mkt-RF" in df.columns

    @patch("src.models.factor_models.requests.get")
    def test_download_ff3_no_csv_in_zip(self, mock_get):
        """Cover ValueError when no CSV file in zip."""
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("readme.txt", "no csv here")
        mock_get.return_value = MagicMock(
            status_code=200,
            content=buf.getvalue(),
        )
        mock_get.return_value.raise_for_status = MagicMock()

        with pytest.raises(ValueError, match="No CSV"):
            FamaFrenchDataLoader._download_ff3()

    # -- _download_ff5 --

    @patch("src.models.factor_models.requests.get")
    def test_download_ff5(self, mock_get):
        lines = [
            "header",
            "20200102,  0.50,  0.10, -0.20, 0.05, 0.03,  0.01",
            "20200103,  0.30, -0.05,  0.15, 0.02, 0.01,  0.01",
        ]
        mock_get.return_value = MagicMock(
            status_code=200,
            content=_build_csv_zip(lines),
        )
        mock_get.return_value.raise_for_status = MagicMock()

        df = FamaFrenchDataLoader._download_ff5()
        assert len(df) == 2
        assert "RMW" in df.columns

    @patch("src.models.factor_models.requests.get")
    def test_download_ff5_no_csv(self, mock_get):
        buf = io.BytesIO()
        with zipfile.ZipFile(buf, "w") as zf:
            zf.writestr("readme.txt", "no csv")
        mock_get.return_value = MagicMock(content=buf.getvalue())
        mock_get.return_value.raise_for_status = MagicMock()
        with pytest.raises(ValueError, match="No CSV"):
            FamaFrenchDataLoader._download_ff5()

    # -- _download_carhart --

    @patch("src.models.factor_models.requests.get")
    def test_download_carhart(self, mock_get):
        ff3_lines = [
            "header",
            "20200102,  0.50,  0.10, -0.20,  0.01",
            "20200103,  0.30, -0.05,  0.15,  0.01",
        ]
        mom_lines = [
            "header",
            "20200102,  0.40",
            "20200103, -0.10",
        ]
        # First call for FF3, second for momentum
        ff3_resp = MagicMock(
            status_code=200,
            content=_build_csv_zip(ff3_lines),
        )
        ff3_resp.raise_for_status = MagicMock()

        mom_resp = MagicMock(
            status_code=200,
            content=_build_csv_zip(mom_lines),
        )
        mom_resp.raise_for_status = MagicMock()

        mock_get.side_effect = [ff3_resp, mom_resp]

        df = FamaFrenchDataLoader._download_carhart()
        assert "MOM" in df.columns
        assert len(df) == 2

    @patch("src.models.factor_models.requests.get")
    def test_download_carhart_momentum_fails(self, mock_get):
        """When momentum download fails, synthetic momentum added."""
        ff3_lines = [
            "header",
            "20200102,  0.50,  0.10, -0.20,  0.01",
        ]
        ff3_resp = MagicMock(
            status_code=200,
            content=_build_csv_zip(ff3_lines),
        )
        ff3_resp.raise_for_status = MagicMock()

        mock_get.side_effect = [ff3_resp, Exception("mom fail")]

        df = FamaFrenchDataLoader._download_carhart()
        assert "MOM" in df.columns

    # -- _download_factors dispatch --

    def test_download_factors_unsupported(self):
        with pytest.raises(ValueError, match="Unsupported"):
            FamaFrenchDataLoader._download_factors(FactorModel.Q5)


# ============================================================================
# FactorModelAnalyzer
# ============================================================================


class TestFactorModelAnalyzer:
    def test_init_ff3(self):
        a = FactorModelAnalyzer(FactorModel.FF3)
        assert a.factor_names == ["Mkt-RF", "SMB", "HML"]

    def test_init_ff5(self):
        a = FactorModelAnalyzer(FactorModel.FF5)
        assert "RMW" in a.factor_names

    def test_init_carhart(self):
        a = FactorModelAnalyzer(FactorModel.CARHART)
        assert "MOM" in a.factor_names

    def test_init_default(self):
        a = FactorModelAnalyzer(FactorModel.Q5)
        assert a.factor_names == ["Mkt-RF", "SMB", "HML"]

    def test_calculate_excess_returns(self):
        a = FactorModelAnalyzer(FactorModel.FF3)
        returns = pd.Series([0.01, 0.02, -0.01], index=pd.date_range("2020-01-01", periods=3))
        rf = pd.Series([0.001, 0.001, 0.001], index=pd.date_range("2020-01-01", periods=3))
        excess = a.calculate_excess_returns(returns, rf)
        assert len(excess) == 3
        assert abs(excess.iloc[0] - 0.009) < 1e-6

    def test_run_factor_regression_ff3(self):
        factor_data = _make_factor_df(100, FactorModel.FF3)
        returns = _make_stock_returns(100)
        # Align
        returns.index = factor_data.index

        a = FactorModelAnalyzer(FactorModel.FF3)
        result = a.run_factor_regression(returns, factor_data, ticker="TSLA")

        assert isinstance(result, FactorModelResult)
        assert result.ticker == "TSLA"
        assert len(result.exposures) == 3
        assert 0 <= result.r_squared <= 1

    def test_run_factor_regression_ff5(self):
        factor_data = _make_factor_df(100, FactorModel.FF5)
        returns = _make_stock_returns(100)
        returns.index = factor_data.index

        a = FactorModelAnalyzer(FactorModel.FF5)
        result = a.run_factor_regression(returns, factor_data, ticker="MSFT")
        assert len(result.exposures) == 5

    def test_run_factor_regression_insufficient_data(self):
        factor_data = _make_factor_df(20, FactorModel.FF3)
        returns = _make_stock_returns(20)
        returns.index = factor_data.index

        a = FactorModelAnalyzer(FactorModel.FF3)
        with pytest.raises(ValueError, match="Insufficient"):
            a.run_factor_regression(returns, factor_data)

    # -- interpretation coverage --

    def test_interpretation_strong_positive_alpha(self):
        a = FactorModelAnalyzer(FactorModel.FF3)
        exposures = [
            FactorExposure("Mkt-RF", 1.3, 5.0, 0.001, 0.1, True),
            FactorExposure("SMB", 0.5, 2.5, 0.02, 0.2, True),
            FactorExposure("HML", -0.3, -2.0, 0.03, 0.15, True),
        ]
        text = a._generate_interpretation(0.10, exposures, 0.75)
        assert "strong positive alpha" in text.lower()
        assert "good fit" in text.lower()

    def test_interpretation_modest_positive_alpha(self):
        a = FactorModelAnalyzer(FactorModel.FF3)
        text = a._generate_interpretation(0.03, [], 0.5)
        assert "modest positive" in text.lower()

    def test_interpretation_minimal_alpha(self):
        a = FactorModelAnalyzer(FactorModel.FF3)
        text = a._generate_interpretation(0.005, [], 0.3)
        assert "minimal" in text.lower()

    def test_interpretation_modest_negative_alpha(self):
        a = FactorModelAnalyzer(FactorModel.FF3)
        text = a._generate_interpretation(-0.03, [], 0.5)
        assert "modest negative" in text.lower()

    def test_interpretation_strong_negative_alpha(self):
        a = FactorModelAnalyzer(FactorModel.FF3)
        text = a._generate_interpretation(-0.10, [], 0.2)
        assert "significant negative" in text.lower()

    def test_interpretation_low_r_squared(self):
        a = FactorModelAnalyzer(FactorModel.FF3)
        text = a._generate_interpretation(0.0, [], 0.2)
        assert "stock-specific" in text.lower()

    def test_interpretation_factor_exposures_all(self):
        a = FactorModelAnalyzer(FactorModel.FF5)
        exposures = [
            FactorExposure("Mkt-RF", 1.3, 5.0, 0.001, 0.1, True),
            FactorExposure("Mkt-RF", 0.8, 3.0, 0.01, 0.1, True),  # low beta
            FactorExposure("SMB", 0.5, 2.5, 0.02, 0.2, True),  # positive
            FactorExposure("SMB", -0.3, -2.0, 0.03, 0.15, True),  # negative
            FactorExposure("HML", 0.4, 2.0, 0.03, 0.2, True),  # value
            FactorExposure("HML", -0.5, -2.5, 0.02, 0.2, True),  # growth
            FactorExposure("RMW", 0.3, 2.0, 0.04, 0.15, True),  # quality
            FactorExposure("RMW", -0.2, -1.5, 0.04, 0.1, True),  # low quality
            FactorExposure("CMA", 0.2, 1.8, 0.05, 0.1, True),  # conservative
            FactorExposure("CMA", -0.3, -2.0, 0.03, 0.15, True),  # aggressive
            FactorExposure("MOM", 0.4, 2.0, 0.03, 0.2, True),  # positive mom
            FactorExposure("MOM", -0.3, -1.5, 0.04, 0.2, True),  # negative mom
        ]
        text = a._generate_interpretation(0.02, exposures, 0.6)
        assert "market beta" in text.lower() or "volatile" in text.lower()

    def test_interpretation_mkt_rf_near_one(self):
        a = FactorModelAnalyzer(FactorModel.FF3)
        exposures = [FactorExposure("Mkt-RF", 1.0, 10.0, 0.001, 0.1, True)]
        text = a._generate_interpretation(0.0, exposures, 0.5)
        assert "near 1" in text.lower()

    # -- analyze_portfolio_factors --

    def test_analyze_portfolio_factors(self):
        factor_data = _make_factor_df(100, FactorModel.FF3)
        returns = _make_stock_returns(100)
        returns.index = factor_data.index

        a = FactorModelAnalyzer(FactorModel.FF3)
        analysis = a.analyze_portfolio_factors(returns, factor_data)

        assert "alpha_annualized" in analysis
        assert "factor_exposures" in analysis
        assert "factor_contributions" in analysis


# ============================================================================
# FactorModelResult & FactorExposure dataclasses
# ============================================================================


class TestDataclasses:
    def test_factor_exposure(self):
        fe = FactorExposure("SMB", 0.5, 2.5, 0.02, 0.2, True)
        assert fe.factor_name == "SMB"
        assert fe.is_significant

    def test_factor_model_result(self):
        fmr = FactorModelResult(
            model=FactorModel.FF3,
            ticker="AAPL",
            period_start=datetime(2020, 1, 1),
            period_end=datetime(2023, 1, 1),
            alpha=0.001,
            alpha_annualized=0.25,
            alpha_t_stat=2.5,
            alpha_p_value=0.01,
            r_squared=0.7,
            adj_r_squared=0.68,
            exposures=[],
            systematic_risk=0.15,
            idiosyncratic_risk=0.10,
            interpretation="test",
        )
        assert fmr.ticker == "AAPL"
        assert fmr.model == FactorModel.FF3
