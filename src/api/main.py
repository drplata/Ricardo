"""
FastAPI REST API for Robo-Advisor v5.3

This is the main API layer that enables the PWA frontend.
Provides REST API endpoints for the investment platform.

Key Features:
- Full REST API for all business operations
- JWT-based authentication with refresh tokens
- Rate limiting per endpoint
- Request/response validation via Pydantic
- OpenAPI documentation auto-generated
- CORS configured for PWA

Run with: uvicorn src.api.main:app --reload
"""

import json
import logging
import math
import os
import time
from contextlib import asynccontextmanager
from decimal import Decimal
from typing import Any

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from slowapi import _rate_limit_exceeded_handler
from slowapi.errors import RateLimitExceeded
from starlette.middleware.gzip import GZipMiddleware

from src.api.rate_limit import limiter
from src.config.log_rotation import setup_file_logging
from src.config.logging_config import setup_logging
from src.config.settings import APP_VERSION, config

# Initialize structured logging before anything else logs
setup_logging()

# Add rotating JSON file handler (logs/app.jsonl, 50 MB × 5 rotated files)
if config.ENVIRONMENT.lower() not in ("test", "testing"):
    setup_file_logging()


class SafeJSONEncoder(json.JSONEncoder):
    """JSON encoder that handles inf/nan and Decimal types."""

    def default(self, obj: Any) -> Any:
        if isinstance(obj, Decimal):
            return float(obj)
        return super().default(obj)

    def encode(self, obj: Any) -> str:
        return super().encode(self._sanitize(obj))

    @staticmethod
    def _sanitize(obj: Any) -> Any:
        """Recursively replace inf/nan floats with None and Decimal with float.

        Short-circuits on scalar types that can never contain floats
        (str, int, bool, None) to avoid needless recursion — PERF-005.
        """
        if obj is None or isinstance(obj, bool | int | str):
            return obj
        if isinstance(obj, Decimal):
            f = float(obj)
            if math.isnan(f) or math.isinf(f):
                return None
            return f
        if isinstance(obj, float):
            if math.isnan(obj) or math.isinf(obj):
                return None
            return obj
        if isinstance(obj, dict):
            return {k: SafeJSONEncoder._sanitize(v) for k, v in obj.items()}
        if isinstance(obj, list):
            return [SafeJSONEncoder._sanitize(item) for item in obj]
        return obj


class SafeJSONResponse(JSONResponse):
    """JSONResponse that handles inf/nan values."""

    def render(self, content: Any) -> bytes:
        return json.dumps(
            content,
            ensure_ascii=False,
            allow_nan=False,
            indent=None,
            separators=(",", ":"),
            cls=SafeJSONEncoder,
        ).encode("utf-8")


from src.api.routes import (
    admin_router,
    alerts_router,
    analysis_router,
    analytics_advanced_router,
    api_keys_router,
    auth_router,
    billing_router,
    book_recommendations_router,
    broker_router,
    calendars_router,
    chat_router,
    community_router,
    compliance_router,
    content_router,
    crypto_router,
    currency_router,
    custom_strategies_router,
    data_export_router,
    deploy_router,
    esg_router,
    health_router,
    i18n_router,
    macro_router,
    market_movers_router,
    market_router,
    news_router,
    notifications_router,
    options_router,
    portfolios_router,
    positions_router,
    reports_router,
    rl_models_router,
    robo_advisor_router,
    sdlc_router,
    sec_edgar_router,
    signal_distribution_router,
    signals_router,
    snaptrade_webhook_router,
    stock_compare_router,
    strategies_router,
    strategy_params_router,
    stress_test_router,
    tax_harvesting_router,
    trading_router,
    users_router,
    webhooks_router,
    websocket_router,
)

logger = logging.getLogger(__name__)

# =============================================================================
# SENTRY INITIALIZATION
# =============================================================================

from src.core.sentry import init_sentry

