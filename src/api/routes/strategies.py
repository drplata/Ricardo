"""
Strategy API Routes

Provides endpoints for:
- Strategy browsing and discovery
- User strategy selection
- Custom strategy creation
- Backtesting
"""

import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.api.dependencies import PaginationParams, get_current_user, get_db, require_credits
from src.api.schemas import (
    MessageResponse,
    StrategyCategoriesResponse,
    StrategyCreateResponse,
    StrategySubscribeResponse,
    StrategySubscriptionsResponse,
)
from src.database.models import User
from src.database.query_helpers import get_strategy_by_id_or_slug
from src.database.strategy_models import InvestmentStrategy as Strategy

logger = logging.getLogger(__name__)
router = APIRouter()


# =============================================================================
# SCHEMAS
# =============================================================================


class StrategyCreate(BaseModel):
    """Create a custom strategy."""

    name: str = Field(..., min_length=1, max_length=100)
    description: str | None = Field(None, max_length=1000)
    category: str = Field("custom", description="Strategy category")
    parameters: dict = Field(..., description="Strategy parameters")
    allocation_rules: dict | None = Field(None, description="Asset allocation rules")


class StrategySubscribe(BaseModel):
    """Subscribe to a strategy."""

    strategy_id: str
    capital_allocation: float = Field(
        ..., ge=100, le=10_000_000, description="Capital to allocate to this strategy"
    )


class StrategyRecommendRequest(BaseModel):
    """Request strategy recommendations."""

    principal: float = Field(..., ge=1000, le=10_000_000, description="Investment amount")
    time_horizon: str = Field(..., description="short, medium, long, multi_year")
    risk_level: str = Field(..., description="conservative, moderate, aggressive")
    investment_goal: str = Field("growth", description="growth, income, preservation, balanced")
    market_region: str = Field("us", description="us, europe, asia, emerging, global")
    market_outlook: str | None = Field(
        None,
        description="User's market outlook: bullish, bearish, neutral. "
        "If omitted the current regime is auto-detected.",
    )
    experience_level: str | None = Field(
        None,
        description="User's investing experience: beginner, intermediate, advanced",
    )


class BacktestRequest(BaseModel):
    """Request strategy backtest."""

    strategy_id: str
    start_date: str = Field(..., description="Start date YYYY-MM-DD")
    end_date: str = Field(..., description="End date YYYY-MM-DD")
    initial_capital: float = Field(10000, ge=100, le=10_000_000)
    benchmark: str = Field("SPY", description="Benchmark symbol for comparison")
    mode: str = Field(
        "buy_and_hold",
        description=(
            "Backtest mode: 'buy_and_hold' (default), 'momentum', 'sma_crossover', or 'rsi'"
        ),
    )
    weighting: str = Field(
        "equal",
        description="Allocation weighting: 'equal' (1/N) or 'score' (alignment-score-proportional)",
    )
    parameter_overrides: dict | None = Field(
        None,
        description="Override strategy parameters for this backtest run. "
        "Keys must match parameter names defined on the strategy.",
    )
    preset_id: int | None = Field(
        None,
        description="Load parameter values from a saved preset instead of "
        "specifying individual overrides.",
    )


class RiskPreviewRequest(BaseModel):
    """Preview risk metrics for a proposed portfolio allocation."""

    allocations: dict[str, float] = Field(
        ...,
        description="Ticker → weight percentage mapping (e.g. {'AAPL': 25, 'MSFT': 25})",
        min_length=1,
    )
    capital: float = Field(..., ge=100, le=10_000_000, description="Total investment amount")
    strategy_name: str | None = Field(None, description="Strategy name for context")
    risk_tolerance: int = Field(5, ge=1, le=10, description="Risk tolerance 1-10")


# =============================================================================
# STRATEGY DISCOVERY
# =============================================================================


