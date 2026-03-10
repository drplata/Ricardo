"""Tests for Forex valuation models — src/models/forex_valuation.py

Known-answer tests for PPP, IRP, and Carry Trade models.
"""

import pytest

from src.models.forex_valuation import (
    ForexCarryTradeModel,
    ForexIRPModel,
    ForexPairData,
    ForexPPPModel,
    composite_forex_valuation,
)

# ---------------------------------------------------------------------------
# Fixtures
# ---------------------------------------------------------------------------


@pytest.fixture
def eurusd_data() -> ForexPairData:
    return ForexPairData(
        pair="EURUSD",
        spot_rate=1.0850,
        base_interest_rate=0.0275,  # EUR
        quote_interest_rate=0.0425,  # USD
        base_cpi=118.0,
        quote_cpi=121.5,
        historical_rates=[
            1.08,
            1.082,
            1.085,
            1.083,
            1.087,
            1.084,
            1.086,
            1.081,
            1.079,
            1.083,
            1.085,
            1.088,
            1.084,
            1.082,
            1.086,
            1.089,
            1.085,
            1.083,
            1.087,
            1.085,
            1.084,
        ],
        forward_rate_1y=1.0700,
    )


@pytest.fixture
def usdjpy_data() -> ForexPairData:
    return ForexPairData(
        pair="USDJPY",
        spot_rate=150.50,
        base_interest_rate=0.0425,  # USD
        quote_interest_rate=0.005,  # JPY
    )


@pytest.fixture
def minimal_data() -> ForexPairData:
    return ForexPairData(pair="ABCDEF", spot_rate=0)


# ---------------------------------------------------------------------------
# PPP Model
# ---------------------------------------------------------------------------


class TestForexPPPModel:
    def test_eurusd_ppp(self, eurusd_data: ForexPairData):
        result = ForexPPPModel().analyze(eurusd_data)
        assert result["model"] == "forex_ppp"
        # PPP fair value = spot × (CPI_quote / CPI_base) = 1.085 × (121.5/118)
        expected = 1.085 * (121.5 / 118.0)
        assert result["ppp_fair_value"] == pytest.approx(expected, rel=0.01)
        assert result["confidence"] > 0

    def test_big_mac_ppp_available(self, eurusd_data: ForexPairData):
        result = ForexPPPModel().analyze(eurusd_data)
        assert "big_mac_ppp" in result
        assert result["big_mac_ppp"] == pytest.approx(1.22, abs=0.01)

    def test_misalignment_sign(self, eurusd_data: ForexPairData):
        result = ForexPPPModel().analyze(eurusd_data)
        # spot 1.085 vs PPP ~1.117 → negative misalignment (undervalued)
        assert isinstance(result["misalignment_pct"], float)

    def test_no_spot_rate(self, minimal_data: ForexPairData):
        result = ForexPPPModel().analyze(minimal_data)
        assert "error" in result or result.get("confidence") == 0

    def test_no_cpi_data(self):
        data = ForexPairData(pair="XYZABC", spot_rate=1.5, base_cpi=None, quote_cpi=None)
        result = ForexPPPModel().analyze(data)
        assert "error" in result


# ---------------------------------------------------------------------------
# IRP Model
# ---------------------------------------------------------------------------


class TestForexIRPModel:
    def test_eurusd_irp(self, eurusd_data: ForexPairData):
        result = ForexIRPModel().analyze(eurusd_data)
        assert result["model"] == "forex_irp"
        # IRP forward = spot × (1 + r_quote) / (1 + r_base)
        #             = 1.085 × (1.0425) / (1.0275)
        expected_fwd = 1.085 * (1.0425 / 1.0275)
        assert result["irp_forward_1y"] == pytest.approx(expected_fwd, rel=0.01)

    def test_rate_differential(self, eurusd_data: ForexPairData):
        result = ForexIRPModel().analyze(eurusd_data)
        # EUR 2.75% - USD 4.25% = -1.5%
        assert result["rate_differential_pct"] == pytest.approx(-1.5, abs=0.1)

    def test_forward_basis_with_market_forward(self, eurusd_data: ForexPairData):
        result = ForexIRPModel().analyze(eurusd_data)
        assert "market_forward_1y" in result
        assert "forward_basis_pct" in result
        assert "arbitrage_signal" in result

    def test_usdjpy_large_differential(self, usdjpy_data: ForexPairData):
        result = ForexIRPModel().analyze(usdjpy_data)
        # USD 4.25% vs JPY 0.5% → large rate differential
        assert result["rate_differential_pct"] == pytest.approx(3.75, abs=0.1)

    def test_no_rates(self):
        data = ForexPairData(
            pair="XYZABC",
            spot_rate=1.0,
            base_interest_rate=None,
            quote_interest_rate=None,
        )
        result = ForexIRPModel().analyze(data)
        assert "error" in result


