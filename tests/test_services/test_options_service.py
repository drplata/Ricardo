"""
Options Service Tests

Comprehensive tests for:
- Black-Scholes pricing (calls, puts, edge cases)
- Greeks calculation (delta, gamma, theta, vega, rho)
- Implied volatility (Newton-Raphson)
- Strategy building (single leg, spreads, multi-leg)
- Strategy analysis (P&L, breakevens, risk/reward)
- Recommendations engine
"""

import math
from datetime import UTC, datetime, timedelta

import pytest

from src.services.options_service import (
    BlackScholesCalculator,
    Greeks,
    OptionContract,
    OptionLeg,
    OptionsService,
    OptionsStrategy,
    OptionType,
    StrategyType,
    get_options_service,
)

# =============================================================================
# FIXTURES
# =============================================================================


@pytest.fixture
def calculator():
    return BlackScholesCalculator()


@pytest.fixture
def service():
    return OptionsService(risk_free_rate=0.05)


@pytest.fixture
def sample_contract():
    return OptionContract(
        symbol="AAPL260320C00175000",
        underlying="AAPL",
        option_type=OptionType.CALL,
        strike=175.0,
        expiration=datetime.now(UTC) + timedelta(days=30),
        bid=5.00,
        ask=5.20,
        last=5.10,
        volume=1200,
        open_interest=5000,
        delta=0.55,
        gamma=0.03,
        theta=-0.05,
        vega=0.15,
        rho=0.02,
        implied_volatility=0.30,
    )


# =============================================================================
# OPTION CONTRACT TESTS
# =============================================================================


class TestOptionContract:
    """Test OptionContract dataclass."""

    def test_mid_price_bid_ask(self, sample_contract):
        mid = sample_contract.mid_price()
        assert mid == pytest.approx(5.10, abs=0.01)

    def test_mid_price_no_bid_ask_uses_last(self):
        contract = OptionContract(
            symbol="X",
            underlying="X",
            option_type=OptionType.CALL,
            strike=100,
            expiration=datetime.now(UTC),
            bid=None,
            ask=None,
            last=3.50,
        )
        assert contract.mid_price() == 3.50

    def test_mid_price_all_none(self):
        contract = OptionContract(
            symbol="X",
            underlying="X",
            option_type=OptionType.CALL,
            strike=100,
            expiration=datetime.now(UTC),
        )
        assert contract.mid_price() is None

    def test_to_dict(self, sample_contract):
        d = sample_contract.to_dict()
        assert d["underlying"] == "AAPL"
        assert d["option_type"] == "call"
        assert d["strike"] == 175.0
        assert d["volume"] == 1200
        assert d["open_interest"] == 5000
        assert d["delta"] == 0.55
        assert d["implied_volatility"] == 0.30


class TestOptionLeg:
    """Test OptionLeg dataclass."""

    def test_cost_long(self, sample_contract):
        leg = OptionLeg(contract=sample_contract, quantity=1)
        # mid_price ≈ 5.10, × 1 × 100 = 510
        assert leg.cost() == pytest.approx(510.0, abs=5)

    def test_cost_short(self, sample_contract):
        leg = OptionLeg(contract=sample_contract, quantity=-1)
        assert leg.cost() == pytest.approx(-510.0, abs=5)


