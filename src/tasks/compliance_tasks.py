"""
Compliance Tasks — Celery scheduled tasks for regulatory compliance.

Tasks:
1. **cleanup_expired_audit_logs** — remove non-reportable logs past the
   7-year FINRA 4511 retention window.
2. **purge_stale_recommendations** — flag AI recommendations older than
   ``MAX_RECOMMENDATION_AGE_HOURS`` so they are not shown to users.
3. **generate_compliance_report** — weekly summary of compliance events
   (reportable events, integrity issues, gate failures).
4. **check_suitability_reassessment** — remind users whose risk profile
   was last assessed > 12 months ago.
"""

import logging
from datetime import UTC, datetime, timedelta

from src.core.celery_app import celery_task

logger = logging.getLogger(__name__)


# ─────────────────────────────────────────────────────────────────────────────
# 1. Audit Log Retention Cleanup (FINRA 4511)
# ─────────────────────────────────────────────────────────────────────────────


@celery_task(name="src.tasks.compliance_tasks.cleanup_expired_audit_logs", bind=True)
def cleanup_expired_audit_logs(self) -> dict:
    """
    Remove non-reportable compliance audit logs that exceed the
    7-year retention period (FINRA Rule 4511).

    Reportable logs are NEVER deleted, regardless of age.
    Runs weekly (configured in celery beat schedule).
    """
    logger.info("Starting compliance audit log cleanup")

    try:
        from src.services.compliance_service import get_compliance_service

        svc = get_compliance_service()
        deleted = svc.cleanup_expired_logs()

        logger.info(f"Compliance cleanup: removed {deleted} expired audit logs")
        return {
            "deleted_count": deleted,
            "retention_days": svc.RETENTION_DAYS,
            "completed_at": datetime.now(UTC).isoformat(),
        }
    except Exception as e:
        logger.error(f"Compliance audit log cleanup failed: {e}")
        raise


# ─────────────────────────────────────────────────────────────────────────────
# 2. Stale Recommendation Purge
# ─────────────────────────────────────────────────────────────────────────────


@celery_task(name="src.tasks.compliance_tasks.purge_stale_recommendations", bind=True)
def purge_stale_recommendations(self) -> dict:
    """
    Mark AI-generated trade recommendations as stale when they exceed
    ``MAX_RECOMMENDATION_AGE_HOURS`` (default 24h).

    Per SEC Reg BI, stale recommendations should not be presented as
    current to the client.  This task adds a 'stale' flag to the
    compliance audit log detail, but never deletes the original record.
    """
    logger.info("Starting stale recommendation purge")

    try:
        from src.config.settings import config as app_config
        from src.database.ai_models import (
            ComplianceAuditLog,
            ComplianceEventType,
        )
        from src.database.connection import get_db_session

        max_age_hours = app_config.MAX_RECOMMENDATION_AGE_HOURS
        cutoff = datetime.now(UTC) - timedelta(hours=max_age_hours)
        flagged = 0

        with get_db_session() as db:
            stale = (
                db.query(ComplianceAuditLog)
                .filter(
                    ComplianceAuditLog.event_type == ComplianceEventType.TRADE_RECOMMENDATION,
                    ComplianceAuditLog.created_at < cutoff,
                )
                .all()
            )

            for rec in stale:
                details = rec.details or {}
                if not details.get("stale"):
                    details["stale"] = True
                    details["stale_at"] = datetime.now(UTC).isoformat()
                    rec.details = details
                    flagged += 1

            db.commit()

        logger.info(f"Flagged {flagged} stale recommendations (older than {max_age_hours}h)")
        return {
            "flagged_count": flagged,
            "max_age_hours": max_age_hours,
            "completed_at": datetime.now(UTC).isoformat(),
        }
    except Exception as e:
        logger.error(f"Stale recommendation purge failed: {e}")
        raise


# ─────────────────────────────────────────────────────────────────────────────
# 3. Weekly Compliance Report
# ─────────────────────────────────────────────────────────────────────────────