@router.get("/", response_model=dict[str, Any])
def list_strategies(
    category: str | None = Query(None, description="Filter by category"),
    risk_level: str | None = Query(None, description="Filter by risk level"),
    min_return: float | None = Query(None, description="Minimum historical return %"),
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """List available strategies."""
    from sqlalchemy import func

    query = db.query(Strategy).filter(Strategy.is_active.is_(True))

    if category:
        from src.database.strategy_models import StrategyCategory

        try:
            query = query.filter(Strategy.category == StrategyCategory(category))
        except ValueError:
            pass  # Invalid category, ignore filter

    if risk_level:
        from src.database.strategy_models import RiskLevel

        try:
            query = query.filter(Strategy.risk_level == RiskLevel(risk_level))
        except ValueError:
            pass  # Invalid risk level, ignore filter

    # PERF-010 / PERF-011: Use window function to get total count in the
    # same query as the paginated rows, avoiding a separate COUNT round-trip.
    count_col = func.count().over().label("_total")
    rows = (
        query.add_columns(count_col)
        .order_by(Strategy.name)
        .offset(pagination.offset)
        .limit(pagination.page_size)
        .all()
    )

    total = rows[0]._total if rows else 0
    strategies = [r[0] for r in rows]

    return pagination.response(
        [
            {
                "id": str(s.id),
                "strategy_id": str(s.id),
                "name": s.name,
                "slug": s.slug,
                "description": s.description,
                "detailed_description": s.detailed_description,
                "category": s.category.value if s.category else None,
                "sub_category": s.sub_category,
                "risk_level": s.risk_level.value if s.risk_level else None,
                "time_horizon": s.time_horizon.value if s.time_horizon else None,
                "best_market_condition": s.best_market_condition.value
                if s.best_market_condition
                else None,
                "expected_annual_return": s.expected_annual_return,
                "expected_volatility": s.expected_volatility,
                "expected_sharpe_ratio": s.expected_sharpe_ratio,
                "expected_max_drawdown": s.expected_max_drawdown,
                "backtest_cagr": s.backtest_cagr,
                "minimum_capital": s.minimum_capital,
                "is_verified": s.is_verified,
                "suitable_for_beginners": s.suitable_for_beginners,
                "requires_active_management": s.requires_active_management,
                "author": s.author,
                "is_active": s.is_active,
            }
            for s in strategies
        ],
        total,
        key="strategies",
    )


@router.post("/recommendations", response_model=dict[str, Any])
def get_strategy_recommendations(
    request: StrategyRecommendRequest,
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
    credit_info: dict = Depends(require_credits("strategy_recommendation")),
) -> dict[str, Any]:
    """
    Get personalised strategy recommendations based on user profile,
    goals, and current market conditions.

    **Cost: 5 credits**

    Returns strategies ranked by suitability score (0-100) with
    regime-aware adjustments and alignment stats.
    """
    from src.database.strategy_models import InvestmentStrategy
    from src.services.strategy_alignment import get_alignment_service

    try:
        # ---- 1. Detect current market regime (J.2.4) ----
        regime_info = _detect_market_regime(request.market_outlook)

        # ---- 2. Get scored recommendations ----
        service = get_alignment_service(db, market_region=request.market_region)
        strategies = service.get_recommended_strategies(
            principal_amount=request.principal,
            time_horizon=request.time_horizon,
            risk_level=request.risk_level,
            investment_goal=request.investment_goal,
            market_regime=regime_info.get("regime"),
            experience_level=request.experience_level,
        )

        # ---- 3. Suitability check (FINRA 2111) ----
        suitability_warnings: list[str] = []
        try:
            from src.services.compliance_service import ComplianceService

            compliance = ComplianceService()
            for s in strategies:
                result = compliance.check_suitability(
                    user_risk_profile=request.risk_level,
                    recommendation_risk=s.risk_level,
                )
                if not result["suitable"]:
                    suitability_warnings.append(f"{s.strategy_name}: {result['reason']}")
        except Exception:
            logger.debug("Suitability check skipped", exc_info=True)

        # ---- 4. Alignment stats ----
        all_stats = (
            service.get_all_strategies_stats()
            if hasattr(service, "get_all_strategies_stats")
            else {}
        )

        # ---- 5. Dynamic returns from DB ----
        strategy_ids = [s.strategy_id for s in strategies if isinstance(s.strategy_id, int)]
        db_strategies = {
            s.id: s
            for s in db.query(InvestmentStrategy)
            .filter(InvestmentStrategy.id.in_(strategy_ids))
            .all()
        }

        return {
            "recommendations": [
                {
                    "strategy_id": s.strategy_id,
                    "name": s.strategy_name,
                    "slug": s.strategy_slug,
                    "category": s.category,
                    "risk_level": s.risk_level,
                    "time_horizon": s.time_horizon,
                    "suitability_score": s.match_score,
                    "match_reasons": s.match_reasons,
                    "expected_return": s.expected_return,
                    "dynamic_expected_return": db_strategies.get(
                        s.strategy_id, {}
                    ).dynamic_expected_return
                    if s.strategy_id in db_strategies
                    else None,
                    "expected_volatility": s.expected_volatility,
                    "expected_sharpe": s.expected_sharpe,
                    "description": s.description,
                    "aligned_stocks_count": all_stats.get(s.strategy_id, {}).get("count", 0),
                    "top_aligned_tickers": all_stats.get(s.strategy_id, {}).get("top_tickers", []),
                }
                for s in strategies
            ],
            "total": len(strategies),
            "market_regime": regime_info,
            "suitability_warnings": suitability_warnings,
            "parameters": {
                "principal": request.principal,
                "time_horizon": request.time_horizon,
                "risk_level": request.risk_level,
                "investment_goal": request.investment_goal,
                "market_region": request.market_region,
                "market_outlook": request.market_outlook,
                "experience_level": request.experience_level,
            },
            "credits_used": credit_info.get("credits_deducted", 0),
            "credits_remaining": credit_info.get("new_balance", 0),
        }
    except HTTPException:
        raise
    except Exception:
        logger.exception("Strategy recommendation error")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Recommendation service temporarily unavailable",
        )


# ---------------------------------------------------------------------------
# Regime detection helper (J.2.4)
# ---------------------------------------------------------------------------


def _detect_market_regime(market_outlook: str | None = None) -> dict[str, Any]:
    """Detect the current market regime or map from user outlook.

    Tries the ``RuleBasedRegimeDetector`` with live SPY data first
    (via DataProviderRouter: FMP → Polygon → Tiingo → yfinance).
    Falls back to mapping the user-supplied *market_outlook* string,
    and defaults to ``all_conditions`` if nothing is available.
    """
    # If we can auto-detect via real market data, do so
    try:
        import pandas as pd

        from src.models.regime_detection import RuleBasedRegimeDetector
        from src.services.data_provider_router import DataProviderRouter

        router = DataProviderRouter()
        data = router.get_price_history("SPY", period="2y", interval="1d", asset_class="etf")
        prices = data.get("prices", [])
        dates = data.get("dates", [])
        if prices and dates and len(prices) >= 200:
            idx = pd.to_datetime(dates, utc=True)
            spy = pd.DataFrame({"Close": prices}, index=idx)
            detector = RuleBasedRegimeDetector()
            state = detector.detect_regime(spy)
            return {
                "regime": state.regime.value,
                "probability": round(state.probability, 2),
                "risk_adjustment": round(state.risk_adjustment, 2),
                "likely_next": state.likely_next_regime.value,
                "source": "auto_detected",
            }
    except Exception:
        logger.debug("Regime auto-detection unavailable, using fallback", exc_info=True)

    # Fallback: map user outlook to a regime
    outlook_map = {
        "bullish": "bull",
        "bearish": "bear",
        "neutral": "sideways",
    }
    regime = outlook_map.get((market_outlook or "").lower(), "all_conditions")
    return {
        "regime": regime,
        "probability": 0.5,
        "risk_adjustment": 1.0,
        "likely_next": None,
        "source": "user_outlook" if market_outlook else "default",
    }


