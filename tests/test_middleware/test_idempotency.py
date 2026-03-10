"""Tests for src/api/middleware/idempotency.py — helpers + dispatch."""

from __future__ import annotations

import hashlib
import json
from unittest.mock import MagicMock, patch

import pytest
from fastapi import FastAPI
from fastapi.testclient import TestClient
from starlette.responses import JSONResponse

from src.api.middleware.idempotency import (
    IDEMPOTENCY_TTL_HOURS,
    IdempotencyMiddleware,
    _extract_user_id,
    _lookup_key,
    _read_response_body,
    _store_key,
    cleanup_expired_keys,
)

# ---------------------------------------------------------------------------
# _extract_user_id
# ---------------------------------------------------------------------------


class TestExtractUserId:
    def test_with_user_on_state(self):
        request = MagicMock()
        request.state.user = MagicMock(id=42)
        assert _extract_user_id(request) == "42"

    def test_without_user_falls_to_auth_header(self):
        request = MagicMock()
        request.state = MagicMock(spec=[])  # no 'user' attribute
        request.headers = {"Authorization": "Bearer abc123"}
        result = _extract_user_id(request)
        expected = hashlib.sha256(b"Bearer abc123").hexdigest()[:16]
        assert result == expected

    def test_no_auth_header_anonymous(self):
        request = MagicMock()
        request.state = MagicMock(spec=[])
        request.headers = {}
        result = _extract_user_id(request)
        expected = hashlib.sha256(b"anonymous").hexdigest()[:16]
        assert result == expected


# ---------------------------------------------------------------------------
# _read_response_body
# ---------------------------------------------------------------------------


class TestReadResponseBody:
    @pytest.mark.asyncio
    async def test_json_body(self):
        async def body_iter():
            yield json.dumps({"status": "ok"}).encode()

        response = MagicMock()
        response.body_iterator = body_iter()
        result = await _read_response_body(response)
        assert result == {"status": "ok"}

    @pytest.mark.asyncio
    async def test_string_chunks(self):
        async def body_iter():
            yield '{"a":'
            yield '"b"}'

        response = MagicMock()
        response.body_iterator = body_iter()
        result = await _read_response_body(response)
        assert result == {"a": "b"}

    @pytest.mark.asyncio
    async def test_non_json_body(self):
        async def body_iter():
            yield b"not json"

        response = MagicMock()
        response.body_iterator = body_iter()
        result = await _read_response_body(response)
        assert result == "not json"


# ---------------------------------------------------------------------------
# _lookup_key
# ---------------------------------------------------------------------------


class TestLookupKey:
    @patch("src.database.connection.SessionLocal")
    def test_found(self, mock_session_cls):
        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db
        mock_row = MagicMock(response_status=200, response_body={"ok": True})
        mock_db.query.return_value.filter.return_value.first.return_value = mock_row

        result = _lookup_key("abc123")
        assert result == {"status": 200, "body": {"ok": True}}
        mock_db.close.assert_called_once()

    @patch("src.database.connection.SessionLocal")
    def test_not_found(self, mock_session_cls):
        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db
        mock_db.query.return_value.filter.return_value.first.return_value = None

        result = _lookup_key("missing")
        assert result is None
        mock_db.close.assert_called_once()

    @patch("src.database.connection.SessionLocal")
    def test_exception_returns_none(self, mock_session_cls):
        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db
        mock_db.query.side_effect = Exception("DB down")

        result = _lookup_key("bad")
        assert result is None
        mock_db.close.assert_called_once()


# ---------------------------------------------------------------------------
# _store_key
# ---------------------------------------------------------------------------


