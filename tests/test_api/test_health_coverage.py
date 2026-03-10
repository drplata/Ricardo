"""Coverage tests for src/api/routes/health.py — Metrics class, helpers, schemas."""

import os
from unittest.mock import patch

from src.api.routes.health import (
    DependencyHealth,
    DetailedHealth,
    HealthStatus,
    Metrics,
    check_openai,
    get_system_info,
    mark_not_ready,
    mark_ready,
    mark_startup,
    record_request_metrics,
)

# ============================================================================
# mark_startup / mark_ready / mark_not_ready
# ============================================================================


class TestStartupState:
    def test_mark_startup(self):
        mark_startup()
        import src.api.routes.health as h

        assert h._startup_time is not None

    def test_mark_ready(self):
        mark_ready()
        import src.api.routes.health as h

        assert h._ready is True

    def test_mark_not_ready(self):
        mark_not_ready()
        import src.api.routes.health as h

        assert h._ready is False


# ============================================================================
# Metrics class
# ============================================================================


class TestMetrics:
    def test_init(self):
        m = Metrics()
        assert m.counters == {}
        assert m.gauges == {}
        assert m.histograms == {}

    def test_increment_simple(self):
        m = Metrics()
        m.increment("requests")
        assert m.counters["requests"] == 1
        m.increment("requests")
        assert m.counters["requests"] == 2

    def test_increment_with_value(self):
        m = Metrics()
        m.increment("bytes", value=100)
        assert m.counters["bytes"] == 100

    def test_increment_with_labels(self):
        m = Metrics()
        m.increment("requests", labels={"method": "GET", "path": "/api"})
        key = 'requests{method="GET",path="/api"}'
        assert m.counters[key] == 1

    def test_set_gauge(self):
        m = Metrics()
        m.set_gauge("cpu", 45.5)
        assert m.gauges["cpu"] == 45.5

    def test_set_gauge_with_labels(self):
        m = Metrics()
        m.set_gauge("memory", 80.0, labels={"host": "prod"})
        assert 'memory{host="prod"}' in m.gauges

    def test_observe(self):
        m = Metrics()
        m.observe("latency", 0.1)
        m.observe("latency", 0.2)
        assert len(m.histograms["latency"]) == 2

    def test_observe_truncates_at_1000(self):
        m = Metrics()
        for i in range(1010):
            m.observe("big", float(i))
        assert len(m.histograms["big"]) == 1000

    def test_key_no_labels(self):
        m = Metrics()
        assert m._key("test", None) == "test"

    def test_key_with_labels(self):
        m = Metrics()
        result = m._key("test", {"b": "2", "a": "1"})
        assert 'a="1"' in result
        assert 'b="2"' in result

    def test_to_prometheus_empty(self):
        m = Metrics()
        assert m.to_prometheus() == ""

    def test_to_prometheus_counters(self):
        m = Metrics()
        m.increment("http_total")
        output = m.to_prometheus()
        assert "http_total 1" in output

    def test_to_prometheus_gauges(self):
        m = Metrics()
        m.set_gauge("cpu", 55.0)
        output = m.to_prometheus()
        assert "cpu 55.0" in output

    def test_to_prometheus_histograms(self):
        m = Metrics()
        for v in [0.1, 0.2, 0.3, 0.4, 0.5]:
            m.observe("latency", v)
        output = m.to_prometheus()
        assert "latency_count 5" in output
        assert "latency_sum" in output
        assert 'quantile="0.5"' in output
        assert 'quantile="0.9"' in output
        assert 'quantile="0.99"' in output


# ============================================================================
# Schemas
# ============================================================================


class TestHealthStatus:
    def test_defaults(self):
        h = HealthStatus(status="healthy", timestamp="2026-01-01T00:00:00")
        assert h.uptime_seconds is None

    def test_full(self):
        h = HealthStatus(
            status="degraded",
            timestamp="2026-01-01",
            uptime_seconds=3600.0,
            version="5.6.0",
            environment="production",
        )
        assert h.uptime_seconds == 3600.0


class TestDependencyHealth:
    def test_healthy(self):
        d = DependencyHealth(name="db", status="healthy", latency_ms=1.5)
        assert d.message is None

    def test_unhealthy(self):
        d = DependencyHealth(name="redis", status="unhealthy", message="connection_error")
        assert d.latency_ms is None


class TestDetailedHealth:
    def test_valid(self):
        d = DetailedHealth(
            status="healthy",
            timestamp="2026-01-01",
            uptime_seconds=100.0,
            version="1.0",
            environment="dev",
            dependencies=[],
            system={},
        )
        assert d.dependencies == []


# ============================================================================
# check_openai
# ============================================================================


class TestCheckOpenai:
    @patch.dict(os.environ, {"OPENAI_API_KEY": "sk-test123"})
    def test_with_key(self):
        result = check_openai()
        assert result.status == "healthy"
        assert result.name == "openai"

    @patch.dict(os.environ, {}, clear=True)
    def test_without_key(self):
        # Remove the key if it exists
        os.environ.pop("OPENAI_API_KEY", None)
        result = check_openai()
        assert result.status == "unknown"
        assert "not configured" in result.message


# ============================================================================
# get_system_info
# ============================================================================


class TestGetSystemInfo:
    def test_returns_dict(self):
        info = get_system_info()
        assert isinstance(info, dict)
        # Should have cpu_percent, memory, disk, process keys
        if "error" not in info:
            assert "cpu_percent" in info
            assert "memory" in info
            assert "disk" in info
            assert "process" in info

    @patch("src.api.routes.health.psutil")
    def test_psutil_failure(self, mock_psutil):
        mock_psutil.cpu_percent.side_effect = Exception("no psutil")
        info = get_system_info()
        assert info == {"error": "unavailable"}


# ============================================================================
# record_request_metrics
# ============================================================================


class TestRecordRequestMetrics:
    def test_success_request(self):
        from src.api.routes.health import metrics as global_metrics

        # Reset
        global_metrics.counters.clear()
        global_metrics.histograms.clear()

        record_request_metrics("GET", "/api/test", 200, 0.05)
        assert any("http_requests_total" in k for k in global_metrics.counters)

    def test_error_request(self):
        from src.api.routes.health import metrics as global_metrics

        global_metrics.counters.clear()
        record_request_metrics("POST", "/api/fail", 500, 0.1)
        assert any("http_errors_total" in k for k in global_metrics.counters)