# Initialize Sentry error tracking (only if SENTRY_DSN is configured)
sentry_initialized = init_sentry(
    environment="production" if not config.DEBUG else "development",
    traces_sample_rate=0.1,  # 10% of transactions for performance monitoring
    profiles_sample_rate=0.1,  # 10% of profiles
)
if sentry_initialized:
    logger.info("✅ Sentry error tracking enabled")

# =============================================================================
# APP LIFESPAN
# =============================================================================


@asynccontextmanager
async def lifespan(app: FastAPI):
    """Application startup and shutdown events."""
    # Startup
    logger.info("🚀 Robo-Advisor API v5.3 starting...")
    logger.info(f"📊 Environment: {'Production' if not config.DEBUG else 'Development'}")

    # Initialize database connection pool
    from src.database.connection import init_db

    init_db()
    logger.info("✅ Database initialized")

    # 13-05: Verify DB is actually reachable (not just engine created)
    try:
        from sqlalchemy import text

        from src.database.connection import engine

        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        logger.info("✅ Database connectivity verified")
    except Exception as e:
        logger.critical(f"❌ Database connectivity check FAILED: {e}")
        raise  # Prevent app from starting in a broken state

    # 13-05: Verify Redis (non-fatal — app degrades gracefully)
    try:
        from src.core.redis_pool import get_redis

        r = get_redis()
        if r is not None:
            r.ping()
            logger.info("✅ Redis connectivity verified")
        else:
            logger.warning("⚠️ Redis unavailable — caching and rate limiting degraded")
    except Exception as e:
        logger.warning(f"⚠️ Redis connectivity check failed: {e} — running in degraded mode")

    yield

    # Shutdown — PERF-006: graceful cleanup of shared resources
    logger.info("👋 Robo-Advisor API shutting down...")

    # 1. Dispose SQLAlchemy engine (close all DB connections)
    try:
        from src.database.connection import engine

        engine.dispose()
        logger.info("✅ Database connection pool disposed")
    except Exception as e:
        logger.warning(f"Error disposing DB engine: {e}")

    # 2. Shutdown analysis thread pool
    try:
        from src.services.analysis_service import _analysis_executor

        _analysis_executor.shutdown(wait=False)
        logger.info("✅ Analysis executor shut down")
    except Exception as e:
        logger.warning(f"Error shutting down analysis executor: {e}")

    # 3. Shut down all service singletons (HTTP clients, caches, schedulers)
    try:
        from src.core.service_registry import services

        await services.shutdown()
        logger.info("✅ Service registry shut down")
    except Exception as e:
        logger.warning(f"Error shutting down service registry: {e}")

    # 4. Close shared Redis connection pools (PERF-007)
    try:
        from src.core.redis_pool import close_pools

        close_pools()
        logger.info("✅ Redis pools closed")
    except Exception as e:
        logger.warning(f"Error closing Redis pools: {e}")

    # 5. Close shared httpx.AsyncClient (PERF-008)
    try:
        from src.core.http_client import close_http_client

        await close_http_client()
    except Exception as e:
        logger.warning(f"Error closing httpx client: {e}")

    logger.info("👋 Shutdown complete")


# =============================================================================
# APP CONFIGURATION
# =============================================================================

app = FastAPI(
    title="Robo-Advisor API",
    description="""
    ## AI-Powered Investment Advisory Platform

    This API powers the Robo-Advisor PWA, providing:

    - **Authentication**: JWT-based auth with 2FA support
    - **Portfolio Management**: Create, view, and manage portfolios
    - **AI Analysis**: Fundamental, technical, and sentiment analysis
    - **Trading**: Paper and live trading via SnapTrade (multi-broker)
    - **Strategies**: Browse and customize investment strategies
    - **Billing**: Subscription and compute credits management

    ### Authentication
    Most endpoints require a Bearer token in the Authorization header.
    Use `/api/v1/auth/login` to obtain tokens.

    ### Rate Limits
    - Standard endpoints: 100 requests/minute
    - Analysis endpoints: 20 requests/minute
    - Trading endpoints: 30 requests/minute
    """,
    version=APP_VERSION,
    # SEC-010: Disable OpenAPI docs in production to reduce attack surface
    docs_url=None
    if os.getenv("ENVIRONMENT", "").lower() in ("production", "prod")
    else "/api/docs",
    redoc_url=(
        None if os.getenv("ENVIRONMENT", "").lower() in ("production", "prod") else "/api/redoc"
    ),
    openapi_url=(
        None
        if os.getenv("ENVIRONMENT", "").lower() in ("production", "prod")
        else "/api/openapi.json"
    ),
    lifespan=lifespan,
    default_response_class=SafeJSONResponse,
)


