"""
Seed Data Provider Field Mappings

Populates:
- 2 DataProvider rows (FMP, yfinance)
- ~45 CanonicalField rows (our standardized field names)
- ~85 ProviderFieldMapping rows (maps provider fields → canonical)

Run:
    cd robo-advisor && python -m scripts.seed_provider_mappings

This is idempotent — safe to re-run.  Existing rows are skipped.
"""

import logging
import sys
from pathlib import Path

# Allow running as `python -m scripts.seed_provider_mappings` from project root
project_root = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(project_root))

from src.database.connection import get_db_session  # noqa: E402
from src.database.data_provider_models import (  # noqa: E402
    CanonicalField,
    DataProvider,
    DataProviderName,
    FieldCategory,
    FieldDataType,
    ProviderFieldMapping,
)

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

# ============================================================================
# Provider definitions
# ============================================================================

PROVIDERS = [
    {
        "name": DataProviderName.FMP,
        "display_name": "Financial Modeling Prep",
        "priority": 10,
        "requires_api_key": True,
        "api_key_env_var": "FMP_API_KEY",
        "base_url": "https://financialmodelingprep.com/stable",
        "rate_limit_rpm": 300,
        "notes": "Primary provider, paid plan (300 req/min)",
    },
    {
        "name": DataProviderName.POLYGON,
        "display_name": "Polygon.io (Massive)",
        "priority": 20,
        "requires_api_key": True,
        "api_key_env_var": "POLYGON_API_KEY",
        "base_url": "https://api.polygon.io",
        "rate_limit_rpm": 100,
        "notes": "Second priority. Snapshot + overview. Rebranded as Massive (2025).",
    },
    {
        "name": DataProviderName.TIINGO,
        "display_name": "Tiingo",
        "priority": 30,
        "requires_api_key": True,
        "api_key_env_var": "TIINGO_API_TOKEN",
        "base_url": "https://api.tiingo.com",
        "rate_limit_rpm": 50,
        "notes": "Third priority. EOD + daily fundamentals + statements.",
    },
    {
        "name": DataProviderName.YFINANCE,
        "display_name": "Yahoo Finance (yfinance)",
        "priority": 50,
        "requires_api_key": False,
        "api_key_env_var": None,
        "base_url": None,
        "rate_limit_rpm": 30,
        "notes": "Free fallback, rate-limited. Avoid heavy usage.",
    },
]

# ============================================================================
# Canonical field definitions — OUR naming convention
# ============================================================================

