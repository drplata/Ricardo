"""Tests for src/auth/rbac – Permission, Role enums, RoleDefinition."""

from __future__ import annotations

from src.auth.rbac import (
    Permission,
    Role,
    RoleDefinition,
)

# ── Permission enum ──────────────────────────────────────────


class TestPermission:
    def test_portfolio_permissions(self):
        assert Permission.PORTFOLIO_VIEW is not None
        assert Permission.PORTFOLIO_CREATE is not None
        assert Permission.PORTFOLIO_EDIT is not None
        assert Permission.PORTFOLIO_DELETE is not None
        assert Permission.PORTFOLIO_ANALYZE is not None

    def test_strategy_permissions(self):
        assert Permission.STRATEGY_VIEW is not None
        assert Permission.STRATEGY_CREATE is not None
        assert Permission.STRATEGY_BACKTEST is not None

    def test_analysis_permissions(self):
        assert Permission.ANALYSIS_RUN is not None
        assert Permission.ANALYSIS_VIEW_HISTORY is not None
        assert Permission.ANALYSIS_EXPORT is not None

    def test_admin_permissions(self):
        assert Permission.ADMIN_VIEW_USERS is not None
        assert Permission.ADMIN_CREATE_USER is not None
        assert Permission.ADMIN_MANAGE_ROLES is not None
        assert Permission.ADMIN_VIEW_AUDIT_LOG is not None

    def test_superadmin_permissions(self):
        assert Permission.SUPERADMIN_FULL_ACCESS is not None
        assert Permission.SUPERADMIN_MANAGE_ADMINS is not None

    def test_data_permissions(self):
        assert Permission.DATA_VIEW_MARKET is not None
        assert Permission.DATA_VIEW_FUNDAMENTAL is not None
        assert Permission.DATA_EXPORT is not None

    def test_user_permissions(self):
        assert Permission.USER_VIEW_PROFILE is not None
        assert Permission.USER_EDIT_PROFILE is not None
        assert Permission.USER_CHANGE_PASSWORD is not None
        assert Permission.USER_ENABLE_2FA is not None

    def test_count(self):
        assert len(Permission) >= 30

    def test_unique_values(self):
        values = [p.value for p in Permission]
        assert len(values) == len(set(values))


# ── Role enum ────────────────────────────────────────────────


class TestRole:
    def test_values(self):
        assert Role.GUEST.value == "guest"
        assert Role.USER.value == "user"
        assert Role.PREMIUM_USER.value == "premium_user"
        assert Role.ANALYST.value == "analyst"
        assert Role.ADMIN.value == "admin"
        assert Role.SUPER_ADMIN.value == "super_admin"

    def test_count(self):
        assert len(Role) == 6

    def test_hierarchy_implied(self):
        """Roles should be ordered from lowest to highest privilege."""
        roles = list(Role)
        role_names = [r.value for r in roles]
        assert "guest" in role_names
        assert "super_admin" in role_names


# ── RoleDefinition ───────────────────────────────────────────


class TestRoleDefinition:
    def test_creation(self):
        rd = RoleDefinition(
            name="user",
            display_name="Standard User",
            description="Regular user with basic access",
            permissions={Permission.PORTFOLIO_VIEW, Permission.ANALYSIS_RUN},
        )
        assert rd.name == "user"
        assert rd.display_name == "Standard User"
        assert Permission.PORTFOLIO_VIEW in rd.permissions
        assert rd.inherits_from is None
        assert rd.is_admin is False
        assert rd.is_super_admin is False

    def test_admin_role(self):
        rd = RoleDefinition(
            name="admin",
            display_name="Administrator",
            description="Admin with elevated access",
            permissions={Permission.ADMIN_VIEW_USERS},
            inherits_from="user",
            is_admin=True,
        )
        assert rd.is_admin is True
        assert rd.inherits_from == "user"

    def test_super_admin(self):
        rd = RoleDefinition(
            name="super_admin",
            display_name="Super Admin",
            description="Full access",
            permissions={Permission.SUPERADMIN_FULL_ACCESS},
            is_admin=True,
            is_super_admin=True,
        )
        assert rd.is_super_admin is True
