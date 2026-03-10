"""
Community Investing Service (Phase L.2)

Business logic for:
- Strategy copying (L.2.2)
- Ratings & reviews (L.2.3)
- Performance tracking (L.2.1)
- Creator profiles (L.2.4)
- Leaderboard (L.2.5)
"""

import logging
from datetime import UTC, datetime

from sqlalchemy import func
from sqlalchemy.orm import Session, joinedload

from src.database.community_models import (
    StrategyPerformanceSnapshot,
    StrategyRating,
)
from src.database.custom_strategy_models import (
    CustomStrategy,
    StrategyKPISelection,
)
from src.database.models import User

logger = logging.getLogger(__name__)


# =========================================================================== #
#  L.2.2 — Copy Strategy                                                      #
# =========================================================================== #


def copy_strategy(
    source_strategy_id: int,
    current_user: User,
    db: Session,
) -> CustomStrategy:
    """Clone a published community strategy into the current user's strategies.

    Creates a new CustomStrategy with the same KPI selections,
    increments the source strategy's copy_count, and links via copied_from_id.
    """
    source = (
        db.query(CustomStrategy)
        .options(joinedload(CustomStrategy.kpi_selections).joinedload(StrategyKPISelection.kpi))
        .filter(
            CustomStrategy.id == source_strategy_id,
            CustomStrategy.is_published.is_(True),
            CustomStrategy.is_approved.is_(True),
            CustomStrategy.is_deleted.is_(False),
        )
        .first()
    )
    if not source:
        return None

    # Prevent copying own strategy
    if source.user_id == current_user.id:
        return "own_strategy"

    # Generate unique name
    base_name = f"{source.name} (Copy)"
    existing_names = {
        s.name
        for s in db.query(CustomStrategy.name)
        .filter(
            CustomStrategy.user_id == current_user.id,
            CustomStrategy.is_deleted.is_(False),
        )
        .all()
    }
    name = base_name
    counter = 2
    while name in existing_names:
        name = f"{source.name} (Copy {counter})"
        counter += 1

    # Build slug
    import re

    slug = re.sub(r"[^a-z0-9]+", "-", name.lower()).strip("-")

    clone = CustomStrategy(
        user_id=current_user.id,
        name=name,
        slug=slug,
        description=source.description,
        risk_level=source.risk_level,
        time_horizon=source.time_horizon,
        investment_category=source.investment_category,
        is_published=False,
        copied_from_id=source.id,
    )
    db.add(clone)
    db.flush()

    # Copy KPI selections
    for sel in source.kpi_selections:
        db.add(
            StrategyKPISelection(
                strategy_id=clone.id,
                kpi_id=sel.kpi_id,
                operator=sel.operator,
                threshold_value=sel.threshold_value,
                threshold_value_upper=sel.threshold_value_upper,
                priority=sel.priority,
            )
        )

    # Increment source copy_count and used_count
    source.copy_count = (source.copy_count or 0) + 1
    source.used_count = (source.used_count or 0) + 1

    db.commit()
    db.refresh(clone)
    logger.info(
        "Strategy %d copied to %d by user %d",
        source.id,
        clone.id,
        current_user.id,
    )
    return clone


# =========================================================================== #
#  L.2.3 — Ratings & Reviews                                                  #
# =========================================================================== #


def upsert_rating(
    strategy_id: int,
    user_id: int,
    stars: int,
    review_text: str | None,
    db: Session,
) -> StrategyRating:
    """Create or update a rating for a community strategy."""
    rating = (
        db.query(StrategyRating)
        .filter(
            StrategyRating.strategy_id == strategy_id,
            StrategyRating.user_id == user_id,
        )
        .first()
    )

    if rating:
        rating.stars = stars
        rating.review_text = review_text
        rating.updated_at = datetime.now(UTC)
    else:
        rating = StrategyRating(
            strategy_id=strategy_id,
            user_id=user_id,
            stars=stars,
            review_text=review_text,
        )
        db.add(rating)

    db.flush()

    # Recalculate aggregate on the strategy
    _refresh_rating_aggregates(strategy_id, db)

    db.commit()
    db.refresh(rating)
    return rating


def get_ratings(
    strategy_id: int,
    db: Session,
    limit: int = 50,
    offset: int = 0,
) -> tuple[list[dict], int]:
    """Get ratings for a strategy with author info."""
    query = (
        db.query(StrategyRating)
        .filter(StrategyRating.strategy_id == strategy_id)
        .order_by(StrategyRating.created_at.desc())
    )
    total = query.count()
    ratings = query.offset(offset).limit(limit).all()

    # Enrich with usernames
    user_ids = [r.user_id for r in ratings]
    users = {u.id: u for u in db.query(User).filter(User.id.in_(user_ids)).all()}

    results = []
    for r in ratings:
        user = users.get(r.user_id)
        results.append(
            {
                "id": r.id,
                "strategy_id": r.strategy_id,
                "user_id": r.user_id,
                "username": user.username if user else "Anonymous",
                "stars": r.stars,
                "review_text": r.review_text,
                "created_at": r.created_at.isoformat() if r.created_at else None,
                "updated_at": r.updated_at.isoformat() if r.updated_at else None,
            }
        )
    return results, total


