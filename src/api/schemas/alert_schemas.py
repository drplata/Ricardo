"""Alert Pydantic schemas."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field


class IndicatorParams(BaseModel):
    """Optional parameters for technical indicator alerts."""

    period: int = Field(14, ge=2, le=200, description="Lookback period for RSI / SMA / Bollinger")
    sma_short: int = Field(20, ge=2, le=200, description="Short SMA window (for crossover)")
    sma_long: int = Field(50, ge=2, le=500, description="Long SMA window (for crossover)")
    bb_window: int = Field(20, ge=2, le=200, description="Bollinger Bands window")
    bb_std: float = Field(2.0, ge=0.5, le=5.0, description="Bollinger Bands std dev multiplier")

    model_config = ConfigDict(extra="forbid")


class AlertCreateSchema(BaseModel):
    ticker: str = Field(..., min_length=1, max_length=20)
    alert_type: str
    threshold: float | None = None
    keyword: str | None = None
    delivery: str = "in_app"
    note: str | None = None
    expires_at: datetime | None = None
    indicator_params: IndicatorParams | None = None

    model_config = ConfigDict(extra="forbid")


class AlertUpdateSchema(BaseModel):
    threshold: float | None = None
    keyword: str | None = None
    delivery: str | None = None
    note: str | None = None
    expires_at: datetime | None = None
    status: str | None = None

    model_config = ConfigDict(extra="forbid")


class AlertResponse(BaseModel):
    id: int
    ticker: str
    alert_type: str
    threshold: float | None = None
    keyword: str | None = None
    delivery: str
    status: str
    note: str | None = None
    expires_at: datetime | None = None
    triggered_at: datetime | None = None
    triggered_value: float | None = None
    created_at: datetime | None = None
    updated_at: datetime | None = None

    model_config = ConfigDict(from_attributes=True, extra="allow")


class AlertListResponse(BaseModel):
    alerts: list[AlertResponse]
    total: int
    skip: int = 0
    limit: int = 50

    model_config = ConfigDict(extra="allow")
