"""
Database Migration: Add indexes for AI responses and compliance audit.

This migration adds indexes to improve query performance for:
- AI response lookups by provider and date
- Compliance audit log queries
- Notification filtering

Run this migration after deploying the new models.
"""

from sqlalchemy import text

from src.database.connection import get_engine
from src.utils.logger import get_logger

logger = get_logger()


def run_migration():
    """Execute the migration to add indexes."""

    indexes = [
        # App Notifications - composite index for read/dismissed filtering
        """
        CREATE INDEX IF NOT EXISTS ix_app_notifications_read_dismissed
        ON app_notifications(is_read, is_dismissed, created_at DESC);
        """,
        # AI Responses - provider lookup
        """
        CREATE INDEX IF NOT EXISTS ix_ai_responses_provider_created
        ON ai_responses(provider, created_at DESC);
        """,
        # AI Responses - request type analysis
        """
        CREATE INDEX IF NOT EXISTS ix_ai_responses_type_created
        ON ai_responses(request_type, created_at DESC);
        """,
        # AI Responses - user analytics
        """
        CREATE INDEX IF NOT EXISTS ix_ai_responses_user_created
        ON ai_responses(user_id, created_at DESC);
        """,
        # AI Provider Config - scope lookup
        """
        CREATE INDEX IF NOT EXISTS ix_ai_provider_config_scope_user
        ON ai_provider_config(scope, user_id);
        """,
        # Compliance Audit - event type queries
        """
        CREATE INDEX IF NOT EXISTS ix_compliance_audit_event_created
        ON compliance_audit_logs(event_type, created_at DESC);
        """,
        # Compliance Audit - category queries
        """
        CREATE INDEX IF NOT EXISTS ix_compliance_audit_category_created
        ON compliance_audit_logs(category, created_at DESC);
        """,
        # Compliance Audit - actor queries
        """
        CREATE INDEX IF NOT EXISTS ix_compliance_audit_actor_created
        ON compliance_audit_logs(actor_type, actor_id, created_at DESC);
        """,
        # Compliance Audit - regulatory reporting
        """
        CREATE INDEX IF NOT EXISTS ix_compliance_audit_reporting
        ON compliance_audit_logs(requires_reporting, reported_at)
        WHERE requires_reporting = true;
        """,
        # Operation Incidents - unresolved incidents
        """
        CREATE INDEX IF NOT EXISTS ix_operation_incidents_unresolved
        ON operation_incidents(is_resolved, severity, last_seen DESC)
        WHERE is_resolved = false;
        """,
        # Feature Suggestions - pending features
        """
        CREATE INDEX IF NOT EXISTS ix_feature_suggestions_pending
        ON feature_suggestions(implemented, priority_score DESC)
        WHERE implemented = false;
        """,
    ]

    engine = get_engine()

    success_count = 0
    error_count = 0

    with engine.connect() as conn:
        for idx_sql in indexes:
            try:
                conn.execute(text(idx_sql))
                conn.commit()
                # Extract index name from SQL for logging
                idx_name = idx_sql.split("IF NOT EXISTS")[1].split("ON")[0].strip()
                logger.info(f"Created index: {idx_name}")
                success_count += 1
            except Exception as e:
                error_count += 1
                logger.warning(f"Index creation warning: {e}")

    logger.info(f"Migration complete: {success_count} indexes created, {error_count} warnings")
    return success_count, error_count


def rollback_migration():
    """Remove the indexes added by this migration."""

    indexes_to_drop = [
        "ix_app_notifications_read_dismissed",
        "ix_ai_responses_provider_created",
        "ix_ai_responses_type_created",
        "ix_ai_responses_user_created",
        "ix_ai_provider_config_scope_user",
        "ix_compliance_audit_event_created",
        "ix_compliance_audit_category_created",
        "ix_compliance_audit_actor_created",
        "ix_compliance_audit_reporting",
        "ix_operation_incidents_unresolved",
        "ix_feature_suggestions_pending",
    ]

    engine = get_engine()

    with engine.connect() as conn:
        for idx_name in indexes_to_drop:
            try:
                conn.execute(text(f"DROP INDEX IF EXISTS {idx_name}"))
                conn.commit()
                logger.info(f"Dropped index: {idx_name}")
            except Exception as e:
                logger.warning(f"Index drop warning: {e}")


if __name__ == "__main__":
    import sys

    if len(sys.argv) > 1 and sys.argv[1] == "rollback":
        print("Rolling back migration...")
        rollback_migration()
    else:
        print("Running migration...")
        success, errors = run_migration()
        print(f"Complete: {success} indexes created, {errors} warnings")
