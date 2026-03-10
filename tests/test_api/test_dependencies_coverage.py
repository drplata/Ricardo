"""Tests for src/api/dependencies.py — dependency functions and classes.

Covers: get_current_user, get_optional_user, require_admin, require_super_admin,
CreditChecker, require_paper_mode, require_live_mode, JurisdictionChecker,
RateLimiter, get_current_user_ws.
"""

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest
from fastapi import HTTPException

from src.api.dependencies import (
    CreditChecker,
    JurisdictionChecker,
    RateLimiter,
    _rate_limit_store,
    get_current_user,
    get_optional_user,
    rate_limit,
    require_admin,
    require_credits,
    require_jurisdiction,
    require_live_mode,
    require_paper_mode,
    require_super_admin,
)

# ============================================================================
# get_current_user
# ============================================================================


class TestGetCurrentUser:
    @pytest.mark.asyncio
    async def test_no_token_raises_401(self):
        db = MagicMock()
        with pytest.raises(HTTPException) as exc_info:
            await get_current_user(token=None, db=db)
        assert exc_info.value.status_code == 401

    @pytest.mark.asyncio
    async def test_empty_token_raises_401(self):
        db = MagicMock()
        with pytest.raises(HTTPException) as exc_info:
            await get_current_user(token="", db=db)
        assert exc_info.value.status_code == 401

    @pytest.mark.asyncio
    @patch("src.api.dependencies.verify_token", return_value=None)
    async def test_invalid_token_raises_401(self, mock_verify):
        db = MagicMock()
        with pytest.raises(HTTPException) as exc_info:
            await get_current_user(token="bad.token", db=db)
        assert exc_info.value.status_code == 401

    @pytest.mark.asyncio
    @patch("src.core.sentry.set_user")
    @patch("src.api.dependencies.verify_token")
    async def test_valid_token_returns_user(self, mock_verify, mock_set_user):
        payload = MagicMock()
        payload.sub = "42"
        mock_verify.return_value = payload

        user = MagicMock()
        user.id = 42
        user.is_active = True
        user.email = "test@test.com"
        user.username = "testuser"

        db = MagicMock()
        db.query.return_value.get.return_value = user

        result = await get_current_user(token="valid.token", db=db)
        assert result == user

    @pytest.mark.asyncio
    @patch("src.api.dependencies.verify_token")
    async def test_user_not_found_raises_401(self, mock_verify):
        payload = MagicMock()
        payload.sub = "999"
        mock_verify.return_value = payload

        db = MagicMock()
        db.query.return_value.get.return_value = None

        with pytest.raises(HTTPException) as exc_info:
            await get_current_user(token="valid.token", db=db)
        assert exc_info.value.status_code == 401

    @pytest.mark.asyncio
    @patch("src.api.dependencies.verify_token")
    async def test_inactive_user_raises_403(self, mock_verify):
        payload = MagicMock()
        payload.sub = "42"
        mock_verify.return_value = payload

        user = MagicMock()
        user.is_active = False

        db = MagicMock()
        db.query.return_value.get.return_value = user

        with pytest.raises(HTTPException) as exc_info:
            await get_current_user(token="valid.token", db=db)
        assert exc_info.value.status_code == 403


# ============================================================================
# get_optional_user
# ============================================================================


class TestGetOptionalUser:
    @pytest.mark.asyncio
    async def test_no_token_returns_none(self):
        result = await get_optional_user(token=None, db=MagicMock())
        assert result is None

    @pytest.mark.asyncio
    @patch("src.api.dependencies.verify_token", return_value=None)
    async def test_invalid_token_returns_none(self, mock_verify):
        result = await get_optional_user(token="bad", db=MagicMock())
        assert result is None

    @pytest.mark.asyncio
    @patch("src.api.dependencies.verify_token")
    async def test_inactive_user_returns_none(self, mock_verify):
        payload = MagicMock()
        payload.sub = "42"
        mock_verify.return_value = payload

        user = MagicMock()
        user.is_active = False
        db = MagicMock()
        db.query.return_value.get.return_value = user

        result = await get_optional_user(token="valid", db=db)
        assert result is None