class TestOptionsStrategy:
    """Test OptionsStrategy dataclass."""

    def test_total_cost_options_only(self, sample_contract):
        leg = OptionLeg(contract=sample_contract, quantity=1)
        strategy = OptionsStrategy(
            name="Long Call",
            strategy_type=StrategyType.LONG_CALL,
            legs=[leg],
            underlying_price=175.0,
            underlying_symbol="AAPL",
        )
        assert strategy.total_cost() == pytest.approx(510.0, abs=5)

    def test_total_cost_with_stock(self, sample_contract):
        leg = OptionLeg(contract=sample_contract, quantity=-1)  # short call
        strategy = OptionsStrategy(
            name="Covered Call",
            strategy_type=StrategyType.COVERED_CALL,
            legs=[leg],
            underlying_price=175.0,
            underlying_symbol="AAPL",
            stock_quantity=100,
        )
        # stock: 100 × 175 = 17500, option: ~-510
        total = strategy.total_cost()
        assert total == pytest.approx(17500 - 510, abs=10)

    def test_to_dict(self, sample_contract):
        leg = OptionLeg(contract=sample_contract, quantity=1)
        strategy = OptionsStrategy(
            name="Long Call",
            strategy_type=StrategyType.LONG_CALL,
            legs=[leg],
            underlying_price=175.0,
            underlying_symbol="AAPL",
        )
        d = strategy.to_dict()
        assert d["name"] == "Long Call"
        assert d["strategy_type"] == "long_call"
        assert d["underlying_symbol"] == "AAPL"
        assert len(d["legs"]) == 1
        assert "total_cost" in d


class TestGreeks:
    """Test Greeks dataclass."""

    def test_to_dict(self):
        g = Greeks(delta=0.5523, gamma=0.0312, theta=-0.0456, vega=0.1234, rho=0.0211)
        d = g.to_dict()
        assert d["delta"] == 0.5523
        assert d["gamma"] == 0.0312
        assert d["theta"] == -0.0456
        assert d["vega"] == 0.1234
        assert d["rho"] == 0.0211


# =============================================================================
# BLACK-SCHOLES CALCULATOR TESTS
# =============================================================================


class TestBlackScholesD1D2:
    """Test d1 and d2 parameters."""

    def test_d1_atm_option(self, calculator):
        # ATM: S=K=100, T=1yr, r=0.05, σ=0.20
        d1 = calculator.d1(100, 100, 1.0, 0.05, 0.20)
        # Expected: (ln(1) + (0.05 + 0.02)*1) / (0.20*1) = 0.07/0.20 = 0.35
        assert d1 == pytest.approx(0.35, abs=0.01)

    def test_d2_atm_option(self, calculator):
        d2 = calculator.d2(100, 100, 1.0, 0.05, 0.20)
        d1 = calculator.d1(100, 100, 1.0, 0.05, 0.20)
        assert d2 == pytest.approx(d1 - 0.20, abs=0.01)

    def test_d1_zero_time(self, calculator):
        assert calculator.d1(100, 100, 0, 0.05, 0.20) == 0.0

    def test_d2_zero_volatility(self, calculator):
        assert calculator.d2(100, 100, 1.0, 0.05, 0) == 0.0


class TestBlackScholesCallPrice:
    """Test call option pricing."""

    def test_atm_call(self, calculator):
        # ATM call: S=100, K=100, T=1yr, r=5%, σ=20%
        price = calculator.call_price(100, 100, 1.0, 0.05, 0.20)
        # Expected ≈ $10.45
        assert 8 < price < 13

    def test_deep_itm_call(self, calculator):
        # Deep ITM: S=150, K=100
        price = calculator.call_price(150, 100, 1.0, 0.05, 0.20)
        # Should be close to intrinsic: 150 - 100*exp(-0.05) ≈ 54.88
        assert price > 50

    def test_deep_otm_call(self, calculator):
        # Deep OTM: S=50, K=100
        price = calculator.call_price(50, 100, 1.0, 0.05, 0.20)
        assert price < 0.5  # Almost worthless

    def test_expired_call_itm(self, calculator):
        # At expiration, ITM
        price = calculator.call_price(110, 100, 0, 0.05, 0.20)
        assert price == 10.0

    def test_expired_call_otm(self, calculator):
        # At expiration, OTM
        price = calculator.call_price(90, 100, 0, 0.05, 0.20)
        assert price == 0.0

    def test_call_price_increases_with_volatility(self, calculator):
        low_vol = calculator.call_price(100, 100, 1.0, 0.05, 0.15)
        high_vol = calculator.call_price(100, 100, 1.0, 0.05, 0.40)
        assert high_vol > low_vol

    def test_call_price_increases_with_time(self, calculator):
        short = calculator.call_price(100, 100, 0.1, 0.05, 0.20)
        long = calculator.call_price(100, 100, 1.0, 0.05, 0.20)
        assert long > short


