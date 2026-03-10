"""
Residual Income Valuation Model (RIM)

Values a company based on the present value of future residual income,
which is the excess return above the required return on equity.

Also known as Economic Value Added (EVA) or Abnormal Earnings model.
"""

import logging
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import yfinance as yf

logger = logging.getLogger(__name__)


@dataclass
class ResidualIncomeResult:
    """Residual Income Model calculation result."""

    ticker: str
    intrinsic_value: float
    current_price: float
    upside_potential: float
    undervalued: bool

    # Model inputs
    book_value_per_share: float
    cost_of_equity: float
    terminal_growth: float
    projection_years: int

    # Calculated values
    current_roe: float = 0.0
    projected_roe: list[float] = field(default_factory=list)
    projected_eps: list[float] = field(default_factory=list)
    projected_bvps: list[float] = field(default_factory=list)
    residual_income: list[float] = field(default_factory=list)
    pv_residual_income: float = 0.0
    terminal_value: float = 0.0
    pv_terminal: float = 0.0

    # Confidence and errors
    confidence: float = 0.0
    errors: list[str] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ticker": self.ticker,
            "intrinsic_value": self.intrinsic_value,
            "current_price": self.current_price,
            "upside_potential": self.upside_potential,
            "undervalued": self.undervalued,
            "book_value_per_share": self.book_value_per_share,
            "cost_of_equity": self.cost_of_equity,
            "terminal_growth": self.terminal_growth,
            "current_roe": self.current_roe,
            "pv_residual_income": self.pv_residual_income,
            "terminal_value": self.terminal_value,
            "confidence": self.confidence,
            "errors": self.errors,
            "warnings": self.warnings,
        }