def delete_rating(strategy_id: int, user_id: int, db: Session) -> bool:
    """Delete a user's rating for a strategy."""
    deleted = (
        db.query(StrategyRating)
        .filter(
            StrategyRating.strategy_id == strategy_id,
            StrategyRating.user_id == user_id,
        )
        .delete()
    )
    if deleted:
        _refresh_rating_aggregates(strategy_id, db)
        db.commit()
    return deleted > 0


def _refresh_rating_aggregates(strategy_id: int, db: Session) -> None:
    """Recalculate avg_rating and rating_count on the strategy."""
    result = (
        db.query(
            func.count(StrategyRating.id),
            func.avg(StrategyRating.stars),
        )
        .filter(StrategyRating.strategy_id == strategy_id)
        .first()
    )
    count, avg = result if result else (0, None)
    db.query(CustomStrategy).filter(CustomStrategy.id == strategy_id).update(
        {
            CustomStrategy.rating_count: count or 0,
            CustomStrategy.avg_rating: round(float(avg), 2) if avg else None,
        }
    )


# =========================================================================== #
#  L.2.1 — Performance Tracking helpers                                        #
# =========================================================================== #


def get_strategy_performance(
    strategy_id: int,
    db: Session,
    period: str = "ALL",
) -> dict:
    """Get performance data for a community strategy."""
    from datetime import timedelta

    query = db.query(StrategyPerformanceSnapshot).filter(
        StrategyPerformanceSnapshot.strategy_id == strategy_id
    )

    if period != "ALL":
        days = {"1M": 30, "3M": 90, "6M": 180, "1Y": 365}.get(period, 365)
        cutoff = datetime.now(UTC).date() - timedelta(days=days)
        query = query.filter(StrategyPerformanceSnapshot.snapshot_date >= cutoff)

    snapshots = query.order_by(StrategyPerformanceSnapshot.snapshot_date).all()

    if not snapshots:
        return {
            "strategy_id": strategy_id,
            "period": period,
            "snapshots": [],
            "total_return_pct": None,
            "sharpe_ratio": None,
            "max_drawdown_pct": None,
        }

    latest = snapshots[-1]
    return {
        "strategy_id": strategy_id,
        "period": period,
        "snapshots": [
            {
                "date": s.snapshot_date.isoformat(),
                "cumulative_return_pct": s.cumulative_return_pct,
                "daily_return_pct": s.daily_return_pct,
                "portfolio_value": s.portfolio_value,
            }
            for s in snapshots
        ],
        "total_return_pct": latest.cumulative_return_pct,
        "sharpe_ratio": latest.sharpe_ratio,
        "max_drawdown_pct": latest.max_drawdown_pct,
    }


# =========================================================================== #
#  L.2.4 — Creator Profiles                                                    #
# =========================================================================== #


def get_creator_profile(username: str, db: Session) -> dict | None:
    """Get a creator's public profile with published strategies and stats."""
    user = db.query(User).filter(User.username == username).first()
    if not user:
        return None

    strategies = (
        db.query(CustomStrategy)
        .options(joinedload(CustomStrategy.kpi_selections).joinedload(StrategyKPISelection.kpi))
        .filter(
            CustomStrategy.user_id == user.id,
            CustomStrategy.is_published.is_(True),
            CustomStrategy.is_approved.is_(True),
            CustomStrategy.is_deleted.is_(False),
        )
        .order_by(CustomStrategy.created_at.desc())
        .all()
    )

    # Aggregate stats
    total_copies = sum(s.copy_count or 0 for s in strategies)
    total_views = sum(s.view_count or 0 for s in strategies)
    avg_ratings = [s.avg_rating for s in strategies if s.avg_rating is not None]
    overall_avg_rating = round(sum(avg_ratings) / len(avg_ratings), 2) if avg_ratings else None

    return {
        "username": user.username,
        "member_since": user.created_at.isoformat() if user.created_at else None,
        "strategy_count": len(strategies),
        "total_copies": total_copies,
        "total_views": total_views,
        "avg_rating": overall_avg_rating,
        "strategies": [_serialize_community_strategy(s) for s in strategies],
    }