CANONICAL_FIELDS = [
    # --- Profile ---
    ("company_name", FieldCategory.PROFILE, FieldDataType.STR, "Company full name", None),
    ("sector", FieldCategory.PROFILE, FieldDataType.STR, "GICS sector", None),
    ("industry", FieldCategory.PROFILE, FieldDataType.STR, "GICS industry", None),
    # --- Quote ---
    ("current_price", FieldCategory.QUOTE, FieldDataType.FLOAT, "Latest trade price", "USD"),
    ("change", FieldCategory.QUOTE, FieldDataType.FLOAT, "Absolute price change", "USD"),
    ("change_percent", FieldCategory.QUOTE, FieldDataType.FLOAT, "Percentage price change", "%"),
    ("volume", FieldCategory.QUOTE, FieldDataType.INT, "Trading volume", None),
    ("high", FieldCategory.QUOTE, FieldDataType.FLOAT, "Intraday high", "USD"),
    ("low", FieldCategory.QUOTE, FieldDataType.FLOAT, "Intraday low", "USD"),
    ("open", FieldCategory.QUOTE, FieldDataType.FLOAT, "Opening price", "USD"),
    ("prev_close", FieldCategory.QUOTE, FieldDataType.FLOAT, "Previous close", "USD"),
    ("market_cap", FieldCategory.QUOTE, FieldDataType.FLOAT, "Market capitalisation", "USD"),
    ("name", FieldCategory.QUOTE, FieldDataType.STR, "Short display name", None),
    # --- Valuation ---
    ("pe_ratio", FieldCategory.VALUATION, FieldDataType.FLOAT, "Trailing P/E ratio", "ratio"),
    ("forward_pe", FieldCategory.VALUATION, FieldDataType.FLOAT, "Forward P/E ratio", "ratio"),
    ("pb_ratio", FieldCategory.VALUATION, FieldDataType.FLOAT, "Price-to-book ratio", "ratio"),
    ("ps_ratio", FieldCategory.VALUATION, FieldDataType.FLOAT, "Price-to-sales ratio", "ratio"),
    ("peg_ratio", FieldCategory.VALUATION, FieldDataType.FLOAT, "PEG ratio", "ratio"),
    ("ev_ebitda", FieldCategory.VALUATION, FieldDataType.FLOAT, "EV/EBITDA", "ratio"),
    ("ev_revenue", FieldCategory.VALUATION, FieldDataType.FLOAT, "EV/Revenue", "ratio"),
    ("book_value", FieldCategory.VALUATION, FieldDataType.FLOAT, "Book value per share", "USD"),
    ("revenue_per_share", FieldCategory.VALUATION, FieldDataType.FLOAT, "Revenue per share", "USD"),
    ("trailing_eps", FieldCategory.VALUATION, FieldDataType.FLOAT, "Trailing EPS (TTM)", "USD"),
    ("forward_eps", FieldCategory.VALUATION, FieldDataType.FLOAT, "Forward EPS estimate", "USD"),
    # --- Fundamental / profitability ---
    ("roe", FieldCategory.FUNDAMENTAL, FieldDataType.FLOAT, "Return on equity", "ratio"),
    ("roa", FieldCategory.FUNDAMENTAL, FieldDataType.FLOAT, "Return on assets", "ratio"),
    ("roic", FieldCategory.FUNDAMENTAL, FieldDataType.FLOAT, "Return on invested capital", "ratio"),
    (
        "gross_margin",
        FieldCategory.FUNDAMENTAL,
        FieldDataType.FLOAT,
        "Gross profit margin",
        "ratio",
    ),
    (
        "operating_margin",
        FieldCategory.FUNDAMENTAL,
        FieldDataType.FLOAT,
        "Operating profit margin",
        "ratio",
    ),
    ("profit_margin", FieldCategory.FUNDAMENTAL, FieldDataType.FLOAT, "Net profit margin", "ratio"),
    ("ebitda_margin", FieldCategory.FUNDAMENTAL, FieldDataType.FLOAT, "EBITDA margin", "ratio"),
    # --- Financial health ---
    (
        "current_ratio",
        FieldCategory.FINANCIAL_HEALTH,
        FieldDataType.FLOAT,
        "Current ratio",
        "ratio",
    ),
    ("quick_ratio", FieldCategory.FINANCIAL_HEALTH, FieldDataType.FLOAT, "Quick ratio", "ratio"),
    (
        "debt_to_equity",
        FieldCategory.FINANCIAL_HEALTH,
        FieldDataType.FLOAT,
        "Debt-to-equity ratio",
        "ratio",
    ),
    ("total_debt", FieldCategory.FINANCIAL_HEALTH, FieldDataType.FLOAT, "Total debt", "USD"),
    (
        "total_cash",
        FieldCategory.FINANCIAL_HEALTH,
        FieldDataType.FLOAT,
        "Total cash & equivalents",
        "USD",
    ),
    (
        "free_cash_flow",
        FieldCategory.FINANCIAL_HEALTH,
        FieldDataType.FLOAT,
        "Free cash flow",
        "USD",
    ),
    # --- Dividends ---
    (
        "dividend_yield",
        FieldCategory.DIVIDEND,
        FieldDataType.FLOAT,
        "Annual dividend yield",
        "ratio",
    ),
    (
        "dividend_rate",
        FieldCategory.DIVIDEND,
        FieldDataType.FLOAT,
        "Annual dividend per share",
        "USD",
    ),
    ("payout_ratio", FieldCategory.DIVIDEND, FieldDataType.FLOAT, "Dividend payout ratio", "ratio"),
    (
        "five_year_avg_dividend_yield",
        FieldCategory.DIVIDEND,
        FieldDataType.FLOAT,
        "5-year average dividend yield",
        "ratio",
    ),
    # --- Growth ---
    ("revenue_growth", FieldCategory.GROWTH, FieldDataType.FLOAT, "Revenue growth rate", "ratio"),
    ("earnings_growth", FieldCategory.GROWTH, FieldDataType.FLOAT, "Earnings growth rate", "ratio"),
    (
        "earnings_growth_quarterly",
        FieldCategory.GROWTH,
        FieldDataType.FLOAT,
        "Quarterly earnings growth",
        "ratio",
    ),
    ("eps_growth", FieldCategory.GROWTH, FieldDataType.FLOAT, "EPS growth rate", "ratio"),
    # --- Risk ---
    ("beta", FieldCategory.RISK, FieldDataType.FLOAT, "Beta (market sensitivity)", "ratio"),
    ("week_52_high", FieldCategory.RISK, FieldDataType.FLOAT, "52-week high price", "USD"),
    ("week_52_low", FieldCategory.RISK, FieldDataType.FLOAT, "52-week low price", "USD"),
    # --- Extended profile ---
    (
        "description",
        FieldCategory.PROFILE,
        FieldDataType.STR,
        "Company business description",
        None,
    ),
    ("total_employees", FieldCategory.PROFILE, FieldDataType.INT, "Total employees", None),
    ("homepage_url", FieldCategory.PROFILE, FieldDataType.STR, "Company website URL", None),
    (
        "primary_exchange",
        FieldCategory.PROFILE,
        FieldDataType.STR,
        "Primary listing exchange",
        None,
    ),
    # --- Extended quote ---
    ("vwap", FieldCategory.QUOTE, FieldDataType.FLOAT, "Volume-weighted avg price", "USD"),
    ("prev_volume", FieldCategory.QUOTE, FieldDataType.INT, "Previous day volume", None),
    # --- Analyst ---
    ("dcf_value", FieldCategory.ANALYST, FieldDataType.FLOAT, "DCF intrinsic value", "USD"),
    ("company_rating", FieldCategory.ANALYST, FieldDataType.STR, "Company letter rating", None),
    ("rating_score", FieldCategory.ANALYST, FieldDataType.INT, "Company rating score (1-5)", None),
    (
        "analyst_target_avg",
        FieldCategory.ANALYST,
        FieldDataType.FLOAT,
        "Avg analyst price target",
        "USD",
    ),
    (
        "analyst_target_high",
        FieldCategory.ANALYST,
        FieldDataType.FLOAT,
        "Highest analyst price target",
        "USD",
    ),
    (
        "analyst_target_low",
        FieldCategory.ANALYST,
        FieldDataType.FLOAT,
        "Lowest analyst price target",
        "USD",
    ),
    (
        "analyst_count",
        FieldCategory.ANALYST,
        FieldDataType.INT,
        "Number of covering analysts",
        None,
    ),
]