@router.get("/categories", response_model=StrategyCategoriesResponse)
def list_categories(db: Session = Depends(get_db)) -> dict[str, Any]:
    """List strategy categories with counts."""
    from sqlalchemy import func

    categories = (
        db.query(Strategy.category, func.count(Strategy.id).label("count"))
        .filter(Strategy.is_active.is_(True))
        .group_by(Strategy.category)
        .all()
    )

    return {
        "categories": [
            {"name": c.category.value if c.category else "unknown", "count": c.count}
            for c in categories
        ]
    }


# NOTE: This wildcard route captures any single path segment.  Any new
# single-segment GET route (e.g. /popular, /trending) MUST be declared
# ABOVE this point to avoid being swallowed by the wildcard.  Multi-segment
# paths like /me/subscriptions are safe regardless of declaration order.
@router.get("/{strategy_id_or_slug}", response_model=dict[str, Any])
def get_strategy(strategy_id_or_slug: str, db: Session = Depends(get_db)) -> dict[str, Any]:
    """Get detailed strategy information by ID or slug."""
    strategy = get_strategy_by_id_or_slug(db, strategy_id_or_slug)

    if not strategy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Strategy not found")

    return {
        "id": str(strategy.id),
        "name": strategy.name,
        "slug": strategy.slug,
        "description": strategy.description,
        "detailed_description": strategy.detailed_description,
        "category": strategy.category.value if strategy.category else None,
        "risk_level": strategy.risk_level.value if strategy.risk_level else None,
        "time_horizon": strategy.time_horizon.value if strategy.time_horizon else None,
        "region": strategy.region.value
        if hasattr(strategy, "region") and strategy.region
        else "us",
        "screening_criteria": strategy.screening_criteria or {},
        "entry_rules": strategy.entry_rules,
        "exit_rules": strategy.exit_rules,
        "position_sizing_rules": strategy.position_sizing_rules,
        "metrics": {
            "expected_annual_return": strategy.expected_annual_return,
            "expected_volatility": strategy.expected_volatility,
            "expected_sharpe_ratio": strategy.expected_sharpe_ratio,
            "expected_max_drawdown": strategy.expected_max_drawdown,
            "win_rate": strategy.win_rate,
            "backtest_cagr": strategy.backtest_cagr,
            "backtest_sharpe": strategy.backtest_sharpe,
        },
        "constraints": {
            "minimum_capital": strategy.minimum_capital,
            "maximum_positions": strategy.maximum_positions,
            "minimum_positions": strategy.minimum_positions,
        },
        "suitability": {
            "suitable_for_beginners": strategy.suitable_for_beginners,
            "requires_active_management": strategy.requires_active_management,
            "tax_efficient": strategy.tax_efficient,
        },
        "origin_paragraph": strategy.origin_paragraph,
        "source": strategy.source,
        "is_verified": strategy.is_verified,
        "author": strategy.author,
        "created_at": strategy.created_at.isoformat() if strategy.created_at else None,
        "updated_at": strategy.updated_at.isoformat() if strategy.updated_at else None,
    }