class TestBlackScholesPutPrice:
    """Test put option pricing."""

    def test_atm_put(self, calculator):
        price = calculator.put_price(100, 100, 1.0, 0.05, 0.20)
        assert 3 < price < 8

    def test_deep_itm_put(self, calculator):
        # Deep ITM put: S=50, K=100
        price = calculator.put_price(50, 100, 1.0, 0.05, 0.20)
        assert price > 40

    def test_deep_otm_put(self, calculator):
        # Deep OTM put: S=150, K=100
        price = calculator.put_price(150, 100, 1.0, 0.05, 0.20)
        assert price < 0.5

    def test_expired_put_itm(self, calculator):
        price = calculator.put_price(90, 100, 0, 0.05, 0.20)
        assert price == 10.0

    def test_expired_put_otm(self, calculator):
        price = calculator.put_price(110, 100, 0, 0.05, 0.20)
        assert price == 0.0

    def test_put_call_parity(self, calculator):
        """Verify put-call parity: C - P = S - K*exp(-rT)"""
        S, K, T, r, sigma = 100, 100, 1.0, 0.05, 0.20
        C = calculator.call_price(S, K, T, r, sigma)
        P = calculator.put_price(S, K, T, r, sigma)
        expected = S - K * math.exp(-r * T)
        assert C - P == pytest.approx(expected, abs=0.01)


class TestBlackScholesGenericPrice:
    """Test the generic price() method."""

    def test_price_call(self, calculator):
        p1 = calculator.price(OptionType.CALL, 100, 100, 1.0, 0.05, 0.20)
        p2 = calculator.call_price(100, 100, 1.0, 0.05, 0.20)
        assert p1 == p2

    def test_price_put(self, calculator):
        p1 = calculator.price(OptionType.PUT, 100, 100, 1.0, 0.05, 0.20)
        p2 = calculator.put_price(100, 100, 1.0, 0.05, 0.20)
        assert p1 == p2


# =============================================================================
# GREEKS TESTS
# =============================================================================


