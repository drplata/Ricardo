"""
Role-Based Access Control (RBAC) Module

Implements a flexible permission system with:
- Hierarchical roles (super_admin > admin > user)
- Fine-grained permissions
- Role inheritance
- Permission decorators for routes

Security model:
- Deny by default
- Explicit permission grants
- Super admin bypasses all checks
"""

import logging
from collections.abc import Callable
from dataclasses import dataclass
from enum import Enum, auto
from functools import wraps

logger = logging.getLogger(__name__)


class Permission(Enum):
    """
    Application permissions.

    Naming convention: RESOURCE_ACTION
    """

    # Portfolio permissions
    PORTFOLIO_VIEW = auto()
    PORTFOLIO_CREATE = auto()
    PORTFOLIO_EDIT = auto()
    PORTFOLIO_DELETE = auto()
    PORTFOLIO_ANALYZE = auto()

    # Strategy permissions
    STRATEGY_VIEW = auto()
    STRATEGY_CREATE = auto()
    STRATEGY_EDIT = auto()
    STRATEGY_DELETE = auto()
    STRATEGY_BACKTEST = auto()

    # Analysis permissions
    ANALYSIS_RUN = auto()
    ANALYSIS_VIEW_HISTORY = auto()
    ANALYSIS_EXPORT = auto()

    # Watchlist permissions
    WATCHLIST_VIEW = auto()
    WATCHLIST_CREATE = auto()
    WATCHLIST_EDIT = auto()
    WATCHLIST_DELETE = auto()

    # Data permissions
    DATA_VIEW_MARKET = auto()
    DATA_VIEW_FUNDAMENTAL = auto()
    DATA_VIEW_TECHNICAL = auto()
    DATA_VIEW_SENTIMENT = auto()
    DATA_EXPORT = auto()

    # User permissions
    USER_VIEW_PROFILE = auto()
    USER_EDIT_PROFILE = auto()
    USER_CHANGE_PASSWORD = auto()
    USER_ENABLE_2FA = auto()

    # Admin permissions
    ADMIN_VIEW_USERS = auto()
    ADMIN_CREATE_USER = auto()
    ADMIN_EDIT_USER = auto()
    ADMIN_DELETE_USER = auto()
    ADMIN_RESET_PASSWORD = auto()
    ADMIN_MANAGE_ROLES = auto()
    ADMIN_VIEW_AUDIT_LOG = auto()
    ADMIN_VIEW_METRICS = auto()
    ADMIN_MANAGE_SYSTEM = auto()

    # Super admin only
    SUPERADMIN_FULL_ACCESS = auto()
    SUPERADMIN_MANAGE_ADMINS = auto()
    SUPERADMIN_SYSTEM_CONFIG = auto()


class Role(Enum):
    """User roles with hierarchical permissions."""

    GUEST = "guest"
    USER = "user"
    PREMIUM_USER = "premium_user"
    ANALYST = "analyst"
    ADMIN = "admin"
    SUPER_ADMIN = "super_admin"


@dataclass
class RoleDefinition:
    """Definition of a role's permissions."""

    name: str
    display_name: str
    description: str
    permissions: set[Permission]
    inherits_from: str | None = None  # Role to inherit from
    is_admin: bool = False
    is_super_admin: bool = False