@router.get("/{strategy_id_or_slug}/aligned-stocks", response_model=dict[str, Any])
def get_strategy_aligned_stocks(
    strategy_id_or_slug: str,
    limit: int = Query(20, ge=1, le=100, description="Maximum stocks to return"),
    min_alignment: float = Query(40.0, ge=0, le=100, description="Minimum alignment score"),
    market_region: str = Query("us", description="Market region for threshold adjustment"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Get stocks aligned to a strategy based on fundamental analysis.

    Returns stocks that match the strategy's criteria with alignment scores.
    Uses region-aware screening thresholds when ``market_region`` ≠ "us".
    """
    # Find strategy
    strategy = get_strategy_by_id_or_slug(db, strategy_id_or_slug)

    if not strategy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Strategy not found")

    # Get aligned stocks using the alignment service (region-aware)
    from src.services.strategy_alignment import StrategyAlignmentService

    alignment_service = StrategyAlignmentService(db_session=db, market_region=market_region)
    aligned_stocks = alignment_service.get_aligned_stocks(
        strategy_id=strategy.id,
        strategy_slug=strategy.slug,
        limit=limit,
        min_alignment=min_alignment,
    )

    # Also get stats
    stats = alignment_service.get_strategy_alignment_stats(
        strategy_id=strategy.id, strategy_slug=strategy.slug, min_alignment=min_alignment
    )

    return {
        "strategy_id": str(strategy.id),
        "strategy_name": strategy.name,
        "strategy_slug": strategy.slug,
        "aligned_stocks": aligned_stocks,
        "stats": stats,
        "limit": limit,
        "min_alignment": min_alignment,
    }


# =============================================================================
# USER SUBSCRIPTIONS
# =============================================================================


@router.get("/me/subscriptions", response_model=StrategySubscriptionsResponse)
def list_my_strategies(
    current_user: User = Depends(get_current_user), db: Session = Depends(get_db)
) -> dict[str, Any]:
    """List strategies the user is subscribed to."""
    from src.database.strategy_models import UserStrategySubscription

    subs = (
        db.query(UserStrategySubscription)
        .filter(
            UserStrategySubscription.user_id == current_user.id,
            UserStrategySubscription.is_active.is_(True),
        )
        .all()
    )

    return {
        "subscriptions": [s.to_dict() for s in subs],
        "count": len(subs),
    }


@router.post(
    "/subscribe", response_model=StrategySubscribeResponse, status_code=status.HTTP_201_CREATED
)
def subscribe_to_strategy(
    subscription: StrategySubscribe,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Subscribe to a strategy."""
    from src.database.strategy_models import UserStrategySubscription

    strategy_id_int: int | None = None
    try:
        strategy_id_int = int(subscription.strategy_id)
        strategy = db.query(Strategy).filter(Strategy.id == strategy_id_int).first()
    except ValueError:
        strategy = db.query(Strategy).filter(Strategy.slug == subscription.strategy_id).first()

    if not strategy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Strategy not found")

    existing = (
        db.query(UserStrategySubscription)
        .filter(
            UserStrategySubscription.user_id == current_user.id,
            UserStrategySubscription.strategy_id == strategy.id,
        )
        .first()
    )
    if existing:
        if existing.is_active:
            raise HTTPException(
                status_code=status.HTTP_409_CONFLICT,
                detail="Already subscribed to this strategy",
            )
        existing.is_active = True
        existing.capital_allocation = subscription.capital_allocation
        db.commit()
        db.refresh(existing)
        logger.info(f"User {current_user.username} re-activated subscription to {strategy.name}")
        return existing.to_dict()

    new_sub = UserStrategySubscription(
        user_id=current_user.id,
        strategy_id=strategy.id,
        capital_allocation=subscription.capital_allocation,
    )
    db.add(new_sub)
    db.commit()
    db.refresh(new_sub)

    logger.info(f"User {current_user.username} subscribed to strategy {strategy.name}")
    return new_sub.to_dict()


@router.delete("/subscriptions/{subscription_id}", response_model=MessageResponse)
def unsubscribe_from_strategy(
    subscription_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, str]:
    """Unsubscribe from a strategy."""
    from src.database.strategy_models import UserStrategySubscription

    sub = (
        db.query(UserStrategySubscription)
        .filter(
            UserStrategySubscription.id == subscription_id,
            UserStrategySubscription.user_id == current_user.id,
        )
        .first()
    )
    if not sub:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Subscription not found",
        )

    sub.is_active = False
    db.commit()
    logger.info(f"User {current_user.username} unsubscribed from subscription {subscription_id}")
    return {"message": "Successfully unsubscribed from strategy"}


# =============================================================================
# CUSTOM STRATEGY CREATION
# =============================================================================


@router.post("/create", response_model=StrategyCreateResponse)
def create_custom_strategy(
    strategy: StrategyCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("custom_strategy_creation")),
) -> dict[str, Any]:
    """
    Create a custom investment strategy.

    **Cost: 20 credits**
    """
    # Deduct credits
    # Credits already checked by dependency
    # Validate parameters
    required_params = ["rebalance_frequency", "max_positions"]
    missing = [p for p in required_params if p not in strategy.parameters]
    if missing:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Missing required parameters: {missing}",
        )

    # Create strategy with correct model fields
    import re

    from src.database.strategy_models import RiskLevel, StrategyCategory, TimeHorizon

    # Generate slug from name
    slug = re.sub(r"[^a-z0-9]+", "-", strategy.name.lower()).strip("-")

    new_strategy = Strategy(
        name=strategy.name,
        slug=slug,
        description=strategy.description,
        category=StrategyCategory.QUANTITATIVE,  # Default for custom
        risk_level=RiskLevel.MODERATE,  # Default
        time_horizon=TimeHorizon.MEDIUM_TERM,  # Default
        entry_rules=strategy.parameters.get("entry_rules"),
        exit_rules=strategy.parameters.get("exit_rules"),
        position_sizing_rules=strategy.allocation_rules,
        rebalancing_frequency=strategy.parameters.get("rebalance_frequency", "monthly"),
        maximum_positions=strategy.parameters.get("max_positions", 20),
        minimum_positions=strategy.parameters.get("min_positions", 5),
        author=current_user.username,
        is_active=True,
        is_verified=False,
        created_at=datetime.now(UTC),
    )

    db.add(new_strategy)
    db.commit()
    db.refresh(new_strategy)

    logger.info(f"Custom strategy created: {new_strategy.id} by {current_user.username}")

    return {
        "message": "Strategy created successfully",
        "strategy_id": str(new_strategy.id),
        "name": new_strategy.name,
        "credits_used": credit_check.get("credits_deducted", 0),
        "credits_remaining": credit_check.get("balance_after", 0),
    }


# =============================================================================
# BACKTESTING
# =============================================================================