class TestGreeksCalculation:
    """Test Greeks calculations."""

    def test_call_delta_atm(self, calculator):
        g = calculator.calculate_greeks(OptionType.CALL, 100, 100, 1.0, 0.05, 0.20)
        # ATM call delta ≈ 0.5 (slightly above due to drift)
        assert 0.50 < g.delta < 0.70

    def test_put_delta_atm(self, calculator):
        g = calculator.calculate_greeks(OptionType.PUT, 100, 100, 1.0, 0.05, 0.20)
        # ATM put delta ≈ -0.36 (shifted from -0.5 due to drift/risk-free rate)
        assert -0.20 > g.delta > -0.70

    def test_call_delta_deep_itm(self, calculator):
        g = calculator.calculate_greeks(OptionType.CALL, 200, 100, 1.0, 0.05, 0.20)
        assert g.delta > 0.95  # Approaches 1

    def test_put_delta_deep_itm(self, calculator):
        g = calculator.calculate_greeks(OptionType.PUT, 50, 100, 1.0, 0.05, 0.20)
        assert g.delta < -0.95  # Approaches -1

    def test_gamma_positive(self, calculator):
        g = calculator.calculate_greeks(OptionType.CALL, 100, 100, 1.0, 0.05, 0.20)
        assert g.gamma > 0

    def test_gamma_highest_atm(self, calculator):
        atm = calculator.calculate_greeks(OptionType.CALL, 100, 100, 0.1, 0.05, 0.20)
        otm = calculator.calculate_greeks(OptionType.CALL, 80, 100, 0.1, 0.05, 0.20)
        assert atm.gamma > otm.gamma

    def test_theta_negative_long_call(self, calculator):
        g = calculator.calculate_greeks(OptionType.CALL, 100, 100, 1.0, 0.05, 0.20)
        assert g.theta < 0  # Long calls decay

    def test_vega_positive(self, calculator):
        g = calculator.calculate_greeks(OptionType.CALL, 100, 100, 1.0, 0.05, 0.20)
        assert g.vega > 0

    def test_call_rho_positive(self, calculator):
        g = calculator.calculate_greeks(OptionType.CALL, 100, 100, 1.0, 0.05, 0.20)
        assert g.rho > 0

    def test_put_rho_negative(self, calculator):
        g = calculator.calculate_greeks(OptionType.PUT, 100, 100, 1.0, 0.05, 0.20)
        assert g.rho < 0

    def test_greeks_at_expiration(self, calculator):
        # ITM at expiration
        g = calculator.calculate_greeks(OptionType.CALL, 110, 100, 0, 0.05, 0.20)
        assert g.delta == 1.0  # Fully in-the-money
        assert g.gamma == 0.0
        assert g.theta == 0.0
        assert g.vega == 0.0

    def test_greeks_at_expiration_otm(self, calculator):
        # OTM at expiration
        g = calculator.calculate_greeks(OptionType.CALL, 90, 100, 0, 0.05, 0.20)
        assert g.delta == 0.0  # Out-of-the-money, worthless

    def test_call_put_gamma_equal(self, calculator):
        """Gamma is the same for calls and puts at same strike."""
        gc = calculator.calculate_greeks(OptionType.CALL, 100, 100, 1.0, 0.05, 0.20)
        gp = calculator.calculate_greeks(OptionType.PUT, 100, 100, 1.0, 0.05, 0.20)
        assert gc.gamma == pytest.approx(gp.gamma, abs=1e-6)

    def test_call_put_vega_equal(self, calculator):
        """Vega is the same for calls and puts at same strike."""
        gc = calculator.calculate_greeks(OptionType.CALL, 100, 100, 1.0, 0.05, 0.20)
        gp = calculator.calculate_greeks(OptionType.PUT, 100, 100, 1.0, 0.05, 0.20)
        assert gc.vega == pytest.approx(gp.vega, abs=1e-6)


# =============================================================================
# IMPLIED VOLATILITY TESTS
# =============================================================================


class TestImpliedVolatility:
    """Test IV calculation via Newton-Raphson."""

    def test_round_trip_call(self, calculator):
        """Price a call, then recover IV from that price."""
        sigma = 0.30
        price = calculator.call_price(100, 100, 0.5, 0.05, sigma)
        iv = calculator.implied_volatility(OptionType.CALL, price, 100, 100, 0.5, 0.05)
        assert iv is not None
        assert iv == pytest.approx(sigma, abs=0.005)

    def test_round_trip_put(self, calculator):
        sigma = 0.25
        price = calculator.put_price(100, 100, 0.5, 0.05, sigma)
        iv = calculator.implied_volatility(OptionType.PUT, price, 100, 100, 0.5, 0.05)
        assert iv is not None
        assert iv == pytest.approx(sigma, abs=0.005)

    def test_iv_returns_none_expired(self, calculator):
        iv = calculator.implied_volatility(OptionType.CALL, 5.0, 100, 100, 0, 0.05)
        assert iv is None

    def test_iv_returns_none_zero_price(self, calculator):
        iv = calculator.implied_volatility(OptionType.CALL, 0, 100, 100, 0.5, 0.05)
        assert iv is None

    def test_iv_high_volatility(self, calculator):
        """Should handle high-vol scenarios."""
        sigma = 1.5
        price = calculator.call_price(100, 100, 0.5, 0.05, sigma)
        iv = calculator.implied_volatility(OptionType.CALL, price, 100, 100, 0.5, 0.05)
        assert iv is not None
        assert iv == pytest.approx(sigma, abs=0.05)


# =============================================================================
# OPTIONS SERVICE TESTS
# =============================================================================