# ============================================================================
# Provider → canonical field mappings
#
# Format:  (provider_name, endpoint, provider_field, canonical_name,
#           priority, transform, fallback_field, notes)
# ============================================================================

# ---------- FMP ----------
FMP_MAPPINGS = [
    # profile endpoint
    ("profile", "companyName", "company_name", 0, None, None, None),
    ("profile", "sector", "sector", 0, None, None, None),
    ("profile", "industry", "industry", 0, None, None, None),
    ("profile", "price", "current_price", 0, None, None, None),
    ("profile", "marketCap", "market_cap", 0, None, "mktCap", None),
    ("profile", "beta", "beta", 0, None, None, None),
    # key-metrics endpoint
    ("key-metrics", "currentRatio", "current_ratio", 0, None, None, None),
    ("key-metrics", "returnOnEquity", "roe", 0, None, "roe", None),
    ("key-metrics", "returnOnAssets", "roa", 0, None, None, None),
    ("key-metrics", "returnOnCapitalEmployed", "roic", 0, None, None, None),
    ("key-metrics", "evToEBITDA", "ev_ebitda", 0, None, None, "FMP key-metrics ev/ebitda"),
    # ratios endpoint
    ("ratios", "priceToEarningsRatio", "pe_ratio", 0, None, None, None),
    ("ratios", "priceToBookRatio", "pb_ratio", 0, None, None, None),
    ("ratios", "priceToSalesRatio", "ps_ratio", 0, None, None, None),
    ("ratios", "priceToEarningsGrowthRatio", "peg_ratio", 0, None, None, None),
    ("ratios", "grossProfitMargin", "gross_margin", 0, None, None, None),
    ("ratios", "operatingProfitMargin", "operating_margin", 0, None, None, None),
    ("ratios", "netProfitMargin", "profit_margin", 0, None, None, None),
    ("ratios", "quickRatio", "quick_ratio", 0, None, None, None),
    ("ratios", "debtToEquityRatio", "debt_to_equity", 0, None, None, None),
    ("ratios", "dividendYield", "dividend_yield", 0, None, None, None),
    ("ratios", "payoutRatio", "payout_ratio", 0, None, None, None),
    # financial-growth endpoint
    ("financial-growth", "revenueGrowth", "revenue_growth", 0, None, None, None),
    ("financial-growth", "netIncomeGrowth", "earnings_growth", 0, None, None, None),
    (
        "financial-growth",
        "epsgrowth",
        "eps_growth",
        0,
        None,
        "epsGrowth",
        "FMP spells it lowercase",
    ),
    # quote endpoint (used by MarketService)
    ("quote", "price", "current_price", 10, None, None, "Lower pri than profile"),
    ("quote", "change", "change", 0, None, None, None),
    ("quote", "changesPercentage", "change_percent", 0, None, "changePercentage", None),
    ("quote", "volume", "volume", 0, None, None, None),
    ("quote", "dayHigh", "high", 0, None, None, None),
    ("quote", "dayLow", "low", 0, None, None, None),
    ("quote", "open", "open", 0, None, None, None),
    ("quote", "previousClose", "prev_close", 0, None, None, None),
    ("quote", "marketCap", "market_cap", 10, None, None, "Lower pri than profile"),
    ("quote", "name", "name", 0, None, None, None),
    ("quote", "yearHigh", "week_52_high", 0, None, None, None),
    ("quote", "yearLow", "week_52_low", 0, None, None, None),
    # ratios endpoint — additional
    ("ratios", "ebitdaMargin", "ebitda_margin", 0, None, None, None),
    # key-metrics endpoint — additional
    ("key-metrics", "enterpriseValueOverRevenue", "ev_revenue", 0, None, None, None),
    ("key-metrics", "bookValuePerShare", "book_value", 0, None, None, None),
    ("key-metrics", "revenuePerShare", "revenue_per_share", 0, None, None, None),
    # income-statement endpoint
    ("income-statement", "eps", "trailing_eps", 0, None, "epsdiluted", None),
    # DCF endpoint
    ("dcf", "dcf", "dcf_value", 0, None, None, "FMP DCF intrinsic value"),
    # rating endpoint
    ("rating", "rating", "company_rating", 0, None, None, "Letter grade (S, A, B…)"),
    ("rating", "ratingScore", "rating_score", 0, None, None, "Numeric score 1-5"),
    # price-target-consensus endpoint
    ("price-target-consensus", "targetConsensus", "analyst_target_avg", 0, None, None, None),
    ("price-target-consensus", "targetHigh", "analyst_target_high", 0, None, None, None),
    ("price-target-consensus", "targetLow", "analyst_target_low", 0, None, None, None),
]

