"""
Market Movers & Sector Performance API Routes

Expose existing FMPClient.get_market_movers() and get_sector_performance()
endpoints for daily gainers, losers, most active stocks, and sector breakdown.

Endpoints:
    GET  /market-movers/all      – Daily gainers, losers, and most active stocks
    GET  /market-movers/sectors  – Sector performance data
    GET  /market-movers/heatmap  – Sector-grouped heatmap (S&P 500 constituents)
"""

import asyncio
import calendar
import logging
import zoneinfo
from datetime import date, datetime, timedelta
from datetime import time as _dt_time
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from fastapi.responses import JSONResponse

from src.api.dependencies import get_current_user
from src.api.rate_limit import limiter
from src.config.settings import config
from src.core.memory_cache import TTLCache
from src.services.fmp_client import FMPClient
from src.utils.sanitizers import safe_float as _safe_float

logger = logging.getLogger(__name__)

router = APIRouter()

# Module-level client — reuses the same FMP API key
_fmp = FMPClient(api_key=config.FMP_API_KEY or "")

# Thread-safe in-memory cache (short TTL for market data)
_cache = TTLCache(max_size=32, default_ttl=60)

# ── Market-hours-aware heatmap cache ──────────────────────────────────────────
# FMP Starter plan delivers 15-min delayed quotes, so refreshing the heatmap
# more often than every 15 min during market hours is pointless.  Outside
# market hours prices are frozen at the last close, so we cache until the
# next market open — saving hundreds of FMP calls overnight/weekends.
_ET = zoneinfo.ZoneInfo("America/New_York")
_MARKET_OPEN = _dt_time(9, 30)
_MARKET_CLOSE = _dt_time(16, 0)
_HEATMAP_TTL_TRADING = 900  # 15 min during market hours


def _is_market_open(now: datetime | None = None) -> bool:
    """True if US equity markets are currently in regular session."""
    now = now or datetime.now(_ET)
    return now.weekday() < 5 and _MARKET_OPEN <= now.time() < _MARKET_CLOSE


def _seconds_until_next_open(now: datetime | None = None) -> int:
    """Seconds from *now* until the next US equity market open (9:30 ET).

    Skips weekends; does **not** account for market holidays — the worst
    case is one unnecessary 15-min-TTL cycle on a holiday.
    """
    now = now or datetime.now(_ET)
    candidate = now.replace(hour=9, minute=30, second=0, microsecond=0)

    # If we're past 9:30 today, start from tomorrow
    if now >= candidate:
        candidate += timedelta(days=1)

    # Skip Saturday / Sunday
    while candidate.weekday() >= 5:
        candidate += timedelta(days=1)

    delta = int((candidate - now).total_seconds())
    return max(delta, _HEATMAP_TTL_TRADING)  # floor at 15 min


def _heatmap_ttl(now: datetime | None = None) -> int:
    """Dynamic cache TTL for the heatmap endpoint.

    * Market open  → 900 s  (15 min — matches FMP 15-min delay)
    * Market closed → seconds until next open (up to ~65 h on weekends)
    """
    now = now or datetime.now(_ET)
    if _is_market_open(now):
        return _HEATMAP_TTL_TRADING
    return _seconds_until_next_open(now)


# ── Market Movers ─────────────────────────────────────────────────────────────


