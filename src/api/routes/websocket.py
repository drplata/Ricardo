"""
WebSocket API Routes

Provides WebSocket endpoints for real-time data streaming.
Handles connection management, subscriptions, and message routing.

Batch 11 additions:
- /ws/analysis endpoint — deep analysis with progress streaming
- Near-real-time technical indicator updates after analysis completes
"""

import asyncio
import json
import logging
import math
from concurrent.futures import ThreadPoolExecutor, as_completed
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Query, WebSocket, WebSocketDisconnect

from src.api.dependencies import get_current_user_ws
from src.services.websocket_service import (
    Channel,
    get_websocket_service,
)

logger = logging.getLogger(__name__)

router = APIRouter()


# =============================================================================
# WEBSOCKET ENDPOINTS
# =============================================================================


@router.websocket("/stream")
async def websocket_stream(
    websocket: WebSocket,
    token: str = Query(..., description="JWT access token"),
):
    """
    Main WebSocket endpoint for real-time data streaming.

    Connect with: ws://host/api/v1/ws/stream?token=<jwt_token>

    Message Format (JSON):
    ```json
    {
        "type": "subscribe|unsubscribe|heartbeat",
        "channel": "quotes|trades|bars|portfolio|orders|alerts|news",
        "data": {
            "symbols": ["AAPL", "GOOGL"]  // For quotes/trades/bars
        }
    }
    ```

    Response Format:
    ```json
    {
        "type": "quote|trade|bar|portfolio_update|alert|notification",
        "channel": "quotes|trades|...",
        "data": {...},
        "timestamp": "2026-02-02T10:00:00Z",
        "message_id": "uuid"
    }
    ```
    """
    # Authenticate user from token
    user = await get_current_user_ws(token)
    if not user:
        await websocket.close(code=4001, reason="Unauthorized")
        return

    # Get WebSocket service and handle connection
    ws_service = get_websocket_service()
    await ws_service.handle_connection(websocket, user.id)


@router.websocket("/public")
async def websocket_public(websocket: WebSocket):
    """
    Public WebSocket endpoint for market data (no auth required).

    Limited to:
    - Major index quotes (SPY, QQQ, DIA)
    - Market status updates
    - System announcements

    Connect with: ws://host/api/v1/ws/public
    """
    ws_service = get_websocket_service()

    # Use a special "anonymous" user ID for public connections
    await ws_service.handle_connection(websocket, "anonymous")


# =============================================================================
# DEEP ANALYSIS WEBSOCKET ENDPOINT (Batch 11)
# =============================================================================

# Dedicated executor for WS-triggered analysis (2 workers max to limit load)
_ws_analysis_executor = ThreadPoolExecutor(max_workers=2, thread_name_prefix="ws-analysis")


def _safe_float(value):
    """Return None if value is inf/nan, otherwise return value."""
    if value is None:
        return None
    if isinstance(value, float) and (math.isnan(value) or math.isinf(value)):
        return None
    return value


async def _send_ws_json(websocket: WebSocket, msg_type: str, data: dict) -> bool:
    """Send a typed JSON message over WebSocket. Returns False on failure."""
    try:
        await websocket.send_json(
            {"type": msg_type, "data": data, "ts": datetime.now(UTC).isoformat()}
        )
        return True
    except Exception:
        return False


