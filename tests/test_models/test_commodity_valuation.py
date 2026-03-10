"""Tests for src/models/commodity_valuation.py — 0% coverage → full coverage."""

from __future__ import annotations

from src.models.commodity_valuation import (
    CommodityData,
    CommodityValuationResult,
    _get_commodity_group,
    composite_commodity_valuation,
    cost_of_carry,
    implied_convenience_yield,
    seasonal_bias,
    supply_demand_score,
)

# ---------------------------------------------------------------------------
# CommodityData dataclass
# ---------------------------------------------------------------------------


class TestCommodityData:
    def test_defaults(self):
        cd = CommodityData()
        assert cd.ticker == ""
        assert cd.spot_price == 0.0
        assert cd.futures_price == 0.0
        assert cd.futures_expiry_days == 30
        # risk_free_rate is now resolved live via MacroDataService;
        # just verify it's a sane positive decimal, not a specific value.
        assert 0.01 <= cd.risk_free_rate <= 0.15

    def test_custom(self):
        cd = CommodityData(
            ticker="CL",
            name="Crude Oil",
            spot_price=75.0,
            futures_price=76.0,
            futures_expiry_days=60,
            storage_cost_annual=3.0,
            convenience_yield=0.02,
            inventory_level="low",
            demand_trend="rising",
            supply_trend="falling",
            seasonal_month=6,
        )
        assert cd.ticker == "CL"
        assert cd.spot_price == 75.0


# ---------------------------------------------------------------------------
# CommodityValuationResult
# ---------------------------------------------------------------------------


class TestCommodityValuationResult:
    def test_defaults(self):
        r = CommodityValuationResult(ticker="GC")
        assert r.asset_class == "commodity"
        assert r.recommendation == "hold"
        assert r.errors == []

    def test_to_dict_keys(self):
        r = CommodityValuationResult(ticker="X")
        d = r.to_dict()
        expected_keys = {
            "ticker",
            "asset_class",
            "theoretical_futures_price",
            "basis",
            "basis_pct",
            "market_structure",
            "implied_convenience_yield",
            "carry_cost_annual",
            "supply_demand_score",
            "seasonal_bias",
            "recommendation",
            "confidence",
            "errors",
        }
        assert set(d.keys()) == expected_keys

    def test_to_dict_rounding(self):
        r = CommodityValuationResult(
            ticker="SI",
            theoretical_futures_price=25.123456789,
            confidence=0.7654321,
        )
        d = r.to_dict()
        assert d["theoretical_futures_price"] == round(25.123456789, 4)
        assert d["confidence"] == round(0.7654321, 4)


# ---------------------------------------------------------------------------
# _get_commodity_group
# ---------------------------------------------------------------------------


class TestGetCommodityGroup:
    def test_energy(self):
        assert _get_commodity_group("CL") == "energy"
        assert _get_commodity_group("NG") == "energy"
        assert _get_commodity_group("USO") == "energy"

    def test_metal(self):
        assert _get_commodity_group("GC") == "metal"
        assert _get_commodity_group("GLD") == "metal"

    def test_grain(self):
        assert _get_commodity_group("ZC") == "grain"
        assert _get_commodity_group("ZW") == "grain"

    def test_unknown_defaults(self):
        assert _get_commodity_group("UNKNOWN") == "default"

    def test_case_insensitive(self):
        assert _get_commodity_group("cl") == "energy"

    def test_ticker_with_separator(self):
        assert _get_commodity_group("CL=F") == "energy"
        assert _get_commodity_group("CL/USD") == "energy"


# ---------------------------------------------------------------------------
# cost_of_carry
# ---------------------------------------------------------------------------


class TestCostOfCarry:
    def test_basic(self):
        cd = CommodityData(
            spot_price=75.0,
            futures_expiry_days=90,
            risk_free_rate=0.05,
            storage_cost_annual=2.0,
            convenience_yield=0.01,
        )
        result = cost_of_carry(cd)
        assert result > 0

    def test_zero_spot_returns_zero(self):
        cd = CommodityData(spot_price=0.0, futures_expiry_days=30)
        assert cost_of_carry(cd) == 0.0

    def test_zero_expiry_returns_zero(self):
        cd = CommodityData(spot_price=75.0, futures_expiry_days=0)
        assert cost_of_carry(cd) == 0.0

    def test_positive_carry_cost(self):
        """With no convenience yield, futures > spot (contango)."""
        cd = CommodityData(
            spot_price=100.0,
            futures_expiry_days=365,
            risk_free_rate=0.05,
            storage_cost_annual=0.0,
            convenience_yield=0.0,
        )
        result = cost_of_carry(cd)
        assert result > 100.0  # Should be above spot

    def test_high_convenience_yield_backwardation(self):
        """If convenience yield > carry cost, futures < spot."""
        cd = CommodityData(
            spot_price=100.0,
            futures_expiry_days=365,
            risk_free_rate=0.02,
            storage_cost_annual=0.0,
            convenience_yield=0.10,
        )
        result = cost_of_carry(cd)
        assert result < 100.0


# ---------------------------------------------------------------------------
# implied_convenience_yield
# ---------------------------------------------------------------------------


