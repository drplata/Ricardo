"""
SEC EDGAR Data API Routes

Endpoints for accessing SEC filing data, insider transactions,
key financials, and insider sentiment analysis.

Endpoints:
    GET  /sec/{ticker}/filings              – Recent SEC filings
    GET  /sec/{ticker}/insider-transactions  – Insider transactions (Form 4)
    GET  /sec/{ticker}/financials            – Key financials from XBRL
    GET  /sec/{ticker}/sentiment             – Insider trading sentiment
"""

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from src.api.dependencies import get_current_user
from src.api.rate_limit import limiter
from src.core.memory_cache import TTLCache
from src.tools.sec_edgar import FilingType, SECEdgarClient

logger = logging.getLogger(__name__)

router = APIRouter()

# Module-level client (stateless, safe to reuse)
_client = SECEdgarClient()

# Thread-safe in-memory cache with TTL and max-size eviction
_cache = TTLCache(max_size=256, default_ttl=300)


# ── Endpoints ───────────────────────────────────────────────────────────────


@router.get("/sec/{ticker}/filings", response_model=dict[str, Any])
@limiter.limit("20/minute")
async def get_filings(
    request: Request,
    ticker: str,
    filing_type: str | None = Query(None, description="SEC filing type (e.g. 10-K, 10-Q, 8-K)"),
    count: int = Query(10, ge=1, le=100, description="Number of filings to return"),
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Return recent SEC filings for a given ticker.

    Wraps ``SECEdgarClient.get_company_filings`` and serialises the
    resulting ``SECFiling`` dataclass instances to dicts.
    """
    key = TTLCache.make_key(
        "sec", endpoint="filings", ticker=ticker.upper(), filing_type=filing_type, count=count
    )
    cached = _cache.get(key)
    if cached is not None:
        return cached

    try:
        filing_types = None
        if filing_type:
            try:
                filing_types = [FilingType(filing_type)]
            except ValueError:
                raise HTTPException(
                    status_code=400,
                    detail=f"Unknown filing type: {filing_type}. "
                    f"Valid types: {[ft.value for ft in FilingType]}",
                )

        filings = _client.get_company_filings(ticker=ticker, filing_types=filing_types, limit=count)
        result = {
            "ticker": ticker.upper(),
            "count": len(filings),
            "filings": [
                {
                    "ticker": f.ticker,
                    "cik": f.cik,
                    "company_name": f.company_name,
                    "filing_type": f.filing_type,
                    "filing_date": f.filing_date.isoformat(),
                    "accession_number": f.accession_number,
                    "document_url": f.document_url,
                    "description": f.description,
                }
                for f in filings
            ],
        }
        _cache.set(key, result)
        return result
    except HTTPException:
        raise
    except Exception:
        logger.exception("Error fetching filings for %s", ticker)
        raise HTTPException(status_code=500, detail="Failed to fetch filings")


@router.get("/sec/{ticker}/insider-transactions", response_model=dict[str, Any])
@limiter.limit("20/minute")
async def get_insider_transactions(
    request: Request,
    ticker: str,
    months: int = Query(6, ge=1, le=24, description="Months of history to retrieve"),
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Return insider transactions (Form 4) for a ticker.

    Wraps ``SECEdgarClient.get_insider_transactions``.  The ``months``
    query param is converted to ``days_back`` internally.
    """
    days_back = months * 30
    key = TTLCache.make_key(
        "sec", endpoint="insider_tx", ticker=ticker.upper(), days_back=days_back
    )
    cached = _cache.get(key)
    if cached is not None:
        return cached

    try:
        transactions = _client.get_insider_transactions(ticker=ticker, days_back=days_back)
        result = {
            "ticker": ticker.upper(),
            "months": months,
            "count": len(transactions),
            "transactions": [
                {
                    "insider_name": t.insider_name,
                    "title": t.insider_title,  # alias for frontend
                    "insider_title": t.insider_title,
                    "date": t.transaction_date.isoformat(),  # alias for frontend
                    "transaction_date": t.transaction_date.isoformat(),
                    "transaction_type": t.transaction_type,
                    "shares": t.shares,
                    "price_per_share": t.price,  # alias for frontend
                    "price": t.price,
                    "total_value": (t.shares or 0) * (t.price or 0),
                    "shares_owned_after": t.shares_owned_after,
                    "ownership_type": "Direct" if t.is_direct else "Indirect",
                    "is_direct": t.is_direct,
                    "filing_date": t.filing_date.isoformat() if t.filing_date else None,
                }
                for t in transactions
            ],
        }
        _cache.set(key, result)
        return result
    except Exception:
        logger.exception("Error fetching insider transactions for %s", ticker)
        raise HTTPException(status_code=500, detail="Failed to fetch insider transactions")


@router.get("/sec/{ticker}/financials", response_model=dict[str, Any])
@limiter.limit("20/minute")
async def get_key_financials(
    request: Request,
    ticker: str,
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Return key financial metrics extracted from SEC XBRL filings.

    Wraps ``SECEdgarClient.get_key_financials``.
    """
    key = TTLCache.make_key("sec", endpoint="financials", ticker=ticker.upper())
    cached = _cache.get(key)
    if cached is not None:
        return cached

    try:
        financials = _client.get_key_financials(ticker=ticker)
        result = {
            "ticker": ticker.upper(),
            "financials": financials,
        }
        _cache.set(key, result)
        return result
    except Exception:
        logger.exception("Error fetching financials for %s", ticker)
        raise HTTPException(status_code=500, detail="Failed to fetch financials")


@router.get("/sec/{ticker}/sentiment", response_model=dict[str, Any])
@limiter.limit("20/minute")
async def get_insider_sentiment(
    request: Request,
    ticker: str,
    days: int = Query(90, ge=1, le=365, description="Number of days to analyse"),
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Analyse insider-trading sentiment for a ticker.

    Wraps ``SECEdgarClient.get_insider_sentiment`` which aggregates
    Form 4 buy/sell activity into a sentiment score.
    """
    key = TTLCache.make_key("sec", endpoint="sentiment", ticker=ticker.upper(), days=days)
    cached = _cache.get(key)
    if cached is not None:
        return cached

    try:
        sentiment = _client.get_insider_sentiment(ticker=ticker, days=days)
        _cache.set(key, sentiment)
        return sentiment
    except Exception:
        logger.exception("Error analysing sentiment for %s", ticker)
        raise HTTPException(status_code=500, detail="Failed to analyse sentiment")