class TestOptionsPricing:
    """Test OptionsService.price_option()."""

    def test_price_call(self, service):
        result = service.price_option(OptionType.CALL, 100, 100, 30, 0.25)
        assert "theoretical_price" in result
        assert result["theoretical_price"] > 0
        assert result["option_type"] == "call"
        assert result["stock_price"] == 100
        assert result["strike"] == 100

    def test_price_put(self, service):
        result = service.price_option(OptionType.PUT, 100, 100, 30, 0.25)
        assert result["theoretical_price"] > 0
        assert result["option_type"] == "put"

    def test_price_greeks_present(self, service):
        result = service.price_option(OptionType.CALL, 100, 100, 30, 0.25)
        greeks = result["greeks"]
        assert "delta" in greeks
        assert "gamma" in greeks
        assert "theta" in greeks
        assert "vega" in greeks
        assert "rho" in greeks

    def test_price_intrinsic_value_itm_call(self, service):
        result = service.price_option(OptionType.CALL, 110, 100, 30, 0.25)
        assert result["intrinsic_value"] == 10.0

    def test_price_intrinsic_value_otm_call(self, service):
        result = service.price_option(OptionType.CALL, 90, 100, 30, 0.25)
        assert result["intrinsic_value"] == 0.0

    def test_price_intrinsic_value_itm_put(self, service):
        result = service.price_option(OptionType.PUT, 90, 100, 30, 0.25)
        assert result["intrinsic_value"] == 10.0

    def test_price_time_value_positive(self, service):
        result = service.price_option(OptionType.CALL, 100, 100, 30, 0.25)
        assert result["time_value"] > 0


class TestOptionsIV:
    """Test OptionsService.calculate_iv()."""

    def test_calculate_iv_round_trip(self, service):
        pricing = service.price_option(OptionType.CALL, 150, 150, 45, 0.30)
        iv = service.calculate_iv(OptionType.CALL, pricing["theoretical_price"], 150, 150, 45)
        assert iv is not None
        assert iv == pytest.approx(0.30, abs=0.01)


# =============================================================================
# STRATEGY BUILDING TESTS
# =============================================================================


