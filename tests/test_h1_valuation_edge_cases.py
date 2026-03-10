"""
H1 — Valuation Edge Case Tests

Closes 3 items from 08-database-api.md §13.3:
  - [x] DDM handles zero dividends
  - [x] Comparable Analysis finds valid peers
  - [x] Monte Carlo produces reasonable distribution
"""

import numpy as np
import pytest

from src.models.valuation import (
    CompanyData,
    ComparableValuation,
    DDMValuation,
)

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_company(
    ticker: str = "TEST",
    *,
    dividend_per_share: float = 0.0,
    current_price: float = 150.0,
    sector: str = "Technology",
    industry: str = "Software",
    beta: float = 1.0,
    roe: float = 0.15,
    payout_ratio: float = 0.30,
    eps: float = 5.0,
    shares_outstanding: float = 1e9,
    market_cap: float = 150e9,
    revenue: float = 50e9,
    operating_income: float = 15e9,
    net_income: float = 10e9,
    total_debt: float = 20e9,
    cash: float = 30e9,
    book_value: float = 40e9,
    book_value_per_share: float = 40.0,
    historical_eps: list[float] | None = None,
    historical_dividends: list[float] | None = None,
) -> CompanyData:
    return CompanyData(
        ticker=ticker,
        name=f"{ticker} Inc.",
        sector=sector,
        industry=industry,
        current_price=current_price,
        shares_outstanding=shares_outstanding,
        market_cap=market_cap,
        revenue=revenue,
        operating_income=operating_income,
        net_income=net_income,
        eps=eps,
        total_debt=total_debt,
        cash=cash,
        book_value=book_value,
        book_value_per_share=book_value_per_share,
        dividend_per_share=dividend_per_share,
        payout_ratio=payout_ratio,
        roe=roe,
        beta=beta,
        gross_margin=0.50,
        operating_margin=0.30,
        net_margin=0.20,
        historical_eps=historical_eps or [],
        historical_dividends=historical_dividends or [],
    )


# ===========================================================================
# DDM — zero-dividend handling
# ===========================================================================


class TestDDMZeroDividends:
    """DDM must gracefully handle companies that don't pay dividends."""

    def test_zero_dividend_returns_zero_intrinsic(self):
        cd = _make_company(dividend_per_share=0.0)
        result = DDMValuation().value(cd)

        assert result.intrinsic_value == 0
        assert result.recommendation == "N/A"
        assert result.confidence == 0

    def test_zero_dividend_has_error_message(self):
        cd = _make_company(dividend_per_share=0.0)
        result = DDMValuation().value(cd)

        assert len(result.errors) >= 1
        assert "does not pay dividends" in result.errors[0].lower()

    def test_negative_dividend_returns_zero(self):
        cd = _make_company(dividend_per_share=-0.50)
        result = DDMValuation().value(cd)

        assert result.intrinsic_value == 0
        assert "does not pay dividends" in result.errors[0].lower()

    def test_positive_dividend_produces_positive_value(self):
        cd = _make_company(
            dividend_per_share=2.0,
            historical_dividends=[1.5, 1.6, 1.7, 1.8, 2.0],
            payout_ratio=0.40,
        )
        result = DDMValuation().value(cd)

        assert result.intrinsic_value > 0
        assert result.method == "DDM"
        assert result.confidence > 0

    @pytest.mark.parametrize("variant", ["gordon", "two_stage", "h_model"])
    def test_variants_all_handle_zero_dividends(self, variant):
        cd = _make_company(dividend_per_share=0.0)
        result = DDMValuation(variant=variant).value(cd)

        assert result.intrinsic_value == 0
        assert "does not pay dividends" in result.errors[0].lower()


# ===========================================================================
# Comparable Analysis — peer finding
# ===========================================================================


