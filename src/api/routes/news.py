"""
News & AI Signal API Routes (§10 Stock News & AI Signal Discovery)

7 endpoints for news fetching, AI signal generation, sentiment comparison,
and user alert management.
"""

import asyncio
import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db
from src.api.schemas import MessageResponse
from src.database.models import User
from src.database.news_models import NewsAlert

logger = logging.getLogger(__name__)
router = APIRouter()


# ── Schemas ──────────────────────────────────────────────────────────────────


class AlertCreateIn(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=10)
    alert_type: str = Field("strong_signal", pattern="^(strong_signal|divergence|any_signal)$")


class CompareIn(BaseModel):
    sentiment_score: float = Field(..., ge=-1, le=1)


# ── News Fetching ────────────────────────────────────────────────────────────


@router.get("/news/{ticker}", response_model=dict[str, Any])
def get_stock_news(
    ticker: str,
    limit: int = Query(20, ge=1, le=50),
    days: int = Query(7, ge=1, le=30),
    current_user: User = Depends(get_current_user),
):
    """Get recent news articles for a stock with sentiment tags."""
    from src.services.news_service import get_news_aggregator, get_news_analyzer

    aggregator = get_news_aggregator()
    analyzer = get_news_analyzer()

    try:
        articles = aggregator.fetch_company_news(ticker.upper())
        processed = analyzer.process_articles(articles)
        processed = processed[:limit]
        return {
            "ticker": ticker.upper(),
            "count": len(processed),
            "articles": [a.to_dict() for a in processed],
        }
    except Exception:
        logger.exception(f"News fetch error for {ticker}")
        raise HTTPException(status_code=500, detail="News service temporarily unavailable")


# ── AI Signal ────────────────────────────────────────────────────────────────


@router.post("/news/{ticker}/signal", response_model=dict[str, Any])
async def generate_ai_signal(
    ticker: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Generate AI buy/sell/hold signal from recent news."""
    from src.services.news_service import get_news_aggregator, get_news_analyzer
    from src.services.news_signal_service import NewsSignalAnalyzer

    aggregator = get_news_aggregator()
    analyzer_legacy = get_news_analyzer()
    signal_analyzer = NewsSignalAnalyzer(db)

    try:
        # Wrap sync news fetching in thread pool to avoid blocking event loop
        articles = await asyncio.to_thread(aggregator.fetch_company_news, ticker.upper())
        processed = await asyncio.to_thread(analyzer_legacy.process_articles, articles)
        article_dicts = [a.to_dict() for a in processed]

        result = await signal_analyzer.analyze_news_signal(ticker.upper(), article_dicts)
        db.commit()
        return result
    except Exception:
        db.rollback()
        logger.exception(f"Signal generation error for {ticker}")
        raise HTTPException(
            status_code=500, detail="Signal generation service temporarily unavailable"
        )


@router.get("/news/{ticker}/signal", response_model=dict[str, Any])
def get_cached_signal(
    ticker: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Get cached AI signal if available (free — 0 credits)."""
    from src.services.news_signal_service import NewsSignalAnalyzer

    signal_analyzer = NewsSignalAnalyzer(db)
    cached = signal_analyzer.get_cached_signal(ticker.upper())
    if not cached:
        return {"ticker": ticker.upper(), "cached": False, "signal": None}
    return cached


# ── Sentiment Comparison ─────────────────────────────────────────────────────


@router.post("/news/{ticker}/compare", response_model=dict[str, Any])
def compare_with_sentiment(
    ticker: str,
    body: CompareIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Compare news AI signal with existing sentiment analysis score."""
    from src.services.news_signal_service import NewsSignalAnalyzer

    signal_analyzer = NewsSignalAnalyzer(db)
    cached = signal_analyzer.get_cached_signal(ticker.upper())

    if not cached:
        raise HTTPException(
            status_code=404,
            detail="No cached signal. Generate one first via POST /news/{ticker}/signal",
        )

    comparison = signal_analyzer.compare_with_sentiment(
        ticker=ticker.upper(),
        news_signal=cached,
        sentiment_score=body.sentiment_score,
    )
    db.commit()
    return {"ticker": ticker.upper(), **comparison}


# ── Alerts ───────────────────────────────────────────────────────────────────


@router.post("/news/alerts", response_model=dict[str, Any])
def create_alert(
    body: AlertCreateIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Create a news signal alert subscription."""
    # Check if already subscribed
    existing = (
        db.query(NewsAlert)
        .filter(
            NewsAlert.user_id == current_user.id,
            NewsAlert.ticker == body.ticker.upper(),
            NewsAlert.alert_type == body.alert_type,
            NewsAlert.is_active.is_(True),
        )
        .first()
    )
    if existing:
        return {"message": "Alert already exists", "id": existing.id}

    alert = NewsAlert(
        user_id=current_user.id,
        ticker=body.ticker.upper(),
        alert_type=body.alert_type,
    )
    db.add(alert)
    db.commit()
    return {
        "message": "Alert created",
        "id": alert.id,
        "ticker": alert.ticker,
        "alert_type": alert.alert_type,
    }


@router.get("/news/alerts", response_model=dict[str, Any])
def list_alerts(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """List user's active news alerts."""
    alerts = (
        db.query(NewsAlert)
        .filter(NewsAlert.user_id == current_user.id, NewsAlert.is_active.is_(True))
        .order_by(NewsAlert.created_at.desc())
        .all()
    )
    return {
        "alerts": [
            {
                "id": a.id,
                "ticker": a.ticker,
                "alert_type": a.alert_type,
                "is_active": a.is_active,
                "last_triggered_at": a.last_triggered_at.isoformat()
                if a.last_triggered_at
                else None,
                "created_at": a.created_at.isoformat(),
            }
            for a in alerts
        ]
    }


@router.delete("/news/alerts/{alert_id}", response_model=MessageResponse)
def remove_alert(
    alert_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Remove a news alert."""
    alert = (
        db.query(NewsAlert)
        .filter(
            NewsAlert.id == alert_id,
            NewsAlert.user_id == current_user.id,
        )
        .first()
    )
    if not alert:
        raise HTTPException(status_code=404, detail="Alert not found")

    db.delete(alert)
    db.commit()
    return {"message": "Successfully deleted news alert"}
