"""
Compliance API Routes

Provides endpoints for:
- Jurisdiction configuration lookup
- Feature availability by jurisdiction
- Tax and trading rules
- Regulatory disclaimers
- Terms acceptance tracking
- Regulatory document delivery (Form CRS, ADV Part 2A)
- Risk disclosure acknowledgment
- SEC/FINRA regulatory data export
- Compliance gate status
"""

import csv
import io
import json
import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from src.api.dependencies import (
    PaginationParams,
    get_current_user,
    get_db,
    get_optional_user,
    require_admin,
)
from src.api.schemas.compliance_schemas import (
    AcceptTermsRequest,
    AcknowledgeDisclosureRequest,
    ComplianceRequirements,
    DocumentType,
    FeatureCheckResponse,
    JurisdictionFeatures,
    JurisdictionSummary,
    MarkReportedRequest,
    RiskQuestionnaireSubmission,
    SuitabilityCheckRequest,
    TaxRules,
    TradingRules,
)
from src.database.ai_models import (
    ComplianceAuditLog,
    ComplianceCategory,
    ComplianceEventType,
)
from src.database.models import Jurisdiction, User
from src.services.jurisdiction_service import (
    FeatureFlag,
    get_jurisdiction_service,
)

logger = logging.getLogger(__name__)
router = APIRouter()


# =============================================================================
# JURISDICTION LOOKUP
# =============================================================================


@router.get("/jurisdictions", response_model=list[JurisdictionSummary])
def list_jurisdictions() -> list[dict[str, Any]]:
    """
    List all supported jurisdictions.

    Returns summary of each jurisdiction including:
    - Code and name
    - Currency
    - Whether live trading is enabled
    - Supported languages
    """
    service = get_jurisdiction_service()
    jurisdictions = service.get_all_jurisdictions()
    return jurisdictions


@router.get("/jurisdictions/{jurisdiction_code}", response_model=dict[str, Any])
def get_jurisdiction_details(
    jurisdiction_code: str,
) -> dict[str, Any]:
    """
    Get detailed configuration for a specific jurisdiction.

    Includes:
    - Tax rules
    - Trading rules
    - Compliance requirements
    - Supported brokers and markets
    """
    # Validate jurisdiction code
    try:
        jurisdiction = Jurisdiction(jurisdiction_code.lower())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Unknown jurisdiction: {jurisdiction_code}",
        )

    service = get_jurisdiction_service()
    config = service.get_config(jurisdiction)

    return {
        "jurisdiction": jurisdiction.value,
        "name": config.name,
        "currency": config.currency,
        "currency_symbol": config.currency_symbol,
        "features": {
            "enabled": service.get_enabled_features(jurisdiction),
            "disabled": service.get_disabled_features(jurisdiction),
        },
        "tax_rules": service.get_tax_rules(jurisdiction),
        "trading_rules": service.get_trading_rules(jurisdiction),
        "compliance": service.get_compliance_requirements(jurisdiction),
        "supported_brokers": service.get_supported_brokers(jurisdiction),
        "supported_markets": service.get_supported_markets(jurisdiction),
        "terms_version": service.get_terms_version(jurisdiction),
        "languages": config.language_codes,
    }


# =============================================================================
# FEATURE AVAILABILITY
# =============================================================================


@router.get("/features", response_model=JurisdictionFeatures)
def get_user_features(
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Get features available for the current user's jurisdiction.

    Returns list of enabled and disabled features.
    """
    service = get_jurisdiction_service()

    return {
        "jurisdiction": current_user.jurisdiction.value,
        "enabled": service.get_enabled_features(current_user.jurisdiction),
        "disabled": service.get_disabled_features(current_user.jurisdiction),
    }


@router.get("/features/{feature_name}", response_model=FeatureCheckResponse)
def check_feature(
    feature_name: str,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Check if a specific feature is available for the current user.

    Returns whether the feature is enabled and any relevant message.
    """
    # Validate feature name
    try:
        feature = FeatureFlag(feature_name.lower())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND, detail=f"Unknown feature: {feature_name}"
        )

    service = get_jurisdiction_service()
    enabled = service.is_feature_enabled(current_user.jurisdiction, feature)

    # Get message for disabled features
    message = None
    if not enabled:
        config = service.get_config(current_user.jurisdiction)
        if feature == FeatureFlag.LIVE_TRADING:
            message = "Live trading is not available in your jurisdiction."
        elif feature == FeatureFlag.OPTIONS_TRADING:
            message = "Options trading is restricted for retail investors in your jurisdiction."
        elif feature == FeatureFlag.MARGIN_TRADING:
            message = "Margin trading is not available in your jurisdiction."
        elif feature == FeatureFlag.CRYPTO_TRADING:
            message = "Cryptocurrency trading is not currently supported."
        else:
            message = f"This feature is not available in {config.name}."

    return {
        "feature": feature_name,
        "enabled": enabled,
        "jurisdiction": current_user.jurisdiction.value,
        "message": message,
    }


