"""
Macro-Economic & Alternative Data API Routes

Endpoints for FRED economic data, international macro (DBnomics), earnings analysis,
and options sentiment.

Endpoints:
    GET  /macro/dashboard               – Economic dashboard (FRED indicators)
    GET  /macro/international           – International macro dashboard (DBnomics)
    GET  /macro/regime                  – Current macro regime classification
    GET  /macro/providers               – Health status of FRED + DBnomics
    GET  /macro/rate/current            – Current risk-free rate (cached, multi-country)
    GET  /macro/series/{series_id}      – Single FRED data series
    GET  /macro/series                  – Multiple FRED series (comma-separated)
    GET  /macro/earnings/upcoming       – Upcoming earnings calendar
    GET  /macro/earnings/{ticker}       – Historical earnings analysis
    GET  /macro/options/{ticker}/sentiment – Put/call ratio & options sentiment
"""

import logging
from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, Request

from src.api.dependencies import get_current_user
from src.api.rate_limit import limiter
from src.config.settings import config
from src.core.memory_cache import TTLCache
from src.tools.alternative_data import (
    EarningsAnalyzer,
    FREDClient,
    OptionsFlowAnalyzer,
)

logger = logging.getLogger(__name__)

router = APIRouter()

# Module-level clients — pass FRED API key from config (DEMO_KEY is rate-limited)
_fred = FREDClient(api_key=config.FRED_API_KEY or None)
_earnings = EarningsAnalyzer()
_options = OptionsFlowAnalyzer()

# Thread-safe in-memory cache with TTL and max-size eviction
_cache = TTLCache(max_size=256, default_ttl=300)


# ── FRED Endpoints ──────────────────────────────────────────────────────────


