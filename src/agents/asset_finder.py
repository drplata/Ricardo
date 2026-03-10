"""
Asset Finder Agent (The Scout)

Screens and filters stocks from defined universes based on investment criteria.
Uses pre-defined stock universes to avoid API rate limits.
"""

import json
import logging
import time
from dataclasses import dataclass
from pathlib import Path
from typing import Any

import yfinance as yf

logger = logging.getLogger(__name__)

# Cache TTL for stock info (15 minutes - stock data can change)
STOCK_INFO_CACHE_TTL = 900


@dataclass
class StockCandidate:
    """A stock candidate that passed screening."""

    ticker: str
    name: str
    sector: str
    industry: str
    market_cap: float
    forward_pe: float | None
    revenue_growth: float | None
    dividend_yield: float | None
    beta: float | None

    def to_dict(self) -> dict[str, Any]:
        return {
            "ticker": self.ticker,
            "name": self.name,
            "sector": self.sector,
            "industry": self.industry,
            "market_cap": self.market_cap,
            "forward_pe": self.forward_pe,
            "revenue_growth": self.revenue_growth,
            "dividend_yield": self.dividend_yield,
            "beta": self.beta,
        }


# Default filter criteria for different strategies
STRATEGY_FILTERS = {
    "value": {"max_pe": 15, "max_pb": 2.0, "min_dividend_yield": 0.01},
    "growth": {"min_revenue_growth": 0.15, "max_peg": 2.0},
    "dividend": {"min_dividend_yield": 0.03, "max_payout_ratio": 0.8},
    "tech_growth": {"sectors": ["Technology"], "min_revenue_growth": 0.10, "max_pe": 40},
    "defensive": {"sectors": ["Healthcare", "Utilities", "Consumer Staples"], "max_beta": 1.0},
    "balanced": {"max_pe": 25, "min_revenue_growth": 0.05},
}

# Fallback tickers when API fails
FALLBACK_TICKERS = ["AAPL", "MSFT", "GOOGL", "AMZN", "NVDA", "META", "BRK-B", "JPM", "JNJ", "V"]