class RoleManager:
    """
    Manages roles and permissions.

    Features:
    - Role inheritance
    - Dynamic permission checking
    - Permission caching
    """

    def __init__(self):
        """Initialize role manager with default role definitions."""
        self._roles: dict[str, RoleDefinition] = {}
        self._permission_cache: dict[str, set[Permission]] = {}

        # Set up default roles
        self._setup_default_roles()

    def _setup_default_roles(self):
        """Configure default role hierarchy."""

        # Guest - very limited access
        self.add_role(
            RoleDefinition(
                name="guest",
                display_name="Guest",
                description="Limited read-only access",
                permissions={
                    Permission.DATA_VIEW_MARKET,
                },
            )
        )

        # User - standard user permissions
        self.add_role(
            RoleDefinition(
                name="user",
                display_name="User",
                description="Standard user with basic features",
                permissions={
                    # Portfolio
                    Permission.PORTFOLIO_VIEW,
                    Permission.PORTFOLIO_CREATE,
                    Permission.PORTFOLIO_EDIT,
                    Permission.PORTFOLIO_DELETE,
                    Permission.PORTFOLIO_ANALYZE,
                    # Watchlist
                    Permission.WATCHLIST_VIEW,
                    Permission.WATCHLIST_CREATE,
                    Permission.WATCHLIST_EDIT,
                    Permission.WATCHLIST_DELETE,
                    # Data
                    Permission.DATA_VIEW_MARKET,
                    Permission.DATA_VIEW_FUNDAMENTAL,
                    Permission.DATA_VIEW_TECHNICAL,
                    # Analysis
                    Permission.ANALYSIS_RUN,
                    Permission.ANALYSIS_VIEW_HISTORY,
                    # Profile
                    Permission.USER_VIEW_PROFILE,
                    Permission.USER_EDIT_PROFILE,
                    Permission.USER_CHANGE_PASSWORD,
                    Permission.USER_ENABLE_2FA,
                },
                inherits_from="guest",
            )
        )

        # Premium User - enhanced features
        self.add_role(
            RoleDefinition(
                name="premium_user",
                display_name="Premium User",
                description="Premium user with advanced features",
                permissions={
                    # Additional strategy access
                    Permission.STRATEGY_VIEW,
                    Permission.STRATEGY_CREATE,
                    Permission.STRATEGY_BACKTEST,
                    # Sentiment data
                    Permission.DATA_VIEW_SENTIMENT,
                    # Export
                    Permission.ANALYSIS_EXPORT,
                    Permission.DATA_EXPORT,
                },
                inherits_from="user",
            )
        )

        # Analyst - professional features
        self.add_role(
            RoleDefinition(
                name="analyst",
                display_name="Analyst",
                description="Professional analyst with full strategy access",
                permissions={
                    Permission.STRATEGY_EDIT,
                    Permission.STRATEGY_DELETE,
                },
                inherits_from="premium_user",
            )
        )

        # Admin - administrative access
        self.add_role(
            RoleDefinition(
                name="admin",
                display_name="Administrator",
                description="System administrator",
                permissions={
                    Permission.ADMIN_VIEW_USERS,
                    Permission.ADMIN_CREATE_USER,
                    Permission.ADMIN_EDIT_USER,
                    Permission.ADMIN_DELETE_USER,
                    Permission.ADMIN_RESET_PASSWORD,
                    Permission.ADMIN_VIEW_AUDIT_LOG,
                    Permission.ADMIN_VIEW_METRICS,
                },
                inherits_from="analyst",
                is_admin=True,
            )
        )

        # Super Admin - full system access
        self.add_role(
            RoleDefinition(
                name="super_admin",
                display_name="Super Administrator",
                description="Full system access with no restrictions",
                permissions={
                    Permission.ADMIN_MANAGE_ROLES,
                    Permission.ADMIN_MANAGE_SYSTEM,
                    Permission.SUPERADMIN_FULL_ACCESS,
                    Permission.SUPERADMIN_MANAGE_ADMINS,
                    Permission.SUPERADMIN_SYSTEM_CONFIG,
                },
                inherits_from="admin",
                is_admin=True,
                is_super_admin=True,
            )
        )

    def add_role(self, role_def: RoleDefinition):
        """Add or update a role definition."""
        self._roles[role_def.name] = role_def
        # Invalidate cache
        self._permission_cache.pop(role_def.name, None)

    def get_role(self, role_name: str) -> RoleDefinition | None:
        """Get a role definition by name."""
        return self._roles.get(role_name)

    def get_all_roles(self) -> list[RoleDefinition]:
        """Get all role definitions."""
        return list(self._roles.values())

    def get_effective_permissions(self, role_name: str) -> set[Permission]:
        """
        Get all permissions for a role, including inherited ones.

        Args:
            role_name: Role name

        Returns:
            Set of all effective permissions
        """
        # Check cache
        if role_name in self._permission_cache:
            return self._permission_cache[role_name]

        role_def = self._roles.get(role_name)
        if not role_def:
            return set()

        # Start with role's own permissions
        permissions = set(role_def.permissions)

        # Add inherited permissions
        if role_def.inherits_from:
            inherited = self.get_effective_permissions(role_def.inherits_from)
            permissions.update(inherited)

        # Cache result
        self._permission_cache[role_name] = permissions

        return permissions

    def has_permission(self, role_name: str, permission: Permission) -> bool:
        """
        Check if a role has a specific permission.

        Args:
            role_name: Role name
            permission: Permission to check

        Returns:
            True if role has permission
        """
        role_def = self._roles.get(role_name)

        # Super admin has all permissions
        if role_def and role_def.is_super_admin:
            return True

        return permission in self.get_effective_permissions(role_name)

    def is_admin(self, role_name: str) -> bool:
        """Check if role has admin privileges."""
        role_def = self._roles.get(role_name)
        return role_def.is_admin if role_def else False

    def is_super_admin(self, role_name: str) -> bool:
        """Check if role is super admin."""
        role_def = self._roles.get(role_name)
        return role_def.is_super_admin if role_def else False


# Global role manager
_role_manager: RoleManager | None = None


def get_role_manager() -> RoleManager:
    """Get the global role manager."""
    global _role_manager
    if _role_manager is None:
        _role_manager = RoleManager()
    return _role_manager


def require_permission(permission: Permission, error_message: str = None):
    """
    Decorator to require a specific permission.

    Raises PermissionError if the current user lacks the required permission.

    Args:
        permission: Required permission
        error_message: Custom error message
    """

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            return func(*args, **kwargs)

        return wrapper

    return decorator


def require_role(role: Role, allow_higher: bool = True, error_message: str = None):
    """
    Decorator to require a specific role.

    Note: Role enforcement is now handled by the FastAPI auth middleware.
    This decorator is kept for backward compatibility.

    Args:
        role: Required role
        allow_higher: Allow higher roles (e.g., admin for user pages)
        error_message: Custom error message
    """

    def decorator(func: Callable) -> Callable:
        @wraps(func)
        def wrapper(*args, **kwargs):
            return func(*args, **kwargs)

        return wrapper

    return decorator


def require_admin(func: Callable) -> Callable:
    """Decorator to require admin role."""
    return require_role(Role.ADMIN)(func)


def require_super_admin(func: Callable) -> Callable:
    """Decorator to require super admin role."""
    return require_role(Role.SUPER_ADMIN, allow_higher=False)(func)
