"""
Options Trading API Routes

Endpoints for options pricing, Greeks, and strategy building.
"""

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from src.api.dependencies import get_current_user
from src.api.rate_limit import limiter
from src.database.models import User
from src.services.options_service import (
    OptionType,
    StrategyType,
    get_options_service,
)

logger = logging.getLogger(__name__)
router = APIRouter(tags=["Options"])


_PRICE_TOLERANCE = 0.10  # 10 % max deviation from market


def _validate_price_against_market(
    symbol: str, submitted_price: float, *, hard: bool = True
) -> str | None:
    """Validate submitted price against live market data.

    When *hard* is True (default), raises HTTPException 400 if the price
    deviates more than ``_PRICE_TOLERANCE`` from the current market price.
    When *hard* is False, returns a warning string instead.

    Returns None if within tolerance or if market data is unavailable.
    """
    try:
        from src.services.data_provider_router import get_data_router

        router_svc = get_data_router()
        quote = router_svc.get_quote(symbol)
        market_price = quote.get("current_price") or quote.get("price")
        if market_price and market_price > 0:
            deviation = abs(submitted_price - market_price) / market_price
            if deviation > _PRICE_TOLERANCE:
                msg = (
                    f"Submitted price ${submitted_price:.2f} deviates "
                    f"{deviation:.0%} from market price ${market_price:.2f} "
                    f"(max {_PRICE_TOLERANCE:.0%} allowed)"
                )
                logger.warning(
                    "Price deviation for %s: submitted=%.2f market=%.2f (%.1f%%)",
                    symbol,
                    submitted_price,
                    market_price,
                    deviation * 100,
                )
                if hard:
                    raise HTTPException(status_code=400, detail=msg)
                return msg
    except HTTPException:
        raise  # Re-raise our own 400
    except Exception:
        pass  # Non-critical — don't block pricing on market data failures
    return None


from src.api.schemas.options_schemas import (
    BuildStrategyRequest,
    ImpliedVolRequest,
    ImpliedVolResponse,
    OptionPriceResponse,
    OptionsStrategyResponse,
    OptionTypeEnum,
    OutlookEnum,
    PriceOptionRequest,
    RiskToleranceEnum,
    StrategyAnalysisResponse,
    StrategyRecommendationResponse,
)

# =============================================================================
# ENDPOINTS
# =============================================================================


