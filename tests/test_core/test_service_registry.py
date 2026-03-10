"""
Tests for ServiceRegistry — centralised lifecycle management.

Covers:
- Lazy creation (services not instantiated until accessed)
- Thread-safe double-checked locking
- Singleton semantics (same instance returned on repeated access)
- Graceful shutdown (close/clear/shutdown called on registered services)
- Idempotent shutdown (safe to call multiple times)
- Reset for testing
"""

import threading
from unittest.mock import MagicMock

import pytest

from src.core.service_registry import ServiceRegistry


class TestServiceRegistryCore:
    """Core registry mechanics."""

    def test_lazy_creation(self):
        """Services are not created until first access."""
        registry = ServiceRegistry()
        assert len(registry._instances) == 0

    def test_get_or_create_returns_instance(self):
        """_get_or_create calls factory and caches result."""
        registry = ServiceRegistry()
        factory = MagicMock(return_value="my_service")

        result = registry._get_or_create("test_key", factory)

        assert result == "my_service"
        factory.assert_called_once()
        assert registry._instances["test_key"] == "my_service"

    def test_singleton_semantics(self):
        """Repeated access returns the same instance."""
        registry = ServiceRegistry()
        call_count = 0

        def factory():
            nonlocal call_count
            call_count += 1
            return f"instance_{call_count}"

        first = registry._get_or_create("svc", factory)
        second = registry._get_or_create("svc", factory)

        assert first is second
        assert call_count == 1  # factory called only once

    def test_different_keys_different_instances(self):
        """Different keys produce different instances."""
        registry = ServiceRegistry()

        a = registry._get_or_create("a", lambda: "service_a")
        b = registry._get_or_create("b", lambda: "service_b")

        assert a == "service_a"
        assert b == "service_b"
        assert len(registry._instances) == 2

    def test_thread_safe_creation(self):
        """Concurrent threads should not create duplicate instances."""
        registry = ServiceRegistry()
        call_count = 0
        lock = threading.Lock()

        def factory():
            nonlocal call_count
            with lock:
                call_count += 1
            # Simulate slow init
            import time

            time.sleep(0.01)
            return object()

        results = []

        def access():
            results.append(registry._get_or_create("shared", factory))

        threads = [threading.Thread(target=access) for _ in range(10)]
        for t in threads:
            t.start()
        for t in threads:
            t.join()

        # All threads should get the same instance
        assert len(set(id(r) for r in results)) == 1
        assert call_count == 1


class TestServiceRegistryShutdown:
    """Shutdown lifecycle tests."""

    @pytest.mark.asyncio
    async def test_shutdown_calls_close(self):
        """Shutdown calls close() on services that have it."""
        registry = ServiceRegistry()
        mock_svc = MagicMock()
        mock_svc.close = MagicMock()
        mock_svc._cache = {}  # not a dict with items, so clear is a no-op
        registry._instances["closeable"] = mock_svc

        await registry.shutdown()

        mock_svc.close.assert_called_once()

    @pytest.mark.asyncio
    async def test_shutdown_clears_caches(self):
        """Shutdown clears _cache dicts on services."""
        registry = ServiceRegistry()
        mock_svc = MagicMock(spec=[])  # no close/shutdown
        mock_svc._cache = {"key": "value", "key2": "value2"}
        registry._instances["cached"] = mock_svc

        await registry.shutdown()

        assert len(mock_svc._cache) == 0

    @pytest.mark.asyncio
    async def test_shutdown_is_idempotent(self):
        """Calling shutdown twice is safe."""
        registry = ServiceRegistry()
        mock_svc = MagicMock()
        registry._instances["svc"] = mock_svc

        await registry.shutdown()
        await registry.shutdown()  # should not raise

        # close called only once (first shutdown clears instances)
        mock_svc.close.assert_called_once()

    @pytest.mark.asyncio
    async def test_shutdown_handles_errors_gracefully(self):
        """Errors during shutdown are logged, not raised."""
        registry = ServiceRegistry()
        mock_svc = MagicMock()
        mock_svc.close.side_effect = RuntimeError("boom")
        registry._instances["failing"] = mock_svc

        # Should not raise
        await registry.shutdown()

    @pytest.mark.asyncio
    async def test_instances_cleared_after_shutdown(self):
        """After shutdown, all instances are removed."""
        registry = ServiceRegistry()
        registry._instances["svc"] = MagicMock(spec=[])

        await registry.shutdown()

        assert len(registry._instances) == 0

    def test_reset(self):
        """Reset clears all instances and resets shutdown flag."""
        registry = ServiceRegistry()
        registry._instances["svc"] = "something"
        registry._shutdown_called = True

        registry.reset()

        assert len(registry._instances) == 0
        assert registry._shutdown_called is False


class TestServiceRegistryProperties:
    """Test that property accessors create correct service types."""

    def test_market_service_property(self):
        """market_service property creates a MarketService."""
        registry = ServiceRegistry()
        svc = registry.market_service
        from src.services.market_service import MarketService

        assert isinstance(svc, MarketService)

    def test_cache_service_property(self):
        """cache_service property creates a CacheService."""
        registry = ServiceRegistry()
        svc = registry.cache_service
        from src.core.cache import CacheService

        assert isinstance(svc, CacheService)

    def test_data_provider_router_property(self):
        """data_provider_router property creates a DataProviderRouter."""
        registry = ServiceRegistry()
        svc = registry.data_provider_router
        from src.services.data_provider_router import DataProviderRouter

        assert isinstance(svc, DataProviderRouter)

    def test_analysis_service_property(self):
        """analysis_service property creates an AnalysisService."""
        registry = ServiceRegistry()
        svc = registry.analysis_service
        from src.services.analysis_service import AnalysisService

        assert isinstance(svc, AnalysisService)


class TestGlobalSingleton:
    """Test the module-level `services` singleton."""

    def test_services_is_service_registry(self):
        from src.core.service_registry import services

        assert isinstance(services, ServiceRegistry)

    def test_services_is_singleton(self):
        from src.core.service_registry import services as s1
        from src.core.service_registry import services as s2

        assert s1 is s2
