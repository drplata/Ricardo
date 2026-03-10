"""
Multi-source Financial Data Provider

Fetches stock data from multiple sources with failover support:
1. Financial Modeling Prep - Primary for batch operations (better rate limits)
2. Polygon.io (Massive) - Real-time snapshots + company overview
3. Tiingo - EOD prices + daily fundamentals + statement data
4. yfinance (Yahoo Finance) - Free fallback, no API key needed

Field name translation is driven by the provider_field_mappings table
(see src.database.data_provider_models).  Adding a new provider only
requires inserting new mapping rows — zero code changes.
"""

import logging
import threading
import time
from datetime import UTC, datetime
from typing import Any

import requests

from src.config.settings import config
from src.core.data_validation import validate_market_data

logger = logging.getLogger(__name__)

# FMP API configuration — read from centralized config
FMP_API_KEY = config.FMP_API_KEY
FMP_BASE_URL = config.FMP_STABLE_URL

# Rate limiting (thread-safe)
YFINANCE_DELAY = 2.0  # Seconds between yfinance requests to avoid 429
_yfinance_lock = threading.Lock()
_last_yfinance_request = 0.0


def _try_normalizer():
    """Return the DataNormalizer if DB is available, else None."""
    try:
        from src.services.data_normalizer import get_data_normalizer

        normalizer = get_data_normalizer()
        normalizer._ensure_loaded()
        if normalizer._loaded:
            return normalizer
    except Exception:
        logger.debug("DataNormalizer unavailable, proceeding without normalization", exc_info=True)
    return None