class TestBuildStrategy:
    """Test OptionsService.build_strategy()."""

    def test_long_call(self, service):
        strategy = service.build_strategy(
            StrategyType.LONG_CALL, "AAPL", 175.0, 0.30, 30, strike=175
        )
        assert strategy.strategy_type == StrategyType.LONG_CALL
        assert len(strategy.legs) == 1
        assert strategy.legs[0].quantity == 1
        assert strategy.legs[0].contract.option_type == OptionType.CALL
        assert strategy.stock_quantity == 0

    def test_long_put(self, service):
        strategy = service.build_strategy(
            StrategyType.LONG_PUT, "AAPL", 175.0, 0.30, 30, strike=175
        )
        assert len(strategy.legs) == 1
        assert strategy.legs[0].quantity == 1
        assert strategy.legs[0].contract.option_type == OptionType.PUT

    def test_covered_call(self, service):
        strategy = service.build_strategy(
            StrategyType.COVERED_CALL, "AAPL", 175.0, 0.30, 30, strike=180
        )
        assert len(strategy.legs) == 1
        assert strategy.legs[0].quantity == -1  # Short call
        assert strategy.stock_quantity == 100

    def test_protective_put(self, service):
        strategy = service.build_strategy(
            StrategyType.PROTECTIVE_PUT, "AAPL", 175.0, 0.30, 30, strike=165
        )
        assert len(strategy.legs) == 1
        assert strategy.legs[0].quantity == 1  # Long put
        assert strategy.stock_quantity == 100

    def test_bull_call_spread(self, service):
        strategy = service.build_strategy(
            StrategyType.BULL_CALL_SPREAD,
            "AAPL",
            175.0,
            0.30,
            30,
            strike=175,
            width=5,
        )
        assert len(strategy.legs) == 2
        # Long lower strike call
        assert strategy.legs[0].quantity == 1
        assert strategy.legs[0].contract.strike == 175
        # Short higher strike call
        assert strategy.legs[1].quantity == -1
        assert strategy.legs[1].contract.strike == 180

    def test_bear_put_spread(self, service):
        strategy = service.build_strategy(
            StrategyType.BEAR_PUT_SPREAD,
            "AAPL",
            175.0,
            0.30,
            30,
            strike=175,
            width=5,
        )
        assert len(strategy.legs) == 2
        # Long higher strike put
        assert strategy.legs[0].quantity == 1
        assert strategy.legs[0].contract.strike == 175
        # Short lower strike put
        assert strategy.legs[1].quantity == -1
        assert strategy.legs[1].contract.strike == 170

    def test_long_straddle(self, service):
        strategy = service.build_strategy(
            StrategyType.LONG_STRADDLE, "AAPL", 175.0, 0.30, 30, strike=175
        )
        assert len(strategy.legs) == 2
        types = {leg.contract.option_type for leg in strategy.legs}
        assert types == {OptionType.CALL, OptionType.PUT}
        for leg in strategy.legs:
            assert leg.quantity == 1
            assert leg.contract.strike == 175

    def test_iron_condor(self, service):
        strategy = service.build_strategy(
            StrategyType.IRON_CONDOR,
            "AAPL",
            175.0,
            0.30,
            30,
            put_strike=166,
            call_strike=184,
            width=5,
        )
        assert len(strategy.legs) == 4
        # Should have 2 puts and 2 calls
        puts = [leg for leg in strategy.legs if leg.contract.option_type == OptionType.PUT]
        calls = [leg for leg in strategy.legs if leg.contract.option_type == OptionType.CALL]
        assert len(puts) == 2
        assert len(calls) == 2

    def test_unsupported_strategy_raises(self, service):
        with pytest.raises(ValueError, match="not yet implemented"):
            service.build_strategy(StrategyType.CALENDAR_SPREAD, "AAPL", 175.0, 0.30, 30)

    def test_strategy_to_dict(self, service):
        strategy = service.build_strategy(
            StrategyType.LONG_CALL, "AAPL", 175.0, 0.30, 30, strike=175
        )
        d = strategy.to_dict()
        assert d["name"] == "Long Call"
        assert d["strategy_type"] == "long_call"
        assert d["underlying_symbol"] == "AAPL"
        assert "legs" in d
        assert "total_cost" in d

    def test_contract_symbol_format(self, service):
        strategy = service.build_strategy(
            StrategyType.LONG_CALL, "AAPL", 175.0, 0.30, 30, strike=175
        )
        sym = strategy.legs[0].contract.symbol
        assert sym.startswith("AAPL")
        assert "C" in sym  # Call


# =============================================================================
# STRATEGY ANALYSIS TESTS
# =============================================================================


