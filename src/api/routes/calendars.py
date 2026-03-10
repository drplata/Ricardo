"""
Financial Calendars API Routes

Expose existing FMPClient calendar endpoints: earnings, dividends, IPO, and
economic events. Each endpoint supports optional date-range filtering and has
a 5-minute in-memory cache to reduce FMP API consumption.

Endpoints:
    GET  /calendars/earnings    – Upcoming earnings releases
    GET  /calendars/dividends   – Upcoming dividend dates
    GET  /calendars/ipo         – Upcoming IPO filings
    GET  /calendars/economic    – Economic events (FOMC, CPI, jobs, etc.)
"""

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from src.api.dependencies import get_current_user
from src.api.rate_limit import limiter
from src.config.settings import config
from src.core.memory_cache import TTLCache
from src.services.fmp_client import FMPClient
from src.utils.sanitizers import safe_float as _safe_float
from src.utils.sanitizers import safe_str as _safe_str

logger = logging.getLogger(__name__)

router = APIRouter()

# Module-level client — reuses the same FMP API key
_fmp = FMPClient(api_key=config.FMP_API_KEY or "")

# Thread-safe in-memory cache — longer TTL than market movers because
# calendar data changes infrequently (earnings dates filed weeks ahead).
_cache = TTLCache(max_size=64, default_ttl=300)


def _sanitise_earnings(entries: list[dict]) -> list[dict[str, Any]]:
    """Normalise earnings calendar entries.

    Typical FMP fields: date, symbol, eps, epsEstimated, revenue,
    revenueEstimated, time (bmo/amc/--).
    """
    result: list[dict[str, Any]] = []
    for e in entries:
        result.append(
            {
                "date": _safe_str(e.get("date")),
                "symbol": _safe_str(e.get("symbol")),
                "eps": _safe_float(e.get("eps")),
                "epsEstimated": _safe_float(e.get("epsEstimated")),
                "revenue": _safe_float(e.get("revenue")),
                "revenueEstimated": _safe_float(e.get("revenueEstimated")),
                "time": _safe_str(e.get("time"), "—"),
                "fiscalDateEnding": _safe_str(e.get("fiscalDateEnding")),
            }
        )
    return result


def _sanitise_dividends(entries: list[dict]) -> list[dict[str, Any]]:
    """Normalise dividend calendar entries.

    Typical FMP fields: date, symbol, dividend, adjDividend, recordDate,
    paymentDate, declarationDate.
    """
    result: list[dict[str, Any]] = []
    for e in entries:
        result.append(
            {
                "date": _safe_str(e.get("date")),
                "symbol": _safe_str(e.get("symbol")),
                "label": _safe_str(e.get("label")),
                "dividend": _safe_float(e.get("dividend")),
                "adjDividend": _safe_float(e.get("adjDividend")),
                "recordDate": _safe_str(e.get("recordDate")),
                "paymentDate": _safe_str(e.get("paymentDate")),
                "declarationDate": _safe_str(e.get("declarationDate")),
            }
        )
    return result


def _sanitise_ipo(entries: list[dict]) -> list[dict[str, Any]]:
    """Normalise IPO calendar entries.

    Typical FMP fields: date, company, symbol, exchange, actions,
    priceRange, shares, marketCap.
    """
    result: list[dict[str, Any]] = []
    for e in entries:
        result.append(
            {
                "date": _safe_str(e.get("date")),
                "company": _safe_str(e.get("company")),
                "symbol": _safe_str(e.get("symbol")),
                "exchange": _safe_str(e.get("exchange")),
                "actions": _safe_str(e.get("actions")),
                "priceRange": _safe_str(e.get("priceRange")),
                "shares": _safe_float(e.get("shares")),
                "marketCap": _safe_float(e.get("marketCap")),
            }
        )
    return result


def _sanitise_economic(entries: list[dict]) -> list[dict[str, Any]]:
    """Normalise economic calendar entries.

    Typical FMP fields: date, event, country, actual, previous,
    consensus, impact.
    """
    result: list[dict[str, Any]] = []
    for e in entries:
        result.append(
            {
                "date": _safe_str(e.get("date")),
                "event": _safe_str(e.get("event")),
                "country": _safe_str(e.get("country"), "US"),
                "actual": _safe_float(e.get("actual")) if e.get("actual") is not None else None,
                "previous": _safe_float(e.get("previous"))
                if e.get("previous") is not None
                else None,
                "consensus": (
                    _safe_float(e.get("consensus")) if e.get("consensus") is not None else None
                ),
                "impact": _safe_str(e.get("impact")),
            }
        )
    return result


