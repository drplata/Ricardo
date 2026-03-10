"""
Advanced Analytics API Routes (§9 Advanced Analytics — MetaTrader-like)

6 endpoints for OHLCV data, indicator computation, support/resistance,
chart state persistence, and multi-stock comparison.
"""

import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db
from src.api.rate_limit import limiter
from src.database.analytics_models import ChartState
from src.database.models import User

logger = logging.getLogger(__name__)
router = APIRouter()

from src.api.schemas.analytics_schemas import (
    ChartStateIn,
    EntryExitZoneRequest,
    SupportResistanceRequest,
    TickerMonteCarloRequest,
)

# ── OHLCV Data ───────────────────────────────────────────────────────────────


@router.get("/analytics/ohlcv/{ticker}", response_model=dict[str, Any])
@limiter.limit("30/minute")
async def get_ohlcv(
    request: Request,
    ticker: str,
    timeframe: str = Query("1D", description="1min, 5min, 15min, 1hour, 4hour, 1D, 1W, 1M"),
    limit: int = Query(500, ge=10, le=2000),
    current_user: User = Depends(get_current_user),
):
    """Get OHLCV candlestick data for charting."""
    from src.services.analytics_service import fetch_ohlcv

    try:
        bars = await fetch_ohlcv(ticker.upper(), timeframe=timeframe, limit=limit)
        if not bars:
            return {
                "ticker": ticker.upper(),
                "timeframe": timeframe,
                "count": 0,
                "bars": [],
                "message": "No chart data available for this ticker/timeframe",
            }
        return {"ticker": ticker.upper(), "timeframe": timeframe, "count": len(bars), "bars": bars}
    except Exception as e:
        logger.warning("OHLCV fetch error for %s: %s", ticker, e)
        raise HTTPException(status_code=503, detail="Chart data service temporarily unavailable")


# ── Indicators ───────────────────────────────────────────────────────────────


@router.get("/analytics/indicators/{ticker}", response_model=dict[str, Any])
@limiter.limit("30/minute")
async def get_indicators(
    request: Request,
    ticker: str,
    indicators: str = Query("sma", description="Comma-separated indicator names"),
    timeframe: str = Query("1D"),
    limit: int = Query(500, ge=10, le=2000),
    params: str | None = Query(None, description='JSON params, e.g. {"period":20}'),
    current_user: User = Depends(get_current_user),
):
    """Compute one or more technical indicators server-side."""
    import json as json_mod

    from src.services.analytics_service import compute_indicator, fetch_ohlcv

    bars = await fetch_ohlcv(ticker.upper(), timeframe=timeframe, limit=limit)
    if not bars:
        raise HTTPException(status_code=404, detail="No data available")

    parsed_params: dict = {}
    if params:
        try:
            parsed_params = json_mod.loads(params)
        except Exception as e:
            logger.debug("Failed to parse indicator params JSON, using defaults: %s", e)

    names = [n.strip() for n in indicators.split(",")]
    results: dict = {}
    for name in names:
        try:
            results[name] = compute_indicator(bars, name, parsed_params if parsed_params else None)
        except ValueError as e:
            results[name] = {"error": str(e)}
        except Exception as e:
            logger.warning(f"Indicator {name} error: {e}")
            results[name] = {"error": str(e)}

    return {"ticker": ticker.upper(), "timeframe": timeframe, "indicators": results}


# ── Support / Resistance ─────────────────────────────────────────────────────