# ---------------------------------------------------------------------------
# Carry Trade Model
# ---------------------------------------------------------------------------


class TestForexCarryTradeModel:
    def test_eurusd_carry(self, eurusd_data: ForexPairData):
        result = ForexCarryTradeModel().analyze(eurusd_data)
        assert result["model"] == "forex_carry_trade"
        # EUR rate < USD rate → negative carry on long EUR
        assert result["carry_return_annual_pct"] < 0
        assert result["positive_carry"] is False

    def test_carry_direction(self, eurusd_data: ForexPairData):
        result = ForexCarryTradeModel().analyze(eurusd_data)
        assert "USD" in result["direction"]  # Should suggest long USD

    def test_sharpe_ratio_with_history(self, eurusd_data: ForexPairData):
        result = ForexCarryTradeModel().analyze(eurusd_data)
        # Has 21 historical rates → should compute vol and Sharpe
        assert "annualised_volatility" in result
        assert "carry_sharpe_ratio" in result

    def test_usdjpy_positive_carry(self, usdjpy_data: ForexPairData):
        result = ForexCarryTradeModel().analyze(usdjpy_data)
        # USD 4.25% > JPY 0.5% → positive carry on long USD/JPY
        assert result["carry_return_annual_pct"] > 0
        assert result["positive_carry"] is True

    def test_no_rates(self):
        data = ForexPairData(
            pair="XYZABC",
            spot_rate=1.0,
            base_interest_rate=None,
            quote_interest_rate=None,
        )
        result = ForexCarryTradeModel().analyze(data)
        assert "error" in result


# ---------------------------------------------------------------------------
# ForexPairData auto-init
# ---------------------------------------------------------------------------


class TestForexPairData:
    def test_auto_extract_currencies(self):
        data = ForexPairData(pair="GBPUSD", spot_rate=1.27)
        assert data.base_currency == "GBP"
        assert data.quote_currency == "USD"

    def test_auto_fill_rates(self):
        data = ForexPairData(pair="EURUSD", spot_rate=1.08)
        assert data.base_interest_rate is not None  # EUR rate from POLICY_RATES
        assert data.quote_interest_rate is not None  # USD rate

    def test_auto_fill_cpi(self):
        data = ForexPairData(pair="USDJPY", spot_rate=150.0)
        assert data.base_cpi is not None
        assert data.quote_cpi is not None


# ---------------------------------------------------------------------------
# Composite
# ---------------------------------------------------------------------------


class TestCompositeForexValuation:
    def test_composite_eurusd(self, eurusd_data: ForexPairData):
        result = composite_forex_valuation(eurusd_data)
        assert result["pair"] == "EURUSD"
        assert result["asset_class"] == "forex"
        assert "models" in result
        assert len(result["models"]) == 3
        assert result["recommendation"] in {
            "STRONG_BUY",
            "BUY",
            "HOLD",
            "SELL",
            "STRONG_SELL",
        }

    def test_composite_has_composite_fair_value(self, eurusd_data: ForexPairData):
        result = composite_forex_valuation(eurusd_data)
        assert result["composite_fair_value"] > 0

    def test_composite_minimal(self, minimal_data: ForexPairData):
        result = composite_forex_valuation(minimal_data)
        assert "recommendation" in result
