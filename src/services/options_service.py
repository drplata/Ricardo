"""
Options Trading Service

Provides options pricing, Greeks calculation, and strategy building:
- Black-Scholes option pricing
- Greeks: Delta, Gamma, Theta, Vega, Rho
- Options strategies: Covered calls, spreads, straddles, etc.
- Options chain analysis
- IV rank and percentile
"""

import logging
import math
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from enum import StrEnum

import numpy as np
from scipy import stats

logger = logging.getLogger(__name__)


# =============================================================================
# ENUMS AND MODELS
# =============================================================================


class OptionType(StrEnum):
    """Option type."""

    CALL = "call"
    PUT = "put"


class OptionStyle(StrEnum):
    """Option exercise style."""

    AMERICAN = "american"
    EUROPEAN = "european"


class StrategyType(StrEnum):
    """Options strategy types."""

    # Single leg
    LONG_CALL = "long_call"
    LONG_PUT = "long_put"
    SHORT_CALL = "short_call"
    SHORT_PUT = "short_put"

    # Covered strategies
    COVERED_CALL = "covered_call"
    PROTECTIVE_PUT = "protective_put"
    COLLAR = "collar"

    # Spreads
    BULL_CALL_SPREAD = "bull_call_spread"
    BEAR_PUT_SPREAD = "bear_put_spread"
    BULL_PUT_SPREAD = "bull_put_spread"
    BEAR_CALL_SPREAD = "bear_call_spread"

    # Volatility strategies
    LONG_STRADDLE = "long_straddle"
    SHORT_STRADDLE = "short_straddle"
    LONG_STRANGLE = "long_strangle"
    SHORT_STRANGLE = "short_strangle"

    # Advanced
    IRON_CONDOR = "iron_condor"
    IRON_BUTTERFLY = "iron_butterfly"
    CALENDAR_SPREAD = "calendar_spread"
    DIAGONAL_SPREAD = "diagonal_spread"


@dataclass
class OptionContract:
    """Represents an option contract."""

    symbol: str
    underlying: str
    option_type: OptionType
    strike: float
    expiration: datetime
    style: OptionStyle = OptionStyle.AMERICAN

    # Market data
    bid: float | None = None
    ask: float | None = None
    last: float | None = None
    volume: int = 0
    open_interest: int = 0

    # Greeks (calculated)
    delta: float | None = None
    gamma: float | None = None
    theta: float | None = None
    vega: float | None = None
    rho: float | None = None

    # Implied volatility
    implied_volatility: float | None = None

    def mid_price(self) -> float | None:
        """Get mid price between bid and ask."""
        if self.bid is not None and self.ask is not None:
            return (self.bid + self.ask) / 2
        return self.last

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "underlying": self.underlying,
            "option_type": self.option_type.value,
            "strike": self.strike,
            "expiration": self.expiration.isoformat(),
            "style": self.style.value,
            "bid": self.bid,
            "ask": self.ask,
            "last": self.last,
            "volume": self.volume,
            "open_interest": self.open_interest,
            "delta": self.delta,
            "gamma": self.gamma,
            "theta": self.theta,
            "vega": self.vega,
            "rho": self.rho,
            "implied_volatility": self.implied_volatility,
        }


@dataclass
class OptionLeg:
    """A leg in an options strategy."""

    contract: OptionContract
    quantity: int  # Positive for long, negative for short

    def cost(self) -> float:
        """Calculate cost of this leg (per share, multiply by 100 for contract)."""
        price = self.contract.mid_price() or 0
        return price * self.quantity * 100


@dataclass
class OptionsStrategy:
    """An options strategy with multiple legs."""

    name: str
    strategy_type: StrategyType
    legs: list[OptionLeg]
    underlying_price: float
    underlying_symbol: str

    # Optional stock position
    stock_quantity: int = 0

    def total_cost(self) -> float:
        """Calculate total cost of the strategy."""
        options_cost = sum(leg.cost() for leg in self.legs)
        stock_cost = self.stock_quantity * self.underlying_price
        return options_cost + stock_cost

    def max_profit(self) -> float | None:
        """Calculate maximum profit (if bounded)."""
        # Implementation depends on strategy type
        return None

    def max_loss(self) -> float | None:
        """Calculate maximum loss (if bounded)."""
        return None

    def breakeven_points(self) -> list[float]:
        """Calculate breakeven points."""
        return []

    def to_dict(self) -> dict:
        return {
            "name": self.name,
            "strategy_type": self.strategy_type.value,
            "underlying_symbol": self.underlying_symbol,
            "underlying_price": self.underlying_price,
            "legs": [
                {
                    "contract": leg.contract.to_dict(),
                    "quantity": leg.quantity,
                    "cost": leg.cost(),
                }
                for leg in self.legs
            ],
            "stock_quantity": self.stock_quantity,
            "total_cost": self.total_cost(),
        }