# =============================================================================
# RATE LIMITER (IP-based for unauthenticated endpoints)
# =============================================================================

app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

# =============================================================================
# UNIFIED ERROR HANDLERS
# =============================================================================

from src.api.error_responses import register_error_handlers

register_error_handlers(app)


# =============================================================================
# MIDDLEWARE
# =============================================================================

# CORS for PWA frontend
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",  # Local dev
        "http://localhost:5173",  # Vite dev server
        "https://strategy-investor.com",  # Production domain
        "https://robo-advisor.app",  # Legacy production
    ],
    allow_origin_regex=r"https://.*\.strategy-investor\.com",  # Subdomains
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE", "OPTIONS"],
    allow_headers=["Authorization", "Content-Type", "X-Request-ID", "X-API-Key", "Idempotency-Key"],
    expose_headers=[
        "X-Request-ID",
        "X-Trace-Id",
        "traceparent",
        "X-RateLimit-Limit",
        "X-RateLimit-Remaining",
        "X-RateLimit-Reset",
        "Retry-After",
        "X-Idempotent-Replayed",
        "X-API-Version",
    ],
)

# Prometheus metrics + W3C trace context propagation
from src.core.observability import setup_observability

setup_observability(app)

# Idempotency-Key middleware (AUD-005) — ensures POST/PUT/PATCH with an
# Idempotency-Key header are executed exactly once; replays cached response
# on duplicate keys within the 24-hour TTL window.
from src.api.middleware.idempotency import IdempotencyMiddleware

app.add_middleware(IdempotencyMiddleware)

# GZip compression for responses ≥ 1 KB (60-80% size reduction on JSON payloads)
app.add_middleware(GZipMiddleware, minimum_size=1000)


# ---------------------------------------------------------------------------
# Trailing-slash rewrite middleware  (added AFTER routers — see bottom of file)
# ---------------------------------------------------------------------------
# FastAPI's default redirect_slashes sends a 307 from /path to /path/ which
# strips the Authorization header on cross-origin redirects and breaks CORS
# for the PWA.  The SmartTrailingSlashMiddleware scans FastAPI's route
# registry at startup and rewrites ONLY paths that map to a registered
# trailing-slash collection route (e.g. @router.get("/")).  Parametric
# routes like /analysis/deep or /strategies/{slug} are never touched.
# ---------------------------------------------------------------------------
from starlette.routing import Mount, Route
from starlette.types import ASGIApp, Receive, Scope, Send


def _build_collection_paths(routes, prefix: str = "") -> set[str]:
    """Walk the Starlette route tree and collect paths that end with '/'."""
    paths: set[str] = set()
    for route in routes:
        if isinstance(route, Mount) and route.path:
            paths.update(_build_collection_paths(route.routes or [], prefix + route.path))
        elif isinstance(route, Route):
            full = prefix + route.path
            # Routes defined via @router.get("/") register as <prefix>/
            if full.endswith("/") and len(full) > 1:
                paths.add(full.rstrip("/"))
    return paths


