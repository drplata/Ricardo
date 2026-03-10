"""
Authorization Middleware

Provides ownership validation and IDOR protection for resource access.
Ensures users can only access their own resources unless they have admin privileges.

This module addresses OWASP A01:2021 - Broken Access Control.
"""

import functools
import logging
from collections.abc import Callable
from typing import Any

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


class AuthorizationError(Exception):
    """Raised when authorization check fails."""

    def __init__(
        self, message: str = "Access denied", resource_type: str = None, resource_id: Any = None
    ):
        self.message = message
        self.resource_type = resource_type
        self.resource_id = resource_id
        super().__init__(self.message)


def verify_resource_ownership(
    db: Session,
    user_id: int,
    user_role: str,
    resource_type: str,
    resource_id: Any,
    owner_field: str = "user_id",
) -> bool:
    """
    Verify that a user owns a resource or has admin privileges.

    Args:
        db: Database session
        user_id: ID of the requesting user
        user_role: Role of the requesting user
        resource_type: Type of resource (e.g., 'portfolio', 'subscription')
        resource_id: ID of the resource
        owner_field: Name of the owner field on the model

    Returns:
        True if authorized, raises AuthorizationError otherwise
    """
    # Admins can access any resource
    if user_role in ("admin", "super_admin"):
        logger.debug(f"Admin access granted for {resource_type}/{resource_id}")
        return True

    # Get the model class
    model_map = _get_model_map()
    model = model_map.get(resource_type)

    if not model:
        logger.error(f"Unknown resource type: {resource_type}")
        raise AuthorizationError(f"Unknown resource type: {resource_type}")

    # Query the resource
    resource = (
        db.query(model).filter(model.id == resource_id).first() if hasattr(model, "id") else None
    )

    # Handle models with different primary key names
    if resource is None:
        pk_map = {
            "subscription": "subscription_id",
            "tier": "tier_id",
            "payment": "payment_id",
        }
        pk_field = pk_map.get(resource_type, "id")
        if hasattr(model, pk_field):
            resource = db.query(model).filter(getattr(model, pk_field) == resource_id).first()

    if resource is None:
        logger.warning(f"Resource not found: {resource_type}/{resource_id}")
        raise AuthorizationError("Resource not found", resource_type, resource_id)

    # Check ownership
    resource_owner_id = getattr(resource, owner_field, None)
    if resource_owner_id is None:
        logger.error(f"Resource {resource_type} has no owner field '{owner_field}'")
        raise AuthorizationError("Resource ownership cannot be determined")

    if resource_owner_id != user_id:
        logger.warning(
            f"IDOR attempt: User {user_id} tried to access {resource_type}/{resource_id} "
            f"owned by user {resource_owner_id}"
        )
        raise AuthorizationError(
            "You do not have permission to access this resource", resource_type, resource_id
        )

    return True


def verify_user_access(
    db: Session, requesting_user_id: int, requesting_user_role: str, target_user_id: int
) -> bool:
    """
    Verify that a user can access another user's data.

    Users can only access their own data unless they are admins.

    Args:
        db: Database session
        requesting_user_id: ID of the user making the request
        requesting_user_role: Role of the requesting user
        target_user_id: ID of the user whose data is being accessed

    Returns:
        True if authorized, raises AuthorizationError otherwise
    """
    # Admins can access any user's data
    if requesting_user_role in ("admin", "super_admin"):
        logger.debug(f"Admin access granted for user {target_user_id}")
        return True

    # Users can only access their own data
    if requesting_user_id != target_user_id:
        logger.warning(
            f"IDOR attempt: User {requesting_user_id} tried to access data for user {target_user_id}"
        )
        raise AuthorizationError("You do not have permission to access this user's data")

    return True


def _get_model_map():
    """Get mapping of resource types to model classes."""
    # Lazy import to avoid circular dependencies
    from src.database.billing_models import (
        ComputeCredit,
        CreditPurchase,
        Payment,
        Subscription,
        SubscriptionTier,
    )
    from src.database.models import (
        AnalysisResult,
        Investment,
        User,
        UserPortfolio,
        Watchlist,
        WatchlistStock,
    )

    return {
        "user": User,
        "portfolio": UserPortfolio,
        "investment": Investment,
        "watchlist": Watchlist,
        "watchlist_stock": WatchlistStock,
        "analysis": AnalysisResult,
        "subscription": Subscription,
        "tier": SubscriptionTier,
        "payment": Payment,
        "credit": ComputeCredit,
        "credit_purchase": CreditPurchase,
    }


def require_ownership(
    resource_type: str, id_param: str = "resource_id", owner_field: str = "user_id"
):
    """
    Decorator to require resource ownership for a function.

    The decorated function must have 'db', 'user_id', 'user_role', and the id_param
    in its keyword arguments.

    Usage:
        @require_ownership('portfolio', 'portfolio_id')
        def delete_portfolio(db, user_id, user_role, portfolio_id):
            ...
    """

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            db = kwargs.get("db")
            user_id = kwargs.get("user_id")
            user_role = kwargs.get("user_role", "user")
            resource_id = kwargs.get(id_param)

            if not all([db, user_id is not None, resource_id is not None]):
                raise ValueError(f"Missing required parameters: db, user_id, {id_param}")

            verify_resource_ownership(
                db=db,
                user_id=user_id,
                user_role=user_role,
                resource_type=resource_type,
                resource_id=resource_id,
                owner_field=owner_field,
            )

            return func(*args, **kwargs)

        return wrapper

    return decorator


def require_self_or_admin(target_id_param: str = "target_user_id"):
    """
    Decorator to require that user is accessing their own data or is an admin.

    Usage:
        @require_self_or_admin('user_id')
        def get_user_profile(db, requesting_user_id, user_role, user_id):
            ...
    """

    def decorator(func: Callable) -> Callable:
        @functools.wraps(func)
        def wrapper(*args, **kwargs):
            db = kwargs.get("db")
            requesting_user_id = kwargs.get("requesting_user_id") or kwargs.get("current_user_id")
            user_role = kwargs.get("user_role", "user")
            target_user_id = kwargs.get(target_id_param)

            if not all([db, requesting_user_id is not None, target_user_id is not None]):
                raise ValueError(
                    f"Missing required parameters: db, requesting_user_id, {target_id_param}"
                )

            verify_user_access(
                db=db,
                requesting_user_id=requesting_user_id,
                requesting_user_role=user_role,
                target_user_id=target_user_id,
            )

            return func(*args, **kwargs)

        return wrapper

    return decorator
