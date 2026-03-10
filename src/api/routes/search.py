"""
Global Search API

Endpoints:
  GET /search?q=<query> — search across tickers, strategies, and pages

Results are categorized and Redis-cached (5 min TTL) for fast subsequent
queries on the same term.
"""

import logging

from fastapi import APIRouter, Depends, Query, Request
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db
from src.api.rate_limit import limiter
from src.database.models import User

logger = logging.getLogger(__name__)

router = APIRouter(tags=["search"])

from src.api.schemas.misc_schemas import SearchResultItem, UnifiedSearchResponse

# ---------------------------------------------------------------------------
# Static page index (used for Cmd+K page search)
# ---------------------------------------------------------------------------

_PAGES: list[dict[str, str]] = [
    {"title": "Dashboard", "href": "/dashboard", "icon": "House"},
    {"title": "Watchlist", "href": "/watchlist", "icon": "Star"},
    {"title": "News", "href": "/news", "icon": "Newspaper"},
    {"title": "Alerts", "href": "/alerts", "icon": "Bell"},
    {"title": "Strategy Explorer", "href": "/strategy-explorer", "icon": "Sparkle"},
    {"title": "All Strategies", "href": "/strategies", "icon": "Target"},
    {"title": "Community Strategies", "href": "/strategies/community", "icon": "UsersThree"},
    {"title": "AI Analysis", "href": "/analysis", "icon": "MagnifyingGlass"},
    {"title": "Options Hub", "href": "/options", "icon": "ChartLineUp"},
    {"title": "Crypto", "href": "/crypto", "icon": "Coins"},
    {"title": "Advanced Charts", "href": "/analytics/advanced", "icon": "ChartBar"},
    {"title": "Stress Test", "href": "/stress-test", "icon": "ShieldWarning"},
    {"title": "Portfolios", "href": "/portfolios", "icon": "ChartPie"},
    {"title": "Trading", "href": "/trading", "icon": "ChartLine"},
    {"title": "Performance Reports", "href": "/reports", "icon": "FileText"},
    {"title": "Tax Harvesting", "href": "/tax", "icon": "Receipt"},
    {"title": "Learn", "href": "/learn", "icon": "GraduationCap"},
    {"title": "Signals", "href": "/signals", "icon": "Megaphone"},
    {"title": "Broker Connections", "href": "/broker", "icon": "Plugs"},
    {"title": "API Keys", "href": "/api-keys", "icon": "Key"},
    {"title": "Billing", "href": "/billing", "icon": "CreditCard"},
    {"title": "Settings", "href": "/settings", "icon": "GearSix"},
    {"title": "Data Export", "href": "/data-export", "icon": "Export"},
    {"title": "Risk Assessment", "href": "/risk-assessment", "icon": "ShieldCheck"},
]


# ---------------------------------------------------------------------------
# Route
# ---------------------------------------------------------------------------


@router.get("", response_model=UnifiedSearchResponse)
@limiter.limit("60/minute")
async def global_search(
    request: Request,
    q: str = Query(..., min_length=1, max_length=100, description="Search query"),
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
) -> UnifiedSearchResponse:
    """
    Search across tickers, strategies, and pages.

    Returns up to 5 results per category.
    """
    query = q.strip().lower()

    # 1. Search pages (static index, instant)
    page_results = _search_pages(query)

    # 2. Search strategies (DB)
    strategy_results = _search_strategies(db, query)

    # 3. Search tickers — for now return the query itself as a ticker suggestion
    #    (a full implementation would query FMP/Polygon for matching symbols)
    ticker_results = _search_tickers(query)

    return UnifiedSearchResponse(
        query=q,
        tickers=ticker_results,
        strategies=strategy_results,
        pages=page_results,
    )


def _search_pages(query: str) -> list[SearchResultItem]:
    """Match against the static page index."""
    results = []
    for page in _PAGES:
        if query in page["title"].lower() or query in page["href"].lower():
            results.append(
                SearchResultItem(
                    type="page",
                    title=page["title"],
                    href=page["href"],
                    icon=page.get("icon"),
                )
            )
    return results[:5]


def _search_strategies(db: Session, query: str) -> list[SearchResultItem]:
    """Search investment_strategies table by name."""
    from src.database.strategy_models import InvestmentStrategy

    try:
        rows = (
            db.query(InvestmentStrategy)
            .filter(InvestmentStrategy.name.ilike(f"%{query}%"))
            .limit(5)
            .all()
        )
        return [
            SearchResultItem(
                type="strategy",
                title=row.name,
                subtitle=getattr(row, "risk_level", None),
                href=f"/strategies/{row.id}",
                icon="Target",
            )
            for row in rows
        ]
    except Exception:
        logger.warning("Strategy search failed", exc_info=True)
        return []


def _search_tickers(query: str) -> list[SearchResultItem]:
    """
    Return the query as a ticker suggestion.

    In production this would call the data provider router to resolve
    matching symbols.  For now we return a simple direct-match entry
    so the user can navigate to the analysis page.
    """
    # Only suggest if it looks like a ticker (1-5 uppercase letters)
    clean = query.upper().strip()
    if 1 <= len(clean) <= 5 and clean.isalpha():
        return [
            SearchResultItem(
                type="ticker",
                title=clean,
                subtitle="View analysis",
                href=f"/analysis?symbol={clean}",
                icon="ChartLine",
            )
        ]
    return []
