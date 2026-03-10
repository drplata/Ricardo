"""
Services Package

Contains business logic services for the robo-advisor.
"""

from src.services.currency_service import (
    SUPPORTED_CURRENCIES,
    CurrencyService,
    ExchangeRates,
    convert_price,
    format_price,
    get_currency_service,
)
from src.services.fundamental_cache import (
    EarningsCalendarCache,
    FundamentalAnalysisCache,
    FundamentalCacheService,
    get_fundamental_cache_service,
)
from src.services.market_data import (
    MarketDataService,
    StockInfo,
    StockQuote,
    get_historical,
    get_quote,
    get_stock_info,
    market_data,
)
from src.services.strategy_alignment import StrategyAlignmentService, get_alignment_service

__all__ = [
    # Strategy alignment
    "StrategyAlignmentService",
    "get_alignment_service",
    # Market data
    "MarketDataService",
    "market_data",
    "StockInfo",
    "StockQuote",
    "get_stock_info",
    "get_quote",
    "get_historical",
    # Currency
    "CurrencyService",
    "get_currency_service",
    "convert_price",
    "format_price",
    "SUPPORTED_CURRENCIES",
    "ExchangeRates",
    # Fundamental Cache
    "FundamentalCacheService",
    "FundamentalAnalysisCache",
    "EarningsCalendarCache",
    "get_fundamental_cache_service",
]