async def _run_deep_analysis_ws(
    websocket: WebSocket,
    symbol: str,
    user_id: int,
    force_refresh: bool = False,
    wacc: float | None = None,
) -> None:
    """Run deep analysis with phase-by-phase progress over WebSocket.

    Protocol:
      → {"type": "analysis_start", "data": {"symbol": "AAPL", "phases": [...]}}
      → {"type": "analysis_progress", "data": {"phase": "fundamental", "progress": 33, ...}}
      → {"type": "analysis_progress", "data": {"phase": "technical", "progress": 66, ...}}
      → {"type": "analysis_progress", "data": {"phase": "sentiment", "progress": 90, ...}}
      → {"type": "analysis_complete", "data": {"symbol": "AAPL", "result": {...}}}
    or
      → {"type": "analysis_error", "data": {"symbol": "AAPL", "error": "..."}}
    """
    from src.services.analysis_service import AnalysisService

    service = AnalysisService(wacc=wacc)
    phases = ["fundamental", "technical", "sentiment", "scoring"]

    # Announce start
    await _send_ws_json(
        websocket,
        "analysis_start",
        {
            "symbol": symbol,
            "phases": phases,
            "force_refresh": force_refresh,
        },
    )

    # Check cache first
    if not force_refresh:
        cached = service.get_cached_analysis(symbol, user_id)
        if cached:
            await _send_ws_json(
                websocket,
                "analysis_progress",
                {
                    "symbol": symbol,
                    "phase": "cache_hit",
                    "progress": 100,
                    "message": "Retrieved from cache",
                },
            )
            result_dict = _build_result_dict(symbol, cached, from_cache=True)
            await _send_ws_json(
                websocket,
                "analysis_complete",
                {
                    "symbol": symbol,
                    "result": result_dict,
                },
            )
            return

    # Run analyses in parallel with progress callbacks
    start_time = datetime.now(UTC)
    results: dict = {}
    errors: list[str] = []

    loop = asyncio.get_event_loop()

    # Submit all three analyses
    futures = {
        _ws_analysis_executor.submit(service._run_fundamental, symbol): "fundamental",
        _ws_analysis_executor.submit(service._run_technical, symbol): "technical",
        _ws_analysis_executor.submit(service._run_sentiment, symbol): "sentiment",
    }

    completed_count = 0
    for future in as_completed(futures):
        analysis_type = futures[future]
        completed_count += 1
        progress = int((completed_count / 3) * 85)  # 0-85% for the 3 agents

        try:
            result = future.result()
            results[analysis_type] = result

            # Build partial data summary for this phase
            partial = _summarize_phase(analysis_type, result)

            await _send_ws_json(
                websocket,
                "analysis_progress",
                {
                    "symbol": symbol,
                    "phase": analysis_type,
                    "progress": progress,
                    "message": f"{analysis_type.title()} analysis complete",
                    "partial_data": partial,
                },
            )
        except Exception as e:
            errors.append(f"{analysis_type}: {e}")
            logger.warning(f"WS analysis {analysis_type} failed for {symbol}: {e}")
            await _send_ws_json(
                websocket,
                "analysis_progress",
                {
                    "symbol": symbol,
                    "phase": analysis_type,
                    "progress": progress,
                    "message": f"{analysis_type.title()} analysis failed (continuing)",
                },
            )

    # Scoring phase
    await _send_ws_json(
        websocket,
        "analysis_progress",
        {
            "symbol": symbol,
            "phase": "scoring",
            "progress": 90,
            "message": "Calculating composite score and verdict",
        },
    )

    fundamental_result = results.get("fundamental")
    technical_result = results.get("technical")
    sentiment_result = results.get("sentiment")

    overall_score, overall_verdict, overall_confidence = service._calculate_composite(
        fundamental_result, technical_result, sentiment_result
    )
    action = service._determine_action(overall_verdict, overall_confidence)

    # Target / stop-loss
    target_price = None
    stop_loss_price = None
    if fundamental_result and fundamental_result.current_price:
        if fundamental_result.intrinsic_value:
            target_price = fundamental_result.intrinsic_value
        stop_loss_price = fundamental_result.current_price * 0.92

    company_name = None
    if sentiment_result and hasattr(sentiment_result, "company_name"):
        company_name = sentiment_result.company_name

    end_time = datetime.now(UTC)
    duration_ms = int((end_time - start_time).total_seconds() * 1000)

    from src.services.analysis_service import DeepAnalysisResult

    deep_result = DeepAnalysisResult(
        ticker=symbol,
        company_name=company_name,
        fundamental=fundamental_result,
        technical=technical_result,
        sentiment=sentiment_result,
        overall_score=overall_score,
        overall_verdict=overall_verdict,
        overall_confidence=overall_confidence,
        action=action,
        target_price=target_price,
        stop_loss_price=stop_loss_price,
        analyzed_at=end_time,
        from_cache=False,
        analysis_duration_ms=duration_ms,
    )

    # Save to DB (fire and forget in thread)
    loop.run_in_executor(None, service._save_analysis, deep_result, user_id)

    result_dict = _build_result_dict(symbol, deep_result, from_cache=False)
    await _send_ws_json(
        websocket,
        "analysis_complete",
        {
            "symbol": symbol,
            "result": result_dict,
        },
    )


