"""
Market Data API Routes

Provides endpoints for:
- Market overview and indices
- Stock quotes and details
- News and events
- Watchlists
"""

import asyncio
import json
import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request, status
from pydantic import BaseModel, Field
from sqlalchemy import and_
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db, require_credits
from src.api.rate_limit import limiter
from src.api.schemas import (
    MarketNewsResponse,
    MarketOverviewResponse,
    MarketStatusResponse,
    MessageResponse,
    PlatformStatsResponse,
    PriceHistoryResponse,
    SearchResponse,
    StockDetailsResponse,
    StockNewsResponse,
    StockQuoteResponse,
    WatchlistCreateResponse,
    WatchlistDetailResponse,
    WatchlistListResponse,
)
from src.database.models import User, Watchlist
from src.database.models import WatchlistStock as WatchlistItem
from src.services.market_service import get_market_service

logger = logging.getLogger(__name__)
router = APIRouter()

# Redis cache for market data (5 minute TTL for quotes)
_redis_client = None
REDIS_AVAILABLE = False


def _get_redis() -> Any:
    """Get Redis via shared connection pool (PERF-007)."""
    global _redis_client, REDIS_AVAILABLE
    if _redis_client is not None:
        return _redis_client
    try:
        from src.core.redis_pool import get_redis

        _redis_client = get_redis()
        REDIS_AVAILABLE = _redis_client is not None
    except Exception as e:
        _redis_client = None
        REDIS_AVAILABLE = False
        logger.warning("Redis not available, market data caching disabled: %s", e)
    return _redis_client


CACHE_TTL_QUOTES = 300  # 5 minutes for quotes
CACHE_TTL_OVERVIEW = 60  # 1 minute for overview


# =============================================================================
# SCHEMAS
# =============================================================================


class WatchlistCreate(BaseModel):
    """Create a new watchlist."""

    name: str = Field(..., min_length=1, max_length=100)
    description: str | None = Field(None, max_length=500)


class WatchlistAddSymbol(BaseModel):
    """Add symbol to watchlist."""

    symbol: str = Field(..., min_length=1, max_length=10)
    notes: str | None = Field(None, max_length=500)
    alert_price_above: float | None = Field(None, gt=0)
    alert_price_below: float | None = Field(None, gt=0)


# =============================================================================
# MARKET OVERVIEW
# =============================================================================


async def _fetch_quote_cached(market, symbol: str) -> dict:
    """Fetch quote with Redis caching."""
    cache_key = f"quote:{symbol}"
    r = _get_redis()

    # Try cache first
    if r:
        try:
            cached = r.get(cache_key)
            if cached:
                return json.loads(cached)
        except Exception as e:
            logger.debug("Redis cache read failed for %s: %s", symbol, e)

    # Fetch from API
    try:
        quote = await market.get_quote(symbol)
        result = {
            "price": quote.get("price"),
            "change": quote.get("change"),
            "change_percent": quote.get("change_percent"),
        }

        # Cache result
        if r:
            try:
                r.setex(cache_key, CACHE_TTL_QUOTES, json.dumps(result))
            except Exception as e:
                logger.debug("Redis cache write failed for %s: %s", symbol, e)

        return result
    except Exception as e:
        logger.warning("Quote fetch failed for %s: %s", symbol, e)
        return {"error": "Data unavailable"}


