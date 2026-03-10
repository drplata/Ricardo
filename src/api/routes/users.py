"""
User Management API Routes

Provides endpoints for:
- User profile management
- Preferences and settings
- Trading mode switching
- Jurisdiction updates
"""

import logging
from datetime import UTC, datetime
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from pydantic import BaseModel, Field
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db
from src.api.rate_limit import limiter
from src.api.schemas import (
    JurisdictionFeaturesResponse,
    JurisdictionUpdateResponse,
    MessageResponse,
    TradingModeResponse,
    TradingModeSwitchResponse,
)
from src.database.models import (
    DividendPreference,
    InvestmentGoalType,
    Jurisdiction,
    RiskTolerance,
    User,
)

logger = logging.getLogger(__name__)
router = APIRouter()


# =============================================================================
# SCHEMAS
# =============================================================================


class UserProfileUpdate(BaseModel):
    """Update user profile."""

    first_name: str | None = Field(None, max_length=50)
    last_name: str | None = Field(None, max_length=50)
    phone: str | None = Field(None, max_length=20)
    timezone: str | None = Field(None, max_length=50)


class UserPreferencesUpdate(BaseModel):
    """Update user investment preferences."""

    risk_tolerance: str | None = None
    investment_goal: str | None = None
    target_retirement_date: str | None = None  # YYYY-MM-DD
    esg_preference: bool | None = None
    esg_excluded_sectors: list[str] | None = None
    dividend_preference: str | None = None
    default_capital: float | None = Field(None, ge=100, le=100_000_000)


class TradingModeSwitch(BaseModel):
    """Switch trading mode."""

    mode: str = Field(..., pattern="^(paper|live)$")
    confirm_live: bool | None = None  # Required when switching to live


class JurisdictionUpdate(BaseModel):
    """Update jurisdiction/tax residency."""

    country_code: str = Field(..., min_length=2, max_length=2)
    jurisdiction: str
    tax_residency: str | None = Field(None, min_length=2, max_length=2)


# =============================================================================
# RESPONSE MODELS
# =============================================================================


class UserProfileInfo(BaseModel):
    """Nested profile details."""

    first_name: str | None = None
    last_name: str | None = None
    phone: str | None = None
    timezone: str | None = None


class ComplianceInfo(BaseModel):
    """User compliance information."""

    country_code: str | None = None
    jurisdiction: str = "us"
    tax_residency: str | None = None
    kyc_status: str | None = None
    accepted_terms_version: str | None = None


class PreferencesInfo(BaseModel):
    """User investment preferences."""

    risk_tolerance: str = "moderate"
    investment_goal: str = "wealth_building"
    target_retirement_date: str | None = None
    esg_preference: bool | None = None
    esg_excluded_sectors: list[str] | None = None
    dividend_preference: str = "reinvest"
    default_capital: float | None = None


class TradingInfo(BaseModel):
    """Trading mode information."""

    mode: str = "paper"
    mode_confirmed_at: str | None = None


class SecurityInfo(BaseModel):
    """Security settings."""

    totp_enabled: bool = False
    email_verified: bool = False
    last_login: str | None = None


class UserProfileResponse(BaseModel):
    """Full user profile response."""

    id: int
    username: str
    email: str
    role: str | None = None
    profile: UserProfileInfo
    compliance: ComplianceInfo
    preferences: PreferencesInfo
    trading: TradingInfo
    security: SecurityInfo
    created_at: str | None = None


# =============================================================================
# PROFILE MANAGEMENT
# =============================================================================


@router.get("/profile", response_model=dict[str, Any])
@limiter.limit("30/minute")
def get_profile(request: Request, current_user: User = Depends(get_current_user)):
    """Get full user profile."""
    return {
        "id": current_user.id,
        "username": current_user.username,
        "email": current_user.email,
        "role": current_user.role,
        "profile": {
            "first_name": current_user.first_name,
            "last_name": current_user.last_name,
            "phone": current_user.phone,
            "timezone": current_user.timezone,
        },
        "compliance": {
            "country_code": current_user.country_code,
            "jurisdiction": current_user.jurisdiction.value if current_user.jurisdiction else "us",
            "tax_residency": current_user.tax_residency,
            "kyc_status": current_user.kyc_status,
            "accepted_terms_version": current_user.accepted_terms_version,
        },
        "preferences": {
            "risk_tolerance": current_user.risk_tolerance.value
            if current_user.risk_tolerance
            else "moderate",
            "investment_goal": current_user.investment_goal.value
            if current_user.investment_goal
            else "wealth_building",
            "target_retirement_date": current_user.target_retirement_date.isoformat()
            if current_user.target_retirement_date
            else None,
            "esg_preference": current_user.esg_preference,
            "esg_excluded_sectors": current_user.esg_excluded_sectors,
            "dividend_preference": current_user.dividend_preference.value
            if current_user.dividend_preference
            else "reinvest",
            "default_capital": current_user.default_capital,
        },
        "trading": {
            "mode": current_user.trading_mode or "paper",
            "mode_confirmed_at": current_user.trading_mode_confirmed_at.isoformat()
            if current_user.trading_mode_confirmed_at
            else None,
        },
        "security": {
            "totp_enabled": current_user.totp_enabled,
            "email_verified": current_user.email_verified,
            "last_login": current_user.last_login.isoformat() if current_user.last_login else None,
        },
        "created_at": current_user.created_at.isoformat() if current_user.created_at else None,
    }


