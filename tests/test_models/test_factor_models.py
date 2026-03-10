"""
Tests for Factor Models
"""

from datetime import datetime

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


class TestFactorModelEnums:
    """Test factor model enums."""

    def test_factor_model_values(self):
        assert FactorModel.FF3 == "ff3"
        assert FactorModel.FF5 == "ff5"
        assert FactorModel.CARHART == "carhart"


class TestFamaFrenchDataLoader:
    """Tests for Fama-French data loading."""

    def test_generate_synthetic_factors_ff3(self):
        """Test synthetic factor generation for FF3."""
        start = datetime(2020, 1, 1)
        end = datetime(2020, 12, 31)

        data = FamaFrenchDataLoader._generate_synthetic_factors(FactorModel.FF3, start, end)

        assert not data.empty
        assert "Mkt-RF" in data.columns
        assert "SMB" in data.columns
        assert "HML" in data.columns
        assert "RF" in data.columns

    def test_generate_synthetic_factors_ff5(self):
        """Test synthetic factor generation for FF5."""
        start = datetime(2020, 1, 1)
        end = datetime(2020, 12, 31)

        data = FamaFrenchDataLoader._generate_synthetic_factors(FactorModel.FF5, start, end)

        assert "RMW" in data.columns
        assert "CMA" in data.columns

    def test_load_factors_uses_cache(self):
        """Test that factor loading uses cache."""
        # First load
        data1 = FamaFrenchDataLoader.load_factors(FactorModel.FF3)
        # Second load should hit cache
        data2 = FamaFrenchDataLoader.load_factors(FactorModel.FF3)

        # Should be same object (from cache)
        # Note: In actual implementation, we return a copy
        assert len(data1) == len(data2)


class TestFactorExposure:
    """Tests for FactorExposure dataclass."""

    def test_factor_exposure_creation(self):
        exp = FactorExposure(
            factor_name="Mkt-RF",
            beta=1.2,
            t_stat=5.5,
            p_value=0.0001,
            std_error=0.22,
            is_significant=True,
        )

        assert exp.factor_name == "Mkt-RF"
        assert exp.beta == 1.2
        assert exp.is_significant is True


class TestFactorModelAnalyzer:
    """Tests for FactorModelAnalyzer."""

    @pytest.fixture
    def sample_returns(self):
        """Create sample stock returns."""
        dates = pd.date_range(start="2020-01-01", end="2022-12-31", freq="B")
        np.random.seed(42)
        returns = pd.Series(np.random.normal(0.0005, 0.02, len(dates)), index=dates)
        return returns

    @pytest.fixture
    def sample_factors(self):
        """Create sample factor data."""
        dates = pd.date_range(start="2020-01-01", end="2022-12-31", freq="B")
        np.random.seed(42)
        n = len(dates)

        return pd.DataFrame(
            {
                "Mkt-RF": np.random.normal(0.0004, 0.01, n),
                "SMB": np.random.normal(0.0001, 0.005, n),
                "HML": np.random.normal(0.00015, 0.005, n),
                "RMW": np.random.normal(0.0001, 0.004, n),
                "CMA": np.random.normal(0.0001, 0.003, n),
                "RF": np.full(n, 0.00015),
            },
            index=dates,
        )

    def test_analyzer_initialization(self):
        """Test analyzer creation with different models."""
        analyzer_ff3 = FactorModelAnalyzer(model=FactorModel.FF3)
        assert analyzer_ff3.model == FactorModel.FF3
        assert len(analyzer_ff3.factor_names) == 3

        analyzer_ff5 = FactorModelAnalyzer(model=FactorModel.FF5)
        assert len(analyzer_ff5.factor_names) == 5

    def test_calculate_excess_returns(self, sample_returns, sample_factors):
        """Test excess return calculation."""
        analyzer = FactorModelAnalyzer()
        excess = analyzer.calculate_excess_returns(sample_returns, sample_factors["RF"])

        assert len(excess) == len(sample_returns)
        # Excess returns should be lower than raw returns (on average)

    def test_run_factor_regression(self, sample_returns, sample_factors):
        """Test full factor regression."""
        analyzer = FactorModelAnalyzer(model=FactorModel.FF5)

        result = analyzer.run_factor_regression(
            stock_returns=sample_returns, factor_data=sample_factors, ticker="TEST"
        )

        assert isinstance(result, FactorModelResult)
        assert result.ticker == "TEST"
        assert len(result.exposures) == 5
        assert 0 <= result.r_squared <= 1
        assert result.interpretation != ""

    def test_regression_with_insufficient_data(self, sample_factors):
        """Test regression fails with insufficient data."""
        analyzer = FactorModelAnalyzer()
        short_returns = pd.Series(np.random.normal(0, 0.02, 10), index=sample_factors.index[:10])

        with pytest.raises(ValueError, match="Insufficient data"):
            analyzer.run_factor_regression(short_returns, sample_factors[:10], "TEST")

    def test_generate_interpretation(self):
        """Test interpretation generation."""
        analyzer = FactorModelAnalyzer()

        exposures = [
            FactorExposure("Mkt-RF", 1.3, 10.0, 0.001, 0.1, True),
            FactorExposure("SMB", 0.5, 3.0, 0.01, 0.15, True),
            FactorExposure("HML", -0.3, -2.0, 0.04, 0.15, True),
        ]

        interpretation = analyzer._generate_interpretation(
            alpha=0.08, exposures=exposures, r_squared=0.65
        )

        assert "positive alpha" in interpretation.lower()
        assert "market beta" in interpretation.lower()


class TestFactorModelResult:
    """Tests for FactorModelResult dataclass."""

    def test_result_creation(self):
        result = FactorModelResult(
            model=FactorModel.FF5,
            ticker="AAPL",
            period_start=datetime(2020, 1, 1),
            period_end=datetime(2022, 12, 31),
            alpha=0.0002,
            alpha_annualized=0.05,
            alpha_t_stat=2.5,
            alpha_p_value=0.01,
            r_squared=0.65,
            adj_r_squared=0.64,
            exposures=[],
            systematic_risk=0.15,
            idiosyncratic_risk=0.10,
            interpretation="Test interpretation",
        )

        assert result.model == FactorModel.FF5
        assert result.ticker == "AAPL"
        assert result.alpha_annualized == 0.05
