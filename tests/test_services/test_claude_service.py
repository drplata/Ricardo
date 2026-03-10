"""Tests for src/services/claude_service.py – cache and rate limiter."""

import time
from datetime import UTC, datetime

from src.services.claude_service import ClaudeResponseCache, RateLimiter


class TestClaudeResponseCache:
    def test_init(self):
        c = ClaudeResponseCache(max_size=100, default_ttl=300)
        assert c.max_size == 100
        assert c.default_ttl == 300

    def test_set_and_get(self):
        c = ClaudeResponseCache()
        c.set("analysis", "prompt1", {"result": "ok"})
        val = c.get("analysis", "prompt1")
        assert val == {"result": "ok"}

    def test_get_miss(self):
        c = ClaudeResponseCache()
        assert c.get("analysis", "nonexistent") is None

    def test_ttl_expiry(self):
        c = ClaudeResponseCache(default_ttl=1)
        c.set("analysis", "prompt1", "value", ttl=1)
        time.sleep(1.1)
        assert c.get("analysis", "prompt1") is None

    def test_lru_eviction(self):
        c = ClaudeResponseCache(max_size=2)
        c.set("a", "p1", "v1")
        c.set("a", "p2", "v2")
        c.set("a", "p3", "v3")  # Should evict p1
        assert c.get("a", "p1") is None
        assert c.get("a", "p2") == "v2"

    def test_clear(self):
        c = ClaudeResponseCache()
        c.set("a", "p1", "v1")
        c.clear()
        assert c.get("a", "p1") is None

    def test_stats(self):
        c = ClaudeResponseCache()
        c.set("a", "p1", "v1")
        c.get("a", "p1")  # hit
        c.get("a", "p2")  # miss
        stats = c.stats
        assert stats["hits"] == 1
        assert stats["misses"] == 1
        assert stats["size"] == 1

    def test_make_key_deterministic(self):
        c = ClaudeResponseCache()
        k1 = c._make_key("analysis", "prompt")
        k2 = c._make_key("analysis", "prompt")
        assert k1 == k2

    def test_make_key_different(self):
        c = ClaudeResponseCache()
        k1 = c._make_key("analysis", "prompt1")
        k2 = c._make_key("analysis", "prompt2")
        assert k1 != k2


class TestRateLimiter:
    def test_init(self):
        rl = RateLimiter(requests_per_minute=10, tokens_per_day=50000)
        assert rl.requests_per_minute == 10
        assert rl.tokens_per_day == 50000

    def test_daily_reset(self):
        rl = RateLimiter()
        rl._daily_tokens = 50000
        rl._daily_cost = 3.0
        # Simulate new day
        from datetime import date, timedelta

        rl._day_start = date.today() - timedelta(days=1)
        rl._reset_daily_if_needed()
        assert rl._daily_tokens == 0
        assert rl._daily_cost == 0.0

    def test_no_reset_same_day(self):
        rl = RateLimiter()
        rl._daily_tokens = 500
        rl._reset_daily_if_needed()
        assert rl._daily_tokens == 500

    def test_backoff_calculation(self):
        rl = RateLimiter()
        rl._consecutive_limit_hits = 0
        assert rl._calculate_backoff() == rl._base_backoff_seconds

        rl._consecutive_limit_hits = 3
        backoff = rl._calculate_backoff()
        assert backoff == rl._base_backoff_seconds * 4  # 2^(3-1) = 4

    def test_backoff_capped(self):
        rl = RateLimiter()
        rl._consecutive_limit_hits = 100
        backoff = rl._calculate_backoff()
        assert backoff == rl._max_backoff_seconds

    def test_check_backoff_no_active(self):
        rl = RateLimiter()
        active, msg = rl._check_backoff()
        assert active is False
        assert msg == ""

    def test_check_backoff_active(self):
        rl = RateLimiter()
        rl._backoff_until = datetime.now(UTC) + __import__("datetime").timedelta(seconds=30)
        active, msg = rl._check_backoff()
        assert active is True
        assert "wait" in msg.lower()

    def test_trigger_backoff(self):
        rl = RateLimiter()
        rl._trigger_backoff("test")
        assert rl._consecutive_limit_hits == 1
        assert rl._backoff_until is not None