@router.post("/backtest", response_model=dict[str, Any])
async def backtest_strategy(
    request: BacktestRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_info: dict = Depends(require_credits("backtest_strategy", auto_deduct=False)),
) -> dict[str, Any]:
    """
    Backtest a strategy over historical data.

    **Cost: 10 credits**

    Credits are deducted only after a successful backtest run.
    Returns performance metrics and comparison to benchmark.
    """

    # Resolve strategy by numeric ID or slug
    try:
        strategy_id_int = int(request.strategy_id)
        strategy = db.query(Strategy).filter(Strategy.id == strategy_id_int).first()
    except ValueError:
        strategy = db.query(Strategy).filter(Strategy.slug == request.strategy_id).first()
    if not strategy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Strategy not found")

    # Validate dates
    from datetime import date

    try:
        start_date = date.fromisoformat(request.start_date)
        end_date = date.fromisoformat(request.end_date)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid date format. Use YYYY-MM-DD"
        )

    if start_date >= end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Start date must be before end date"
        )

    # Resolve parameter overrides: preset takes priority if both supplied
    effective_overrides = request.parameter_overrides
    if request.preset_id is not None:
        from src.database.strategy_models import StrategyParameterPreset

        preset = (
            db.query(StrategyParameterPreset)
            .filter(
                StrategyParameterPreset.id == request.preset_id,
                StrategyParameterPreset.strategy_id == strategy.id,
            )
            .first()
        )
        if not preset:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail="Parameter preset not found for this strategy",
            )
        effective_overrides = preset.parameter_values

    try:
        from src.services.backtest_service import BacktestService

        backtest = BacktestService()
        results = await backtest.run(
            strategy=strategy,
            start_date=start_date,
            end_date=end_date,
            initial_capital=request.initial_capital,
            benchmark=request.benchmark,
            parameter_overrides=effective_overrides,
            db=db,
            mode=request.mode,
            weighting=request.weighting,
        )

        # Deduct credits only after successful backtest (not before)
        credits_deducted = 0
        new_balance = credit_info.get("current_balance", 0)
        if credit_info.get("cost", 0) > 0 and not credit_info.get("is_unlimited"):
            from src.services.billing_service import BillingService

            billing = BillingService(db)
            deduct_result = billing.deduct_credits_for_action(
                user_id=current_user.id, action_id="backtest_strategy"
            )
            if deduct_result.success:
                credits_deducted = deduct_result.credits_deducted
                new_balance = deduct_result.balance_after

        return {
            "strategy_id": request.strategy_id,
            "strategy_name": strategy.name,
            "mode": results.get("mode", "buy_and_hold"),
            "weighting": results.get("weighting", "equal"),
            "period": {
                "start": request.start_date,
                "end": request.end_date,
                "days": (end_date - start_date).days,
            },
            "initial_capital": request.initial_capital,
            "results": {
                "final_value": results.get("final_value"),
                "total_return": results.get("total_return"),
                "total_return_percent": results.get("total_return_percent"),
                "annualized_return": results.get("annualized_return"),
                "sharpe_ratio": results.get("sharpe_ratio"),
                "sortino_ratio": results.get("sortino_ratio"),
                "calmar_ratio": results.get("calmar_ratio"),
                "max_drawdown": results.get("max_drawdown"),
                "volatility": results.get("volatility"),
                "downside_volatility": results.get("downside_volatility"),
                "var_95": results.get("var_95"),
                "cvar_95": results.get("cvar_95"),
                "parametric_var_95": results.get("parametric_var_95"),
                "parametric_var_99": results.get("parametric_var_99"),
                "profit_factor": results.get("profit_factor"),
                "avg_holding_period": results.get("avg_holding_period"),
                "avg_drawdown": results.get("avg_drawdown"),
                "recovery_time_days": results.get("recovery_time_days"),
                "win_rate": results.get("win_rate"),
                "trade_count": results.get("trade_count"),
            },
            "benchmark_comparison": {
                "benchmark": request.benchmark,
                "benchmark_return": results.get("benchmark_return"),
                "alpha": results.get("alpha"),
                "beta": results.get("beta"),
                "r_squared": results.get("r_squared"),
                "treynor_ratio": results.get("treynor_ratio"),
                "information_ratio": results.get("information_ratio"),
            },
            "effective_parameters": results.get("effective_parameters", {}),
            "equity_curve": results.get("equity_curve", []),
            "benchmark_curve": results.get("benchmark_curve", []),
            "trades": results.get("trades", [])[:50],  # Limit trade history
            "positions": results.get("positions"),
            "idle_cash": results.get("idle_cash"),
            "monthly_returns": results.get("monthly_returns", []),
            "yearly_returns": results.get("yearly_returns", []),
            "credits_used": credits_deducted,
            "credits_remaining": new_balance,
            "disclaimer": "Past performance does not guarantee future results.",
        }

    except ValueError as ve:
        logger.warning("Backtest data error for %s: %s", request.strategy_id, ve)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail=f"Market data temporarily unavailable: {ve}. Please try again in a few minutes.",
        )
    except Exception as exc:
        # yfinance-specific errors (delisted tickers, missing timezone, etc.)
        # are data-availability issues, not internal bugs — return 503 not 500.
        exc_name = type(exc).__name__
        if "YF" in exc_name or "yfinance" in type(exc).__module__:
            logger.warning("yfinance error during backtest for %s: %s", request.strategy_id, exc)
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    "Market data temporarily unavailable for one or more tickers. "
                    "Please try again or use different tickers."
                ),
            )
        logger.exception("Backtest error")
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Backtest service temporarily unavailable. Please try again shortly.",
        )


