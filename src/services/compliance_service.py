"""
Compliance Audit Service for SEC/FINRA/MiFID II Regulatory Requirements.

This service handles:
- Immutable audit logging with integrity verification
- Trade suitability checks
- Risk disclosure tracking
- Record retention (7 years per FINRA Rule 4511)
"""

import hashlib
import hmac
import json
import logging
import os
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

from sqlalchemy.orm import Session

from src.database.ai_models import (
    ComplianceAuditLog,
    ComplianceCategory,
    ComplianceEventType,
)
from src.database.connection import get_db_session

logger = logging.getLogger(__name__)


class SuitabilityLevel(StrEnum):
    """Risk suitability levels."""

    CONSERVATIVE = "conservative"
    MODERATE = "moderate"
    AGGRESSIVE = "aggressive"
    SPECULATIVE = "speculative"


class ComplianceService:
    """
    Service for regulatory compliance tracking and audit logging.

    Implements requirements for:
    - SEC Regulation Best Interest (Reg BI)
    - FINRA Rules 2111 (Suitability), 4511 (Records)
    - MiFID II (EU Markets in Financial Instruments Directive)
    """

    RETENTION_DAYS = 2555  # ~7 years per FINRA Rule 4511

    def __init__(self, db_session: Session | None = None):
        """Initialize compliance service."""
        self._db = db_session

    def _get_db(self) -> Session:
        """Get database session."""
        if self._db:
            return self._db
        return get_db_session().__enter__()

    # 13-04 SEC: HMAC key for tamper-proof audit integrity hashes.
    # With bare SHA-256, an attacker with DB write access can recompute
    # the hash after modifying a log entry.  HMAC requires knowledge of
    # a secret stored outside the database.
    @staticmethod
    def _load_hmac_key() -> bytes:
        key = os.getenv("AUDIT_INTEGRITY_KEY", "")
        if not key or key == "change-me-in-production":
            raise RuntimeError(
                "AUDIT_INTEGRITY_KEY env var must be set to a strong secret. "
                "Audit log tamper-proofing is disabled without it."
            )
        return key.encode()

    _HMAC_KEY: bytes = b""  # Lazily initialised on first use

    def _compute_integrity_hash(self, data: dict[str, Any]) -> str:
        """
        Compute HMAC-SHA256 hash for data integrity verification.

        Uses a secret key so that an attacker with DB-only access cannot
        forge valid hashes after tampering with audit log entries.
        """
        if not self._HMAC_KEY:
            ComplianceService._HMAC_KEY = self._load_hmac_key()
        canonical = json.dumps(data, sort_keys=True, default=str)
        return hmac.new(self._HMAC_KEY, canonical.encode(), hashlib.sha256).hexdigest()

    def log_event(
        self,
        event_type: ComplianceEventType,
        category: ComplianceCategory,
        actor_type: str,
        actor_id: str,
        details: dict[str, Any],
        resource_type: str | None = None,
        resource_id: str | None = None,
        requires_reporting: bool = False,
    ) -> ComplianceAuditLog:
        """
        Create an immutable audit log entry.

        Args:
            event_type: Type of compliance event
            category: Category for filtering/reporting
            actor_type: 'user', 'system', 'ai'
            actor_id: Identifier of actor
            details: Event-specific details
            resource_type: Type of resource affected
            resource_id: ID of resource affected
            requires_reporting: Flag for regulatory reporting

        Returns:
            Created audit log entry
        """
        # Compute integrity hash before storing
        hash_data = {
            "event_type": event_type.value,
            "category": category.value,
            "actor_type": actor_type,
            "actor_id": actor_id,
            "details": details,
            "resource_type": resource_type,
            "resource_id": resource_id,
            "timestamp": datetime.now(UTC).isoformat(),
        }
        integrity_hash = self._compute_integrity_hash(hash_data)

        log_entry = ComplianceAuditLog(
            event_type=event_type,
            category=category,
            actor_type=actor_type,
            actor_id=actor_id,
            details=details,
            resource_type=resource_type,
            resource_id=resource_id,
            integrity_hash=integrity_hash,
            requires_reporting=requires_reporting,
        )

        with get_db_session() as db:
            db.add(log_entry)
            db.commit()
            db.refresh(log_entry)

            logger.info(
                f"Compliance log: {event_type.value} by {actor_type}:{actor_id}",
                extra={"log_id": log_entry.id, "category": category.value},
            )

            return log_entry

    def log_trade_recommendation(
        self,
        user_id: str,
        recommendation: dict[str, Any],
        ai_provider: str,
        risk_level: str,
    ) -> ComplianceAuditLog:
        """
        Log AI-generated trade recommendation for compliance.

        Per Reg BI, must document basis for recommendations.
        """
        return self.log_event(
            event_type=ComplianceEventType.TRADE_RECOMMENDATION,
            category=ComplianceCategory.TRADING,
            actor_type="ai",
            actor_id=ai_provider,
            details={
                "recommendation": recommendation,
                "risk_level": risk_level,
                "ai_generated": True,
                "user_acknowledged": False,
            },
            resource_type="user",
            resource_id=user_id,
            requires_reporting=False,
        )

    def log_trade_execution(
        self,
        user_id: str,
        trade_details: dict[str, Any],
        execution_mode: str,  # 'paper' or 'live'
    ) -> ComplianceAuditLog:
        """
        Log trade execution for audit trail.

        Per FINRA Rule 4511, must retain trade records.
        """
        return self.log_event(
            event_type=ComplianceEventType.TRADE_EXECUTION,
            category=ComplianceCategory.TRADING,
            actor_type="user",
            actor_id=user_id,
            details={
                **trade_details,
                "execution_mode": execution_mode,
                "timestamp": datetime.now(UTC).isoformat(),
            },
            requires_reporting=execution_mode == "live",
        )

    def log_suitability_assessment(
        self,
        user_id: str,
        questionnaire_responses: dict[str, Any],
        calculated_profile: dict[str, Any],
    ) -> ComplianceAuditLog:
        """
        Log suitability assessment per FINRA Rule 2111.

        Must document customer investment profile and suitability determination.
        """
        return self.log_event(
            event_type=ComplianceEventType.SUITABILITY_ASSESSMENT,
            category=ComplianceCategory.SUITABILITY,
            actor_type="system",
            actor_id="suitability_engine",
            details={
                "questionnaire": questionnaire_responses,
                "profile": calculated_profile,
                "assessment_version": "1.0",
            },
            resource_type="user",
            resource_id=user_id,
        )

    def log_risk_disclosure(
        self,
        user_id: str,
        disclosure_type: str,
        disclosure_content: str,
        user_acknowledged: bool,
    ) -> ComplianceAuditLog:
        """
        Log risk disclosure acknowledgment.

        Per MiFID II, must document risk warnings provided to clients.
        """
        return self.log_event(
            event_type=ComplianceEventType.DISCLOSURE_ACKNOWLEDGED,
            category=ComplianceCategory.DISCLOSURE,
            actor_type="user",
            actor_id=user_id,
            details={
                "disclosure_type": disclosure_type,
                "content_hash": hashlib.sha256(disclosure_content.encode()).hexdigest(),
                "acknowledged": user_acknowledged,
                "acknowledgment_time": datetime.now(UTC).isoformat() if user_acknowledged else None,
            },
        )

    def log_ai_analysis(
        self,
        user_id: str,
        ai_response_id: str,
        analysis_type: str,
        symbols: list[str],
    ) -> ComplianceAuditLog:
        """
        Log AI-generated analysis for compliance record.

        Links to stored AI response for full audit trail.
        """
        return self.log_event(
            event_type=ComplianceEventType.AI_ANALYSIS_GENERATED,
            category=ComplianceCategory.AI_USAGE,
            actor_type="ai",
            actor_id="unified_ai_service",
            details={
                "ai_response_id": ai_response_id,
                "analysis_type": analysis_type,
                "symbols_analyzed": symbols,
            },
            resource_type="user",
            resource_id=user_id,
        )

    def log_authentication(
        self,
        user_id: str,
        event_type: str,  # 'login', 'logout', 'failed_attempt', 'mfa_challenge'
        ip_address: str | None = None,
        user_agent: str | None = None,
        success: bool = True,
    ) -> ComplianceAuditLog:
        """
        Log authentication event for security audit.
        """
        return self.log_event(
            event_type=ComplianceEventType.USER_LOGIN
            if success
            else ComplianceEventType.USER_LOGIN,
            category=ComplianceCategory.AUTHENTICATION,
            actor_type="user",
            actor_id=user_id,
            details={
                "auth_event": event_type,
                "success": success,
                "ip_address": ip_address,
                "user_agent": user_agent,
            },
        )

    def log_data_export(
        self,
        user_id: str,
        export_type: str,
        record_count: int,
        requester_id: str,
    ) -> ComplianceAuditLog:
        """
        Log data export for GDPR/privacy compliance.
        """
        return self.log_event(
            event_type=ComplianceEventType.DATA_EXPORT,
            category=ComplianceCategory.DATA_ACCESS,
            actor_type="user",
            actor_id=requester_id,
            details={
                "export_type": export_type,
                "record_count": record_count,
            },
            resource_type="user",
            resource_id=user_id,
            requires_reporting=True,
        )

    def verify_log_integrity(self, log_id: str) -> bool:
        """
        Verify integrity of an audit log entry.

        Recomputes hash and compares to stored hash.

        Returns:
            True if log integrity is valid, False if tampered
        """
        with get_db_session() as db:
            log_entry = db.query(ComplianceAuditLog).filter(ComplianceAuditLog.id == log_id).first()

            if not log_entry:
                logger.error(f"Audit log {log_id} not found")
                return False

            # Recompute hash
            hash_data = {
                "event_type": log_entry.event_type.value,
                "category": log_entry.category.value,
                "actor_type": log_entry.actor_type,
                "actor_id": log_entry.actor_id,
                "details": log_entry.details,
                "resource_type": log_entry.resource_type,
                "resource_id": log_entry.resource_id,
                "timestamp": log_entry.created_at.isoformat(),
            }
            computed_hash = self._compute_integrity_hash(hash_data)

            if computed_hash != log_entry.integrity_hash:
                logger.critical(
                    f"INTEGRITY VIOLATION: Audit log {log_id} has been tampered!",
                    extra={"log_id": log_id},
                )
                return False

            return True

    def get_audit_trail(
        self,
        user_id: str | None = None,
        category: ComplianceCategory | None = None,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
        limit: int = 100,
    ) -> list[ComplianceAuditLog]:
        """
        Retrieve audit trail with filters.

        Used for compliance reporting and investigations.
        """
        with get_db_session() as db:
            query = db.query(ComplianceAuditLog)

            if user_id:
                query = query.filter(ComplianceAuditLog.resource_id == user_id)

            if category:
                query = query.filter(ComplianceAuditLog.category == category)

            if start_date:
                query = query.filter(ComplianceAuditLog.created_at >= start_date)

            if end_date:
                query = query.filter(ComplianceAuditLog.created_at <= end_date)

            return query.order_by(ComplianceAuditLog.created_at.desc()).limit(limit).all()

    def get_reportable_events(
        self,
        start_date: datetime | None = None,
        end_date: datetime | None = None,
    ) -> list[ComplianceAuditLog]:
        """
        Get events flagged for regulatory reporting.
        """
        with get_db_session() as db:
            query = db.query(ComplianceAuditLog).filter(
                ComplianceAuditLog.requires_reporting.is_(True),
                ComplianceAuditLog.reported_at.is_(None),
            )

            if start_date:
                query = query.filter(ComplianceAuditLog.created_at >= start_date)

            if end_date:
                query = query.filter(ComplianceAuditLog.created_at <= end_date)

            return query.all()

    def mark_as_reported(self, log_ids: list[str]) -> int:
        """
        Mark audit logs as reported to regulators.

        Returns:
            Number of logs marked
        """
        with get_db_session() as db:
            count = (
                db.query(ComplianceAuditLog)
                .filter(ComplianceAuditLog.id.in_(log_ids))
                .update({"reported_at": datetime.now(UTC)}, synchronize_session=False)
            )
            db.commit()
            return count

    def check_suitability(
        self,
        user_risk_profile: str,
        recommendation_risk: str,
    ) -> dict[str, Any]:
        """
        Check if recommendation is suitable for user's risk profile.

        Per FINRA Rule 2111, must ensure recommendations are suitable.

        Returns:
            Dict with 'suitable' bool and 'reason' explanation
        """
        risk_levels = ["conservative", "moderate", "aggressive", "speculative"]

        user_level = (
            risk_levels.index(user_risk_profile.lower())
            if user_risk_profile.lower() in risk_levels
            else 1
        )
        rec_level = (
            risk_levels.index(recommendation_risk.lower())
            if recommendation_risk.lower() in risk_levels
            else 1
        )

        # Recommendation risk should not exceed user's tolerance by more than 1 level
        suitable = rec_level <= user_level + 1

        if suitable:
            reason = "Recommendation aligns with user's risk profile"
        else:
            reason = f"Recommendation risk ({recommendation_risk}) exceeds user's tolerance ({user_risk_profile})"

        return {
            "suitable": suitable,
            "reason": reason,
            "user_risk_level": user_level,
            "recommendation_risk_level": rec_level,
            "requires_acknowledgment": rec_level > user_level,
        }

    def cleanup_expired_logs(self) -> int:
        """
        Remove logs older than retention period.

        Note: Only removes non-reportable logs. Reportable logs must be
        retained for the full FINRA 7-year period.

        Returns:
            Number of logs deleted
        """
        cutoff_date = datetime.now(UTC) - timedelta(days=self.RETENTION_DAYS)

        with get_db_session() as db:
            # Only delete non-reportable logs past retention
            count = (
                db.query(ComplianceAuditLog)
                .filter(
                    ComplianceAuditLog.created_at < cutoff_date,
                    ComplianceAuditLog.requires_reporting.is_(False),
                )
                .delete(synchronize_session=False)
            )

            db.commit()

            logger.info(f"Compliance cleanup: removed {count} expired logs")
            return count


# Singleton instance
_compliance_service: ComplianceService | None = None


def get_compliance_service() -> ComplianceService:
    """Get singleton compliance service instance."""
    global _compliance_service
    if _compliance_service is None:
        _compliance_service = ComplianceService()
    return _compliance_service