# ---------- yfinance ----------
YFINANCE_MAPPINGS = [
    # info endpoint (the main dict from yf.Ticker().info)
    ("info", "longName", "company_name", 0, None, "shortName", None),
    ("info", "sector", "sector", 0, None, None, None),
    ("info", "industry", "industry", 0, None, None, None),
    ("info", "currentPrice", "current_price", 0, None, "regularMarketPrice", None),
    ("info", "marketCap", "market_cap", 0, None, None, None),
    ("info", "trailingPE", "pe_ratio", 0, None, "forwardPE", None),
    ("info", "forwardPE", "forward_pe", 0, None, None, None),
    ("info", "priceToBook", "pb_ratio", 0, None, None, None),
    ("info", "priceToSalesTrailing12Months", "ps_ratio", 0, None, None, None),
    ("info", "pegRatio", "peg_ratio", 0, None, None, None),
    ("info", "enterpriseToEbitda", "ev_ebitda", 0, None, None, None),
    ("info", "enterpriseToRevenue", "ev_revenue", 0, None, None, None),
    ("info", "returnOnEquity", "roe", 0, None, None, None),
    ("info", "returnOnAssets", "roa", 0, None, None, None),
    ("info", "grossMargins", "gross_margin", 0, None, None, None),
    ("info", "operatingMargins", "operating_margin", 0, None, None, None),
    ("info", "profitMargins", "profit_margin", 0, None, None, None),
    ("info", "ebitdaMargins", "ebitda_margin", 0, None, None, None),
    ("info", "currentRatio", "current_ratio", 0, None, None, None),
    ("info", "quickRatio", "quick_ratio", 0, None, None, None),
    ("info", "debtToEquity", "debt_to_equity", 0, None, None, None),
    ("info", "totalDebt", "total_debt", 0, None, None, None),
    ("info", "totalCash", "total_cash", 0, None, None, None),
    ("info", "freeCashflow", "free_cash_flow", 0, None, None, None),
    ("info", "dividendYield", "dividend_yield", 0, None, None, None),
    ("info", "dividendRate", "dividend_rate", 0, None, None, None),
    ("info", "payoutRatio", "payout_ratio", 0, None, None, None),
    ("info", "fiveYearAvgDividendYield", "five_year_avg_dividend_yield", 0, None, None, None),
    ("info", "revenueGrowth", "revenue_growth", 0, None, None, None),
    ("info", "earningsGrowth", "earnings_growth", 0, None, "earningsQuarterlyGrowth", None),
    ("info", "earningsQuarterlyGrowth", "earnings_growth_quarterly", 0, None, None, None),
    ("info", "beta", "beta", 0, None, None, None),
    ("info", "fiftyTwoWeekHigh", "week_52_high", 0, None, None, None),
    ("info", "fiftyTwoWeekLow", "week_52_low", 0, None, None, None),
    ("info", "bookValue", "book_value", 0, None, None, None),
    ("info", "revenuePerShare", "revenue_per_share", 0, None, None, None),
    ("info", "trailingEps", "trailing_eps", 0, None, None, None),
    ("info", "forwardEps", "forward_eps", 0, None, None, None),
    ("info", "shortName", "name", 0, None, None, None),
    # info endpoint — quote-context fields (used by MarketService._fetch_quote_sync)
    (
        "info",
        "regularMarketPrice",
        "current_price",
        10,
        None,
        "currentPrice",
        "Lower pri than currentPrice",
    ),
    ("info", "regularMarketVolume", "volume", 0, None, None, None),
    ("info", "regularMarketDayHigh", "high", 0, None, None, None),
    ("info", "regularMarketDayLow", "low", 0, None, None, None),
    ("info", "regularMarketOpen", "open", 0, None, None, None),
    ("info", "regularMarketPreviousClose", "prev_close", 0, None, "previousClose", None),
]