@router.post("/analytics/support-resistance", response_model=dict[str, Any])
@limiter.limit("20/minute")
async def compute_sr(
    request: Request,
    body: SupportResistanceRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Compute support and resistance levels for a ticker."""
    from src.services.analytics_service import compute_support_resistance

    try:
        result = await compute_support_resistance(
            ticker=body.ticker.upper(),
            period=body.period,
            method=body.method,
        )

        # Cache result
        from datetime import timedelta

        from src.database.analytics_models import SupportResistanceCache

        cache = SupportResistanceCache(
            ticker=body.ticker.upper(),
            period=body.period,
            method=body.method,
            resistance_levels=result.get("resistance_levels"),
            support_levels=result.get("support_levels"),
            current_position=result.get("current_position"),
            expires_at=datetime.now(UTC) + timedelta(hours=4),
        )
        db.add(cache)
        db.commit()

        return {"ticker": body.ticker.upper(), **result}
    except Exception:
        logger.exception("S/R computation error")
        raise HTTPException(
            status_code=500, detail="Support/resistance computation temporarily unavailable"
        )


# ── Entry / Exit Zones (AC-TA-006) ───────────────────────────────────────────


@router.post("/analytics/entry-exit-zones", response_model=dict[str, Any])
@limiter.limit("20/minute")
async def compute_entry_exit(
    request: Request,
    body: EntryExitZoneRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Compute optimal entry and exit zones combining S/R, Fibonacci, ATR, and RSI.

    Returns entry zones, exit zones, stop-loss, risk/reward, and confidence.
    """
    from src.services.analytics_service import compute_entry_exit_zones

    try:
        result = await compute_entry_exit_zones(
            ticker=body.ticker.upper(),
            period=body.period,
        )
        return {"ticker": body.ticker.upper(), **result}
    except Exception:
        logger.exception("Entry/exit zone computation error")
        raise HTTPException(
            status_code=500,
            detail="Entry/exit zone computation temporarily unavailable",
        )


# ── Chart State ──────────────────────────────────────────────────────────────


@router.get("/analytics/chart-state/{ticker}", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_chart_state(
    request: Request,
    ticker: str,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Load saved chart configuration for a ticker."""
    state = (
        db.query(ChartState)
        .filter(ChartState.user_id == current_user.id, ChartState.ticker == ticker.upper())
        .first()
    )
    if not state:
        return {"ticker": ticker.upper(), "saved": False}

    return {
        "ticker": ticker.upper(),
        "saved": True,
        "timeframe": state.timeframe,
        "chart_type": state.chart_type,
        "indicators": state.indicators or [],
        "drawings": state.drawings or [],
        "layout": state.layout,
        "updated_at": state.updated_at.isoformat() if state.updated_at else None,
    }


@router.put("/analytics/chart-state/{ticker}", response_model=dict[str, Any])
@limiter.limit("20/minute")
def save_chart_state(
    request: Request,
    ticker: str,
    body: ChartStateIn,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Save chart configuration for a ticker."""
    state = (
        db.query(ChartState)
        .filter(ChartState.user_id == current_user.id, ChartState.ticker == ticker.upper())
        .first()
    )
    if state:
        state.timeframe = body.timeframe
        state.chart_type = body.chart_type
        state.indicators = body.indicators
        state.drawings = body.drawings
        state.layout = body.layout
        state.updated_at = datetime.now(UTC)
    else:
        state = ChartState(
            user_id=current_user.id,
            ticker=ticker.upper(),
            timeframe=body.timeframe,
            chart_type=body.chart_type,
            indicators=body.indicators,
            drawings=body.drawings,
            layout=body.layout,
        )
        db.add(state)

    db.commit()
    return {"message": "Chart state saved", "ticker": ticker.upper()}


# ── Multi-stock Comparison ───────────────────────────────────────────────────


@router.get("/analytics/compare", response_model=dict[str, Any])
@limiter.limit("20/minute")
async def compare_stocks(
    request: Request,
    tickers: str = Query(..., description="Comma-separated tickers (max 4)"),
    timeframe: str = Query("1D"),
    limit: int = Query(250, ge=10, le=1000),
    current_user: User = Depends(get_current_user),
):
    """Get normalised price data for comparing multiple stocks."""
    from src.services.analytics_service import fetch_ohlcv

    ticker_list = [t.strip().upper() for t in tickers.split(",")][:4]
    if not ticker_list:
        raise HTTPException(status_code=400, detail="Provide at least one ticker")

    comparison: dict = {}
    for t in ticker_list:
        try:
            bars = await fetch_ohlcv(t, timeframe=timeframe, limit=limit)
            if bars:
                base = bars[0]["close"] if bars[0]["close"] else 1
                comparison[t] = {
                    "bars": bars,
                    "normalised": [
                        {"date": b["date"], "value": round((b["close"] / base - 1) * 100, 4)}
                        for b in bars
                    ],
                }
        except Exception as e:
            logger.warning(f"Compare fetch failed for {t}: {e}")
            comparison[t] = {"error": str(e)}

    return {"tickers": ticker_list, "timeframe": timeframe, "data": comparison}


# ── Ticker-Based Monte Carlo Simulation ──────────────────────────────────────


@router.post("/analytics/monte-carlo", response_model=dict[str, Any])
@limiter.limit("10/minute")
async def ticker_monte_carlo(
    request: Request,
    body: TickerMonteCarloRequest,
    current_user: User = Depends(get_current_user),
):
    """
    Run Monte Carlo simulation for a single stock ticker.

    Uses Geometric Brownian Motion with historical returns/volatility.
    Returns percentile paths, risk metrics, and probability estimates.
    """
    from src.models.monte_carlo import MonteCarloSimulation

    try:
        mc = MonteCarloSimulation(
            ticker=body.ticker.upper(),
            num_simulations=body.num_simulations,
            time_horizon=body.time_horizon_days,
        )
        result = mc.simulate()

        if result.errors:
            logger.warning(
                "Monte Carlo partial errors for %s: %s",
                body.ticker,
                result.errors,
            )
            if result.mean_price == 0:
                raise HTTPException(
                    status_code=503,
                    detail=(
                        f"Could not fetch historical data for {body.ticker.upper()}. "
                        "Please try again or use a different ticker."
                    ),
                )

        # Build percentile time-series for fan chart
        price_paths = mc.run_simulation()
        percentile_series: dict[str, list[float]] = {}
        num_steps = min(50, body.time_horizon_days)
        step = max(1, body.time_horizon_days // num_steps)
        import numpy as np

        for label, pct in [("p5", 5), ("p25", 25), ("p50", 50), ("p75", 75), ("p95", 95)]:
            percentile_series[label] = [
                round(float(np.percentile(price_paths[:, i], pct)), 2)
                for i in range(0, body.time_horizon_days + 1, step)
            ]

        return {
            "ticker": body.ticker.upper(),
            "current_price": result.current_price,
            "num_simulations": result.num_simulations,
            "time_horizon_days": result.time_horizon_days,
            "expected_return": result.expected_return,
            "volatility": result.volatility,
            "percentiles": percentile_series,
            "median_final_value": result.median_price,
            "mean_final_value": result.mean_price,
            "probability_of_loss": result.probability_loss,
            "probability_of_gain_10": result.probability_gain_10,
            "probability_of_gain_20": result.probability_gain_20,
            "var_95": round((result.current_price - result.percentile_5) / result.current_price, 4)
            if result.current_price
            else 0,
            "cvar_95": round(
                (result.current_price - result.expected_shortfall) / result.current_price,
                4,
            )
            if result.current_price
            else 0,
            "confidence": result.confidence,
        }

    except HTTPException:
        raise
    except Exception:
        logger.exception("Ticker Monte Carlo error for %s", body.ticker)
        raise HTTPException(
            status_code=500,
            detail="Monte Carlo simulation temporarily unavailable",
        )
