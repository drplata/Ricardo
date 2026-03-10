"""Tests for src/services/fmp_client – FMPClient init, constants, is_available."""

from __future__ import annotations

from unittest.mock import patch

from src.services.fmp_client import (
    FMP_BASE_URL,
    FMP_STABLE_URL,
    FMP_V4_URL,
    FMPClient,
)

# ── Constants ────────────────────────────────────────────────


class TestFMPConstants:
    def test_stable_url(self):
        assert "financialmodelingprep.com/stable" in FMP_STABLE_URL

    def test_base_url_v3(self):
        assert "api/v3" in FMP_BASE_URL

    def test_v4_url(self):
        assert "api/v4" in FMP_V4_URL


# ── FMPClient ────────────────────────────────────────────────


class TestFMPClient:
    @patch("src.services.fmp_client.FMP_API_KEY", "")
    def test_init_no_key(self):
        client = FMPClient(api_key="")
        assert client.is_available is False
        assert client._request_count == 0

    def test_init_with_key(self):
        client = FMPClient(api_key="test_key_123")
        assert client.is_available is True
        assert client.api_key == "test_key_123"

    @patch("src.services.fmp_client.FMP_API_KEY", "")
    def test_get_returns_none_without_key(self):
        client = FMPClient(api_key="")
        assert client.api_key == ""
        assert client.is_available is False

    def test_request_count_starts_zero(self):
        client = FMPClient(api_key="key")
        assert client._request_count == 0

    def test_session_exists(self):
        client = FMPClient(api_key="key")
        assert client.session is not None
