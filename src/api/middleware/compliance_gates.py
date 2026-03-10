"""
Compliance Middleware — SEC / FINRA Pre-Trade Gates.

Enforces regulatory requirements *before* any live-trading action:

1. **Terms Acceptance** — user must accept current ToS (SEC Reg BI §2)
2. **KYC Verification** — user must be KYC-verified for live trading
3. **Suitability Check** — user must have a risk-profile assessment on file
   (FINRA Rule 2111)
4. **Risk Disclosure** — investment-risk & AI disclaimers must be
   acknowledged before first trade

All checks are *no-ops* for paper trading (adapter name check).

Usage in route:
    from src.api.middleware.compliance_gates import require_compliance_cleared

    @router.post("/broker/orders/execute")
    async def execute_order(
        ...,
        _compliance=Depends(require_compliance_cleared),
    ):
"""

import logging

from fastapi import Depends, HTTPException, status
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db
from src.config.settings import config
from src.database.models import User

logger = logging.getLogger(__name__)


# ── Helpers ──────────────────────────────────────────────────────────────────


def _terms_current(user: User) -> bool:
    """Return True if user has accepted the current terms version."""
    from src.services.jurisdiction_service import get_jurisdiction_service

    svc = get_jurisdiction_service()
    return svc.check_terms_accepted(user.jurisdiction, user.accepted_terms_version)


def _kyc_verified(user: User) -> bool:
    """Return True if the user has a verified KYC status."""
    return getattr(user, "kyc_status", None) == "verified"


def _has_risk_profile(user: User) -> bool:
    """Return True if a risk-tolerance assessment is on file."""
    return user.risk_tolerance is not None


def _has_disclosure_ack(user: User, db: Session) -> bool:
    """Return True if the user has acknowledged the investment risk disclosure."""
    from src.database.ai_models import ComplianceAuditLog, ComplianceEventType

    ack = (
        db.query(ComplianceAuditLog.id)
        .filter(
            ComplianceAuditLog.event_type == ComplianceEventType.DISCLOSURE_ACKNOWLEDGED,
            ComplianceAuditLog.resource_id == str(user.id),
        )
        .first()
    )
    return ack is not None


# ── Gate Dependency ──────────────────────────────────────────────────────────


async def require_compliance_cleared(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> User:
    """
    FastAPI dependency that blocks live-trading unless every SEC/FINRA
    compliance gate passes.

    Gates (all must pass):
        1. Terms of Service accepted (current version)
        2. KYC verified
        3. Suitability assessment completed (risk tolerance set)
        4. Risk disclosure acknowledged

    Paper-trading users are exempt from gates 2 and 4.

    Returns:
        The authenticated, compliant User.
    Raises:
        HTTPException 403 with a structured body indicating which gate failed.
    """
    from src.database.broker_models import BrokerConnection, ConnectionStatus

    # Detect if user is paper-only (no live connection or only paper)
    live_conn = (
        db.query(BrokerConnection)
        .filter(
            BrokerConnection.user_id == current_user.id,
            BrokerConnection.connection_status == ConnectionStatus.CONNECTED,
            BrokerConnection.provider != "paper",
        )
        .first()
    )
    is_paper_only = live_conn is None

    failures: list[dict] = []

    # Gate 1: Terms acceptance (always required)
    if not _terms_current(current_user):
        failures.append(
            {
                "gate": "terms_acceptance",
                "message": "You must accept the current Terms of Service before trading.",
                "action": "POST /api/v1/compliance/terms/accept",
            }
        )

    # Gate 2: KYC (live trading only)
    if not is_paper_only and not _kyc_verified(current_user):
        failures.append(
            {
                "gate": "kyc_verification",
                "message": "KYC verification is required for live trading.",
                "action": "Complete identity verification in account settings.",
            }
        )

    # Gate 3: Suitability assessment (always required per FINRA 2111)
    if config.REQUIRE_SUITABILITY_CHECK and not _has_risk_profile(current_user):
        failures.append(
            {
                "gate": "suitability_assessment",
                "message": (
                    "A suitability assessment (risk profile) is required before "
                    "trading per FINRA Rule 2111."
                ),
                "action": "Complete the risk-tolerance questionnaire in your profile.",
            }
        )

    # Gate 4: Risk disclosure acknowledgment (live trading only)
    if not is_paper_only and not _has_disclosure_ack(current_user, db):
        failures.append(
            {
                "gate": "risk_disclosure",
                "message": (
                    "You must acknowledge the investment risk disclosure before "
                    "placing live orders."
                ),
                "action": "POST /api/v1/compliance/disclosures/acknowledge",
            }
        )

    if failures:
        logger.warning(
            f"Compliance gate blocked user {current_user.id}: {[f['gate'] for f in failures]}"
        )
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail={
                "error": "compliance_gates_failed",
                "message": "One or more regulatory compliance requirements are not met.",
                "failures": failures,
            },
        )

    return current_user