class StockDataProvider:
    """
    Unified interface for fetching stock fundamental data.
    Uses FMP as primary (300 req/min plan). yfinance disabled to avoid rate limits.
    """

    def __init__(
        self, use_fmp_fallback: bool = True, prefer_fmp: bool = True, fmp_only: bool = None
    ):
        self.prefer_fmp = prefer_fmp and bool(FMP_API_KEY)
        # FMP-only mode: disable yfinance completely when FMP is available
        # This avoids Yahoo 429 errors since we have 300 req/min on FMP
        self.fmp_only = fmp_only if fmp_only is not None else bool(FMP_API_KEY)
        self.use_fmp_fallback = use_fmp_fallback and bool(FMP_API_KEY)
        if not FMP_API_KEY:
            logger.info("FMP_API_KEY not set - using yfinance only")
        elif self.fmp_only:
            logger.debug("FMP-only mode enabled (300 req/min plan)")

    def get_stock_fundamentals(self, ticker: str) -> dict[str, Any]:
        """
        Get comprehensive fundamental data for a stock.

        Returns dict with standardized keys:
        - pe_ratio, pb_ratio, ps_ratio, peg_ratio
        - roe, roa, roic, gross_margin, operating_margin, profit_margin
        - current_ratio, quick_ratio, debt_to_equity
        - dividend_yield, payout_ratio
        - revenue_growth, earnings_growth
        - market_cap, beta, current_price
        - sector, industry, company_name
        """
        # FMP-only mode - use FMP exclusively (avoids Yahoo 429 errors)
        if self.fmp_only:
            data = self._fetch_fmp(ticker)
            return self._validated(data)

        # If FMP is preferred and available, try it first (better rate limits)
        if self.prefer_fmp:
            data = self._fetch_fmp(ticker)

            # Check if FMP had good data
            key_metrics = ["pe_ratio", "roe", "gross_margin", "debt_to_equity", "dividend_yield"]
            missing = sum(1 for m in key_metrics if data.get(m) is None)

            # If FMP missing data, supplement with yfinance (only if not fmp_only)
            if missing >= 3 and not self.fmp_only:
                yf_data = self._fetch_yfinance_with_rate_limit(ticker)
                for key, value in yf_data.items():
                    if data.get(key) is None and value is not None:
                        data[key] = value

            return self._validated(data)

        # Original behavior: try yfinance first with rate limiting
        data = self._fetch_yfinance_with_rate_limit(ticker)

        # Count how many key metrics are missing
        key_metrics = ["pe_ratio", "roe", "gross_margin", "debt_to_equity", "dividend_yield"]
        missing = sum(1 for m in key_metrics if data.get(m) is None)

        # If too many missing and FMP available, try FMP
        if missing >= 3 and self.use_fmp_fallback:
            fmp_data = self._fetch_fmp(ticker)
            # Merge - FMP fills in missing values
            for key, value in fmp_data.items():
                if data.get(key) is None and value is not None:
                    data[key] = value

        return self._validated(data)

    def _validated(self, data: dict[str, Any]) -> dict[str, Any]:
        """Run data through the financial data validator and return cleaned result."""
        result = validate_market_data(data)
        return result.cleaned

    def _fetch_yfinance_with_rate_limit(self, ticker: str) -> dict[str, Any]:
        """Fetch data from yfinance with thread-safe rate limiting to avoid 429 errors."""
        global _last_yfinance_request

        with _yfinance_lock:
            elapsed = time.time() - _last_yfinance_request
            if elapsed < YFINANCE_DELAY:
                # Sync sleep: yfinance is blocking I/O; rate limiting must block the thread
                time.sleep(YFINANCE_DELAY - elapsed)
            _last_yfinance_request = time.time()

        return self._fetch_yfinance(ticker)

    def _fetch_yfinance(self, ticker: str) -> dict[str, Any]:
        """Fetch data from yfinance.  Uses DB-driven field mappings when available."""
        import yfinance as yf

        data = {"ticker": ticker, "source": "yfinance", "fetched_at": datetime.now(UTC).isoformat()}

        try:
            stock = yf.Ticker(ticker)
            info = stock.info or {}

            # --- DB-driven normalisation (preferred) ---
            normalizer = _try_normalizer()
            if normalizer:
                canonical = normalizer.normalize("yfinance", "info", info)
                data.update(canonical)
                # Backward compat: map week_52_high/low → 52_week_high/low
                if "week_52_high" in data:
                    data["52_week_high"] = data["week_52_high"]
                if "week_52_low" in data:
                    data["52_week_low"] = data["week_52_low"]
                return data

            # --- Hardcoded fallback (no DB) ---

            # Basic info
            data["company_name"] = info.get("longName") or info.get("shortName") or ticker
            data["sector"] = info.get("sector")
            data["industry"] = info.get("industry")
            data["current_price"] = info.get("currentPrice") or info.get("regularMarketPrice")
            data["market_cap"] = info.get("marketCap")

            # Valuation ratios
            data["pe_ratio"] = info.get("trailingPE") or info.get("forwardPE")
            data["forward_pe"] = info.get("forwardPE")
            data["pb_ratio"] = info.get("priceToBook")
            data["ps_ratio"] = info.get("priceToSalesTrailing12Months")
            data["peg_ratio"] = info.get("pegRatio")
            data["ev_ebitda"] = info.get("enterpriseToEbitda")
            data["ev_revenue"] = info.get("enterpriseToRevenue")

            # Profitability
            data["roe"] = info.get("returnOnEquity")
            data["roa"] = info.get("returnOnAssets")
            # yfinance does not provide ROIC directly; leave as None
            # rather than incorrectly approximating with ROE
            data["roic"] = None
            data["gross_margin"] = info.get("grossMargins")
            data["operating_margin"] = info.get("operatingMargins")
            data["profit_margin"] = info.get("profitMargins")
            data["ebitda_margin"] = info.get("ebitdaMargins")

            # Financial health
            data["current_ratio"] = info.get("currentRatio")
            data["quick_ratio"] = info.get("quickRatio")
            data["debt_to_equity"] = info.get("debtToEquity")
            data["total_debt"] = info.get("totalDebt")
            data["total_cash"] = info.get("totalCash")
            data["free_cash_flow"] = info.get("freeCashflow")

            # Dividends
            data["dividend_yield"] = info.get("dividendYield")
            data["dividend_rate"] = info.get("dividendRate")
            data["payout_ratio"] = info.get("payoutRatio")
            data["five_year_avg_dividend_yield"] = info.get("fiveYearAvgDividendYield")

            # Growth
            data["revenue_growth"] = info.get("revenueGrowth")
            data["earnings_growth"] = info.get("earningsGrowth") or info.get(
                "earningsQuarterlyGrowth"
            )
            data["earnings_growth_quarterly"] = info.get("earningsQuarterlyGrowth")

            # Risk
            data["beta"] = info.get("beta")
            data["52_week_high"] = info.get("fiftyTwoWeekHigh")
            data["52_week_low"] = info.get("fiftyTwoWeekLow")

            # Additional useful fields
            data["book_value"] = info.get("bookValue")
            data["revenue_per_share"] = info.get("revenuePerShare")
            data["trailing_eps"] = info.get("trailingEps")
            data["forward_eps"] = info.get("forwardEps")

        except Exception as e:
            logger.debug(f"yfinance error for {ticker}: {e}")

        return data

    # Endpoints to fetch from FMP (endpoint_path, cache_key)
    _FMP_ENDPOINTS = ["profile", "key-metrics", "ratios", "financial-growth"]

    # Hardcoded fallback field mappings: (endpoint_key, canonical_key, fmp_key)
    _FMP_FALLBACK_MAPPINGS: list[tuple[str, str, str]] = [
        ("profile", "company_name", "companyName"),
        ("profile", "sector", "sector"),
        ("profile", "industry", "industry"),
        ("profile", "current_price", "price"),
        ("profile", "market_cap", "marketCap"),
        ("profile", "beta", "beta"),
        ("key-metrics", "current_ratio", "currentRatio"),
        ("key-metrics", "roa", "returnOnAssets"),
        ("key-metrics", "roic", "returnOnCapitalEmployed"),
        ("key-metrics", "ev_ebitda", "evToEBITDA"),
        ("ratios", "pe_ratio", "priceToEarningsRatio"),
        ("ratios", "pb_ratio", "priceToBookRatio"),
        ("ratios", "ps_ratio", "priceToSalesRatio"),
        ("ratios", "peg_ratio", "priceToEarningsGrowthRatio"),
        ("ratios", "gross_margin", "grossProfitMargin"),
        ("ratios", "operating_margin", "operatingProfitMargin"),
        ("ratios", "profit_margin", "netProfitMargin"),
        ("ratios", "quick_ratio", "quickRatio"),
        ("ratios", "debt_to_equity", "debtToEquityRatio"),
        ("ratios", "payout_ratio", "payoutRatio"),
        ("financial-growth", "revenue_growth", "revenueGrowth"),
        ("financial-growth", "earnings_growth", "netIncomeGrowth"),
    ]

    def _fetch_fmp_endpoints(self, ticker: str) -> dict[str, dict]:
        """Fetch raw data from all FMP endpoints for a ticker."""
        endpoints_raw: dict[str, dict] = {}
        for ep in self._FMP_ENDPOINTS:
            url = f"{FMP_BASE_URL}/{ep}"
            resp = requests.get(url, params={"symbol": ticker, "apikey": FMP_API_KEY}, timeout=10)
            if resp.status_code == 200:
                items = resp.json()
                if items and len(items) > 0:
                    endpoints_raw[ep] = items[0]
        return endpoints_raw

    def _apply_fmp_fallback_mappings(
        self, data: dict[str, Any], endpoints_raw: dict[str, dict]
    ) -> None:
        """Apply hardcoded fallback field mappings when DB normalizer is unavailable."""
        for ep_key, canonical, fmp_key in self._FMP_FALLBACK_MAPPINGS:
            src = endpoints_raw.get(ep_key, {})
            if src:
                data[canonical] = src.get(fmp_key)

        # Special cases: roe has an alternate key
        m = endpoints_raw.get("key-metrics", {})
        if m:
            data["roe"] = m.get("returnOnEquity") or m.get("roe")

        # Dividend yield: prefer ratios, fallback to computed from profile
        r = endpoints_raw.get("ratios", {})
        p = endpoints_raw.get("profile", {})
        data["dividend_yield"] = (r.get("dividendYield") if r else None) or (
            p["lastDividend"] / p["price"] if p.get("lastDividend") and p.get("price") else None
        )

        # EPS growth has alternate key names
        g = endpoints_raw.get("financial-growth", {})
        if g:
            data["eps_growth"] = g.get("epsgrowth") or g.get("epsGrowth")

    def _fetch_fmp(self, ticker: str) -> dict[str, Any]:
        """Fetch data from Financial Modeling Prep API (stable endpoints).
        Uses DB-driven field mappings when available."""
        data = {"source": "fmp"}

        if not FMP_API_KEY:
            return data

        try:
            # Fetch raw data from all endpoints
            endpoints_raw = self._fetch_fmp_endpoints(ticker)

            # --- DB-driven normalisation (preferred) ---
            normalizer = _try_normalizer()
            if normalizer and endpoints_raw:
                canonical = normalizer.normalize_multi("fmp", endpoints_raw)
                data.update(canonical)
                # Backward compat
                if "week_52_high" in data:
                    data["52_week_high"] = data["week_52_high"]
                if "week_52_low" in data:
                    data["52_week_low"] = data["week_52_low"]
                # Computed: dividend_yield from profile if not in ratios
                if data.get("dividend_yield") is None:
                    p = endpoints_raw.get("profile", {})
                    if p.get("lastDividend") and p.get("price"):
                        data["dividend_yield"] = p["lastDividend"] / p["price"]
                return data

            # --- Hardcoded fallback (no DB) ---
            self._apply_fmp_fallback_mappings(data, endpoints_raw)

        except Exception as e:
            logger.debug(f"FMP error for {ticker}: {e}")

        return data

    def get_bulk_fundamentals(self, tickers: list[str]) -> dict[str, dict[str, Any]]:
        """Fetch fundamentals for multiple tickers efficiently."""
        results = {}
        for ticker in tickers:
            try:
                results[ticker] = self.get_stock_fundamentals(ticker)
            except Exception as e:
                logger.debug(f"Error fetching {ticker}: {e}")
                results[ticker] = {"ticker": ticker, "error": str(e)}
        return results

    def get_valuation_data(self, ticker: str) -> dict[str, Any]:
        """
        Get comprehensive valuation data including DCF and analyst targets.

        Returns:
            - dcf_value: Intrinsic value from DCF model
            - current_price: Current market price
            - upside_potential: % difference from DCF to price
            - analyst_target: Average analyst price target
            - analyst_recommendation: Buy/Hold/Sell consensus
            - company_rating: Letter rating (A++, A+, A, B+, etc.)
        """
        from src.services.fmp_client import get_fmp_client

        data = {"ticker": ticker, "fetched_at": datetime.now(UTC).isoformat()}

        fmp = get_fmp_client()
        if not fmp.is_available:
            # Fallback to basic yfinance data
            fundamentals = self.get_stock_fundamentals(ticker)
            data["current_price"] = fundamentals.get("current_price")
            return data

        try:
            # Get DCF valuation
            dcf = fmp.get_dcf(ticker)
            if dcf:
                data["dcf_value"] = dcf.get("dcf")
                data["current_price"] = dcf.get("Stock Price")
                if data["dcf_value"] and data["current_price"]:
                    data["upside_potential"] = (data["dcf_value"] - data["current_price"]) / data[
                        "current_price"
                    ]

            # Get company rating
            rating = fmp.get_rating(ticker)
            if rating:
                data["company_rating"] = rating.get("rating")
                data["rating_score"] = rating.get("ratingScore")
                data["rating_recommendation"] = rating.get("ratingRecommendation")
                data["dcf_score"] = rating.get("ratingDetailsDCFScore")
                data["roe_score"] = rating.get("ratingDetailsROEScore")
                data["de_score"] = rating.get("ratingDetailsDEScore")
                data["pe_score"] = rating.get("ratingDetailsPEScore")
                data["pb_score"] = rating.get("ratingDetailsPBScore")

            # Get analyst price target
            target = fmp.get_price_target_summary(ticker)
            if target:
                data["analyst_target_avg"] = target.get("targetConsensus")
                data["analyst_target_high"] = target.get("targetHigh")
                data["analyst_target_low"] = target.get("targetLow")
                data["analyst_count"] = target.get("numberOfAnalysts")

            # Get analyst recommendations
            recommendations = fmp.get_analyst_recommendations(ticker)
            if recommendations and len(recommendations) > 0:
                recent = recommendations[:10]  # Last 10 ratings
                buy_count = sum(
                    1
                    for r in recent
                    if r.get("rating", "").lower() in ["buy", "strong buy", "outperform"]
                )
                sell_count = sum(
                    1
                    for r in recent
                    if r.get("rating", "").lower() in ["sell", "strong sell", "underperform"]
                )
                data["recent_buy_ratings"] = buy_count
                data["recent_sell_ratings"] = sell_count
                data["recent_hold_ratings"] = len(recent) - buy_count - sell_count

        except Exception as e:
            logger.debug(f"Error fetching valuation data for {ticker}: {e}")

        return data

    def get_financial_statements(
        self, ticker: str, period: str = "annual", limit: int = 5
    ) -> dict[str, Any]:
        """
        Get full financial statements from FMP.

        Returns income statement, balance sheet, and cash flow data.
        """
        from src.services.fmp_client import get_fmp_client

        fmp = get_fmp_client()
        if not fmp.is_available:
            return {"ticker": ticker, "error": "FMP not available"}

        return {
            "ticker": ticker,
            "income_statement": fmp.get_income_statement(ticker, period, limit),
            "balance_sheet": fmp.get_balance_sheet(ticker, period, limit),
            "cash_flow": fmp.get_cash_flow(ticker, period, limit),
            "financial_growth": fmp.get_financial_growth(ticker, period, limit),
        }

    def get_analyst_data(self, ticker: str) -> dict[str, Any]:
        """Get comprehensive analyst data for a stock."""
        from src.services.fmp_client import get_fmp_client

        fmp = get_fmp_client()
        if not fmp.is_available:
            return {"ticker": ticker, "error": "FMP not available"}

        return {
            "ticker": ticker,
            "estimates": fmp.get_analyst_estimates(ticker),
            "recommendations": fmp.get_analyst_recommendations(ticker),
            "price_target": fmp.get_price_target_summary(ticker),
            "rating": fmp.get_rating(ticker),
        }


# Global instance
_data_provider: StockDataProvider | None = None


def get_data_provider() -> StockDataProvider:
    """Get or create the global data provider instance."""
    global _data_provider
    if _data_provider is None:
        _data_provider = StockDataProvider()
    return _data_provider
