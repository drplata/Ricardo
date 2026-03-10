"""
Fundamental Analyst Agent

Performs deep fundamental analysis using multiple valuation models.
Features self-correcting code execution for reliable mathematical operations.
Now enhanced with FMP data for institutional-grade valuations.

NEW: Supports DB caching - only updates when new financial statements are released.
Use `analyze_with_cache()` for cached analysis.
"""

import logging
from dataclasses import dataclass, field
from typing import Any

import numpy as np
import pandas as pd
import yfinance as yf

from src.config.constants import DEFAULT_WACC

logger = logging.getLogger(__name__)

# Cache availability flag - set False if cache module not available
_CACHE_AVAILABLE = True
try:
    from src.services.fundamental_cache import (
        FundamentalCacheService,  # noqa: F401
        get_fundamental_cache_service,
    )
except ImportError:
    _CACHE_AVAILABLE = False
    logger.info("Fundamental cache module not available - using direct analysis only")


@dataclass
class FundamentalAnalysis:
    """Result of fundamental analysis."""

    ticker: str
    current_price: float
    intrinsic_value: float
    asset_class: str = "equity"
    dcf_value: float | None = None
    fmp_dcf_value: float | None = None  # FMP institutional DCF
    ddm_value: float | None = None
    comparable_value: float | None = None
    residual_income_value: float | None = None
    ratios: dict[str, float] = field(default_factory=dict)
    confidence: float = 0.0
    undervalued: bool = False
    upside_potential: float = 0.0
    verdict: str = "HOLD"
    errors: list[str] = field(default_factory=list)
    # FMP-enhanced fields
    company_rating: str | None = None  # A++, A+, A, B+, etc.
    rating_recommendation: str | None = None  # Strong Buy, Buy, Hold, Sell
    analyst_target: float | None = None
    analyst_count: int | None = None
    # Multi-asset valuation result (for non-equity asset classes)
    valuation_details: dict[str, Any] | None = None
    # WACC breakdown (populated when per-company WACC is computed)
    wacc_used: float | None = None
    wacc_components: dict[str, float] | None = None

    def to_dict(self) -> dict[str, Any]:
        """Convert to dictionary for JSON serialization."""
        d = {
            "ticker": self.ticker,
            "current_price": self.current_price,
            "intrinsic_value": self.intrinsic_value,
            "asset_class": self.asset_class,
            "dcf_value": self.dcf_value,
            "fmp_dcf_value": self.fmp_dcf_value,
            "ddm_value": self.ddm_value,
            "comparable_value": self.comparable_value,
            "residual_income_value": self.residual_income_value,
            "ratios": self.ratios,
            "confidence": self.confidence,
            "undervalued": self.undervalued,
            "upside_potential": self.upside_potential,
            "verdict": self.verdict,
            "errors": self.errors,
            "company_rating": self.company_rating,
            "rating_recommendation": self.rating_recommendation,
            "analyst_target": self.analyst_target,
            "analyst_count": self.analyst_count,
        }
        if self.valuation_details:
            d["valuation_details"] = self.valuation_details
        if self.wacc_used is not None:
            d["wacc_used"] = self.wacc_used
        if self.wacc_components:
            d["wacc_components"] = self.wacc_components
        return d