@router.get("/market-movers/all", response_model=dict[str, Any])
@limiter.limit("30/minute")
async def get_market_movers(
    request: Request,
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Return daily gainers, losers, and most active stocks.

    Each category returns a list of stocks with symbol, name, price,
    change, and changesPercentage fields.
    """
    key = TTLCache.make_key("movers", endpoint="all")
    cached = _cache.get(key)
    if cached is not None:
        return cached

    try:
        movers = _fmp.get_market_movers()

        result = {
            "gainers": _sanitise_movers(movers.get("gainers", [])),
            "losers": _sanitise_movers(movers.get("losers", [])),
            "actives": _sanitise_movers(movers.get("actives", [])),
        }
        _cache.set(key, result)
        return result
    except Exception:
        logger.exception("Error fetching market movers")
        raise HTTPException(status_code=500, detail="Failed to fetch market movers")


@router.get("/market-movers/sectors", response_model=dict[str, Any])
@limiter.limit("30/minute")
async def get_sector_performance(
    request: Request,
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Return sector performance data.

    Each sector includes name and changesPercentage fields.
    """
    key = TTLCache.make_key("movers", endpoint="sectors")
    cached = _cache.get(key)
    if cached is not None:
        return cached

    try:
        sectors = _fmp.get_sector_performance()

        result = {
            "sectors": _sanitise_sectors(sectors),
            "count": len(sectors),
        }
        _cache.set(key, result)
        return result
    except Exception:
        logger.exception("Error fetching sector performance")
        raise HTTPException(status_code=500, detail="Failed to fetch sector performance")


# ── Helpers ───────────────────────────────────────────────────────────────────


def _sanitise_movers(movers: list[dict]) -> list[dict[str, Any]]:
    """Normalise mover entries for JSON response.

    Ensures numeric fields are finite floats and string fields are present.
    """
    result: list[dict[str, Any]] = []
    for m in movers:
        result.append(
            {
                "symbol": m.get("symbol", ""),
                "name": m.get("name", m.get("companyName", "")),
                "price": _safe_float(m.get("price")),
                "change": _safe_float(m.get("change")),
                "changesPercentage": _safe_float(m.get("changesPercentage")),
            }
        )
    return result


def _sanitise_sectors(sectors: list[dict]) -> list[dict[str, Any]]:
    """Normalise sector entries for JSON response."""
    result: list[dict[str, Any]] = []
    for s in sectors:
        result.append(
            {
                "sector": s.get("sector", s.get("name", "Unknown")),
                "changesPercentage": _safe_float(s.get("changesPercentage")),
            }
        )
    return result


# ── Heatmap helpers ──────────────────────────────────────────────────────────


def _build_heatmap(
    constituents: list[dict],
    quotes: list[dict],
    index_name: str,
) -> dict[str, Any]:
    """Combine constituents + quotes into sector-grouped heatmap data.

    Each constituent provides the sector mapping; each quote provides
    the market cap (for sizing) and daily changesPercentage (for colour).
    """
    # Build a lookup: symbol → quote
    quote_map: dict[str, dict] = {}
    for q in quotes:
        sym = q.get("symbol", "")
        if sym:
            quote_map[sym] = q

    # Group stocks by sector
    sector_groups: dict[str, list[dict[str, Any]]] = {}
    for c in constituents:
        sym = c.get("symbol", "")
        if not sym or sym not in quote_map:
            continue

        q = quote_map[sym]
        sector = c.get("sector", c.get("subSector", "Other")) or "Other"
        mkt_cap = _safe_float(q.get("marketCap"))
        pct = _safe_float(q.get("changesPercentage"))
        price = _safe_float(q.get("price"))
        change = _safe_float(q.get("change"))

        # Skip stocks with no market cap (delisted or data gap)
        if mkt_cap <= 0:
            continue

        stock_entry: dict[str, Any] = {
            "symbol": sym,
            "name": c.get("name", q.get("companyName", sym)),
            "sector": sector,
            "marketCap": round(mkt_cap, 0),
            "price": round(price, 2),
            "change": round(change, 2),
            "changesPercentage": round(pct, 2),
        }

        sector_groups.setdefault(sector, []).append(stock_entry)

    # Build sector-level aggregates
    sectors: list[dict[str, Any]] = []
    total_market_cap = 0.0

    for sector_name in sorted(sector_groups):
        stocks = sector_groups[sector_name]
        sector_cap = sum(s["marketCap"] for s in stocks)
        total_market_cap += sector_cap

        # Weighted average change by market cap
        if sector_cap > 0:
            weighted_pct = sum(s["changesPercentage"] * s["marketCap"] for s in stocks) / sector_cap
        else:
            weighted_pct = 0.0

        # Sort stocks within sector by market cap descending
        stocks.sort(key=lambda s: s["marketCap"], reverse=True)

        sectors.append(
            {
                "name": sector_name,
                "changesPercentage": round(weighted_pct, 2),
                "marketCap": round(sector_cap, 0),
                "stockCount": len(stocks),
                "stocks": stocks,
            }
        )

    # Sort sectors by market cap descending
    sectors.sort(key=lambda s: s["marketCap"], reverse=True)

    return {
        "index": index_name,
        "sectors": sectors,
        "totalMarketCap": round(total_market_cap, 0),
        "stockCount": sum(s["stockCount"] for s in sectors),
        "sectorCount": len(sectors),
    }


# ── Persistent constituent cache (PostgreSQL) ─────────────────────────────

_INDEX_LABELS: dict[str, str] = {
    "sp500": "S&P 500",
    "nasdaq": "NASDAQ 100",
    "dowjones": "Dow Jones",
}

# ── Rebalance schedule ──────────────────────────────────────────────────────
#
# S&P Dow Jones Indices reconstitutes S&P 500, NASDAQ 100, and Dow Jones on
# the **3rd Friday of March, June, September, and December** each year.
# Changes take effect after market close on that Friday.
#
# We only call FMP for fresh constituents when:
#   1. We're inside a rebalance window (3rd Friday → +3 days), OR
#   2. Our DB cache is empty (first-time population)
#
# Outside those windows we serve directly from PostgreSQL, saving ~hundreds
# of FMP API calls per day.

_REBALANCE_MONTHS = (3, 6, 9, 12)  # Quarter-end months
_REBALANCE_WINDOW_DAYS = 3  # How many days after the 3rd Friday to keep fetching


def _third_friday(year: int, month: int) -> date:
    """Return the date of the 3rd Friday in the given year/month."""
    # calendar.monthcalendar returns weeks (Mon=0 ... Sun=6)
    # We need Friday = 4 in the calendar module's week layout
    cal = calendar.monthcalendar(year, month)
    # Count Fridays — a week has Friday > 0 if that day exists in the month
    fridays = [week[calendar.FRIDAY] for week in cal if week[calendar.FRIDAY] != 0]
    return date(year, month, fridays[2])  # 0-indexed → [2] is the 3rd Friday


def _in_rebalance_window(today: date | None = None) -> bool:
    """Check if *today* falls inside a quarterly rebalance window.

    The window runs from the 3rd Friday of a rebalance month through
    ``_REBALANCE_WINDOW_DAYS`` days later (inclusive).  This covers the
    weekend after reconstitution + a buffer for FMP data propagation.
    """
    today = today or date.today()

    for month in _REBALANCE_MONTHS:
        # Check current year and — for January — the prior December
        for year in {today.year, today.year - 1}:
            try:
                friday = _third_friday(year, month)
            except (IndexError, ValueError):
                continue
            window_start = friday
            window_end = friday + timedelta(days=_REBALANCE_WINDOW_DAYS)
            if window_start <= today <= window_end:
                return True
    return False


def _empty_heatmap(idx: str) -> dict[str, Any]:
    """Return the canonical empty-state heatmap response."""
    return {
        "index": _INDEX_LABELS.get(idx, idx),
        "sectors": [],
        "advancing": 0,
        "declining": 0,
        "totalMarketCap": 0,
        "stockCount": 0,
        "sectorCount": 0,
    }


def _save_constituents_to_db(idx: str, constituents: list[dict]) -> None:
    """Write-through: persist constituents to PostgreSQL for fallback."""
    try:
        from src.database.analytics_models import IndexConstituentsCache
        from src.database.connection import get_db_session

        with get_db_session() as db:
            row = (
                db.query(IndexConstituentsCache)
                .filter(IndexConstituentsCache.index_name == idx)
                .first()
            )
            if row:
                row.constituents = constituents
                row.stock_count = len(constituents)
            else:
                db.add(
                    IndexConstituentsCache(
                        index_name=idx,
                        constituents=constituents,
                        stock_count=len(constituents),
                    )
                )
            db.commit()
            logger.info("Persisted %d constituents for index=%s", len(constituents), idx)
    except Exception:
        logger.warning("Failed to persist constituents for index=%s", idx, exc_info=True)


def _load_constituents_from_db(idx: str) -> list[dict]:
    """Fallback: load constituents from PostgreSQL when FMP is unavailable."""
    try:
        from src.database.analytics_models import IndexConstituentsCache
        from src.database.connection import get_db_session

        with get_db_session() as db:
            row = (
                db.query(IndexConstituentsCache)
                .filter(IndexConstituentsCache.index_name == idx)
                .first()
            )
            if row and row.constituents:
                logger.info(
                    "Loaded %d cached constituents for index=%s (updated %s)",
                    row.stock_count,
                    idx,
                    row.updated_at,
                )
                return row.constituents
    except Exception:
        logger.warning("Failed to load cached constituents for index=%s", idx, exc_info=True)
    return []


# ── Heatmap endpoint ────────────────────────────────────────────────────────


async def _fetch_heatmap_data(idx: str) -> dict[str, Any] | None:
    """Fetch constituents + quotes and build the heatmap payload.

    Extracted so the heatmap endpoint can call it both synchronously
    (cache miss) and from a background refresh coroutine (SWR).

    Returns the heatmap dict, or *None* when no constituents are available.
    """
    loop = asyncio.get_event_loop()

    # 1. Decide whether to call FMP for fresh constituents.
    constituents: list[dict] = []
    in_window = _in_rebalance_window()
    db_constituents = _load_constituents_from_db(idx)

    if db_constituents and not in_window:
        logger.debug(
            "Serving %d cached constituents for index=%s (outside rebalance window)",
            len(db_constituents),
            idx,
        )
        constituents = db_constituents
    else:
        reason = "rebalance window" if in_window else "cache empty"
        logger.info("Fetching fresh constituents for index=%s (%s)", idx, reason)

        fetch_fn = {
            "sp500": _fmp.get_sp500_constituents,
            "nasdaq": _fmp.get_nasdaq_constituents,
            "dowjones": _fmp.get_dowjones_constituents,
        }[idx]

        constituents = await loop.run_in_executor(None, fetch_fn)

        if constituents:
            _save_constituents_to_db(idx, constituents)
        else:
            logger.warning(
                "FMP returned no constituents for index=%s, falling back to DB cache", idx
            )
            constituents = db_constituents

    if not constituents:
        logger.warning("No constituents available for index=%s (FMP + DB cache empty)", idx)
        return None

    # 2. Extract symbols and fetch bulk quotes
    symbols = [c.get("symbol", "") for c in constituents if c.get("symbol")]
    quotes = await loop.run_in_executor(None, _fmp.get_bulk_quotes, symbols)

    # 3. Build heatmap structure
    return _build_heatmap(constituents, quotes, _INDEX_LABELS[idx])


@router.get("/market-movers/heatmap", response_model=dict[str, Any])
@limiter.limit("15/minute")
async def get_heatmap(
    request: Request,
    index: str = Query(
        "sp500",
        description="Index to use: sp500, nasdaq, dowjones",
    ),
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Sector-grouped stock heatmap with market-cap sizing and daily change colouring.

    Combines index constituents with real-time quotes to produce a
    TreeMap-compatible data structure.  Size = market cap, colour =
    daily percentage change.

    Uses a write-through PostgreSQL cache: on FMP success the constituent
    list is persisted; on FMP failure the cached list is used as fallback.
    """
    idx = index.lower()
    if idx not in ("sp500", "nasdaq", "dowjones"):
        raise HTTPException(
            status_code=400,
            detail=f"Invalid index '{index}'. Choose from: sp500, nasdaq, dowjones",
        )

    key = TTLCache.make_key("heatmap", index=idx)
    ttl = _heatmap_ttl()
    soft_ttl = ttl // 2  # serve stale for up to half the TTL while refreshing

    # ── Stale-while-revalidate: return cached data instantly ──────────
    cached, is_stale = _cache.get_swr(key, soft_ttl=soft_ttl)

    if cached is not None:
        if is_stale:
            # Stale hit — fire-and-forget background refresh
            async def _refresh_heatmap():
                return await _fetch_heatmap_data(idx)

            await _cache.refresh_in_background(key, _refresh_heatmap, ttl=ttl)
            logger.debug("Serving stale heatmap for index=%s, refresh spawned", idx)
        # Set Cache-Control header for downstream (CDN / browser)
        return JSONResponse(
            content=cached,
            headers={
                "Cache-Control": (
                    f"public, max-age={soft_ttl}, stale-while-revalidate={ttl - soft_ttl}"
                ),
            },
        )

    # ── Cache miss: blocking fetch ────────────────────────────────────
    try:
        result = await _fetch_heatmap_data(idx)
        if result is None:
            return _empty_heatmap(idx)

        _cache.set(key, result, ttl=ttl)
        return result

    except HTTPException:
        raise
    except Exception:
        logger.exception("Error building heatmap for index=%s", idx)
        raise HTTPException(status_code=500, detail="Failed to build sector heatmap")