def _build_result_dict(symbol: str, result, from_cache: bool) -> dict:
    """Build the final result dict matching the REST /deep endpoint shape."""
    return {
        "symbol": symbol,
        "timestamp": datetime.now(UTC).isoformat(),
        "analysis": result.to_dict(),
        "action": result.action,
        "target_price": _safe_float(result.target_price),
        "stop_loss_price": _safe_float(result.stop_loss_price),
        "overall_score": _safe_float(result.overall_score),
        "overall_confidence": _safe_float(result.overall_confidence),
        "from_cache": from_cache,
        "analysis_duration_ms": result.analysis_duration_ms,
        "disclaimer": "This is AI-generated analysis and not financial advice.",
    }


def _summarize_phase(phase: str, result) -> dict | None:
    """Extract a lightweight summary from a completed phase for progress display."""
    if result is None:
        return None
    try:
        if phase == "fundamental":
            return {
                "current_price": _safe_float(getattr(result, "current_price", None)),
                "intrinsic_value": _safe_float(getattr(result, "intrinsic_value", None)),
                "verdict": getattr(result, "verdict", None),
                "score": _safe_float(getattr(result, "score", None)),
            }
        elif phase == "technical":
            return {
                "signal": getattr(result, "signal", None),
                "score": _safe_float(getattr(result, "score", None)),
                "trend": getattr(result, "trend", None),
                "rsi": _safe_float(
                    result.indicators.get("rsi")
                    if hasattr(result, "indicators") and isinstance(result.indicators, dict)
                    else None
                ),
            }
        elif phase == "sentiment":
            return {
                "score": _safe_float(getattr(result, "score", None)),
                "verdict": getattr(result, "verdict", None),
                "news_count": getattr(result, "article_count", None),
            }
    except Exception as e:
        logger.debug("Failed to extract analysis summary for phase %s: %s", phase, e)
    return None


async def _stream_technical_updates(
    websocket: WebSocket,
    symbol: str,
    interval_seconds: int = 30,
) -> None:
    """Stream near-real-time technical indicator recalculations.

    After deep analysis completes, continuously recalculate key technical
    indicators (RSI, MACD, SMA) and push updates every `interval_seconds`.
    Runs until the client disconnects or sends an unsubscribe message.
    """
    from src.agents.technical_analyst import TechnicalAnalystAgent

    agent = TechnicalAnalystAgent()
    logger.info(f"Starting technical update stream for {symbol}")

    try:
        while True:
            await asyncio.sleep(interval_seconds)
            try:
                analysis = await asyncio.to_thread(
                    agent.analyze, symbol, "1D", ["sma", "rsi", "macd"]
                )
                if analysis:
                    indicators = {
                        "signal": getattr(analysis, "signal", None),
                        "score": _safe_float(getattr(analysis, "score", None)),
                        "trend": getattr(analysis, "trend", None),
                    }
                    if hasattr(analysis, "indicators") and isinstance(analysis.indicators, dict):
                        for key in ("rsi", "macd", "macd_signal", "sma_20", "sma_50", "sma_200"):
                            indicators[key] = _safe_float(analysis.indicators.get(key))

                    await _send_ws_json(
                        websocket,
                        "technical_update",
                        {
                            "symbol": symbol,
                            "indicators": indicators,
                            "timestamp": datetime.now(UTC).isoformat(),
                        },
                    )
            except Exception as e:
                logger.warning(f"Technical update failed for {symbol}: {e}")
    except asyncio.CancelledError:
        logger.info(f"Technical update stream cancelled for {symbol}")
    except Exception:
        logger.debug(f"Technical update stream ended for {symbol}")