# ── Endpoints ────────────────────────────────────────────────────────────────


@router.get("/calendars/earnings", response_model=dict[str, Any])
@limiter.limit("30/minute")
async def get_earnings_calendar(
    request: Request,
    from_date: str | None = Query(None, alias="from", description="Start date (YYYY-MM-DD)"),
    to_date: str | None = Query(None, alias="to", description="End date (YYYY-MM-DD)"),
    symbol: str | None = Query(None, description="Filter by ticker symbol"),
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Return upcoming earnings releases.

    Supports optional date-range and symbol filters. Cached for 5 minutes.
    """
    key = TTLCache.make_key("earnings", from_date=from_date, to_date=to_date, symbol=symbol)
    cached = _cache.get(key)
    if cached is not None:
        return cached

    try:
        raw = _fmp.get_earnings_calendar(from_date=from_date, to_date=to_date, symbol=symbol)
        entries = _sanitise_earnings(raw)
        result: dict[str, Any] = {"earnings": entries, "count": len(entries)}
        _cache.set(key, result)
        return result
    except Exception:
        logger.exception("Error fetching earnings calendar")
        raise HTTPException(status_code=500, detail="Failed to fetch earnings calendar")


@router.get("/calendars/dividends", response_model=dict[str, Any])
@limiter.limit("30/minute")
async def get_dividend_calendar(
    request: Request,
    from_date: str | None = Query(None, alias="from", description="Start date (YYYY-MM-DD)"),
    to_date: str | None = Query(None, alias="to", description="End date (YYYY-MM-DD)"),
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Return upcoming dividend dates.

    Supports optional date-range filter. Cached for 5 minutes.
    """
    key = TTLCache.make_key("dividends", from_date=from_date, to_date=to_date)
    cached = _cache.get(key)
    if cached is not None:
        return cached

    try:
        raw = _fmp.get_dividend_calendar(from_date=from_date, to_date=to_date)
        entries = _sanitise_dividends(raw)
        result: dict[str, Any] = {"dividends": entries, "count": len(entries)}
        _cache.set(key, result)
        return result
    except Exception:
        logger.exception("Error fetching dividend calendar")
        raise HTTPException(status_code=500, detail="Failed to fetch dividend calendar")


@router.get("/calendars/ipo", response_model=dict[str, Any])
@limiter.limit("30/minute")
async def get_ipo_calendar(
    request: Request,
    from_date: str | None = Query(None, alias="from", description="Start date (YYYY-MM-DD)"),
    to_date: str | None = Query(None, alias="to", description="End date (YYYY-MM-DD)"),
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Return upcoming IPO filings.

    Supports optional date-range filter. Cached for 5 minutes.
    """
    key = TTLCache.make_key("ipo", from_date=from_date, to_date=to_date)
    cached = _cache.get(key)
    if cached is not None:
        return cached

    try:
        raw = _fmp.get_ipo_calendar(from_date=from_date, to_date=to_date)
        entries = _sanitise_ipo(raw)
        result: dict[str, Any] = {"ipos": entries, "count": len(entries)}
        _cache.set(key, result)
        return result
    except Exception:
        logger.exception("Error fetching IPO calendar")
        raise HTTPException(status_code=500, detail="Failed to fetch IPO calendar")


@router.get("/calendars/economic", response_model=dict[str, Any])
@limiter.limit("30/minute")
async def get_economic_calendar(
    request: Request,
    from_date: str | None = Query(None, alias="from", description="Start date (YYYY-MM-DD)"),
    to_date: str | None = Query(None, alias="to", description="End date (YYYY-MM-DD)"),
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Return economic events (FOMC, CPI, jobs, etc.).

    Supports optional date-range filter. Cached for 5 minutes.
    """
    key = TTLCache.make_key("economic", from_date=from_date, to_date=to_date)
    cached = _cache.get(key)
    if cached is not None:
        return cached

    try:
        raw = _fmp.get_economic_calendar(from_date=from_date, to_date=to_date)
        entries = _sanitise_economic(raw)
        result: dict[str, Any] = {"events": entries, "count": len(entries)}
        _cache.set(key, result)
        return result
    except Exception:
        logger.exception("Error fetching economic calendar")
        raise HTTPException(status_code=500, detail="Failed to fetch economic calendar")