@router.get("/overview", response_model=MarketOverviewResponse)
@limiter.limit("20/minute")
async def market_overview(request: Request, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Get market overview with major indices (cached, parallel fetching)."""

    # Check cache first
    cache_key = "market:overview"
    r = _get_redis()
    if r:
        try:
            cached = r.get(cache_key)
            if cached:
                logger.debug("Market overview served from cache")
                return json.loads(cached)
        except Exception as e:
            logger.debug("Redis cache read failed for overview: %s", e)

    try:
        market = get_market_service()

        # Major indices - fetch in parallel
        indices = ["SPY", "QQQ", "DIA", "IWM", "VIX"]
        index_tasks = [_fetch_quote_cached(market, symbol) for symbol in indices]
        index_results = await asyncio.gather(*index_tasks, return_exceptions=True)

        overview = {}
        for symbol, result in zip(indices, index_results):
            if isinstance(result, Exception):
                overview[symbol] = {"error": "Data unavailable"}
            else:
                overview[symbol] = result

        # Market status
        is_open = market.is_market_open()

        # Sectors - fetch in parallel
        sectors = await _get_sector_performance(market)

        response = {
            "timestamp": datetime.now(UTC).isoformat(),
            "market_status": "open" if is_open else "closed",
            "indices": overview,
            "sectors": sectors,
        }

        # Cache the full response
        if r:
            try:
                r.setex(cache_key, CACHE_TTL_OVERVIEW, json.dumps(response))
            except Exception as e:
                logger.debug("Redis cache write failed for overview: %s", e)

        return response

    except Exception as e:
        logger.error(f"Market overview error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to fetch market overview",
        )


@router.get("/status", response_model=MarketStatusResponse)
@limiter.limit("30/minute")
def market_status(request: Request) -> dict[str, Any]:
    """Get current market status and hours."""
    market = get_market_service()

    return {
        "is_open": market.is_market_open(),
        "current_time": datetime.now(UTC).isoformat(),
        "regular_hours": {"open": "09:30 ET", "close": "16:00 ET"},
        "extended_hours": {"pre_market": "04:00 - 09:30 ET", "after_hours": "16:00 - 20:00 ET"},
        "next_open": market.get_next_market_open().isoformat()
        if hasattr(market, "get_next_market_open")
        else None,
    }


async def _get_sector_performance(market) -> dict:
    """Get sector ETF performance (parallel fetching with caching)."""
    sectors = {
        "Technology": "XLK",
        "Healthcare": "XLV",
        "Financials": "XLF",
        "Energy": "XLE",
        "Consumer Discretionary": "XLY",
        "Consumer Staples": "XLP",
        "Industrials": "XLI",
        "Materials": "XLB",
        "Utilities": "XLU",
        "Real Estate": "XLRE",
        "Communication": "XLC",
    }

    # Fetch all sectors in parallel
    sector_names = list(sectors.keys())
    sector_symbols = list(sectors.values())
    tasks = [_fetch_quote_cached(market, symbol) for symbol in sector_symbols]
    results = await asyncio.gather(*tasks, return_exceptions=True)

    performance = {}
    for name, symbol, result in zip(sector_names, sector_symbols, results):
        if isinstance(result, Exception) or result.get("error"):
            continue
        performance[name] = {
            "symbol": symbol,
            "change_percent": result.get("change_percent", 0),
        }

    return performance


# =============================================================================
# PLATFORM STATS (Public - used on landing page)
# =============================================================================


@router.get("/platform-stats", response_model=PlatformStatsResponse)
def get_platform_stats() -> dict[str, Any]:
    """
    Get data universe statistics for the landing page.
    No auth required — public endpoint.
    Returns counts of available assets across FMP, strategies, and options strategies.
    """
    from src.services.fmp_client import FMPClient

    # Defaults if DB/API lookups fail
    DEFAULT_STRATEGIES_COUNT = 83
    DEFAULT_OPTIONS_STRATEGIES = 15
    DEFAULT_VALUATION_MODELS = 10
    DEFAULT_TRADABLE_ASSETS = 8000

    stats = {
        "strategies_count": DEFAULT_STRATEGIES_COUNT,
        "options_strategies": DEFAULT_OPTIONS_STRATEGIES,
        "valuation_models": DEFAULT_VALUATION_MODELS,
    }

    # Try to get strategy count from DB
    try:
        from src.database.connection import get_db_session
        from src.database.strategy_models import InvestmentStrategy

        with get_db_session() as db:
            active_strategies = (
                db.query(InvestmentStrategy)
                .filter(
                    InvestmentStrategy.is_active == True  # noqa: E712
                )
                .count()
            )
            if active_strategies > 0:
                stats["strategies_count"] = active_strategies
    except Exception as e:
        logger.warning("Failed to fetch strategy count from DB: %s", e)

    # Try to get stock universe size from FMP (cached in Redis for 1 hour)
    CACHE_TTL_PLATFORM_STATS = 3600  # 1 hour
    r = _get_redis()
    cached_count = None
    if r:
        try:
            cached_count = r.get("platform:tradable_assets")
        except Exception as e:
            logger.debug("Redis cache read failed for platform:tradable_assets: %s", e)

    if cached_count is not None:
        stats["tradable_assets"] = int(cached_count)
    else:
        try:
            fmp = FMPClient()
            if fmp.is_available:
                # FMP stock list gives tradable US equities
                stock_list = fmp._get("stock/list", stable=True)
                if stock_list and isinstance(stock_list, list):
                    stats["tradable_assets"] = len(stock_list)
                    # Cache the count in Redis
                    if r:
                        try:
                            r.setex(
                                "platform:tradable_assets",
                                CACHE_TTL_PLATFORM_STATS,
                                stats["tradable_assets"],
                            )
                        except Exception as e:
                            logger.debug(
                                "Redis cache write failed for platform:tradable_assets: %s", e
                            )
                else:
                    stats["tradable_assets"] = DEFAULT_TRADABLE_ASSETS
            else:
                stats["tradable_assets"] = DEFAULT_TRADABLE_ASSETS
        except Exception as e:
            logger.warning("Failed to fetch tradable assets from FMP: %s", e)
            stats["tradable_assets"] = DEFAULT_TRADABLE_ASSETS

    return stats


# =============================================================================
# STOCK DATA
# =============================================================================


@router.get("/stocks/{symbol}", response_model=StockDetailsResponse)
async def get_stock_details(
    symbol: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("view_market_data")),
) -> dict[str, Any]:
    """
    Get detailed stock information.

    **Cost: Free** (view_market_data is free tier)
    """
    symbol = symbol.upper()

    # Credits already checked/deducted by dependency

    try:
        market = get_market_service()

        quote = await market.get_quote(symbol)
        fundamentals = await market.get_fundamentals(symbol)

        return {
            "symbol": symbol,
            "name": fundamentals.get("name", symbol),
            "exchange": fundamentals.get("exchange"),
            "sector": fundamentals.get("sector"),
            "industry": fundamentals.get("industry"),
            "price": {
                "current": quote.get("price"),
                "open": quote.get("open"),
                "high": quote.get("high"),
                "low": quote.get("low"),
                "close": quote.get("previous_close"),
                "change": quote.get("change"),
                "change_percent": quote.get("change_percent"),
                "52_week_high": quote.get("52_week_high"),
                "52_week_low": quote.get("52_week_low"),
            },
            "volume": {
                "current": quote.get("volume"),
                "average": fundamentals.get("avg_volume"),
            },
            "fundamentals": {
                "market_cap": fundamentals.get("market_cap"),
                "pe_ratio": fundamentals.get("pe_ratio"),
                "forward_pe": fundamentals.get("forward_pe"),
                "peg_ratio": fundamentals.get("peg_ratio"),
                "dividend_yield": fundamentals.get("dividend_yield"),
                "eps": fundamentals.get("eps"),
                "beta": fundamentals.get("beta"),
                "book_value": fundamentals.get("book_value"),
            },
            "timestamp": datetime.now(UTC).isoformat(),
        }

    except Exception:
        logger.exception(f"Stock details error for {symbol}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Market data service temporarily unavailable",
        )


@router.get("/quote/{symbol}", response_model=StockQuoteResponse)
async def get_stock_quote(
    symbol: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """Get quick stock quote with price and change."""
    symbol = symbol.upper()

    try:
        market = get_market_service()
        quote = await market.get_quote(symbol)

        return {
            "symbol": symbol,
            "price": quote.get("price", 0),
            "change": quote.get("change", 0),
            "change_percent": quote.get("change_percent", 0),
            "volume": quote.get("volume", 0),
            "timestamp": datetime.now(UTC).isoformat(),
        }

    except Exception as e:
        logger.error(f"Quote error for {symbol}: {e}")
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Market data temporarily unavailable for {symbol}. Please try again.",
        )


@router.get("/history/{symbol}", response_model=PriceHistoryResponse)
async def get_price_history(
    symbol: str,
    period: str = Query("3M", pattern="^(1D|1W|1M|3M|6M|1Y|5Y)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get historical price data (alias used by analysis page)."""
    symbol = symbol.upper()
    try:
        market = get_market_service()
        history = await market.get_price_history(symbol, interval=period)
        return {
            "symbol": symbol,
            "interval": period,
            "data": history,
            "timestamp": datetime.now(UTC).isoformat(),
        }
    except Exception:
        logger.exception(f"History data error for {symbol}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Market data service temporarily unavailable",
        )


@router.get("/stocks/{symbol}/chart", response_model=PriceHistoryResponse)
async def get_stock_chart(
    symbol: str,
    interval: str = Query("1D", pattern="^(1D|1W|1M|3M|6M|1Y|5Y)$"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get historical price data for charting (delegates to /history)."""
    return await get_price_history(symbol=symbol, period=interval, current_user=current_user, db=db)


# =============================================================================
# NEWS
# =============================================================================


@router.get("/news", response_model=MarketNewsResponse)
async def get_market_news(
    limit: int = Query(20, ge=1, le=100),
    category: str | None = Query(None, description="News category filter"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("news_headlines")),
) -> dict[str, Any]:
    """
    Get latest market news.

    **Cost: 1 credit**
    """
    # Credits already checked/deducted by dependency

    try:
        from src.services.news_service import NewsService

        news_service = NewsService()
        news = await news_service.get_market_news(limit=limit, category=category)

        return {
            "news": news,
            "count": len(news),
            "timestamp": datetime.now(UTC).isoformat(),
            "credits_used": credit_check.get("credits_deducted", 0),
        }

    except Exception as e:
        logger.error(f"News fetch error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to fetch news"
        )


@router.get("/news/{symbol}", response_model=StockNewsResponse)
async def get_stock_news(
    symbol: str,
    limit: int = Query(10, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("news_headlines")),
) -> dict[str, Any]:
    """
    Get news for a specific stock.

    **Cost: 1 credit**
    """
    symbol = symbol.upper()

    # Credits already checked/deducted by dependency

    try:
        from src.services.news_service import NewsService

        news_service = NewsService()
        news = await news_service.get_stock_news(symbol, limit=limit)

        return {
            "symbol": symbol,
            "news": news,
            "count": len(news),
            "timestamp": datetime.now(UTC).isoformat(),
            "credits_used": credit_check.get("credits_deducted", 0),
        }

    except Exception as e:
        logger.error(f"Stock news error for {symbol}: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Failed to fetch stock news"
        )


# =============================================================================
# WATCHLISTS
# =============================================================================


@router.get("/watchlists", response_model=WatchlistListResponse)
def list_watchlists(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """List user's watchlists."""
    watchlists = (
        db.query(Watchlist)
        .filter(Watchlist.user_id == current_user.id)
        .order_by(Watchlist.created_at.desc())
        .all()
    )

    return {
        "watchlists": [
            {
                "id": str(w.id),
                "name": w.name,
                "description": w.description,
                "symbol_count": len(w.stocks) if w.stocks else 0,
                "created_at": w.created_at.isoformat() if w.created_at else None,
            }
            for w in watchlists
        ],
        "count": len(watchlists),
    }


@router.post(
    "/watchlists", status_code=status.HTTP_201_CREATED, response_model=WatchlistCreateResponse
)
def create_watchlist(
    watchlist: WatchlistCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("create_watchlist")),
) -> dict[str, Any]:
    """
    Create a new watchlist.

    **Cost: 1 credit**
    """
    # Check watchlist limit (max 20 per user)
    existing_count = db.query(Watchlist).filter(Watchlist.user_id == current_user.id).count()
    if existing_count >= 20:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Maximum 20 watchlists allowed per user"
        )

    # Credits already checked/deducted by dependency

    new_watchlist = Watchlist(
        user_id=current_user.id,
        name=watchlist.name,
        description=watchlist.description,
        created_at=datetime.now(UTC),
    )

    db.add(new_watchlist)
    db.commit()
    db.refresh(new_watchlist)

    return {
        "id": str(new_watchlist.id),
        "name": new_watchlist.name,
        "message": "Watchlist created successfully",
    }


@router.get("/watchlists/{watchlist_id}", response_model=WatchlistDetailResponse)
async def get_watchlist(
    watchlist_id: str,
    include_quotes: bool = Query(True, description="Include current price quotes"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Get watchlist with symbols and optional quotes."""
    watchlist = (
        db.query(Watchlist)
        .filter(and_(Watchlist.id == watchlist_id, Watchlist.user_id == current_user.id))
        .first()
    )

    if not watchlist:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watchlist not found")

    items = []
    if watchlist.stocks:
        market = get_market_service() if include_quotes else None

        # Pre-fetch all quotes in parallel to avoid N+1 external API calls
        quotes_map: dict[str, dict | None] = {}
        if include_quotes and market:
            tickers = [item.ticker for item in watchlist.stocks]
            tasks = [_fetch_quote_cached(market, t) for t in tickers]
            results = await asyncio.gather(*tasks, return_exceptions=True)
            for ticker, result in zip(tickers, results):
                if isinstance(result, Exception):
                    logger.warning("Quote fetch failed for %s: %s", ticker, result)
                    quotes_map[ticker] = None
                elif result.get("error"):
                    quotes_map[ticker] = None
                else:
                    quotes_map[ticker] = result

        for item in watchlist.stocks:
            item_data = {
                "id": str(item.id),
                "symbol": item.ticker,
                "company_name": item.company_name,
                "notes": item.notes,
                "added_at": item.added_at.isoformat() if item.added_at else None,
                "target_price_high": float(item.target_price_high)
                if item.target_price_high
                else None,
                "target_price_low": float(item.target_price_low) if item.target_price_low else None,
            }

            if include_quotes:
                quote = quotes_map.get(item.ticker)
                item_data["quote"] = quote

            items.append(item_data)

    return {
        "id": str(watchlist.id),
        "name": watchlist.name,
        "description": watchlist.description,
        "items": items,
        "count": len(items),
        "created_at": watchlist.created_at.isoformat() if watchlist.created_at else None,
    }


@router.post("/watchlists/{watchlist_id}/symbols", response_model=MessageResponse)
async def add_symbol_to_watchlist(
    watchlist_id: str,
    symbol_data: WatchlistAddSymbol,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Add a symbol to a watchlist."""
    watchlist = (
        db.query(Watchlist)
        .filter(and_(Watchlist.id == watchlist_id, Watchlist.user_id == current_user.id))
        .first()
    )

    if not watchlist:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watchlist not found")

    symbol = symbol_data.symbol.upper()

    # Check if symbol already in watchlist
    existing = (
        db.query(WatchlistItem)
        .filter(and_(WatchlistItem.watchlist_id == watchlist_id, WatchlistItem.ticker == symbol))
        .first()
    )

    if existing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=f"{symbol} already in watchlist"
        )

    # Verify symbol exists
    market = get_market_service()
    try:
        await market.get_quote(symbol)
    except Exception:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail=f"Invalid symbol: {symbol}"
        )

    item = WatchlistItem(
        watchlist_id=watchlist_id,
        ticker=symbol,
        notes=symbol_data.notes,
        target_price_high=symbol_data.alert_price_above,
        target_price_low=symbol_data.alert_price_below,
        added_at=datetime.now(UTC),
    )

    db.add(item)
    db.commit()

    return {"message": f"Added {symbol} to watchlist"}


@router.delete("/watchlists/{watchlist_id}/symbols/{symbol}", response_model=MessageResponse)
def remove_symbol_from_watchlist(
    watchlist_id: str,
    symbol: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Remove a symbol from a watchlist."""
    watchlist = (
        db.query(Watchlist)
        .filter(and_(Watchlist.id == watchlist_id, Watchlist.user_id == current_user.id))
        .first()
    )

    if not watchlist:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watchlist not found")

    item = (
        db.query(WatchlistItem)
        .filter(
            and_(WatchlistItem.watchlist_id == watchlist_id, WatchlistItem.ticker == symbol.upper())
        )
        .first()
    )

    if not item:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"{symbol} not in watchlist"
        )

    db.delete(item)
    db.commit()

    return {"message": f"Removed {symbol} from watchlist"}


@router.delete("/watchlists/{watchlist_id}", response_model=MessageResponse)
def delete_watchlist(
    watchlist_id: str, current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, str]:
    """Delete a watchlist."""
    watchlist = (
        db.query(Watchlist)
        .filter(and_(Watchlist.id == watchlist_id, Watchlist.user_id == current_user.id))
        .first()
    )

    if not watchlist:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Watchlist not found")

    # Delete items first
    db.query(WatchlistItem).filter(WatchlistItem.watchlist_id == watchlist_id).delete()
    db.delete(watchlist)
    db.commit()

    return {"message": "Watchlist deleted"}


# =============================================================================
# SEARCH
# =============================================================================


@router.get("/search", response_model=SearchResponse)
async def search_stocks(
    q: str = Query(..., min_length=1, max_length=50, description="Search query"),
    limit: int = Query(20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Search for stocks by symbol or name.

    Searches the local ticker universe first (instant), then falls back to
    FMP API for tickers outside the universe.  Results are cached in Redis
    for 24 hours.  **No credit cost.**
    """

    try:
        market = get_market_service()
        results = await market.search(q, limit=limit)

        return {
            "query": q,
            "results": results,
            "count": len(results),
            "credits_used": 0,
        }

    except Exception as e:
        logger.error(f"Search error: {e}")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR, detail="Search failed"
        )