def _serialize_community_strategy(cs: CustomStrategy) -> dict:
    """Serialize a community strategy for public display."""
    return {
        "id": cs.id,
        "name": cs.name,
        "slug": cs.slug,
        "description": cs.description,
        "risk_level": cs.risk_level,
        "time_horizon": cs.time_horizon,
        "investment_category": cs.investment_category,
        "used_count": cs.used_count or 0,
        "copy_count": cs.copy_count or 0,
        "view_count": cs.view_count or 0,
        "avg_rating": cs.avg_rating,
        "rating_count": cs.rating_count or 0,
        "published_at": cs.published_at.isoformat() if cs.published_at else None,
        "created_at": cs.created_at.isoformat() if cs.created_at else None,
        "kpi_selections": [
            {
                "kpi_name": sel.kpi.name if sel.kpi else None,
                "kpi_key": sel.kpi.key if sel.kpi else None,
                "operator": sel.operator,
                "threshold_value": sel.threshold_value,
                "priority": sel.priority,
            }
            for sel in (cs.kpi_selections or [])
        ],
    }


# =========================================================================== #
#  L.2.5 — Leaderboard                                                        #
# =========================================================================== #


def get_leaderboard(
    db: Session,
    sort_by: str = "returns",
    period: str = "1Y",
    category: str | None = None,
    limit: int = 20,
) -> list[dict]:
    """Get the strategy leaderboard ranked by the given metric.

    sort_by: "returns", "sharpe", "most_copied", "most_viewed"
    period: "1M", "3M", "6M", "1Y", "ALL"
    """
    base_query = db.query(CustomStrategy).filter(
        CustomStrategy.is_published.is_(True),
        CustomStrategy.is_approved.is_(True),
        CustomStrategy.is_deleted.is_(False),
    )

    if category:
        base_query = base_query.filter(CustomStrategy.investment_category == category)

    if sort_by in ("most_copied", "most_viewed"):
        order_col = (
            CustomStrategy.copy_count if sort_by == "most_copied" else CustomStrategy.view_count
        )
        strategies = (
            base_query.options(
                joinedload(CustomStrategy.kpi_selections).joinedload(StrategyKPISelection.kpi)
            )
            .order_by(order_col.desc().nullslast())
            .limit(limit)
            .all()
        )
    else:
        # For returns and sharpe, we need to join performance snapshots
        from datetime import timedelta

        strategies = base_query.options(
            joinedload(CustomStrategy.kpi_selections).joinedload(StrategyKPISelection.kpi)
        ).all()

        # Get latest performance snapshot for each strategy in the period
        strategy_ids = [s.id for s in strategies]
        if strategy_ids:
            days = {"1M": 30, "3M": 90, "6M": 180, "1Y": 365}.get(period, 9999)
            cutoff = datetime.now(UTC).date() - timedelta(days=days)

            # Get the latest snapshot for each strategy
            latest_snapshots = (
                db.query(StrategyPerformanceSnapshot)
                .filter(
                    StrategyPerformanceSnapshot.strategy_id.in_(strategy_ids),
                    StrategyPerformanceSnapshot.snapshot_date >= cutoff,
                )
                .order_by(StrategyPerformanceSnapshot.snapshot_date.desc())
                .all()
            )

            # Deduplicate to latest per strategy
            perf_map = {}
            for snap in latest_snapshots:
                if snap.strategy_id not in perf_map:
                    perf_map[snap.strategy_id] = snap

            # Sort strategies by metric
            sort_key = (
                (lambda s: (perf_map.get(s.id) and perf_map[s.id].sharpe_ratio) or -999)
                if sort_by == "sharpe"
                else (
                    lambda s: (perf_map.get(s.id) and perf_map[s.id].cumulative_return_pct) or -999
                )
            )
            strategies = sorted(strategies, key=sort_key, reverse=True)[:limit]

            # Attach perf data
            results = []
            for rank, s in enumerate(strategies, 1):
                data = _serialize_community_strategy(s)
                perf = perf_map.get(s.id)
                data["rank"] = rank
                data["period"] = period
                data["return_pct"] = perf.cumulative_return_pct if perf else None
                data["sharpe_ratio"] = perf.sharpe_ratio if perf else None
                data["max_drawdown_pct"] = perf.max_drawdown_pct if perf else None
                # Enrich with author
                user = db.query(User).filter(User.id == s.user_id).first()
                data["author_username"] = user.username if user else "Unknown"
                results.append(data)
            return results

    # For most_copied / most_viewed, no performance join needed
    results = []
    for rank, s in enumerate(strategies, 1):
        data = _serialize_community_strategy(s)
        data["rank"] = rank
        user = db.query(User).filter(User.id == s.user_id).first()
        data["author_username"] = user.username if user else "Unknown"
        results.append(data)
    return results


# =========================================================================== #
#  Increment view count                                                        #
# =========================================================================== #


def increment_view_count(strategy_id: int, db: Session) -> None:
    """Increment the view count for a strategy."""
    db.query(CustomStrategy).filter(CustomStrategy.id == strategy_id).update(
        {CustomStrategy.view_count: (CustomStrategy.view_count or 0) + 1}
    )
    db.commit()
