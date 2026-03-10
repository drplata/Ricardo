"""Tests for models/factor_models.py – enums, dataclasses, loader."""

from datetime import datetime

from src.models.factor_models import (
    FactorExposure,
    FactorModel,
    FactorModelResult,
    FamaFrenchDataLoader,
)


class TestFactorModelEnum:
    def test_ff3(self):
        assert FactorModel.FF3 == "ff3"

    def test_ff5(self):
        assert FactorModel.FF5 == "ff5"

    def test_carhart(self):
        assert FactorModel.CARHART == "carhart"

    def test_q5(self):
        assert FactorModel.Q5 == "q5"


class TestFactorExposureDataclass:
    def test_create_significant(self):
        fe = FactorExposure("Mkt-RF", 1.05, 15.2, 0.0001, 0.069, True)
        assert fe.factor_name == "Mkt-RF"
        assert fe.is_significant is True

    def test_create_not_significant(self):
        fe = FactorExposure("HML", 0.02, 0.5, 0.62, 0.04, False)
        assert not fe.is_significant


class TestFactorModelResultDataclass:
    def test_default_interpretation(self):
        r = FactorModelResult(
            model=FactorModel.FF3,
            ticker="AAPL",
            period_start=datetime(2023, 1, 1),
            period_end=datetime(2024, 1, 1),
            alpha=0.001,
            alpha_annualized=0.012,
            alpha_t_stat=1.5,
            alpha_p_value=0.13,
            r_squared=0.70,
            adj_r_squared=0.69,
            exposures=[],
            systematic_risk=0.6,
            idiosyncratic_risk=0.4,
        )
        assert r.interpretation == ""


class TestFamaFrenchDataLoaderMeta:
    def test_base_url(self):
        assert "tuck.dartmouth.edu" in FamaFrenchDataLoader.BASE_URL

    def test_factor_files(self):
        assert FactorModel.FF3 in FamaFrenchDataLoader.FACTOR_FILES

    def test_cache_exists(self):
        assert isinstance(FamaFrenchDataLoader._cache, dict)

    def test_load_factors_returns_df(self):
        import pandas as pd

        df = FamaFrenchDataLoader.load_factors(FactorModel.FF3)
        assert isinstance(df, pd.DataFrame)