class FundamentalAnalyst:
    """
    Deep fundamental analysis using institutional-grade models.

    Features:
        - Multiple valuation models with weighted average
        - Self-correcting code execution
        - Comprehensive ratio analysis
        - Confidence scoring
    """

    # Valuation model weights for composite value
    # FMP DCF gets high weight because it uses institutional-grade analysis
    MODEL_WEIGHTS = {
        "dcf": 0.25,
        "fmp_dcf": 0.30,  # FMP institutional DCF - higher weight
        "ddm": 0.15,
        "comparable": 0.20,
        "residual_income": 0.10,
    }

    # Default parameters (DEFAULT_WACC imported from constants.py)
    DEFAULT_TERMINAL_GROWTH = 0.025
    DEFAULT_PROJECTION_YEARS = 5

    def __init__(
        self,
        models: list[str] | None = None,
        wacc: float = DEFAULT_WACC,
        terminal_growth: float = DEFAULT_TERMINAL_GROWTH,
    ):
        """
        Initialize Fundamental Analyst.

        Args:
            models: List of valuation models to use
            wacc: Weighted Average Cost of Capital
            terminal_growth: Terminal growth rate for DCF
        """
        self.models = models or ["dcf", "ddm", "comparable", "residual_income"]
        self.wacc = wacc
        self.terminal_growth = terminal_growth
        self.max_retries = 3
        self._use_cache = _CACHE_AVAILABLE

    def analyze_with_cache(
        self,
        ticker: str,
        force_refresh: bool = False,
        years_historical: int = 5,
        asset_class: str | None = None,
    ) -> FundamentalAnalysis:
        """
        Perform fundamental analysis with DB caching.

        Only runs full analysis when:
        - No cached data exists
        - New financial statements have been released
        - force_refresh=True
        - Cache is older than 90 days

        This significantly reduces API calls and improves performance.

        Args:
            ticker: Stock ticker symbol
            force_refresh: Force fresh analysis even if cached
            years_historical: Years of historical data to use
            asset_class: Explicit asset class hint (auto-detected if None)

        Returns:
            FundamentalAnalysis with all metrics and verdict
        """
        ticker = ticker.upper()

        if not self._use_cache or force_refresh:
            # No caching - run direct analysis
            return self.analyze(ticker, years_historical, asset_class=asset_class)

        try:
            cache_service = get_fundamental_cache_service()

            # Check if we have valid cached data
            cached = cache_service.get_cached_analysis(ticker)

            if cached:
                # Check for new financial statements
                needs_update, fiscal_info = cache_service.check_for_new_statements(ticker)

                if not needs_update:
                    # Return cached data
                    logger.info(f"Using cached fundamental analysis for {ticker}")
                    return self._cache_to_analysis(cached)

                logger.info(f"New statements available for {ticker}, refreshing analysis")

            # Run fresh analysis
            analysis = self.analyze(ticker, years_historical, asset_class=asset_class)

            # Get fiscal info for caching
            fiscal_info = cache_service.get_latest_fiscal_info(ticker)

            # Cache the results
            cache_service.save_analysis_to_cache(
                ticker=ticker, analysis_data=analysis.to_dict(), fiscal_info=fiscal_info
            )

            return analysis

        except Exception as e:
            logger.warning(f"Cache error for {ticker}, falling back to direct analysis: {e}")
            return self.analyze(ticker, years_historical, asset_class=asset_class)

    def _cache_to_analysis(self, cached) -> FundamentalAnalysis:
        """Convert cached data back to FundamentalAnalysis object."""
        # If we have the full JSON data, use it
        if cached.analysis_data_json:
            data = cached.analysis_data_json
            return FundamentalAnalysis(
                ticker=data.get("ticker", cached.ticker),
                current_price=cached.current_price or data.get("current_price", 0),
                intrinsic_value=cached.intrinsic_value or data.get("intrinsic_value", 0),
                dcf_value=data.get("dcf_value"),
                fmp_dcf_value=cached.fmp_dcf_value or data.get("fmp_dcf_value"),
                ddm_value=data.get("ddm_value"),
                comparable_value=data.get("comparable_value"),
                residual_income_value=data.get("residual_income_value"),
                ratios=cached.ratios_json or data.get("ratios", {}),
                confidence=cached.confidence or data.get("confidence", 0),
                undervalued=cached.undervalued
                if cached.undervalued is not None
                else data.get("undervalued", False),
                upside_potential=cached.upside_potential or data.get("upside_potential", 0),
                verdict=cached.verdict or data.get("verdict", "HOLD"),
                errors=cached.errors_json or data.get("errors", []),
                company_rating=cached.company_rating or data.get("company_rating"),
                rating_recommendation=cached.rating_recommendation
                or data.get("rating_recommendation"),
                analyst_target=cached.analyst_target or data.get("analyst_target"),
                analyst_count=cached.analyst_count or data.get("analyst_count"),
            )

        # Fallback to individual fields
        return FundamentalAnalysis(
            ticker=cached.ticker,
            current_price=cached.current_price or 0,
            intrinsic_value=cached.intrinsic_value or 0,
            dcf_value=cached.dcf_value,
            fmp_dcf_value=cached.fmp_dcf_value,
            ddm_value=cached.ddm_value,
            comparable_value=cached.comparable_value,
            residual_income_value=cached.residual_income_value,
            ratios=cached.ratios_json or {},
            confidence=cached.confidence or 0,
            undervalued=cached.undervalued or False,
            upside_potential=cached.upside_potential or 0,
            verdict=cached.verdict or "HOLD",
            errors=cached.errors_json or [],
            company_rating=cached.company_rating,
            rating_recommendation=cached.rating_recommendation,
            analyst_target=cached.analyst_target,
            analyst_count=cached.analyst_count,
        )

    def analyze(
        self, ticker: str, years_historical: int = 5, asset_class: str | None = None
    ) -> FundamentalAnalysis:
        """
        Perform comprehensive fundamental analysis.

        Uses FMP API as primary source, falls back to yfinance if FMP fails.
        For non-equity asset classes (crypto, forex, fixed_income, commodity, etf),
        delegates to the ValuationModelRegistry for specialised models.

        Args:
            ticker: Stock ticker symbol
            years_historical: Years of historical data to use
            asset_class: Explicit asset class hint (auto-detected if None)

        Returns:
            FundamentalAnalysis with all metrics and verdict
        """
        from src.models.valuation_registry import (
            AssetClassCategory,
            detect_asset_class,
        )

        # Resolve asset class
        if asset_class:
            from src.models.valuation_registry import _resolve_category

            cat = _resolve_category(asset_class)
        else:
            cat = detect_asset_class(ticker)

        # Non-equity assets → delegate to registry
        if cat not in (AssetClassCategory.EQUITY, AssetClassCategory.OPTIONS):
            return self._analyze_non_equity(ticker, cat)

        # Equity path — existing rich pipeline
        # Try FMP first (preferred - no rate limits)
        result = self._analyze_with_fmp(ticker)
        if result and result.verdict != "ERROR":
            return result

        # Fall back to yfinance
        logger.info(f"FMP failed for {ticker}, falling back to yfinance")
        return self._analyze_with_yfinance(ticker, years_historical)

    def _analyze_non_equity(self, ticker: str, cat) -> FundamentalAnalysis:
        """Analyse a non-equity asset by delegating to the ValuationModelRegistry.

        Converts the specialised valuation result into a FundamentalAnalysis
        so callers get a consistent interface.
        """
        from src.models.valuation_registry import run_valuation

        try:
            result = run_valuation(ticker=ticker, asset_class=cat)
        except Exception as e:
            logger.warning("Non-equity valuation failed for %s: %s", ticker, e)
            return FundamentalAnalysis(
                ticker=ticker,
                current_price=0.0,
                intrinsic_value=0.0,
                asset_class=cat.value,
                confidence=0.0,
                verdict="ERROR",
                errors=[str(e)],
            )

        # Map common result keys to FundamentalAnalysis fields
        current_price = float(result.get("current_price") or result.get("spot_price", 0) or 0)
        intrinsic = float(
            result.get("composite_value")
            or result.get("fair_value")
            or result.get("theoretical_futures_price")
            or current_price
        )
        upside = (intrinsic - current_price) / current_price if current_price > 0 else 0.0
        recommendation = result.get("recommendation", "hold")
        verdict_map = {
            "strong_buy": "STRONG_BUY",
            "buy": "BUY",
            "hold": "HOLD",
            "sell": "SELL",
            "strong_sell": "STRONG_SELL",
        }
        verdict = verdict_map.get(recommendation.lower(), recommendation.upper())
        confidence = float(result.get("confidence", 0.5)) * 100  # 0-1 → 0-100

        return FundamentalAnalysis(
            ticker=ticker,
            current_price=current_price,
            intrinsic_value=intrinsic,
            asset_class=cat.value,
            confidence=confidence,
            undervalued=intrinsic > current_price if current_price > 0 else False,
            upside_potential=upside,
            verdict=verdict,
            errors=result.get("errors", []),
            valuation_details=result,
        )

    def _fetch_fmp_data(self, ticker: str) -> dict:
        """Fetch all FMP data needed for fundamental analysis.

        Returns dict with quote, profile, statements, dcf, rating, and price_target data.
        Raises ValueError if FMP is unavailable or quote data is missing.
        """
        from src.services.fmp_client import get_fmp_client

        fmp = get_fmp_client()

        if not fmp.is_available:
            raise ValueError("FMP API not available")

        quote = fmp.get_quote(ticker)
        profile = fmp.get_profile(ticker)

        if not quote:
            raise ValueError(f"No quote data available for {ticker}")

        current_price = quote.get("price", 0)
        if current_price == 0:
            raise ValueError(f"Invalid price for {ticker}")

        return {
            "quote": quote,
            "profile": profile,
            "current_price": current_price,
            "income_stmt": fmp.get_income_statement(ticker, limit=4),
            "balance_sheet": fmp.get_balance_sheet(ticker, limit=4),
            "cash_flow": fmp.get_cash_flow(ticker, limit=4),
            "dcf_data": fmp.get_dcf(ticker),
            "rating_data": fmp.get_rating(ticker),
            "price_target": fmp.get_price_target_summary(ticker),
        }

    def _run_valuation_models(self, ticker: str, fmp_data: dict) -> tuple[dict, list[str]]:
        """Run all valuation models and return (model_results, errors)."""
        model_results = {}
        errors = []

        # Define valuation model callables: (name, callable, label)
        model_specs = [
            (
                "dcf",
                lambda: self._calculate_dcf_from_fmp(
                    fmp_data["cash_flow"],
                    fmp_data["profile"],
                    fmp_data["current_price"],
                    fmp_data["balance_sheet"],
                ),
                "DCF",
            ),
            (
                "ddm",
                lambda: self._calculate_ddm_from_fmp(
                    fmp_data["profile"],
                    fmp_data["income_stmt"],
                ),
                "DDM",
            ),
            (
                "comparable",
                lambda: self._calculate_comparable_from_fmp(
                    fmp_data["profile"],
                    fmp_data["income_stmt"],
                    fmp_data.get("analyst_target"),
                ),
                "Comparable",
            ),
            (
                "residual_income",
                lambda: self._calculate_residual_income_from_fmp(
                    fmp_data["profile"],
                    fmp_data["balance_sheet"],
                    fmp_data["income_stmt"],
                    fmp_data["current_price"],
                ),
                "Residual Income",
            ),
        ]

        for key, calc_fn, label in model_specs:
            try:
                value = calc_fn()
                if value and value > 0:
                    model_results[key] = value
            except Exception as e:
                errors.append(f"{label} calculation error: {str(e)}")
                logger.debug(f"{label} calculation failed for {ticker}: {e}")

        return model_results, errors

    def _build_analysis_result(
        self,
        ticker: str,
        current_price: float,
        model_results: dict,
        ratios: dict,
        errors: list[str],
        fmp_dcf_value: float | None,
        company_rating: str | None,
        rating_recommendation: str | None,
        analyst_target: float | None,
        analyst_count: int | None,
    ) -> FundamentalAnalysis:
        """Build the final FundamentalAnalysis from computed results."""
        import math

        intrinsic_value, confidence = self._calculate_composite_value(model_results, current_price)

        # Boost confidence if FMP rating supports the verdict
        if company_rating:
            if company_rating.startswith("A") and intrinsic_value > current_price:
                confidence = min(confidence + 10, 100)
            elif company_rating.startswith(("C", "D", "F")) and intrinsic_value < current_price:
                confidence = min(confidence + 5, 100)

        upside = (intrinsic_value - current_price) / current_price if current_price > 0 else 0
        undervalued = intrinsic_value > current_price
        verdict = self._determine_verdict(upside, confidence)

        # Filter out None and NaN from ratios
        clean_ratios = {
            k: v
            for k, v in ratios.items()
            if v is not None and not (isinstance(v, float) and math.isnan(v))
        }

        return FundamentalAnalysis(
            ticker=ticker,
            current_price=current_price,
            intrinsic_value=intrinsic_value,
            dcf_value=model_results.get("dcf"),
            fmp_dcf_value=fmp_dcf_value,
            ddm_value=model_results.get("ddm"),
            comparable_value=model_results.get("comparable"),
            residual_income_value=model_results.get("residual_income"),
            ratios=clean_ratios,
            confidence=confidence,
            undervalued=undervalued,
            upside_potential=upside,
            verdict=verdict,
            errors=errors,
            company_rating=company_rating,
            rating_recommendation=rating_recommendation,
            analyst_target=analyst_target,
            analyst_count=analyst_count,
        )

    def _compute_company_wacc(
        self, profile: dict, quote: dict, fmp_data: dict
    ) -> dict[str, float] | None:
        """Compute per-company WACC from FMP data using CostOfCapital.

        Extracts beta, market cap, debt, and interest coverage from FMP
        profile/statements, then delegates to the Damodaran-based
        CostOfCapital class for CAPM + synthetic debt rating.

        Returns the WACC component breakdown dict, or None on failure.
        """
        try:
            from src.models.valuation import CompanyData, CostOfCapital

            beta = profile.get("beta") or quote.get("beta") or 1.0
            market_cap = profile.get("mktCap") or profile.get("marketCap", 0)
            total_debt = 0
            interest_coverage = 10.0  # default (healthy)

            # Extract from balance sheet & income statement
            bs = fmp_data.get("balance_sheet")
            inc = fmp_data.get("income_stmt")
            if bs and len(bs) > 0:
                total_debt = bs[0].get("totalDebt", 0) or 0
            if inc and len(inc) > 0:
                operating_income = inc[0].get("operatingIncome", 0) or 0
                interest_expense = inc[0].get("interestExpense", 0) or 0
                if interest_expense and interest_expense > 0:
                    interest_coverage = operating_income / interest_expense

            company = CompanyData(
                ticker=fmp_data.get("quote", {}).get("symbol", ""),
                beta=beta,
                market_cap=market_cap,
                current_price=fmp_data["current_price"],
                shares_outstanding=(
                    market_cap / fmp_data["current_price"]
                    if fmp_data["current_price"] > 0 and market_cap
                    else 0
                ),
                total_debt=total_debt,
                interest_coverage=interest_coverage,
            )

            wacc_value, details = CostOfCapital.wacc(company)
            return details

        except Exception as e:
            logger.debug(f"Per-company WACC computation failed: {e}")
            return None

    def _analyze_with_fmp(self, ticker: str) -> FundamentalAnalysis:
        """
        Perform comprehensive fundamental analysis using FMP API.

        Calculates:
        - DCF valuation (our own model using cash flow data)
        - DDM valuation (Gordon Growth Model for dividend stocks)
        - Comparable valuation (using analyst targets and sector P/E)
        - Residual Income valuation
        - Comprehensive financial ratios

        Args:
            ticker: Stock ticker symbol

        Returns:
            FundamentalAnalysis with all metrics and verdict
        """
        current_price = 0.0

        try:
            fmp_data = self._fetch_fmp_data(ticker)
            current_price = fmp_data["current_price"]
            profile = fmp_data["profile"]
            quote = fmp_data["quote"]

            # Check if this is an ETF
            is_etf = profile and profile.get("isEtf", False)
            if ticker.upper() in ["SPY", "QQQ", "DIA", "IWM", "VTI", "VOO", "VIX"]:
                is_etf = True

            if is_etf:
                return FundamentalAnalysis(
                    ticker=ticker,
                    current_price=current_price,
                    intrinsic_value=current_price,
                    ratios={},
                    confidence=50.0,
                    undervalued=False,
                    upside_potential=0.0,
                    verdict="ETF_INDEX",
                    errors=["ETF/Index funds don't have traditional fundamental valuation."],
                )

            # Extract FMP valuations metadata
            fmp_dcf_value = None
            dcf_data = fmp_data["dcf_data"]
            if dcf_data:
                fmp_dcf_value = dcf_data.get("dcf")
                # Will be added to model_results in _run_valuation_models if positive

            company_rating = None
            rating_recommendation = None
            rating_data = fmp_data["rating_data"]
            if rating_data:
                company_rating = rating_data.get("rating")
                rating_recommendation = rating_data.get("ratingRecommendation")

            analyst_target = None
            analyst_count = None
            price_target = fmp_data["price_target"]
            if price_target:
                analyst_target = price_target.get("targetConsensus")
                analyst_count = price_target.get("numberOfAnalysts")

            # Store analyst_target in fmp_data for comparable model
            fmp_data["analyst_target"] = analyst_target

            # Compute per-company WACC using CostOfCapital (CAPM + synthetic debt rating)
            wacc_components = None
            if self.wacc == DEFAULT_WACC:
                wacc_components = self._compute_company_wacc(profile, quote, fmp_data)
                if wacc_components:
                    self.wacc = wacc_components["computed_wacc"]
                    logger.info(
                        f"{ticker} per-company WACC: {self.wacc:.2%} "
                        f"(Ke={wacc_components.get('cost_of_equity', 0):.2%}, "
                        f"Kd={wacc_components.get('after_tax_cost_of_debt', 0):.2%})"
                    )

            # Run all valuation models
            model_results, errors = self._run_valuation_models(ticker, fmp_data)

            # Add FMP's own DCF if available
            if fmp_dcf_value and fmp_dcf_value > 0:
                model_results["fmp_dcf"] = fmp_dcf_value

            # Calculate comprehensive ratios
            ratios = self._calculate_ratios_from_fmp(
                profile,
                quote,
                fmp_data["income_stmt"],
                fmp_data["balance_sheet"],
                fmp_data["cash_flow"],
            )

            result = self._build_analysis_result(
                ticker=ticker,
                current_price=current_price,
                model_results=model_results,
                ratios=ratios,
                errors=errors,
                fmp_dcf_value=fmp_dcf_value,
                company_rating=company_rating,
                rating_recommendation=rating_recommendation,
                analyst_target=analyst_target,
                analyst_count=analyst_count,
            )

            # Attach per-company WACC data to the result
            result.wacc_used = self.wacc
            result.wacc_components = wacc_components

            return result

        except Exception as e:
            logger.warning(f"FMP fundamental analysis failed for {ticker}: {e}")
            return FundamentalAnalysis(
                ticker=ticker,
                current_price=current_price,
                intrinsic_value=0.0,
                confidence=0.0,
                verdict="ERROR",
                errors=[str(e)],
            )

    def _calculate_dcf_from_fmp(
        self, cash_flow: list, profile: dict, current_price: float, balance_sheet: list = None
    ) -> float | None:
        """
        Calculate DCF intrinsic value using FMP cash flow data.

        DCF = Sum(PV of projected FCF) + PV of Terminal Value

        For companies with negative FCF (like banks), uses average of positive FCF years.
        """
        if not cash_flow or len(cash_flow) < 2:
            return None

        # Get Free Cash Flow history
        fcf_values = []
        for cf in cash_flow:
            fcf = cf.get("freeCashFlow")
            if fcf is not None:
                fcf_values.append(fcf)

        if len(fcf_values) < 2:
            return None

        # For banks/financial institutions with volatile FCF, use average of positive years
        positive_fcfs = [f for f in fcf_values if f > 0]

        if fcf_values[0] <= 0:
            # Latest FCF is negative - use average of positive years if available
            if positive_fcfs:
                base_fcf = sum(positive_fcfs) / len(positive_fcfs)
                fcf_cagr = 0.03  # Conservative 3% growth for recovery
            else:
                # All negative - cannot do DCF
                return None
        else:
            base_fcf = float(fcf_values[0])
            # Calculate FCF growth rate
            if fcf_values[-1] > 0:
                years = len(fcf_values) - 1
                fcf_cagr = (
                    (fcf_values[0] / fcf_values[-1]) ** (1 / years) - 1 if years > 0 else 0.05
                )
            else:
                fcf_cagr = 0.05  # Default 5% growth

        # Cap growth rate between -10% and 25%
        fcf_cagr = min(max(fcf_cagr, -0.10), 0.25)

        # Project FCF for next 5 years
        last_fcf = base_fcf
        projected_fcf = []
        for year in range(1, self.DEFAULT_PROJECTION_YEARS + 1):
            projected_fcf.append(last_fcf * (1 + fcf_cagr) ** year)

        # Calculate present value of projected FCF
        pv_fcf = sum(fcf / (1 + self.wacc) ** (i + 1) for i, fcf in enumerate(projected_fcf))

        # Calculate terminal value (Gordon Growth)
        terminal_fcf = projected_fcf[-1] * (1 + self.terminal_growth)
        if self.wacc > self.terminal_growth:
            terminal_value = terminal_fcf / (self.wacc - self.terminal_growth)
        else:
            terminal_value = projected_fcf[-1] * 10  # Fallback multiple

        pv_terminal = terminal_value / (1 + self.wacc) ** self.DEFAULT_PROJECTION_YEARS

        # Enterprise value
        enterprise_value = pv_fcf + pv_terminal

        # Get shares outstanding from profile (FMP uses 'marketCap' not 'mktCap')
        market_cap = profile.get("marketCap") or profile.get("mktCap", 0)
        shares = market_cap / current_price if current_price > 0 and market_cap else 0
        if shares <= 0:
            return None

        # Adjust for net debt from balance sheet
        net_debt = 0
        if balance_sheet and len(balance_sheet) > 0:
            bs = balance_sheet[0]
            total_debt = bs.get("totalDebt", 0) or 0
            cash = bs.get("cashAndCashEquivalents", 0) or 0
            net_debt = total_debt - cash

        equity_value = enterprise_value - net_debt
        intrinsic_per_share = equity_value / shares

        return max(intrinsic_per_share, 0)

    def _calculate_ddm_from_fmp(self, profile: dict, income_stmt: list) -> float | None:
        """
        Calculate DDM (Dividend Discount Model) using Gordon Growth Model.

        P = D1 / (r - g)
        Where:
        - D1 = Expected dividend next year
        - r = Required rate of return (cost of equity)
        - g = Dividend growth rate
        """
        # Get current dividend (FMP uses 'lastDividend' not 'lastDiv')
        dividend = profile.get("lastDividend") or profile.get("lastDiv", 0)
        if not dividend or dividend <= 0:
            return None  # Non-dividend paying stock

        # Get ROE and payout ratio for growth estimation
        if income_stmt and len(income_stmt) > 0:
            _net_income = income_stmt[0].get("netIncome", 0)
            eps = income_stmt[0].get("eps", 0)

            # Calculate retention ratio
            if eps and eps > 0 and dividend:
                payout_ratio = dividend / eps if eps > 0 else 0.5
                retention_ratio = 1 - min(payout_ratio, 1)
            else:
                retention_ratio = 0.5
        else:
            retention_ratio = 0.5

        # Estimate ROE - FMP profile doesn't include it, so use default or calculate later
        roe = 0.12  # Default 12% for established companies

        # Sustainable growth rate = ROE * retention ratio
        growth_rate = roe * retention_ratio

        # Cap growth rate below cost of equity
        cost_of_equity = self.wacc + 0.02  # Equity premium
        growth_rate = min(growth_rate, cost_of_equity - 0.01)
        growth_rate = max(growth_rate, 0.02)  # At least 2% growth

        # D1 = current dividend * (1 + g)
        d1 = dividend * (1 + growth_rate)

        if cost_of_equity <= growth_rate:
            return None

        intrinsic_value = d1 / (cost_of_equity - growth_rate)

        return max(intrinsic_value, 0)

    def _calculate_comparable_from_fmp(
        self, profile: dict, income_stmt: list, analyst_target: float | None
    ) -> float | None:
        """
        Calculate comparable valuation using P/E multiples and analyst targets.
        """
        valuations = []

        # Method 1: Analyst consensus target
        if analyst_target and analyst_target > 0:
            valuations.append(analyst_target)

        # Method 2: Sector P/E comparison
        if income_stmt and len(income_stmt) > 0:
            eps = income_stmt[0].get("eps", 0)
            if eps and eps > 0:
                # Use sector average P/E (estimate based on industry)
                _industry = profile.get("industry", "")
                sector = profile.get("sector", "")

                # Industry P/E benchmarks
                sector_pe_map = {
                    "Technology": 25,
                    "Healthcare": 20,
                    "Financial Services": 12,
                    "Consumer Cyclical": 18,
                    "Consumer Defensive": 20,
                    "Communication Services": 18,
                    "Industrials": 18,
                    "Basic Materials": 15,
                    "Energy": 10,
                    "Utilities": 16,
                    "Real Estate": 35,  # REITs often have higher P/E
                }

                sector_pe = sector_pe_map.get(sector, 18)  # Default 18
                comparable_value = eps * sector_pe
                if comparable_value > 0:
                    valuations.append(comparable_value)

        if not valuations:
            return None

        # Average of available methods
        return sum(valuations) / len(valuations)

    def _calculate_residual_income_from_fmp(
        self, profile: dict, balance_sheet: list, income_stmt: list, current_price: float = 0
    ) -> float | None:
        """
        Calculate Residual Income Model valuation.

        V = Book Value + Sum(PV of Residual Income)
        RI = (ROE - Cost of Equity) * Book Value
        """
        if not balance_sheet or len(balance_sheet) == 0:
            return None

        # Get book value per share
        total_equity = balance_sheet[0].get("totalStockholdersEquity", 0)
        if not total_equity or total_equity <= 0:
            return None

        # Get shares - first try balance sheet, then calculate from market cap
        shares = balance_sheet[0].get("commonStockSharesOutstanding", 0)
        if not shares or shares <= 0:
            # Calculate from market cap
            market_cap = profile.get("marketCap") or profile.get("mktCap", 0)
            if market_cap and current_price and current_price > 0:
                shares = market_cap / current_price
            else:
                return None

        if shares <= 0:
            return None

        book_value_per_share = total_equity / shares

        if book_value_per_share <= 0:
            return None

        # Get ROE
        if income_stmt and len(income_stmt) > 0:
            net_income = income_stmt[0].get("netIncome", 0)
            if balance_sheet and balance_sheet[0].get("totalStockholdersEquity", 0) > 0:
                roe = net_income / balance_sheet[0]["totalStockholdersEquity"]
            else:
                roe = 0.10
        else:
            roe = 0.10

        # Cost of equity
        cost_of_equity = self.wacc + 0.02

        # Residual income = (ROE - Cost of Equity) * Book Value
        residual_income = (roe - cost_of_equity) * book_value_per_share

        # PV of residual income for 5 years with persistence factor
        persistence_factor = 0.8
        pv_ri = 0
        for year in range(1, 6):
            ri_year = residual_income * (persistence_factor**year)
            pv_ri += ri_year / (1 + cost_of_equity) ** year

        intrinsic_value = book_value_per_share + pv_ri

        return max(intrinsic_value, 0)

    @staticmethod
    def _valuation_ratios(
        profile: dict,
        quote: dict,
        inc: dict,
        bs: dict,
    ) -> dict[str, float]:
        """Calculate valuation ratios (P/E, P/B, P/S, EV/EBITDA, PEG)."""
        ratios: dict[str, float] = {}
        eps = inc.get("eps", 0)
        price = quote.get("price", 0)

        ratios["pe_ratio"] = quote.get("pe")
        if eps and eps > 0 and price:
            ratios["pe_ratio"] = price / eps

        forward_eps = inc.get("forwardEPS", 0)
        if forward_eps and forward_eps > 0 and price:
            ratios["forward_pe"] = price / forward_eps

        book_value = bs.get("totalStockholdersEquity", 0)
        shares = bs.get("commonStockSharesOutstanding", 0)
        if book_value and shares and shares > 0:
            bvps = book_value / shares
            if bvps > 0 and price:
                ratios["pb_ratio"] = price / bvps

        revenue = inc.get("revenue", 0)
        if revenue and shares and shares > 0:
            sps = revenue / shares
            if sps > 0 and price:
                ratios["ps_ratio"] = price / sps

        mkt_cap = profile.get("mktCap", 0)
        total_debt = bs.get("totalDebt", 0) or 0
        cash = bs.get("cashAndCashEquivalents", 0) or 0
        ebitda = inc.get("ebitda", 0)
        if mkt_cap and ebitda and ebitda > 0:
            ev = mkt_cap + total_debt - cash
            ratios["ev_ebitda"] = ev / ebitda

        earnings_growth = inc.get("epsgrowth", 0) or profile.get("earningsGrowth", 0)
        if ratios.get("pe_ratio") and earnings_growth and earnings_growth > 0:
            ratios["peg_ratio"] = ratios["pe_ratio"] / (earnings_growth * 100)

        return ratios

    @staticmethod
    def _profitability_ratios(inc: dict, bs: dict) -> dict[str, float]:
        """Calculate profitability ratios (margins, ROE, ROA, ROIC)."""
        ratios: dict[str, float] = {}
        revenue = inc.get("revenue", 0)
        net_income = inc.get("netIncome", 0)
        total_equity = bs.get("totalStockholdersEquity", 0)
        total_assets = bs.get("totalAssets", 0)
        total_debt = bs.get("totalDebt", 0) or 0
        cash = bs.get("cashAndCashEquivalents", 0) or 0

        if revenue and revenue > 0:
            gross_profit = inc.get("grossProfit", 0)
            operating_income = inc.get("operatingIncome", 0)
            if gross_profit:
                ratios["gross_margin"] = gross_profit / revenue
            if operating_income:
                ratios["operating_margin"] = operating_income / revenue
            if net_income:
                ratios["net_margin"] = net_income / revenue

        if net_income and total_equity and total_equity > 0:
            ratios["roe"] = net_income / total_equity
        if net_income and total_assets and total_assets > 0:
            ratios["roa"] = net_income / total_assets

        operating_income = inc.get("operatingIncome", 0)
        tax_rate = 0.21
        nopat = operating_income * (1 - tax_rate) if operating_income else 0
        invested_capital = total_equity + total_debt - cash
        if nopat and invested_capital and invested_capital > 0:
            ratios["roic"] = nopat / invested_capital

        return ratios

    @staticmethod
    def _liquidity_ratios(bs: dict) -> dict[str, float]:
        """Calculate liquidity ratios (current, quick, cash)."""
        ratios: dict[str, float] = {}
        current_assets = bs.get("totalCurrentAssets", 0)
        current_liabilities = bs.get("totalCurrentLiabilities", 0)
        inventory = bs.get("inventory", 0) or 0
        cash = bs.get("cashAndCashEquivalents", 0) or 0

        if current_liabilities and current_liabilities > 0:
            if current_assets:
                ratios["current_ratio"] = current_assets / current_liabilities
            if current_assets and inventory is not None:
                ratios["quick_ratio"] = (current_assets - inventory) / current_liabilities

        if cash and current_liabilities and current_liabilities > 0:
            ratios["cash_ratio"] = cash / current_liabilities

        return ratios

    @staticmethod
    def _solvency_ratios(inc: dict, bs: dict) -> dict[str, float]:
        """Calculate solvency ratios (debt-to-equity, interest coverage, etc.)."""
        ratios: dict[str, float] = {}
        total_equity = bs.get("totalStockholdersEquity", 0)
        total_assets = bs.get("totalAssets", 0)
        total_debt = bs.get("totalDebt", 0) or 0
        operating_income = inc.get("operatingIncome", 0)

        if total_equity and total_equity > 0:
            if total_debt:
                ratios["debt_to_equity"] = total_debt / total_equity
            if total_assets:
                ratios["equity_ratio"] = total_equity / total_assets

        if total_assets and total_assets > 0 and total_debt:
            ratios["debt_to_assets"] = total_debt / total_assets

        interest_expense = inc.get("interestExpense", 0)
        if interest_expense and interest_expense > 0 and operating_income:
            ratios["interest_coverage"] = operating_income / interest_expense

        return ratios

    @staticmethod
    def _efficiency_ratios(inc: dict, bs: dict) -> dict[str, float]:
        """Calculate efficiency ratios (asset/inventory/receivables turnover)."""
        ratios: dict[str, float] = {}
        revenue = inc.get("revenue", 0)
        total_assets = bs.get("totalAssets", 0)
        inventory = bs.get("inventory", 0) or 0

        if revenue and total_assets and total_assets > 0:
            ratios["asset_turnover"] = revenue / total_assets

        if revenue and inventory and inventory > 0:
            cogs = inc.get("costOfRevenue", 0)
            if cogs:
                ratios["inventory_turnover"] = cogs / inventory

        receivables = bs.get("netReceivables", 0)
        if revenue and receivables and receivables > 0:
            ratios["receivables_turnover"] = revenue / receivables

        return ratios

    @staticmethod
    def _dividend_and_cashflow_ratios(
        profile: dict,
        quote: dict,
        inc: dict,
        cf: dict,
    ) -> dict[str, float]:
        """Calculate dividend, cash-flow, and market-data ratios."""
        ratios: dict[str, float] = {}
        net_income = inc.get("netIncome", 0)
        revenue = inc.get("revenue", 0)
        price = quote.get("price", 0)

        dividends_paid = abs(cf.get("dividendsPaid", 0) or 0)
        if dividends_paid and net_income and net_income > 0:
            ratios["payout_ratio"] = dividends_paid / net_income

        dividend_yield = profile.get("lastDiv", 0)
        if dividend_yield and price and price > 0:
            ratios["dividend_yield"] = dividend_yield / price

        operating_cf = cf.get("operatingCashFlow", 0)
        if operating_cf and revenue and revenue > 0:
            ratios["ocf_margin"] = operating_cf / revenue

        fcf = cf.get("freeCashFlow", 0)
        if fcf and revenue and revenue > 0:
            ratios["fcf_margin"] = fcf / revenue

        ratios["beta"] = profile.get("beta")
        ratios["market_cap"] = profile.get("mktCap")
        ratios["52_week_high"] = quote.get("yearHigh")
        ratios["52_week_low"] = quote.get("yearLow")

        return ratios

    @staticmethod
    def _growth_ratios(income_stmt: list, inc: dict) -> dict[str, float]:
        """Calculate revenue and earnings growth ratios."""
        ratios: dict[str, float] = {}
        if len(income_stmt) < 2:
            return ratios

        revenue = inc.get("revenue", 0)
        net_income = inc.get("netIncome", 0)
        prev_revenue = income_stmt[1].get("revenue", 0)
        if prev_revenue and prev_revenue > 0 and revenue:
            ratios["revenue_growth"] = (revenue - prev_revenue) / prev_revenue

        prev_net_income = income_stmt[1].get("netIncome", 0)
        if prev_net_income and prev_net_income > 0 and net_income:
            ratios["earnings_growth"] = (net_income - prev_net_income) / prev_net_income

        return ratios

    def _calculate_ratios_from_fmp(
        self, profile: dict, quote: dict, income_stmt: list, balance_sheet: list, cash_flow: list
    ) -> dict[str, float]:
        """
        Calculate comprehensive financial ratios from FMP data.
        """
        ratios: dict[str, float] = {}

        try:
            inc = income_stmt[0] if income_stmt else {}
            bs = balance_sheet[0] if balance_sheet else {}
            cf = cash_flow[0] if cash_flow else {}

            ratios.update(self._valuation_ratios(profile, quote, inc, bs))
            ratios.update(self._profitability_ratios(inc, bs))
            ratios.update(self._liquidity_ratios(bs))
            ratios.update(self._solvency_ratios(inc, bs))
            ratios.update(self._efficiency_ratios(inc, bs))
            ratios.update(self._dividend_and_cashflow_ratios(profile, quote, inc, cf))
            ratios.update(self._growth_ratios(income_stmt, inc))

        except Exception as e:
            logger.warning(f"Error calculating some ratios: {e}")

        return ratios

    def _analyze_with_yfinance(self, ticker: str, years_historical: int = 5) -> FundamentalAnalysis:
        """
        Perform fundamental analysis using yfinance (fallback).

        Args:
            ticker: Stock ticker symbol
            years_historical: Years of historical data to use

        Returns:
            FundamentalAnalysis with all metrics and verdict
        """
        errors = []
        fmp_dcf_value = None
        company_rating = None
        rating_recommendation = None
        analyst_target = None
        analyst_count = None

        try:
            # Fetch financial data from yfinance
            stock = yf.Ticker(ticker)
            info = stock.info

            # Get current price
            hist = stock.history(period="5d")
            if hist.empty:
                raise ValueError(f"No price data available for {ticker}")
            current_price = float(hist["Close"].iloc[-1])

            # Check if this is an ETF or index fund
            quote_type = info.get("quoteType", "")
            is_etf = quote_type in ["ETF", "INDEX"] or ticker.upper() in [
                "SPY",
                "QQQ",
                "DIA",
                "IWM",
                "VTI",
                "VOO",
                "VIX",
            ]

            if is_etf:
                return FundamentalAnalysis(
                    ticker=ticker,
                    current_price=current_price,
                    intrinsic_value=current_price,
                    ratios=self._calculate_ratios(info, pd.DataFrame(), pd.DataFrame()),
                    confidence=50.0,
                    undervalued=False,
                    upside_potential=0.0,
                    verdict="ETF_INDEX",
                    errors=["ETF/Index funds don't have traditional fundamental valuation."],
                )

            # Fetch financial statements
            financials = stock.financials
            balance_sheet = stock.balance_sheet
            cash_flow = stock.cashflow

            # Calculate financial ratios
            ratios = self._calculate_ratios(info, financials, balance_sheet)

            # Run valuation models
            model_results = {}

            if "dcf" in self.models:
                try:
                    model_results["dcf"] = self._dcf_valuation(cash_flow, info, current_price)
                except Exception as e:
                    errors.append(f"DCF error: {str(e)}")
                    model_results["dcf"] = None

            if "ddm" in self.models:
                try:
                    model_results["ddm"] = self._ddm_valuation(info)
                except Exception as e:
                    errors.append(f"DDM error: {str(e)}")
                    model_results["ddm"] = None

            if "comparable" in self.models:
                try:
                    model_results["comparable"] = self._comparable_valuation(info)
                except Exception as e:
                    errors.append(f"Comparable error: {str(e)}")
                    model_results["comparable"] = None

            if "residual_income" in self.models:
                try:
                    model_results["residual_income"] = self._residual_income_valuation(
                        info, financials, balance_sheet
                    )
                except Exception as e:
                    errors.append(f"Residual Income error: {str(e)}")
                    model_results["residual_income"] = None

            # Calculate weighted intrinsic value
            intrinsic_value, confidence = self._calculate_composite_value(
                model_results, current_price
            )

            # Determine verdict
            upside = (intrinsic_value - current_price) / current_price if current_price > 0 else 0
            undervalued = intrinsic_value > current_price
            verdict = self._determine_verdict(upside, confidence)

            return FundamentalAnalysis(
                ticker=ticker,
                current_price=current_price,
                intrinsic_value=intrinsic_value,
                dcf_value=model_results.get("dcf"),
                fmp_dcf_value=fmp_dcf_value,
                ddm_value=model_results.get("ddm"),
                comparable_value=model_results.get("comparable"),
                residual_income_value=model_results.get("residual_income"),
                ratios=ratios,
                confidence=confidence,
                undervalued=undervalued,
                upside_potential=upside,
                verdict=verdict,
                errors=errors,
                company_rating=company_rating,
                rating_recommendation=rating_recommendation,
                analyst_target=analyst_target,
                analyst_count=analyst_count,
            )

        except Exception as e:
            logger.error(f"yfinance fundamental analysis failed for {ticker}: {e}")
            return FundamentalAnalysis(
                ticker=ticker,
                current_price=0.0,
                intrinsic_value=0.0,
                confidence=0.0,
                verdict="ERROR",
                errors=[str(e)],
            )

    def _calculate_ratios(
        self, info: dict, financials: pd.DataFrame, balance_sheet: pd.DataFrame
    ) -> dict[str, float]:
        """Calculate comprehensive financial ratios."""
        ratios = {}

        try:
            # Profitability ratios (no default - let None propagate to NaN)
            ratios["gross_margin"] = info.get("grossMargins")
            ratios["operating_margin"] = info.get("operatingMargins")
            ratios["net_margin"] = info.get("profitMargins")
            ratios["roe"] = info.get("returnOnEquity")
            ratios["roa"] = info.get("returnOnAssets")

            # Valuation ratios
            ratios["pe_ratio"] = info.get("trailingPE")
            ratios["forward_pe"] = info.get("forwardPE")
            ratios["peg_ratio"] = info.get("pegRatio")
            ratios["pb_ratio"] = info.get("priceToBook")
            ratios["ps_ratio"] = info.get("priceToSalesTrailing12Months")
            ratios["ev_ebitda"] = info.get("enterpriseToEbitda")

            # Liquidity ratios
            ratios["current_ratio"] = info.get("currentRatio")
            ratios["quick_ratio"] = info.get("quickRatio")

            # Solvency ratios
            ratios["debt_to_equity"] = info.get("debtToEquity")

            # Growth ratios
            ratios["revenue_growth"] = info.get("revenueGrowth")
            ratios["earnings_growth"] = info.get("earningsGrowth")

            # Dividend ratios
            ratios["dividend_yield"] = info.get("dividendYield")
            ratios["payout_ratio"] = info.get("payoutRatio")

        except Exception as e:
            logger.warning(f"Error calculating some ratios: {e}")

        # Use None for missing values (JSON compatible)
        # Filter out NaN values as well
        import math

        clean_ratios = {}
        for k, v in ratios.items():
            if v is not None and not (isinstance(v, float) and math.isnan(v)):
                clean_ratios[k] = v
            else:
                clean_ratios[k] = None
        return clean_ratios

    def _dcf_valuation(
        self, cash_flow: pd.DataFrame, info: dict, current_price: float
    ) -> float | None:
        """
        Discounted Cash Flow valuation.

        Returns intrinsic value per share.
        """
        if cash_flow.empty:
            return None

        # Get Free Cash Flow
        fcf_row = None
        for row_name in ["Free Cash Flow", "FreeCashFlow"]:
            if row_name in cash_flow.index:
                fcf_row = cash_flow.loc[row_name]
                break

        if fcf_row is None:
            # Calculate FCF from operating cash flow - capex
            if (
                "Operating Cash Flow" in cash_flow.index
                and "Capital Expenditures" in cash_flow.index
            ):
                fcf_row = (
                    cash_flow.loc["Operating Cash Flow"] + cash_flow.loc["Capital Expenditures"]
                )
            else:
                return None

        # Get most recent FCF values
        fcf_values = fcf_row.dropna().values[:4]  # Last 4 years
        if len(fcf_values) < 2:
            return None

        # Calculate FCF growth rate
        if fcf_values[-1] > 0 and fcf_values[0] > 0:
            fcf_cagr = (fcf_values[0] / fcf_values[-1]) ** (1 / len(fcf_values)) - 1
        else:
            fcf_cagr = 0.05  # Default 5% growth

        # Cap growth rate
        fcf_cagr = min(max(fcf_cagr, -0.10), 0.25)

        # Project FCF for next 5 years
        last_fcf = float(fcf_values[0])
        projected_fcf = []
        for year in range(1, self.DEFAULT_PROJECTION_YEARS + 1):
            projected_fcf.append(last_fcf * (1 + fcf_cagr) ** year)

        # Calculate present value of projected FCF
        pv_fcf = sum(fcf / (1 + self.wacc) ** (i + 1) for i, fcf in enumerate(projected_fcf))

        # Calculate terminal value
        terminal_fcf = projected_fcf[-1] * (1 + self.terminal_growth)
        terminal_value = terminal_fcf / (self.wacc - self.terminal_growth)
        pv_terminal = terminal_value / (1 + self.wacc) ** self.DEFAULT_PROJECTION_YEARS

        # Enterprise value
        enterprise_value = pv_fcf + pv_terminal

        # Get shares outstanding
        shares = info.get("sharesOutstanding", 0)
        if shares <= 0:
            return None

        # Adjust for net debt
        total_debt = info.get("totalDebt", 0) or 0
        cash = info.get("totalCash", 0) or 0
        net_debt = total_debt - cash

        equity_value = enterprise_value - net_debt
        intrinsic_per_share = equity_value / shares

        return max(intrinsic_per_share, 0)

    def _ddm_valuation(self, info: dict) -> float | None:
        """
        Dividend Discount Model valuation.

        Uses Gordon Growth Model for dividend-paying stocks.
        """
        dividend = info.get("dividendRate", 0)
        if not dividend or dividend <= 0:
            return None  # Non-dividend paying stock

        # Estimate dividend growth rate
        payout_ratio = info.get("payoutRatio", 0.5)
        roe = info.get("returnOnEquity", 0.10)

        if payout_ratio and payout_ratio > 0:
            # Sustainable growth rate = ROE * (1 - payout ratio)
            growth_rate = roe * (1 - payout_ratio)
        else:
            growth_rate = 0.03  # Default 3%

        # Cap growth rate below cost of equity
        growth_rate = min(growth_rate, self.wacc - 0.01)
        growth_rate = max(growth_rate, 0)

        # Gordon Growth Model: P = D1 / (r - g)
        d1 = dividend * (1 + growth_rate)

        if self.wacc <= growth_rate:
            return None

        intrinsic_value = d1 / (self.wacc - growth_rate)

        return max(intrinsic_value, 0)

    def _comparable_valuation(self, info: dict) -> float | None:
        """
        Comparable company analysis using multiples.

        Uses sector median P/E if available.
        """
        eps = info.get("trailingEps", 0)
        if not eps or eps <= 0:
            return None

        # Use forward P/E or industry average
        sector_pe = info.get("sectorPE", 0) or info.get("forwardPE", 0)
        if not sector_pe or sector_pe <= 0:
            sector_pe = 15  # Default market P/E

        intrinsic_value = eps * sector_pe

        return max(intrinsic_value, 0)

    def _residual_income_valuation(
        self, info: dict, financials: pd.DataFrame, balance_sheet: pd.DataFrame
    ) -> float | None:
        """
        Residual Income Model valuation.

        V = Book Value + PV(Residual Income)
        """
        book_value_per_share = info.get("bookValue", 0)
        if not book_value_per_share or book_value_per_share <= 0:
            return None

        roe = info.get("returnOnEquity", 0)
        if not roe:
            return None

        # Calculate residual income
        # RI = (ROE - Cost of Equity) * Book Value
        cost_of_equity = self.wacc + 0.02  # Equity premium
        residual_income = (roe - cost_of_equity) * book_value_per_share

        # Assume RI persists for 5 years then fades
        persistence_factor = 0.8
        pv_ri = 0
        for year in range(1, 6):
            ri_year = residual_income * (persistence_factor**year)
            pv_ri += ri_year / (1 + cost_of_equity) ** year

        intrinsic_value = book_value_per_share + pv_ri

        return max(intrinsic_value, 0)

    def _calculate_composite_value(
        self, model_results: dict[str, float | None], current_price: float
    ) -> tuple[float, float]:
        """
        Calculate weighted average intrinsic value and confidence.

        Returns:
            (intrinsic_value, confidence)
        """
        valid_values = []
        total_weight = 0

        for model, value in model_results.items():
            if value is not None and value > 0:
                weight = self.MODEL_WEIGHTS.get(model, 0.25)
                valid_values.append((value, weight))
                total_weight += weight

        if not valid_values:
            return current_price, 0.0

        # Normalize weights and calculate weighted average
        weighted_sum = sum(v * w for v, w in valid_values)
        intrinsic_value = weighted_sum / total_weight

        # Confidence based on:
        # 1. Number of models that produced valid results
        # 2. Agreement between models (low standard deviation)
        model_count_confidence = len(valid_values) / len(self.models) * 50

        values = [v for v, _ in valid_values]
        if len(values) > 1:
            std_dev = float(np.std(values))
            mean_val = float(np.mean(values))
            cv = std_dev / mean_val if mean_val > 0 else 1
            agreement_confidence = max(0, 50 - cv * 100)
        else:
            agreement_confidence = 25

        confidence = float(min(model_count_confidence + agreement_confidence, 100))

        return float(intrinsic_value), confidence

    def _determine_verdict(self, upside: float, confidence: float) -> str:
        """Determine buy/sell/hold verdict based on upside and confidence."""
        if confidence < 30:
            return "INSUFFICIENT_DATA"

        if upside > 0.30 and confidence >= 60:
            return "STRONG_BUY"
        elif upside > 0.15:
            return "BUY"
        elif upside > -0.10:
            return "HOLD"
        elif upside > -0.25:
            return "SELL"
        else:
            return "STRONG_SELL"

    async def analyze_async(self, ticker: str) -> FundamentalAnalysis:
        """Async wrapper for analyze method - runs in thread pool to avoid blocking."""
        import asyncio
        import concurrent.futures

        loop = asyncio.get_event_loop()
        with concurrent.futures.ThreadPoolExecutor() as pool:
            return await loop.run_in_executor(pool, self.analyze, ticker)
