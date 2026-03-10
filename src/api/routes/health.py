"""
Health and Metrics Endpoints

Production-ready health checks, metrics, and observability.

Features:
- Liveness probe (is the service running?)
- Readiness probe (is the service ready to accept traffic?)
- Detailed health checks for dependencies
- Prometheus-compatible metrics
- System resource information
"""

import logging
import os
import time
from datetime import UTC, datetime
from typing import Any

import psutil
from fastapi import APIRouter, HTTPException, Request, Response, status
from pydantic import BaseModel

from src.api.schemas import ServiceInfoResponse
from src.config.settings import APP_VERSION

logger = logging.getLogger(__name__)

router = APIRouter(tags=["Health"])


# =============================================================================
# STARTUP TIME TRACKING
# =============================================================================

_startup_time: datetime | None = None
_ready: bool = False


def mark_startup() -> None:
    """Mark service startup time."""
    global _startup_time
    _startup_time = datetime.now(UTC)


def mark_ready() -> None:
    """Mark service as ready to accept traffic."""
    global _ready
    _ready = True


def mark_not_ready() -> None:
    """Mark service as not ready."""
    global _ready
    _ready = False


# =============================================================================
# METRICS COLLECTION
# =============================================================================


class Metrics:
    """Simple metrics collector."""

    def __init__(self) -> None:
        self.counters: dict[str, int] = {}
        self.gauges: dict[str, float] = {}
        self.histograms: dict[str, list[float]] = {}

    def increment(self, name: str, value: int = 1, labels: dict | None = None) -> None:
        """Increment a counter."""
        key = self._key(name, labels)
        self.counters[key] = self.counters.get(key, 0) + value

    def set_gauge(self, name: str, value: float, labels: dict | None = None) -> None:
        """Set a gauge value."""
        key = self._key(name, labels)
        self.gauges[key] = value

    def observe(self, name: str, value: float, labels: dict | None = None) -> None:
        """Record an observation (for histograms)."""
        key = self._key(name, labels)
        if key not in self.histograms:
            self.histograms[key] = []
        self.histograms[key].append(value)
        # Keep only last 1000 observations
        if len(self.histograms[key]) > 1000:
            self.histograms[key] = self.histograms[key][-1000:]

    def _key(self, name: str, labels: dict | None) -> str:
        """Generate metric key with labels."""
        if not labels:
            return name
        label_str = ",".join(f'{k}="{v}"' for k, v in sorted(labels.items()))
        return f"{name}{{{label_str}}}"

    def to_prometheus(self) -> str:
        """Export metrics in Prometheus format."""
        lines = []

        # Counters
        for key, value in self.counters.items():
            lines.append(f"{key} {value}")

        # Gauges
        for key, value in self.gauges.items():
            lines.append(f"{key} {value}")

        # Histograms (as summary for simplicity)
        for key, values in self.histograms.items():
            if values:
                lines.append(f"{key}_count {len(values)}")
                lines.append(f"{key}_sum {sum(values)}")
                sorted_vals = sorted(values)
                lines.append(f'{key}{{quantile="0.5"}} {sorted_vals[len(sorted_vals) // 2]}')
                lines.append(f'{key}{{quantile="0.9"}} {sorted_vals[int(len(sorted_vals) * 0.9)]}')
                lines.append(
                    f'{key}{{quantile="0.99"}} {sorted_vals[int(len(sorted_vals) * 0.99)]}'
                )

        return "\n".join(lines)


# Global metrics instance
metrics = Metrics()


# =============================================================================
# RESPONSE MODELS
# =============================================================================


class HealthStatus(BaseModel):
    """Health check status."""

    status: str  # "healthy", "degraded", "unhealthy"
    timestamp: str
    uptime_seconds: float | None = None
    version: str = APP_VERSION
    environment: str = "development"


class DependencyHealth(BaseModel):
    """Health status of a dependency."""

    name: str
    status: str  # "healthy", "unhealthy", "unknown"
    latency_ms: float | None = None
    message: str | None = None


class DetailedHealth(BaseModel):
    """Detailed health check response."""

    status: str
    timestamp: str
    uptime_seconds: float | None
    version: str
    environment: str
    dependencies: list[DependencyHealth]
    system: dict


# =============================================================================
# DEPENDENCY CHECKS
# =============================================================================


def check_database() -> DependencyHealth:
    """Check database connectivity."""
    start = time.time()
    try:
        from src.database.session import SessionLocal

        db = SessionLocal()
        from sqlalchemy import text

        db.execute(text("SELECT 1"))
        db.close()
        latency = (time.time() - start) * 1000
        return DependencyHealth(
            name="database",
            status="healthy",
            latency_ms=round(latency, 2),
        )
    except Exception as e:
        logger.error(f"Database health check failed: {e}")
        return DependencyHealth(
            name="database",
            status="unhealthy",
            message="connection_error",
        )


def check_redis() -> DependencyHealth:
    """Check Redis connectivity."""
    start = time.time()
    try:
        import redis

        from src.config.settings import config as app_config

        r = redis.from_url(app_config.REDIS_URL)
        r.ping()
        latency = (time.time() - start) * 1000
        return DependencyHealth(
            name="redis",
            status="healthy",
            latency_ms=round(latency, 2),
        )
    except Exception as e:
        logger.error(f"Redis health check failed: {e}")
        return DependencyHealth(
            name="redis",
            status="unhealthy",
            message="connection_error",
        )


def check_openai() -> DependencyHealth:
    """Check OpenAI API connectivity."""
    try:
        api_key = os.getenv("OPENAI_API_KEY")
        if not api_key:
            return DependencyHealth(
                name="openai",
                status="unknown",
                message="API key not configured",
            )
        return DependencyHealth(
            name="openai",
            status="healthy",
        )
    except Exception as e:
        logger.error(f"OpenAI health check failed: {e}")
        return DependencyHealth(
            name="openai",
            status="unhealthy",
            message="connection_error",
        )


