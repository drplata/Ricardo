"""Compliance & jurisdiction schemas — extracted from routes/compliance.py."""

from enum import StrEnum

from pydantic import BaseModel, Field


class JurisdictionSummary(BaseModel):
    """Summary of a jurisdiction."""

    code: str
    name: str
    currency: str
    currency_symbol: str
    live_trading_enabled: bool
    languages: list[str]


class JurisdictionFeatures(BaseModel):
    """Features available for a jurisdiction."""

    jurisdiction: str
    enabled: list[str]
    disabled: list[str]


class TaxRules(BaseModel):
    """Tax rules for a jurisdiction."""

    capital_gains_short_term_rate: float | None
    capital_gains_long_term_rate: float | None
    long_term_holding_days: int
    dividend_tax_rate: float | None
    wash_sale_rule: bool
    wash_sale_days: int | None
    bed_and_breakfast_rule: bool
    superficial_loss_rule: bool
    tax_advantaged_accounts: list[str]
    notes: str


class TradingRules(BaseModel):
    """Trading rules for a jurisdiction."""

    pattern_day_trader_rule: bool
    pdt_minimum_equity: float | None
    settlement_days: int
    fractional_shares_allowed: bool
    short_selling_allowed: bool
    margin_allowed: bool
    margin_minimum_equity: float | None
    options_allowed: bool
    crypto_allowed: bool
    max_leverage: float
    trading_hours_utc: dict
    notes: str


class ComplianceRequirements(BaseModel):
    """Compliance requirements for a jurisdiction."""

    regulatory_bodies: list[str]
    kyc_required: bool
    kyc_level: str
    suitability_assessment_required: bool
    risk_disclosure_required: bool
    best_execution_required: bool
    order_routing_disclosure: bool
    trade_confirmation_required: bool
    annual_statement_required: bool
    record_retention_years: int
    complaint_handling_required: bool
    data_residency_required: bool
    data_residency_region: str | None
    notes: str


class AcceptTermsRequest(BaseModel):
    """Request to accept terms of service."""

    terms_version: str = Field(..., description="Version of terms being accepted")
    accept: bool = Field(..., description="Must be true to accept")


class FeatureCheckResponse(BaseModel):
    """Response for feature availability check."""

    feature: str
    enabled: bool
    jurisdiction: str
    message: str | None = None


class RiskQuestionnaireSubmission(BaseModel):
    """Answers to the 5-question risk questionnaire."""

    answers: dict[str, int] = Field(
        ...,
        description="Map of question_id → selected value (1-5)",
    )


class AcknowledgeDisclosureRequest(BaseModel):
    """Request to acknowledge a risk disclosure."""

    disclosure_type: str = Field(
        ...,
        description="Type of disclosure: investment_risk, ai_disclaimer, regulatory_notice",
    )
    version: str = Field("1.0", description="Disclosure version being acknowledged")
    acknowledged: bool = Field(..., description="Must be true to acknowledge")


class SuitabilityCheckRequest(BaseModel):
    """Request to check recommendation suitability."""

    recommendation_risk: str = Field(
        ...,
        description="Risk level of the recommendation: conservative, moderate, aggressive, speculative",
    )
    symbol: str | None = Field(None, description="Ticker symbol of the recommended security")
    recommendation_basis: str | None = Field(
        None, description="Basis for the recommendation (e.g., fundamental analysis)"
    )


class MarkReportedRequest(BaseModel):
    """Request to mark events as reported."""

    event_ids: list[int] = Field(..., min_length=1)


class DocumentType(StrEnum):
    """Regulatory document types."""

    FORM_CRS = "form_crs"
    ADV_PART_2A = "adv_2a"
    PRIVACY_POLICY = "privacy_policy"
    BEST_EXECUTION_POLICY = "best_execution"