# ---------- Polygon.io (Massive) ----------
# Overview endpoint: /v3/reference/tickers/{ticker}
# Snapshot endpoint: /v2/snapshot/locale/us/markets/stocks/tickers/{ticker}
# Fields use the flat keys from polygon_client.get_stock_fundamentals()
POLYGON_MAPPINGS = [
    # overview endpoint (via get_ticker_overview -> flattened)
    ("overview", "name", "company_name", 0, None, None, "Also used as name"),
    ("overview", "market_cap", "market_cap", 0, None, None, None),
    ("overview", "sic_description", "industry", 0, None, None, "SIC-based industry"),
    ("overview", "description", "description", 0, None, None, "Business description"),
    ("overview", "total_employees", "total_employees", 0, None, None, "Headcount"),
    ("overview", "homepage_url", "homepage_url", 0, None, None, "Company website"),
    ("overview", "primary_exchange", "primary_exchange", 0, None, None, "Listing exchange"),
    # snapshot endpoint (via get_snapshot -> flattened day/prevDay)
    ("snapshot", "day_close", "current_price", 0, None, None, "From day.c"),
    ("snapshot", "day_open", "open", 0, None, None, "From day.o"),
    ("snapshot", "day_high", "high", 0, None, None, "From day.h"),
    ("snapshot", "day_low", "low", 0, None, None, "From day.l"),
    ("snapshot", "day_volume", "volume", 0, None, None, "From day.v"),
    ("snapshot", "day_vwap", "vwap", 0, None, None, "From day.vw"),
    ("snapshot", "prev_close", "prev_close", 0, None, None, "From prevDay.c"),
    ("snapshot", "prev_volume", "prev_volume", 0, None, None, "From prevDay.v"),
    ("snapshot", "todays_change", "change", 0, None, None, "todaysChange"),
    ("snapshot", "todays_change_perc", "change_percent", 0, None, None, "todaysChangePerc"),
]

