"""
Billing Tasks (CB-4 — Monthly Credit Top-Up)

Provides the Celery task that allocates monthly credits to subscribers
on the 1st of each month at 00:01 UTC.

Tier allocation:
    starter      → 500 credits
    professional → 2000 credits
    free         → 0 (no allocation)
    professional → unlimited (no allocation needed — UNLIMITED_TIERS)
    super_admin  → unlimited (no allocation needed)
"""

import logging
from datetime import UTC, datetime
from typing import Any

from src.core.celery_app import celery_task

logger = logging.getLogger(__name__)

# Monthly credit grants by tier name (case-insensitive match on tier.name)
MONTHLY_TIER_CREDITS: dict[str, float] = {
    "starter": 500.0,
    "professional": 2000.0,
}


@celery_task(
    name="src.tasks.billing_tasks.monthly_credit_top_up",
    bind=True,
    max_retries=3,
)
def monthly_credit_top_up(self: Any) -> dict[str, Any]:
    """
    Allocate monthly credits to all active subscribers.

    Scheduled: 1st of each month at 00:01 UTC (configured in celery_app.py).

    Returns a summary dict with:
        users_topped_up   — number of accounts credited
        total_credits_added — sum of all credits granted
        errors            — list of error strings for failed users
    """
    task_id = getattr(self.request, "id", "sync")
    logger.info("monthly_credit_top_up starting [task_id=%s]", task_id)

    users_topped_up = 0
    total_credits_added = 0.0
    errors: list[str] = []

    try:
        from src.database.billing_models import (
            ComputeCredit,
            CreditTransaction,
            Subscription,
            SubscriptionTier,
        )
        from src.database.connection import SessionLocal
        from src.database.models import User

        db = SessionLocal()
        try:
            users_topped_up_ref = [users_topped_up]
            total_credits_ref = [total_credits_added]
            _process_top_up(
                db=db,
                User=User,
                Subscription=Subscription,
                SubscriptionTier=SubscriptionTier,
                ComputeCredit=ComputeCredit,
                CreditTransaction=CreditTransaction,
                users_topped_up_ref=users_topped_up_ref,
                total_credits_ref=total_credits_ref,
                errors=errors,
            )
            users_topped_up = users_topped_up_ref[0]
            total_credits_added = total_credits_ref[0]
        finally:
            db.close()

    except Exception as exc:
        logger.exception("monthly_credit_top_up: fatal error — %s", exc)
        errors.append(f"fatal: {exc!s}")
        raise self.retry(exc=exc)

    logger.info(
        "monthly_credit_top_up complete: %d users, %.0f credits, %d errors",
        users_topped_up,
        total_credits_added,
        len(errors),
    )
    return {
        "users_topped_up": users_topped_up,
        "total_credits_added": total_credits_added,
        "errors": errors,
        "completed_at": datetime.now(UTC).isoformat(),
    }


def _process_top_up(
    db: Any,
    User: Any,
    Subscription: Any,
    SubscriptionTier: Any,
    ComputeCredit: Any,
    CreditTransaction: Any,
    users_topped_up_ref: list[int],
    total_credits_ref: list[float],
    errors: list[str],
) -> None:
    """
    Inner processing loop — separated for testability.

    Iterates all active subscriptions whose tier has a monthly credit grant,
    adds the grant amount to the user's ComputeCredit balance, and writes a
    CreditTransaction audit row.
    """
    from sqlalchemy.orm import joinedload

    active_subs = (
        db.query(Subscription)
        .options(joinedload(Subscription.tier), joinedload(Subscription.user))
        .filter(Subscription.status.in_(["active", "trialing"]))
        .all()
    )

    for sub in active_subs:
        if not sub.tier or not sub.user:
            continue

        tier_name: str = sub.tier.name.lower()
        grant: float = MONTHLY_TIER_CREDITS.get(tier_name, 0.0)
        if grant <= 0:
            continue

        user: Any = sub.user
        try:
            _grant_credits_to_user(
                db=db,
                user=user,
                grant=grant,
                tier_name=tier_name,
                ComputeCredit=ComputeCredit,
                CreditTransaction=CreditTransaction,
            )
            users_topped_up_ref[0] += 1
            total_credits_ref[0] += grant
        except Exception as exc:
            logger.error(
                "monthly_credit_top_up: failed for user %d — %s",
                user.id,
                exc,
            )
            errors.append(f"user {user.id}: {exc!s}")
            db.rollback()


def _grant_credits_to_user(
    db: Any,
    user: Any,
    grant: float,
    tier_name: str,
    ComputeCredit: Any,
    CreditTransaction: Any,
) -> None:
    """
    Add monthly credit grant to a single user and create the audit record.

    Uses SELECT FOR UPDATE to prevent concurrent modification.
    """
    credits = (
        db.query(ComputeCredit).filter(ComputeCredit.user_id == user.id).with_for_update().first()
    )

    if credits is None:
        credits = ComputeCredit(
            user_id=user.id,
            balance=0.0,
            lifetime_purchased=0.0,
            lifetime_consumed=0.0,
            lifetime_bonus=0.0,
        )
        db.add(credits)
        db.flush()

    balance_before = float(credits.balance) if credits.balance is not None else 0.0
    credits.balance = balance_before + grant
    credits.lifetime_bonus = float(credits.lifetime_bonus or 0.0) + grant

    transaction = CreditTransaction(
        credit_id=credits.credit_id,
        user_id=user.id,
        transaction_type="bonus",
        amount=grant,
        balance_before=balance_before,
        balance_after=credits.balance,
        description=f"Monthly {tier_name} tier credit allocation",
        metadata={
            "source": "monthly_credit_top_up",
            "tier": tier_name,
            "allocated_at": datetime.now(UTC).isoformat(),
        },
    )
    db.add(transaction)
    db.commit()

    logger.info(
        "Granted %.0f credits to user %d (tier: %s, new balance: %.0f)",
        grant,
        user.id,
        tier_name,
        float(credits.balance),
    )
