"""
Dividend Discount Model (DDM) Valuation

Estimates intrinsic value based on expected future dividends.
Includes Gordon Growth, Two-Stage, and H-Model variants.
"""

import logging
from dataclasses import dataclass, field
from enum import Enum
from typing import Any

import yfinance as yf

logger = logging.getLogger(__name__)


class DDMVariant(Enum):
    """DDM model variants."""

    GORDON = "gordon"  # Single-stage constant growth
    TWO_STAGE = "two_stage"  # High growth then stable
    H_MODEL = "h_model"  # Declining growth rate


@dataclass
class DDMResult:
    """DDM model calculation result."""

    ticker: str
    variant: str
    intrinsic_value: float
    current_price: float
    upside_potential: float
    undervalued: bool

    # Model inputs
    current_dividend: float
    cost_of_equity: float
    terminal_growth: float

    # Variant-specific
    initial_growth: float = 0.0
    high_growth_years: int = 0

    # Calculated values
    dividend_history: list[float] = field(default_factory=list)
    projected_dividends: list[float] = field(default_factory=list)
    payout_ratio: float = 0.0
    dividend_yield: float = 0.0

    # Confidence and errors
    confidence: float = 0.0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ticker": self.ticker,
            "variant": self.variant,
            "intrinsic_value": self.intrinsic_value,
            "current_price": self.current_price,
            "upside_potential": self.upside_potential,
            "undervalued": self.undervalued,
            "current_dividend": self.current_dividend,
            "cost_of_equity": self.cost_of_equity,
            "terminal_growth": self.terminal_growth,
            "initial_growth": self.initial_growth,
            "high_growth_years": self.high_growth_years,
            "payout_ratio": self.payout_ratio,
            "dividend_yield": self.dividend_yield,
            "confidence": self.confidence,
            "errors": self.errors,
            "warnings": self.warnings,
        }