@celery_task(name="src.tasks.compliance_tasks.generate_compliance_report", bind=True)
def generate_compliance_report(self) -> dict:
    """
    Generate a weekly compliance summary report.

    Report includes:
    - Total events by category
    - Events requiring reporting (pending + reported)
    - Integrity check results (sample verification)
    - Gate failure counts (users blocked from trading)

    The report is stored as a compliance audit log itself for record keeping.
    """
    logger.info("Generating weekly compliance report")

    try:
        from sqlalchemy import func

        from src.database.ai_models import (
            ComplianceAuditLog,
            ComplianceCategory,
            ComplianceEventType,
        )
        from src.database.connection import get_db_session

        week_ago = datetime.now(UTC) - timedelta(days=7)

        with get_db_session() as db:
            # Count by category
            category_counts = dict(
                db.query(
                    ComplianceAuditLog.category,
                    func.count(ComplianceAuditLog.id),
                )
                .filter(ComplianceAuditLog.created_at >= week_ago)
                .group_by(ComplianceAuditLog.category)
                .all()
            )

            # Pending reportable events
            pending_reportable = (
                db.query(func.count(ComplianceAuditLog.id))
                .filter(
                    ComplianceAuditLog.requires_reporting == True,  # noqa: E712
                    ComplianceAuditLog.reported_at.is_(None),
                )
                .scalar()
            )

            # Total events this week
            total_events = (
                db.query(func.count(ComplianceAuditLog.id))
                .filter(ComplianceAuditLog.created_at >= week_ago)
                .scalar()
            )

            # Sample integrity check (last 10 entries)
            sample_logs = (
                db.query(ComplianceAuditLog)
                .order_by(ComplianceAuditLog.created_at.desc())
                .limit(10)
                .all()
            )

        # Verify integrity of sample
        from src.services.compliance_service import get_compliance_service

        svc = get_compliance_service()
        integrity_failures = 0
        for log in sample_logs:
            if log.integrity_hash and not svc.verify_log_integrity(str(log.id)):
                integrity_failures += 1

        report = {
            "period_start": week_ago.isoformat(),
            "period_end": datetime.now(UTC).isoformat(),
            "total_events": total_events or 0,
            "events_by_category": {
                (k.value if hasattr(k, "value") else str(k)): v for k, v in category_counts.items()
            },
            "pending_reportable": pending_reportable or 0,
            "integrity_sample_size": len(sample_logs),
            "integrity_failures": integrity_failures,
            "generated_at": datetime.now(UTC).isoformat(),
        }

        # Store the report itself as a compliance log
        svc.log_event(
            event_type=ComplianceEventType.DATA_ACCESS,
            category=ComplianceCategory.SYSTEM,
            actor_type="system",
            actor_id="compliance_report_task",
            details=report,
            resource_type="report",
            resource_id=f"weekly_{datetime.now(UTC).strftime('%Y%m%d')}",
        )

        logger.info(f"Compliance report generated: {total_events} events this week")
        return report

    except Exception as e:
        logger.error(f"Compliance report generation failed: {e}")
        raise


# ─────────────────────────────────────────────────────────────────────────────
# 4. Suitability Re-Assessment Reminders
# ─────────────────────────────────────────────────────────────────────────────


@celery_task(
    name="src.tasks.compliance_tasks.check_suitability_reassessment",
    bind=True,
)
def check_suitability_reassessment(self) -> dict:
    """
    Identify users who haven't updated their risk profile in > 12 months.

    Per FINRA Rule 2111, suitability assessments should be periodically
    reviewed.  This task flags users for re-assessment and can trigger
    notification emails.
    """
    logger.info("Checking for suitability re-assessment needs")

    try:
        from src.database.connection import get_db_session
        from src.database.models import User

        cutoff = datetime.now(UTC) - timedelta(days=365)
        flagged_users: list[int] = []

        with get_db_session() as db:
            # Users with active risk profiles set more than 12 months ago
            # We approximate by checking if their profile update is old
            users = (
                db.query(User)
                .filter(
                    User.is_active == True,  # noqa: E712
                    User.risk_tolerance.isnot(None),
                    User.updated_at < cutoff,
                )
                .all()
            )

            for user in users:
                flagged_users.append(user.id)

        logger.info(f"Found {len(flagged_users)} users needing suitability re-assessment")

        return {
            "users_flagged": len(flagged_users),
            "user_ids": flagged_users[:50],  # cap for log size
            "cutoff_date": cutoff.isoformat(),
            "completed_at": datetime.now(UTC).isoformat(),
        }

    except Exception as e:
        logger.error(f"Suitability re-assessment check failed: {e}")
        raise
