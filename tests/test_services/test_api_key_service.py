"""Tests for src/services/api_key_service — DB-backed API key management."""

from __future__ import annotations

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

from src.services.api_key_service import (
    SCOPE_BUNDLES,
    ApiKey,
    ApiKeyScope,
    ApiKeyService,
    ApiKeyValidation,
    get_api_key_service,
)

# ── Enums & Constants ──────────────────────────────────────────


class TestApiKeyScope:
    def test_values(self):
        assert ApiKeyScope.READ_PORTFOLIO == "read:portfolio"
        assert ApiKeyScope.LIVE_TRADING == "live:trading"
        assert ApiKeyScope.ADMIN == "admin"

    def test_scope_bundles(self):
        assert "read_only" in SCOPE_BUNDLES
        assert "trading" in SCOPE_BUNDLES
        assert "full_access" in SCOPE_BUNDLES
        assert ApiKeyScope.READ_PORTFOLIO in SCOPE_BUNDLES["read_only"]


# ── ApiKey Dataclass ───────────────────────────────────────────


class TestApiKeyDataclass:
    def test_creation(self):
        key = ApiKey(
            key_id="k1",
            user_id="u1",
            name="Test Key",
            key_hash="hash123",
            key_prefix="sk_test_abc",
            scopes=[ApiKeyScope.READ_PORTFOLIO],
        )
        assert key.is_active is True
        assert key.usage_count == 0
        assert key.expires_at is None

    def test_has_scope(self):
        key = ApiKey(
            key_id="k1",
            user_id="u1",
            name="t",
            key_hash="h",
            key_prefix="p",
            scopes=[ApiKeyScope.READ_PORTFOLIO],
        )
        assert key.has_scope(ApiKeyScope.READ_PORTFOLIO) is True
        assert key.has_scope(ApiKeyScope.LIVE_TRADING) is False

    def test_admin_has_all_scopes(self):
        key = ApiKey(
            key_id="k1",
            user_id="u1",
            name="Admin",
            key_hash="h",
            key_prefix="p",
            scopes=[ApiKeyScope.ADMIN],
        )
        assert key.has_scope(ApiKeyScope.LIVE_TRADING) is True
        assert key.has_scope(ApiKeyScope.READ_PORTFOLIO) is True

    def test_is_valid(self):
        key = ApiKey(
            key_id="k1",
            user_id="u1",
            name="t",
            key_hash="h",
            key_prefix="p",
            scopes=[],
            is_active=True,
        )
        assert key.is_valid() is True

    def test_is_valid_inactive(self):
        key = ApiKey(
            key_id="k1",
            user_id="u1",
            name="t",
            key_hash="h",
            key_prefix="p",
            scopes=[],
            is_active=False,
        )
        assert key.is_valid() is False

    def test_is_valid_expired(self):
        key = ApiKey(
            key_id="k1",
            user_id="u1",
            name="t",
            key_hash="h",
            key_prefix="p",
            scopes=[],
            expires_at=datetime.now(UTC) - timedelta(hours=1),
        )
        assert key.is_valid() is False

    def test_to_dict(self):
        key = ApiKey(
            key_id="k1",
            user_id="u1",
            name="My Key",
            key_hash="h",
            key_prefix="sk_test_12",
            scopes=[ApiKeyScope.READ_PORTFOLIO, ApiKeyScope.READ_MARKET],
        )
        d = key.to_dict()
        assert d["key_id"] == "k1"
        assert d["name"] == "My Key"
        assert "read:portfolio" in d["scopes"]
        assert "key_hash" not in d  # hash should NOT be in API response

    def test_to_dict_without_stats(self):
        key = ApiKey(
            key_id="k1",
            user_id="u1",
            name="t",
            key_hash="h",
            key_prefix="p",
            scopes=[],
        )
        d = key.to_dict(include_stats=False)
        assert "last_used_at" not in d
        assert "usage_count" not in d


# ── ApiKeyValidation ───────────────────────────────────────────


class TestApiKeyValidation:
    def test_valid(self):
        v = ApiKeyValidation(valid=True, user_id="u1")
        assert v.valid is True
        assert v.error is None

    def test_invalid(self):
        v = ApiKeyValidation(valid=False, error="expired")
        assert v.valid is False
        assert v.error == "expired"


# ── ApiKeyService ──────────────────────────────────────────────


