"""
Service Registry — Centralised lifecycle management for all singletons.

Replaces ad-hoc ``_xxx = None / get_xxx()`` patterns with a single registry
that controls creation, access, and graceful shutdown of every shared service.

Usage::

    from src.core.service_registry import services

    # In route handlers (or anywhere):
    market = services.market_service
    ai     = services.ai_service

    # In lifespan shutdown:
    await services.shutdown()

Design decisions:
    - **Lazy creation**: services are only instantiated on first access.
    - **Thread-safe**: uses a lock for the creation path (GIL already protects
      single-threaded async, but this is safe for ``--workers N`` too).
    - **Single shutdown path**: ``shutdown()`` calls close/cleanup on every
      service that holds external resources (HTTP clients, thread pools,
      connection pools, caches).
    - **No DI rewrite**: existing ``get_xxx_service()`` functions still work;
      they are simply wired to delegate to the registry internally.
"""

from __future__ import annotations

import logging
import threading
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from src.core.cache import CacheService
    from src.services.analysis_service import AnalysisService
    from src.services.broker_adapter import BrokerAggregator
    from src.services.data_provider_router import DataProviderRouter
    from src.services.fmp_client import FMPClient
    from src.services.market_service import MarketService
    from src.services.polygon_client import PolygonClient
    from src.services.tiingo_client import TiingoClient
    from src.services.unified_ai_service import UnifiedAIService
    from src.services.websocket_service import WebSocketService

logger = logging.getLogger(__name__)

_lock = threading.Lock()


class ServiceRegistry:
    """Central registry for application-scoped service singletons.

    Every service is lazily created on first access and cleaned up
    via :meth:`shutdown`.
    """

    def __init__(self) -> None:
        self._instances: dict[str, Any] = {}
        self._shutdown_called = False

    # ------------------------------------------------------------------
    # Generic accessor with lazy init
    # ------------------------------------------------------------------

    def _get_or_create(self, key: str, factory) -> Any:
        """Return the singleton for *key*, creating it via *factory* if needed."""
        instance = self._instances.get(key)
        if instance is not None:
            return instance
        with _lock:
            # Double-checked locking
            instance = self._instances.get(key)
            if instance is not None:
                return instance
            instance = factory()
            self._instances[key] = instance
            logger.debug("Service created: %s", key)
            return instance

    # ------------------------------------------------------------------
    # Service properties — one per logical service
    # ------------------------------------------------------------------

    @property
    def market_service(self) -> MarketService:
        def _factory():
            from src.services.market_service import MarketService

            return MarketService()

        return self._get_or_create("market_service", _factory)

    @property
    def fmp_client(self) -> FMPClient:
        def _factory():
            from src.services.fmp_client import FMPClient

            return FMPClient()

        return self._get_or_create("fmp_client", _factory)

    @property
    def polygon_client(self) -> PolygonClient:
        def _factory():
            from src.services.polygon_client import PolygonClient

            return PolygonClient()

        return self._get_or_create("polygon_client", _factory)

    @property
    def tiingo_client(self) -> TiingoClient:
        def _factory():
            from src.services.tiingo_client import TiingoClient

            return TiingoClient()

        return self._get_or_create("tiingo_client", _factory)

    @property
    def ai_service(self) -> UnifiedAIService:
        def _factory():
            from src.services.unified_ai_service import UnifiedAIService

            return UnifiedAIService()

        return self._get_or_create("ai_service", _factory)

    @property
    def analysis_service(self) -> AnalysisService:
        def _factory():
            from src.services.analysis_service import AnalysisService

            return AnalysisService()

        return self._get_or_create("analysis_service", _factory)

    @property
    def data_provider_router(self) -> DataProviderRouter:
        def _factory():
            from src.services.data_provider_router import DataProviderRouter

            return DataProviderRouter()

        return self._get_or_create("data_provider_router", _factory)

    @property
    def cache_service(self) -> CacheService:
        def _factory():
            from src.core.cache import CacheService

            return CacheService()

        return self._get_or_create("cache_service", _factory)

    @property
    def websocket_service(self) -> WebSocketService:
        def _factory():
            from src.services.websocket_service import WebSocketService

            return WebSocketService()

        return self._get_or_create("websocket_service", _factory)

    @property
    def broker_aggregator(self) -> BrokerAggregator:
        def _factory():
            from src.services.broker_adapter import BrokerAggregator

            return BrokerAggregator()

        return self._get_or_create("broker_aggregator", _factory)

    # ------------------------------------------------------------------
    # Lifecycle
    # ------------------------------------------------------------------

    async def shutdown(self) -> None:
        """Gracefully close every service that holds external resources.

        Called once during application shutdown (lifespan).
        Safe to call multiple times — subsequent calls are no-ops.
        """
        if self._shutdown_called:
            return
        self._shutdown_called = True
        logger.info("ServiceRegistry: shutting down %d services…", len(self._instances))

        for key, instance in list(self._instances.items()):
            try:
                # Close HTTP clients (FMPClient, PolygonClient, TiingoClient)
                if hasattr(instance, "close") and callable(instance.close):
                    instance.close()
                    logger.debug("Closed %s", key)

                # Clear in-memory caches
                if hasattr(instance, "_cache") and isinstance(instance._cache, dict):
                    instance._cache.clear()
                    logger.debug("Cleared cache for %s", key)

                # Shut down thread-pool executors
                if hasattr(instance, "shutdown") and callable(instance.shutdown):
                    instance.shutdown()
                    logger.debug("Shut down executor for %s", key)

            except Exception as e:
                logger.warning("Error shutting down %s: %s", key, e)

        self._instances.clear()
        logger.info("ServiceRegistry: shutdown complete")

    def reset(self) -> None:
        """Reset the registry (for testing only)."""
        self._instances.clear()
        self._shutdown_called = False


# Module-level singleton — THE global registry
services = ServiceRegistry()