@router.post("/monte-carlo", response_model=dict[str, Any])
async def monte_carlo_simulation(
    request: BacktestRequest,
    simulations: int = Query(1000, ge=100, le=10000),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_check: dict = Depends(require_credits("monte_carlo_simulation")),
) -> dict[str, Any]:
    """
    Run Monte Carlo simulation for a strategy.

    **Cost: 12 credits**

    Uses the strategy's top-aligned ticker (or representative ticker from
    its category basket) to run a Geometric Brownian Motion simulation via
    the ``MonteCarloSimulation`` engine.
    """
    # Resolve strategy by numeric ID or slug
    try:
        strategy_id_int = int(request.strategy_id)
        strategy = db.query(Strategy).filter(Strategy.id == strategy_id_int).first()
    except ValueError:
        strategy = db.query(Strategy).filter(Strategy.slug == request.strategy_id).first()
    if not strategy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Strategy not found")

    try:
        from src.models.monte_carlo import MonteCarloSimulation
        from src.services.backtest_service import BacktestService

        # Pick representative ticker for this strategy
        tickers = BacktestService._get_tickers_for_strategy(strategy, db)
        ticker = tickers[0] if tickers else "SPY"

        mc = MonteCarloSimulation(
            ticker=ticker,
            num_simulations=simulations,
            time_horizon=365,
        )
        result = mc.simulate()

        if result.errors and result.mean_price == 0:
            raise HTTPException(
                status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
                detail=(
                    f"Could not fetch historical data for {ticker}. "
                    "Please try again or use a different strategy."
                ),
            )

        return {
            "strategy_id": request.strategy_id,
            "strategy_name": strategy.name,
            "ticker": ticker,
            "initial_capital": request.initial_capital,
            "simulations": simulations,
            "results": {
                "current_price": result.current_price,
                "median_outcome": result.median_price,
                "mean_outcome": result.mean_price,
                "best_case_95": result.percentile_95,
                "worst_case_5": result.percentile_5,
                "probability_of_profit": round(1.0 - result.probability_loss, 4),
                "probability_of_loss": result.probability_loss,
                "expected_return": result.expected_return,
                "volatility": result.volatility,
                "var_95": round(
                    (result.current_price - result.percentile_5) / result.current_price, 4
                )
                if result.current_price
                else 0,
                "cvar_95": round(
                    (result.current_price - result.expected_shortfall) / result.current_price,
                    4,
                )
                if result.current_price
                else 0,
            },
            "credits_used": credit_check.get("credits_deducted", 0),
            "credits_remaining": credit_check.get("balance_after", 0),
            "disclaimer": (
                "Simulations are based on historical data and assumptions. Actual results may vary."
            ),
        }

    except HTTPException:
        raise
    except Exception:
        logger.exception("Monte Carlo simulation error for %s", request.strategy_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Monte Carlo simulation temporarily unavailable",
        )


# =============================================================================
# WALK-FORWARD OPTIMIZATION
# =============================================================================


class WalkForwardRequest(BaseModel):
    """Request for walk-forward optimization."""

    strategy_id: str
    start_date: str = Field(..., description="Start date YYYY-MM-DD")
    end_date: str = Field(..., description="End date YYYY-MM-DD")
    initial_capital: float = Field(10000, ge=100, le=10_000_000)
    benchmark: str = Field("SPY")
    mode: str = Field("momentum", description="Strategy mode for optimisation")
    train_period: int = Field(252, ge=60, le=756, description="Training window in days")
    test_period: int = Field(63, ge=21, le=252, description="Test window in days")
    optimize_metric: str = Field(
        "sharpe_ratio",
        description="Metric to optimise: sharpe_ratio, total_return, calmar_ratio",
    )


@router.post("/walk-forward", response_model=dict[str, Any])
async def walk_forward_optimization(
    request: WalkForwardRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    credit_info: dict = Depends(require_credits("backtest_strategy", auto_deduct=False)),
) -> dict[str, Any]:
    """
    Run walk-forward optimisation on a strategy.

    **Cost: 10 credits**

    Splits history into rolling train/test windows, optimises strategy
    parameters on each training segment, then tests on the out-of-sample
    segment. Returns per-period results and optimal parameters.
    """
    import asyncio
    from datetime import date

    # Resolve strategy
    try:
        sid = int(request.strategy_id)
        strategy = db.query(Strategy).filter(Strategy.id == sid).first()
    except ValueError:
        strategy = db.query(Strategy).filter(Strategy.slug == request.strategy_id).first()
    if not strategy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Strategy not found")

    try:
        start_date = date.fromisoformat(request.start_date)
        end_date = date.fromisoformat(request.end_date)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid date format. Use YYYY-MM-DD"
        )

    if start_date >= end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Start date must be before end date"
        )

    try:
        from src.models.backtesting import BacktestConfig, BacktestEngine, MomentumStrategy
        from src.services.backtest_service import BacktestService

        svc = BacktestService()
        tickers = svc._get_tickers_for_strategy(strategy, db)

        price_data = await asyncio.get_event_loop().run_in_executor(
            None, svc._download_prices, tickers, start_date, end_date
        )
        if price_data.empty or len(price_data) < request.train_period + request.test_period:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=(
                    f"Not enough price data ({len(price_data)} rows) for "
                    f"train={request.train_period} + test={request.test_period} windows"
                ),
            )

        config = BacktestConfig(
            initial_capital=request.initial_capital,
            benchmark_ticker=request.benchmark,
        )
        engine = BacktestEngine(config)
        bt_strategy = MomentumStrategy()

        param_grid = {
            "lookback": [10, 20, 30, 50],
            "threshold": [0.0, 0.01, 0.02],
        }

        wf_result = await asyncio.get_event_loop().run_in_executor(
            None,
            engine.run_walk_forward,
            bt_strategy,
            price_data,
            request.train_period,
            request.test_period,
            param_grid,
            request.optimize_metric,
        )

        # Deduct credits after success
        credits_deducted = 0
        new_balance = credit_info.get("current_balance", 0)
        if credit_info.get("cost", 0) > 0 and not credit_info.get("is_unlimited"):
            from src.services.billing_service import BillingService

            billing = BillingService(db)
            dr = billing.deduct_credits_for_action(
                user_id=current_user.id, action_id="backtest_strategy"
            )
            if dr.success:
                credits_deducted = dr.credits_deducted
                new_balance = dr.balance_after

        # Serialise periods (datetime → str)
        periods = []
        for p in wf_result.get("periods", []):
            periods.append(
                {
                    "period_start": str(p["period_start"]),
                    "period_end": str(p["period_end"]),
                    "return_pct": round(float(p["return"]) * 100, 2),
                    "sharpe": round(float(p["sharpe"]), 2),
                    "max_drawdown_pct": round(float(p["max_drawdown"]) * 100, 2),
                    "params": p.get("params", {}),
                }
            )

        return {
            "strategy_id": request.strategy_id,
            "strategy_name": strategy.name,
            "periods": periods,
            "summary": {
                "avg_return_pct": round(float(wf_result.get("avg_return", 0)) * 100, 2),
                "avg_sharpe": round(float(wf_result.get("avg_sharpe", 0)), 2),
                "avg_drawdown_pct": round(float(wf_result.get("avg_drawdown", 0)) * 100, 2),
                "num_periods": len(periods),
            },
            "optimal_params": wf_result.get("optimal_params", []),
            "credits_used": credits_deducted,
            "credits_remaining": new_balance,
        }

    except HTTPException:
        raise
    except Exception:
        logger.exception("Walk-forward error for %s", request.strategy_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Walk-forward optimisation temporarily unavailable",
        )


