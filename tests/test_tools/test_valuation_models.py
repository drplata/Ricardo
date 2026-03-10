"""Tests for tools/valuation_models.py – legacy pure-math functions."""

import warnings

import pandas as pd
import pytest

from src.tools.valuation_models import (
    discounted_cash_flow,
    dividend_discount_model,
    monte_carlo_simulation,
    residual_income_model,
)


class TestDiscountedCashFlow:
    def test_positive_result(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            value = discounted_cash_flow("AAPL", growth_rate=0.05, discount_rate=0.10, years=5)
        assert value > 0

    def test_increases_with_growth(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            low = discounted_cash_flow("AAPL", growth_rate=0.03, discount_rate=0.10, years=5)
            high = discounted_cash_flow("AAPL", growth_rate=0.08, discount_rate=0.10, years=5)
        assert high > low

    def test_more_years_higher_value(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            short = discounted_cash_flow("AAPL", growth_rate=0.05, discount_rate=0.10, years=3)
            long = discounted_cash_flow("AAPL", growth_rate=0.05, discount_rate=0.10, years=10)
        assert long > short

    def test_higher_discount_lower_value(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            low_disc = discounted_cash_flow("AAPL", 0.05, 0.05, 5)
            high_disc = discounted_cash_flow("AAPL", 0.05, 0.20, 5)
        assert low_disc > high_disc

    def test_deprecation_warning(self):
        with pytest.warns(DeprecationWarning, match="deprecated"):
            discounted_cash_flow("AAPL", 0.05, 0.10, 5)


class TestDividendDiscountModel:
    def test_gordon_growth(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            value = dividend_discount_model(
                "AAPL", dividend=2.0, growth_rate=0.03, discount_rate=0.10
            )
        # (2 * 1.03) / (0.10 - 0.03) = 29.43
        assert abs(value - 29.43) < 0.01

    def test_higher_dividend_higher_value(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            v1 = dividend_discount_model("X", 1.0, 0.03, 0.10)
            v2 = dividend_discount_model("X", 3.0, 0.03, 0.10)
        assert v2 > v1

    def test_deprecation_warning(self):
        with pytest.warns(DeprecationWarning, match="deprecated"):
            dividend_discount_model("X", 2.0, 0.03, 0.10)


class TestResidualIncomeModel:
    def test_above_equity_when_positive_ri(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            # net_income > equity * required_return → positive RI
            value = residual_income_model("X", equity=100, required_return=0.10, net_income=20)
        assert value > 100  # intrinsic > book value

    def test_below_equity_when_negative_ri(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            # net_income < equity * required_return → negative RI
            value = residual_income_model("X", equity=100, required_return=0.10, net_income=5)
        assert value < 100

    def test_exact_calculation(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            # RI = 20 - (100 * 0.10) = 10
            # IV = 100 + 10 / 1.10 = 109.09
            value = residual_income_model("X", 100, 0.10, 20)
        assert abs(value - 109.09) < 0.01

    def test_deprecation_warning(self):
        with pytest.warns(DeprecationWarning, match="deprecated"):
            residual_income_model("X", 100, 0.10, 20)


class TestMonteCarloSimulation:
    def test_returns_series(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            result = monte_carlo_simulation(
                "AAPL", num_simulations=100, expected_return=0.10, volatility=0.20
            )
        assert isinstance(result, pd.Series)
        assert len(result) == 100

    def test_all_positive(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            result = monte_carlo_simulation("X", 50, 0.08, 0.15)
        assert (result > 0).all()

    def test_mean_near_expected(self):
        with warnings.catch_warnings():
            warnings.simplefilter("ignore", DeprecationWarning)
            result = monte_carlo_simulation("X", 5000, 0.10, 0.20)
        # Starting at 100, after 1 year with 10% return, mean ≈ 110
        assert 95 < result.mean() < 130

    def test_deprecation_warning(self):
        with pytest.warns(DeprecationWarning, match="deprecated"):
            monte_carlo_simulation("X", 10, 0.10, 0.20)