# =============================================================================
# TAX & TRADING RULES
# =============================================================================


@router.get("/tax-rules", response_model=TaxRules)
def get_user_tax_rules(
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Get tax rules for the current user's jurisdiction.

    Includes:
    - Capital gains rates (short and long term)
    - Dividend tax rate
    - Wash sale / bed & breakfast rules
    - Tax-advantaged accounts
    """
    service = get_jurisdiction_service()
    return service.get_tax_rules(current_user.jurisdiction)


@router.get("/trading-rules", response_model=TradingRules)
def get_user_trading_rules(
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Get trading rules for the current user's jurisdiction.

    Includes:
    - Pattern day trader rules
    - Settlement periods
    - Leverage limits
    - Trading hours
    """
    service = get_jurisdiction_service()
    return service.get_trading_rules(current_user.jurisdiction)


@router.get("/compliance-requirements", response_model=ComplianceRequirements)
def get_user_compliance_requirements(
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Get compliance requirements for the current user's jurisdiction.

    Includes:
    - Regulatory bodies
    - KYC requirements
    - Record retention periods
    - Data residency requirements
    """
    service = get_jurisdiction_service()
    return service.get_compliance_requirements(current_user.jurisdiction)


# =============================================================================
# DISCLAIMERS
# =============================================================================


@router.get("/disclaimers", response_model=dict[str, Any])
def get_disclaimers(
    jurisdiction_code: str | None = Query(
        None, description="Jurisdiction code (uses user's if authenticated)"
    ),
    current_user: User | None = Depends(get_optional_user),
) -> dict[str, Any]:
    """
    Get required disclaimers for a jurisdiction.

    If authenticated, uses user's jurisdiction.
    Otherwise, requires jurisdiction_code parameter.
    """
    # Determine jurisdiction
    if current_user:
        jurisdiction = current_user.jurisdiction
    elif jurisdiction_code:
        try:
            jurisdiction = Jurisdiction(jurisdiction_code.lower())
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid jurisdiction code: {jurisdiction_code}",
            )
    else:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Must provide jurisdiction_code or be authenticated",
        )

    service = get_jurisdiction_service()
    disclaimers = service.get_disclaimers(jurisdiction)
    config = service.get_config(jurisdiction)

    return {
        "jurisdiction": jurisdiction.value,
        "disclaimers": disclaimers,
        "ai_disclaimer": config.disclaimers.ai_disclaimer,
        "investment_risk": config.disclaimers.investment_risk,
        "regulatory_notice": config.disclaimers.regulatory_notice,
        # Keyed dict of all disclaimers — consumed by JurisdictionContext
        "disclaimer_texts": {
            "general_risk": config.disclaimers.general_risk,
            "ai_disclaimer": config.disclaimers.ai_disclaimer,
            "investment_risk": config.disclaimers.investment_risk,
            "tax_disclaimer": config.disclaimers.tax_disclaimer,
            "past_performance": config.disclaimers.past_performance,
            "not_financial_advice": config.disclaimers.not_financial_advice,
            "regulatory_notice": config.disclaimers.regulatory_notice,
        },
    }


# =============================================================================
# TERMS ACCEPTANCE
# =============================================================================


@router.get("/terms/status", response_model=dict[str, Any])
def get_terms_status(
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Check if the user has accepted the current terms.

    Returns:
    - Whether current terms are accepted
    - Current terms version
    - User's accepted version (if any)
    """
    service = get_jurisdiction_service()
    current_version = service.get_terms_version(current_user.jurisdiction)
    accepted = service.check_terms_accepted(
        current_user.jurisdiction, current_user.accepted_terms_version
    )

    return {
        "terms_accepted": accepted,
        "current_version": current_version,
        "accepted_version": current_user.accepted_terms_version,
        "accepted_at": current_user.accepted_terms_at.isoformat()
        if current_user.accepted_terms_at
        else None,
        "needs_acceptance": not accepted,
    }


@router.post("/terms/accept", response_model=dict[str, Any])
def accept_terms(
    request: AcceptTermsRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Accept terms of service.

    Must explicitly accept (accept=true) the specific terms version.
    """
    if not request.accept:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST, detail="Must set accept=true to accept terms"
        )

    service = get_jurisdiction_service()
    current_version = service.get_terms_version(current_user.jurisdiction)

    # Verify they're accepting current or newer version
    if request.terms_version < current_version:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Cannot accept outdated terms. Current version is {current_version}",
        )

    # Update user's terms acceptance
    current_user.accepted_terms_version = request.terms_version
    current_user.accepted_terms_at = datetime.now(UTC)
    db.commit()

    logger.info(f"User {current_user.id} accepted terms version {request.terms_version}")

    return {
        "success": True,
        "accepted_version": request.terms_version,
        "accepted_at": current_user.accepted_terms_at.isoformat(),
    }


# =============================================================================
# KYC STATUS
# =============================================================================


@router.get("/kyc/status", response_model=dict[str, Any])
def get_kyc_status(
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Get the current user's KYC verification status.

    KYC levels:
    - pending: Not yet submitted
    - submitted: Under review
    - verified: Approved
    - rejected: Needs resubmission
    """
    service = get_jurisdiction_service()
    requirements = service.get_compliance_requirements(current_user.jurisdiction)

    return {
        "status": current_user.kyc_status,
        "verified_at": current_user.kyc_verified_at.isoformat()
        if current_user.kyc_verified_at
        else None,
        "required_level": requirements["kyc_level"],
        "kyc_required": requirements["kyc_required"],
        "can_trade_live": (
            current_user.kyc_status == "verified"
            and service.is_feature_enabled(current_user.jurisdiction, FeatureFlag.LIVE_TRADING)
        ),
    }


# =============================================================================
# SUITABILITY ASSESSMENT
# =============================================================================


@router.get("/suitability/required", response_model=dict[str, Any])
def check_suitability_required(
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Check if suitability assessment is required.

    Returns whether assessment is needed and any existing assessment info.
    """
    service = get_jurisdiction_service()
    requirements = service.get_compliance_requirements(current_user.jurisdiction)

    # For now, check if user has risk tolerance set (basic suitability)
    has_assessment = current_user.risk_tolerance is not None

    return {
        "required": requirements["suitability_assessment_required"],
        "completed": has_assessment,
        "current_risk_profile": current_user.risk_tolerance.value
        if current_user.risk_tolerance
        else None,
        "regulatory_bodies": requirements["regulatory_bodies"],
    }


# =============================================================================
# RISK QUESTIONNAIRE (5-question assessment → risk_score 5-21)
# =============================================================================

# The questions + scoring weights are defined server-side so the frontend
# cannot tamper with the grading.  Each answer is an integer 1-5.
RISK_QUESTIONS = [
    {
        "id": "time_horizon",
        "text": "What is your investment time horizon?",
        "options": [
            {"label": "Less than 1 year", "value": 1},
            {"label": "1-3 years", "value": 2},
            {"label": "3-5 years", "value": 3},
            {"label": "5-10 years", "value": 4},
            {"label": "More than 10 years", "value": 5},
        ],
    },
    {
        "id": "loss_reaction",
        "text": "If your portfolio lost 20% in a month, what would you do?",
        "options": [
            {"label": "Sell everything immediately", "value": 1},
            {"label": "Sell some to reduce risk", "value": 2},
            {"label": "Hold and wait for recovery", "value": 3},
            {"label": "Buy more at lower prices", "value": 4},
            {"label": "Significantly increase my position", "value": 5},
        ],
    },
    {
        "id": "income_stability",
        "text": "How stable is your current income?",
        "options": [
            {"label": "Very unstable / no income", "value": 1},
            {"label": "Somewhat unstable", "value": 2},
            {"label": "Moderately stable", "value": 3},
            {"label": "Stable with some variability", "value": 4},
            {"label": "Very stable / guaranteed", "value": 5},
        ],
    },
    {
        "id": "investment_knowledge",
        "text": "How would you describe your investment knowledge?",
        "options": [
            {"label": "No experience", "value": 1},
            {"label": "Basic understanding", "value": 2},
            {"label": "Intermediate — I understand risk/return", "value": 3},
            {"label": "Advanced — I use technical analysis", "value": 4},
            {"label": "Expert — professional or extensive experience", "value": 5},
        ],
    },
    {
        "id": "risk_comfort",
        "text": "Which best describes your comfort with investment risk?",
        "options": [
            {"label": "I want to preserve capital above all", "value": 1},
            {"label": "I prefer low risk with modest returns", "value": 2},
            {"label": "I accept moderate risk for moderate returns", "value": 3},
            {"label": "I am comfortable with high risk for high returns", "value": 4},
            {"label": "I seek maximum returns regardless of risk", "value": 5},
        ],
    },
]


def _score_to_risk_level(score: int) -> tuple[str, str]:
    """Map numeric score to risk level and description."""
    if score <= 9:
        return "conservative", "You prefer capital preservation with lower returns."
    elif score <= 15:
        return "moderate", "You balance growth and safety with diversified holdings."
    else:
        return "aggressive", "You pursue high growth and accept significant volatility."


def _score_to_allocation(score: int) -> dict[str, int]:
    """Suggest asset allocation percentages based on risk score."""
    if score <= 9:
        return {"stocks": 30, "bonds": 50, "alternatives": 5, "cash": 15}
    elif score <= 12:
        return {"stocks": 50, "bonds": 35, "alternatives": 5, "cash": 10}
    elif score <= 15:
        return {"stocks": 65, "bonds": 25, "alternatives": 5, "cash": 5}
    elif score <= 18:
        return {"stocks": 80, "bonds": 10, "alternatives": 8, "cash": 2}
    else:
        return {"stocks": 90, "bonds": 0, "alternatives": 9, "cash": 1}


@router.get("/risk-assessment/questions")
def get_risk_questions() -> dict[str, Any]:
    """Return the risk questionnaire questions (public, no auth required)."""
    return {"questions": RISK_QUESTIONS}


@router.post("/risk-assessment/submit")
def submit_risk_assessment(
    submission: RiskQuestionnaireSubmission,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Submit risk questionnaire answers, compute risk score, and update the user
    profile.

    Score range: 5-25 raw → clamped to 5-21 for storage.
    """
    from src.database.models import RiskTolerance

    valid_ids = {q["id"] for q in RISK_QUESTIONS}
    if set(submission.answers.keys()) != valid_ids:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Must answer all {len(RISK_QUESTIONS)} questions. "
            f"Expected keys: {sorted(valid_ids)}",
        )

    for qid, val in submission.answers.items():
        if not isinstance(val, int) or val < 1 or val > 5:
            raise HTTPException(
                status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
                detail=f"Answer for '{qid}' must be an integer between 1 and 5.",
            )

    raw_score = sum(submission.answers.values())
    clamped_score = max(5, min(21, raw_score))

    risk_level, description = _score_to_risk_level(clamped_score)
    allocation = _score_to_allocation(clamped_score)

    # Map to the existing RiskTolerance enum for backward compatibility
    tolerance_map = {
        "conservative": RiskTolerance.CONSERVATIVE,
        "moderate": RiskTolerance.MODERATE,
        "aggressive": RiskTolerance.AGGRESSIVE,
    }

    now = datetime.now(UTC)
    current_user.risk_score = clamped_score
    current_user.risk_tolerance = tolerance_map[risk_level]
    current_user.risk_profile_completed_at = now
    db.commit()

    logger.info(
        "User %d completed risk assessment: score=%d level=%s",
        current_user.id,
        clamped_score,
        risk_level,
    )

    return {
        "risk_score": clamped_score,
        "risk_level": risk_level,
        "profile_description": description,
        "recommended_allocation": allocation,
        "completed_at": now.isoformat(),
    }


# =============================================================================
# COMPLIANCE GATE STATUS
# =============================================================================


@router.get("/gates/status", response_model=dict[str, Any])
def get_compliance_gate_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Return the pass/fail status of every pre-trade compliance gate.

    Clients can call this to show users what they still need to complete
    before placing their first live order.
    """
    from src.api.middleware.compliance_gates import (
        _has_disclosure_ack,
        _has_risk_profile,
        _kyc_verified,
        _terms_current,
    )

    return {
        "terms_accepted": _terms_current(current_user),
        "kyc_verified": _kyc_verified(current_user),
        "suitability_completed": _has_risk_profile(current_user),
        "risk_disclosure_acknowledged": _has_disclosure_ack(current_user, db),
        "all_passed": (
            _terms_current(current_user)
            and _kyc_verified(current_user)
            and _has_risk_profile(current_user)
            and _has_disclosure_ack(current_user, db)
        ),
    }


# =============================================================================
# RISK DISCLOSURE ACKNOWLEDGMENT
# =============================================================================


@router.post("/disclosures/acknowledge", response_model=dict[str, Any])
def acknowledge_disclosure(
    request: AcknowledgeDisclosureRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Acknowledge a risk/regulatory disclosure.

    Per MiFID II and SEC Reg BI, investment platforms must present risk
    disclosures and record that the client has acknowledged them.
    """
    if not request.acknowledged:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Must set acknowledged=true to acknowledge the disclosure.",
        )

    valid_types = {"investment_risk", "ai_disclaimer", "regulatory_notice", "form_crs", "adv_2a"}
    if request.disclosure_type not in valid_types:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid disclosure type. Must be one of: {', '.join(sorted(valid_types))}",
        )

    from src.services.compliance_audit_bridge import (
        log_disclosure_acknowledged,
    )

    log_disclosure_acknowledged(
        user_id=current_user.id,
        disclosure_type=request.disclosure_type,
        disclosure_version=request.version,
    )

    logger.info(
        f"User {current_user.id} acknowledged disclosure: "
        f"{request.disclosure_type} v{request.version}"
    )

    return {
        "success": True,
        "disclosure_type": request.disclosure_type,
        "version": request.version,
        "acknowledged_at": datetime.now(UTC).isoformat(),
    }


@router.get("/disclosures/status", response_model=dict[str, Any])
def get_disclosure_status(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Get the acknowledgment status of all required disclosures for the user.
    """
    required_disclosures = [
        "investment_risk",
        "ai_disclaimer",
        "regulatory_notice",
    ]

    acknowledged: dict[str, dict | None] = {}
    for dtype in required_disclosures:
        ack = (
            db.query(ComplianceAuditLog)
            .filter(
                ComplianceAuditLog.event_type == ComplianceEventType.DISCLOSURE_ACKNOWLEDGED,
                ComplianceAuditLog.resource_id == str(current_user.id),
            )
            .order_by(ComplianceAuditLog.created_at.desc())
            .first()
        )
        if ack and ack.details and ack.details.get("disclosure_type") == dtype:
            acknowledged[dtype] = {
                "acknowledged": True,
                "version": ack.details.get("version"),
                "acknowledged_at": ack.created_at.isoformat() if ack.created_at else None,
            }
        else:
            acknowledged[dtype] = {"acknowledged": False}

    all_done = all(v.get("acknowledged") for v in acknowledged.values())

    return {
        "disclosures": acknowledged,
        "all_acknowledged": all_done,
    }


# =============================================================================
# REGULATORY DOCUMENT DELIVERY (Form CRS / ADV Part 2A)
# =============================================================================


REGULATORY_DOCUMENTS = {
    DocumentType.FORM_CRS: {
        "title": "Form CRS — Client Relationship Summary",
        "version": "2026.02.01",
        "description": (
            "This document describes the types of services we offer, "
            "the fees you will pay, our conflicts of interest, and how "
            "to contact us if you have a complaint."
        ),
        "regulatory_basis": "SEC Rule 17a-14 / Form CRS (ADV Part 3)",
    },
    DocumentType.ADV_PART_2A: {
        "title": "Form ADV Part 2A — Firm Brochure",
        "version": "2026.02.01",
        "description": (
            "This brochure provides information about the qualifications "
            "and business practices of Strategy Investor."
        ),
        "regulatory_basis": "SEC Investment Advisers Act Rule 204-3",
    },
    DocumentType.PRIVACY_POLICY: {
        "title": "Privacy Policy (Regulation S-P)",
        "version": "2026.02.01",
        "description": (
            "This notice describes how we collect, use, and protect "
            "your personal financial information."
        ),
        "regulatory_basis": "SEC Regulation S-P",
    },
    DocumentType.BEST_EXECUTION_POLICY: {
        "title": "Best Execution Policy",
        "version": "2026.02.01",
        "description": ("Our policy for seeking the best execution of client orders."),
        "regulatory_basis": "FINRA Rule 5310",
    },
}


@router.get("/documents", response_model=dict[str, Any])
def list_regulatory_documents(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    List all regulatory documents and their delivery/acknowledgment status
    for the current user.

    SEC requires that Form CRS and ADV Part 2A are delivered to every
    client before or at the time of entering into an advisory relationship.
    """
    docs = []
    for doc_type, meta in REGULATORY_DOCUMENTS.items():
        # Check if delivered
        delivered = (
            db.query(ComplianceAuditLog)
            .filter(
                ComplianceAuditLog.event_type == ComplianceEventType.DISCLOSURE_PRESENTED,
                ComplianceAuditLog.resource_id == str(current_user.id),
            )
            .all()
        )
        delivered_match = None
        for d in delivered:
            if d.details and d.details.get("document_type") == doc_type.value:
                delivered_match = d
                break

        # Check if acknowledged
        acknowledged = (
            db.query(ComplianceAuditLog)
            .filter(
                ComplianceAuditLog.event_type == ComplianceEventType.DISCLOSURE_ACKNOWLEDGED,
                ComplianceAuditLog.resource_id == str(current_user.id),
            )
            .all()
        )
        ack_match = None
        for a in acknowledged:
            if a.details and a.details.get("disclosure_type") == doc_type.value:
                ack_match = a
                break

        docs.append(
            {
                "type": doc_type.value,
                "title": meta["title"],
                "version": meta["version"],
                "description": meta["description"],
                "regulatory_basis": meta["regulatory_basis"],
                "delivered": delivered_match is not None,
                "delivered_at": (
                    delivered_match.created_at.isoformat()
                    if delivered_match and delivered_match.created_at
                    else None
                ),
                "acknowledged": ack_match is not None,
                "acknowledged_at": (
                    ack_match.created_at.isoformat() if ack_match and ack_match.created_at else None
                ),
            }
        )

    return {"documents": docs}


@router.post("/documents/{document_type}/deliver", response_model=dict[str, Any])
def deliver_regulatory_document(
    document_type: str,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Mark a regulatory document as delivered to the user.

    In production, this would also trigger email/in-app delivery.
    The delivery event is logged to the immutable compliance audit log.
    """
    try:
        doc_enum = DocumentType(document_type)
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unknown document type: {document_type}",
        )

    meta = REGULATORY_DOCUMENTS[doc_enum]

    from src.services.compliance_audit_bridge import log_document_delivery

    log_document_delivery(
        user_id=current_user.id,
        document_type=doc_enum.value,
        document_version=meta["version"],
        delivery_method="electronic",
    )

    logger.info(f"Delivered {doc_enum.value} to user {current_user.id}")

    return {
        "success": True,
        "document_type": doc_enum.value,
        "title": meta["title"],
        "version": meta["version"],
        "delivered_at": datetime.now(UTC).isoformat(),
    }


# =============================================================================
# SUITABILITY CHECK (Reg BI)
# =============================================================================


@router.post("/suitability/check", response_model=dict[str, Any])
def check_suitability(
    request: SuitabilityCheckRequest,
    current_user: User = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Run a Reg BI suitability check for a recommendation against
    the user's risk profile.

    SEC Regulation Best Interest requires that recommendations be in
    the *best interest* of the retail customer, considering their
    investment profile, financial situation, and risk tolerance.
    """
    from src.services.compliance_service import get_compliance_service

    svc = get_compliance_service()
    user_profile = current_user.risk_tolerance.value if current_user.risk_tolerance else "moderate"

    result = svc.check_suitability(user_profile, request.recommendation_risk)

    # Log the check to the compliance audit trail
    from src.services.compliance_audit_bridge import log_suitability_gate

    log_suitability_gate(
        user_id=current_user.id,
        passed=result["suitable"],
        risk_profile=user_profile,
        failures=None if result["suitable"] else [{"reason": result["reason"]}],
    )

    return {
        "suitable": result["suitable"],
        "reason": result["reason"],
        "user_risk_profile": user_profile,
        "recommendation_risk": request.recommendation_risk,
        "requires_acknowledgment": result.get("requires_acknowledgment", False),
        "symbol": request.symbol,
    }


# =============================================================================
# REGULATORY DATA EXPORT (SEC/FINRA Examination)
# =============================================================================


@router.get("/audit-trail", response_model=dict[str, Any])
def get_audit_trail(
    current_user: User = Depends(require_admin),
    user_id: int | None = Query(None, description="Filter by user ID"),
    category: str | None = Query(None, description="Filter by category"),
    event_type: str | None = Query(None, description="Filter by event type"),
    start_date: str | None = Query(None, description="Start date (ISO 8601)"),
    end_date: str | None = Query(None, description="End date (ISO 8601)"),
    pagination: PaginationParams = Depends(),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Query the immutable compliance audit trail.

    Admin-only endpoint for compliance officers and regulatory examinations.
    Supports filtering by user, category, event type, and date range.
    """
    query = db.query(ComplianceAuditLog)

    if user_id is not None:
        query = query.filter(ComplianceAuditLog.resource_id == str(user_id))

    if category:
        try:
            cat = ComplianceCategory(category)
            query = query.filter(ComplianceAuditLog.category == cat)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid category: {category}",
            )

    if event_type:
        try:
            evt = ComplianceEventType(event_type)
            query = query.filter(ComplianceAuditLog.event_type == evt)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid event type: {event_type}",
            )

    if start_date:
        try:
            sd = datetime.fromisoformat(start_date)
            query = query.filter(ComplianceAuditLog.created_at >= sd)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid start_date format. Use ISO 8601.",
            )

    if end_date:
        try:
            ed = datetime.fromisoformat(end_date)
            query = query.filter(ComplianceAuditLog.created_at <= ed)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid end_date format. Use ISO 8601.",
            )

    total = query.count()
    logs = (
        query.order_by(ComplianceAuditLog.created_at.desc())
        .offset(pagination.offset)
        .limit(pagination.page_size)
        .all()
    )

    return pagination.response(
        [
            {
                "id": log.id,
                "event_type": log.event_type.value if log.event_type else None,
                "category": log.category.value if log.category else None,
                "severity": log.severity,
                "actor_type": log.actor_type,
                "actor_id": log.actor_id,
                "resource_type": log.resource_type,
                "resource_id": log.resource_id,
                "details": log.details,
                "integrity_hash": log.integrity_hash,
                "requires_reporting": log.requires_reporting,
                "reported_at": log.reported_at.isoformat() if log.reported_at else None,
                "created_at": log.created_at.isoformat() if log.created_at else None,
            }
            for log in logs
        ],
        total,
        key="records",
    )


@router.get("/export/regulatory", response_model=None)
def export_regulatory_data(
    current_user: User = Depends(require_admin),
    user_id: int | None = Query(None, description="Filter by user ID"),
    start_date: str | None = Query(None, description="Start date (ISO 8601)"),
    end_date: str | None = Query(None, description="End date (ISO 8601)"),
    format: str = Query("json", description="Export format: json or csv"),
    db: Session = Depends(get_db),
) -> StreamingResponse | dict[str, Any]:
    """
    Export compliance audit data for SEC/FINRA regulatory examinations.

    Produces a downloadable file containing all compliance audit records
    matching the filters.  Per SEC Rule 17a-4, these records must be
    *readily accessible* for the first 2 years and preserved for 6 years.

    Admin-only.
    """
    # --- 12-02 PERF: enforce date range + row cap to prevent OOM on large tables ---
    MAX_EXPORT_ROWS = 50_000

    if not start_date or not end_date:
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail="Both start_date and end_date are required for regulatory exports.",
        )

    query = db.query(ComplianceAuditLog)

    if user_id is not None:
        query = query.filter(ComplianceAuditLog.resource_id == str(user_id))
    query = query.filter(ComplianceAuditLog.created_at >= datetime.fromisoformat(start_date))
    query = query.filter(ComplianceAuditLog.created_at <= datetime.fromisoformat(end_date))

    logs = query.order_by(ComplianceAuditLog.created_at.asc()).limit(MAX_EXPORT_ROWS).all()

    timestamp = datetime.now(UTC).strftime("%Y%m%d_%H%M%S")

    if format == "csv":
        output = io.StringIO()
        writer = csv.writer(output)
        writer.writerow(
            [
                "id",
                "event_type",
                "category",
                "severity",
                "actor_type",
                "actor_id",
                "resource_type",
                "resource_id",
                "details",
                "integrity_hash",
                "requires_reporting",
                "reported_at",
                "created_at",
            ]
        )
        for log in logs:
            writer.writerow(
                [
                    log.id,
                    log.event_type.value if log.event_type else "",
                    log.category.value if log.category else "",
                    log.severity or "",
                    log.actor_type or "",
                    log.actor_id or "",
                    log.resource_type or "",
                    log.resource_id or "",
                    json.dumps(log.details) if log.details else "",
                    log.integrity_hash or "",
                    log.requires_reporting,
                    log.reported_at.isoformat() if log.reported_at else "",
                    log.created_at.isoformat() if log.created_at else "",
                ]
            )

        output.seek(0)
        return StreamingResponse(
            iter([output.getvalue()]),
            media_type="text/csv",
            headers={
                "Content-Disposition": (f"attachment; filename=compliance_export_{timestamp}.csv")
            },
        )
    else:
        records = [
            {
                "id": log.id,
                "event_type": log.event_type.value if log.event_type else None,
                "category": log.category.value if log.category else None,
                "severity": log.severity,
                "actor_type": log.actor_type,
                "actor_id": log.actor_id,
                "resource_type": log.resource_type,
                "resource_id": log.resource_id,
                "details": log.details,
                "integrity_hash": log.integrity_hash,
                "requires_reporting": log.requires_reporting,
                "reported_at": log.reported_at.isoformat() if log.reported_at else None,
                "created_at": log.created_at.isoformat() if log.created_at else None,
            }
            for log in logs
        ]

        return {
            "export_type": "regulatory_compliance",
            "generated_at": datetime.now(UTC).isoformat(),
            "total_records": len(records),
            "filters": {
                "user_id": user_id,
                "start_date": start_date,
                "end_date": end_date,
            },
            "records": records,
        }


# =============================================================================
# REPORTABLE EVENTS (for regulatory filing)
# =============================================================================


@router.get("/reportable-events", response_model=dict[str, Any])
def get_reportable_events(
    current_user: User = Depends(require_admin),
    limit: int = Query(1000, ge=1, le=10_000, description="Max rows to return"),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Get events that require regulatory reporting but haven't been reported yet.

    Used by compliance officers to generate filings.
    """
    events = (
        db.query(ComplianceAuditLog)
        .filter(
            ComplianceAuditLog.requires_reporting == True,  # noqa: E712
            ComplianceAuditLog.reported_at.is_(None),
        )
        .order_by(ComplianceAuditLog.created_at.asc())
        .limit(limit)
        .all()
    )

    return {
        "pending_reports": len(events),
        "events": [
            {
                "id": e.id,
                "event_type": e.event_type.value if e.event_type else None,
                "category": e.category.value if e.category else None,
                "actor_id": e.actor_id,
                "resource_id": e.resource_id,
                "details": e.details,
                "created_at": e.created_at.isoformat() if e.created_at else None,
            }
            for e in events
        ],
    }


@router.post("/reportable-events/mark-reported", response_model=dict[str, Any])
def mark_events_reported(
    request: MarkReportedRequest,
    current_user: User = Depends(require_admin),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """
    Mark compliance events as reported to regulators.

    Records the reporting timestamp for audit purposes.
    """
    now = datetime.now(UTC)
    count = (
        db.query(ComplianceAuditLog)
        .filter(ComplianceAuditLog.id.in_(request.event_ids))
        .update({"reported_at": now}, synchronize_session=False)
    )
    db.commit()

    logger.info(f"Admin {current_user.id} marked {count} events as reported")

    return {
        "marked_count": count,
        "reported_at": now.isoformat(),
    }


# =============================================================================
# INTEGRITY VERIFICATION
# =============================================================================


@router.get("/audit-trail/{log_id}/verify", response_model=dict[str, Any])
def verify_audit_log_integrity(
    log_id: int,
    current_user: User = Depends(require_admin),
) -> dict[str, Any]:
    """
    Verify the integrity of a specific audit log entry.

    Re-computes the SHA-256 hash and compares it to the stored hash.
    Returns True if the record has not been tampered with.
    """
    from src.services.compliance_service import get_compliance_service

    svc = get_compliance_service()
    valid = svc.verify_log_integrity(str(log_id))

    return {
        "log_id": log_id,
        "integrity_valid": valid,
        "verified_at": datetime.now(UTC).isoformat(),
        "verified_by": current_user.id,
    }