# ============================================================================
# require_admin / require_super_admin
# ============================================================================


class TestRequireAdmin:
    @pytest.mark.asyncio
    async def test_admin_passes(self):
        user = MagicMock()
        user.is_admin = True
        result = await require_admin(current_user=user)
        assert result == user

    @pytest.mark.asyncio
    async def test_non_admin_raises_403(self):
        user = MagicMock()
        user.is_admin = False
        with pytest.raises(HTTPException) as exc_info:
            await require_admin(current_user=user)
        assert exc_info.value.status_code == 403


class TestRequireSuperAdmin:
    @pytest.mark.asyncio
    async def test_super_admin_passes(self):
        user = MagicMock()
        user.is_super_admin = True
        result = await require_super_admin(current_user=user)
        assert result == user

    @pytest.mark.asyncio
    async def test_non_super_admin_raises_403(self):
        user = MagicMock()
        user.is_super_admin = False
        with pytest.raises(HTTPException) as exc_info:
            await require_super_admin(current_user=user)
        assert exc_info.value.status_code == 403


# ============================================================================
# CreditChecker
# ============================================================================


class TestCreditChecker:
    def test_init(self):
        checker = CreditChecker("fundamental_analysis")
        assert checker.action_id == "fundamental_analysis"
        assert checker.auto_deduct is True

    def test_init_no_auto_deduct(self):
        checker = CreditChecker("analysis", auto_deduct=False)
        assert checker.auto_deduct is False

    @pytest.mark.asyncio
    async def test_superadmin_bypass(self):
        checker = CreditChecker("any_action")
        user = MagicMock()
        user.is_super_admin = True
        db = MagicMock()

        result = await checker(current_user=user, db=db)
        assert result["can_perform"] is True
        assert result["is_unlimited"] is True

    @pytest.mark.asyncio
    @patch("src.services.billing_service.BillingService")
    async def test_insufficient_credits_raises_402(self, MockBilling):
        checker = CreditChecker("analysis")
        user = MagicMock()
        user.is_super_admin = False
        user.id = 1
        db = MagicMock()

        billing_instance = MockBilling.return_value
        billing_instance.check_credits_for_action.return_value = {
            "can_perform": False,
            "reason": "Not enough credits",
            "current_balance": 5,
            "cost": 10,
        }

        with pytest.raises(HTTPException) as exc_info:
            await checker(current_user=user, db=db)
        assert exc_info.value.status_code == 402

    def test_require_credits_factory(self):
        checker = require_credits("analysis", auto_deduct=False)
        assert isinstance(checker, CreditChecker)
        assert checker.action_id == "analysis"


# ============================================================================
# Trading mode dependencies
# ============================================================================


class TestRequirePaperMode:
    @pytest.mark.asyncio
    async def test_paper_mode_passes(self):
        user = MagicMock()
        user.trading_mode = "paper"
        result = await require_paper_mode(current_user=user)
        assert result == user

    @pytest.mark.asyncio
    async def test_live_mode_raises_400(self):
        user = MagicMock()
        user.trading_mode = "live"
        with pytest.raises(HTTPException) as exc_info:
            await require_paper_mode(current_user=user)
        assert exc_info.value.status_code == 400


class TestRequireLiveMode:
    @pytest.mark.asyncio
    async def test_non_live_raises_400(self):
        user = MagicMock()
        user.trading_mode = "paper"
        with pytest.raises(HTTPException) as exc_info:
            await require_live_mode(current_user=user)
        assert exc_info.value.status_code == 400

    @pytest.mark.asyncio
    async def test_live_no_confirmation_raises_400(self):
        user = MagicMock()
        user.trading_mode = "live"
        user.trading_mode_confirmed_at = None
        with pytest.raises(HTTPException) as exc_info:
            await require_live_mode(current_user=user)
        assert exc_info.value.status_code == 400

    @pytest.mark.asyncio
    async def test_live_stale_confirmation_raises_400(self):
        user = MagicMock()
        user.trading_mode = "live"
        user.trading_mode_confirmed_at = datetime.now(UTC) - timedelta(hours=25)
        with pytest.raises(HTTPException) as exc_info:
            await require_live_mode(current_user=user)
        assert exc_info.value.status_code == 400

    @pytest.mark.asyncio
    async def test_live_recent_confirmation_passes(self):
        user = MagicMock()
        user.trading_mode = "live"
        user.trading_mode_confirmed_at = datetime.now(UTC) - timedelta(hours=1)
        result = await require_live_mode(current_user=user)
        assert result == user