class SmartTrailingSlashMiddleware:
    """Add trailing slash ONLY to paths that match a registered collection route.

    This replaces FastAPI's 307 redirect with an internal rewrite — no round-trip,
    no header loss, and parametric routes are completely unaffected.
    """

    def __init__(self, app: ASGIApp, *, collection_paths: frozenset[str]):
        self.app = app
        self._collection_paths = collection_paths

    async def __call__(self, scope: Scope, receive: Receive, send: Send):
        if scope["type"] == "http":
            path: str = scope["path"]
            if not path.endswith("/") and path in self._collection_paths:
                scope["path"] = path + "/"
        await self.app(scope, receive, send)


# Security headers middleware (matches webhook_server.py)
@app.middleware("http")
async def add_security_headers(request: Request, call_next):
    """Add security headers to all API responses."""
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["X-XSS-Protection"] = "1; mode=block"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Content-Security-Policy"] = (
        "default-src 'self'; frame-ancestors 'none'; base-uri 'self'; form-action 'self'"
    )
    # SEC-011: Permissions-Policy restricts browser features
    response.headers["Permissions-Policy"] = (
        "camera=(), microphone=(), geolocation=(), payment=(self)"
    )
    if os.getenv("ENVIRONMENT", "development").lower() == "production":
        response.headers["Strict-Transport-Security"] = "max-age=31536000; includeSubDomains"
    return response


# ---------------------------------------------------------------------------
# X-API-Version header middleware  (AUD-046)
# ---------------------------------------------------------------------------
@app.middleware("http")
async def add_api_version_header(request: Request, call_next):
    """Add X-API-Version header to all API responses."""
    response = await call_next(request)
    response.headers["X-API-Version"] = APP_VERSION
    return response


# ---------------------------------------------------------------------------
# X-RateLimit-* header middleware  (AUD-004)
# ---------------------------------------------------------------------------
# SlowAPI stores `view_rate_limit` on `request.state` after checking limits.
# With `headers_enabled=False` (the default) it does NOT inject response
# headers.  This lightweight middleware reads that state and emits the
# standard X-RateLimit-Limit / X-RateLimit-Remaining / X-RateLimit-Reset
# headers on *every* response for rate-limited endpoints so the frontend
# can display remaining quota to users.
# ---------------------------------------------------------------------------
@app.middleware("http")
async def add_rate_limit_headers(request: Request, call_next):
    """Inject X-RateLimit-* headers from SlowAPI rate-limit state."""
    response = await call_next(request)
    view_rate_limit = getattr(request.state, "view_rate_limit", None)
    if view_rate_limit is not None:
        try:
            limit_item, identifiers = view_rate_limit
            window_stats = limiter.limiter.get_window_stats(limit_item, *identifiers)
            reset_in = 1 + window_stats[0]
            response.headers["X-RateLimit-Limit"] = str(limit_item.amount)
            response.headers["X-RateLimit-Remaining"] = str(window_stats[1])
            response.headers["X-RateLimit-Reset"] = str(reset_in)
        except Exception:
            pass  # Never break a request over header injection
    return response


# Request logging and timing middleware
@app.middleware("http")
async def request_logging_middleware(request: Request, call_next):
    """Log requests, add processing time, and propagate request ID via contextvars."""
    from src.core.request_context import generate_request_id, set_request_id

    # Honour a client-supplied X-Request-ID (for distributed tracing),
    # otherwise generate a fresh one.
    incoming_id = request.headers.get("X-Request-ID")
    request_id = incoming_id if incoming_id else generate_request_id()
    set_request_id(request_id)

    # Also store on request.state so route handlers can access it without
    # importing contextvars (e.g. request.state.request_id).
    request.state.request_id = request_id

    start_time = time.time()

    # Skip logging for health checks and static assets
    skip_paths = {"/health", "/metrics", "/favicon.ico"}
    should_log = request.url.path not in skip_paths and not request.url.path.startswith("/_next")

    # Process request
    try:
        response = await call_next(request)
        process_time = time.time() - start_time

        # Add headers
        response.headers["X-Process-Time"] = str(round(process_time * 1000, 2))
        response.headers["X-Request-ID"] = request_id

        # Log successful requests (non-2xx status or slow requests)
        if should_log and (response.status_code >= 400 or process_time > 1.0):
            logger.warning(
                "%s %s status=%d time=%.3fs client=%s",
                request.method,
                request.url.path,
                response.status_code,
                process_time,
                request.client.host if request.client else "unknown",
            )
        elif should_log and config.DEBUG:
            logger.debug(
                "%s %s status=%d time=%.3fs",
                request.method,
                request.url.path,
                response.status_code,
                process_time,
            )

        return response

    except Exception as e:
        process_time = time.time() - start_time
        logger.error(
            "%s %s ERROR: %s time=%.3fs",
            request.method,
            request.url.path,
            str(e),
            process_time,
            exc_info=True,
        )
        raise


