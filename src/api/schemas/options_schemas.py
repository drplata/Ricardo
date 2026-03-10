"""Options trading schemas — extracted from routes/options.py."""

from enum import StrEnum

from pydantic import BaseModel, Field


class OptionTypeEnum(StrEnum):
    call = "call"
    put = "put"


class StrategyTypeEnum(StrEnum):
    long_call = "long_call"
    long_put = "long_put"
    short_call = "short_call"
    short_put = "short_put"
    covered_call = "covered_call"
    protective_put = "protective_put"
    collar = "collar"
    bull_call_spread = "bull_call_spread"
    bear_put_spread = "bear_put_spread"
    bull_put_spread = "bull_put_spread"
    bear_call_spread = "bear_call_spread"
    long_straddle = "long_straddle"
    short_straddle = "short_straddle"
    long_strangle = "long_strangle"
    short_strangle = "short_strangle"
    iron_condor = "iron_condor"
    iron_butterfly = "iron_butterfly"


class OutlookEnum(StrEnum):
    bullish = "bullish"
    bearish = "bearish"
    neutral = "neutral"
    volatile = "volatile"


class RiskToleranceEnum(StrEnum):
    low = "low"
    moderate = "moderate"
    high = "high"


class PriceOptionRequest(BaseModel):
    """Request to price an option."""

    option_type: OptionTypeEnum
    stock_price: float = Field(..., gt=0, description="Current stock price")
    strike: float = Field(..., gt=0, description="Strike price")
    days_to_expiry: int = Field(..., ge=1, le=730, description="Days until expiration")
    volatility: float = Field(..., gt=0, le=5, description="Annual volatility (e.g., 0.30 for 30%)")


class ImpliedVolRequest(BaseModel):
    """Request to calculate implied volatility."""

    option_type: OptionTypeEnum
    market_price: float = Field(..., gt=0, description="Current market price of option")
    stock_price: float = Field(..., gt=0, description="Current stock price")
    strike: float = Field(..., gt=0, description="Strike price")
    days_to_expiry: int = Field(..., ge=1, le=730, description="Days until expiration")


class BuildStrategyRequest(BaseModel):
    """Request to build an options strategy."""

    strategy_type: StrategyTypeEnum
    underlying_symbol: str = Field(..., min_length=1, max_length=10)
    underlying_price: float = Field(..., gt=0)
    volatility: float = Field(..., gt=0, le=5)
    expiration_days: int = Field(..., ge=1, le=730)
    strike: float | None = Field(None, gt=0, description="Primary strike price")
    width: float | None = Field(None, gt=0, description="Width for spreads")
    put_strike: float | None = Field(None, gt=0, description="Put strike for iron condor")
    call_strike: float | None = Field(None, gt=0, description="Call strike for iron condor")


class OptionPriceResponse(BaseModel):
    """Response with option price and Greeks."""

    option_type: str
    stock_price: float
    strike: float
    days_to_expiry: int
    volatility: float
    theoretical_price: float
    intrinsic_value: float
    time_value: float
    greeks: dict


class ImpliedVolResponse(BaseModel):
    """Response with implied volatility."""

    implied_volatility: float | None
    annualized_percentage: float | None


class OptionsStrategyResponse(BaseModel):
    """Response with options strategy details."""

    name: str
    strategy_type: str
    underlying_symbol: str
    underlying_price: float
    legs: list
    stock_quantity: int
    total_cost: float


class StrategyAnalysisResponse(BaseModel):
    """Response with strategy analysis."""

    strategy_type: str
    cost: float
    max_profit: float | str
    max_loss: float | str
    breakeven_points: list[float]
    pnl_curve: list[dict]
    total_delta: float
    risk_reward_ratio: float


class StrategyRecommendationResponse(BaseModel):
    """Strategy recommendation."""

    strategy: str
    description: str
    risk_level: str
    max_loss: str
