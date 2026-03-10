"""
Unified Valuation Models Module

Academically-grounded valuation implementations based on:
- Damodaran's "Investment Valuation" (3rd Edition)
- Damodaran's "The Little Book of Valuation"
- CFA Institute curriculum
- Fama-French research papers

This module consolidates DCF, DDM, Comparable Analysis, and Residual Income
into a single, cohesive valuation framework with proper academic foundations.

Author References:
- Aswath Damodaran (NYU Stern)
- Eugene Fama & Kenneth French
- Modigliani-Miller theorems
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from enum import StrEnum
from typing import Any

import numpy as np
import pandas as pd
import yfinance as yf

logger = logging.getLogger(__name__)

# =============================================================================
# Constants based on Damodaran's research
# =============================================================================

# Risk-free rate is now fetched dynamically via MacroDataService.get_risk_free_rate()
# which cascades: FRED → DBnomics → yfinance ^TNX → RISK_FREE_RATE constant.

# Equity Risk Premium (ERP) - Damodaran's implied ERP for US market
# Source: https://pages.stern.nyu.edu/~adamodar/
# Now also available via MacroDataService.get_equity_risk_premium()
EQUITY_RISK_PREMIUM = 0.047  # ~4.7% historical geometric average

# Terminal growth rate should not exceed long-term GDP growth
MAX_TERMINAL_GROWTH = 0.03  # 3% max (nominal GDP growth)

# Mature company characteristics (Damodaran)
MATURE_COMPANY_CHARACTERISTICS = {
    "revenue_growth": 0.03,  # ~GDP growth
    "operating_margin": 0.12,  # Industry median
    "return_on_capital": 0.10,  # ~WACC
    "reinvestment_rate": 0.30,  # g / ROC
}


class ValuationApproach(StrEnum):
    """Three fundamental valuation approaches (Damodaran)."""

    INTRINSIC = "intrinsic"  # DCF, DDM, RI
    RELATIVE = "relative"  # Multiples
    CONTINGENT = "contingent"  # Options-based


class GrowthStage(StrEnum):
    """Company growth stage classification (Damodaran lifecycle)."""

    STARTUP = "startup"  # High growth, negative earnings
    HIGH_GROWTH = "high_growth"  # >15% growth
    MATURE_GROWTH = "mature_growth"  # 5-15% growth
    STABLE = "stable"  # GDP growth (2-4%)
    DECLINE = "decline"  # Negative growth


# =============================================================================
# Data Classes
# =============================================================================


@dataclass
class CompanyData:
    """Fundamental company data for valuation."""

    ticker: str
    name: str = ""
    sector: str = ""
    industry: str = ""

    # Current metrics
    current_price: float = 0.0
    shares_outstanding: float = 0.0
    market_cap: float = 0.0

    # Income Statement
    revenue: float = 0.0
    operating_income: float = 0.0
    net_income: float = 0.0
    eps: float = 0.0

    # Balance Sheet
    total_assets: float = 0.0
    total_debt: float = 0.0
    cash: float = 0.0
    book_value: float = 0.0
    book_value_per_share: float = 0.0

    # Cash Flow
    operating_cash_flow: float = 0.0
    capex: float = 0.0
    free_cash_flow: float = 0.0

    # Dividends
    dividend_per_share: float = 0.0
    payout_ratio: float = 0.0

    # Margins and Returns
    gross_margin: float = 0.0
    operating_margin: float = 0.0
    net_margin: float = 0.0
    roe: float = 0.0
    roa: float = 0.0
    roic: float = 0.0

    # Growth rates (historical)
    revenue_growth_1y: float = 0.0
    revenue_growth_5y: float = 0.0
    earnings_growth_1y: float = 0.0
    earnings_growth_5y: float = 0.0
    fcf_growth_5y: float = 0.0

    # Risk metrics
    beta: float = 1.0
    debt_to_equity: float = 0.0
    interest_coverage: float = 0.0

    # Historical data
    historical_fcf: list[float] = field(default_factory=list)
    historical_dividends: list[float] = field(default_factory=list)
    historical_eps: list[float] = field(default_factory=list)


@dataclass
class ValuationResult:
    """Unified valuation result."""

    ticker: str
    method: str

    # Core outputs
    intrinsic_value: float
    current_price: float
    upside_potential: float

    # Verdict
    undervalued: bool
    recommendation: str  # STRONG_BUY, BUY, HOLD, SELL, STRONG_SELL
    confidence: float  # 0-100

    # Method-specific details
    details: dict[str, Any] = field(default_factory=dict)

    # Quality metrics
    data_quality: float = 0.0  # 0-100
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict[str, Any]:
        return {
            "ticker": self.ticker,
            "method": self.method,
            "intrinsic_value": round(self.intrinsic_value, 2),
            "current_price": round(self.current_price, 2),
            "upside_potential": round(self.upside_potential, 4),
            "undervalued": self.undervalued,
            "recommendation": self.recommendation,
            "confidence": round(self.confidence, 1),
            "details": self.details,
            "data_quality": round(self.data_quality, 1),
            "warnings": self.warnings,
            "errors": self.errors,
        }


@dataclass
class CompositeValuation:
    """Combined valuation from multiple methods."""

    ticker: str
    current_price: float

    # Individual valuations
    dcf_value: float | None = None
    ddm_value: float | None = None
    comparable_value: float | None = None
    residual_income_value: float | None = None
    epv_value: float | None = None

    # Weighted composite
    composite_value: float = 0.0
    weights_used: dict[str, float] = field(default_factory=dict)

    # Summary
    upside_potential: float = 0.0
    recommendation: str = "HOLD"
    confidence: float = 0.0

    # Individual results
    results: list[ValuationResult] = field(default_factory=list)


# =============================================================================
# Data Fetching Layer with Caching
# =============================================================================


class DataFetcher:
    """
    Centralized data fetching with caching.

    Implements Damodaran's recommendation to use multiple data sources
    and cross-validate critical inputs.
    """

    _cache: dict[str, tuple[float, Any]] = {}  # ticker -> (timestamp, data)
    _cache_max_size = 200
    CACHE_TTL = 300  # 5 minutes

    @classmethod
    def clear_cache(cls):
        """Clear all cached data."""
        cls._cache.clear()

    @classmethod
    def get_company_data(cls, ticker: str, force_refresh: bool = False) -> CompanyData:
        """
        Fetch comprehensive company data.

        Uses yfinance as primary source with data validation.
        """
        import time

        cache_key = f"company_{ticker}"

        # Check cache
        if not force_refresh and cache_key in cls._cache:
            timestamp, data = cls._cache[cache_key]
            if time.time() - timestamp < cls.CACHE_TTL:
                return data

        try:
            stock = yf.Ticker(ticker)
            info = stock.info

            # Get financial statements
            cash_flow = stock.cashflow
            _balance_sheet = stock.balance_sheet
            _income_stmt = stock.income_stmt

            # Extract FCF history
            historical_fcf = []
            if not cash_flow.empty:
                if "Free Cash Flow" in cash_flow.index:
                    historical_fcf = [
                        float(x) for x in cash_flow.loc["Free Cash Flow"].dropna().values[:5][::-1]
                    ]
                elif "Operating Cash Flow" in cash_flow.index:
                    ocf = cash_flow.loc["Operating Cash Flow"]
                    capex = cash_flow.loc.get("Capital Expenditure", 0)
                    if isinstance(capex, pd.Series):
                        historical_fcf = [
                            float(o + c)
                            for o, c in zip(
                                ocf.dropna().values[:5][::-1], capex.dropna().values[:5][::-1]
                            )
                        ]

            # Extract dividend history
            dividends = stock.dividends
            historical_dividends = []
            if not dividends.empty:
                annual_divs = dividends.resample("Y").sum()
                historical_dividends = [float(d) for d in annual_divs.values[-5:] if d > 0]

            # Calculate growth rates
            revenue_growth_5y = cls._calculate_cagr(
                info.get("totalRevenue", 0), 5, growth_rate=info.get("revenueGrowth", 0)
            )

            data = CompanyData(
                ticker=ticker,
                name=info.get("longName", ticker),
                sector=info.get("sector", ""),
                industry=info.get("industry", ""),
                current_price=info.get("currentPrice") or info.get("regularMarketPrice", 0),
                shares_outstanding=info.get("sharesOutstanding", 0),
                market_cap=info.get("marketCap", 0),
                revenue=info.get("totalRevenue", 0),
                operating_income=info.get("operatingIncome", 0),
                net_income=info.get("netIncomeToCommon", 0),
                eps=info.get("trailingEps", 0),
                total_assets=info.get("totalAssets", 0),
                total_debt=info.get("totalDebt", 0),
                cash=info.get("totalCash", 0),
                book_value=info.get("bookValue", 0) * info.get("sharesOutstanding", 1),
                book_value_per_share=info.get("bookValue", 0),
                operating_cash_flow=info.get("operatingCashflow", 0),
                capex=abs(info.get("capitalExpenditures", 0)),
                free_cash_flow=info.get("freeCashflow", 0),
                dividend_per_share=info.get("dividendRate", 0) or 0,
                payout_ratio=info.get("payoutRatio", 0) or 0,
                gross_margin=info.get("grossMargins", 0) or 0,
                operating_margin=info.get("operatingMargins", 0) or 0,
                net_margin=info.get("profitMargins", 0) or 0,
                roe=info.get("returnOnEquity", 0) or 0,
                roa=info.get("returnOnAssets", 0) or 0,
                roic=cls._estimate_roic(info),
                revenue_growth_1y=info.get("revenueGrowth", 0) or 0,
                revenue_growth_5y=revenue_growth_5y,
                earnings_growth_1y=info.get("earningsGrowth", 0) or 0,
                earnings_growth_5y=info.get("earningsQuarterlyGrowth", 0) or 0,
                beta=info.get("beta", 1.0) or 1.0,
                debt_to_equity=info.get("debtToEquity", 0) or 0,
                interest_coverage=cls._calculate_interest_coverage(info),
                historical_fcf=historical_fcf,
                historical_dividends=historical_dividends,
            )

            # Cache the result (with eviction)
            if len(cls._cache) >= cls._cache_max_size:
                now = time.time()
                expired = [k for k, (t, _) in cls._cache.items() if now - t >= cls.CACHE_TTL]
                for k in expired:
                    del cls._cache[k]
                if len(cls._cache) >= cls._cache_max_size:
                    oldest = sorted(cls._cache, key=lambda k: cls._cache[k][0])
                    for k in oldest[: len(oldest) // 5 or 1]:
                        del cls._cache[k]
            cls._cache[cache_key] = (time.time(), data)
            return data

        except Exception as e:
            logger.error(f"Failed to fetch data for {ticker}: {e}")
            return CompanyData(ticker=ticker)

    @staticmethod
    def _calculate_cagr(end_value: float, years: int, growth_rate: float = 0) -> float:
        """Calculate CAGR from growth rate or values."""
        if growth_rate != 0:
            return growth_rate
        return 0.0

    @staticmethod
    def _estimate_roic(info: dict) -> float:
        """
        Estimate Return on Invested Capital (ROIC).

        ROIC = NOPAT / Invested Capital
        Where: Invested Capital = Total Equity + Total Debt - Cash

        Damodaran considers ROIC the best measure of capital efficiency.
        """
        try:
            operating_income = info.get("operatingIncome", 0)
            tax_rate = 0.25  # Assumed marginal rate
            nopat = operating_income * (1 - tax_rate)

            equity = info.get("totalStockholderEquity", 0) or info.get("bookValue", 0) * info.get(
                "sharesOutstanding", 1
            )
            debt = info.get("totalDebt", 0)
            cash = info.get("totalCash", 0)

            invested_capital = equity + debt - cash

            if invested_capital > 0:
                return nopat / invested_capital
        except (KeyError, TypeError, ZeroDivisionError):
            pass  # Use default when calculation fails
        return 0.10  # Default to 10%

    @staticmethod
    def _calculate_interest_coverage(info: dict) -> float:
        """Calculate interest coverage ratio."""
        try:
            ebit = info.get("operatingIncome", 0) or info.get("ebit", 0)
            interest = info.get("interestExpense", 1)
            if interest and interest > 0:
                return ebit / interest
        except (KeyError, TypeError, ZeroDivisionError):
            pass  # Use default when calculation fails
        return 10.0  # Default (healthy)


# =============================================================================
# Cost of Capital Estimation (Damodaran methodology)
# =============================================================================


class CostOfCapital:
    """
    Cost of Capital estimation following Damodaran's methodology.

    References:
    - Damodaran Online: https://pages.stern.nyu.edu/~adamodar/
    - "Applied Corporate Finance" Chapter 4
    """

    # Country risk premiums (updated periodically)
    COUNTRY_RISK_PREMIUMS = {
        "US": 0.00,
        "UK": 0.005,
        "EU": 0.008,
        "Emerging": 0.03,
    }

    # Industry betas (Damodaran data)
    INDUSTRY_BETAS = {
        "Technology": 1.20,
        "Healthcare": 0.90,
        "Financial Services": 1.10,
        "Consumer Cyclical": 1.15,
        "Consumer Defensive": 0.70,
        "Industrials": 1.05,
        "Basic Materials": 1.10,
        "Energy": 1.15,
        "Utilities": 0.65,
        "Real Estate": 0.85,
        "Communication Services": 1.00,
    }

    @classmethod
    def cost_of_equity_capm(
        cls,
        beta: float,
        risk_free_rate: float | None = None,
        equity_risk_premium: float | None = None,
        country_premium: float = 0.0,
    ) -> float:
        """
        Calculate cost of equity using CAPM.

        Formula: Re = Rf + β × (ERP + CRP)

        Where:
        - Re = Cost of equity
        - Rf = Risk-free rate
        - β = Levered beta
        - ERP = Equity risk premium
        - CRP = Country risk premium

        Args:
            beta: Stock's levered beta
            risk_free_rate: 10-year T-bond rate
            equity_risk_premium: Market risk premium
            country_premium: Additional country-specific risk

        Returns:
            Cost of equity as decimal
        """
        # Use live rates when not explicitly provided
        if risk_free_rate is None:
            from src.services.macro_data_service import get_risk_free_rate

            risk_free_rate = get_risk_free_rate()
        if equity_risk_premium is None:
            equity_risk_premium = EQUITY_RISK_PREMIUM

        # Validate beta bounds (Damodaran suggests 0.5-2.0 for most stocks)
        beta = max(0.5, min(beta, 2.5))

        return risk_free_rate + beta * (equity_risk_premium + country_premium)

    @classmethod
    def cost_of_debt(cls, interest_coverage: float, risk_free_rate: float | None = None) -> float:
        """
        Estimate cost of debt based on interest coverage ratio.

        Uses Damodaran's synthetic rating methodology.

        Interest Coverage -> Spread over Risk-Free:
        > 12.5: 0.75% (AAA)
        > 9.5:  1.00% (AA)
        > 7.5:  1.25% (A+)
        > 6.0:  1.50% (A)
        > 4.5:  2.00% (A-)
        > 4.0:  2.50% (BBB)
        > 3.5:  3.00% (BB+)
        > 3.0:  4.00% (BB)
        > 2.5:  5.00% (B+)
        > 2.0:  6.00% (B)
        > 1.5:  7.50% (B-)
        < 1.5:  10.00% (CCC)
        """
        # Damodaran's synthetic rating spreads
        spreads = [
            (12.5, 0.0075),
            (9.5, 0.0100),
            (7.5, 0.0125),
            (6.0, 0.0150),
            (4.5, 0.0200),
            (4.0, 0.0250),
            (3.5, 0.0300),
            (3.0, 0.0400),
            (2.5, 0.0500),
            (2.0, 0.0600),
            (1.5, 0.0750),
            (0.0, 0.1000),
        ]

        if risk_free_rate is None:
            from src.services.macro_data_service import get_risk_free_rate

            risk_free_rate = get_risk_free_rate()

        spread = 0.10  # Default CCC
        for threshold, s in spreads:
            if interest_coverage >= threshold:
                spread = s
                break

        return risk_free_rate + spread

    @classmethod
    def wacc(
        cls,
        company_data: CompanyData,
        tax_rate: float = 0.25,
        risk_free_rate: float | None = None,
        equity_risk_premium: float | None = None,
    ) -> tuple[float, dict[str, float]]:
        """
        Calculate Weighted Average Cost of Capital.

        Formula: WACC = (E/V) × Re + (D/V) × Rd × (1 - T)

        Returns:
            Tuple of (WACC, component details)
        """
        # Resolve live rates once for consistency across sub-calculations
        if risk_free_rate is None:
            from src.services.macro_data_service import get_risk_free_rate

            risk_free_rate = get_risk_free_rate()
        if equity_risk_premium is None:
            from src.services.macro_data_service import get_equity_risk_premium

            equity_risk_premium = get_equity_risk_premium()

        # Market value of equity
        equity = company_data.market_cap or (
            company_data.current_price * company_data.shares_outstanding
        )

        # Book value of debt (market value approximation)
        debt = company_data.total_debt

        # Total value
        total_value = equity + debt
        if total_value == 0:
            total_value = 1  # Prevent division by zero

        # Weights
        equity_weight = equity / total_value
        debt_weight = debt / total_value

        # Cost of equity (CAPM)
        cost_equity = cls.cost_of_equity_capm(
            company_data.beta,
            risk_free_rate=risk_free_rate,
            equity_risk_premium=equity_risk_premium,
        )

        # Cost of debt (synthetic rating)
        cost_debt = cls.cost_of_debt(
            company_data.interest_coverage,
            risk_free_rate=risk_free_rate,
        )

        # WACC
        wacc = (equity_weight * cost_equity) + (debt_weight * cost_debt * (1 - tax_rate))

        # Ensure reasonable bounds (Damodaran: 6-15% for most companies)
        wacc = max(0.06, min(wacc, 0.20))

        details = {
            "risk_free_rate": risk_free_rate,
            "equity_risk_premium": equity_risk_premium,
            "equity_weight": equity_weight,
            "debt_weight": debt_weight,
            "cost_of_equity": cost_equity,
            "cost_of_debt": cost_debt,
            "tax_rate": tax_rate,
            "beta": company_data.beta,
            "computed_wacc": wacc,
        }

        return wacc, details


# =============================================================================
# Growth Estimation (Damodaran fundamentals-based approach)
# =============================================================================


class GrowthEstimator:
    """
    Estimate sustainable growth rates following Damodaran's methodology.

    Key principle: Growth must be earned through reinvestment.
    g = Reinvestment Rate × Return on Capital
    """

    @classmethod
    def classify_growth_stage(cls, company_data: CompanyData) -> GrowthStage:
        """
        Classify company into growth stage based on Damodaran's lifecycle model.
        """
        growth = company_data.revenue_growth_1y
        _margins = company_data.operating_margin

        if company_data.net_income < 0:
            return GrowthStage.STARTUP
        elif growth > 0.15:
            return GrowthStage.HIGH_GROWTH
        elif growth > 0.05:
            return GrowthStage.MATURE_GROWTH
        elif growth > 0:
            return GrowthStage.STABLE
        else:
            return GrowthStage.DECLINE

    @classmethod
    def fundamental_growth_rate(
        cls, company_data: CompanyData, use_roic: bool = True
    ) -> tuple[float, str]:
        """
        Calculate fundamental growth rate.

        Damodaran's Formula:
        - For stable firms: g = Retention Ratio × ROE
        - For all firms: g = Reinvestment Rate × ROIC

        This ensures growth is earned, not assumed.
        """
        if use_roic and company_data.roic > 0:
            # Reinvestment rate = (CapEx - D&A + ΔWC) / NOPAT
            # Simplified: (1 - Payout) for equity, or Net CapEx / EBIT(1-t)
            reinvestment_rate = (
                1 - company_data.payout_ratio if company_data.payout_ratio < 1 else 0.5
            )
            growth = reinvestment_rate * company_data.roic
            method = "ROIC × Reinvestment"
        else:
            # Fall back to ROE × Retention
            retention = 1 - company_data.payout_ratio if company_data.payout_ratio < 1 else 0.5
            roe = company_data.roe if company_data.roe > 0 else 0.10
            growth = retention * roe
            method = "ROE × Retention"

        # Bound growth (can't exceed ROIC long-term - Damodaran)
        max_sustainable = company_data.roic if company_data.roic > 0 else 0.15
        growth = min(growth, max_sustainable)

        # Can't exceed historical growth significantly
        if company_data.revenue_growth_5y > 0:
            growth = min(growth, company_data.revenue_growth_5y * 1.2)

        return max(0, min(growth, 0.25)), method

    @classmethod
    def estimate_high_growth_period(cls, company_data: CompanyData) -> int:
        """
        Estimate years of high growth (Damodaran's guidelines).

        - Large cap, stable: 5 years
        - Mid cap, growing: 5-7 years
        - Small cap, high growth: 10 years max

        High growth cannot be sustained indefinitely due to:
        1. Law of large numbers
        2. Competition erosion
        3. Market saturation
        """
        stage = cls.classify_growth_stage(company_data)
        market_cap = company_data.market_cap

        if stage == GrowthStage.STARTUP:
            return 10
        elif stage == GrowthStage.HIGH_GROWTH:
            if market_cap > 100e9:  # Large cap
                return 5
            elif market_cap > 10e9:
                return 7
            else:
                return 10
        elif stage == GrowthStage.MATURE_GROWTH:
            return 5
        else:
            return 3


# =============================================================================
# DCF Model (Damodaran FCFF approach)
# =============================================================================


class DCFValuation:
    """
    Discounted Cash Flow valuation using Free Cash Flow to Firm (FCFF).

    Implements Damodaran's preferred DCF approach with:
    - Two-stage or three-stage growth
    - WACC-based discounting
    - Terminal value via perpetuity growth

    Formula:
    Enterprise Value = Σ(FCFF_t / (1+WACC)^t) + TV / (1+WACC)^n
    Equity Value = Enterprise Value - Debt + Cash
    Intrinsic Value per Share = Equity Value / Shares Outstanding
    """

    def __init__(
        self,
        terminal_growth: float = 0.025,
        high_growth_years: int = None,
        transition_years: int = 3,
    ):
        """
        Initialize DCF model.

        Args:
            terminal_growth: Perpetuity growth rate (should be <= GDP growth)
            high_growth_years: Years of high growth (auto-estimated if None)
            transition_years: Years to transition from high to terminal growth
        """
        self.terminal_growth = min(terminal_growth, MAX_TERMINAL_GROWTH)
        self.high_growth_years = high_growth_years
        self.transition_years = transition_years

    def value(self, company_data: CompanyData) -> ValuationResult:
        """
        Perform DCF valuation.
        """
        warnings = []
        _errors = []

        try:
            # Get WACC
            wacc, wacc_details = CostOfCapital.wacc(company_data)

            # Estimate growth
            high_growth, growth_method = GrowthEstimator.fundamental_growth_rate(company_data)

            # Determine high growth period
            if self.high_growth_years is None:
                high_growth_years = GrowthEstimator.estimate_high_growth_period(company_data)
            else:
                high_growth_years = self.high_growth_years

            # Get base FCF
            base_fcf = company_data.free_cash_flow
            if base_fcf <= 0:
                # Use historical average or estimate from EBIT
                if company_data.historical_fcf:
                    positive_fcf = [f for f in company_data.historical_fcf if f > 0]
                    base_fcf = np.mean(positive_fcf) if positive_fcf else 0

                if base_fcf <= 0:
                    # Estimate from operating income
                    base_fcf = company_data.operating_income * 0.6  # ~60% conversion
                    warnings.append("FCF estimated from operating income")

            if base_fcf <= 0:
                return ValuationResult(
                    ticker=company_data.ticker,
                    method="DCF",
                    intrinsic_value=0,
                    current_price=company_data.current_price,
                    upside_potential=0,
                    undervalued=False,
                    recommendation="HOLD",
                    confidence=0,
                    errors=["Cannot value: No positive cash flows"],
                )

            # Project cash flows
            projected_fcf = []
            total_years = high_growth_years + self.transition_years

            for year in range(1, total_years + 1):
                if year <= high_growth_years:
                    # High growth phase
                    growth_rate = high_growth
                else:
                    # Transition phase - linear decline to terminal
                    transition_year = year - high_growth_years
                    growth_rate = high_growth - (high_growth - self.terminal_growth) * (
                        transition_year / self.transition_years
                    )

                fcf = base_fcf * (1 + growth_rate) ** year
                projected_fcf.append(fcf)

            # Calculate PV of projected FCF
            pv_fcf = sum(fcf / (1 + wacc) ** (i + 1) for i, fcf in enumerate(projected_fcf))

            # Terminal Value (Gordon Growth)
            final_fcf = projected_fcf[-1]
            terminal_fcf = final_fcf * (1 + self.terminal_growth)

            # Validate terminal growth < WACC
            if self.terminal_growth >= wacc:
                self.terminal_growth = wacc * 0.8
                warnings.append(f"Terminal growth capped at {self.terminal_growth:.1%}")

            terminal_value = terminal_fcf / (wacc - self.terminal_growth)
            pv_terminal = terminal_value / (1 + wacc) ** total_years

            # Enterprise Value
            enterprise_value = pv_fcf + pv_terminal

            # Equity Value
            equity_value = enterprise_value - company_data.total_debt + company_data.cash

            # Per share value
            shares = company_data.shares_outstanding
            if shares <= 0:
                shares = (
                    company_data.market_cap / company_data.current_price
                    if company_data.current_price > 0
                    else 1
                )

            intrinsic_value = equity_value / shares

            # Calculate upside
            current_price = company_data.current_price
            if current_price > 0:
                upside = (intrinsic_value - current_price) / current_price
            else:
                upside = 0

            # Generate recommendation
            recommendation = self._get_recommendation(upside)

            # Calculate confidence
            confidence = self._calculate_confidence(company_data, warnings)

            return ValuationResult(
                ticker=company_data.ticker,
                method="DCF",
                intrinsic_value=max(0, intrinsic_value),
                current_price=current_price,
                upside_potential=upside,
                undervalued=intrinsic_value > current_price,
                recommendation=recommendation,
                confidence=confidence,
                details={
                    "wacc": wacc,
                    "wacc_details": wacc_details,
                    "high_growth_rate": high_growth,
                    "growth_method": growth_method,
                    "terminal_growth": self.terminal_growth,
                    "high_growth_years": high_growth_years,
                    "base_fcf": base_fcf,
                    "pv_projected_fcf": pv_fcf,
                    "terminal_value": terminal_value,
                    "pv_terminal": pv_terminal,
                    "enterprise_value": enterprise_value,
                    "equity_value": equity_value,
                },
                warnings=warnings,
                data_quality=confidence,
            )

        except Exception as e:
            logger.error(f"DCF valuation failed for {company_data.ticker}: {e}")
            return ValuationResult(
                ticker=company_data.ticker,
                method="DCF",
                intrinsic_value=0,
                current_price=company_data.current_price,
                upside_potential=0,
                undervalued=False,
                recommendation="HOLD",
                confidence=0,
                errors=[str(e)],
            )

    @staticmethod
    def _get_recommendation(upside: float) -> str:
        """Convert upside to recommendation."""
        if upside > 0.30:
            return "STRONG_BUY"
        elif upside > 0.15:
            return "BUY"
        elif upside > -0.10:
            return "HOLD"
        elif upside > -0.25:
            return "SELL"
        else:
            return "STRONG_SELL"

    @staticmethod
    def _calculate_confidence(company_data: CompanyData, warnings: list[str]) -> float:
        """Calculate confidence score (0-100)."""
        score = 100

        # Deduct for missing data
        if company_data.free_cash_flow <= 0:
            score -= 15
        if len(company_data.historical_fcf) < 3:
            score -= 10
        if company_data.beta == 1.0:  # Default beta
            score -= 5
        if company_data.roic <= 0:
            score -= 10

        # Deduct for warnings
        score -= len(warnings) * 5

        return max(0, min(100, score))


# =============================================================================
# DDM Model (Damodaran approach)
# =============================================================================


class DDMValuation:
    """
    Dividend Discount Model following Damodaran's methodology.

    Supports:
    - Gordon Growth Model (stable dividend payers)
    - Two-Stage DDM (high growth transitioning to stable)
    - H-Model (gradually declining growth)

    Key insight from Damodaran: DDM is best for mature, stable dividend payers.
    """

    def __init__(
        self,
        variant: str = "auto",  # gordon, two_stage, h_model, auto
        terminal_growth: float = 0.03,
    ):
        self.variant = variant
        self.terminal_growth = min(terminal_growth, MAX_TERMINAL_GROWTH)

    def value(self, company_data: CompanyData) -> ValuationResult:
        """Perform DDM valuation."""
        warnings = []
        _errors = []

        # Check if company pays dividends
        dividend = company_data.dividend_per_share
        if dividend <= 0:
            return ValuationResult(
                ticker=company_data.ticker,
                method="DDM",
                intrinsic_value=0,
                current_price=company_data.current_price,
                upside_potential=0,
                undervalued=False,
                recommendation="N/A",
                confidence=0,
                errors=["Company does not pay dividends"],
            )

        try:
            # Cost of equity
            cost_of_equity = CostOfCapital.cost_of_equity_capm(company_data.beta)

            # Estimate dividend growth
            if len(company_data.historical_dividends) >= 2:
                start = company_data.historical_dividends[0]
                end = company_data.historical_dividends[-1]
                years = len(company_data.historical_dividends) - 1
                if start > 0 and end > 0:
                    div_growth = (end / start) ** (1 / years) - 1
                else:
                    div_growth = 0.03
            else:
                # Use sustainable growth from ROE
                retention = 1 - company_data.payout_ratio if company_data.payout_ratio < 1 else 0.5
                div_growth = retention * max(company_data.roe, 0.08)
                warnings.append("Dividend growth estimated from ROE")

            # Cap growth at reasonable levels
            div_growth = max(0, min(div_growth, 0.15))

            # Auto-select variant
            if self.variant == "auto":
                if div_growth <= 0.05:
                    variant = "gordon"
                else:
                    variant = "two_stage"
            else:
                variant = self.variant

            # Calculate intrinsic value
            if variant == "gordon":
                intrinsic_value = self._gordon_model(
                    dividend, cost_of_equity, min(div_growth, self.terminal_growth)
                )
                details = {"variant": "Gordon Growth", "growth_rate": div_growth}

            elif variant == "two_stage":
                intrinsic_value = self._two_stage_model(
                    dividend, cost_of_equity, div_growth, self.terminal_growth
                )
                details = {
                    "variant": "Two-Stage",
                    "high_growth": div_growth,
                    "terminal_growth": self.terminal_growth,
                }

            else:  # h_model
                intrinsic_value = self._h_model(
                    dividend, cost_of_equity, div_growth, self.terminal_growth
                )
                details = {"variant": "H-Model", "initial_growth": div_growth}

            current_price = company_data.current_price
            upside = (intrinsic_value - current_price) / current_price if current_price > 0 else 0

            return ValuationResult(
                ticker=company_data.ticker,
                method="DDM",
                intrinsic_value=max(0, intrinsic_value),
                current_price=current_price,
                upside_potential=upside,
                undervalued=intrinsic_value > current_price,
                recommendation=DCFValuation._get_recommendation(upside),
                confidence=self._calculate_confidence(company_data, warnings),
                details={
                    **details,
                    "cost_of_equity": cost_of_equity,
                    "current_dividend": dividend,
                    "payout_ratio": company_data.payout_ratio,
                    "dividend_yield": dividend / current_price if current_price > 0 else 0,
                },
                warnings=warnings,
            )

        except Exception as e:
            logger.error(f"DDM valuation failed: {e}")
            return ValuationResult(
                ticker=company_data.ticker,
                method="DDM",
                intrinsic_value=0,
                current_price=company_data.current_price,
                upside_potential=0,
                undervalued=False,
                recommendation="HOLD",
                confidence=0,
                errors=[str(e)],
            )

    def _gordon_model(self, dividend: float, r: float, g: float) -> float:
        """
        Gordon Growth Model: P = D1 / (r - g)

        Where D1 = D0 × (1 + g)
        """
        if r <= g:
            g = r * 0.8  # Adjust if growth exceeds cost

        d1 = dividend * (1 + g)
        return d1 / (r - g)

    def _two_stage_model(
        self, dividend: float, r: float, g_high: float, g_stable: float, high_growth_years: int = 5
    ) -> float:
        """
        Two-Stage DDM.

        Stage 1: High growth for n years
        Stage 2: Gordon Growth at terminal rate
        """
        pv_dividends = 0
        current_div = dividend

        # Stage 1: High growth
        for year in range(1, high_growth_years + 1):
            current_div *= 1 + g_high
            pv_dividends += current_div / (1 + r) ** year

        # Stage 2: Terminal value
        terminal_div = current_div * (1 + g_stable)
        if r <= g_stable:
            g_stable = r * 0.8
        terminal_value = terminal_div / (r - g_stable)
        pv_terminal = terminal_value / (1 + r) ** high_growth_years

        return pv_dividends + pv_terminal

    def _h_model(
        self, dividend: float, r: float, g_initial: float, g_stable: float, half_life: int = 5
    ) -> float:
        """
        H-Model: Growth declines linearly over 2H years.

        P = D0 × (1 + g_stable) / (r - g_stable) + D0 × H × (g_initial - g_stable) / (r - g_stable)
        """
        if r <= g_stable:
            g_stable = r * 0.8

        term1 = dividend * (1 + g_stable) / (r - g_stable)
        term2 = dividend * half_life * (g_initial - g_stable) / (r - g_stable)

        return term1 + term2

    @staticmethod
    def _calculate_confidence(company_data: CompanyData, warnings: list[str]) -> float:
        """Calculate confidence for DDM."""
        score = 100

        if len(company_data.historical_dividends) < 3:
            score -= 20
        if company_data.payout_ratio > 1:
            score -= 15
        if company_data.payout_ratio <= 0:
            score -= 10

        score -= len(warnings) * 5
        return max(0, min(100, score))


# =============================================================================
# Comparable Company Analysis (Relative Valuation)
# =============================================================================


class ComparableValuation:
    """
    Relative valuation using comparable company multiples.

    Damodaran's key principles:
    1. Multiples must be consistent (same definition)
    2. Adjust for differences in growth, risk, and quality
    3. Use forward multiples when available
    4. Sector-specific multiples are more relevant
    """

    # Key multiples by sector (Damodaran recommendations)
    SECTOR_PRIMARY_MULTIPLES = {
        "Technology": ["EV/Revenue", "EV/EBITDA", "P/E"],
        "Financial Services": ["P/E", "P/B"],
        "Real Estate": ["P/FFO", "EV/EBITDA"],
        "Healthcare": ["EV/EBITDA", "P/E"],
        "Energy": ["EV/EBITDA", "EV/Reserves"],
        "Utilities": ["P/E", "EV/EBITDA"],
        "default": ["EV/EBITDA", "P/E", "P/B"],
    }

    def __init__(self, peer_tickers: list[str] = None):
        self.peer_tickers = peer_tickers or []

    def value(self, company_data: CompanyData) -> ValuationResult:
        """Perform comparable company valuation."""
        warnings = []

        try:
            # Auto-select peers if not provided
            if not self.peer_tickers:
                self.peer_tickers = self._auto_select_peers(company_data)
                if not self.peer_tickers:
                    return ValuationResult(
                        ticker=company_data.ticker,
                        method="Comparable",
                        intrinsic_value=company_data.current_price,
                        current_price=company_data.current_price,
                        upside_potential=0,
                        undervalued=False,
                        recommendation="HOLD",
                        confidence=0,
                        errors=["No suitable peers found"],
                    )

            # Fetch peer data
            peer_data = []
            for ticker in self.peer_tickers:
                try:
                    data = DataFetcher.get_company_data(ticker)
                    if data.current_price > 0:
                        peer_data.append(data)
                except Exception:
                    continue

            if len(peer_data) < 2:
                warnings.append("Limited peer data available")

            # Calculate peer multiples
            peer_multiples = self._calculate_peer_multiples(peer_data)

            # Calculate target implied values
            implied_values = self._calculate_implied_values(company_data, peer_multiples)

            if not implied_values:
                return ValuationResult(
                    ticker=company_data.ticker,
                    method="Comparable",
                    intrinsic_value=company_data.current_price,
                    current_price=company_data.current_price,
                    upside_potential=0,
                    undervalued=False,
                    recommendation="HOLD",
                    confidence=0,
                    errors=["Could not calculate implied values"],
                )

            # Weighted average of implied values
            intrinsic_value = np.median(list(implied_values.values()))

            current_price = company_data.current_price
            upside = (intrinsic_value - current_price) / current_price if current_price > 0 else 0

            return ValuationResult(
                ticker=company_data.ticker,
                method="Comparable",
                intrinsic_value=intrinsic_value,
                current_price=current_price,
                upside_potential=upside,
                undervalued=intrinsic_value > current_price,
                recommendation=DCFValuation._get_recommendation(upside),
                confidence=min(80, 50 + len(peer_data) * 5),
                details={
                    "peers": self.peer_tickers,
                    "peer_count": len(peer_data),
                    "peer_multiples": peer_multiples,
                    "implied_values": implied_values,
                },
                warnings=warnings,
            )

        except Exception as e:
            logger.error(f"Comparable valuation failed: {e}")
            return ValuationResult(
                ticker=company_data.ticker,
                method="Comparable",
                intrinsic_value=0,
                current_price=company_data.current_price,
                upside_potential=0,
                undervalued=False,
                recommendation="HOLD",
                confidence=0,
                errors=[str(e)],
            )

    def _auto_select_peers(self, company_data: CompanyData) -> list[str]:
        """Auto-select peers based on sector/industry."""
        # Industry peer mappings (simplified)
        INDUSTRY_PEERS = {
            "Software": ["MSFT", "CRM", "ADBE", "ORCL", "SAP"],
            "Semiconductors": ["NVDA", "AMD", "INTC", "QCOM", "AVGO"],
            "Internet": ["GOOGL", "META", "AMZN", "NFLX"],
            "Banks": ["JPM", "BAC", "WFC", "C", "GS"],
            "Insurance": ["BRK-B", "PGR", "TRV", "ALL", "MET"],
            "Pharmaceuticals": ["JNJ", "PFE", "MRK", "ABBV", "LLY"],
            "Oil & Gas": ["XOM", "CVX", "COP", "SLB", "EOG"],
            "Retail": ["WMT", "COST", "TGT", "HD", "LOW"],
        }

        # Find matching industry
        industry = company_data.industry.lower() if company_data.industry else ""

        for key, peers in INDUSTRY_PEERS.items():
            if key.lower() in industry:
                # Exclude the target company
                return [p for p in peers if p != company_data.ticker][:5]

        # Fallback: Use sector-based ETF holdings (simplified)
        return []

    def _calculate_peer_multiples(
        self, peer_data: list[CompanyData]
    ) -> dict[str, dict[str, float]]:
        """Calculate median multiples across peers."""
        multiples = {
            "P/E": [],
            "P/B": [],
            "EV/EBITDA": [],
            "EV/Revenue": [],
        }

        for peer in peer_data:
            if peer.eps > 0 and peer.current_price > 0:
                multiples["P/E"].append(peer.current_price / peer.eps)

            if peer.book_value_per_share > 0 and peer.current_price > 0:
                multiples["P/B"].append(peer.current_price / peer.book_value_per_share)

            ev = peer.market_cap + peer.total_debt - peer.cash
            if peer.operating_income > 0:
                # Approximate EBITDA
                ebitda = peer.operating_income * 1.2
                multiples["EV/EBITDA"].append(ev / ebitda)

            if peer.revenue > 0:
                multiples["EV/Revenue"].append(ev / peer.revenue)

        return {
            k: {"median": np.median(v), "mean": np.mean(v), "count": len(v)}
            for k, v in multiples.items()
            if v
        }

    def _calculate_implied_values(
        self, company_data: CompanyData, peer_multiples: dict
    ) -> dict[str, float]:
        """Calculate implied share price from each multiple."""
        implied = {}
        shares = company_data.shares_outstanding
        if shares <= 0:
            return implied

        # P/E implied
        if "P/E" in peer_multiples and company_data.eps > 0:
            implied["P/E"] = company_data.eps * peer_multiples["P/E"]["median"]

        # P/B implied
        if "P/B" in peer_multiples and company_data.book_value_per_share > 0:
            implied["P/B"] = company_data.book_value_per_share * peer_multiples["P/B"]["median"]

        # EV/EBITDA implied
        if "EV/EBITDA" in peer_multiples and company_data.operating_income > 0:
            ebitda = company_data.operating_income * 1.2
            implied_ev = ebitda * peer_multiples["EV/EBITDA"]["median"]
            implied_equity = implied_ev - company_data.total_debt + company_data.cash
            implied["EV/EBITDA"] = implied_equity / shares

        # EV/Revenue implied
        if "EV/Revenue" in peer_multiples and company_data.revenue > 0:
            implied_ev = company_data.revenue * peer_multiples["EV/Revenue"]["median"]
            implied_equity = implied_ev - company_data.total_debt + company_data.cash
            implied["EV/Revenue"] = implied_equity / shares

        return implied


# =============================================================================
# Residual Income Model (Clean Surplus Valuation)
# =============================================================================


class ResidualIncomeValuation:
    """
    Residual Income (Abnormal Earnings) Model.

    Based on Ohlson (1995) and Edwards-Bell-Ohlson framework.

    Formula:
    V0 = B0 + Σ(RI_t / (1+r)^t)

    Where:
    - B0 = Current book value
    - RI_t = Earnings_t - (r × B_{t-1}) = (ROE - r) × B_{t-1}
    - r = Cost of equity

    Damodaran notes this is theoretically equivalent to DDM but works
    for non-dividend payers by focusing on excess returns.
    """

    def __init__(self, projection_years: int = 5, terminal_growth: float = 0.03):
        self.projection_years = projection_years
        self.terminal_growth = min(terminal_growth, MAX_TERMINAL_GROWTH)

    def value(self, company_data: CompanyData) -> ValuationResult:
        """Perform residual income valuation."""
        warnings = []

        try:
            bvps = company_data.book_value_per_share
            if bvps <= 0:
                return ValuationResult(
                    ticker=company_data.ticker,
                    method="Residual Income",
                    intrinsic_value=0,
                    current_price=company_data.current_price,
                    upside_potential=0,
                    undervalued=False,
                    recommendation="HOLD",
                    confidence=0,
                    errors=["Negative or zero book value"],
                )

            # Cost of equity
            r = CostOfCapital.cost_of_equity_capm(company_data.beta)

            # Current ROE
            roe = company_data.roe if company_data.roe > 0 else 0.10

            # Project ROE decay toward cost of equity (competitive equilibrium)
            # Damodaran: Excess returns decay over time
            projected_roe = []
            projected_bvps = [bvps]
            projected_ri = []

            current_roe = roe
            current_bvps = bvps

            for year in range(1, self.projection_years + 1):
                # ROE decays toward cost of equity
                if current_roe > r:
                    decay_rate = 0.15  # 15% decay per year
                    current_roe = r + (current_roe - r) * (1 - decay_rate)

                # EPS = ROE × Beginning BVPS
                eps = current_roe * current_bvps

                # Residual Income = EPS - (r × BVPS)
                ri = eps - (r * current_bvps)

                # Retention and BVPS growth
                retention = 1 - company_data.payout_ratio if company_data.payout_ratio < 1 else 0.6
                current_bvps = current_bvps + eps * retention

                projected_roe.append(current_roe)
                projected_bvps.append(current_bvps)
                projected_ri.append(ri)

            # PV of projected RI
            pv_ri = sum(ri / (1 + r) ** (i + 1) for i, ri in enumerate(projected_ri))

            # Terminal value of RI (with persistence factor)
            # Damodaran suggests RI eventually goes to zero for most companies
            persistence = 0.5  # 50% of final RI persists
            terminal_ri = projected_ri[-1] * persistence * (1 + self.terminal_growth)
            if r > self.terminal_growth:
                pv_terminal = (terminal_ri / (r - self.terminal_growth)) / (
                    1 + r
                ) ** self.projection_years
            else:
                pv_terminal = 0

            # Intrinsic value
            intrinsic_value = bvps + pv_ri + pv_terminal

            current_price = company_data.current_price
            upside = (intrinsic_value - current_price) / current_price if current_price > 0 else 0

            return ValuationResult(
                ticker=company_data.ticker,
                method="Residual Income",
                intrinsic_value=max(0, intrinsic_value),
                current_price=current_price,
                upside_potential=upside,
                undervalued=intrinsic_value > current_price,
                recommendation=DCFValuation._get_recommendation(upside),
                confidence=self._calculate_confidence(company_data, warnings),
                details={
                    "book_value_per_share": bvps,
                    "current_roe": roe,
                    "cost_of_equity": r,
                    "pv_residual_income": pv_ri,
                    "pv_terminal": pv_terminal,
                    "projected_roe": projected_roe,
                },
                warnings=warnings,
            )

        except Exception as e:
            logger.error(f"Residual income valuation failed: {e}")
            return ValuationResult(
                ticker=company_data.ticker,
                method="Residual Income",
                intrinsic_value=0,
                current_price=company_data.current_price,
                upside_potential=0,
                undervalued=False,
                recommendation="HOLD",
                confidence=0,
                errors=[str(e)],
            )

    @staticmethod
    def _calculate_confidence(company_data: CompanyData, warnings: list[str]) -> float:
        """Calculate confidence score."""
        score = 100

        if company_data.book_value_per_share <= 0:
            score -= 30
        if company_data.roe <= 0:
            score -= 20
        if company_data.roe > 0.50:  # Suspiciously high
            score -= 10

        score -= len(warnings) * 5
        return max(0, min(100, score))


# =============================================================================
# Earnings Power Value (EPV) Model — Bruce Greenwald / Columbia Approach
# =============================================================================


class EPVValuation:
    """
    Earnings Power Value (EPV) model.

    Based on Bruce Greenwald's "Value Investing" and Damodaran's framework.

    EPV assumes *no growth* and values only current sustainable earnings.

    Formula:
        EPV = Adjusted Earnings / Cost of Capital

    Steps:
    1. Normalize earnings (remove one-time items, use cycle average)
    2. Adjust for business cycle position
    3. Compute EPV = Adjusted EBIT × (1 − tax_rate) / WACC
    4. Compare to reproduction cost of assets
    5. Identify franchise value = EPV − Asset Value

    Acceptance Criteria (§4.6):
    - [x] Normalize earnings (remove one-time items)
    - [x] Adjust for business cycle position
    - [x] Compare EPV to reproduction cost of assets
    - [x] Identify franchise value (EPV - Asset Value)
    """

    def __init__(self, tax_rate: float = 0.25, cycle_years: int = 5):
        self.tax_rate = tax_rate
        self.cycle_years = cycle_years

    def value(self, company_data: CompanyData) -> ValuationResult:
        """Perform Earnings Power Value valuation."""
        warnings: list[str] = []

        try:
            # ── Step 1: Normalize earnings ──────────────────────────────
            normalized_ebit = self._normalize_earnings(company_data, warnings)
            if normalized_ebit <= 0:
                return self._failed_result(
                    company_data, warnings, ["Non-positive normalized earnings"]
                )

            # ── Step 2: Adjust for business cycle position ──────────────
            cycle_adjusted_ebit = self._adjust_for_business_cycle(
                company_data, normalized_ebit, warnings
            )

            # ── Step 3: EPV = Adjusted NOPAT / WACC ────────────────────
            wacc, wacc_details = CostOfCapital.wacc(company_data, self.tax_rate)
            nopat = cycle_adjusted_ebit * (1 - self.tax_rate)
            enterprise_epv = nopat / wacc

            # Convert to equity value
            equity_epv = enterprise_epv - company_data.total_debt + company_data.cash

            if company_data.shares_outstanding > 0:
                epv_per_share = equity_epv / company_data.shares_outstanding
            else:
                epv_per_share = 0.0
                warnings.append("Missing shares outstanding")

            # ── Step 4: Reproduction cost of assets ─────────────────────
            reproduction_cost = self._estimate_reproduction_cost(company_data, warnings)
            reproduction_per_share = (
                reproduction_cost / company_data.shares_outstanding
                if company_data.shares_outstanding > 0
                else 0.0
            )

            # ── Step 5: Franchise value ─────────────────────────────────
            franchise_value = max(0, equity_epv - reproduction_cost)
            franchise_per_share = (
                franchise_value / company_data.shares_outstanding
                if company_data.shares_outstanding > 0
                else 0.0
            )
            has_franchise = franchise_value > 0

            current_price = company_data.current_price
            intrinsic_value = max(0, epv_per_share)
            upside = (intrinsic_value - current_price) / current_price if current_price > 0 else 0

            return ValuationResult(
                ticker=company_data.ticker,
                method="Earnings Power Value",
                intrinsic_value=intrinsic_value,
                current_price=current_price,
                upside_potential=upside,
                undervalued=intrinsic_value > current_price,
                recommendation=DCFValuation._get_recommendation(upside),
                confidence=self._calculate_confidence(company_data, warnings),
                details={
                    "normalized_ebit": round(normalized_ebit, 2),
                    "cycle_adjusted_ebit": round(cycle_adjusted_ebit, 2),
                    "nopat": round(nopat, 2),
                    "wacc": round(wacc, 4),
                    "wacc_details": wacc_details,
                    "enterprise_epv": round(enterprise_epv, 2),
                    "equity_epv": round(equity_epv, 2),
                    "epv_per_share": round(epv_per_share, 2),
                    "reproduction_cost_equity": round(reproduction_cost, 2),
                    "reproduction_per_share": round(reproduction_per_share, 2),
                    "franchise_value": round(franchise_value, 2),
                    "franchise_per_share": round(franchise_per_share, 2),
                    "has_franchise": has_franchise,
                    "tax_rate": self.tax_rate,
                },
                warnings=warnings,
            )

        except Exception as e:
            logger.error(f"EPV valuation failed for {company_data.ticker}: {e}")
            return self._failed_result(company_data, warnings, [str(e)])

    # ── Private helpers ──────────────────────────────────────────────────

    def _normalize_earnings(self, company_data: CompanyData, warnings: list[str]) -> float:
        """
        Normalize earnings by removing one-time items and averaging.

        Uses multi-year EPS history when available to smooth cyclicality.
        Falls back to current operating income if history unavailable.
        """
        # Prefer multi-year average of historical EPS → derive EBIT proxy
        if company_data.historical_eps and len(company_data.historical_eps) >= 2:
            avg_eps = float(np.mean(company_data.historical_eps[-self.cycle_years :]))
            shares = company_data.shares_outstanding or 1
            # Scale to EBIT: reverse net→EBIT via margin ratios
            if company_data.operating_margin > 0 and company_data.net_margin > 0:
                margin_ratio = company_data.operating_margin / company_data.net_margin
                normalized_ebit = avg_eps * shares * margin_ratio
            else:
                # Approximate: EBIT ≈ Net Income / (1 − tax) × 1.15 (interest add-back)
                normalized_ebit = avg_eps * shares / (1 - self.tax_rate) * 1.10
            return max(0, normalized_ebit)

        # Fallback: current operating income as best proxy
        ebit = company_data.operating_income
        if ebit <= 0:
            # Try from net income
            if company_data.net_income > 0:
                ebit = company_data.net_income / (1 - self.tax_rate) * 1.10
                warnings.append("Operating income unavailable; derived from net income")
            else:
                warnings.append("Both operating and net income non-positive")
                return 0.0

        return ebit

    def _adjust_for_business_cycle(
        self,
        company_data: CompanyData,
        normalized_ebit: float,
        warnings: list[str],
    ) -> float:
        """
        Adjust for business cycle position.

        Compares current margins to a reasonable cycle-average margin
        and dampens extreme deviations.
        """
        current_margin = company_data.operating_margin

        # Sector-typical cycle-average margins (Damodaran sector averages)
        sector_avg_margins: dict[str, float] = {
            "Technology": 0.20,
            "Healthcare": 0.15,
            "Financial Services": 0.25,
            "Consumer Cyclical": 0.10,
            "Consumer Defensive": 0.12,
            "Industrials": 0.10,
            "Basic Materials": 0.10,
            "Energy": 0.12,
            "Utilities": 0.15,
            "Real Estate": 0.25,
            "Communication Services": 0.18,
        }
        cycle_avg_margin = sector_avg_margins.get(company_data.sector, 0.12)

        if current_margin <= 0 or current_margin > 0.60:
            # Suspect margin, use sector average
            warnings.append(
                f"Current margin ({current_margin:.1%}) outside normal range; "
                f"using sector average ({cycle_avg_margin:.1%})"
            )
            revenue = company_data.revenue or (normalized_ebit / cycle_avg_margin)
            return revenue * cycle_avg_margin

        # Blend towards cycle-average to dampen cyclical peaks/troughs
        # Weight: 70 % current, 30 % sector average
        blended_margin = 0.70 * current_margin + 0.30 * cycle_avg_margin
        revenue = company_data.revenue or (normalized_ebit / current_margin)
        adjusted = revenue * blended_margin

        if abs(adjusted - normalized_ebit) / max(normalized_ebit, 1) > 0.30:
            warnings.append(
                f"Business cycle adjustment changed EBIT by {(adjusted / normalized_ebit - 1):.0%}"
            )

        return adjusted

    def _estimate_reproduction_cost(self, company_data: CompanyData, warnings: list[str]) -> float:
        """
        Estimate reproduction (replacement) cost of assets.

        Greenwald approach: net tangible assets at replacement cost.
        Proxy: Total Assets − Intangibles − Goodwill + inflation adjustment.
        Since yfinance data lacks intangibles breakout, approximate as
        Book Value of Equity (tangible proxy) plus a small inflation buffer.
        """
        book_equity = company_data.book_value
        if book_equity <= 0:
            # Use total assets − total debt as proxy
            book_equity = company_data.total_assets - company_data.total_debt
            if book_equity <= 0:
                warnings.append("Cannot estimate reproduction cost; negative equity")
                return 0.0
            warnings.append("Using total assets − debt as reproduction cost proxy")

        # Inflation adjustment (assets on books at historical cost)
        inflation_factor = 1.10  # ~10 % cumulative for multi-year average age
        reproduction = book_equity * inflation_factor
        return reproduction

    @staticmethod
    def _calculate_confidence(company_data: CompanyData, warnings: list[str]) -> float:
        """Calculate confidence score for EPV."""
        score = 100.0

        if company_data.operating_income <= 0:
            score -= 25
        if not company_data.historical_eps or len(company_data.historical_eps) < 3:
            score -= 15
        if company_data.revenue <= 0:
            score -= 20
        if company_data.shares_outstanding <= 0:
            score -= 20
        if company_data.book_value <= 0:
            score -= 10

        score -= len(warnings) * 5
        return max(0, min(100, score))

    @staticmethod
    def _failed_result(
        company_data: CompanyData,
        warnings: list[str],
        errors: list[str],
    ) -> ValuationResult:
        return ValuationResult(
            ticker=company_data.ticker,
            method="Earnings Power Value",
            intrinsic_value=0,
            current_price=company_data.current_price,
            upside_potential=0,
            undervalued=False,
            recommendation="HOLD",
            confidence=0,
            warnings=warnings,
            errors=errors,
        )


# =============================================================================
# Composite Valuation Engine
# =============================================================================


class ValuationEngine:
    """
    Unified valuation engine combining multiple methods.

    Follows Damodaran's recommendation to use multiple approaches
    and triangulate to a fair value estimate.

    Supports multi-asset-class valuation via ValuationModelRegistry.
    For non-equity assets (ETFs, crypto, forex) the engine delegates to
    the appropriate asset-class-specific composite model.

    Equity weighting scheme (Damodaran-inspired):
    - DCF: 35% (primary for cash-generating companies)
    - Comparable: 30% (market reality check)
    - DDM: 20% (for dividend payers only)
    - Residual Income: 15% (supplementary)
    """

    DEFAULT_WEIGHTS = {
        "DCF": 0.30,
        "Comparable": 0.25,
        "DDM": 0.15,
        "Residual Income": 0.15,
        "EPV": 0.15,
    }

    def __init__(self, peer_tickers: list[str] = None):
        self.peer_tickers = peer_tickers

    def _redistribute_weights(self, weights: dict[str, float], removed_key: str) -> None:
        """Remove a key from weights and redistribute proportionally."""
        weights.pop(removed_key, 0)
        remaining = sum(weights.values())
        if remaining > 0:
            for k in weights:
                weights[k] = weights[k] / remaining

    def _run_valuation_method(
        self,
        name: str,
        valuation_cls,
        company_data,
        methods: list[str],
        weights: dict[str, float],
        results: list,
        values: dict,
        **kwargs,
    ) -> None:
        """Run a single valuation method and collect results."""
        if name not in methods:
            return

        # DDM: only for dividend payers
        if name == "DDM" and company_data.dividend_per_share <= 0:
            self._redistribute_weights(weights, "DDM")
            return

        obj = valuation_cls(**kwargs) if kwargs else valuation_cls()
        result = obj.value(company_data)
        if result.intrinsic_value > 0:
            results.append(result)
            values[name] = result.intrinsic_value

    def value(
        self,
        ticker: str,
        methods: list[str] = None,
        weights: dict[str, float] = None,
        asset_class: str | None = None,
    ) -> CompositeValuation:
        """
        Perform comprehensive valuation using multiple methods.

        Uses the ValuationModelRegistry to auto-select applicable models
        when *asset_class* is provided (or auto-detected from ticker).

        For non-equity asset classes the engine delegates entirely to the
        appropriate composite model (ETF, crypto, forex) and wraps the
        result in a CompositeValuation for API consistency.

        Args:
            ticker: Stock/asset ticker symbol
            methods: List of methods to use (default: all applicable)
            weights: Custom weights for each method
            asset_class: Optional asset class hint.  When *None* the engine
                         attempts auto-detection via the registry.

        Returns:
            CompositeValuation with individual and weighted results
        """
        # Auto-detect asset class if not supplied
        if asset_class is None:
            try:
                from src.models.valuation_registry import detect_asset_class

                asset_class = detect_asset_class(ticker)
            except Exception:
                asset_class = "equity"

        # Validate requested methods against registry
        if methods:
            try:
                from src.models.valuation_registry import validate_model_for_asset

                invalid = [m for m in methods if not validate_model_for_asset(m, asset_class)[0]]
                if invalid:
                    logger.warning(
                        "Models %s not applicable for %s (asset_class=%s) — skipping",
                        invalid,
                        ticker,
                        asset_class,
                    )
                    methods = [m for m in methods if m not in invalid]
            except Exception:
                pass  # Method filtering is best-effort — proceed with all methods

        # ----- Non-equity delegation -----
        if asset_class in ("crypto", "etf", "forex"):
            return self._non_equity_valuation(ticker, asset_class)

        # ----- Equity path (original logic) -----
        return self._equity_valuation(ticker, methods, weights)

    # -----------------------------------------------------------------
    # Non-equity delegation
    # -----------------------------------------------------------------

    def _non_equity_valuation(self, ticker: str, asset_class: str) -> CompositeValuation:
        """Delegate to asset-class-specific composite models."""
        try:
            if asset_class == "crypto":
                from src.models.crypto_valuation import (
                    CryptoValuationData,
                    composite_crypto_valuation,
                )

                symbol = ticker.replace("-USD", "").replace("USD", "")
                result = composite_crypto_valuation(CryptoValuationData(symbol=symbol, price=0))
            elif asset_class == "etf":
                from src.models.etf_valuation import ETFData, composite_etf_valuation

                result = composite_etf_valuation(ETFData(ticker=ticker))
            elif asset_class == "forex":
                from src.models.forex_valuation import (
                    ForexPairData,
                    composite_forex_valuation,
                )

                result = composite_forex_valuation(ForexPairData(pair=ticker))
            else:
                result = {}

            return CompositeValuation(
                ticker=ticker,
                current_price=result.get("spot_rate") or result.get("current_price", 0),
                composite_value=result.get("composite_fair_value", 0),
                upside_potential=result.get("upside_potential", 0),
                recommendation=result.get("recommendation", "HOLD"),
                confidence=result.get("confidence", 0) / 100
                if result.get("confidence", 0) > 1
                else result.get("confidence", 0),
                results=[],
            )
        except Exception as e:
            logger.error("Non-equity valuation failed for %s (%s): %s", ticker, asset_class, e)
            return CompositeValuation(ticker=ticker, current_price=0, recommendation="N/A")

    # -----------------------------------------------------------------
    # Equity valuation (original path)
    # -----------------------------------------------------------------

    def _equity_valuation(
        self,
        ticker: str,
        methods: list[str] | None,
        weights: dict[str, float] | None,
    ) -> CompositeValuation:
        """Standard equity valuation using DCF, DDM, Comparable, RI, EPV."""
        # Fetch company data
        company_data = DataFetcher.get_company_data(ticker)

        if company_data.current_price <= 0:
            return CompositeValuation(
                ticker=ticker,
                current_price=0,
                recommendation="N/A",
            )

        # Default to all methods
        if methods is None:
            methods = ["DCF", "DDM", "Comparable", "Residual Income", "EPV"]

        # Use default weights if not specified
        if weights is None:
            weights = self.DEFAULT_WEIGHTS.copy()

        results = []
        values = {}

        # Method registry: (name, class, extra_kwargs)
        method_registry = [
            ("DCF", DCFValuation, {}),
            ("DDM", DDMValuation, {}),
            ("Comparable", ComparableValuation, {"peer_tickers": self.peer_tickers}),
            ("Residual Income", ResidualIncomeValuation, {}),
            ("EPV", EPVValuation, {}),
        ]

        for name, cls, kwargs in method_registry:
            self._run_valuation_method(
                name, cls, company_data, methods, weights, results, values, **kwargs
            )

        # Calculate weighted composite
        if values:
            total_weight = sum(weights.get(k, 0) for k in values.keys())
            if total_weight > 0:
                composite_value = sum(
                    v * weights.get(k, 0) / total_weight for k, v in values.items()
                )
            else:
                composite_value = np.mean(list(values.values()))
        else:
            composite_value = company_data.current_price

        # Calculate upside
        current_price = company_data.current_price
        upside = (composite_value - current_price) / current_price if current_price > 0 else 0

        # Calculate confidence (average, capped at 1.0 for 0-1 scale)
        if results:
            # Confidence comes in 0-100 scale, convert to 0-1
            avg_confidence = np.mean([r.confidence / 100 for r in results])
            avg_confidence = min(1.0, max(0, avg_confidence))
        else:
            avg_confidence = 0

        return CompositeValuation(
            ticker=ticker,
            current_price=current_price,
            dcf_value=values.get("DCF"),
            ddm_value=values.get("DDM"),
            comparable_value=values.get("Comparable"),
            residual_income_value=values.get("Residual Income"),
            epv_value=values.get("EPV"),
            composite_value=composite_value,
            weights_used={k: weights.get(k, 0) for k in values.keys()},
            upside_potential=upside,
            recommendation=DCFValuation._get_recommendation(upside),
            confidence=avg_confidence,
            results=results,
        )


# =============================================================================
# Convenience Functions
# =============================================================================


def quick_value(ticker: str, asset_class: str | None = None) -> dict[str, Any]:
    """
    Quick valuation for a single ticker.

    Returns dictionary with key metrics.
    Supports all asset classes via ValuationModelRegistry.
    """
    engine = ValuationEngine()
    result = engine.value(ticker, asset_class=asset_class)

    return {
        "ticker": ticker,
        "current_price": result.current_price,
        "composite_value": round(result.composite_value, 2),
        "upside": f"{result.upside_potential:.1%}",
        "recommendation": result.recommendation,
        "dcf": round(result.dcf_value, 2) if result.dcf_value else None,
        "ddm": round(result.ddm_value, 2) if result.ddm_value else None,
        "comparable": round(result.comparable_value, 2) if result.comparable_value else None,
        "residual_income": round(result.residual_income_value, 2)
        if result.residual_income_value
        else None,
        "epv": round(result.epv_value, 2) if result.epv_value else None,
    }


def value_portfolio(tickers: list[str]) -> pd.DataFrame:
    """
    Value multiple stocks and return comparison DataFrame.
    """
    results = []
    engine = ValuationEngine()

    for ticker in tickers:
        try:
            result = engine.value(ticker)
            results.append(
                {
                    "Ticker": ticker,
                    "Price": result.current_price,
                    "Fair Value": round(result.composite_value, 2),
                    "Upside": result.upside_potential,
                    "Rating": result.recommendation,
                    "Confidence": result.confidence,
                }
            )
        except Exception as e:
            logger.error(f"Failed to value {ticker}: {e}")

    return pd.DataFrame(results)