# =============================================================================
# CSV EXPORT
# =============================================================================


@router.post("/backtest/export-csv", response_model=None)
async def export_backtest_csv(
    request: BacktestRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Any:
    """
    Run a backtest and return results as a downloadable CSV file.

    No credit cost — uses the same engine as ``/backtest``.
    """
    import csv
    import io
    from datetime import date

    from starlette.responses import StreamingResponse

    # Resolve strategy
    try:
        sid = int(request.strategy_id)
        strategy = db.query(Strategy).filter(Strategy.id == sid).first()
    except ValueError:
        strategy = db.query(Strategy).filter(Strategy.slug == request.strategy_id).first()
    if not strategy:
        raise HTTPException(status_code=status.HTTP_404_NOT_FOUND, detail="Strategy not found")

    try:
        start_date = date.fromisoformat(request.start_date)
        end_date = date.fromisoformat(request.end_date)
    except ValueError:
        raise HTTPException(status_code=status.HTTP_400_BAD_REQUEST, detail="Invalid date format")

    if start_date >= end_date:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Start must be before end"
        )

    try:
        from src.services.backtest_service import BacktestService

        svc = BacktestService()
        results = await svc.run(
            strategy=strategy,
            start_date=start_date,
            end_date=end_date,
            initial_capital=request.initial_capital,
            benchmark=request.benchmark,
            db=db,
            mode=request.mode,
            weighting=request.weighting,
        )

        buf = io.StringIO()
        writer = csv.writer(buf)

        # --- Summary section ---
        writer.writerow(["Strategy Backtest Export"])
        writer.writerow(["Strategy", strategy.name])
        writer.writerow(["Period", f"{request.start_date} to {request.end_date}"])
        writer.writerow(["Mode", results.get("mode", "buy_and_hold")])
        writer.writerow(
            ["Initial Capital", results.get("final_value", 0) - results.get("total_return", 0)]
        )
        writer.writerow([])

        # --- Key metrics ---
        writer.writerow(["Metric", "Value"])
        metric_keys = [
            ("Final Value", "final_value"),
            ("Total Return ($)", "total_return"),
            ("Total Return (%)", "total_return_percent"),
            ("Annualized Return (%)", "annualized_return"),
            ("Sharpe Ratio", "sharpe_ratio"),
            ("Sortino Ratio", "sortino_ratio"),
            ("Calmar Ratio", "calmar_ratio"),
            ("Max Drawdown (%)", "max_drawdown"),
            ("Volatility (%)", "volatility"),
            ("VaR 95 (%)", "var_95"),
            ("CVaR 95 (%)", "cvar_95"),
            ("Alpha (%)", "alpha"),
            ("Beta", "beta"),
            ("R-Squared", "r_squared"),
            ("Information Ratio", "information_ratio"),
            ("Treynor Ratio", "treynor_ratio"),
            ("Profit Factor", "profit_factor"),
            ("Avg Holding Period (days)", "avg_holding_period"),
            ("Win Rate (%)", "win_rate"),
            ("Trade Count", "trade_count"),
        ]
        for label, key in metric_keys:
            val = results.get(key)
            writer.writerow([label, val if val is not None else "N/A"])
        writer.writerow([])

        # --- Equity curve ---
        eq = results.get("equity_curve", [])
        if eq:
            writer.writerow(["Date", "Portfolio Value", "Benchmark Value"])
            bench = results.get("benchmark_curve", [])
            bench_map = {b["date"]: b["value"] for b in bench} if bench else {}
            for pt in eq:
                writer.writerow(
                    [
                        pt["date"],
                        pt["value"],
                        bench_map.get(pt["date"], ""),
                    ]
                )
            writer.writerow([])

        # --- Trades ---
        trades = results.get("trades", [])
        if trades:
            writer.writerow(
                [
                    "Ticker",
                    "Side",
                    "Entry Date",
                    "Exit Date",
                    "Entry Price",
                    "Exit Price",
                    "Shares",
                    "PnL ($)",
                    "PnL (%)",
                ]
            )
            for t in trades:
                writer.writerow(
                    [
                        t.get("ticker"),
                        t.get("side"),
                        t.get("entry_date"),
                        t.get("exit_date"),
                        t.get("entry_price"),
                        t.get("exit_price"),
                        t.get("shares"),
                        t.get("pnl"),
                        t.get("pnl_percent"),
                    ]
                )

        # --- Positions (B&H) ---
        positions = results.get("positions") or []
        if positions:
            writer.writerow([])
            writer.writerow(
                [
                    "Ticker",
                    "Shares",
                    "Weight (%)",
                    "Entry Price",
                    "Current Price",
                    "Current Value",
                    "Gain (%)",
                ]
            )
            for p in positions:
                writer.writerow(
                    [
                        p.get("ticker"),
                        p.get("shares"),
                        p.get("weight"),
                        p.get("entry_price"),
                        p.get("current_price"),
                        p.get("current_value"),
                        p.get("gain_pct"),
                    ]
                )

        buf.seek(0)
        filename = f"backtest_{strategy.slug}_{request.start_date}_{request.end_date}.csv"
        return StreamingResponse(
            iter([buf.getvalue()]),
            media_type="text/csv",
            headers={"Content-Disposition": f'attachment; filename="{filename}"'},
        )

    except HTTPException:
        raise
    except Exception:
        logger.exception("CSV export error for %s", request.strategy_id)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="CSV export temporarily unavailable",
        )