@router.post("/price", response_model=OptionPriceResponse)
@limiter.limit("20/minute")
def price_option(
    request: Request,
    body: PriceOptionRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Calculate theoretical option price and Greeks using Black-Scholes model.

    Returns the theoretical price along with all Greeks (Delta, Gamma, Theta, Vega, Rho).
    """
    service = get_options_service()
    option_type = OptionType.CALL if body.option_type == OptionTypeEnum.call else OptionType.PUT

    result = service.price_option(
        option_type=option_type,
        stock_price=body.stock_price,
        strike=body.strike,
        days_to_expiry=body.days_to_expiry,
        volatility=body.volatility,
    )

    return result


@router.post("/implied-volatility", response_model=ImpliedVolResponse)
@limiter.limit("20/minute")
def calculate_implied_volatility(
    request: Request,
    body: ImpliedVolRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Calculate implied volatility from market price.

    Uses Newton-Raphson method to solve for the volatility that makes
    the Black-Scholes price equal to the market price.
    """
    service = get_options_service()
    option_type = OptionType.CALL if body.option_type == OptionTypeEnum.call else OptionType.PUT

    iv = service.calculate_iv(
        option_type=option_type,
        market_price=body.market_price,
        stock_price=body.stock_price,
        strike=body.strike,
        days_to_expiry=body.days_to_expiry,
    )

    return {
        "implied_volatility": round(iv, 4) if iv else None,
        "annualized_percentage": round(iv * 100, 2) if iv else None,
    }


@router.post("/strategy/build", response_model=OptionsStrategyResponse)
@limiter.limit("20/minute")
def build_strategy(
    request: Request,
    body: BuildStrategyRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Build an options strategy with specified parameters.

    Supports various strategies including:
    - Single leg: Long/short calls and puts
    - Covered: Covered call, protective put, collar
    - Spreads: Bull/bear call/put spreads
    - Volatility: Straddles, strangles
    - Advanced: Iron condor, iron butterfly
    """
    service = get_options_service()

    try:
        strategy_type = StrategyType(body.strategy_type.value)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid strategy type: {body.strategy_type}")

    kwargs = {}
    if body.strike:
        kwargs["strike"] = body.strike
    if body.width:
        kwargs["width"] = body.width
    if body.put_strike:
        kwargs["put_strike"] = body.put_strike
    if body.call_strike:
        kwargs["call_strike"] = body.call_strike

    # Hard-validate price against market data (raises 400 if >10% deviation)
    _validate_price_against_market(body.underlying_symbol.upper(), body.underlying_price)

    try:
        strategy = service.build_strategy(
            strategy_type=strategy_type,
            underlying_symbol=body.underlying_symbol.upper(),
            underlying_price=body.underlying_price,
            volatility=body.volatility,
            expiration_days=body.expiration_days,
            **kwargs,
        )
        return strategy.to_dict()
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid strategy parameters")


@router.post("/strategy/analyze", response_model=StrategyAnalysisResponse)
@limiter.limit("20/minute")
def analyze_strategy(
    request: Request,
    body: BuildStrategyRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Build and analyze an options strategy.

    Returns:
    - Max profit and loss
    - Breakeven points
    - P&L curve at expiration
    - Risk/reward ratio
    """
    service = get_options_service()

    try:
        strategy_type = StrategyType(body.strategy_type.value)
    except ValueError:
        raise HTTPException(status_code=400, detail=f"Invalid strategy type: {body.strategy_type}")

    kwargs = {}
    if body.strike:
        kwargs["strike"] = body.strike
    if body.width:
        kwargs["width"] = body.width
    if body.put_strike:
        kwargs["put_strike"] = body.put_strike
    if body.call_strike:
        kwargs["call_strike"] = body.call_strike

    # Hard-validate price against market data (raises 400 if >10% deviation)
    _validate_price_against_market(body.underlying_symbol.upper(), body.underlying_price)

    try:
        strategy = service.build_strategy(
            strategy_type=strategy_type,
            underlying_symbol=body.underlying_symbol.upper(),
            underlying_price=body.underlying_price,
            volatility=body.volatility,
            expiration_days=body.expiration_days,
            **kwargs,
        )
        return service.analyze_strategy(strategy)
    except ValueError:
        raise HTTPException(status_code=400, detail="Invalid strategy parameters")


@router.get("/strategy/recommendations", response_model=list[StrategyRecommendationResponse])
@limiter.limit("30/minute")
def get_strategy_recommendations(
    request: Request,
    outlook: OutlookEnum = Query(..., description="Market outlook"),
    risk_tolerance: RiskToleranceEnum = Query(..., description="Risk tolerance level"),
    stock_price: float = Query(..., gt=0, description="Current stock price"),
    current_user: User = Depends(get_current_user),
):
    """
    Get strategy recommendations based on market outlook and risk tolerance.

    Outlooks:
    - bullish: Expecting stock to rise
    - bearish: Expecting stock to fall
    - neutral: Expecting stock to stay range-bound
    - volatile: Expecting big move in either direction
    """
    service = get_options_service()

    recommendations = service.get_strategy_recommendations(
        outlook=outlook.value,
        risk_tolerance=risk_tolerance.value,
        stock_price=stock_price,
    )

    return [
        {
            "strategy": rec["strategy"].value,
            "description": rec["description"],
            "risk_level": rec["risk_level"],
            "max_loss": rec["max_loss"],
        }
        for rec in recommendations
    ]


@router.get("/greeks/explain", response_model=dict[str, Any])
@limiter.limit("30/minute")
def explain_greeks(request: Request, current_user: User = Depends(get_current_user)):
    """
    Get explanations of option Greeks.
    """
    return {
        "greeks": [
            {
                "name": "Delta",
                "symbol": "Δ",
                "description": "Rate of change of option price with respect to underlying price",
                "range": "Call: 0 to 1, Put: -1 to 0",
                "interpretation": "A delta of 0.50 means option price moves $0.50 for every $1 move in stock",
            },
            {
                "name": "Gamma",
                "symbol": "Γ",
                "description": "Rate of change of delta with respect to underlying price",
                "range": "Always positive for long options",
                "interpretation": "Higher gamma means delta changes more rapidly",
            },
            {
                "name": "Theta",
                "symbol": "Θ",
                "description": "Rate of time decay (option value lost per day)",
                "range": "Usually negative for long options",
                "interpretation": "Theta of -0.05 means option loses $0.05 per day",
            },
            {
                "name": "Vega",
                "symbol": "ν",
                "description": "Sensitivity to volatility changes",
                "range": "Always positive for long options",
                "interpretation": "Vega of 0.10 means option gains $0.10 for 1% increase in IV",
            },
            {
                "name": "Rho",
                "symbol": "ρ",
                "description": "Sensitivity to interest rate changes",
                "range": "Positive for calls, negative for puts",
                "interpretation": "Usually the least significant Greek",
            },
        ]
    }


@router.get("/strategies/list", response_model=dict[str, Any])
@limiter.limit("30/minute")
def list_available_strategies(request: Request, current_user: User = Depends(get_current_user)):
    """
    List all available options strategies with descriptions.
    """
    return {
        "strategies": [
            {
                "type": "long_call",
                "name": "Long Call",
                "legs": 1,
                "outlook": "Bullish",
                "risk": "Premium paid",
                "reward": "Unlimited",
            },
            {
                "type": "long_put",
                "name": "Long Put",
                "legs": 1,
                "outlook": "Bearish",
                "risk": "Premium paid",
                "reward": "Strike - premium",
            },
            {
                "type": "covered_call",
                "name": "Covered Call",
                "legs": "1 + 100 shares",
                "outlook": "Neutral to slightly bullish",
                "risk": "Stock can go to zero",
                "reward": "Premium + (strike - stock price)",
            },
            {
                "type": "protective_put",
                "name": "Protective Put",
                "legs": "1 + 100 shares",
                "outlook": "Bullish with downside protection",
                "risk": "Premium + (stock price - strike)",
                "reward": "Unlimited",
            },
            {
                "type": "bull_call_spread",
                "name": "Bull Call Spread",
                "legs": 2,
                "outlook": "Moderately bullish",
                "risk": "Net premium paid",
                "reward": "Strike difference - net premium",
            },
            {
                "type": "bear_put_spread",
                "name": "Bear Put Spread",
                "legs": 2,
                "outlook": "Moderately bearish",
                "risk": "Net premium paid",
                "reward": "Strike difference - net premium",
            },
            {
                "type": "long_straddle",
                "name": "Long Straddle",
                "legs": 2,
                "outlook": "Expecting big move (either direction)",
                "risk": "Total premium paid",
                "reward": "Unlimited",
            },
            {
                "type": "iron_condor",
                "name": "Iron Condor",
                "legs": 4,
                "outlook": "Neutral (expecting low volatility)",
                "risk": "Width - net premium received",
                "reward": "Net premium received",
            },
        ]
    }