class ResidualIncomeModel:
    """
    Residual Income Valuation Model.

    Formula:
        V0 = B0 + Σ(RI_t / (1 + r)^t) + TV / (1 + r)^n

    Where:
        - V0 = Intrinsic value
        - B0 = Current book value per share
        - RI_t = Residual Income in year t = EPS_t - (r × B_{t-1})
        - r = Cost of equity
        - TV = Terminal value of future residual income

    Residual Income = Net Income - (Cost of Equity × Beginning Book Value)
    Or: RI = (ROE - r) × Beginning Book Value
    """

    # Default parameters
    DEFAULT_COST_OF_EQUITY = 0.10
    DEFAULT_TERMINAL_GROWTH = 0.03
    DEFAULT_PROJECTION_YEARS = 5

    # ROE convergence assumption
    ROE_DECAY_RATE = 0.15  # ROE decays toward cost of equity

    def __init__(
        self,
        ticker: str,
        cost_of_equity: float = DEFAULT_COST_OF_EQUITY,
        terminal_growth: float = DEFAULT_TERMINAL_GROWTH,
        projection_years: int = DEFAULT_PROJECTION_YEARS,
    ):
        """
        Initialize Residual Income Model.

        Args:
            ticker: Stock ticker symbol
            cost_of_equity: Required rate of return on equity
            terminal_growth: Long-term growth rate
            projection_years: Years to project residual income
        """
        self.ticker = ticker
        self.cost_of_equity = cost_of_equity
        self.terminal_growth = terminal_growth
        self.projection_years = projection_years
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

    def fetch_financials(self) -> tuple[float, float, float, float]:
        """
        Fetch required financial data.

        Returns:
            Tuple of (book_value_per_share, current_eps, current_roe, payout_ratio)
        """
        info = self._get_info()
        stock = self._get_stock()

        # Book value per share
        bvps = info.get("bookValue", 0) or 0

        if bvps <= 0:
            # Try to calculate from balance sheet
            balance_sheet = stock.balance_sheet
            if not balance_sheet.empty:
                try:
                    total_equity = balance_sheet.loc["Total Stockholder Equity"].iloc[0]
                    shares = info.get("sharesOutstanding", 1)
                    bvps = total_equity / shares if shares > 0 else 0
                except (KeyError, IndexError) as e:
                    logger.debug(
                        "Could not calculate BVPS from balance sheet (missing data): %s", e
                    )

        # Earnings per share
        eps = info.get("trailingEps", 0) or 0

        # Return on equity
        roe = info.get("returnOnEquity", 0) or 0

        # If ROE not available, calculate from EPS and BVPS
        if roe == 0 and bvps > 0 and eps != 0:
            roe = eps / bvps

        # Payout ratio
        payout_ratio = info.get("payoutRatio", 0.3) or 0.3  # Default 30%

        return float(bvps), float(eps), float(roe), float(payout_ratio)

    def project_financials(
        self, bvps: float, eps: float, roe: float, payout_ratio: float
    ) -> tuple[list[float], list[float], list[float]]:
        """
        Project EPS, ROE, and Book Value.

        Args:
            bvps: Current book value per share
            eps: Current EPS
            roe: Current ROE
            payout_ratio: Dividend payout ratio

        Returns:
            Tuple of (projected_eps, projected_roe, projected_bvps) lists
        """
        projected_eps = []
        projected_roe = []
        projected_bvps = [bvps]  # Start with current

        current_roe = roe
        retention_ratio = 1 - payout_ratio

        for year in range(1, self.projection_years + 1):
            # ROE decays toward cost of equity over time
            # This reflects competitive pressures
            if current_roe > self.cost_of_equity:
                current_roe = self.cost_of_equity + (current_roe - self.cost_of_equity) * (
                    1 - self.ROE_DECAY_RATE
                )
            elif current_roe < self.cost_of_equity:
                current_roe = self.cost_of_equity - (self.cost_of_equity - current_roe) * (
                    1 - self.ROE_DECAY_RATE
                )

            # Project EPS = ROE × Beginning Book Value
            year_eps = current_roe * projected_bvps[-1]

            # Project Book Value = Beginning BV + Retained Earnings
            year_bvps = projected_bvps[-1] + (year_eps * retention_ratio)

            projected_eps.append(year_eps)
            projected_roe.append(current_roe)
            projected_bvps.append(year_bvps)

        return projected_eps, projected_roe, projected_bvps[1:]  # Exclude initial

    def calculate_residual_income(
        self, projected_eps: list[float], projected_bvps: list[float], initial_bvps: float
    ) -> list[float]:
        """
        Calculate residual income for each projected year.

        RI_t = EPS_t - (r × B_{t-1})

        Args:
            projected_eps: List of projected EPS
            projected_bvps: List of projected BVPS
            initial_bvps: Initial book value per share

        Returns:
            List of residual income values
        """
        residual_income = []

        # Year 1 uses initial BVPS
        prev_bvps = initial_bvps

        for i, eps in enumerate(projected_eps):
            equity_charge = self.cost_of_equity * prev_bvps
            ri = eps - equity_charge
            residual_income.append(ri)

            # Update previous BVPS for next iteration
            if i < len(projected_bvps):
                prev_bvps = projected_bvps[i]

        return residual_income

    def calculate_present_value(self, residual_income: list[float]) -> float:
        """
        Calculate present value of projected residual income.

        Args:
            residual_income: List of RI values

        Returns:
            Sum of discounted RI
        """
        pv = 0.0
        for i, ri in enumerate(residual_income):
            pv += ri / (1 + self.cost_of_equity) ** (i + 1)
        return pv

    def calculate_terminal_value(self, final_ri: float) -> float:
        """
        Calculate terminal value of residual income.

        Uses Gordon Growth model on final year RI.

        Args:
            final_ri: Final year residual income

        Returns:
            Terminal value
        """
        if self.terminal_growth >= self.cost_of_equity:
            # Invalid: growth must be less than discount rate
            terminal_growth = self.cost_of_equity - 0.02
        else:
            terminal_growth = self.terminal_growth

        # If ROE converges to cost of equity, terminal RI approaches zero
        # Use conservative assumption
        terminal_ri = final_ri * (1 + terminal_growth)
        terminal_value = terminal_ri / (self.cost_of_equity - terminal_growth)

        return max(terminal_value, 0)  # RI can be negative

    def calculate_intrinsic_value(self) -> ResidualIncomeResult:
        """
        Calculate intrinsic value using Residual Income Model.

        Returns:
            ResidualIncomeResult with all calculations
        """
        errors = []
        warnings = []

        try:
            # Fetch data
            bvps, eps, roe, payout_ratio = self.fetch_financials()
            info = self._get_info()

            # Get current price
            stock = self._get_stock()
            hist = stock.history(period="5d")
            current_price = (
                float(hist["Close"].iloc[-1]) if not hist.empty else info.get("currentPrice", 0)
            )

            # Validate inputs
            if bvps <= 0:
                errors.append("Book value per share not available or negative")
                return self._create_error_result(errors, current_price, bvps)

            if eps == 0:
                warnings.append("Zero EPS - using ROE for projections")
                eps = roe * bvps if roe != 0 else 0

            if roe == 0:
                warnings.append("ROE not available - using industry average")
                roe = 0.12  # Default industry average

            # Project financials
            projected_eps, projected_roe, projected_bvps = self.project_financials(
                bvps, eps, roe, payout_ratio
            )

            # Calculate residual income
            residual_income = self.calculate_residual_income(projected_eps, projected_bvps, bvps)

            # Present value of projected RI
            pv_ri = self.calculate_present_value(residual_income)

            # Terminal value
            final_ri = residual_income[-1] if residual_income else 0
            terminal_value = self.calculate_terminal_value(final_ri)
            pv_terminal = terminal_value / (1 + self.cost_of_equity) ** self.projection_years

            # Intrinsic value = Book Value + PV(Residual Income) + PV(Terminal Value)
            intrinsic_value = bvps + pv_ri + pv_terminal
            intrinsic_value = max(intrinsic_value, 0)  # Floor at 0

            # Calculate upside
            upside = (intrinsic_value - current_price) / current_price if current_price > 0 else 0
            undervalued = intrinsic_value > current_price

            # Calculate confidence
            confidence = self._calculate_confidence(bvps, roe, residual_income, errors, warnings)

            return ResidualIncomeResult(
                ticker=self.ticker,
                intrinsic_value=intrinsic_value,
                current_price=current_price,
                upside_potential=upside,
                undervalued=undervalued,
                book_value_per_share=bvps,
                cost_of_equity=self.cost_of_equity,
                terminal_growth=self.terminal_growth,
                projection_years=self.projection_years,
                current_roe=roe,
                projected_roe=projected_roe,
                projected_eps=projected_eps,
                projected_bvps=projected_bvps,
                residual_income=residual_income,
                pv_residual_income=pv_ri,
                terminal_value=terminal_value,
                pv_terminal=pv_terminal,
                confidence=confidence,
                errors=errors,
                warnings=warnings,
            )

        except Exception as e:
            logger.error(f"Residual income calculation failed for {self.ticker}: {e}")
            errors.append(str(e))
            return self._create_error_result(errors, 0, 0)

    def _create_error_result(
        self, errors: list[str], current_price: float, bvps: float
    ) -> ResidualIncomeResult:
        """Create result for error cases."""
        return ResidualIncomeResult(
            ticker=self.ticker,
            intrinsic_value=0.0,
            current_price=current_price,
            upside_potential=0.0,
            undervalued=False,
            book_value_per_share=bvps,
            cost_of_equity=self.cost_of_equity,
            terminal_growth=self.terminal_growth,
            projection_years=self.projection_years,
            confidence=0.0,
            errors=errors,
        )

    def _calculate_confidence(
        self,
        bvps: float,
        roe: float,
        residual_income: list[float],
        errors: list[str],
        warnings: list[str],
    ) -> float:
        """Calculate confidence score."""
        confidence = 100.0

        # Reduce for errors/warnings
        confidence -= len(errors) * 20
        confidence -= len(warnings) * 10

        # Reduce for extreme ROE
        if abs(roe) > 0.30:
            confidence -= 15
        elif abs(roe) > 0.20:
            confidence -= 10

        # Reduce for negative residual income
        negative_ri = sum(1 for ri in residual_income if ri < 0)
        confidence -= negative_ri * 5

        # Reduce for volatile RI
        if len(residual_income) >= 2:
            ri_std = np.std(residual_income)
            ri_mean = np.mean([abs(x) for x in residual_income])
            if ri_mean > 0:
                cv = ri_std / ri_mean
                if cv > 0.5:
                    confidence -= 15

        return max(min(confidence, 100), 0)

    def analyze(self) -> dict[str, Any]:
        """
        Run residual income analysis.

        Returns:
            Dictionary with analysis results
        """
        result = self.calculate_intrinsic_value()
        return result.to_dict()


# Legacy function for backward compatibility
def calculate_residual_income(
    ticker: str, net_income: float, equity: float, cost_of_equity: float
) -> dict[str, float]:
    """
    Calculate the Residual Income for a given stock.
    Legacy function maintained for backward compatibility.

    Parameters:
    - ticker (str): The stock ticker symbol.
    - net_income (float): The net income of the company.
    - equity (float): The equity capital of the company.
    - cost_of_equity (float): The cost of equity capital (as a decimal).

    Returns:
    - Dict[str, float]: A dictionary containing the ticker, residual income, and undervalued status.
    """
    # Calculate the equity charge
    equity_charge = equity * cost_of_equity

    # Calculate residual income
    residual_income = net_income - equity_charge

    # Determine if the stock is undervalued
    undervalued = residual_income > 0

    return {"ticker": ticker, "residual_income": residual_income, "undervalued": undervalued}