class TestImpliedConvenienceYield:
    def test_basic(self):
        cd = CommodityData(
            spot_price=100.0,
            futures_price=102.0,
            futures_expiry_days=365,
            risk_free_rate=0.05,
            storage_cost_annual=0.0,
        )
        icy = implied_convenience_yield(cd)
        # Should be roughly risk_free_rate - ln(F/S)/T
        assert isinstance(icy, float)

    def test_zero_spot_returns_zero(self):
        cd = CommodityData(spot_price=0.0, futures_price=100.0, futures_expiry_days=30)
        assert implied_convenience_yield(cd) == 0.0

    def test_zero_futures_returns_zero(self):
        cd = CommodityData(spot_price=100.0, futures_price=0.0, futures_expiry_days=30)
        assert implied_convenience_yield(cd) == 0.0

    def test_zero_expiry_returns_zero(self):
        cd = CommodityData(spot_price=100.0, futures_price=100.0, futures_expiry_days=0)
        assert implied_convenience_yield(cd) == 0.0

    def test_backwardation_positive_cy(self):
        """Backwardation (F < S) implies high convenience yield."""
        cd = CommodityData(
            spot_price=100.0,
            futures_price=95.0,
            futures_expiry_days=365,
            risk_free_rate=0.03,
        )
        icy = implied_convenience_yield(cd)
        assert icy > 0


# ---------------------------------------------------------------------------
# supply_demand_score
# ---------------------------------------------------------------------------


class TestSupplyDemandScore:
    def test_bullish(self):
        cd = CommodityData(
            inventory_level="low",
            demand_trend="rising",
            supply_trend="falling",
        )
        score = supply_demand_score(cd)
        assert score > 0.5

    def test_bearish(self):
        cd = CommodityData(
            inventory_level="high",
            demand_trend="falling",
            supply_trend="rising",
        )
        score = supply_demand_score(cd)
        assert score < -0.5

    def test_neutral(self):
        cd = CommodityData(
            inventory_level="normal",
            demand_trend="stable",
            supply_trend="stable",
        )
        score = supply_demand_score(cd)
        assert score == 0.0

    def test_unknown_values_ignored(self):
        cd = CommodityData(
            inventory_level="unknown",
            demand_trend="xyz",
            supply_trend="abc",
        )
        assert supply_demand_score(cd) == 0.0

    def test_clamped_to_range(self):
        cd = CommodityData(
            inventory_level="low",
            demand_trend="rising",
            supply_trend="falling",
        )
        score = supply_demand_score(cd)
        assert -1.0 <= score <= 1.0


# ---------------------------------------------------------------------------
# seasonal_bias
# ---------------------------------------------------------------------------


class TestSeasonalBias:
    def test_energy_summer_bullish(self):
        bias = seasonal_bias("CL", 6)  # June, energy
        assert bias == "bullish"

    def test_energy_winter_bearish(self):
        bias = seasonal_bias("CL", 11)  # November, energy
        assert bias == "bearish"

    def test_metal_neutral(self):
        bias = seasonal_bias("GC", 5)
        assert bias == "neutral"

    def test_unknown_ticker_neutral(self):
        bias = seasonal_bias("UNKNOWN", 6)
        assert bias == "neutral"

    def test_grain_harvest_bearish(self):
        bias = seasonal_bias("ZC", 9)  # September, corn harvest
        assert bias == "bearish"


# ---------------------------------------------------------------------------
# composite_commodity_valuation
# ---------------------------------------------------------------------------


class TestCompositeCommodityValuation:
    def test_full_pipeline(self):
        cd = CommodityData(
            ticker="CL",
            name="Crude Oil",
            spot_price=75.0,
            futures_price=76.5,
            futures_expiry_days=60,
            storage_cost_annual=3.0,
            convenience_yield=0.02,
            risk_free_rate=0.05,
            inventory_level="low",
            demand_trend="rising",
            supply_trend="stable",
            seasonal_month=6,
        )
        result = composite_commodity_valuation(cd)
        assert result["ticker"] == "CL"
        assert result["asset_class"] == "commodity"
        assert result["market_structure"] in ("contango", "backwardation")
        assert result["supply_demand_score"] > 0  # bullish setup
        assert result["seasonal_bias"] in ("bullish", "neutral", "bearish")
        assert result["recommendation"] in ("buy", "sell", "hold")

    def test_contango_structure(self):
        """Futures > Spot → contango."""
        cd = CommodityData(
            ticker="GC",
            spot_price=2000,
            futures_price=2020,
            futures_expiry_days=90,
        )
        result = composite_commodity_valuation(cd)
        assert result["market_structure"] == "contango"
        assert result["basis"] > 0
        assert result["basis_pct"] > 0

    def test_backwardation_structure(self):
        """Futures < Spot → backwardation."""
        cd = CommodityData(
            ticker="CL",
            spot_price=80,
            futures_price=78,
            futures_expiry_days=30,
        )
        result = composite_commodity_valuation(cd)
        assert result["market_structure"] == "backwardation"
        assert result["basis"] < 0

    def test_zero_prices_graceful(self):
        cd = CommodityData(ticker="X", spot_price=0, futures_price=0)
        result = composite_commodity_valuation(cd)
        assert result["theoretical_futures_price"] == 0.0
        assert result["basis"] == 0.0

    def test_no_seasonal_month(self):
        cd = CommodityData(
            ticker="GC",
            spot_price=2000,
            futures_price=2010,
            futures_expiry_days=30,
            seasonal_month=0,
        )
        result = composite_commodity_valuation(cd)
        assert result["seasonal_bias"] == ""

    def test_bearish_setup_sell(self):
        cd = CommodityData(
            ticker="ZC",
            spot_price=400,
            futures_price=420,
            futures_expiry_days=90,
            inventory_level="high",
            demand_trend="falling",
            supply_trend="rising",
        )
        result = composite_commodity_valuation(cd)
        assert result["supply_demand_score"] < 0
