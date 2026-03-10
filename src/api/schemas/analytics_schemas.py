"""Analytics & charting schemas — extracted from routes/analytics_advanced.py, stress_test.py."""

from typing import Any

from pydantic import BaseModel, Field

# ── Advanced Analytics (analytics_advanced.py) ───────────────────────────────


class IndicatorRequest(BaseModel):
    name: str = Field(..., description="Indicator name (sma, ema, rsi, macd, bollinger, etc.)")
    params: dict | None = Field(None, description="Indicator parameters, e.g. {period: 20}")


class SupportResistanceRequest(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=10)
    period: str = Field("3M", pattern="^(1M|3M|6M|1Y|2Y)$")
    method: str = Field("pivot_cluster", pattern="^(pivot_cluster|volume_profile|fractal)$")


class EntryExitZoneRequest(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=10)
    period: str = Field("3M", pattern="^(1M|3M|6M|1Y|2Y)$")


class TickerMonteCarloRequest(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=10)
    num_simulations: int = Field(1000, ge=100, le=10000)
    time_horizon_days: int = Field(252, ge=5, le=756)


class ChartStateIn(BaseModel):
    timeframe: str = Field("1D")
    chart_type: str = Field("candlestick")
    indicators: list[dict] | None = None
    drawings: list[dict] | None = None
    layout: str = Field("single")


# ── Stress Testing (stress_test.py) ─────────────────────────────────────────


class StressTestHoldingInput(BaseModel):
    """A single portfolio holding for stress testing."""

    ticker: str = Field(..., description="Ticker symbol, e.g. AAPL")
    value: float = Field(0, description="Current market value in USD")
    weight: float | None = Field(None, description="Portfolio weight (0-1), optional")


class StressTestRequest(BaseModel):
    """Request body for /analytics/stress-test."""

    portfolio_id: int | None = Field(
        None,
        description="Fetch holdings from this portfolio (mutually exclusive with holdings)",
    )
    holdings: list[StressTestHoldingInput] | None = Field(
        None,
        description="Provide holdings directly (mutually exclusive with portfolio_id)",
    )
    scenario: str = Field(
        ...,
        description=(
            "Scenario type: 'historical', 'custom', 'factor', "
            "'correlation', 'stressed_var', 'reverse'"
        ),
    )
    parameters: dict[str, Any] = Field(
        default_factory=dict,
        description="Scenario-specific parameters",
    )