async def _handle_analyze(websocket: WebSocket, data: dict, user) -> None:
    """Handle 'analyze' message type."""
    symbol = (data.get("symbol") or "").upper()
    if not symbol or len(symbol) > 10:
        await _send_ws_json(
            websocket,
            "analysis_error",
            {"error": "Invalid symbol", "symbol": symbol},
        )
        return

    force_refresh = bool(data.get("force_refresh", False))

    # Extract optional WACC
    wacc_raw = data.get("wacc")
    wacc_value: float | None = None
    if isinstance(wacc_raw, (int, float)) and 0 < wacc_raw <= 1:
        wacc_value = float(wacc_raw)

    # Credit check
    try:
        from src.api.dependencies import get_db as _get_db
        from src.services.billing_service import BillingService

        db = next(_get_db())
        try:
            billing = BillingService(db)
            balance = billing.get_credit_balance(user.id)
            if balance < 20:
                await _send_ws_json(
                    websocket,
                    "analysis_error",
                    {"symbol": symbol, "error": f"Insufficient credits (need 20, have {balance})"},
                )
                return
            billing.deduct_credits(user.id, 20, "deep_analysis")
        finally:
            db.close()
    except Exception as e:
        logger.error(f"Credit check failed: {e}")
        await _send_ws_json(
            websocket,
            "analysis_error",
            {"symbol": symbol, "error": "Credit check failed"},
        )
        return

    # Run analysis with progress streaming
    try:
        await _run_deep_analysis_ws(websocket, symbol, user.id, force_refresh, wacc=wacc_value)
    except Exception as e:
        logger.exception(f"WS deep analysis error for {symbol}")
        await _send_ws_json(
            websocket,
            "analysis_error",
            {"symbol": symbol, "error": str(e)},
        )


async def _handle_subscribe_technical(
    websocket: WebSocket, data: dict, technical_task: asyncio.Task | None
) -> asyncio.Task | None:
    """Handle 'subscribe_technical' message type. Returns new technical_task."""
    symbol = (data.get("symbol") or "").upper()
    interval = min(max(int(data.get("interval", 30)), 10), 300)

    # Cancel existing technical stream
    if technical_task and not technical_task.done():
        technical_task.cancel()

    technical_task = asyncio.create_task(_stream_technical_updates(websocket, symbol, interval))
    await _send_ws_json(
        websocket,
        "subscribed",
        {"channel": "technical", "symbol": symbol, "interval": interval},
    )
    return technical_task


async def _handle_unsubscribe_technical(
    websocket: WebSocket, technical_task: asyncio.Task | None
) -> asyncio.Task | None:
    """Handle 'unsubscribe_technical' message type. Returns updated technical_task."""
    if technical_task and not technical_task.done():
        technical_task.cancel()
    await _send_ws_json(websocket, "unsubscribed", {"channel": "technical"})
    return None


