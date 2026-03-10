"""Tests for src/services/token_blacklist_service – BlacklistConfig, InMemoryBlacklist deep tests."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta

from src.services.token_blacklist_service import (
    BlacklistConfig,
    InMemoryBlacklist,
)

# ── BlacklistConfig ──────────────────────────────────────────


class TestBlacklistConfigDeep:
    def test_defaults(self):
        cfg = BlacklistConfig()
        assert cfg.access_token_ttl == 1800
        assert cfg.refresh_token_ttl == 604800
        assert cfg.cleanup_interval == 300

    def test_is_dataclass(self):
        from dataclasses import fields as dc_fields

        fnames = {f.name for f in dc_fields(BlacklistConfig)}
        assert "use_redis" in fnames
        assert "redis_url" in fnames
        assert "access_token_ttl" in fnames
        assert "refresh_token_ttl" in fnames


# ── InMemoryBlacklist ────────────────────────────────────────


class TestInMemoryBlacklistDeep:
    def test_empty_init(self):
        bl = InMemoryBlacklist()
        assert len(bl._blacklist) == 0
        assert len(bl._user_revocations) == 0

    def test_add_and_check(self):
        bl = InMemoryBlacklist()
        exp = datetime.now(UTC) + timedelta(hours=1)
        bl.add_token("tok_1", exp)
        assert bl.is_blacklisted("tok_1") is True

    def test_not_blacklisted(self):
        bl = InMemoryBlacklist()
        assert bl.is_blacklisted("unknown") is False

    def test_multiple_tokens(self):
        bl = InMemoryBlacklist()
        exp = datetime.now(UTC) + timedelta(hours=1)
        for i in range(10):
            bl.add_token(f"tok_{i}", exp)
        for i in range(10):
            assert bl.is_blacklisted(f"tok_{i}") is True
        assert bl.is_blacklisted("tok_99") is False

    def test_add_returns_true(self):
        bl = InMemoryBlacklist()
        exp = datetime.now(UTC) + timedelta(minutes=30)
        result = bl.add_token("abc", exp)
        assert result is True