# ---------- Tiingo ----------
# Meta endpoint: /tiingo/daily/{ticker}
# EOD endpoint:  /tiingo/daily/{ticker}/prices
# Daily fundamentals: /tiingo/fundamentals/{ticker}/daily
# Fields use the flat keys from tiingo_client.get_stock_fundamentals()
TIINGO_MAPPINGS = [
    # meta endpoint
    ("meta", "name", "company_name", 0, None, None, "Also used as name"),
    # eod endpoint (latest prices)
    ("eod", "close", "current_price", 0, None, None, "Latest close"),
    ("eod", "open", "open", 0, None, None, None),
    ("eod", "high", "high", 0, None, None, None),
    ("eod", "low", "low", 0, None, None, None),
    ("eod", "volume", "volume", 0, None, None, None),
    ("eod", "adjClose", "prev_close", 10, None, None, "Adjusted close as fallback prev_close"),
    # daily fundamentals endpoint
    ("daily", "marketCap", "market_cap", 0, None, None, None),
    ("daily", "peRatio", "pe_ratio", 0, None, None, None),
    ("daily", "pbRatio", "pb_ratio", 0, None, None, None),
    ("daily", "enterpriseVal", "ev_ebitda", 10, None, None, "EV only, not EV/EBITDA - approx"),
    ("daily", "trailingPEG1Y", "peg_ratio", 0, None, None, "Trailing 1Y PEG"),
    ("daily", "dividendYield", "dividend_yield", 0, None, None, "Tiingo daily fundamental"),
]


# ============================================================================
# Seed function
# ============================================================================


def seed_provider_mappings():
    """Insert providers, canonical fields, and mappings (idempotent)."""
    with get_db_session() as db:
        # ----- Providers -----
        provider_map: dict[str, int] = {}
        for pdef in PROVIDERS:
            existing = db.query(DataProvider).filter_by(name=pdef["name"]).first()
            if existing:
                provider_map[pdef["name"].value] = existing.id
                logger.info(f"  Provider '{pdef['name'].value}' already exists (id={existing.id})")
            else:
                p = DataProvider(**pdef)
                db.add(p)
                db.flush()
                provider_map[pdef["name"].value] = p.id
                logger.info(f"  Created provider '{pdef['name'].value}' (id={p.id})")

        # ----- Canonical fields -----
        field_map: dict[str, int] = {}
        for name, category, dtype, desc, unit in CANONICAL_FIELDS:
            existing = db.query(CanonicalField).filter_by(name=name).first()
            if existing:
                field_map[name] = existing.id
            else:
                f = CanonicalField(
                    name=name,
                    category=category,
                    data_type=dtype,
                    description=desc,
                    unit=unit,
                )
                db.add(f)
                db.flush()
                field_map[name] = f.id
        logger.info(f"  {len(field_map)} canonical fields ready")

        # ----- Mappings -----
        def _insert_mappings(provider_name: str, rows: list):
            created = 0
            skipped = 0
            pid = provider_map[provider_name]
            for endpoint, pfield, canonical, priority, transform, fallback, notes in rows:
                cid = field_map.get(canonical)
                if cid is None:
                    logger.warning(f"  Canonical field '{canonical}' not found — skipping")
                    continue
                exists = (
                    db.query(ProviderFieldMapping)
                    .filter_by(provider_id=pid, endpoint=endpoint, provider_field=pfield)
                    .first()
                )
                if exists:
                    skipped += 1
                    continue
                m = ProviderFieldMapping(
                    provider_id=pid,
                    canonical_field_id=cid,
                    endpoint=endpoint,
                    provider_field=pfield,
                    priority=priority,
                    transform=transform,
                    fallback_field=fallback,
                    notes=notes,
                )
                db.add(m)
                created += 1
            logger.info(f"  {provider_name}: {created} mappings created, {skipped} already existed")

        _insert_mappings("fmp", FMP_MAPPINGS)
        _insert_mappings("yfinance", YFINANCE_MAPPINGS)
        _insert_mappings("polygon", POLYGON_MAPPINGS)
        _insert_mappings("tiingo", TIINGO_MAPPINGS)

    logger.info("✅ Provider field mappings seeded successfully")


if __name__ == "__main__":
    logger.info("Seeding data provider field mappings …")
    seed_provider_mappings()