@router.websocket("/analysis")
async def websocket_deep_analysis(
    websocket: WebSocket,
    token: str = Query(..., description="JWT access token"),
):
    """
    WebSocket endpoint for deep analysis with real-time progress.

    Connect: ws://host/api/v1/ws/analysis?token=<jwt>

    Client sends:
    ```json
    {"type": "analyze", "data": {"symbol": "AAPL", "force_refresh": false}}
    ```

    Server streams back:
    - analysis_start  → phases list
    - analysis_progress  → per-phase updates with partial data
    - analysis_complete  → full result (same shape as POST /analysis/deep)
    - technical_update  → periodic technical indicator refreshes (opt-in)

    Client can send:
    ```json
    {"type": "subscribe_technical", "data": {"symbol": "AAPL", "interval": 30}}
    {"type": "unsubscribe_technical"}
    {"type": "heartbeat"}
    ```
    """
    user = await get_current_user_ws(token)
    if not user:
        await websocket.close(code=4001, reason="Unauthorized")
        return

    await websocket.accept()
    logger.info(f"WS analysis connected: user={user.id}")

    technical_task: asyncio.Task | None = None

    try:
        while True:
            raw = await websocket.receive_text()

            try:
                msg = json.loads(raw)
            except json.JSONDecodeError:
                await _send_ws_json(websocket, "error", {"error": "Invalid JSON"})
                continue

            msg_type = msg.get("type", "")
            data = msg.get("data", {})

            if msg_type == "heartbeat":
                await _send_ws_json(websocket, "heartbeat", {})
            elif msg_type == "analyze":
                await _handle_analyze(websocket, data, user)
            elif msg_type == "subscribe_technical":
                technical_task = await _handle_subscribe_technical(websocket, data, technical_task)
            elif msg_type == "unsubscribe_technical":
                technical_task = await _handle_unsubscribe_technical(websocket, technical_task)
            else:
                await _send_ws_json(
                    websocket,
                    "error",
                    {"error": f"Unknown message type: {msg_type}"},
                )

    except WebSocketDisconnect:
        logger.info(f"WS analysis client disconnected: user={user.id}")
    except Exception as e:
        logger.error(f"WS analysis error: {e}")
    finally:
        if technical_task and not technical_task.done():
            technical_task.cancel()


# =============================================================================
# REST ENDPOINTS FOR WEBSOCKET MANAGEMENT
# =============================================================================


@router.get("/status", response_model=dict[str, Any])
def get_websocket_status():
    """
    Get WebSocket service status and statistics.

    Returns connection counts and subscribed symbols.
    """
    ws_service = get_websocket_service()
    stats = ws_service.get_stats()

    return {
        "status": "operational",
        "connections": stats["total_connections"],
        "subscribed_symbols_count": stats["subscribed_symbols"],
        "top_symbols": stats["symbols"],
    }


@router.get("/channels", response_model=dict[str, Any])
def list_channels():
    """
    List available subscription channels.

    Returns all channels with descriptions.
    """
    return {
        "channels": [
            {
                "name": Channel.QUOTES.value,
                "description": "Real-time bid/ask quotes",
                "requires_symbols": True,
                "auth_required": True,
            },
            {
                "name": Channel.TRADES.value,
                "description": "Real-time trade executions",
                "requires_symbols": True,
                "auth_required": True,
            },
            {
                "name": Channel.BARS.value,
                "description": "Real-time OHLCV bars (1-minute)",
                "requires_symbols": True,
                "auth_required": True,
            },
            {
                "name": Channel.PORTFOLIO.value,
                "description": "Portfolio value and position updates",
                "requires_symbols": False,
                "auth_required": True,
            },
            {
                "name": Channel.ORDERS.value,
                "description": "Order status updates",
                "requires_symbols": False,
                "auth_required": True,
            },
            {
                "name": Channel.ALERTS.value,
                "description": "Price alerts and notifications",
                "requires_symbols": False,
                "auth_required": True,
            },
            {
                "name": Channel.NEWS.value,
                "description": "Market news and announcements",
                "requires_symbols": False,
                "auth_required": False,
            },
            {
                "name": Channel.ANALYSIS.value,
                "description": "Deep analysis progress and results",
                "requires_symbols": False,
                "auth_required": True,
            },
            {
                "name": Channel.TECHNICAL.value,
                "description": "Near-real-time technical indicator updates",
                "requires_symbols": True,
                "auth_required": True,
            },
        ]
    }