class AssetFinder:
    """
    Stock screening agent using predefined universes.

    Universes:
        - sp100: Top 100 S&P 500 by market cap
        - sp500: Full S&P 500
        - nasdaq100: Top 100 NASDAQ
        - custom: User-defined ticker list
    """

    def __init__(self, universe: str = "sp100", cache_ttl: int = 3600, max_candidates: int = 20):
        """
        Initialize Asset Finder.

        Args:
            universe: Stock universe to use
            cache_ttl: Cache time-to-live in seconds
            max_candidates: Maximum candidates to return
        """
        self.universe_name = universe
        self.cache_ttl = cache_ttl
        self.max_candidates = max_candidates
        self._cache: dict[str, tuple[Any, float]] = {}  # (data, timestamp)

        # Load universe
        self.universe = self._load_universe(universe)

    def _load_universe(self, universe: str) -> list[str]:
        """Load stock universe from JSON file or return default."""
        # Try to find universe file
        base_paths = [
            Path(__file__).parent.parent.parent / "data" / "universes",
            Path("data/universes"),
            Path("robo-advisor/data/universes"),
        ]

        filename = f"{universe}.json"

        for base_path in base_paths:
            file_path = base_path / filename
            if file_path.exists():
                try:
                    with open(file_path) as f:
                        data = json.load(f)
                        # Handle both list and dict formats
                        if isinstance(data, list):
                            return [
                                item.get("ticker", item) if isinstance(item, dict) else item
                                for item in data
                            ]
                        elif isinstance(data, dict) and "stocks" in data:
                            return [
                                s.get("ticker", s) if isinstance(s, dict) else s
                                for s in data["stocks"]
                            ]
                        return list(data.keys()) if isinstance(data, dict) else []
                except Exception as e:
                    logger.warning(f"Failed to load universe from {file_path}: {e}")

        # Return default universe
        logger.warning(f"Universe '{universe}' not found, using default SP100 tickers")
        return self._get_default_universe()

    def _get_default_universe(self) -> list[str]:
        """Return default SP100-like universe."""
        return [
            "AAPL",
            "MSFT",
            "GOOGL",
            "AMZN",
            "NVDA",
            "META",
            "BRK-B",
            "JPM",
            "JNJ",
            "V",
            "PG",
            "UNH",
            "HD",
            "MA",
            "DIS",
            "PYPL",
            "BAC",
            "ADBE",
            "CMCSA",
            "NFLX",
            "XOM",
            "VZ",
            "INTC",
            "T",
            "PFE",
            "KO",
            "PEP",
            "MRK",
            "ABT",
            "CVX",
            "WMT",
            "CSCO",
            "CRM",
            "TMO",
            "ACN",
            "AVGO",
            "COST",
            "DHR",
            "MCD",
            "TXN",
            "NEE",
            "LIN",
            "BMY",
            "AMGN",
            "PM",
            "HON",
            "UNP",
            "QCOM",
            "IBM",
            "LOW",
        ]

    def find_assets(
        self, strategy: Any, max_results: int | None = None, fast_mode: bool = True
    ) -> list[str]:
        """
        Screen stocks matching investment criteria.

        Args:
            strategy: Strategy name (str) or strategy dict with filters
            max_results: Maximum candidates to return
            fast_mode: If True, use quick selection without API calls (default True)

        Returns:
            List of ticker symbols
        """
        max_results = max_results or self.max_candidates

        # Parse strategy
        if isinstance(strategy, str):
            strategy_type = strategy.lower()
            filters = STRATEGY_FILTERS.get(strategy_type, STRATEGY_FILTERS["balanced"])
        elif isinstance(strategy, dict):
            strategy_type = strategy.get("type", "balanced")
            filters = strategy.get("filters", STRATEGY_FILTERS.get(strategy_type, {}))
        else:
            strategy_type = "balanced"
            filters = STRATEGY_FILTERS["balanced"]

        logger.info(f"Screening with strategy: {strategy_type}, fast_mode: {fast_mode}")

        # Try FMP server-side screening first (most efficient)
        if not fast_mode:
            fmp_results = self._fmp_screen(strategy_type, filters, max_results)
            if fmp_results:
                logger.info(f"FMP screener returned {len(fmp_results)} stocks")
                return fmp_results

        # Fast mode - return pre-selected tickers based on strategy type
        # This avoids slow API calls during initial screening
        if fast_mode:
            return self._fast_screen(strategy_type, filters, max_results)

        # Full screening mode with API calls (slower but more accurate)
        valid_tickers = []
        errors = 0

        for ticker in self.universe:
            if len(valid_tickers) >= max_results:
                break

            try:
                # Check cache first with TTL validation
                cache_key = f"{ticker}_info"
                stock_info = None
                if cache_key in self._cache:
                    cached_data, cached_time = self._cache[cache_key]
                    if time.time() - cached_time < STOCK_INFO_CACHE_TTL:
                        stock_info = cached_data
                    else:
                        # Expired, remove from cache
                        del self._cache[cache_key]

                if stock_info is None:
                    stock = yf.Ticker(ticker)
                    stock_info = stock.info
                    self._cache[cache_key] = (stock_info, time.time())

                if self._passes_filters(stock_info, filters):
                    valid_tickers.append(ticker)

            except Exception as e:
                errors += 1
                logger.debug(f"Failed to fetch data for {ticker}: {e}")

                # If too many errors, use fallback
                if errors > len(self.universe) * 0.5:
                    logger.warning("High error rate, falling back to mock data")
                    return self.get_fallback_tickers()[:max_results]

        if not valid_tickers:
            logger.warning("No stocks passed filters, returning fallback")
            return self.get_fallback_tickers()[:max_results]

        return valid_tickers

    def _fast_screen(self, strategy_type: str, filters: dict, max_results: int) -> list[str]:
        """
        Fast screening using pre-categorized ticker lists.
        No API calls - instant results for quick analysis.
        """
        # Pre-categorized tickers by strategy type
        STRATEGY_TICKERS = {
            "value": [
                "BRK-B",
                "JPM",
                "JNJ",
                "PG",
                "VZ",
                "T",
                "IBM",
                "CVX",
                "XOM",
                "KO",
                "PEP",
                "WMT",
                "MRK",
                "PFE",
                "CSCO",
                "INTC",
                "BA",
                "MMM",
                "CAT",
                "GE",
            ],
            "growth": [
                "NVDA",
                "AAPL",
                "MSFT",
                "GOOGL",
                "AMZN",
                "META",
                "TSLA",
                "CRM",
                "ADBE",
                "NFLX",
                "AMD",
                "AVGO",
                "NOW",
                "INTU",
                "SHOP",
                "SQ",
                "PYPL",
                "UBER",
                "ABNB",
                "SNOW",
            ],
            "dividend": [
                "JNJ",
                "PG",
                "KO",
                "PEP",
                "MCD",
                "VZ",
                "T",
                "XOM",
                "CVX",
                "IBM",
                "MMM",
                "CAT",
                "EMR",
                "ITW",
                "ADP",
                "ED",
                "SO",
                "DUK",
                "NEE",
                "D",
            ],
            "tech_growth": [
                "NVDA",
                "AAPL",
                "MSFT",
                "GOOGL",
                "META",
                "AMD",
                "AVGO",
                "CRM",
                "ADBE",
                "NOW",
                "INTU",
                "AMAT",
                "LRCX",
                "KLAC",
                "MRVL",
                "SNPS",
                "CDNS",
                "PANW",
                "CRWD",
                "ZS",
            ],
            "defensive": [
                "JNJ",
                "PG",
                "UNH",
                "MRK",
                "PFE",
                "ABT",
                "TMO",
                "DHR",
                "LLY",
                "BMY",
                "NEE",
                "DUK",
                "SO",
                "D",
                "AEP",
                "XEL",
                "WEC",
                "ES",
                "CL",
                "GIS",
            ],
            "balanced": [
                "AAPL",
                "MSFT",
                "GOOGL",
                "AMZN",
                "JNJ",
                "JPM",
                "V",
                "PG",
                "UNH",
                "HD",
                "MA",
                "NVDA",
                "DIS",
                "BAC",
                "ADBE",
                "CMCSA",
                "XOM",
                "VZ",
                "PFE",
                "KO",
            ],
        }

        # Get strategy-specific tickers
        tickers = STRATEGY_TICKERS.get(strategy_type, STRATEGY_TICKERS["balanced"])

        # Filter by sector if specified
        if "sectors" in filters:
            sector_mapping = {
                "Technology": [
                    "AAPL",
                    "MSFT",
                    "GOOGL",
                    "META",
                    "NVDA",
                    "AMD",
                    "AVGO",
                    "CRM",
                    "ADBE",
                    "NOW",
                    "INTU",
                    "INTC",
                    "CSCO",
                    "IBM",
                    "ORCL",
                    "AMAT",
                    "LRCX",
                    "KLAC",
                    "SNPS",
                    "CDNS",
                ],
                "Healthcare": [
                    "JNJ",
                    "UNH",
                    "PFE",
                    "MRK",
                    "ABT",
                    "TMO",
                    "DHR",
                    "LLY",
                    "BMY",
                    "AMGN",
                    "GILD",
                    "VRTX",
                    "REGN",
                    "ISRG",
                    "MDT",
                    "SYK",
                    "BDX",
                    "ZTS",
                    "CVS",
                    "CI",
                ],
                "Finance": [
                    "JPM",
                    "BAC",
                    "WFC",
                    "C",
                    "GS",
                    "MS",
                    "AXP",
                    "V",
                    "MA",
                    "BLK",
                    "SCHW",
                    "USB",
                    "PNC",
                    "TFC",
                    "COF",
                    "CB",
                    "AIG",
                    "MET",
                    "PRU",
                    "ALL",
                ],
                "Consumer": [
                    "AMZN",
                    "HD",
                    "MCD",
                    "NKE",
                    "SBUX",
                    "TGT",
                    "LOW",
                    "TJX",
                    "COST",
                    "DG",
                    "DLTR",
                    "ROST",
                    "ORLY",
                    "AZO",
                    "YUM",
                    "CMG",
                    "DPZ",
                    "WMT",
                    "KR",
                    "SYY",
                ],
                "Energy": [
                    "XOM",
                    "CVX",
                    "COP",
                    "SLB",
                    "EOG",
                    "PXD",
                    "MPC",
                    "VLO",
                    "PSX",
                    "OXY",
                    "HAL",
                    "BKR",
                    "DVN",
                    "FANG",
                    "HES",
                    "KMI",
                    "WMB",
                    "OKE",
                    "ET",
                    "EPD",
                ],
                "Utilities": [
                    "NEE",
                    "DUK",
                    "SO",
                    "D",
                    "AEP",
                    "XEL",
                    "WEC",
                    "ES",
                    "EXC",
                    "SRE",
                    "ED",
                    "PEG",
                    "EIX",
                    "FE",
                    "DTE",
                    "PPL",
                    "AES",
                    "CNP",
                    "CMS",
                    "NI",
                ],
                "Real Estate": [
                    "PLD",
                    "AMT",
                    "CCI",
                    "EQIX",
                    "PSA",
                    "O",
                    "WELL",
                    "DLR",
                    "SPG",
                    "AVB",
                    "EQR",
                    "VTR",
                    "ARE",
                    "MAA",
                    "UDR",
                    "ESS",
                    "SUI",
                    "ELS",
                    "HST",
                    "PEAK",
                ],
            }

            allowed_tickers = set()
            for sector in filters["sectors"]:
                allowed_tickers.update(sector_mapping.get(sector, []))

            if allowed_tickers:
                tickers = [t for t in tickers if t in allowed_tickers]
                # If no overlap, get from sector directly
                if not tickers:
                    for sector in filters["sectors"]:
                        tickers.extend(
                            sector_mapping.get(sector, [])[: max_results // len(filters["sectors"])]
                        )

        # Ensure tickers are in our universe
        universe_set = set(self.universe)
        tickers = [t for t in tickers if t in universe_set or t in FALLBACK_TICKERS]

        # If still no results, use fallback
        if not tickers:
            tickers = self.get_fallback_tickers()

        return tickers[:max_results]

    # Filter checks: (filter_key, info_key_or_keys, check_function)
    # check_function(value, threshold) -> True means FAIL (reject stock)
    _MAX_FILTERS: list[tuple[str, str, bool]] = [
        # (filter_key, info_key, fail_if_none)
        ("max_pb", "priceToBook", False),
        ("max_peg", "pegRatio", False),
        ("max_beta", "beta", False),
        ("max_payout_ratio", "payoutRatio", False),
    ]

    _MIN_FILTERS: list[tuple[str, str]] = [
        # (filter_key, info_key) — all fail if value is None
        ("min_revenue_growth", "revenueGrowth"),
        ("min_dividend_yield", "dividendYield"),
    ]

    def _passes_filters(self, info: dict, filters: dict) -> bool:
        """
        Check if stock passes all filter criteria.

        Args:
            info: Stock info dictionary from yfinance
            filters: Filter criteria dictionary

        Returns:
            True if stock passes all filters
        """
        try:
            # Sector filter
            if "sectors" in filters:
                sector = info.get("sector", "")
                if sector not in filters["sectors"]:
                    return False

            # PE ratio filters (special: uses forwardPE or trailingPE, rejects negative)
            pe = info.get("forwardPE") or info.get("trailingPE")
            if "max_pe" in filters:
                if pe is None or pe > filters["max_pe"] or pe < 0:
                    return False
            if "min_pe" in filters:
                if pe is None or pe < filters["min_pe"]:
                    return False

            # Max filters: reject if value is present and exceeds threshold
            for filter_key, info_key, fail_if_none in self._MAX_FILTERS:
                if filter_key in filters:
                    val = info.get(info_key)
                    if fail_if_none and val is None:
                        return False
                    if val is not None and val > filters[filter_key]:
                        return False

            # Min filters: reject if value is None or below threshold
            for filter_key, info_key in self._MIN_FILTERS:
                if filter_key in filters:
                    val = info.get(info_key)
                    if val is None or val < filters[filter_key]:
                        return False

            return True

        except Exception as e:
            logger.debug(f"Filter check error: {e}")
            return False

    def get_fallback_tickers(self) -> list[str]:
        """Return fallback tickers when screening fails."""
        logger.warning("Using fallback tickers")
        return FALLBACK_TICKERS.copy()

    def get_universe_tickers(self) -> list[str]:
        """Get all tickers in current universe."""
        return self.universe.copy()

    def get_stock_info(self, ticker: str) -> StockCandidate | None:
        """
        Get detailed info for a single stock.

        Args:
            ticker: Stock ticker symbol

        Returns:
            StockCandidate or None if fetch fails
        """
        try:
            stock = yf.Ticker(ticker)
            info = stock.info

            return StockCandidate(
                ticker=ticker,
                name=info.get("longName", ticker),
                sector=info.get("sector", "Unknown"),
                industry=info.get("industry", "Unknown"),
                market_cap=info.get("marketCap", 0),
                forward_pe=info.get("forwardPE"),
                revenue_growth=info.get("revenueGrowth"),
                dividend_yield=info.get("dividendYield"),
                beta=info.get("beta"),
            )
        except Exception as e:
            logger.error(f"Failed to get info for {ticker}: {e}")
            return None

    async def find_candidates_async(
        self, strategy: Any, max_results: int | None = None
    ) -> list[str]:
        """Async wrapper for find_assets."""
        return self.find_assets(strategy, max_results)

    def _fmp_screen(self, strategy_type: str, filters: dict, max_results: int) -> list[str]:
        """
        Use FMP's server-side stock screener API.

        This is much faster than fetching individual stocks and filtering locally.
        FMP allows filtering by 50+ criteria directly on their servers.
        """
        try:
            from src.services.fmp_client import get_fmp_client

            fmp = get_fmp_client()
            if not fmp.is_available:
                logger.debug("FMP not available for screening")
                return []

            # Map strategy type to FMP screener parameters
            fmp_params = {
                "is_etf": False,
                "is_actively_trading": True,
                "limit": max_results * 2,  # Get extra to filter further
            }

            # Strategy-specific FMP parameters
            if strategy_type == "value":
                fmp_params.update(
                    {
                        "pe_lower_than": filters.get("max_pe", 15),
                        "pe_more_than": 0,  # Exclude negative P/E
                        "market_cap_more_than": 1_000_000_000,  # $1B min
                        "dividend_more_than": filters.get("min_dividend_yield", 0.01),
                    }
                )
            elif strategy_type == "growth":
                fmp_params.update(
                    {
                        "market_cap_more_than": 5_000_000_000,  # $5B min
                        "beta_more_than": 0.8,  # Growth stocks tend to have higher beta
                    }
                )
            elif strategy_type == "dividend":
                fmp_params.update(
                    {
                        "dividend_more_than": filters.get("min_dividend_yield", 0.03),
                        "market_cap_more_than": 2_000_000_000,
                    }
                )
            elif strategy_type == "tech_growth":
                fmp_params.update(
                    {
                        "sector": "Technology",
                        "market_cap_more_than": 1_000_000_000,
                    }
                )
            elif strategy_type == "defensive":
                fmp_params.update(
                    {
                        "beta_lower_than": filters.get("max_beta", 1.0),
                        "market_cap_more_than": 5_000_000_000,
                    }
                )
                if "sectors" in filters:
                    fmp_params["sector"] = ",".join(filters["sectors"])
            else:  # balanced
                fmp_params.update(
                    {
                        "market_cap_more_than": 10_000_000_000,  # $10B min for balanced
                        "pe_more_than": 0,
                        "pe_lower_than": 40,
                    }
                )

            # Call FMP screener
            results = fmp.screen_stocks(**fmp_params)

            if not results:
                return []

            # Extract tickers
            tickers = [r.get("symbol") for r in results if r.get("symbol")]

            # Filter to our universe if available
            if self.universe:
                universe_set = set(self.universe)
                tickers = [t for t in tickers if t in universe_set]

            return tickers[:max_results]

        except Exception as e:
            logger.debug(f"FMP screening failed: {e}")
            return []

    def screen_with_fmp(
        self,
        market_cap_min: float = None,
        market_cap_max: float = None,
        pe_min: float = None,
        pe_max: float = None,
        dividend_min: float = None,
        beta_max: float = None,
        sector: str = None,
        limit: int = 50,
    ) -> list[dict]:
        """
        Direct FMP screening with custom parameters.

        Returns full stock data from FMP, not just tickers.
        """
        try:
            from src.services.fmp_client import get_fmp_client

            fmp = get_fmp_client()
            if not fmp.is_available:
                return []

            return fmp.screen_stocks(
                market_cap_more_than=market_cap_min,
                market_cap_lower_than=market_cap_max,
                pe_more_than=pe_min,
                pe_lower_than=pe_max,
                dividend_more_than=dividend_min,
                beta_lower_than=beta_max,
                sector=sector,
                limit=limit,
                is_etf=False,
                is_actively_trading=True,
            )
        except Exception as e:
            logger.error(f"FMP custom screening failed: {e}")
            return []