@router.patch("/profile", response_model=MessageResponse)
@limiter.limit("20/minute")
def update_profile(
    request: Request,
    update: UserProfileUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update user profile information."""
    if update.first_name is not None:
        current_user.first_name = update.first_name
    if update.last_name is not None:
        current_user.last_name = update.last_name
    if update.phone is not None:
        current_user.phone = update.phone
    if update.timezone is not None:
        current_user.timezone = update.timezone

    db.commit()
    logger.info(f"Profile updated for user: {current_user.username}")

    return {"message": "Profile updated successfully"}


# =============================================================================
# PREFERENCES
# =============================================================================


@router.patch("/preferences", response_model=MessageResponse)
@limiter.limit("20/minute")
def update_preferences(
    request: Request,
    update: UserPreferencesUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Update investment preferences."""
    if update.risk_tolerance is not None:
        try:
            current_user.risk_tolerance = RiskTolerance(update.risk_tolerance)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid risk tolerance. Must be: {[r.value for r in RiskTolerance]}",
            )

    if update.investment_goal is not None:
        try:
            current_user.investment_goal = InvestmentGoalType(update.investment_goal)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid investment goal. Must be: {[g.value for g in InvestmentGoalType]}",
            )

    if update.target_retirement_date is not None:
        from datetime import date

        try:
            current_user.target_retirement_date = date.fromisoformat(update.target_retirement_date)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Invalid date format. Use YYYY-MM-DD",
            )

    if update.esg_preference is not None:
        current_user.esg_preference = update.esg_preference

    if update.esg_excluded_sectors is not None:
        valid_sectors = [
            "oil_gas",
            "weapons",
            "tobacco",
            "gambling",
            "alcohol",
            "nuclear",
            "animal_testing",
        ]
        invalid = [s for s in update.esg_excluded_sectors if s not in valid_sectors]
        if invalid:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid sectors: {invalid}. Valid: {valid_sectors}",
            )
        current_user.esg_excluded_sectors = update.esg_excluded_sectors

    if update.dividend_preference is not None:
        try:
            current_user.dividend_preference = DividendPreference(update.dividend_preference)
        except ValueError:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail=f"Invalid dividend preference. Must be: {[d.value for d in DividendPreference]}",
            )

    if update.default_capital is not None:
        current_user.default_capital = update.default_capital

    db.commit()
    logger.info(f"Preferences updated for user: {current_user.username}")

    return {"message": "Preferences updated successfully"}


# =============================================================================
# TRADING MODE
# =============================================================================