class TestStoreKey:
    @patch("src.database.connection.SessionLocal")
    def test_success(self, mock_session_cls):
        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db

        _store_key(
            key_hash="hash123",
            user_id="user1",
            request_path="/api/v1/test",
            request_method="POST",
            status_code=201,
            response_body={"id": 1},
        )
        mock_db.add.assert_called_once()
        mock_db.commit.assert_called_once()
        mock_db.close.assert_called_once()

    @patch("src.database.connection.SessionLocal")
    def test_exception_rolls_back(self, mock_session_cls):
        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db
        mock_db.add.side_effect = Exception("Constraint violation")

        _store_key(
            key_hash="hash",
            user_id="u",
            request_path="/test",
            request_method="POST",
            status_code=200,
            response_body={},
        )
        mock_db.rollback.assert_called_once()
        mock_db.close.assert_called_once()


# ---------------------------------------------------------------------------
# cleanup_expired_keys
# ---------------------------------------------------------------------------


class TestCleanupExpiredKeys:
    @patch("src.database.connection.SessionLocal")
    def test_deletes_expired(self, mock_session_cls):
        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db
        mock_db.query.return_value.filter.return_value.delete.return_value = 5

        count = cleanup_expired_keys()
        assert count == 5
        mock_db.commit.assert_called_once()
        mock_db.close.assert_called_once()

    @patch("src.database.connection.SessionLocal")
    def test_exception_returns_zero(self, mock_session_cls):
        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db
        mock_db.query.side_effect = Exception("DB error")

        count = cleanup_expired_keys()
        assert count == 0
        mock_db.rollback.assert_called_once()
        mock_db.close.assert_called_once()


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------


def test_ttl_hours():
    assert IDEMPOTENCY_TTL_HOURS == 24


# ---------------------------------------------------------------------------
# _store_key user_id parsing
# ---------------------------------------------------------------------------


class TestStoreKeyUserIdParsing:
    """Verify _store_key correctly parses numeric vs hash user_ids."""

    @patch("src.database.connection.SessionLocal")
    def test_numeric_user_id_stored_as_int(self, mock_session_cls):
        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db

        _store_key(
            key_hash="h1",
            user_id="42",
            request_path="/api/test",
            request_method="POST",
            status_code=200,
            response_body={"ok": True},
        )

        # Inspect the IdempotencyKey instance passed to db.add()
        row = mock_db.add.call_args[0][0]
        assert row.user_id == 42

    @patch("src.database.connection.SessionLocal")
    def test_hash_user_id_stored_as_none(self, mock_session_cls):
        mock_db = MagicMock()
        mock_session_cls.return_value = mock_db

        _store_key(
            key_hash="h2",
            user_id="a1b2c3d4e5f6",  # hash fallback, not numeric
            request_path="/api/test",
            request_method="POST",
            status_code=200,
            response_body={},
        )

        row = mock_db.add.call_args[0][0]
        assert row.user_id is None


# ---------------------------------------------------------------------------
# IdempotencyMiddleware.dispatch (integration-style with TestClient)
# ---------------------------------------------------------------------------


def _make_test_app() -> FastAPI:
    """Build a tiny FastAPI app with the idempotency middleware."""
    app = FastAPI()
    app.add_middleware(IdempotencyMiddleware)

    call_count = {"n": 0}

    @app.post("/api/v1/test")
    async def create_item():
        call_count["n"] += 1
        return {"created": True, "call": call_count["n"]}

    @app.get("/api/v1/test")
    async def list_items():
        return {"items": []}

    @app.post("/api/v1/error")
    async def error_endpoint():
        return JSONResponse({"error": "bad"}, status_code=500)

    # Expose call_count for assertions
    app.state.call_count = call_count
    return app


