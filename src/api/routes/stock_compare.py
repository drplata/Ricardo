"""
Stock Comparison API Routes

Side-by-side comparison of 2-5 stocks with company profiles, key metrics,
and normalized historical price data for overlay charts.

Endpoints:
    GET  /market/compare  – Compare multiple stocks (profiles + metrics + prices)
"""

import asyncio
import logging
from datetime import UTC, datetime, timedelta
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

# Module-level FMP client — shares API key across requests
_fmp = FMPClient(api_key=config.FMP_API_KEY or "")

# Thread-safe in-memory cache — 5 min TTL for comparison data
_cache = TTLCache(max_size=64, default_ttl=300)


# ── Period → date range mapping ──────────────────────────────────────────────

_PERIOD_DAYS: dict[str, int] = {
    "1M": 30,
    "3M": 90,
    "6M": 180,
    "1Y": 365,
    "2Y": 730,
    "5Y": 1825,
}


def _period_to_dates(period: str) -> tuple[str, str]:
    """Convert a period label (e.g. '1Y') to (from_date, to_date) strings."""
    days = _PERIOD_DAYS.get(period.upper(), 365)
    to_dt = datetime.now(UTC)
    from_dt = to_dt - timedelta(days=days)
    return from_dt.strftime("%Y-%m-%d"), to_dt.strftime("%Y-%m-%d")


# ── Sanitisation helpers (imported from src.utils.sanitizers) ─────────────────


def _extract_profile(raw: dict | None) -> dict[str, Any]:
    """Extract relevant profile fields with safe defaults."""
    if raw is None:
        return {}
    return {
        "symbol": _safe_str(raw.get("symbol")),
        "companyName": _safe_str(raw.get("companyName")),
        "sector": _safe_str(raw.get("sector")),
        "industry": _safe_str(raw.get("industry")),
        "country": _safe_str(raw.get("country")),
        "exchange": _safe_str(raw.get("exchangeShortName", raw.get("exchange"))),
        "mktCap": _safe_float(raw.get("mktCap")),
        "price": _safe_float(raw.get("price")),
        "beta": _safe_float(raw.get("beta")),
        "volAvg": _safe_float(raw.get("volAvg")),
        "description": _safe_str(raw.get("description"))[:300],
        "image": _safe_str(raw.get("image")),
    }


def _extract_metrics(raw_list: list[dict]) -> dict[str, Any]:
    """Extract the most recent annual key-metrics snapshot."""
    if not raw_list:
        return {}
    m = raw_list[0]  # Most recent period
    return {
        "peRatio": _safe_float(m.get("peRatio")),
        "pbRatio": _safe_float(m.get("pbRatio")),
        "debtToEquity": _safe_float(m.get("debtToEquity")),
        "currentRatio": _safe_float(m.get("currentRatio")),
        "roe": _safe_float(m.get("roe")),
        "dividendYield": _safe_float(m.get("dividendYield")),
        "revenuePerShare": _safe_float(m.get("revenuePerShare")),
        "netIncomePerShare": _safe_float(m.get("netIncomePerShare")),
        "freeCashFlowPerShare": _safe_float(m.get("freeCashFlowPerShare")),
        "earningsYield": _safe_float(m.get("earningsYield")),
        "evToEBITDA": _safe_float(m.get("enterpriseValueOverEBITDA", m.get("evToEBITDA"))),
        "priceToSalesRatio": _safe_float(m.get("priceToSalesRatio")),
        "marketCap": _safe_float(m.get("marketCap")),
        "period": _safe_str(m.get("date", m.get("period"))),
    }


def _normalise_prices(
    histories: dict[str, list[dict]],
) -> dict[str, list[dict[str, Any]]]:
    """Normalise price series to base=100 for overlay charting.

    Each series is reindexed so the *first* available close becomes 100,
    allowing direct visual comparison of percentage moves regardless of
    the actual share price.
    """
    result: dict[str, list[dict[str, Any]]] = {}
    for symbol, prices in histories.items():
        if not prices:
            result[symbol] = []
            continue

        # FMP returns newest-first; reverse to chronological order
        sorted_prices = sorted(prices, key=lambda p: p.get("date", ""))
        base_close = _safe_float(sorted_prices[0].get("close"), default=1.0)
        if base_close == 0:
            base_close = 1.0

        normalised: list[dict[str, Any]] = []
        for p in sorted_prices:
            close = _safe_float(p.get("close"))
            normalised.append(
                {
                    "date": _safe_str(p.get("date")),
                    "close": round(close, 2),
                    "normalised": round((close / base_close) * 100, 2),
                    "volume": _safe_float(p.get("volume")),
                }
            )
        result[symbol] = normalised
    return result


# ── Async data fetchers ──────────────────────────────────────────────────────


async def _fetch_profile(symbol: str) -> tuple[str, dict]:
    """Fetch a single company profile in a thread executor."""
    loop = asyncio.get_event_loop()
    raw = await loop.run_in_executor(None, _fmp.get_profile, symbol)
    return symbol, _extract_profile(raw)