@dataclass
class Greeks:
    """Option Greeks."""

    delta: float
    gamma: float
    theta: float
    vega: float
    rho: float

    def to_dict(self) -> dict:
        return {
            "delta": round(self.delta, 4),
            "gamma": round(self.gamma, 4),
            "theta": round(self.theta, 4),
            "vega": round(self.vega, 4),
            "rho": round(self.rho, 4),
        }


# =============================================================================
# BLACK-SCHOLES PRICING
# =============================================================================


class BlackScholesCalculator:
    """
    Black-Scholes option pricing model.

    Calculates theoretical option prices and Greeks for European options.
    For American options, this provides an approximation.
    """

    @staticmethod
    def d1(S: float, K: float, T: float, r: float, sigma: float) -> float:
        """Calculate d1 parameter."""
        if T <= 0 or sigma <= 0:
            return 0.0
        return (math.log(S / K) + (r + 0.5 * sigma**2) * T) / (sigma * math.sqrt(T))

    @staticmethod
    def d2(S: float, K: float, T: float, r: float, sigma: float) -> float:
        """Calculate d2 parameter."""
        if T <= 0 or sigma <= 0:
            return 0.0
        d1 = BlackScholesCalculator.d1(S, K, T, r, sigma)
        return d1 - sigma * math.sqrt(T)

    @classmethod
    def call_price(
        cls,
        S: float,  # Current stock price
        K: float,  # Strike price
        T: float,  # Time to expiration (years)
        r: float,  # Risk-free rate
        sigma: float,  # Volatility
    ) -> float:
        """
        Calculate theoretical call option price.

        Args:
            S: Current stock price
            K: Strike price
            T: Time to expiration in years
            r: Risk-free interest rate (annual)
            sigma: Volatility (annual standard deviation)

        Returns:
            Theoretical call price
        """
        if T <= 0:
            return max(0, S - K)

        d1 = cls.d1(S, K, T, r, sigma)
        d2 = cls.d2(S, K, T, r, sigma)

        return S * stats.norm.cdf(d1) - K * math.exp(-r * T) * stats.norm.cdf(d2)

    @classmethod
    def put_price(
        cls,
        S: float,
        K: float,
        T: float,
        r: float,
        sigma: float,
    ) -> float:
        """
        Calculate theoretical put option price.

        Uses put-call parity: P = C - S + K*e^(-rT)
        """
        if T <= 0:
            return max(0, K - S)

        d1 = cls.d1(S, K, T, r, sigma)
        d2 = cls.d2(S, K, T, r, sigma)

        return K * math.exp(-r * T) * stats.norm.cdf(-d2) - S * stats.norm.cdf(-d1)

    @classmethod
    def price(
        cls,
        option_type: OptionType,
        S: float,
        K: float,
        T: float,
        r: float,
        sigma: float,
    ) -> float:
        """Calculate option price based on type."""
        if option_type == OptionType.CALL:
            return cls.call_price(S, K, T, r, sigma)
        return cls.put_price(S, K, T, r, sigma)

    @classmethod
    def calculate_greeks(
        cls,
        option_type: OptionType,
        S: float,
        K: float,
        T: float,
        r: float,
        sigma: float,
    ) -> Greeks:
        """
        Calculate all Greeks for an option.

        Returns:
            Greeks object with delta, gamma, theta, vega, rho
        """
        if T <= 0 or sigma <= 0:
            # At expiration
            intrinsic = max(0, S - K) if option_type == OptionType.CALL else max(0, K - S)
            return Greeks(
                delta=1.0 if intrinsic > 0 else 0.0,
                gamma=0.0,
                theta=0.0,
                vega=0.0,
                rho=0.0,
            )

        d1 = cls.d1(S, K, T, r, sigma)
        d2 = cls.d2(S, K, T, r, sigma)

        sqrt_T = math.sqrt(T)
        exp_neg_rT = math.exp(-r * T)
        pdf_d1 = stats.norm.pdf(d1)

        # Delta
        if option_type == OptionType.CALL:
            delta = stats.norm.cdf(d1)
        else:
            delta = stats.norm.cdf(d1) - 1

        # Gamma (same for calls and puts)
        gamma = pdf_d1 / (S * sigma * sqrt_T)

        # Theta
        common_theta = -(S * pdf_d1 * sigma) / (2 * sqrt_T)
        if option_type == OptionType.CALL:
            theta = common_theta - r * K * exp_neg_rT * stats.norm.cdf(d2)
        else:
            theta = common_theta + r * K * exp_neg_rT * stats.norm.cdf(-d2)
        theta = theta / 365  # Convert to daily

        # Vega (same for calls and puts)
        vega = S * sqrt_T * pdf_d1 / 100  # Per 1% change in vol

        # Rho
        if option_type == OptionType.CALL:
            rho = K * T * exp_neg_rT * stats.norm.cdf(d2) / 100  # Per 1% change in rate
        else:
            rho = -K * T * exp_neg_rT * stats.norm.cdf(-d2) / 100

        return Greeks(
            delta=delta,
            gamma=gamma,
            theta=theta,
            vega=vega,
            rho=rho,
        )

    @classmethod
    def implied_volatility(
        cls,
        option_type: OptionType,
        market_price: float,
        S: float,
        K: float,
        T: float,
        r: float,
        max_iterations: int = 100,
        tolerance: float = 1e-5,
    ) -> float | None:
        """
        Calculate implied volatility using Newton-Raphson method.

        Args:
            option_type: Call or put
            market_price: Current market price of the option
            S: Stock price
            K: Strike price
            T: Time to expiration (years)
            r: Risk-free rate
            max_iterations: Maximum iterations
            tolerance: Convergence tolerance

        Returns:
            Implied volatility or None if not converged
        """
        if T <= 0 or market_price <= 0:
            return None

        # Initial guess using Brenner-Subrahmanyam approximation
        sigma = math.sqrt(2 * math.pi / T) * (market_price / S)
        sigma = max(0.01, min(sigma, 5.0))  # Bound between 1% and 500%

        for _ in range(max_iterations):
            price = cls.price(option_type, S, K, T, r, sigma)
            vega = cls.calculate_greeks(option_type, S, K, T, r, sigma).vega * 100

            if abs(vega) < 1e-10:
                break

            diff = market_price - price
            if abs(diff) < tolerance:
                return sigma

            sigma = sigma + diff / vega
            sigma = max(0.001, min(sigma, 10.0))  # Keep bounded

        return (
            sigma if abs(market_price - cls.price(option_type, S, K, T, r, sigma)) < 0.01 else None
        )


