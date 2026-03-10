"""
Discounted Cash Flow (DCF) Valuation Model

Estimates intrinsic value based on projected free cash flows
discounted back to present value using WACC.

Supports dynamic WACC computation when a ``MacroDataService`` is provided,
falling back to the static ``DEFAULT_WACC`` constant for backwards compat.
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import TYPE_CHECKING, Any

import numpy as np
import yfinance as yf

from src.config.constants import DEFAULT_WACC

if TYPE_CHECKING:
    from src.services.macro_data_service import MacroDataService

logger = logging.getLogger(__name__)


@dataclass
class DCFResult:
    """DCF model calculation result."""

    ticker: str
    intrinsic_value: float  # Per share
    enterprise_value: float
    current_price: float
    upside_potential: float
    undervalued: bool

    # Model inputs
    wacc: float
    terminal_growth: float
    projection_years: int

    # Calculated values
    historical_fcf: list[float] = field(default_factory=list)
    projected_fcf: list[float] = field(default_factory=list)
    fcf_cagr: float = 0.0
    pv_fcf: float = 0.0
    terminal_value: float = 0.0
    pv_terminal: float = 0.0

    # Sensitivity analysis
    sensitivity: dict[str, float] = field(default_factory=dict)

    # Confidence
    confidence: float = 0.0
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ticker": self.ticker,
            "intrinsic_value": self.intrinsic_value,
            "enterprise_value": self.enterprise_value,
            "current_price": self.current_price,
            "upside_potential": self.upside_potential,
            "undervalued": self.undervalued,
            "wacc": self.wacc,
            "terminal_growth": self.terminal_growth,
            "fcf_cagr": self.fcf_cagr,
            "pv_fcf": self.pv_fcf,
            "terminal_value": self.terminal_value,
            "sensitivity": self.sensitivity,
            "confidence": self.confidence,
            "errors": self.errors,
        }


class DCFModel:
    """
    Discounted Cash Flow valuation model.

    Formula:
        Intrinsic Value = Σ(FCF_t / (1 + WACC)^t) + Terminal Value / (1 + WACC)^n

    Where:
        - FCF_t = Free Cash Flow in year t
        - WACC = Weighted Average Cost of Capital
        - Terminal Value = FCF_n × (1 + g) / (WACC - g)
        - g = Terminal growth rate (typically 2-3%)
    """

    # Default parameters (imported from constants.py for single source of truth)
    DEFAULT_TERMINAL_GROWTH = 0.025
    DEFAULT_PROJECTION_YEARS = 5

    # Growth rate bounds
    MAX_GROWTH_RATE = 0.25  # 25% max
    MIN_GROWTH_RATE = -0.10  # -10% min

    def __init__(
        self,
        ticker: str,
        wacc: float = DEFAULT_WACC,
        terminal_growth: float = DEFAULT_TERMINAL_GROWTH,
        projection_years: int = DEFAULT_PROJECTION_YEARS,
        macro_service: MacroDataService | None = None,
    ):
        """
        Initialize DCF Model.

        Args:
            ticker: Stock ticker symbol
            wacc: Weighted Average Cost of Capital (ignored if macro_service computes it)
            terminal_growth: Terminal growth rate (ignored if macro_service computes it)
            projection_years: Years to project FCF
            macro_service: Optional live macro data provider for dynamic WACC/growth
        """
        self.ticker = ticker
        self.projection_years = projection_years
        self._stock = None
        self._info = None
        self._macro = macro_service

        # If a macro service is available, attempt dynamic WACC and growth
        if macro_service is not None:
            self.wacc = self._compute_dynamic_wacc(wacc)
            self.terminal_growth = self._compute_dynamic_terminal_growth(terminal_growth)
        else:
            self.wacc = wacc
            self.terminal_growth = terminal_growth

    # ── Dynamic macro helpers ──────────────────────────────────────────

    def _compute_dynamic_wacc(self, fallback: float) -> float:
        """Compute WACC from live macro data, falling back to the static value."""
        try:
            info = self._get_info()
            beta = info.get("beta", 1.0) or 1.0
            total_debt = info.get("totalDebt", 0) or 0
            market_cap = info.get("marketCap", 0) or 0
            debt_ratio = total_debt / (total_debt + market_cap) if market_cap > 0 else 0.3

            wacc = self._macro.get_dynamic_wacc(
                beta=beta,
                equity_risk_premium=0.05,
                debt_ratio=debt_ratio,
                cost_of_debt=0.045,
                tax_rate=0.21,
            )
            logger.info("DCF %s: dynamic WACC = %.4f", self.ticker, wacc)
            return wacc
        except Exception as exc:
            logger.warning(
                "DCF %s: dynamic WACC failed (%s), using %.4f", self.ticker, exc, fallback
            )
            return fallback

    def _compute_dynamic_terminal_growth(self, fallback: float) -> float:
        """Estimate terminal growth from inflation + real GDP growth."""
        try:
            growth = self._macro.get_dynamic_growth_rate()
            # Terminal growth should not exceed WACC - 1% spread
            capped = min(growth, self.wacc - 0.01) if self.wacc > 0.02 else growth
            logger.info("DCF %s: dynamic terminal growth = %.4f", self.ticker, capped)
            return capped
        except Exception as exc:
            logger.warning(
                "DCF %s: dynamic growth failed (%s), using %.4f", self.ticker, exc, fallback
            )
            return fallback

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

    def fetch_financials(self) -> tuple[list[float], dict[str, Any]]:
        """
        Fetch historical Free Cash Flow from financial statements.

        Returns:
            Tuple of (FCF list, metadata dict)
        """
        stock = self._get_stock()
        cash_flow = stock.cashflow

        if cash_flow.empty:
            raise ValueError(f"Cash flow data not available for {self.ticker}")

        # Try to get Free Cash Flow
        fcf_row = None
        for row_name in ["Free Cash Flow", "FreeCashFlow"]:
            if row_name in cash_flow.index:
                fcf_row = cash_flow.loc[row_name]
                break

        if fcf_row is None:
            # Calculate FCF from Operating CF - CapEx
            if "Operating Cash Flow" in cash_flow.index:
                operating_cf = cash_flow.loc["Operating Cash Flow"]
                capex = (
                    cash_flow.loc["Capital Expenditures"]
                    if "Capital Expenditures" in cash_flow.index
                    else 0
                )
                fcf_row = operating_cf + capex  # CapEx is typically negative
            else:
                raise ValueError("Cannot calculate FCF: missing cash flow data")

        # Get last 4-5 years of data
        fcf_values = fcf_row.dropna().values[:5]

        if len(fcf_values) < 2:
            raise ValueError("Insufficient FCF history for DCF analysis")

        # Convert to list and reverse to chronological order (oldest first)
        fcf_list = [float(x) for x in fcf_values[::-1]]

        metadata = {
            "years_available": len(fcf_list),
            "latest_fcf": fcf_list[-1],
            "oldest_fcf": fcf_list[0],
        }

        return fcf_list, metadata

    def calculate_cagr(self, values: list[float]) -> float:
        """
        Calculate Compound Annual Growth Rate.

        Args:
            values: List of values (chronological order)

        Returns:
            CAGR as decimal
        """
        if len(values) < 2:
            return 0.0

        start_value = values[0]
        end_value = values[-1]
        years = len(values) - 1

        if start_value <= 0 or end_value <= 0:
            # Handle negative or zero FCF
            # Use simple average growth rate instead
            growth_rates = []
            for i in range(1, len(values)):
                if values[i - 1] != 0:
                    growth_rates.append((values[i] - values[i - 1]) / abs(values[i - 1]))

            if growth_rates:
                return np.mean(growth_rates)
            return 0.0

        cagr = (end_value / start_value) ** (1 / years) - 1

        # Bound the growth rate
        return max(min(cagr, self.MAX_GROWTH_RATE), self.MIN_GROWTH_RATE)

    def project_cash_flows(self, historical_fcf: list[float], cagr: float) -> list[float]:
        """
        Project future Free Cash Flows.

        Args:
            historical_fcf: Historical FCF values
            cagr: Growth rate to use for projections

        Returns:
            List of projected FCF values
        """
        last_fcf = historical_fcf[-1]
        projected = []

        # Use declining growth rate if CAGR is high
        growth_rate = cagr
        decay_factor = 0.9  # Growth decays toward terminal rate

        for year in range(1, self.projection_years + 1):
            # Decay growth rate toward terminal growth
            if growth_rate > self.terminal_growth:
                growth_rate = max(growth_rate * decay_factor, self.terminal_growth)

            projected_fcf = last_fcf * (1 + growth_rate) ** year
            projected.append(projected_fcf)

        return projected

    def calculate_present_value(self, cash_flows: list[float]) -> float:
        """
        Calculate present value of projected cash flows.

        Args:
            cash_flows: List of future cash flows

        Returns:
            Sum of discounted cash flows
        """
        pv = 0.0
        for i, cf in enumerate(cash_flows):
            pv += cf / (1 + self.wacc) ** (i + 1)
        return pv

    def calculate_terminal_value(self, final_fcf: float) -> tuple[float, list[str]]:
        """
        Calculate terminal value using Gordon Growth Model.

        Args:
            final_fcf: Final year projected FCF

        Returns:
            Tuple of (terminal value, list of warnings)
        """
        warnings = []

        # Validate inputs
        if final_fcf <= 0:
            warnings.append(f"Negative FCF ({final_fcf:,.0f}): using exit multiple method")
            # Use EV/FCF multiple for negative FCF companies
            return abs(final_fcf) * 15, warnings

        # Check for invalid WACC/growth relationship
        spread = self.wacc - self.terminal_growth
        MIN_SPREAD = 0.01  # Minimum 1% spread required

        if spread < MIN_SPREAD:
            warnings.append(
                f"WACC ({self.wacc:.1%}) too close to terminal growth ({self.terminal_growth:.1%}). "
                f"Using minimum spread of {MIN_SPREAD:.1%}"
            )
            spread = MIN_SPREAD

        terminal_fcf = final_fcf * (1 + self.terminal_growth)
        terminal_value = terminal_fcf / spread

        # Sanity check: terminal value shouldn't be more than 50x final FCF
        MAX_MULTIPLE = 50
        if terminal_value > final_fcf * MAX_MULTIPLE:
            warnings.append(
                f"Terminal value capped at {MAX_MULTIPLE}x FCF (was {terminal_value / final_fcf:.1f}x)"
            )
            terminal_value = final_fcf * MAX_MULTIPLE

        return terminal_value, warnings

    def calculate_intrinsic_value(self) -> DCFResult:
        """
        Calculate intrinsic value per share using DCF.

        Returns:
            DCFResult with all calculations
        """
        errors = []

        try:
            # Fetch data
            historical_fcf, metadata = self.fetch_financials()
            info = self._get_info()

            # Get current price
            stock = self._get_stock()
            hist = stock.history(period="5d")
            current_price = (
                float(hist["Close"].iloc[-1]) if not hist.empty else info.get("currentPrice", 0)
            )

            # Calculate CAGR
            fcf_cagr = self.calculate_cagr(historical_fcf)

            # Project FCF
            projected_fcf = self.project_cash_flows(historical_fcf, fcf_cagr)

            # Calculate PV of projected FCF
            pv_fcf = self.calculate_present_value(projected_fcf)

            # Calculate terminal value
            terminal_value, tv_warnings = self.calculate_terminal_value(projected_fcf[-1])
            errors.extend(tv_warnings)  # Add any warnings from terminal value calc
            pv_terminal = terminal_value / (1 + self.wacc) ** self.projection_years

            # Enterprise Value
            enterprise_value = pv_fcf + pv_terminal

            # Adjust for net debt to get equity value
            total_debt = info.get("totalDebt", 0) or 0
            cash = info.get("totalCash", 0) or 0
            net_debt = total_debt - cash

            equity_value = enterprise_value - net_debt

            # Get shares outstanding
            shares = info.get("sharesOutstanding", 0)
            if shares <= 0:
                errors.append("Shares outstanding not available")
                shares = info.get("impliedSharesOutstanding", 1)

            # Intrinsic value per share
            intrinsic_value = equity_value / shares if shares > 0 else 0

            # Ensure positive value
            intrinsic_value = max(intrinsic_value, 0)

            # Calculate upside
            upside = (intrinsic_value - current_price) / current_price if current_price > 0 else 0
            undervalued = intrinsic_value > current_price

            # Sensitivity analysis
            sensitivity = self._sensitivity_analysis(projected_fcf)

            # Calculate confidence
            confidence = self._calculate_confidence(historical_fcf, fcf_cagr, errors)

            return DCFResult(
                ticker=self.ticker,
                intrinsic_value=intrinsic_value,
                enterprise_value=enterprise_value,
                current_price=current_price,
                upside_potential=upside,
                undervalued=undervalued,
                wacc=self.wacc,
                terminal_growth=self.terminal_growth,
                projection_years=self.projection_years,
                historical_fcf=historical_fcf,
                projected_fcf=projected_fcf,
                fcf_cagr=fcf_cagr,
                pv_fcf=pv_fcf,
                terminal_value=terminal_value,
                pv_terminal=pv_terminal,
                sensitivity=sensitivity,
                confidence=confidence,
                errors=errors,
            )

        except Exception as e:
            logger.error(f"DCF calculation failed for {self.ticker}: {e}")
            return DCFResult(
                ticker=self.ticker,
                intrinsic_value=0.0,
                enterprise_value=0.0,
                current_price=0.0,
                upside_potential=0.0,
                undervalued=False,
                wacc=self.wacc,
                terminal_growth=self.terminal_growth,
                projection_years=self.projection_years,
                confidence=0.0,
                errors=[str(e)],
            )

    def _sensitivity_analysis(self, projected_fcf: list[float]) -> dict[str, float]:
        """
        Perform sensitivity analysis on WACC and terminal growth.

        Returns:
            Dictionary of scenario values
        """
        if not projected_fcf:
            return {}

        scenarios = {}
        base_pv = self.calculate_present_value(projected_fcf)
        _base_terminal = self.calculate_terminal_value(projected_fcf[-1])

        # WACC sensitivity (+/- 1%)
        for wacc_adj in [-0.01, 0.01]:
            adj_wacc = self.wacc + wacc_adj
            adj_pv = sum(cf / (1 + adj_wacc) ** (i + 1) for i, cf in enumerate(projected_fcf))
            adj_terminal = (
                projected_fcf[-1] * (1 + self.terminal_growth) / (adj_wacc - self.terminal_growth)
            )
            adj_pv_terminal = adj_terminal / (1 + adj_wacc) ** self.projection_years

            label = f"wacc_{'+' if wacc_adj > 0 else ''}{int(wacc_adj * 100)}%"
            scenarios[label] = adj_pv + adj_pv_terminal

        # Terminal growth sensitivity (+/- 0.5%)
        for growth_adj in [-0.005, 0.005]:
            adj_growth = self.terminal_growth + growth_adj
            adj_terminal = projected_fcf[-1] * (1 + adj_growth) / (self.wacc - adj_growth)
            adj_pv_terminal = adj_terminal / (1 + self.wacc) ** self.projection_years

            label = f"growth_{'+' if growth_adj > 0 else ''}{growth_adj * 100:.1f}%"
            scenarios[label] = base_pv + adj_pv_terminal

        return scenarios

    def _calculate_confidence(
        self, historical_fcf: list[float], cagr: float, errors: list[str]
    ) -> float:
        """Calculate confidence score for the DCF estimate."""
        confidence = 100.0

        # Reduce confidence for errors
        confidence -= len(errors) * 10

        # Reduce for limited history
        if len(historical_fcf) < 4:
            confidence -= (4 - len(historical_fcf)) * 10

        # Reduce for negative FCF
        negative_years = sum(1 for fcf in historical_fcf if fcf < 0)
        confidence -= negative_years * 15

        # Reduce for extreme growth rates
        if abs(cagr) > 0.20:
            confidence -= 15
        elif abs(cagr) > 0.15:
            confidence -= 10

        # Reduce for high volatility in FCF
        if len(historical_fcf) > 2:
            fcf_std = np.std(historical_fcf)
            fcf_mean = np.mean([abs(x) for x in historical_fcf])
            if fcf_mean > 0:
                cv = fcf_std / fcf_mean
                if cv > 0.5:
                    confidence -= 15
                elif cv > 0.3:
                    confidence -= 10

        return max(confidence, 0)

    def analyze(self) -> dict[str, Any]:
        """
        Run full DCF analysis.

        Returns:
            Dictionary with analysis results
        """
        result = self.calculate_intrinsic_value()
        return result.to_dict()
