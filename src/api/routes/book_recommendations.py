"""
Strategy Book Recommendation API Routes (§2 Affiliate Links)

Endpoints for viewing/managing book recommendations per strategy,
and tracking affiliate link clicks.
"""

import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.api.dependencies import get_db, require_admin
from src.api.rate_limit import limiter
from src.api.schemas import MessageResponse
from src.database.custom_strategy_models import StrategyBookRecommendation
from src.database.models import User

logger = logging.getLogger(__name__)
router = APIRouter()


# ============================================================================ #
#  Schemas                                                                      #
# ============================================================================ #


class BookCreate(BaseModel):
    title: str = Field(..., max_length=200)
    author: str = Field(..., max_length=100)
    description: str | None = Field(None, max_length=500)
    cover_image_url: str | None = None
    amazon_affiliate_url: str = Field(..., max_length=500)
    amazon_asin: str | None = Field(None, max_length=20)
    display_order: int = Field(1, ge=1, le=3)


class BookUpdate(BaseModel):
    title: str | None = Field(None, max_length=200)
    author: str | None = Field(None, max_length=100)
    description: str | None = Field(None, max_length=500)
    cover_image_url: str | None = None
    amazon_affiliate_url: str | None = Field(None, max_length=500)
    amazon_asin: str | None = Field(None, max_length=20)
    display_order: int | None = Field(None, ge=1, le=3)
    is_active: bool | None = None


# ============================================================================ #
#  Helpers                                                                      #
# ============================================================================ #


def _serialize_book(b: StrategyBookRecommendation) -> dict:
    return {
        "id": b.id,
        "strategy_id": b.strategy_id,
        "strategy_type": b.strategy_type,
        "title": b.title,
        "author": b.author,
        "description": b.description,
        "cover_image_url": b.cover_image_url,
        "amazon_affiliate_url": b.amazon_affiliate_url,
        "amazon_asin": b.amazon_asin,
        "display_order": b.display_order,
        "is_active": b.is_active,
        "click_count": b.click_count,
    }


# ============================================================================ #
#  Public — Get books for a strategy                                            #
# ============================================================================ #


@router.get("/strategies/{strategy_id}/books", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_strategy_books(
    request: Request,
    strategy_id: int,
    strategy_type: str = "system",
    db: Session = Depends(get_db),
):
    """Get book recommendations for a strategy."""
    books = (
        db.query(StrategyBookRecommendation)
        .filter(
            StrategyBookRecommendation.strategy_id == strategy_id,
            StrategyBookRecommendation.strategy_type == strategy_type,
            StrategyBookRecommendation.is_active.is_(True),
        )
        .order_by(StrategyBookRecommendation.display_order)
        .all()
    )
    return {"books": [_serialize_book(b) for b in books], "total": len(books)}


@router.post("/strategies/{strategy_id}/books/{book_id}/click", response_model=dict[str, Any])
@limiter.limit("20/minute")
def track_book_click(
    request: Request, strategy_id: int, book_id: int, db: Session = Depends(get_db)
):
    """Track an affiliate link click."""
    book = (
        db.query(StrategyBookRecommendation)
        .filter(
            StrategyBookRecommendation.id == book_id,
            StrategyBookRecommendation.strategy_id == strategy_id,
        )
        .first()
    )
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")
    book.click_count = (book.click_count or 0) + 1
    db.commit()
    return {"message": "Click tracked", "click_count": book.click_count}


# ============================================================================ #
#  Admin — Manage books                                                         #
# ============================================================================ #


@router.post(
    "/admin/strategies/{strategy_id}/books",
    status_code=status.HTTP_201_CREATED,
    response_model=dict[str, Any],
)
@limiter.limit("20/minute")
def add_book(
    request: Request,
    strategy_id: int,
    payload: BookCreate,
    strategy_type: str = "system",
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Add a book recommendation to a strategy (admin)."""

    # Check max 3 per strategy+type
    count = (
        db.query(StrategyBookRecommendation)
        .filter(
            StrategyBookRecommendation.strategy_id == strategy_id,
            StrategyBookRecommendation.strategy_type == strategy_type,
            StrategyBookRecommendation.is_active.is_(True),
        )
        .count()
    )
    if count >= 3:
        raise HTTPException(status_code=400, detail="Max 3 books per strategy")

    book = StrategyBookRecommendation(
        strategy_id=strategy_id,
        strategy_type=strategy_type,
        title=payload.title,
        author=payload.author,
        description=payload.description,
        cover_image_url=payload.cover_image_url,
        amazon_affiliate_url=payload.amazon_affiliate_url,
        amazon_asin=payload.amazon_asin,
        display_order=payload.display_order,
        created_by=current_user.id,
    )
    db.add(book)
    db.commit()
    db.refresh(book)
    return _serialize_book(book)


@router.patch("/admin/strategies/{strategy_id}/books/{book_id}", response_model=dict[str, Any])
@limiter.limit("20/minute")
def update_book(
    request: Request,
    strategy_id: int,
    book_id: int,
    payload: BookUpdate,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Update a book recommendation (admin)."""

    book = (
        db.query(StrategyBookRecommendation)
        .filter(
            StrategyBookRecommendation.id == book_id,
            StrategyBookRecommendation.strategy_id == strategy_id,
        )
        .first()
    )
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")

    for field in (
        "title",
        "author",
        "description",
        "cover_image_url",
        "amazon_affiliate_url",
        "amazon_asin",
        "display_order",
        "is_active",
    ):
        val = getattr(payload, field, None)
        if val is not None:
            setattr(book, field, val)

    book.updated_at = datetime.now(UTC)
    db.commit()
    db.refresh(book)
    return _serialize_book(book)


@router.delete(
    "/admin/strategies/{strategy_id}/books/{book_id}",
    response_model=MessageResponse,
)
@limiter.limit("20/minute")
def delete_book(
    request: Request,
    strategy_id: int,
    book_id: int,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
):
    """Remove a book recommendation (admin)."""

    book = (
        db.query(StrategyBookRecommendation)
        .filter(
            StrategyBookRecommendation.id == book_id,
            StrategyBookRecommendation.strategy_id == strategy_id,
        )
        .first()
    )
    if not book:
        raise HTTPException(status_code=404, detail="Book not found")

    db.delete(book)
    db.commit()
    return {"message": "Successfully deleted book recommendation"}
