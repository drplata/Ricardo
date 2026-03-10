"""Tests for src/auth/authorization.py — IDOR protection & ownership validation.

Covers: AuthorizationError, verify_user_access, verify_resource_ownership,
_get_model_map, require_ownership, require_self_or_admin decorators.
"""

from unittest.mock import MagicMock, patch

import pytest

from src.auth.authorization import (
    AuthorizationError,
    require_ownership,
    require_self_or_admin,
    verify_resource_ownership,
    verify_user_access,
)

# ============================================================================
# AuthorizationError
# ============================================================================


class TestAuthorizationError:
    def test_default_message(self):
        err = AuthorizationError()
        assert str(err) == "Access denied"
        assert err.resource_type is None
        assert err.resource_id is None

    def test_custom_message(self):
        err = AuthorizationError("No access", "portfolio", 42)
        assert str(err) == "No access"
        assert err.resource_type == "portfolio"
        assert err.resource_id == 42

    def test_is_exception(self):
        assert issubclass(AuthorizationError, Exception)

    def test_message_attribute(self):
        err = AuthorizationError("forbidden")
        assert err.message == "forbidden"


# ============================================================================
# verify_user_access
# ============================================================================


class TestVerifyUserAccess:
    def test_admin_can_access_any_user(self):
        db = MagicMock()
        result = verify_user_access(
            db, requesting_user_id=1, requesting_user_role="admin", target_user_id=99
        )
        assert result is True

    def test_super_admin_can_access_any_user(self):
        db = MagicMock()
        result = verify_user_access(
            db, requesting_user_id=1, requesting_user_role="super_admin", target_user_id=99
        )
        assert result is True

    def test_user_can_access_own_data(self):
        db = MagicMock()
        result = verify_user_access(
            db, requesting_user_id=5, requesting_user_role="user", target_user_id=5
        )
        assert result is True

    def test_user_cannot_access_other_user(self):
        db = MagicMock()
        with pytest.raises(AuthorizationError, match="permission"):
            verify_user_access(
                db, requesting_user_id=5, requesting_user_role="user", target_user_id=10
            )


# ============================================================================
# verify_resource_ownership
# ============================================================================


class TestVerifyResourceOwnership:
    def test_admin_bypass(self):
        db = MagicMock()
        result = verify_resource_ownership(
            db, user_id=1, user_role="admin", resource_type="portfolio", resource_id=99
        )
        assert result is True

    def test_super_admin_bypass(self):
        db = MagicMock()
        result = verify_resource_ownership(
            db, user_id=1, user_role="super_admin", resource_type="portfolio", resource_id=99
        )
        assert result is True

    @patch("src.auth.authorization._get_model_map")
    def test_unknown_resource_type_raises(self, mock_map):
        mock_map.return_value = {}
        db = MagicMock()
        with pytest.raises(AuthorizationError, match="Unknown resource type"):
            verify_resource_ownership(
                db, user_id=1, user_role="user", resource_type="unknown", resource_id=1
            )

    @patch("src.auth.authorization._get_model_map")
    def test_resource_not_found_raises(self, mock_map):
        model = MagicMock()
        model.id = "id"
        mock_map.return_value = {"portfolio": model}
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = None
        with pytest.raises(AuthorizationError, match="not found"):
            verify_resource_ownership(
                db, user_id=1, user_role="user", resource_type="portfolio", resource_id=999
            )

    @patch("src.auth.authorization._get_model_map")
    def test_owner_matches(self, mock_map):
        model = MagicMock()
        mock_map.return_value = {"portfolio": model}
        resource = MagicMock()
        resource.user_id = 5
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = resource
        result = verify_resource_ownership(
            db, user_id=5, user_role="user", resource_type="portfolio", resource_id=1
        )
        assert result is True

    @patch("src.auth.authorization._get_model_map")
    def test_non_owner_raises(self, mock_map):
        model = MagicMock()
        mock_map.return_value = {"portfolio": model}
        resource = MagicMock()
        resource.user_id = 10
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = resource
        with pytest.raises(AuthorizationError, match="permission"):
            verify_resource_ownership(
                db, user_id=5, user_role="user", resource_type="portfolio", resource_id=1
            )

    @patch("src.auth.authorization._get_model_map")
    def test_no_owner_field_raises(self, mock_map):
        model = MagicMock()
        mock_map.return_value = {"portfolio": model}
        resource = MagicMock(spec=[])  # No attributes
        db = MagicMock()
        db.query.return_value.filter.return_value.first.return_value = resource
        with pytest.raises(AuthorizationError, match="cannot be determined"):
            verify_resource_ownership(
                db, user_id=5, user_role="user", resource_type="portfolio", resource_id=1
            )