# =============================================================================
# ROUTERS
# =============================================================================

API_PREFIX = "/api/v1"

app.include_router(auth_router, prefix=f"{API_PREFIX}/auth", tags=["Authentication"])
app.include_router(users_router, prefix=f"{API_PREFIX}/users", tags=["Users"])
app.include_router(portfolios_router, prefix=f"{API_PREFIX}/portfolios", tags=["Portfolios"])
app.include_router(positions_router)  # Prefix built into router: /api/v1/positions
app.include_router(analysis_router, prefix=f"{API_PREFIX}/analysis", tags=["Analysis"])
app.include_router(chat_router, prefix=f"{API_PREFIX}/ai/chat", tags=["AI Chat"])
app.include_router(trading_router, prefix=f"{API_PREFIX}/trading", tags=["Trading"])
app.include_router(strategies_router, prefix=f"{API_PREFIX}/strategies", tags=["Strategies"])
app.include_router(
    strategy_params_router, prefix=f"{API_PREFIX}/strategies", tags=["Strategy Parameters"]
)
app.include_router(billing_router, prefix=f"{API_PREFIX}/billing", tags=["Billing"])
app.include_router(market_router, prefix=f"{API_PREFIX}/market", tags=["Market Data"])
app.include_router(compliance_router, prefix=f"{API_PREFIX}/compliance", tags=["Compliance"])
app.include_router(websocket_router, prefix=f"{API_PREFIX}/ws", tags=["WebSocket"])
app.include_router(
    notifications_router, prefix=f"{API_PREFIX}/notifications", tags=["Notifications"]
)
app.include_router(admin_router, prefix=f"{API_PREFIX}/admin", tags=["Admin"])
app.include_router(api_keys_router, prefix=f"{API_PREFIX}/api-keys", tags=["API Keys"])
app.include_router(webhooks_router, prefix=f"{API_PREFIX}/webhooks", tags=["Webhooks"])
app.include_router(data_export_router, prefix=f"{API_PREFIX}/data", tags=["Data Export"])
app.include_router(reports_router, prefix=f"{API_PREFIX}/reports", tags=["Reports"])
app.include_router(options_router, prefix=f"{API_PREFIX}/options", tags=["Options"])
app.include_router(
    tax_harvesting_router, prefix=f"{API_PREFIX}/tax-harvesting", tags=["Tax Harvesting"]
)
app.include_router(crypto_router, prefix=f"{API_PREFIX}/crypto", tags=["Cryptocurrency"])
app.include_router(
    custom_strategies_router, prefix=f"{API_PREFIX}", tags=["Custom Strategies & KPIs"]
)
app.include_router(community_router, prefix=f"{API_PREFIX}", tags=["Community Investing"])
app.include_router(
    book_recommendations_router, prefix=f"{API_PREFIX}", tags=["Book Recommendations"]
)
app.include_router(broker_router, prefix=f"{API_PREFIX}", tags=["Broker Integration"])
app.include_router(snaptrade_webhook_router, prefix=f"{API_PREFIX}", tags=["SnapTrade Webhooks"])
app.include_router(analytics_advanced_router, prefix=f"{API_PREFIX}", tags=["Advanced Analytics"])
app.include_router(
    stress_test_router, prefix=f"{API_PREFIX}", tags=["Stress Testing & Scenario Analysis"]
)
app.include_router(news_router, prefix=f"{API_PREFIX}", tags=["News & AI Signals"])
app.include_router(esg_router, prefix=f"{API_PREFIX}", tags=["ESG Scoring"])
app.include_router(sec_edgar_router, prefix=f"{API_PREFIX}", tags=["SEC EDGAR"])
app.include_router(macro_router, prefix=f"{API_PREFIX}", tags=["Macro & Alternative Data"])
app.include_router(market_movers_router, prefix=f"{API_PREFIX}", tags=["Market Movers"])
app.include_router(calendars_router, prefix=f"{API_PREFIX}", tags=["Calendars"])
app.include_router(stock_compare_router, prefix=f"{API_PREFIX}", tags=["Stock Comparison"])
app.include_router(signal_distribution_router, prefix=f"{API_PREFIX}", tags=["Trade Broadcast"])
app.include_router(signals_router, prefix=f"{API_PREFIX}/signals", tags=["Community Signals"])
app.include_router(alerts_router, prefix=f"{API_PREFIX}/alerts", tags=["Alerts"])
app.include_router(content_router, prefix=f"{API_PREFIX}/content", tags=["Content"])
app.include_router(currency_router, prefix=f"{API_PREFIX}", tags=["Currency"])
app.include_router(sdlc_router, prefix=f"{API_PREFIX}/sdlc", tags=["SDLC Agentic System"])
app.include_router(i18n_router, prefix=f"{API_PREFIX}/i18n", tags=["Internationalization"])
app.include_router(rl_models_router, prefix=f"{API_PREFIX}", tags=["RL Lab"])
app.include_router(robo_advisor_router, prefix=f"{API_PREFIX}", tags=["Robo-Advisor"])
app.include_router(health_router, tags=["Health"])
app.include_router(deploy_router, prefix=f"{API_PREFIX}", tags=["Deploy"])