async def _fetch_metrics(symbol: str) -> tuple[str, dict]:
    """Fetch key metrics for a single symbol."""
    loop = asyncio.get_event_loop()
    raw = await loop.run_in_executor(
        None, lambda: _fmp.get_key_metrics(symbol, period="annual", limit=1)
    )
    return symbol, _extract_metrics(raw)


async def _fetch_prices(symbol: str, from_date: str, to_date: str) -> tuple[str, list[dict]]:
    """Fetch historical prices for a single symbol."""
    loop = asyncio.get_event_loop()
    raw = await loop.run_in_executor(
        None,
        lambda: _fmp.get_historical_prices(symbol, from_date=from_date, to_date=to_date),
    )
    return symbol, raw or []


# ── Route ────────────────────────────────────────────────────────────────────


@router.get("/market/compare", response_model=dict[str, Any])
@limiter.limit("30/minute")
async def compare_stocks(
    request: Request,
    symbols: str = Query(
        ...,
        description="Comma-separated list of 2-5 ticker symbols (e.g. AAPL,MSFT,GOOGL)",
        min_length=2,
    ),
    period: str = Query(
        "1Y",
        description="Historical price period: 1M, 3M, 6M, 1Y, 2Y, 5Y",
    ),
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Compare 2-5 stocks side-by-side.

    Returns company profiles, key financial metrics, and normalised
    historical prices (base=100) for overlay charting.
    """
    # Parse and validate symbols
    sym_list = [s.strip().upper() for s in symbols.split(",") if s.strip()]
    sym_list = list(dict.fromkeys(sym_list))  # deduplicate preserving order

    if len(sym_list) < 2:
        raise HTTPException(
            status_code=400,
            detail="At least 2 symbols are required for comparison.",
        )
    if len(sym_list) > 5:
        raise HTTPException(
            status_code=400,
            detail="Maximum 5 symbols allowed for comparison.",
        )

    # Validate period
    period_upper = period.upper()
    if period_upper not in _PERIOD_DAYS:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid period '{period}'. Choose from: {', '.join(_PERIOD_DAYS)}",
        )

    # Check cache
    key = TTLCache.make_key("compare", symbols=",".join(sym_list), period=period_upper)
    cached = _cache.get(key)
    if cached is not None:
        return cached

    from_date, to_date = _period_to_dates(period_upper)

    try:
        # Parallel fetch: profiles + metrics + prices for all symbols
        profile_tasks = [_fetch_profile(s) for s in sym_list]
        metrics_tasks = [_fetch_metrics(s) for s in sym_list]
        price_tasks = [_fetch_prices(s, from_date, to_date) for s in sym_list]

        all_results = await asyncio.gather(
            *profile_tasks,
            *metrics_tasks,
            *price_tasks,
            return_exceptions=True,
        )

        n = len(sym_list)
        profile_results = all_results[:n]
        metrics_results = all_results[n : 2 * n]
        price_results = all_results[2 * n :]

        # Build profiles dict
        profiles: dict[str, dict] = {}
        for res in profile_results:
            if isinstance(res, Exception):
                logger.warning("Profile fetch error: %s", res)
                continue
            sym, data = res
            profiles[sym] = data

        # Build metrics dict
        metrics: dict[str, dict] = {}
        for res in metrics_results:
            if isinstance(res, Exception):
                logger.warning("Metrics fetch error: %s", res)
                continue
            sym, data = res
            metrics[sym] = data

        # Build raw prices dict, then normalise
        raw_prices: dict[str, list[dict]] = {}
        for res in price_results:
            if isinstance(res, Exception):
                logger.warning("Price fetch error: %s", res)
                continue
            sym, data = res
            raw_prices[sym] = data

        normalised = _normalise_prices(raw_prices)

        # Build per-stock comparison objects
        stocks: list[dict[str, Any]] = []
        for sym in sym_list:
            profile = profiles.get(sym, {})
            metric = metrics.get(sym, {})
            price_data = normalised.get(sym, [])

            # Calculate price change over the period
            pct_change = 0.0
            if len(price_data) >= 2:
                first = _safe_float(price_data[0].get("close"), 1)
                last = _safe_float(price_data[-1].get("close"), 1)
                if first > 0:
                    pct_change = round(((last - first) / first) * 100, 2)

            stocks.append(
                {
                    "symbol": sym,
                    "profile": profile,
                    "metrics": metric,
                    "prices": price_data,
                    "periodReturn": pct_change,
                }
            )

        result: dict[str, Any] = {
            "symbols": sym_list,
            "period": period_upper,
            "from_date": from_date,
            "to_date": to_date,
            "stocks": stocks,
            "count": len(stocks),
        }

        _cache.set(key, result)
        return result

    except Exception:
        logger.exception("Error comparing stocks: %s", sym_list)
        raise HTTPException(status_code=500, detail="Failed to compare stocks")