# ============================================================================
# _get_model_map
# ============================================================================


class TestGetModelMap:
    def test_returns_dict(self):
        from src.auth.authorization import _get_model_map

        result = _get_model_map()
        assert isinstance(result, dict)
        assert "portfolio" in result
        assert "user" in result
        assert "subscription" in result
        assert "watchlist" in result
        assert "payment" in result
        assert "credit" in result


# ============================================================================
# require_ownership decorator
# ============================================================================


class TestRequireOwnership:
    def test_missing_params_raises_value_error(self):
        @require_ownership("portfolio", "portfolio_id")
        def delete_portfolio(**kwargs):
            return "deleted"

        with pytest.raises(ValueError, match="Missing required"):
            delete_portfolio(db=None, user_id=1, user_role="user", portfolio_id=1)

    @patch("src.auth.authorization.verify_resource_ownership", return_value=True)
    def test_passes_through_when_authorized(self, mock_verify):
        @require_ownership("portfolio", "portfolio_id")
        def delete_portfolio(**kwargs):
            return "deleted"

        result = delete_portfolio(db=MagicMock(), user_id=1, user_role="user", portfolio_id=42)
        assert result == "deleted"
        mock_verify.assert_called_once()

    @patch("src.auth.authorization.verify_resource_ownership", side_effect=AuthorizationError("no"))
    def test_raises_when_unauthorized(self, mock_verify):
        @require_ownership("portfolio", "portfolio_id")
        def delete_portfolio(**kwargs):
            return "deleted"

        with pytest.raises(AuthorizationError):
            delete_portfolio(db=MagicMock(), user_id=1, user_role="user", portfolio_id=42)


# ============================================================================
# require_self_or_admin decorator
# ============================================================================


class TestRequireSelfOrAdmin:
    def test_missing_params_raises_value_error(self):
        @require_self_or_admin("target_user_id")
        def get_profile(**kwargs):
            return "profile"

        with pytest.raises(ValueError, match="Missing required"):
            get_profile(db=None, requesting_user_id=1, user_role="user", target_user_id=1)

    @patch("src.auth.authorization.verify_user_access", return_value=True)
    def test_passes_self_access(self, mock_verify):
        @require_self_or_admin("target_user_id")
        def get_profile(**kwargs):
            return "profile"

        result = get_profile(
            db=MagicMock(), requesting_user_id=5, user_role="user", target_user_id=5
        )
        assert result == "profile"

    @patch("src.auth.authorization.verify_user_access", side_effect=AuthorizationError("no"))
    def test_raises_when_not_self_or_admin(self, mock_verify):
        @require_self_or_admin("target_user_id")
        def get_profile(**kwargs):
            return "profile"

        with pytest.raises(AuthorizationError):
            get_profile(db=MagicMock(), requesting_user_id=5, user_role="user", target_user_id=10)

    @patch("src.auth.authorization.verify_user_access", return_value=True)
    def test_uses_current_user_id_param(self, mock_verify):
        @require_self_or_admin("target_user_id")
        def get_profile(**kwargs):
            return "profile"

        result = get_profile(
            db=MagicMock(), current_user_id=5, user_role="admin", target_user_id=99
        )
        assert result == "profile"
