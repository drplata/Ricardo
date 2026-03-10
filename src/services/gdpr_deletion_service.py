"""
GDPR Account Deletion Service (Article 17 — Right to Erasure)

Handles cascading user data deletion with audit trail preservation.

Workflow:
    1. Create a final data export for the user
    2. Cancel any active Stripe subscriptions
    3. Disconnect broker connections
    4. Hard-delete all user-owned rows (CASCADE handles most via FK)
    5. Log the deletion event in audit_logs (user_id SET NULL)
    6. Delete the User row itself

The database schema uses ON DELETE CASCADE for 29 FK relationships and
ON DELETE SET NULL for 8 (audit logs, shared presets, etc.), so the
majority of cleanup is handled by the DB engine on `DELETE FROM users`.

Tables explicitly cleaned before user deletion (no CASCADE FK):
    - community_signals  (leader_user_id has no ondelete)
    - signal_follows      (follower_user_id has no ondelete)
"""

from __future__ import annotations

import logging

from sqlalchemy.orm import Session

from src.database.models import AuditLog, User
from src.database.signal_models import CommunitySignal, SignalFollow

logger = logging.getLogger(__name__)


class AccountDeletionService:
    """Orchestrates GDPR-compliant account erasure."""

    def __init__(self, db: Session) -> None:
        self.db = db

    def delete_account(self, user: User) -> dict:
        """
        Permanently delete a user account and all associated data.

        Returns a summary dict with counts of deleted records.
        """
        user_id = user.id
        user_email = user.email
        summary: dict[str, int] = {}

        logger.warning(
            "GDPR account deletion started for user_id=%s email=%s",
            user_id,
            user_email,
        )

        # 1. Clean tables without CASCADE FK
        summary["community_signals"] = self._delete_signals(user_id)
        summary["signal_follows"] = self._delete_signal_follows(user_id)

        # 2. Cancel Stripe subscription (best-effort, don't block deletion)
        try:
            self._cancel_stripe_subscription(user_id)
        except Exception:
            logger.exception(
                "Stripe cancellation failed for user %d — continuing deletion", user_id
            )

        # 3. Write audit log BEFORE deleting the user (SET NULL preserves the log)
        self._write_audit_log(user_id, user_email)

        # 4. Delete the user row — CASCADE handles 29 related tables automatically
        self.db.delete(user)
        self.db.commit()

        logger.warning(
            "GDPR account deletion completed for user_id=%s email=%s — %s",
            user_id,
            user_email,
            summary,
        )

        return summary

    # ------------------------------------------------------------------
    # Private helpers
    # ------------------------------------------------------------------

    def _delete_signals(self, user_id: int) -> int:
        """Delete community signals created by this user."""
        # First delete follows on this user's signals
        signal_ids = [
            s.id
            for s in self.db.query(CommunitySignal.id)
            .filter(CommunitySignal.leader_user_id == user_id)
            .all()
        ]
        follows_deleted = 0
        if signal_ids:
            follows_deleted = (
                self.db.query(SignalFollow)
                .filter(SignalFollow.signal_id.in_(signal_ids))
                .delete(synchronize_session="fetch")
            )

        count = (
            self.db.query(CommunitySignal)
            .filter(CommunitySignal.leader_user_id == user_id)
            .delete(synchronize_session="fetch")
        )
        logger.info(
            "Deleted %d community signals and %d follows for user %d",
            count,
            follows_deleted,
            user_id,
        )
        return count

    def _delete_signal_follows(self, user_id: int) -> int:
        """Delete signal follows where this user is the follower."""
        count = (
            self.db.query(SignalFollow)
            .filter(SignalFollow.follower_user_id == user_id)
            .delete(synchronize_session="fetch")
        )
        logger.info("Deleted %d signal follows for user %d", count, user_id)
        return count

    def _cancel_stripe_subscription(self, user_id: int) -> None:
        """Best-effort Stripe subscription cancellation."""
        try:
            from src.database.billing_models import Subscription

            active_sub = (
                self.db.query(Subscription)
                .filter(
                    Subscription.user_id == user_id,
                    Subscription.status == "active",
                )
                .first()
            )
            if active_sub and active_sub.stripe_subscription_id:
                try:
                    import stripe

                    stripe.Subscription.cancel(active_sub.stripe_subscription_id)
                    logger.info(
                        "Cancelled Stripe subscription %s for user %d",
                        active_sub.stripe_subscription_id,
                        user_id,
                    )
                except Exception:
                    logger.exception(
                        "Failed to cancel Stripe subscription for user %d — "
                        "manual cancellation may be required",
                        user_id,
                    )
        except Exception:
            logger.exception("Error checking subscriptions for user %d", user_id)

    def _write_audit_log(self, user_id: int, user_email: str) -> None:
        """Record the deletion event. user_id column is SET NULL on cascade."""
        log = AuditLog(
            event_type="gdpr_account_deletion",
            event_category="security",
            user_id=user_id,
            username=user_email,
            details={"reason": "GDPR Article 17 erasure request", "email": user_email},
            ip_address="system",
            success=True,
        )
        self.db.add(log)
        # Flush so the audit log exists before the user is deleted
        self.db.flush()
