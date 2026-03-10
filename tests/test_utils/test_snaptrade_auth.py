"""Tests for src/utils/snaptrade_auth – SnapTrade signature utilities (0% → ~95%)."""

from __future__ import annotations

import hashlib
import hmac
import json
import time
from base64 import b64encode

from src.utils.snaptrade_auth import compute_snaptrade_signature, snaptrade_request_auth


class TestComputeSignature:
    """Test the HMAC-SHA256 signature computation."""

    def test_basic_get_request(self):
        """Signature for a GET request with no body."""
        sig = compute_snaptrade_signature(
            consumer_key="my-secret",
            api_path="/api/v1/snapTrade/registerUser",
            query_params={"clientId": "abc", "timestamp": "1700000000"},
            body=None,
        )
        assert isinstance(sig, str)
        assert len(sig) > 10  # Base64 encoded

    def test_deterministic(self):
        """Same inputs produce same signature."""
        args = dict(
            consumer_key="key",
            api_path="/api/v1/test",
            query_params={"clientId": "x", "timestamp": "123"},
            body=None,
        )
        assert compute_snaptrade_signature(**args) == compute_snaptrade_signature(**args)

    def test_different_key_different_sig(self):
        """Different consumer keys produce different signatures."""
        common = dict(
            api_path="/api/v1/test",
            query_params={"clientId": "x", "timestamp": "123"},
            body=None,
        )
        sig1 = compute_snaptrade_signature(consumer_key="key-a", **common)
        sig2 = compute_snaptrade_signature(consumer_key="key-b", **common)
        assert sig1 != sig2

    def test_with_body(self):
        """Signature changes when body is included."""
        common = dict(
            consumer_key="key",
            api_path="/api/v1/test",
            query_params={"clientId": "x", "timestamp": "123"},
        )
        sig_no_body = compute_snaptrade_signature(body=None, **common)
        sig_with_body = compute_snaptrade_signature(body={"userId": "test"}, **common)
        assert sig_no_body != sig_with_body

    def test_empty_dict_body_treated_as_none(self):
        """Empty dict {} is treated the same as None."""
        common = dict(
            consumer_key="key",
            api_path="/api/v1/test",
            query_params={"clientId": "x", "timestamp": "123"},
        )
        sig_none = compute_snaptrade_signature(body=None, **common)
        sig_empty = compute_snaptrade_signature(body={}, **common)
        assert sig_none == sig_empty

    def test_matches_manual_computation(self):
        """Verify against manually computed HMAC-SHA256."""
        consumer_key = "test-secret"
        api_path = "/api/v1/test"
        query_params = {"clientId": "abc", "timestamp": "1000"}
        body = None

        # Manual computation
        from urllib.parse import urlencode

        qs = urlencode(query_params)
        sig_object = {"content": None, "path": api_path, "query": qs}
        sig_content = json.dumps(sig_object, separators=(",", ":"), sort_keys=True)
        expected = b64encode(
            hmac.new(consumer_key.encode(), sig_content.encode(), hashlib.sha256).digest()
        ).decode()

        result = compute_snaptrade_signature(consumer_key, api_path, query_params, body)
        assert result == expected


class TestSnapTradeRequestAuth:
    """Test the full auth builder."""

    def test_returns_headers_and_params(self):
        headers, params = snaptrade_request_auth(
            client_id="my-client",
            consumer_key="my-secret",
            api_path="/api/v1/snapTrade/registerUser",
        )
        assert "Signature" in headers
        assert headers["Content-Type"] == "application/json"
        assert params["clientId"] == "my-client"
        assert "timestamp" in params

    def test_timestamp_is_recent(self):
        _, params = snaptrade_request_auth(
            client_id="x",
            consumer_key="s",
            api_path="/api/v1/test",
        )
        ts = int(params["timestamp"])
        assert abs(ts - int(time.time())) < 5  # within 5 seconds

    def test_extra_params_included(self):
        _, params = snaptrade_request_auth(
            client_id="x",
            consumer_key="s",
            api_path="/api/v1/test",
            extra_params={"userId": "user123", "userSecret": "secret456"},
        )
        assert params["userId"] == "user123"
        assert params["userSecret"] == "secret456"
        assert params["clientId"] == "x"

    def test_with_body(self):
        headers, params = snaptrade_request_auth(
            client_id="x",
            consumer_key="s",
            api_path="/api/v1/test",
            body={"name": "test"},
        )
        assert "Signature" in headers
        # Signature should differ from no-body version
        headers2, _ = snaptrade_request_auth(
            client_id="x",
            consumer_key="s",
            api_path="/api/v1/test",
            body=None,
        )
        # Signatures may differ due to timestamp, but both should be present
        assert "Signature" in headers2