# ============================================================================
# JurisdictionChecker
# ============================================================================


class TestJurisdictionChecker:
    @pytest.mark.asyncio
    async def test_allowed_jurisdiction_passes(self):
        checker = JurisdictionChecker(["us", "uk"])
        user = MagicMock()
        user.jurisdiction = MagicMock()
        user.jurisdiction.value = "us"
        result = await checker(current_user=user)
        assert result == user

    @pytest.mark.asyncio
    async def test_disallowed_jurisdiction_raises_403(self):
        checker = JurisdictionChecker(["us"])
        user = MagicMock()
        user.jurisdiction = MagicMock()
        user.jurisdiction.value = "eu"
        with pytest.raises(HTTPException) as exc_info:
            await checker(current_user=user)
        assert exc_info.value.status_code == 403

    @pytest.mark.asyncio
    async def test_no_jurisdiction_defaults_to_other(self):
        checker = JurisdictionChecker(["other"])
        user = MagicMock()
        user.jurisdiction = None
        result = await checker(current_user=user)
        assert result == user

    def test_require_jurisdiction_factory(self):
        checker = require_jurisdiction(["us", "uk"])
        assert isinstance(checker, JurisdictionChecker)
        assert checker.allowed == ["us", "uk"]


# ============================================================================
# RateLimiter
# ============================================================================


class TestRateLimiter:
    def setup_method(self):
        _rate_limit_store.clear()

    @pytest.mark.asyncio
    async def test_allows_first_request(self):
        limiter = RateLimiter(requests_per_minute=10)
        user = MagicMock()
        user.id = 1
        result = await limiter(current_user=user)
        assert result is True

    @pytest.mark.asyncio
    async def test_exceeds_limit_raises_429(self):
        limiter = RateLimiter(requests_per_minute=2)
        user = MagicMock()
        user.id = 99

        # First two succeed
        await limiter(current_user=user)
        await limiter(current_user=user)

        # Third should fail
        with pytest.raises(HTTPException) as exc_info:
            await limiter(current_user=user)
        assert exc_info.value.status_code == 429

    def test_rate_limit_factory(self):
        limiter = rate_limit(30)
        assert isinstance(limiter, RateLimiter)
        assert limiter.limit == 30


# ============================================================================
# WebSocket auth
# ============================================================================


class TestGetCurrentUserWS:
    @pytest.mark.asyncio
    async def test_no_token_returns_none(self):
        from src.api.dependencies import get_current_user_ws

        result = await get_current_user_ws("")
        assert result is None

    @pytest.mark.asyncio
    @patch("src.api.dependencies.verify_token", return_value=None)
    async def test_invalid_token_returns_none(self, mock_verify):
        from src.api.dependencies import get_current_user_ws

        result = await get_current_user_ws("bad_token")
        assert result is None

    @pytest.mark.asyncio
    @patch("src.api.dependencies.make_transient", create=True)
    @patch("src.api.dependencies.SessionLocal")
    @patch("src.api.dependencies.verify_token")
    async def test_valid_token_returns_user(self, mock_verify, MockSession, mock_transient):
        from src.api.dependencies import get_current_user_ws

        payload = MagicMock()
        payload.sub = "42"
        mock_verify.return_value = payload

        user = MagicMock()
        user.is_active = True
        db = MockSession.return_value
        db.query.return_value.get.return_value = user

        result = await get_current_user_ws("valid_token")
        assert result == user
        db.close.assert_called_once()