class DividendDiscountModel:
    """
    Dividend Discount Model for valuing dividend-paying stocks.

    Supports three variants:
    1. Gordon Growth Model: P = D1 / (r - g)
    2. Two-Stage DDM: High growth period followed by stable growth
    3. H-Model: Linearly declining growth rate
    """

    # Default parameters
    DEFAULT_COST_OF_EQUITY = 0.10
    DEFAULT_TERMINAL_GROWTH = 0.03

    def __init__(
        self,
        ticker: str,
        cost_of_equity: float = DEFAULT_COST_OF_EQUITY,
        terminal_growth: float = DEFAULT_TERMINAL_GROWTH,
        variant: DDMVariant = DDMVariant.GORDON,
        # Legacy parameters for backward compatibility
        dividends: list[float] = None,
        growth_rate: float = None,
        discount_rate: float = None,
    ):
        """
        Initialize DDM Model.

        Args:
            ticker: Stock ticker symbol
            cost_of_equity: Required rate of return
            terminal_growth: Long-term growth rate
            variant: DDM variant to use
        """
        self.ticker = ticker
        self.cost_of_equity = discount_rate if discount_rate else cost_of_equity
        self.terminal_growth = growth_rate if growth_rate else terminal_growth
        self.variant = variant
        self._legacy_dividends = dividends  # For backward compatibility
        self._stock = None
        self._info = None

    def _get_stock(self) -> yf.Ticker:
        """Get yfinance Ticker object."""
        if self._stock is None:
            self._stock = yf.Ticker(self.ticker)
        return self._stock

    def _get_info(self) -> dict:
        """Get stock info."""
        if self._info is None:
            self._info = self._get_stock().info
        return self._info

    def fetch_dividend_data(self) -> tuple[float, list[float], dict[str, Any]]:
        """
        Fetch dividend data from Yahoo Finance.

        Returns:
            Tuple of (current annual dividend, dividend history, metadata)
        """
        info = self._get_info()
        stock = self._get_stock()

        # Get current annual dividend
        current_dividend = info.get("dividendRate", 0) or 0

        # Get dividend history
        dividends = stock.dividends

        if dividends.empty:
            return current_dividend, [], {"has_history": False}

        # Get annual dividends (sum of quarterly)
        annual_dividends = dividends.resample("Y").sum()
        dividend_history = [float(d) for d in annual_dividends.values[-5:] if d > 0]

        # Get additional metrics
        payout_ratio = info.get("payoutRatio", 0) or 0
        dividend_yield = info.get("dividendYield", 0) or 0
        trailing_dividend = info.get("trailingAnnualDividendRate", 0) or 0

        # Use trailing if forward not available
        if current_dividend == 0 and trailing_dividend > 0:
            current_dividend = trailing_dividend

        metadata = {
            "has_history": len(dividend_history) > 0,
            "payout_ratio": payout_ratio,
            "dividend_yield": dividend_yield,
            "years_of_history": len(dividend_history),
            "forward_dividend": info.get("dividendRate", 0),
            "trailing_dividend": trailing_dividend,
        }

        return current_dividend, dividend_history, metadata

    def calculate_dividend_growth(self, dividend_history: list[float]) -> float:
        """
        Calculate historical dividend growth rate (CAGR).

        Args:
            dividend_history: List of annual dividends

        Returns:
            CAGR as decimal
        """
        if len(dividend_history) < 2:
            return self.terminal_growth  # Use terminal as default

        start = dividend_history[0]
        end = dividend_history[-1]
        years = len(dividend_history) - 1

        if start <= 0 or end <= 0:
            return self.terminal_growth

        cagr = (end / start) ** (1 / years) - 1

        # Bound growth rate
        return max(min(cagr, 0.20), -0.10)

    def gordon_growth_model(
        self, dividend: float, growth: float, payout_ratio: float = None
    ) -> tuple[float, list[str]]:
        """
        Gordon Growth Model (single-stage DDM).

        Formula: P = D0 * (1 + g) / (r - g) = D1 / (r - g)

        Args:
            dividend: Current annual dividend
            growth: Expected perpetual growth rate
            payout_ratio: Optional payout ratio for sustainability check

        Returns:
            Tuple of (intrinsic value, list of warnings)
        """
        warnings = []

        # Validate dividend
        if dividend <= 0:
            return 0.0, ["No dividend paid - DDM not applicable"]

        # Check sustainability
        if payout_ratio is not None and payout_ratio > 1.0:
            warnings.append(f"Unsustainable payout ratio: {payout_ratio:.1%} (>100%)")

        # Check for singularity (growth >= cost of equity)
        spread = self.cost_of_equity - growth
        MIN_SPREAD = 0.005  # Minimum 0.5% spread

        if spread < MIN_SPREAD:
            warnings.append(
                f"Growth rate ({growth:.1%}) too close to discount rate ({self.cost_of_equity:.1%}). "
                f"Model may be unreliable. Using minimum spread."
            )
            spread = MIN_SPREAD

        d1 = dividend * (1 + growth)  # Next year's dividend
        value = d1 / spread

        # Sanity check: value shouldn't exceed reasonable dividend yield bounds
        implied_yield = dividend / value if value > 0 else 0
        if implied_yield < 0.005:  # Less than 0.5% yield is suspicious
            warnings.append(
                f"Implied yield ({implied_yield:.2%}) unusually low - verify assumptions"
            )

        return max(value, 0), warnings

    def two_stage_ddm(
        self, dividend: float, initial_growth: float, high_growth_years: int = 5
    ) -> tuple[float, list[float], list[str]]:
        """
        Two-Stage DDM: High growth followed by stable growth.

        Args:
            dividend: Current annual dividend
            initial_growth: Growth rate during high-growth phase
            high_growth_years: Duration of high-growth phase

        Returns:
            Tuple of (intrinsic value, projected dividends, warnings)
        """
        warnings = []
        projected = []
        pv_high_growth = 0.0
        current_div = dividend

        if dividend <= 0:
            return 0.0, [], ["No dividend paid - DDM not applicable"]

        # Phase 1: High growth period
        for year in range(1, high_growth_years + 1):
            next_div = current_div * (1 + initial_growth)
            projected.append(next_div)
            pv_high_growth += next_div / (1 + self.cost_of_equity) ** year
            current_div = next_div

        # Phase 2: Terminal value (Gordon Growth)
        spread = self.cost_of_equity - self.terminal_growth
        MIN_SPREAD = 0.005

        if spread < MIN_SPREAD:
            warnings.append(
                f"Terminal growth ({self.terminal_growth:.1%}) too close to discount rate"
            )
            spread = MIN_SPREAD

        terminal_dividend = current_div * (1 + self.terminal_growth)
        terminal_value = terminal_dividend / spread
        pv_terminal = terminal_value / (1 + self.cost_of_equity) ** high_growth_years

        intrinsic_value = pv_high_growth + pv_terminal

        return max(intrinsic_value, 0), projected, warnings

    def h_model(self, dividend: float, initial_growth: float, years_to_stable: int = 10) -> float:
        """
        H-Model: Linear decline in growth rate.

        Formula: P = D0 * [(1 + g_L) + H * (g_S - g_L)] / (r - g_L)

        Where:
            - g_L = Long-term (terminal) growth
            - g_S = Short-term (initial) growth
            - H = Half-life of high growth period

        Args:
            dividend: Current annual dividend
            initial_growth: Starting growth rate
            years_to_stable: Years until growth reaches terminal rate

        Returns:
            Intrinsic value
        """
        g_l = self.terminal_growth
        g_s = initial_growth
        h = years_to_stable / 2

        if g_l >= self.cost_of_equity:
            g_l = self.cost_of_equity - 0.02

        # H-Model formula
        numerator = dividend * ((1 + g_l) + h * (g_s - g_l))
        denominator = self.cost_of_equity - g_l

        value = numerator / denominator

        return max(value, 0)

    # Legacy methods for backward compatibility
    def calculate_present_value(self) -> float:
        """Legacy method - calculate PV of dividends."""
        dividends = self._legacy_dividends or []
        present_value = 0.0
        for t, dividend in enumerate(dividends):
            present_value += dividend / ((1 + self.cost_of_equity) ** (t + 1))
        return present_value

    def calculate_terminal_value(self) -> float:
        """Legacy method - calculate terminal value."""
        dividends = self._legacy_dividends or []
        if not dividends:
            return 0.0
        last_dividend = dividends[-1]
        terminal_value = (
            last_dividend
            * (1 + self.terminal_growth)
            / (self.cost_of_equity - self.terminal_growth)
        )
        return terminal_value / ((1 + self.cost_of_equity) ** len(dividends))

    def calculate_intrinsic_value(
        self, high_growth_years: int = 5, years_to_stable: int = 10
    ) -> DDMResult:
        """
        Calculate intrinsic value using selected DDM variant.

        Args:
            high_growth_years: Years of high growth (for two-stage)
            years_to_stable: Years to stable growth (for H-model)

        Returns:
            DDMResult with all calculations
        """
        errors = []
        warnings = []
        projected_dividends = []

        try:
            # Fetch dividend data
            current_dividend, dividend_history, metadata = self.fetch_dividend_data()

            # Check if stock pays dividends
            if current_dividend == 0:
                errors.append("Stock does not pay dividends - DDM not applicable")
                return self._create_error_result(errors)

            # Get current price
            info = self._get_info()
            stock = self._get_stock()
            hist = stock.history(period="5d")
            current_price = (
                float(hist["Close"].iloc[-1]) if not hist.empty else info.get("currentPrice", 0)
            )

            if current_price == 0:
                errors.append("Current price not available")
                return self._create_error_result(errors)

            # Calculate historical growth
            historical_growth = self.calculate_dividend_growth(dividend_history)

            # Determine initial growth rate
            if len(dividend_history) >= 3:
                initial_growth = historical_growth
            else:
                # Use earnings growth as proxy
                earnings_growth = (
                    info.get("earningsGrowth", 0) or info.get("revenueGrowth", 0) or 0.05
                )
                initial_growth = min(earnings_growth, 0.15)
                warnings.append("Limited dividend history - using earnings growth as proxy")

            # Calculate intrinsic value based on variant
            if self.variant == DDMVariant.GORDON:
                # Use terminal growth for Gordon
                growth_rate = min(initial_growth, self.cost_of_equity - 0.02)
                intrinsic_value = self.gordon_growth_model(current_dividend, growth_rate)

            elif self.variant == DDMVariant.TWO_STAGE:
                intrinsic_value, projected_dividends = self.two_stage_ddm(
                    current_dividend, initial_growth, high_growth_years
                )

            else:  # H-Model
                intrinsic_value = self.h_model(current_dividend, initial_growth, years_to_stable)

            # Calculate upside
            upside = (intrinsic_value - current_price) / current_price if current_price > 0 else 0
            undervalued = intrinsic_value > current_price

            # Calculate confidence
            confidence = self._calculate_confidence(dividend_history, metadata, errors, warnings)

            return DDMResult(
                ticker=self.ticker,
                variant=self.variant.value,
                intrinsic_value=intrinsic_value,
                current_price=current_price,
                upside_potential=upside,
                undervalued=undervalued,
                current_dividend=current_dividend,
                cost_of_equity=self.cost_of_equity,
                terminal_growth=self.terminal_growth,
                initial_growth=initial_growth,
                high_growth_years=high_growth_years,
                dividend_history=dividend_history,
                projected_dividends=projected_dividends,
                payout_ratio=metadata.get("payout_ratio", 0),
                dividend_yield=metadata.get("dividend_yield", 0),
                confidence=confidence,
                errors=errors,
                warnings=warnings,
            )

        except Exception as e:
            logger.error(f"DDM calculation failed for {self.ticker}: {e}")
            errors.append(str(e))
            return self._create_error_result(errors)

    def _create_error_result(self, errors: list[str]) -> DDMResult:
        """Create a DDMResult for error cases."""
        return DDMResult(
            ticker=self.ticker,
            variant=self.variant.value,
            intrinsic_value=0.0,
            current_price=0.0,
            upside_potential=0.0,
            undervalued=False,
            current_dividend=0.0,
            cost_of_equity=self.cost_of_equity,
            terminal_growth=self.terminal_growth,
            confidence=0.0,
            errors=errors,
        )

    def _calculate_confidence(
        self, dividend_history: list[float], metadata: dict, errors: list[str], warnings: list[str]
    ) -> float:
        """Calculate confidence score for DDM estimate."""
        confidence = 100.0

        # Reduce for errors
        confidence -= len(errors) * 20

        # Reduce for warnings
        confidence -= len(warnings) * 5

        # Reduce for limited history
        years = len(dividend_history)
        if years < 5:
            confidence -= (5 - years) * 10

        # Bonus for consistent payout
        payout_ratio = metadata.get("payout_ratio", 0)
        if 0.3 <= payout_ratio <= 0.7:
            confidence += 5
        elif payout_ratio > 1.0:
            confidence -= 20  # Dividend exceeds earnings

        # Check dividend yield reasonableness
        div_yield = metadata.get("dividend_yield", 0)
        if div_yield > 0.10:
            confidence -= 15  # Unusually high yield may indicate risk

        return max(min(confidence, 100), 0)

    def analyze(self) -> dict[str, Any]:
        """
        Run DDM analysis.

        Returns:
            Dictionary with analysis results
        """
        result = self.calculate_intrinsic_value()
        return result.to_dict()

    @classmethod
    def compare_variants(
        cls, ticker: str, cost_of_equity: float = 0.10, terminal_growth: float = 0.03
    ) -> dict[str, DDMResult]:
        """
        Compare all DDM variants for a stock.

        Args:
            ticker: Stock ticker symbol
            cost_of_equity: Required rate of return
            terminal_growth: Long-term growth rate

        Returns:
            Dictionary of variant name to DDMResult
        """
        results = {}

        for variant in DDMVariant:
            model = cls(
                ticker=ticker,
                cost_of_equity=cost_of_equity,
                terminal_growth=terminal_growth,
                variant=variant,
            )
            results[variant.value] = model.calculate_intrinsic_value()

        return results