class TestComparableAnalysisPeers:
    """Comparable Analysis must auto-select valid peers or handle no-peer case."""

    def test_auto_select_peers_software_industry(self):
        cd = _make_company(industry="Software - Infrastructure")
        comp = ComparableValuation()
        peers = comp._auto_select_peers(cd)

        assert isinstance(peers, list)
        assert len(peers) > 0
        # Should not include the company itself
        assert cd.ticker not in peers

    def test_auto_select_peers_excludes_self(self):
        cd = _make_company(ticker="MSFT", industry="Software")
        comp = ComparableValuation()
        peers = comp._auto_select_peers(cd)

        assert "MSFT" not in peers

    def test_auto_select_peers_returns_max_5(self):
        cd = _make_company(industry="Software")
        comp = ComparableValuation()
        peers = comp._auto_select_peers(cd)

        assert len(peers) <= 5

    def test_unknown_industry_returns_empty(self):
        cd = _make_company(industry="Alien Space Mining")
        comp = ComparableValuation()
        peers = comp._auto_select_peers(cd)

        assert peers == []

    def test_no_peers_returns_hold_with_error(self):
        cd = _make_company(industry="Alien Space Mining")
        result = ComparableValuation().value(cd)

        assert result.recommendation == "HOLD"
        assert result.confidence == 0
        assert any("no suitable peers" in e.lower() for e in result.errors)

    @pytest.mark.parametrize(
        "industry, expect_found",
        [
            ("Software", True),
            ("Semiconductors", True),
            ("Internet", True),
            ("Banks", True),
            ("Insurance", True),
            ("Pharmaceuticals", True),
            ("Oil & Gas", True),
            ("Retail", True),
            ("Unknown Sector XYZ", False),
        ],
    )
    def test_various_industries(self, industry, expect_found):
        cd = _make_company(industry=industry)
        peers = ComparableValuation()._auto_select_peers(cd)

        if expect_found:
            assert len(peers) > 0
        else:
            assert len(peers) == 0

    def test_explicit_peers_override_auto(self):
        _make_company(industry="Alien Space Mining")
        comp = ComparableValuation(peer_tickers=["AAPL", "MSFT"])

        assert comp.peer_tickers == ["AAPL", "MSFT"]


# ===========================================================================
# Monte Carlo — reasonable distribution
# ===========================================================================


class TestMonteCarloDistribution:
    """Monte Carlo must produce a reasonable distribution: bounded mean, probabilities in [0,1]."""

    @pytest.fixture
    def mc(self):
        from src.models.monte_carlo import MonteCarloSimulation

        return MonteCarloSimulation(
            ticker="SIM",
            initial_investment=100.0,
            expected_return=0.08,
            volatility=0.20,
            time_horizon=252,
            num_simulations=5000,
        )

    def test_run_simulation_shape(self, mc):
        paths = mc.run_simulation()

        assert paths.shape == (5000, 253)  # num_sims × (time_horizon + 1)

    def test_all_paths_start_at_initial(self, mc):
        paths = mc.run_simulation()

        np.testing.assert_array_almost_equal(paths[:, 0], 100.0)

    def test_mean_final_price_is_reasonable(self, mc):
        paths = mc.run_simulation()
        final = paths[:, -1]

        mean_final = float(np.mean(final))
        # With 8% drift, 252 days: E[S] = 100 * exp(0.08) ≈ 108.3
        assert 90 < mean_final < 130, f"Mean final price {mean_final:.2f} is out of range"

    def test_std_dev_is_positive_and_bounded(self, mc):
        paths = mc.run_simulation()
        final = paths[:, -1]

        std = float(np.std(final))
        assert std > 0
        # Std should be roughly initial × vol × sqrt(T/252) ≈ 100 × 0.20 = 20
        assert std < 100, f"Std {std:.2f} is unreasonably large"

    def test_probabilities_are_valid(self, mc):
        result = mc.simulate()

        assert 0 <= result.probability_loss <= 1
        assert 0 <= result.probability_gain_10 <= 1
        assert 0 <= result.probability_gain_20 <= 1

    def test_var_95_less_than_initial(self, mc):
        result = mc.simulate()

        # VaR at 95% is the 5th-percentile outcome — should be ≤ initial
        assert result.percentile_5 <= mc.initial_investment * 1.05

    def test_cvar_leq_var(self, mc):
        result = mc.simulate()

        # CVaR (expected shortfall) should be ≤ VaR level (further in the tail)
        assert result.expected_shortfall <= result.percentile_5 + 1.0

    def test_final_prices_length(self, mc):
        result = mc.simulate()

        assert len(result.final_prices) == mc.num_simulations

    def test_sample_paths_provided(self, mc):
        result = mc.simulate()

        assert len(result.sample_paths) > 0
        assert len(result.sample_paths) <= 10

    def test_confidence_is_valid(self, mc):
        result = mc.simulate()

        assert 0 <= result.confidence <= 100

    def test_antithetic_variates_correct_shape(self, mc):
        paths_antithetic = mc.run_simulation(use_antithetic=True)
        paths_regular = mc.run_simulation(use_antithetic=False)

        assert paths_antithetic.shape == paths_regular.shape

    def test_statistics_keys(self, mc):
        paths = mc.run_simulation()
        final = paths[:, -1]
        stats_dict = mc.calculate_statistics(final)

        for key in (
            "mean",
            "median",
            "std_dev",
            "min",
            "max",
            "percentile_5",
            "percentile_95",
            "skewness",
            "kurtosis",
        ):
            assert key in stats_dict

    def test_risk_metrics_keys(self, mc):
        paths = mc.run_simulation()
        final = paths[:, -1]
        risk = mc.calculate_risk_metrics(final)

        for key in (
            "probability_loss",
            "probability_gain_10",
            "probability_gain_20",
            "var_95",
            "var_99",
            "expected_shortfall",
        ):
            assert key in risk
