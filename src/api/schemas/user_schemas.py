"""User and authentication schemas."""

from datetime import datetime
from typing import Any

from pydantic import ConfigDict, EmailStr, Field, field_validator, model_validator

from src.api.schemas.base_schemas import BaseSchema, StrictInputSchema


class UserRegistrationRequest(StrictInputSchema):
    """User registration request."""

    username: str = Field(..., min_length=3, max_length=50)
    email: EmailStr
    password: str = Field(..., min_length=12, max_length=128)
    confirm_password: str = Field(..., min_length=12, max_length=128)

    @field_validator("username")
    @classmethod
    def validate_username(cls, v: str) -> str:
        """Validate username format."""
        import re

        if not re.match(r"^[a-zA-Z][a-zA-Z0-9_-]*$", v):
            raise ValueError(
                "Username must start with a letter and contain only "
                "letters, numbers, underscores, and hyphens"
            )
        reserved = {"admin", "root", "system", "null", "undefined", "api", "www"}
        if v.lower() in reserved:
            raise ValueError("This username is reserved")
        return v

    @field_validator("password")
    @classmethod
    def validate_password(cls, v: str) -> str:
        """Validate password strength."""
        import re

        errors = []
        if not re.search(r"[a-z]", v):
            errors.append("lowercase letter")
        if not re.search(r"[A-Z]", v):
            errors.append("uppercase letter")
        if not re.search(r"\d", v):
            errors.append("number")
        if not re.search(r'[!@#$%^&*(),.?":{}|<>]', v):
            errors.append("special character")
        if errors:
            raise ValueError(f"Password must contain a {', '.join(errors)}")
        return v

    @model_validator(mode="after")
    def passwords_match(self) -> "UserRegistrationRequest":
        if self.password != self.confirm_password:
            raise ValueError("Passwords do not match")
        return self


class UserLoginRequest(StrictInputSchema):
    """User login request."""

    username_or_email: str = Field(..., min_length=3, max_length=254)
    password: str = Field(..., min_length=1, max_length=128)
    remember_me: bool = False


class UserResponse(BaseSchema):
    """User response (public info only)."""

    id: int
    username: str
    email: EmailStr
    role: str
    subscription_tier: str | None = None
    is_active: bool
    created_at: datetime
    last_login: datetime | None = None


class TokenResponse(BaseSchema):
    """Authentication token response."""

    access_token: str
    token_type: str = "bearer"
    expires_in: int
    refresh_token: str | None = None


class UserMeResponse(BaseSchema):
    """Response for the /auth/me endpoint."""

    id: int
    username: str
    email: str
    role: str | None = None
    is_admin: bool = False
    is_super_admin: bool = False
    first_name: str | None = None
    last_name: str | None = None
    jurisdiction: Any = "us"
    country_code: str | None = None
    trading_mode: str = "paper"
    totp_enabled: bool = False
    risk_tolerance: Any = "moderate"
    investment_goal: Any = "wealth_building"
    esg_preference: bool | None = None
    created_at: str | None = None

    model_config = ConfigDict(extra="allow")


class TradingModeResponse(BaseSchema):
    """Response for GET /users/trading-mode."""

    mode: str
    confirmed_at: Any = None
    is_live: bool
    display: dict[str, Any]


class TradingModeSwitchResponse(BaseSchema):
    """Response for POST /users/trading-mode."""

    message: str
    mode: str
    confirmed_at: str | None = None


class JurisdictionUpdateResponse(BaseSchema):
    """Response for PATCH /users/jurisdiction."""

    message: str
    jurisdiction: str
    country_code: str
    features: dict[str, Any]


class JurisdictionFeaturesResponse(BaseSchema):
    """Response for GET /users/jurisdiction/features."""

    jurisdiction: str
    features: dict[str, bool]
    disclaimer: str