class TestIdempotencyDispatch:
    """Test the full middleware dispatch path via TestClient."""

    @patch("src.api.middleware.idempotency._store_key")
    @patch("src.api.middleware.idempotency._lookup_key", return_value=None)
    def test_post_without_header_passes_through(self, mock_lookup, mock_store):
        """POST without Idempotency-Key header bypasses middleware entirely."""
        app = _make_test_app()
        client = TestClient(app, raise_server_exceptions=False)

        resp = client.post("/api/v1/test")
        assert resp.status_code == 200
        assert resp.json()["created"] is True
        # Lookup should NOT be called (no header present)
        mock_lookup.assert_not_called()

    @patch("src.api.middleware.idempotency._store_key")
    @patch("src.api.middleware.idempotency._lookup_key", return_value=None)
    def test_get_with_header_passes_through(self, mock_lookup, mock_store):
        """GET requests skip idempotency even with the header."""
        app = _make_test_app()
        client = TestClient(app, raise_server_exceptions=False)

        resp = client.get("/api/v1/test", headers={"Idempotency-Key": "key-1"})
        assert resp.status_code == 200
        assert resp.json() == {"items": []}
        mock_lookup.assert_not_called()

    @patch("src.api.middleware.idempotency._store_key")
    @patch("src.api.middleware.idempotency._lookup_key", return_value=None)
    def test_post_with_new_key_stores_response(self, mock_lookup, mock_store):
        """First POST with a key executes handler and stores the result."""
        app = _make_test_app()
        client = TestClient(app, raise_server_exceptions=False)

        resp = client.post("/api/v1/test", headers={"Idempotency-Key": "unique-1"})
        assert resp.status_code == 200
        assert resp.json()["created"] is True
        # Should have tried lookup and then stored
        mock_lookup.assert_called_once()
        mock_store.assert_called_once()
        stored_kwargs = mock_store.call_args[1]
        assert stored_kwargs["status_code"] == 200
        assert stored_kwargs["request_path"] == "/api/v1/test"
        assert stored_kwargs["request_method"] == "POST"

    @patch("src.api.middleware.idempotency._store_key")
    @patch(
        "src.api.middleware.idempotency._lookup_key",
        return_value={"status": 200, "body": {"created": True, "call": 1}},
    )
    def test_duplicate_key_replays_cached_response(self, mock_lookup, mock_store):
        """Second POST with the same key replays the cached response."""
        app = _make_test_app()
        client = TestClient(app, raise_server_exceptions=False)

        resp = client.post("/api/v1/test", headers={"Idempotency-Key": "dup-1"})
        assert resp.status_code == 200
        assert resp.json() == {"created": True, "call": 1}
        assert resp.headers.get("X-Idempotent-Replayed") == "true"
        # Handler should NOT have been called (replayed from cache)
        assert app.state.call_count["n"] == 0
        # Store should NOT be called for replayed responses
        mock_store.assert_not_called()

    @patch("src.api.middleware.idempotency._store_key")
    @patch("src.api.middleware.idempotency._lookup_key", return_value=None)
    def test_500_response_not_cached(self, mock_lookup, mock_store):
        """Server errors (5xx) should NOT be cached."""
        app = _make_test_app()
        client = TestClient(app, raise_server_exceptions=False)

        resp = client.post("/api/v1/error", headers={"Idempotency-Key": "err-1"})
        assert resp.status_code == 500
        # Lookup was called, but store should NOT be called for 5xx
        mock_lookup.assert_called_once()
        mock_store.assert_not_called()

    @patch("src.api.middleware.idempotency._store_key")
    @patch("src.api.middleware.idempotency._lookup_key", return_value=None)
    def test_case_insensitive_header(self, mock_lookup, mock_store):
        """Header matching should be case-insensitive."""
        app = _make_test_app()
        client = TestClient(app, raise_server_exceptions=False)

        resp = client.post("/api/v1/test", headers={"idempotency-key": "lower-1"})
        assert resp.status_code == 200
        mock_lookup.assert_called_once()

    @patch("src.api.middleware.idempotency._store_key")
    @patch(
        "src.api.middleware.idempotency._lookup_key",
        return_value={"status": 201, "body": {"id": 99}},
    )
    def test_replayed_status_preserved(self, mock_lookup, mock_store):
        """Replayed responses preserve the original status code."""
        app = _make_test_app()
        client = TestClient(app, raise_server_exceptions=False)

        resp = client.post("/api/v1/test", headers={"Idempotency-Key": "status-1"})
        assert resp.status_code == 201
        assert resp.json() == {"id": 99}
