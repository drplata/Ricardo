"""
Observability Module — Metrics, Tracing, and Instrumentation

Provides:
- Prometheus-compatible HTTP request metrics (histogram + counters)
- W3C Trace Context propagation (traceparent header)
- Database query timing
- Background task monitoring

Wire into FastAPI via `setup_observability(app)` at startup.
"""

import logging
import time
import uuid
from contextvars import ContextVar

from prometheus_client import (
    Counter,
    Gauge,
    Histogram,
    generate_latest,
)
from starlette.requests import Request
from starlette.responses import Response

logger = logging.getLogger(__name__)

# =============================================================================
# TRACE CONTEXT (W3C traceparent-compatible)
# =============================================================================

_trace_id: ContextVar[str] = ContextVar("trace_id", default="")
_span_id: ContextVar[str] = ContextVar("span_id", default="")


def get_trace_id() -> str:
    return _trace_id.get()


def get_span_id() -> str:
    return _span_id.get()


def _generate_trace_id() -> str:
    """32-char lowercase hex (W3C trace-id format)."""
    return uuid.uuid4().hex


def _generate_span_id() -> str:
    """16-char lowercase hex (W3C span-id format)."""
    return uuid.uuid4().hex[:16]


def _parse_traceparent(header: str | None) -> tuple[str, str]:
    """
    Parse W3C traceparent header: 00-{trace_id}-{parent_span_id}-{flags}
    Returns (trace_id, new_span_id). Always generates a fresh span.
    """
    if header:
        parts = header.split("-")
        if len(parts) == 4 and len(parts[1]) == 32:
            return parts[1], _generate_span_id()
    return _generate_trace_id(), _generate_span_id()


# =============================================================================
# PROMETHEUS METRICS
# =============================================================================

# HTTP request metrics
HTTP_REQUEST_DURATION = Histogram(
    "http_request_duration_seconds",
    "HTTP request duration in seconds",
    ["method", "path", "status_code"],
    buckets=(0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0, 2.5, 5.0, 10.0),
)

HTTP_REQUESTS_TOTAL = Counter(
    "http_requests_total",
    "Total HTTP requests",
    ["method", "path", "status_code"],
)

HTTP_REQUESTS_IN_PROGRESS = Gauge(
    "http_requests_in_progress",
    "Number of HTTP requests currently in progress",
    ["method"],
)

# Application-level metrics
DB_QUERY_DURATION = Histogram(
    "db_query_duration_seconds",
    "Database query duration in seconds",
    ["operation"],
    buckets=(0.001, 0.005, 0.01, 0.025, 0.05, 0.1, 0.25, 0.5, 1.0),
)

CACHE_OPERATIONS = Counter(
    "cache_operations_total",
    "Cache operations (hit/miss/error)",
    ["operation", "result"],
)

ACTIVE_WEBSOCKET_CONNECTIONS = Gauge(
    "active_websocket_connections",
    "Number of active WebSocket connections",
)

AI_REQUEST_DURATION = Histogram(
    "ai_request_duration_seconds",
    "AI/LLM API request duration",
    ["provider", "model"],
    buckets=(0.1, 0.5, 1.0, 2.5, 5.0, 10.0, 30.0, 60.0),
)

TRADE_EXECUTIONS = Counter(
    "trade_executions_total",
    "Trade executions by type and status",
    ["order_type", "status"],
)

# =============================================================================
# PATH NORMALIZATION
# =============================================================================

# Paths to skip entirely for metrics (health probes, static assets)
_SKIP_PATHS = frozenset({"/health", "/health/ready", "/metrics", "/favicon.ico"})


def _normalize_path(path: str) -> str:
    """
    Collapse dynamic path segments into placeholders to avoid
    high-cardinality label explosion in Prometheus.

    /api/v1/users/42/portfolios → /api/v1/users/{id}/portfolios
    """
    parts = path.strip("/").split("/")
    normalised = []
    for part in parts:
        # Replace numeric IDs and UUIDs with {id}
        if part.isdigit() or (len(part) == 32 and all(c in "0123456789abcdef-" for c in part)):
            normalised.append("{id}")
        else:
            normalised.append(part)
    return "/" + "/".join(normalised)


# =============================================================================
# METRICS ENDPOINT
# =============================================================================


def metrics_response() -> Response:
    """Generate Prometheus text-format metrics response."""
    body = generate_latest()
    return Response(content=body, media_type="text/plain; charset=utf-8")


# =============================================================================
# MIDDLEWARE — wire via setup_observability(app)
# =============================================================================


async def observability_middleware(request: Request, call_next):
    """
    Combined metrics + tracing middleware.

    Runs on every request:
    1. Parses/generates W3C traceparent
    2. Records Prometheus request metrics
    3. Injects X-Trace-Id and traceparent into response headers
    """
    path = request.url.path

    # Skip metrics recording for health/metrics endpoints
    if path in _SKIP_PATHS or path.startswith("/_next"):
        response = await call_next(request)
        return response

    # ── Tracing ──
    traceparent = request.headers.get("traceparent")
    trace_id, span_id = _parse_traceparent(traceparent)
    _trace_id.set(trace_id)
    _span_id.set(span_id)

    # ── Metrics ──
    method = request.method
    normalised_path = _normalize_path(path)

    HTTP_REQUESTS_IN_PROGRESS.labels(method=method).inc()
    start = time.perf_counter()

    try:
        response = await call_next(request)
        duration = time.perf_counter() - start
        status_code = str(response.status_code)

        HTTP_REQUEST_DURATION.labels(
            method=method, path=normalised_path, status_code=status_code
        ).observe(duration)
        HTTP_REQUESTS_TOTAL.labels(
            method=method, path=normalised_path, status_code=status_code
        ).inc()

        # Inject tracing headers into response
        response.headers["X-Trace-Id"] = trace_id
        response.headers["traceparent"] = f"00-{trace_id}-{span_id}-01"

        return response

    except Exception:
        duration = time.perf_counter() - start
        HTTP_REQUEST_DURATION.labels(
            method=method, path=normalised_path, status_code="500"
        ).observe(duration)
        HTTP_REQUESTS_TOTAL.labels(method=method, path=normalised_path, status_code="500").inc()
        raise

    finally:
        HTTP_REQUESTS_IN_PROGRESS.labels(method=method).dec()


def setup_observability(app) -> None:
    """
    Register the observability middleware with a FastAPI application.

    Call this in main.py after creating the app:
        setup_observability(app)
    """
    app.middleware("http")(observability_middleware)
    logger.info("Observability middleware registered (Prometheus + tracing)")