@router.get("/macro/dashboard", response_model=dict[str, Any])
@limiter.limit("20/minute")
async def get_economic_dashboard(
    request: Request,
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Return a comprehensive economic dashboard.

    Includes key FRED indicators (Fed Funds Rate, 10-Year Treasury,
    yield-curve spread, unemployment, CPI, VIX), generated signals,
    and a simple recession probability estimate.
    """
    key = TTLCache.make_key("macro", endpoint="dashboard")
    cached = _cache.get(key)
    if cached is not None:
        return cached

    try:
        dashboard = _fred.get_economic_dashboard()
        # Ensure JSON-serialisable (pandas Timestamps → ISO strings)
        result = _serialise_dashboard(dashboard)
        _cache.set(key, result)
        return result
    except Exception:
        logger.exception("Error fetching economic dashboard")
        raise HTTPException(status_code=500, detail="Failed to fetch economic dashboard")


@router.get("/macro/international", response_model=dict[str, Any])
@limiter.limit("20/minute")
async def get_international_macro(
    request: Request,
    region: str = Query("eurozone", description="Region: eurozone, uk, japan, china, global"),
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """International macro dashboard powered by DBnomics.

    Returns key economic indicators for the selected region including
    interest rates, inflation, unemployment, and GDP where available.
    """
    valid_regions = {"eurozone", "uk", "japan", "china", "global"}
    if region not in valid_regions:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid region. Must be one of: {', '.join(sorted(valid_regions))}",
        )

    key = TTLCache.make_key("macro", endpoint="international", region=region)
    cached = _cache.get(key)
    if cached is not None:
        return cached

    try:
        from src.services.dbnomics_client import DBnomicsClient

        client = DBnomicsClient()
        dashboard = client.get_economic_dashboard(region=region)
        result = _serialise_international(dashboard)
        _cache.set(key, result, ttl=600)  # 10-min TTL for international data
        return result
    except Exception:
        logger.exception("Error fetching international macro for region=%s", region)
        raise HTTPException(status_code=500, detail="Failed to fetch international macro data")


@router.get("/macro/regime", response_model=dict[str, Any])
@limiter.limit("20/minute")
async def get_macro_regime(
    request: Request,
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Current macro regime classification based on live indicators.

    Returns the overall regime (bull/bear/neutral), underlying signals,
    and confidence level.
    """
    key = TTLCache.make_key("macro", endpoint="regime")
    cached = _cache.get(key)
    if cached is not None:
        return cached

    try:
        from src.services.macro_data_service import MacroDataService

        macro = MacroDataService()
        snapshot = macro.get_macro_snapshot()

        regime, signals = _classify_regime(snapshot)
        result = {
            "regime": regime,
            "signals": signals,
            "snapshot": snapshot,
            "last_updated": datetime.now(UTC).isoformat(),
        }
        _cache.set(key, result, ttl=300)
        return result
    except Exception:
        logger.exception("Error computing macro regime")
        raise HTTPException(status_code=500, detail="Failed to compute macro regime")


@router.get("/macro/providers", response_model=dict[str, Any])
@limiter.limit("10/minute")
async def get_macro_provider_status(
    request: Request,
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Health status of macro data providers (FRED + DBnomics)."""
    key = TTLCache.make_key("macro", endpoint="providers")
    cached = _cache.get(key)
    if cached is not None:
        return cached

    try:
        from src.services.macro_data_service import MacroDataService

        macro = MacroDataService()
        result = macro.get_provider_status()
        _cache.set(key, result, ttl=120)
        return result
    except Exception:
        logger.exception("Error checking macro provider status")
        raise HTTPException(status_code=500, detail="Failed to check provider status")


@router.get("/macro/rate/current", response_model=dict[str, Any])
@limiter.limit("30/minute")
async def get_current_rate(
    request: Request,
    country: str = Query("US", description="Country: US, EU, UK, JP"),
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Current risk-free rate for the given country.

    Returns the live government bond yield (10Y for US, ECB rate for EU, etc.)
    with source and fallback information.  Cached for 1 hour.
    """
    valid_countries = {"US", "EU", "UK", "JP", "CN"}
    country = country.upper()
    if country not in valid_countries:
        raise HTTPException(
            status_code=400,
            detail=f"Invalid country. Must be one of: {', '.join(sorted(valid_countries))}",
        )

    key = TTLCache.make_key("macro", endpoint="rate_current", country=country)
    cached = _cache.get(key)
    if cached is not None:
        return cached

    try:
        from src.services.macro_data_service import MacroDataService

        macro = MacroDataService()
        rate = macro.get_risk_free_rate(country)
        inflation = macro.get_inflation_rate(country)
        growth = macro.get_dynamic_growth_rate(country)

        result = {
            "country": country,
            "risk_free_rate": round(rate, 4),
            "risk_free_rate_pct": round(rate * 100, 2),
            "inflation_rate": round(inflation, 4),
            "inflation_rate_pct": round(inflation * 100, 2),
            "estimated_growth_rate": round(growth, 4),
            "estimated_growth_rate_pct": round(growth * 100, 2),
            "last_updated": datetime.now(UTC).isoformat(),
        }
        _cache.set(key, result, ttl=3600)  # 1h TTL — rates rarely change intraday
        return result
    except Exception:
        logger.exception("Error fetching current rate for country=%s", country)
        raise HTTPException(status_code=500, detail="Failed to fetch current rate")


@router.get("/macro/series/{series_id}", response_model=dict[str, Any])
@limiter.limit("20/minute")
async def get_fred_series(
    request: Request,
    series_id: str,
    limit: int = Query(100, ge=1, le=5000, description="Max number of observations"),
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Return a single FRED data series.

    The ``series_id`` must be a valid FRED identifier (e.g. ``DFF``,
    ``UNRATE``, ``CPIAUCSL``).
    """
    key = TTLCache.make_key("macro", endpoint="series", series_id=series_id, limit=limit)
    cached = _cache.get(key)
    if cached is not None:
        return cached

    try:
        series = _fred.get_series(series_id)
        if series.empty:
            raise HTTPException(
                status_code=404,
                detail=f"No data found for FRED series: {series_id}",
            )

        # Trim to requested limit (most recent observations)
        series = series.tail(limit)

        result = {
            "series_id": series_id,
            "name": _fred.INDICATORS.get(series_id, series_id),
            "count": len(series),
            "observations": [
                {"date": idx.isoformat(), "value": float(val)} for idx, val in series.items()
            ],
        }
        _cache.set(key, result)
        return result
    except HTTPException:
        raise
    except Exception:
        logger.exception("Error fetching FRED series %s", series_id)
        raise HTTPException(status_code=500, detail="Failed to fetch FRED series")


@router.get("/macro/series", response_model=dict[str, Any])
@limiter.limit("20/minute")
async def get_fred_multiple_series(
    request: Request,
    ids: str = Query(..., description="Comma-separated FRED series IDs (e.g. DFF,UNRATE,VIXCLS)"),
    limit: int = Query(100, ge=1, le=5000, description="Max observations per series"),
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Return multiple FRED data series in one request.

    Pass series IDs as a comma-separated ``ids`` query parameter.
    """
    series_ids = [s.strip().upper() for s in ids.split(",") if s.strip()]
    if not series_ids:
        raise HTTPException(status_code=400, detail="No series IDs provided")
    if len(series_ids) > 20:
        raise HTTPException(status_code=400, detail="Maximum 20 series per request")

    key = TTLCache.make_key("macro", endpoint="multi_series", ids=",".join(series_ids), limit=limit)
    cached = _cache.get(key)
    if cached is not None:
        return cached

    try:
        df = _fred.get_multiple_series(series_ids)
        result: dict[str, Any] = {"series": {}}

        for sid in series_ids:
            if sid in df.columns:
                col = df[sid].dropna().tail(limit)
                result["series"][sid] = {
                    "name": _fred.INDICATORS.get(sid, sid),
                    "count": len(col),
                    "observations": [
                        {"date": idx.isoformat(), "value": float(val)} for idx, val in col.items()
                    ],
                }
            else:
                result["series"][sid] = {"name": sid, "count": 0, "observations": []}

        _cache.set(key, result)
        return result
    except Exception:
        logger.exception("Error fetching multiple FRED series")
        raise HTTPException(status_code=500, detail="Failed to fetch FRED series")


# ── Earnings Endpoints ──────────────────────────────────────────────────────


@router.get("/macro/earnings/upcoming", response_model=dict[str, Any])
@limiter.limit("20/minute")
async def get_upcoming_earnings(
    request: Request,
    days_ahead: int = Query(14, ge=1, le=90, description="Days ahead to look for earnings"),
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Return upcoming earnings announcements.

    Uses ``EarningsAnalyzer.get_earnings_calendar`` to retrieve the
    calendar for the next ``days_ahead`` days.
    """
    try:
        start = datetime.now(UTC)
        end = start + timedelta(days=days_ahead)
        calendar = _earnings.get_earnings_calendar(start_date=start, end_date=end)

        # Ensure dates are serialisable
        entries = []
        for entry in calendar:
            entries.append(
                {
                    "date": entry["date"].isoformat()
                    if isinstance(entry["date"], datetime)
                    else str(entry["date"]),
                    "tickers": entry.get("tickers", []),
                    "market_cap_total": entry.get("market_cap_total"),
                }
            )

        return {
            "days_ahead": days_ahead,
            "count": len(entries),
            "earnings": entries,
        }
    except Exception:
        logger.exception("Error fetching upcoming earnings")
        raise HTTPException(status_code=500, detail="Failed to fetch earnings calendar")


@router.get("/macro/earnings/{ticker}", response_model=dict[str, Any])
@limiter.limit("20/minute")
async def get_earnings_history(
    request: Request,
    ticker: str,
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Return historical earnings analysis for a ticker.

    Wraps ``EarningsAnalyzer.analyze_earnings_history`` which returns
    beat/miss stats, average surprise percentage, and an interpretation.
    """
    key = TTLCache.make_key("macro", endpoint="earnings_history", ticker=ticker.upper())
    cached = _cache.get(key)
    if cached is not None:
        return cached

    try:
        analysis = _earnings.analyze_earnings_history(ticker=ticker)
        if "error" in analysis:
            raise HTTPException(status_code=404, detail=analysis["error"])
        _cache.set(key, analysis)
        return analysis
    except HTTPException:
        raise
    except Exception:
        logger.exception("Error fetching earnings history for %s", ticker)
        raise HTTPException(status_code=500, detail="Failed to fetch earnings history")


# ── Options Endpoints ───────────────────────────────────────────────────────


@router.get("/macro/options/{ticker}/sentiment", response_model=dict[str, Any])
@limiter.limit("20/minute")
async def get_options_sentiment(
    request: Request,
    ticker: str,
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Return put/call ratio and options-derived sentiment for a ticker.

    Wraps ``OptionsFlowAnalyzer.analyze_put_call_ratio``.
    """
    key = TTLCache.make_key("macro", endpoint="options_sentiment", ticker=ticker.upper())
    cached = _cache.get(key)
    if cached is not None:
        return cached

    try:
        sentiment = _options.analyze_put_call_ratio(ticker=ticker)
        if "error" in sentiment:
            raise HTTPException(status_code=404, detail=sentiment["error"])
        _cache.set(key, sentiment)
        return sentiment
    except HTTPException:
        raise
    except Exception:
        logger.exception("Error fetching options sentiment for %s", ticker)
        raise HTTPException(status_code=500, detail="Failed to fetch options sentiment")


# ── Helpers ─────────────────────────────────────────────────────────────────


def _serialise_dashboard(dashboard: dict[str, Any]) -> dict[str, Any]:
    """Make the dashboard dict JSON-serialisable.

    Converts any remaining pandas Timestamps or numpy types to plain
    Python types.
    """
    import math

    result: dict[str, Any] = {
        "recession_probability": dashboard.get("recession_probability", 0),
        "signals": dashboard.get("signals", []),
        "indicators": {},
    }

    for ind_id, ind_data in dashboard.get("indicators", {}).items():
        clean: dict[str, Any] = {"name": ind_data.get("name", ind_id)}
        for k in ("current", "prev_month", "prev_year", "percentile"):
            val = ind_data.get(k)
            if val is not None:
                try:
                    val = float(val)
                    if math.isnan(val) or math.isinf(val):
                        val = None
                except (TypeError, ValueError):
                    val = None
            clean[k] = val

        # CPI (CPIAUCSL) is an absolute index level — convert to YoY % change
        # so the frontend label "CPI (YoY)" displays a meaningful percentage.
        if ind_id == "CPIAUCSL" and clean.get("current") and clean.get("prev_year"):
            yoy_pct = ((clean["current"] - clean["prev_year"]) / clean["prev_year"]) * 100
            clean["value"] = round(yoy_pct, 2)
        else:
            # Frontend IndicatorEntry expects { value, date, name }
            clean["value"] = clean.get("current", 0) or 0

        clean["date"] = datetime.now(UTC).isoformat()
        result["indicators"][ind_id] = clean

    result["last_updated"] = datetime.now(UTC).isoformat()
    return result


def _serialise_international(dashboard: dict[str, Any]) -> dict[str, Any]:
    """Serialise DBnomics international dashboard for JSON response."""
    import math

    result: dict[str, Any] = {
        "region": dashboard.get("region", "unknown"),
        "indicators": {},
        "signals": dashboard.get("signals", []),
    }

    for ind_id, ind_data in dashboard.get("indicators", {}).items():
        clean: dict[str, Any] = {
            "name": ind_data.get("name", ind_id),
            "unit": ind_data.get("unit", ""),
            "frequency": ind_data.get("frequency", "M"),
            "last_date": ind_data.get("last_date", ""),
        }
        for k in ("current", "prev_month", "prev_year"):
            val = ind_data.get(k)
            if val is not None:
                try:
                    val = float(val)
                    if math.isnan(val) or math.isinf(val):
                        val = None
                except (TypeError, ValueError):
                    val = None
            clean[k] = val

        # Provide value/date for frontend IndicatorEntry compatibility
        clean["value"] = clean.get("current", 0) or 0
        clean["date"] = clean.get("last_date", datetime.now(UTC).isoformat())
        result["indicators"][ind_id] = clean

    result["last_updated"] = datetime.now(UTC).isoformat()
    return result


def _classify_regime(
    snapshot: dict[str, float],
) -> tuple[str, list[dict[str, str]]]:
    """Classify macro regime from a snapshot dict.

    Returns (regime_label, list_of_signal_dicts).
    """
    signals: list[dict[str, str]] = []
    vix = snapshot.get("vix", 20.0)
    spread = snapshot.get("yield_spread", 0.5)
    recession_prob = snapshot.get("recession_probability", 0)
    credit = snapshot.get("credit_spread", 4.0)

    # VIX classification
    if vix > 30:
        signals.append({"indicator": "VIX", "signal": "Crisis", "detail": f"VIX={vix:.1f}"})
    elif vix > 20:
        signals.append(
            {"indicator": "VIX", "signal": "Elevated Volatility", "detail": f"VIX={vix:.1f}"}
        )
    else:
        signals.append({"indicator": "VIX", "signal": "Calm", "detail": f"VIX={vix:.1f}"})

    # Yield curve
    if spread < 0:
        signals.append(
            {"indicator": "Yield Curve", "signal": "Inverted", "detail": f"Spread={spread:.2f}%"}
        )
    elif spread < 0.5:
        signals.append(
            {"indicator": "Yield Curve", "signal": "Flat", "detail": f"Spread={spread:.2f}%"}
        )
    else:
        signals.append(
            {"indicator": "Yield Curve", "signal": "Normal", "detail": f"Spread={spread:.2f}%"}
        )

    # Credit spreads
    if credit > 6:
        signals.append(
            {"indicator": "Credit", "signal": "Stress", "detail": f"HY OAS={credit:.1f}%"}
        )
    elif credit > 4:
        signals.append(
            {"indicator": "Credit", "signal": "Watchful", "detail": f"HY OAS={credit:.1f}%"}
        )
    else:
        signals.append(
            {"indicator": "Credit", "signal": "Healthy", "detail": f"HY OAS={credit:.1f}%"}
        )

    # Composite regime
    bearish_count = sum(1 for s in signals if s["signal"] in ("Crisis", "Inverted", "Stress"))
    bullish_count = sum(1 for s in signals if s["signal"] in ("Calm", "Normal", "Healthy"))

    if bearish_count >= 2 or recession_prob > 50:
        regime = "bear"
    elif bullish_count >= 2 and recession_prob < 25:
        regime = "bull"
    else:
        regime = "neutral"

    return regime, signals