class TestApiKeyService:
    """Test service methods with mocked DB and crypto."""

    def _make_service(self):
        return ApiKeyService()

    @patch("src.services.api_key_service._get_crypto")
    def test_create_key_no_db(self, mock_crypto):
        """create_key works without DB — returns key in memory."""
        crypto = MagicMock()
        crypto.hmac_hash.return_value = "hmac_hash_value"
        crypto.encrypt_json.return_value = "encrypted_blob"
        mock_crypto.return_value = crypto

        svc = self._make_service()
        plain_key, api_key = svc.create_key(
            user_id="42",
            name="Dev Key",
        )

        assert plain_key.startswith("sk_test_")
        assert api_key.name == "Dev Key"
        assert api_key.user_id == "42"
        assert api_key.key_hash == "hmac_hash_value"
        # Default scope = read_only
        assert ApiKeyScope.READ_PORTFOLIO in api_key.scopes

    @patch("src.services.api_key_service._get_crypto")
    def test_create_key_with_bundle(self, mock_crypto):
        crypto = MagicMock()
        crypto.hmac_hash.return_value = "h"
        crypto.encrypt_json.return_value = "e"
        mock_crypto.return_value = crypto

        svc = self._make_service()
        _, api_key = svc.create_key(
            user_id="1",
            name="Trading",
            scope_bundle="trading",
        )
        assert ApiKeyScope.PAPER_TRADING in api_key.scopes

    @patch("src.services.api_key_service._get_crypto")
    def test_create_key_with_explicit_scopes(self, mock_crypto):
        crypto = MagicMock()
        crypto.hmac_hash.return_value = "h"
        crypto.encrypt_json.return_value = "e"
        mock_crypto.return_value = crypto

        svc = self._make_service()
        _, api_key = svc.create_key(
            user_id="1",
            name="Custom",
            scopes=[ApiKeyScope.ADMIN],
        )
        assert api_key.scopes == [ApiKeyScope.ADMIN]

    @patch("src.services.api_key_service._get_crypto")
    def test_create_key_with_expiry(self, mock_crypto):
        crypto = MagicMock()
        crypto.hmac_hash.return_value = "h"
        crypto.encrypt_json.return_value = "e"
        mock_crypto.return_value = crypto

        svc = self._make_service()
        _, api_key = svc.create_key(
            user_id="1",
            name="Temp",
            expires_in_days=30,
        )
        assert api_key.expires_at is not None
        assert api_key.expires_at > datetime.now(UTC)

    @patch("src.services.api_key_service._get_crypto")
    def test_create_key_with_db(self, mock_crypto):
        crypto = MagicMock()
        crypto.hmac_hash.return_value = "h"
        crypto.encrypt_json.return_value = "e"
        mock_crypto.return_value = crypto

        db = MagicMock()
        svc = self._make_service()

        with patch.object(svc, "_get_model") as mock_model:
            MockRow = MagicMock()
            mock_model.return_value = MockRow

            plain_key, api_key = svc.create_key(
                user_id="42",
                name="Persisted",
                db=db,
            )

        db.add.assert_called_once()
        db.commit.assert_called_once()
        db.refresh.assert_called_once()

    def test_validate_key_bad_format(self):
        svc = self._make_service()
        result = svc.validate_key("not_a_valid_key")
        assert result.valid is False
        assert "format" in result.error.lower()

    def test_validate_key_no_db(self):
        svc = self._make_service()
        # Without DB, falls back to in-memory store — key won't be there
        result = svc.validate_key("sk_test_something")
        assert result.valid is False
        assert "not found" in result.error.lower()

    @patch("src.services.api_key_service._get_crypto")
    def test_validate_key_not_found(self, mock_crypto):
        crypto = MagicMock()
        crypto.hmac_hash.return_value = "unknown_hash"
        mock_crypto.return_value = crypto

        db = MagicMock()
        svc = self._make_service()

        with patch.object(svc, "_get_model") as mock_model:
            MockModel = MagicMock()
            db.query.return_value.filter.return_value.first.return_value = None
            mock_model.return_value = MockModel

            result = svc.validate_key("sk_test_abc", db=db)
        assert result.valid is False
        assert "not found" in result.error.lower()

    def test_get_key_no_db(self):
        svc = self._make_service()
        assert svc.get_key("some-id") is None

    def test_get_user_keys_no_db(self):
        svc = self._make_service()
        assert svc.get_user_keys("42") == []

    def test_revoke_key_no_db(self):
        svc = self._make_service()
        assert svc.revoke_key("k1", "u1") is False

    def test_delete_key_no_db(self):
        svc = self._make_service()
        assert svc.delete_key("k1", "u1") is False


# ── Singleton ──────────────────────────────────────────────────


class TestSingleton:
    def test_get_api_key_service(self):
        svc = get_api_key_service()
        assert isinstance(svc, ApiKeyService)

    def test_singleton_returns_same_instance(self):
        s1 = get_api_key_service()
        s2 = get_api_key_service()
        assert s1 is s2