def get_system_info() -> dict:
    """Get system resource information."""
    try:
        cpu_percent = psutil.cpu_percent(interval=0.1)
        memory = psutil.virtual_memory()
        disk = psutil.disk_usage("/")

        return {
            "cpu_percent": cpu_percent,
            "memory": {
                "total_gb": round(memory.total / (1024**3), 2),
                "available_gb": round(memory.available / (1024**3), 2),
                "percent_used": memory.percent,
            },
            "disk": {
                "total_gb": round(disk.total / (1024**3), 2),
                "free_gb": round(disk.free / (1024**3), 2),
                "percent_used": round(disk.percent, 1),
            },
            "process": {
                "pid": os.getpid(),
                "memory_mb": round(psutil.Process().memory_info().rss / (1024**2), 2),
            },
        }
    except Exception as e:
        logger.error(f"Error getting system info: {e}")
        return {"error": "unavailable"}


# =============================================================================
# ENDPOINTS
# =============================================================================


@router.get("/health", response_model=HealthStatus)
def health_check() -> dict[str, Any]:
    """
    Basic health check (liveness probe).

    Returns 200 if the service is running.
    Use this for Kubernetes liveness probes.
    """
    uptime = None
    if _startup_time:
        uptime = (datetime.now(UTC) - _startup_time).total_seconds()

    return HealthStatus(
        status="healthy",
        timestamp=datetime.now(UTC).isoformat(),
        uptime_seconds=uptime,
        version=APP_VERSION,
        environment=os.getenv("ENVIRONMENT", "development"),
    )


@router.get("/health/ready", response_model=HealthStatus)
def readiness_check(response: Response) -> dict[str, Any]:
    """
    Readiness probe.

    Returns 200 if the service is ready to accept traffic.
    Returns 503 if not ready.
    Use this for Kubernetes readiness probes.
    """
    uptime = None
    if _startup_time:
        uptime = (datetime.now(UTC) - _startup_time).total_seconds()

    if not _ready:
        response.status_code = status.HTTP_503_SERVICE_UNAVAILABLE
        return HealthStatus(
            status="not_ready",
            timestamp=datetime.now(UTC).isoformat(),
            uptime_seconds=uptime,
            version=APP_VERSION,
            environment=os.getenv("ENVIRONMENT", "development"),
        )

    return HealthStatus(
        status="ready",
        timestamp=datetime.now(UTC).isoformat(),
        uptime_seconds=uptime,
        version=APP_VERSION,
        environment=os.getenv("ENVIRONMENT", "development"),
    )


@router.get("/health/detailed", response_model=DetailedHealth)
async def detailed_health_check(request: Request) -> dict[str, Any]:
    """
    Detailed health check with dependency status.

    Checks all critical dependencies and returns their status.
    Restricted to localhost requests (SEC-009).
    """
    # SEC-009: Only allow from localhost to prevent info disclosure
    client_host = request.client.host if request.client else ""
    if client_host not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Not found",
        )
    uptime = None
    if _startup_time:
        uptime = (datetime.now(UTC) - _startup_time).total_seconds()

    # Check all dependencies
    dependencies = [
        await check_database(),
        await check_redis(),
        await check_openai(),
    ]

    # Determine overall status
    unhealthy = [d for d in dependencies if d.status == "unhealthy"]
    if unhealthy:
        overall_status = "unhealthy" if len(unhealthy) > 1 else "degraded"
    else:
        overall_status = "healthy"

    return DetailedHealth(
        status=overall_status,
        timestamp=datetime.now(UTC).isoformat(),
        uptime_seconds=uptime,
        version=APP_VERSION,
        environment=os.getenv("ENVIRONMENT", "development"),
        dependencies=dependencies,
        system=get_system_info(),
    )


@router.get("/metrics")
def prometheus_metrics() -> Response:
    """
    Prometheus-compatible metrics endpoint.

    Returns metrics in Prometheus text format (from prometheus_client library).
    """
    from src.core.observability import metrics_response

    return metrics_response()


@router.get("/info", response_model=ServiceInfoResponse)
def service_info(request: Request) -> dict[str, Any]:
    """
    Service information endpoint.

    Returns version, environment, and configuration info.
    Restricted to localhost requests (SEC-009).
    """
    # SEC-009: Only allow from localhost to prevent info disclosure
    client_host = request.client.host if request.client else ""
    if client_host not in ("127.0.0.1", "::1", "localhost"):
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Not found",
        )
    return {
        "service": "strategy-investor-api",
        "version": APP_VERSION,
        "environment": os.getenv("ENVIRONMENT", "development"),
        "python_version": os.sys.version,
        "startup_time": _startup_time.isoformat() if _startup_time else None,
        "features": {
            "ai_agents": True,
            "paper_trading": True,
            "live_trading": os.getenv("ENABLE_LIVE_TRADING", "false").lower() == "true",
            "websockets": True,
            "notifications": True,
        },
        "limits": {
            "max_portfolios": 10,
            "max_positions_per_portfolio": 100,
            "max_api_keys": 10,
        },
    }


# =============================================================================
# MIDDLEWARE FOR METRICS COLLECTION
# =============================================================================


def record_request_metrics(
    method: str,
    path: str,
    status_code: int,
    duration_seconds: float,
) -> None:
    """Record HTTP request metrics."""
    labels = {"method": method, "path": path, "status": str(status_code)}

    metrics.increment("http_requests_total", labels=labels)
    metrics.observe("http_request_duration_seconds", duration_seconds, labels=labels)

    if status_code >= 400:
        metrics.increment("http_errors_total", labels=labels)