class TestAnalyzeStrategy:
    """Test OptionsService.analyze_strategy()."""

    def test_long_call_analysis(self, service):
        strategy = service.build_strategy(
            StrategyType.LONG_CALL, "AAPL", 175.0, 0.30, 30, strike=175
        )
        result = service.analyze_strategy(strategy)

        assert result["strategy_type"] == "long_call"
        assert "cost" in result
        assert "max_profit" in result
        assert "max_loss" in result
        assert "breakeven_points" in result
        assert "pnl_curve" in result
        assert "total_delta" in result
        assert "risk_reward_ratio" in result

    def test_long_call_max_loss_limited(self, service):
        strategy = service.build_strategy(
            StrategyType.LONG_CALL, "AAPL", 175.0, 0.30, 30, strike=175
        )
        result = service.analyze_strategy(strategy)
        # Max loss for long call is the premium paid (negative)
        assert isinstance(result["max_loss"], float)
        assert result["max_loss"] < 0

    def test_covered_call_has_stock_component(self, service):
        strategy = service.build_strategy(
            StrategyType.COVERED_CALL, "AAPL", 175.0, 0.30, 30, strike=185
        )
        result = service.analyze_strategy(strategy)
        # Should have meaningful cost (includes 100 shares)
        assert result["cost"] > 10000

    def test_bull_call_spread_analysis(self, service):
        strategy = service.build_strategy(
            StrategyType.BULL_CALL_SPREAD,
            "AAPL",
            175.0,
            0.30,
            30,
            strike=175,
            width=10,
        )
        result = service.analyze_strategy(strategy)
        # Max profit and loss should both be bounded
        assert isinstance(result["max_profit"], float)
        assert isinstance(result["max_loss"], float)

    def test_pnl_curve_has_entries(self, service):
        strategy = service.build_strategy(
            StrategyType.LONG_CALL, "AAPL", 175.0, 0.30, 30, strike=175
        )
        result = service.analyze_strategy(strategy)
        assert len(result["pnl_curve"]) == 61  # 61 price points
        for point in result["pnl_curve"]:
            assert "price" in point
            assert "pnl" in point

    def test_breakeven_long_call(self, service):
        strategy = service.build_strategy(
            StrategyType.LONG_CALL, "AAPL", 175.0, 0.30, 30, strike=175
        )
        result = service.analyze_strategy(strategy)
        # Long call breakeven should be above the strike
        assert len(result["breakeven_points"]) >= 1
        assert result["breakeven_points"][0] > 175.0

    def test_iron_condor_two_breakevens(self, service):
        strategy = service.build_strategy(
            StrategyType.IRON_CONDOR,
            "AAPL",
            175.0,
            0.30,
            30,
            put_strike=165,
            call_strike=185,
            width=5,
        )
        result = service.analyze_strategy(strategy)
        assert len(result["breakeven_points"]) == 2


# =============================================================================
# STRATEGY RECOMMENDATIONS TESTS
# =============================================================================


class TestStrategyRecommendations:
    """Test OptionsService.get_strategy_recommendations()."""

    def test_bullish_low_risk(self, service):
        recs = service.get_strategy_recommendations("bullish", "low", 100)
        assert len(recs) >= 1
        assert recs[0]["strategy"] == StrategyType.COVERED_CALL

    def test_bullish_moderate_risk(self, service):
        recs = service.get_strategy_recommendations("bullish", "moderate", 100)
        assert recs[0]["strategy"] == StrategyType.BULL_CALL_SPREAD

    def test_bullish_high_risk(self, service):
        recs = service.get_strategy_recommendations("bullish", "high", 100)
        assert recs[0]["strategy"] == StrategyType.LONG_CALL

    def test_bearish_low_risk(self, service):
        recs = service.get_strategy_recommendations("bearish", "low", 100)
        assert recs[0]["strategy"] == StrategyType.PROTECTIVE_PUT

    def test_bearish_moderate_risk(self, service):
        recs = service.get_strategy_recommendations("bearish", "moderate", 100)
        assert recs[0]["strategy"] == StrategyType.BEAR_PUT_SPREAD

    def test_bearish_high_risk(self, service):
        recs = service.get_strategy_recommendations("bearish", "high", 100)
        assert recs[0]["strategy"] == StrategyType.LONG_PUT

    def test_neutral_outlook(self, service):
        recs = service.get_strategy_recommendations("neutral", "moderate", 100)
        assert recs[0]["strategy"] == StrategyType.IRON_CONDOR

    def test_volatile_outlook(self, service):
        recs = service.get_strategy_recommendations("volatile", "high", 100)
        assert recs[0]["strategy"] == StrategyType.LONG_STRADDLE

    def test_recommendation_fields(self, service):
        recs = service.get_strategy_recommendations("bullish", "low", 100)
        rec = recs[0]
        assert "strategy" in rec
        assert "description" in rec
        assert "risk_level" in rec
        assert "max_loss" in rec


# =============================================================================
# SINGLETON TEST
# =============================================================================


class TestSingleton:
    """Test get_options_service singleton."""

    def test_singleton_returns_same_instance(self):
        s1 = get_options_service()
        s2 = get_options_service()
        assert s1 is s2

    def test_singleton_is_options_service(self):
        s = get_options_service()
        assert isinstance(s, OptionsService)