# ---------------------------------------------------------------------------
# Register the SmartTrailingSlashMiddleware now that ALL routers are mounted.
# It scans the route tree once and rewrites only collection-level paths.
# ---------------------------------------------------------------------------
_COLLECTION_PATHS = frozenset(_build_collection_paths(app.routes))
logger.info("SmartTrailingSlashMiddleware: %d collection paths detected", len(_COLLECTION_PATHS))
app.add_middleware(SmartTrailingSlashMiddleware, collection_paths=_COLLECTION_PATHS)


# =============================================================================
# ROOT ENDPOINTS
# =============================================================================


@app.get("/", include_in_schema=False)
async def root():
    """Root redirect to API docs."""
    return {"message": "Robo-Advisor API v5.3", "docs": "/api/docs"}


@app.get("/health", tags=["Health"])
async def health_check():
    """Health check endpoint for load balancers."""
    return {"status": "healthy", "version": APP_VERSION, "timestamp": time.time()}


@app.get("/api/v1", tags=["Info"])
async def api_info():
    """API version and capabilities (public summary only)."""
    return {"api_version": APP_VERSION, "docs_url": "/api/docs"}


@app.get("/metrics", tags=["Monitoring"], include_in_schema=False)
async def prometheus_metrics(request: Request):
    """Prometheus metrics endpoint for monitoring (restricted)."""
    from fastapi.responses import Response

    from src.core.resilience import ai_metrics

    # Only allow from localhost or authenticated admin in production
    client_host = request.client.host if request.client else ""
    is_local = client_host in ("127.0.0.1", "::1", "localhost")
    if not is_local:
        # Non-local requests get a 404 to avoid exposing the endpoint
        return JSONResponse(status_code=404, content={"detail": "Not found"})

    return Response(content=ai_metrics.get_metrics(), media_type=ai_metrics.content_type)
