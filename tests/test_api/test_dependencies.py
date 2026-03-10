"""Tests for src/api/dependencies – get_db, get_current_user, require_credits, etc."""

from __future__ import annotations

import pytest

from src.api.dependencies import (
    get_db,
)

# Try optional imports
try:
    from src.api.dependencies import require_admin, require_super_admin

    HAS_ADMIN = True
except ImportError:
    HAS_ADMIN = False

try:
    from src.api.dependencies import CreditChecker, require_credits

    HAS_CREDITS = True
except ImportError:
    HAS_CREDITS = False

try:
    from src.api.dependencies import require_live_mode, require_paper_mode

    HAS_MODES = True
except ImportError:
    HAS_MODES = False

try:
    from src.api.dependencies import require_jurisdiction

    HAS_JURISDICTION = True
except ImportError:
    HAS_JURISDICTION = False

try:
    from src.api.dependencies import get_optional_user

    HAS_OPTIONAL = True
except ImportError:
    HAS_OPTIONAL = False

try:
    from src.api.dependencies import RateLimiter, rate_limit

    HAS_RATE_LIMIT = True
except ImportError:
    HAS_RATE_LIMIT = False


class TestGetDb:
    def test_is_generator(self):
        """get_db should be a generator/contextmanager yielding a session."""
        gen = get_db()
        assert hasattr(gen, "__next__") or hasattr(gen, "__aiter__")


class TestRequireCredits:
    @pytest.mark.skipif(not HAS_CREDITS, reason="No CreditChecker / require_credits")
    def test_credit_checker_creation(self):
        """CreditChecker can be instantiated with an action_id."""
        cc = CreditChecker("fundamental_analysis")
        assert cc is not None
        assert cc.action_id == "fundamental_analysis"

    @pytest.mark.skipif(not HAS_CREDITS, reason="No CreditChecker / require_credits")
    def test_require_credits_factory(self):
        """require_credits() returns a CreditChecker instance."""
        checker = require_credits("view_market_data")
        assert isinstance(checker, CreditChecker)
        assert checker.action_id == "view_market_data"

    @pytest.mark.skipif(not HAS_CREDITS, reason="No CreditChecker / require_credits")
    def test_auto_deduct_default_true(self):
        """Default auto_deduct should be True."""
        cc = CreditChecker("test_action")
        assert cc.auto_deduct is True

    @pytest.mark.skipif(not HAS_CREDITS, reason="No CreditChecker / require_credits")
    def test_auto_deduct_false(self):
        """auto_deduct=False should be preserved."""
        cc = require_credits("test_action", auto_deduct=False)
        assert cc.auto_deduct is False

    @pytest.mark.skipif(not HAS_CREDITS, reason="No CreditChecker / require_credits")
    def test_credit_checker_is_callable(self):
        """CreditChecker instances should be callable (FastAPI Depends)."""
        cc = CreditChecker("test")
        assert callable(cc)


class TestAdminDependencies:
    @pytest.mark.skipif(not HAS_ADMIN, reason="No admin deps")
    def test_require_admin_exists(self):
        assert callable(require_admin)

    @pytest.mark.skipif(not HAS_ADMIN, reason="No admin deps")
    def test_require_super_admin_exists(self):
        assert callable(require_super_admin)


class TestModeDependencies:
    @pytest.mark.skipif(not HAS_MODES, reason="No mode deps")
    def test_require_paper_mode_exists(self):
        assert callable(require_paper_mode)

    @pytest.mark.skipif(not HAS_MODES, reason="No mode deps")
    def test_require_live_mode_exists(self):
        assert callable(require_live_mode)


class TestJurisdiction:
    @pytest.mark.skipif(not HAS_JURISDICTION, reason="No jurisdiction dep")
    def test_require_jurisdiction_callable(self):
        dep = require_jurisdiction(["us", "uk"])
        assert callable(dep)


class TestOptionalUser:
    @pytest.mark.skipif(not HAS_OPTIONAL, reason="No get_optional_user")
    def test_exists(self):
        assert callable(get_optional_user)


class TestRateLimiter:
    @pytest.mark.skipif(not HAS_RATE_LIMIT, reason="No RateLimiter / rate_limit")
    def test_rate_limiter_exists(self):
        """RateLimiter class should be callable."""
        assert callable(RateLimiter)

    @pytest.mark.skipif(not HAS_RATE_LIMIT, reason="No RateLimiter / rate_limit")
    def test_rate_limit_factory(self):
        """rate_limit() returns a RateLimiter instance."""
        limiter = rate_limit(120)
        assert isinstance(limiter, RateLimiter)
        assert limiter.limit == 120

    @pytest.mark.skipif(not HAS_RATE_LIMIT, reason="No RateLimiter / rate_limit")
    def test_rate_limiter_default(self):
        """Default limit should be 60 requests per minute."""
        limiter = RateLimiter()
        assert limiter.limit == 60

    @pytest.mark.skipif(not HAS_RATE_LIMIT, reason="No RateLimiter / rate_limit")
    def test_rate_limiter_callable(self):
        """RateLimiter instances should be callable (FastAPI Depends)."""
        limiter = RateLimiter(30)
        assert callable(limiter)