@router.post("/trading-mode", response_model=TradingModeSwitchResponse)
@limiter.limit("20/minute")
def switch_trading_mode(
    request: Request,
    switch: TradingModeSwitch,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Switch between paper and live trading modes.

    Switching to live mode requires explicit confirmation.
    """
    if switch.mode == current_user.trading_mode:
        return {"message": f"Already in {switch.mode} mode", "mode": switch.mode}

    if switch.mode == "live":
        # Require explicit confirmation for live mode
        if not switch.confirm_live:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail={
                    "message": "Live trading mode requires explicit confirmation",
                    "warning": "Live trading uses real money. Losses are real.",
                    "action": "Set confirm_live=true to proceed",
                },
            )

        # Check if user has required subscription for live trading
        from src.services.billing_service import BillingService

        billing = BillingService(db)
        subscription = billing.get_subscription(current_user.id)

        if not subscription or not subscription.tier or not subscription.tier.live_trading_enabled:
            raise HTTPException(
                status_code=status.HTTP_403_FORBIDDEN,
                detail="Live trading requires a Starter subscription or higher",
            )

        current_user.trading_mode = "live"
        current_user.trading_mode_confirmed_at = datetime.now(UTC)

        logger.warning(f"User {current_user.username} switched to LIVE trading mode")
    else:
        current_user.trading_mode = "paper"
        current_user.trading_mode_confirmed_at = None

        logger.info(f"User {current_user.username} switched to paper trading mode")

    db.commit()

    return {
        "message": f"Switched to {switch.mode} trading mode",
        "mode": switch.mode,
        "confirmed_at": current_user.trading_mode_confirmed_at.isoformat()
        if current_user.trading_mode_confirmed_at
        else None,
    }


@router.get("/trading-mode", response_model=TradingModeResponse)
@limiter.limit("30/minute")
def get_trading_mode(request: Request, current_user: User = Depends(get_current_user)):
    """Get current trading mode status."""
    return {
        "mode": current_user.trading_mode or "paper",
        "confirmed_at": current_user.trading_mode_confirmed_at.isoformat()
        if current_user.trading_mode_confirmed_at
        else None,
        "is_live": current_user.trading_mode == "live",
        "display": {
            "label": "LIVE" if current_user.trading_mode == "live" else "PAPER",
            "color": "red" if current_user.trading_mode == "live" else "orange",
            "show_watermark": current_user.trading_mode != "live",
        },
    }


# =============================================================================
# JURISDICTION
# =============================================================================


@router.patch("/jurisdiction", response_model=JurisdictionUpdateResponse)
@limiter.limit("20/minute")
def update_jurisdiction(
    request: Request,
    update: JurisdictionUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """
    Update jurisdiction and tax residency.

    Note: Changing jurisdiction may affect available features.
    """
    try:
        jurisdiction = Jurisdiction(update.jurisdiction.lower())
    except ValueError:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Invalid jurisdiction. Must be: {[j.value for j in Jurisdiction]}",
        )

    current_user.country_code = update.country_code.upper()
    current_user.jurisdiction = jurisdiction

    if update.tax_residency:
        current_user.tax_residency = update.tax_residency.upper()

    db.commit()

    logger.info(f"Jurisdiction updated for user {current_user.username}: {jurisdiction.value}")

    return {
        "message": "Jurisdiction updated successfully",
        "jurisdiction": jurisdiction.value,
        "country_code": current_user.country_code,
        "features": get_jurisdiction_features(jurisdiction.value),
    }


@router.get("/jurisdiction/features", response_model=JurisdictionFeaturesResponse)
@limiter.limit("30/minute")
def get_available_features(request: Request, current_user: User = Depends(get_current_user)):
    """Get features available in user's jurisdiction."""
    jurisdiction = current_user.jurisdiction.value if current_user.jurisdiction else "us"
    return get_jurisdiction_features(jurisdiction)


def get_jurisdiction_features(jurisdiction: str) -> dict:
    """Get features available for a jurisdiction."""
    # Base features available everywhere
    features = {
        "paper_trading": True,
        "live_trading": True,
        "basic_analysis": True,
        "portfolio_management": True,
        "strategies": True,
    }

    # Jurisdiction-specific features
    if jurisdiction == "us":
        features.update(
            {
                "tax_loss_harvesting": True,
                "wash_sale_tracking": True,
                "pattern_day_trader_rules": True,
                "ira_support": True,
                "fractional_shares": True,
                "drip": True,
            }
        )
    elif jurisdiction == "uk":
        features.update(
            {
                "tax_loss_harvesting": True,  # Called "bed and breakfast" rules
                "wash_sale_tracking": False,  # 30-day rule different
                "isa_support": True,
                "stamp_duty_tracking": True,
                "fractional_shares": True,
            }
        )
    elif jurisdiction == "eu":
        features.update(
            {
                "tax_loss_harvesting": True,
                "wash_sale_tracking": False,  # Varies by country
                "mifid_compliance": True,
                "fractional_shares": True,
            }
        )
    else:
        features.update(
            {
                "tax_loss_harvesting": False,
                "wash_sale_tracking": False,
                "fractional_shares": True,
            }
        )

    return {
        "jurisdiction": jurisdiction,
        "features": features,
        "disclaimer": f"Features and regulations specific to {jurisdiction.upper()}. Please consult a local tax advisor.",
    }


# =============================================================================
# DASHBOARD LAYOUT
# =============================================================================


class DashboardLayoutUpdate(BaseModel):
    """Update dashboard widget layout."""

    layouts: list[dict[str, Any]] = Field(..., max_length=30)
    visible_widgets: list[str] = Field(..., max_length=30)


@router.get("/dashboard-layout", response_model=dict[str, Any])
@limiter.limit("60/minute")
def get_dashboard_layout(
    request: Request,
    current_user: User = Depends(get_current_user),
):
    """Get user's saved dashboard layout."""
    layout = current_user.dashboard_layout or {}
    return {
        "layouts": layout.get("layouts", []),
        "visible_widgets": layout.get("visible_widgets", []),
    }


@router.put("/dashboard-layout", response_model=MessageResponse)
@limiter.limit("30/minute")
def update_dashboard_layout(
    request: Request,
    payload: DashboardLayoutUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Save user's dashboard layout."""
    current_user.dashboard_layout = {
        "layouts": [item if isinstance(item, dict) else item for item in payload.layouts],
        "visible_widgets": payload.visible_widgets,
    }
    db.commit()
    return {"message": "Dashboard layout saved"}
