"""Tests for src/auth/session_store – InMemorySessionStore."""

from __future__ import annotations

from src.auth.session_store import (
    InMemorySessionStore,
    get_session_store,
    reset_session_store,
)


class TestInMemorySessionStore:
    def _store(self):
        return InMemorySessionStore()

    def test_store_session(self):
        s = self._store()
        ok = s.store_session("sid1", {"user_id": 1, "ip": "127.0.0.1"}, ttl_seconds=3600)
        assert ok is True

    def test_get_session(self):
        s = self._store()
        s.store_session("sid1", {"user_id": 1}, ttl_seconds=3600)
        data = s.get_session("sid1")
        assert data is not None
        assert data["user_id"] == 1

    def test_get_nonexistent(self):
        s = self._store()
        assert s.get_session("nope") is None

    def test_delete_session(self):
        s = self._store()
        s.store_session("sid1", {"user_id": 1}, ttl_seconds=3600)
        s.delete_session("sid1")
        assert s.get_session("sid1") is None

    def test_add_user_session(self):
        s = self._store()
        ok = s.add_user_session(1, "sid1")
        assert ok is True

    def test_get_user_sessions(self):
        s = self._store()
        s.add_user_session(1, "sid1")
        s.add_user_session(1, "sid2")
        sessions = s.get_user_sessions(1)
        assert isinstance(sessions, list)
        assert len(sessions) >= 2

    def test_remove_user_session(self):
        s = self._store()
        s.add_user_session(1, "sid1")
        s.remove_user_session(1, "sid1")
        sessions = s.get_user_sessions(1)
        assert "sid1" not in sessions

    def test_refresh_session(self):
        s = self._store()
        s.store_session("sid1", {"user_id": 1}, ttl_seconds=3600)
        ok = s.refresh_session("sid1", ttl_seconds=7200)
        assert ok is True

    def test_blacklist(self):
        s = self._store()
        s.add_to_blacklist("jti123", expires_in_seconds=3600)
        assert s.is_blacklisted("jti123") is True

    def test_not_blacklisted(self):
        s = self._store()
        assert s.is_blacklisted("clean") is False


class TestSessionStoreFactory:
    def test_get_store(self):
        reset_session_store()
        store = get_session_store()
        assert store is not None

    def test_singleton(self):
        reset_session_store()
        s1 = get_session_store()
        s2 = get_session_store()
        assert s1 is s2

    def test_reset(self):
        reset_session_store()
        get_session_store()
        reset_session_store()
        s2 = get_session_store()
        # After reset, may or may not be same object
        assert s2 is not None