# =============================================================================
# OPTIONS SERVICE
# =============================================================================


class OptionsService:
    """
    Main service for options analysis and strategy building.
    """

    def __init__(self, risk_free_rate: float | None = None):
        if risk_free_rate is None:
            from src.services.macro_data_service import get_risk_free_rate

            risk_free_rate = get_risk_free_rate()
        self.risk_free_rate = risk_free_rate
        self.calculator = BlackScholesCalculator()

    def price_option(
        self,
        option_type: OptionType,
        stock_price: float,
        strike: float,
        days_to_expiry: int,
        volatility: float,
    ) -> dict:
        """
        Price an option and calculate Greeks.

        Args:
            option_type: Call or put
            stock_price: Current stock price
            strike: Strike price
            days_to_expiry: Days until expiration
            volatility: Annual volatility (e.g., 0.30 for 30%)

        Returns:
            Dictionary with price and Greeks
        """
        T = days_to_expiry / 365.0

        price = self.calculator.price(
            option_type, stock_price, strike, T, self.risk_free_rate, volatility
        )
        greeks = self.calculator.calculate_greeks(
            option_type, stock_price, strike, T, self.risk_free_rate, volatility
        )

        return {
            "option_type": option_type.value,
            "stock_price": stock_price,
            "strike": strike,
            "days_to_expiry": days_to_expiry,
            "volatility": volatility,
            "theoretical_price": round(price, 2),
            "greeks": greeks.to_dict(),
            "intrinsic_value": max(0, stock_price - strike)
            if option_type == OptionType.CALL
            else max(0, strike - stock_price),
            "time_value": round(
                price
                - max(
                    0,
                    stock_price - strike
                    if option_type == OptionType.CALL
                    else strike - stock_price,
                ),
                2,
            ),
        }

    def calculate_iv(
        self,
        option_type: OptionType,
        market_price: float,
        stock_price: float,
        strike: float,
        days_to_expiry: int,
    ) -> float | None:
        """Calculate implied volatility from market price."""
        T = days_to_expiry / 365.0
        return self.calculator.implied_volatility(
            option_type, market_price, stock_price, strike, T, self.risk_free_rate
        )

    def build_strategy(
        self,
        strategy_type: StrategyType,
        underlying_symbol: str,
        underlying_price: float,
        volatility: float,
        expiration_days: int,
        **kwargs,
    ) -> OptionsStrategy:
        """
        Build an options strategy.

        Args:
            strategy_type: Type of strategy
            underlying_symbol: Stock ticker
            underlying_price: Current stock price
            volatility: Implied volatility
            expiration_days: Days to expiration
            **kwargs: Strategy-specific parameters
                - strike or strikes
                - width (for spreads)

        Returns:
            OptionsStrategy object
        """
        expiration = datetime.now(UTC) + timedelta(days=expiration_days)
        T = expiration_days / 365.0

        legs = []
        stock_qty = 0

        if strategy_type == StrategyType.LONG_CALL:
            strike = kwargs.get("strike", underlying_price)
            contract = self._create_contract(
                underlying_symbol,
                OptionType.CALL,
                strike,
                expiration,
                underlying_price,
                T,
                volatility,
            )
            legs.append(OptionLeg(contract=contract, quantity=1))

        elif strategy_type == StrategyType.LONG_PUT:
            strike = kwargs.get("strike", underlying_price)
            contract = self._create_contract(
                underlying_symbol,
                OptionType.PUT,
                strike,
                expiration,
                underlying_price,
                T,
                volatility,
            )
            legs.append(OptionLeg(contract=contract, quantity=1))

        elif strategy_type == StrategyType.COVERED_CALL:
            strike = kwargs.get("strike", underlying_price * 1.05)  # 5% OTM
            contract = self._create_contract(
                underlying_symbol,
                OptionType.CALL,
                strike,
                expiration,
                underlying_price,
                T,
                volatility,
            )
            legs.append(OptionLeg(contract=contract, quantity=-1))  # Short call
            stock_qty = 100  # Long 100 shares

        elif strategy_type == StrategyType.PROTECTIVE_PUT:
            strike = kwargs.get("strike", underlying_price * 0.95)  # 5% OTM
            contract = self._create_contract(
                underlying_symbol,
                OptionType.PUT,
                strike,
                expiration,
                underlying_price,
                T,
                volatility,
            )
            legs.append(OptionLeg(contract=contract, quantity=1))  # Long put
            stock_qty = 100  # Long 100 shares

        elif strategy_type == StrategyType.BULL_CALL_SPREAD:
            width = kwargs.get("width", 5)
            lower_strike = kwargs.get("strike", underlying_price)
            upper_strike = lower_strike + width

            # Long lower strike call
            long_call = self._create_contract(
                underlying_symbol,
                OptionType.CALL,
                lower_strike,
                expiration,
                underlying_price,
                T,
                volatility,
            )
            legs.append(OptionLeg(contract=long_call, quantity=1))

            # Short higher strike call
            short_call = self._create_contract(
                underlying_symbol,
                OptionType.CALL,
                upper_strike,
                expiration,
                underlying_price,
                T,
                volatility,
            )
            legs.append(OptionLeg(contract=short_call, quantity=-1))

        elif strategy_type == StrategyType.BEAR_PUT_SPREAD:
            width = kwargs.get("width", 5)
            upper_strike = kwargs.get("strike", underlying_price)
            lower_strike = upper_strike - width

            # Long higher strike put
            long_put = self._create_contract(
                underlying_symbol,
                OptionType.PUT,
                upper_strike,
                expiration,
                underlying_price,
                T,
                volatility,
            )
            legs.append(OptionLeg(contract=long_put, quantity=1))

            # Short lower strike put
            short_put = self._create_contract(
                underlying_symbol,
                OptionType.PUT,
                lower_strike,
                expiration,
                underlying_price,
                T,
                volatility,
            )
            legs.append(OptionLeg(contract=short_put, quantity=-1))

        elif strategy_type == StrategyType.LONG_STRADDLE:
            strike = kwargs.get("strike", underlying_price)

            call = self._create_contract(
                underlying_symbol,
                OptionType.CALL,
                strike,
                expiration,
                underlying_price,
                T,
                volatility,
            )
            put = self._create_contract(
                underlying_symbol,
                OptionType.PUT,
                strike,
                expiration,
                underlying_price,
                T,
                volatility,
            )
            legs.append(OptionLeg(contract=call, quantity=1))
            legs.append(OptionLeg(contract=put, quantity=1))

        elif strategy_type == StrategyType.IRON_CONDOR:
            width = kwargs.get("width", 5)
            put_strike = kwargs.get("put_strike", underlying_price * 0.95)
            call_strike = kwargs.get("call_strike", underlying_price * 1.05)

            # Sell put spread (bull put)
            short_put = self._create_contract(
                underlying_symbol,
                OptionType.PUT,
                put_strike,
                expiration,
                underlying_price,
                T,
                volatility,
            )
            long_put = self._create_contract(
                underlying_symbol,
                OptionType.PUT,
                put_strike - width,
                expiration,
                underlying_price,
                T,
                volatility,
            )

            # Sell call spread (bear call)
            short_call = self._create_contract(
                underlying_symbol,
                OptionType.CALL,
                call_strike,
                expiration,
                underlying_price,
                T,
                volatility,
            )
            long_call = self._create_contract(
                underlying_symbol,
                OptionType.CALL,
                call_strike + width,
                expiration,
                underlying_price,
                T,
                volatility,
            )

            legs.append(OptionLeg(contract=short_put, quantity=-1))
            legs.append(OptionLeg(contract=long_put, quantity=1))
            legs.append(OptionLeg(contract=short_call, quantity=-1))
            legs.append(OptionLeg(contract=long_call, quantity=1))

        else:
            raise ValueError(f"Strategy type {strategy_type} not yet implemented")

        return OptionsStrategy(
            name=strategy_type.value.replace("_", " ").title(),
            strategy_type=strategy_type,
            legs=legs,
            underlying_price=underlying_price,
            underlying_symbol=underlying_symbol,
            stock_quantity=stock_qty,
        )

    def _create_contract(
        self,
        symbol: str,
        option_type: OptionType,
        strike: float,
        expiration: datetime,
        stock_price: float,
        T: float,
        volatility: float,
    ) -> OptionContract:
        """Create an option contract with calculated values."""
        price = self.calculator.price(
            option_type, stock_price, strike, T, self.risk_free_rate, volatility
        )
        greeks = self.calculator.calculate_greeks(
            option_type, stock_price, strike, T, self.risk_free_rate, volatility
        )

        exp_str = expiration.strftime("%y%m%d")
        opt_code = "C" if option_type == OptionType.CALL else "P"
        contract_symbol = f"{symbol}{exp_str}{opt_code}{int(strike * 1000):08d}"

        return OptionContract(
            symbol=contract_symbol,
            underlying=symbol,
            option_type=option_type,
            strike=strike,
            expiration=expiration,
            bid=round(price * 0.98, 2),
            ask=round(price * 1.02, 2),
            last=round(price, 2),
            implied_volatility=volatility,
            delta=greeks.delta,
            gamma=greeks.gamma,
            theta=greeks.theta,
            vega=greeks.vega,
            rho=greeks.rho,
        )

    def analyze_strategy(self, strategy: OptionsStrategy) -> dict:
        """
        Analyze an options strategy.

        Returns profit/loss scenarios, breakeven points, and risk metrics.
        """
        underlying = strategy.underlying_price

        # Calculate P&L at various price points
        price_range = np.linspace(underlying * 0.7, underlying * 1.3, 61)
        pnl_curve = []

        for price in price_range:
            pnl = self._calculate_expiration_pnl(strategy, price)
            pnl_curve.append({"price": round(price, 2), "pnl": round(pnl, 2)})

        # Find breakeven points
        breakevens = self._find_breakevens(strategy, price_range)

        # Calculate max profit and loss
        pnls = [p["pnl"] for p in pnl_curve]
        max_profit = max(pnls)
        max_loss = min(pnls)

        # Calculate probability of profit (simplified using delta)
        total_delta = sum(leg.contract.delta * leg.quantity for leg in strategy.legs)

        return {
            "strategy_type": strategy.strategy_type.value,
            "cost": round(strategy.total_cost(), 2),
            "max_profit": round(max_profit, 2) if max_profit < 1e6 else "Unlimited",
            "max_loss": round(max_loss, 2) if max_loss > -1e6 else "Unlimited",
            "breakeven_points": breakevens,
            "pnl_curve": pnl_curve,
            "total_delta": round(total_delta, 4),
            "risk_reward_ratio": abs(max_profit / max_loss) if max_loss != 0 else float("inf"),
        }

    def _calculate_expiration_pnl(self, strategy: OptionsStrategy, price_at_expiry: float) -> float:
        """Calculate P&L at expiration for a given underlying price."""
        pnl = 0

        # Options P&L
        for leg in strategy.legs:
            contract = leg.contract
            if contract.option_type == OptionType.CALL:
                intrinsic = max(0, price_at_expiry - contract.strike)
            else:
                intrinsic = max(0, contract.strike - price_at_expiry)

            # P&L = (intrinsic - premium_paid) * quantity * 100
            premium = contract.mid_price() or 0
            leg_pnl = (intrinsic - premium) * leg.quantity * 100
            pnl += leg_pnl

        # Stock P&L
        if strategy.stock_quantity != 0:
            stock_pnl = (price_at_expiry - strategy.underlying_price) * strategy.stock_quantity
            pnl += stock_pnl

        return pnl

    def _find_breakevens(self, strategy: OptionsStrategy, price_range: np.ndarray) -> list[float]:
        """Find breakeven points by detecting zero-crossings."""
        breakevens = []
        prev_pnl = None

        for price in price_range:
            pnl = self._calculate_expiration_pnl(strategy, price)

            if prev_pnl is not None:
                if (prev_pnl < 0 and pnl >= 0) or (prev_pnl >= 0 and pnl < 0):
                    breakevens.append(round(price, 2))

            prev_pnl = pnl

        return breakevens

    def get_strategy_recommendations(
        self,
        outlook: str,  # bullish, bearish, neutral, volatile
        risk_tolerance: str,  # low, moderate, high
        stock_price: float,
    ) -> list[dict]:
        """
        Get strategy recommendations based on market outlook and risk tolerance.
        """
        recommendations = []

        if outlook == "bullish":
            if risk_tolerance == "low":
                recommendations.append(
                    {
                        "strategy": StrategyType.COVERED_CALL,
                        "description": "Generate income while holding stock",
                        "risk_level": "Low",
                        "max_loss": "Stock can go to zero",
                    }
                )
            elif risk_tolerance == "moderate":
                recommendations.append(
                    {
                        "strategy": StrategyType.BULL_CALL_SPREAD,
                        "description": "Limited risk bullish play",
                        "risk_level": "Moderate",
                        "max_loss": "Net premium paid",
                    }
                )
            else:
                recommendations.append(
                    {
                        "strategy": StrategyType.LONG_CALL,
                        "description": "Unlimited upside potential",
                        "risk_level": "High",
                        "max_loss": "Premium paid",
                    }
                )

        elif outlook == "bearish":
            if risk_tolerance == "low":
                recommendations.append(
                    {
                        "strategy": StrategyType.PROTECTIVE_PUT,
                        "description": "Protect existing long position",
                        "risk_level": "Low",
                        "max_loss": "Premium + (stock price - strike)",
                    }
                )
            elif risk_tolerance == "moderate":
                recommendations.append(
                    {
                        "strategy": StrategyType.BEAR_PUT_SPREAD,
                        "description": "Limited risk bearish play",
                        "risk_level": "Moderate",
                        "max_loss": "Net premium paid",
                    }
                )
            else:
                recommendations.append(
                    {
                        "strategy": StrategyType.LONG_PUT,
                        "description": "Profit from stock decline",
                        "risk_level": "High",
                        "max_loss": "Premium paid",
                    }
                )

        elif outlook == "neutral":
            recommendations.append(
                {
                    "strategy": StrategyType.IRON_CONDOR,
                    "description": "Profit from low volatility",
                    "risk_level": "Moderate",
                    "max_loss": "Width of spread - premium received",
                }
            )

        elif outlook == "volatile":
            recommendations.append(
                {
                    "strategy": StrategyType.LONG_STRADDLE,
                    "description": "Profit from big moves in either direction",
                    "risk_level": "High",
                    "max_loss": "Total premium paid",
                }
            )

        return recommendations


# =============================================================================
# SINGLETON
# =============================================================================

_options_service: OptionsService | None = None


def get_options_service() -> OptionsService:
    """Get singleton options service instance."""
    global _options_service
    if _options_service is None:
        _options_service = OptionsService()
    return _options_service