# =============================================================================
# RISK PREVIEW (pre-creation portfolio risk assessment)
# =============================================================================


def _build_concentration_warnings(
    holdings: dict[str, float],
    corr_matrix: dict | None,
) -> list[str]:
    """Analyse holdings for concentration risk and high-correlation pairs."""
    tickers = list(holdings.keys())
    weights = list(holdings.values())
    warnings: list[str] = []

    if len(tickers) < 3:
        warnings.append(
            f"Only {len(tickers)} position(s) — consider adding more for diversification."
        )

    max_weight = max(weights) if weights else 0
    if max_weight > 0.40:
        top_ticker = tickers[weights.index(max_weight)]
        warnings.append(
            f"{top_ticker} represents {max_weight:.0%} of the portfolio — "
            "consider reducing to below 40%."
        )

    high_corr = _find_high_correlation_pairs(corr_matrix)
    if high_corr:
        warnings.append(
            f"Highly correlated pairs: {', '.join(high_corr[:3])}. "
            "This reduces effective diversification."
        )
    return warnings


def _find_high_correlation_pairs(corr: dict | None) -> list[str]:
    """Return human-readable labels for pairs with |r| > 0.80."""
    if not corr or not isinstance(corr, dict):
        return []
    pairs: list[str] = []
    checked: set[tuple[str, str]] = set()
    for t1, row in corr.items():
        if not isinstance(row, dict):
            continue
        for t2, val in row.items():
            if t1 == t2:
                continue
            pair = tuple(sorted([t1, t2]))
            if pair in checked:
                continue
            checked.add(pair)
            try:
                if abs(float(val)) > 0.80:
                    pairs.append(f"{t1}/{t2} correlation {float(val):.2f}")
            except (TypeError, ValueError):
                pass
    return pairs


def _risk_score_label(score: float) -> str:
    if score <= 3:
        return "Conservative"
    if score <= 5:
        return "Moderate"
    if score <= 7:
        return "Elevated"
    return "Aggressive"


@router.post("/risk-preview", response_model=dict[str, Any])
def preview_portfolio_risk(
    body: RiskPreviewRequest,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Preview risk metrics for a proposed portfolio before creation.

    Runs the Risk Agent on the proposed allocation to provide diversification
    analysis, key risk metrics, and strategy-aware warnings.

    **Cost: Free (no credits)**
    """
    from src.agents.risk_manager import RiskManager

    total_pct = sum(body.allocations.values())
    if total_pct <= 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Total allocation must be greater than 0%",
        )
    holdings = {t: w / total_pct for t, w in body.allocations.items() if w > 0}

    try:
        risk_agent = RiskManager()
        raw = risk_agent.assess_portfolio(
            holdings=holdings,
            capital=body.capital,
            risk_tolerance=body.risk_tolerance,
        )
    except Exception as exc:
        logger.warning("Risk preview failed: %s", exc)
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Risk analysis temporarily unavailable. Please try again.",
        )

    warnings = _build_concentration_warnings(holdings, raw.get("correlation_matrix"))

    risk_score = raw.get("risk_score", 5)
    weights = list(holdings.values())
    hhi = sum(w**2 for w in weights)
    diversification_score = max(0, min(100, int((1 - hhi) * 100)))

    return {
        "risk_score": risk_score,
        "risk_label": _risk_score_label(risk_score),
        "recommendation": raw.get("recommendation", ""),
        "diversification_score": diversification_score,
        "concentration_warnings": warnings,
        "metrics": {
            "portfolio_volatility": raw.get("portfolio_volatility"),
            "portfolio_beta": raw.get("portfolio_beta"),
            "sharpe_ratio": raw.get("sharpe_ratio"),
            "sortino_ratio": raw.get("sortino_ratio"),
            "max_drawdown": raw.get("max_drawdown"),
            "var_95": raw.get("var_95"),
            "cvar_95": raw.get("cvar_95"),
            "calmar_ratio": raw.get("calmar_ratio"),
            "r_squared": raw.get("r_squared"),
        },
        "stress_tests": raw.get("stress_test_results", {}),
        "position_count": len(holdings),
        "strategy_name": body.strategy_name,
    }
