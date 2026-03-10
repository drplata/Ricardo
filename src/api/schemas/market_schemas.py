"""Market data schemas."""

from typing import Any

from pydantic import ConfigDict

from src.api.schemas.base_schemas import BaseSchema


class MarketOverviewResponse(BaseSchema):
    """Response for GET /market/overview."""

    timestamp: str
    market_status: str
    indices: dict[str, Any]
    sectors: dict[str, Any]


class MarketStatusResponse(BaseSchema):
    """Response for GET /market/status."""

    is_open: bool
    current_time: str
    regular_hours: dict[str, str]
    extended_hours: dict[str, str]
    next_open: str | None = None


class PlatformStatsResponse(BaseSchema):
    """Response for GET /market/platform-stats."""

    strategies_count: int
    options_strategies: int
    valuation_models: int
    tradable_assets: int | None = None

    model_config = ConfigDict(extra="allow")


class StockDetailsResponse(BaseSchema):
    """Response for GET /market/stocks/{symbol}."""

    symbol: str
    name: str
    exchange: str | None = None
    sector: str | None = None
    industry: str | None = None
    price: dict[str, Any]
    volume: dict[str, Any]
    fundamentals: dict[str, Any]
    timestamp: str


class StockQuoteResponse(BaseSchema):
    """Response for GET /market/quote/{symbol}."""

    symbol: str
    price: float
    change: float
    change_percent: float
    volume: int | float
    timestamp: str
    fallback: bool | None = None


class PriceHistoryResponse(BaseSchema):
    """Response for GET /market/history/{symbol} and chart."""

    symbol: str
    interval: str
    data: list[dict[str, Any]]
    timestamp: str


class MarketNewsResponse(BaseSchema):
    """Response for GET /market/news."""

    news: list[dict[str, Any]]
    count: int
    timestamp: str
    credits_used: int | float = 0


class StockNewsResponse(MarketNewsResponse):
    """Response for GET /market/news/{symbol}."""

    symbol: str


class WatchlistSummary(BaseSchema):
    """A single watchlist summary item."""

    id: str
    name: str
    description: str | None = None
    symbol_count: int
    created_at: str | None = None


class WatchlistListResponse(BaseSchema):
    """Response for GET /market/watchlists."""

    watchlists: list[WatchlistSummary]
    count: int


class WatchlistCreateResponse(BaseSchema):
    """Response for POST /market/watchlists."""

    id: str
    name: str
    message: str


class WatchlistDetailResponse(BaseSchema):
    """Response for GET /market/watchlists/{id}."""

    id: str
    name: str
    description: str | None = None
    items: list[dict[str, Any]]
    count: int
    created_at: str | None = None


class SearchResponse(BaseSchema):
    """Response for GET /market/search."""

    query: str
    results: list[dict[str, Any]]
    count: int
    credits_used: int | float = 0
