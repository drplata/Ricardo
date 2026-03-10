"""Tests for src/core/cache – MemoryCacheBackend, CacheConfig, CacheBackend enum."""

from __future__ import annotations

import time

import pytest

from src.core.cache import (
    BaseCacheBackend,
    CacheBackend,
    CacheConfig,
    MemoryCacheBackend,
)

# ── Enums & Config ───────────────────────────────────────────


class TestCacheBackend:
    def test_values(self):
        assert CacheBackend.REDIS == "redis"
        assert CacheBackend.MEMORY == "memory"

    def test_count(self):
        assert len(CacheBackend) == 2


class TestCacheConfig:
    def test_defaults(self):
        cfg = CacheConfig()
        assert cfg.backend == CacheBackend.MEMORY
        assert cfg.default_ttl == 300
        assert cfg.max_memory_items == 10000
        assert cfg.key_prefix == "si:"
        assert cfg.serializer == "json"

    def test_custom(self):
        cfg = CacheConfig(backend=CacheBackend.REDIS, default_ttl=60, key_prefix="test:")
        assert cfg.backend == CacheBackend.REDIS
        assert cfg.default_ttl == 60


# ── BaseCacheBackend ─────────────────────────────────────────


class TestBaseCacheBackend:
    def test_abstract_get(self):
        b = BaseCacheBackend()
        with pytest.raises(NotImplementedError):
            b.get("key")

    def test_abstract_set(self):
        b = BaseCacheBackend()
        with pytest.raises(NotImplementedError):
            b.set("key", "val")

    def test_abstract_delete(self):
        b = BaseCacheBackend()
        with pytest.raises(NotImplementedError):
            b.delete("key")

    def test_abstract_exists(self):
        b = BaseCacheBackend()
        with pytest.raises(NotImplementedError):
            b.exists("key")

    def test_abstract_clear(self):
        b = BaseCacheBackend()
        with pytest.raises(NotImplementedError):
            b.clear()

    def test_abstract_get_stats(self):
        b = BaseCacheBackend()
        with pytest.raises(NotImplementedError):
            b.get_stats()


# ── MemoryCacheBackend ───────────────────────────────────────


class TestMemoryCacheBackend:
    def test_set_and_get(self):
        c = MemoryCacheBackend()
        c.set("k", "v")
        assert c.get("k") == "v"

    def test_get_missing(self):
        c = MemoryCacheBackend()
        assert c.get("nope") is None

    def test_ttl_expiration(self):
        c = MemoryCacheBackend()
        c.set("k", "v", ttl=1)
        assert c.get("k") == "v"
        time.sleep(1.1)
        assert c.get("k") is None

    def test_no_ttl_never_expires(self):
        c = MemoryCacheBackend()
        c.set("k", "v")
        assert c.get("k") == "v"

    def test_delete_existing(self):
        c = MemoryCacheBackend()
        c.set("k", "v")
        assert c.delete("k") is True
        assert c.get("k") is None

    def test_delete_missing(self):
        c = MemoryCacheBackend()
        assert c.delete("k") is False

    def test_exists(self):
        c = MemoryCacheBackend()
        assert c.exists("k") is False
        c.set("k", "v")
        assert c.exists("k") is True

    def test_exists_expired(self):
        c = MemoryCacheBackend()
        c.set("k", "v", ttl=1)
        time.sleep(1.1)
        assert c.exists("k") is False

    def test_clear_all(self):
        c = MemoryCacheBackend()
        c.set("a", 1)
        c.set("b", 2)
        count = c.clear()
        assert count == 2
        assert c.get("a") is None

    def test_clear_pattern(self):
        c = MemoryCacheBackend()
        c.set("ns:a", 1)
        c.set("ns:b", 2)
        c.set("other", 3)
        count = c.clear("ns:*")
        assert count == 2
        assert c.get("other") == 3

    def test_stats(self):
        c = MemoryCacheBackend(max_items=100)
        c.set("k", "v")
        c.get("k")  # hit
        c.get("miss")  # miss
        stats = c.get_stats()
        assert stats["backend"] == "memory"
        assert stats["items"] == 1
        assert stats["hits"] == 1
        assert stats["misses"] == 1
        assert stats["hit_rate"] == 50.0

    def test_eviction_on_capacity(self):
        c = MemoryCacheBackend(max_items=5)
        for i in range(10):
            c.set(f"k{i}", i)
        # Should still work, just evicted older items
        assert c.get("k9") == 9

    def test_evict_expired(self):
        c = MemoryCacheBackend()
        c.set("a", 1, ttl=1)
        c.set("b", 2)
        time.sleep(1.1)
        count = c._evict_expired()
        assert count == 1
        assert c.get("b") == 2

    def test_complex_values(self):
        c = MemoryCacheBackend()
        data = {"list": [1, 2, 3], "nested": {"key": "val"}}
        c.set("complex", data)
        assert c.get("complex") == data

    def test_stats_empty(self):
        c = MemoryCacheBackend()
        stats = c.get_stats()
        assert stats["hit_rate"] == 0
        assert stats["items"] == 0
