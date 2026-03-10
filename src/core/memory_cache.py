"""
Thread-safe in-memory TTL cache with stale-while-revalidate support.

Replaces the duplicate ``_cache`` / ``_cache_lock`` / ``_get_cached`` /
``_set_cache`` blocks that were independently implemented in 5 route
modules (market_movers, calendars, stock_compare, macro, sec_edgar).

Usage::

    from src.core.memory_cache import TTLCache

    _cache = TTLCache(max_size=64, default_ttl=300)

    data = _cache.get("earnings:2024-01-01")
    if data is None:
        data = await fetch_earnings(...)
        _cache.set("earnings:2024-01-01", data)

    # Or use a custom TTL per entry:
    _cache.set("heatmap:sp500", big_payload, ttl=900)

    # Stale-while-revalidate: return stale data instantly while
    # a background refresh runs (only one refresh at a time per key):
    data, is_stale = _cache.get_swr("heatmap:sp500", soft_ttl=900)
"""

import asyncio
import logging
import threading
import time
from typing import Any

logger = logging.getLogger(__name__)

__all__ = ["TTLCache"]


class TTLCache:
    """A simple thread-safe in-memory cache with per-entry TTL, LRU eviction,
    and stale-while-revalidate support.

    Parameters
    ----------
    max_size : int
        Maximum number of entries before eviction kicks in (default ``64``).
    default_ttl : int
        Default time-to-live in seconds (default ``300`` = 5 minutes).
    """

    __slots__ = ("_store", "_lock", "_max_size", "_default_ttl", "_refreshing")

    def __init__(self, max_size: int = 64, default_ttl: int = 300) -> None:
        self._store: dict[str, tuple[float, int, Any]] = {}  # key → (ts, ttl, data)
        self._lock = threading.Lock()
        self._max_size = max_size
        self._default_ttl = default_ttl
        self._refreshing: set[str] = set()  # keys currently being refreshed

    # ── Public API ────────────────────────────────────────────────────────

    def get(self, key: str) -> Any | None:
        """Return cached value if *key* exists and is not expired, else ``None``."""
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None
            ts, ttl, data = entry
            if (time.time() - ts) < ttl:
                return data
            # Expired — remove lazily
            self._store.pop(key, None)
            return None

    def set(self, key: str, data: Any, ttl: int | None = None) -> None:
        """Store *data* under *key* with an optional custom *ttl* (seconds)."""
        effective_ttl = ttl if ttl is not None else self._default_ttl
        with self._lock:
            self._evict_if_full()
            self._store[key] = (time.time(), effective_ttl, data)
            # Clear refresh flag if set — fresh data is now available
            self._refreshing.discard(key)

    # ── Stale-while-revalidate ────────────────────────────────────────────

    def get_swr(self, key: str, soft_ttl: int | None = None) -> tuple[Any | None, bool]:
        """Get cached data with stale-while-revalidate semantics.

        Parameters
        ----------
        key : str
            Cache key.
        soft_ttl : int | None
            The "fresh" TTL in seconds.  If the entry is older than
            *soft_ttl* but younger than the stored (hard) TTL, it is
            returned as stale (``is_stale=True``).  Defaults to half the
            stored TTL when not specified.

        Returns
        -------
        tuple[data | None, is_stale: bool]
            ``(data, False)`` — fresh hit
            ``(data, True)``  — stale hit (caller should trigger refresh)
            ``(None, True)``  — miss (no data at all)
        """
        with self._lock:
            entry = self._store.get(key)
            if entry is None:
                return None, True

            ts, hard_ttl, data = entry
            age = time.time() - ts
            effective_soft = soft_ttl if soft_ttl is not None else hard_ttl // 2

            if age < effective_soft:
                return data, False  # Fresh
            if age < hard_ttl:
                return data, True  # Stale but usable
            # Past hard TTL — expire it
            self._store.pop(key, None)
            return None, True

    def mark_refreshing(self, key: str) -> bool:
        """Atomically claim refresh ownership for *key*.

        Returns ``True`` if this caller won the race (should do the
        refresh).  Returns ``False`` if another coroutine/thread is
        already refreshing this key.
        """
        with self._lock:
            if key in self._refreshing:
                return False
            self._refreshing.add(key)
            return True

    def clear_refreshing(self, key: str) -> None:
        """Release refresh ownership (call in ``finally`` block)."""
        with self._lock:
            self._refreshing.discard(key)

    async def refresh_in_background(
        self,
        key: str,
        coro_factory,
        ttl: int | None = None,
    ) -> None:
        """Schedule a background cache refresh.

        Only one refresh per key runs at a time.  If another coroutine is
        already refreshing the same key, this call is a no-op.

        Parameters
        ----------
        key : str
            Cache key to refresh.
        coro_factory : callable
            An async callable (no args) that returns the new data.
        ttl : int | None
            TTL for the fresh entry.
        """
        if not self.mark_refreshing(key):
            return  # Already being refreshed

        async def _do_refresh():
            try:
                data = await coro_factory()
                self.set(key, data, ttl=ttl)
                logger.debug("Background refresh complete for key=%s", key)
            except Exception:
                logger.warning("Background refresh failed for key=%s", key, exc_info=True)
            finally:
                self.clear_refreshing(key)

        # Fire-and-forget in the current event loop
        asyncio.ensure_future(_do_refresh())

    def invalidate(self, key: str) -> bool:
        """Remove a specific key. Returns ``True`` if the key existed."""
        with self._lock:
            return self._store.pop(key, None) is not None

    def clear(self) -> int:
        """Remove all entries. Returns the number of entries cleared."""
        with self._lock:
            count = len(self._store)
            self._store.clear()
            return count

    @property
    def size(self) -> int:
        """Current number of entries (including potentially expired ones)."""
        return len(self._store)

    # ── Cache key builder ─────────────────────────────────────────────────

    @staticmethod
    def make_key(prefix: str, **params: str | int | float | None) -> str:
        """Build a deterministic cache key from a prefix + sorted query params.

        Example::

            TTLCache.make_key("earnings", from_date="2024-01-01", symbol="AAPL")
            # → "earnings|from_date=2024-01-01|symbol=AAPL"
        """
        parts = [prefix]
        for k in sorted(params):
            if params[k] is not None:
                parts.append(f"{k}={params[k]}")
        return "|".join(parts)

    # ── Internal ──────────────────────────────────────────────────────────

    def _evict_if_full(self) -> None:
        """Evict expired entries first, then oldest 25% if still full.

        Must be called while holding ``self._lock``.
        """
        if len(self._store) < self._max_size:
            return

        now = time.time()
        # Phase 1: remove expired entries
        expired = [k for k, (ts, ttl, _) in self._store.items() if (now - ts) >= ttl]
        for k in expired:
            del self._store[k]

        # Phase 2: if still full, evict oldest 25%
        if len(self._store) >= self._max_size:
            oldest = sorted(self._store, key=lambda k: self._store[k][0])
            for k in oldest[: max(1, len(oldest) // 4)]:
                del self._store[k]

    def __repr__(self) -> str:
        return (
            f"TTLCache(size={len(self._store)}, "
            f"max_size={self._max_size}, "
            f"default_ttl={self._default_ttl}s)"
        )
