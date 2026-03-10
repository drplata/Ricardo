"""Miscellaneous domain schemas — extracted from various route files.

Covers: api_keys, crypto, data_export, esg, i18n, reports, sdlc,
search, signals, strategy_params, tax_harvesting.
"""

from datetime import datetime
from enum import StrEnum

from pydantic import BaseModel, ConfigDict, Field

# ── API Keys (api_keys.py) ──────────────────────────────────────────────────


class CreateApiKeyRequest(BaseModel):
    """Request to create a new API key."""

    name: str = Field(..., min_length=1, max_length=100, description="Key name/description")
    scopes: list[str] | None = Field(None, description="Specific scopes to grant")
    scope_bundle: str | None = Field(None, description="Use predefined scope bundle")
    expires_in_days: int | None = Field(None, ge=1, le=365, description="Days until expiration")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "name": "My Trading Bot",
                "scope_bundle": "trading",
                "expires_in_days": 90,
            }
        }
    )


class ApiKeyResponse(BaseModel):
    """API key information (without the actual key)."""

    key_id: str
    name: str
    key_prefix: str
    scopes: list[str]
    created_at: str
    expires_at: str | None
    is_active: bool
    last_used_at: str | None = None
    usage_count: int = 0


class CreateApiKeyResponse(BaseModel):
    """Response after creating a new API key."""

    key: str  # Only returned once!
    key_info: ApiKeyResponse
    warning: str = "Save this key securely. It won't be shown again."


class UpdateScopesRequest(BaseModel):
    """Request to update API key scopes."""

    scopes: list[str] = Field(..., description="New scopes for the key")


class RotateKeyResponse(BaseModel):
    """Response after rotating an API key."""

    new_key: str
    key_info: ApiKeyResponse
    warning: str = "Save this key securely. It won't be shown again."


# ── Crypto (crypto.py) ──────────────────────────────────────────────────────


class CryptoCategoryEnum(StrEnum):
    layer_1 = "layer_1"
    layer_2 = "layer_2"
    defi = "defi"
    nft = "nft"
    gaming = "gaming"
    stablecoin = "stablecoin"
    meme = "meme"
    ai = "ai"
    infrastructure = "infrastructure"
    exchange = "exchange"


class CryptoNetworkEnum(StrEnum):
    bitcoin = "bitcoin"
    ethereum = "ethereum"
    solana = "solana"
    polygon = "polygon"
    avalanche = "avalanche"
    bnb = "bnb"
    cardano = "cardano"
    arbitrum = "arbitrum"
    optimism = "optimism"
    base = "base"


class CryptoRiskToleranceEnum(StrEnum):
    conservative = "conservative"
    moderate = "moderate"
    aggressive = "aggressive"


class CryptoHoldingInput(BaseModel):
    """Input for a crypto holding."""

    symbol: str = Field(..., min_length=1, max_length=10)
    name: str = Field(..., min_length=1, max_length=100)
    quantity: float = Field(..., gt=0)
    average_cost: float = Field(..., gt=0)
    current_price: float = Field(..., gt=0)
    network: CryptoNetworkEnum = CryptoNetworkEnum.ethereum
    wallet_address: str | None = None


class CryptoPortfolioInput(BaseModel):
    """Input for crypto portfolio."""

    holdings: list[CryptoHoldingInput]


# ── Data Export (data_export.py) ─────────────────────────────────────────────


class CreateExportRequest(BaseModel):
    """Request to create a data export."""

    format: str = Field(default="json", description="Export format: json, csv, excel")
    scope: str = Field(
        default="full",
        description="Export scope: full, portfolios, trades, settings, activity",
    )

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "format": "json",
                "scope": "full",
            }
        }
    )


class ExportJobResponse(BaseModel):
    """Export job status response."""

    job_id: str
    status: str
    format: str
    scope: str
    created_at: str
    completed_at: str | None = None
    file_size: int | None = None
    error: str | None = None


class ImportRequest(BaseModel):
    """Request to import data."""

    merge_mode: str = Field(
        default="skip", description="How to handle conflicts: skip, overwrite, merge"
    )


class ImportResultResponse(BaseModel):
    """Import result response."""

    success: bool
    imported_count: int
    skipped_count: int
    error_count: int
    errors: list[str]
    warnings: list[str]


# ── ESG (esg.py) ────────────────────────────────────────────────────────────


class ESGBatchRequest(BaseModel):
    symbols: list[str] = Field(..., min_length=1, max_length=50)


class ESGScreenRequest(BaseModel):
    symbols: list[str] = Field(..., min_length=1, max_length=200)
    min_total_score: float | None = None
    min_environment_score: float | None = None
    min_social_score: float | None = None
    min_governance_score: float | None = None
    exclude_sectors: list[str] | None = None


# ── i18n (i18n.py) ──────────────────────────────────────────────────────────


class LocaleInfo(BaseModel):
    code: str
    label: str
    total_keys: int
    db_overrides: int
    coverage_pct: float


class TranslationUpdate(BaseModel):
    translations: dict[str, str] = Field(
        ...,
        description="Flat dict of dot-notation keys → translated values",
        min_length=1,
    )
    is_reviewed: bool = Field(
        default=True,
        description="Whether these translations have been human-reviewed",
    )


class CoverageReport(BaseModel):
    locales: list[LocaleInfo]
    reference_locale: str = "en"
    reference_key_count: int


# ── Reports (reports.py) ────────────────────────────────────────────────────


class CreateReportRequest(BaseModel):
    """Request to create a report."""

    report_type: str = Field(..., description="Type of report")
    format: str = Field(default="html", description="Output format: html, json, pdf, excel")
    portfolio_id: str | None = Field(None, description="Specific portfolio (optional)")
    start_date: str | None = Field(None, description="Start date (ISO format)")
    end_date: str | None = Field(None, description="End date (ISO format)")
    include_charts: bool = Field(default=True, description="Include charts in report")
    include_details: bool = Field(default=True, description="Include detailed breakdowns")

    model_config = ConfigDict(
        json_schema_extra={
            "example": {
                "report_type": "portfolio_summary",
                "format": "html",
                "include_charts": True,
            }
        }
    )


class ReportJobResponse(BaseModel):
    """Report job status response."""

    job_id: str
    report_type: str
    format: str
    status: str
    created_at: str
    completed_at: str | None = None
    file_size: int | None = None
    error: str | None = None


# ── SDLC (sdlc.py) ─────────────────────────────────────────────────────────


class SDLCRunRequest(BaseModel):
    task: str = Field(..., min_length=3, max_length=10_000, description="Task description")
    dry_run: bool = Field(False, description="Plan only — no commits or deploys")
    agent: str | None = Field(None, description="Run a single named agent instead of full pipeline")


class SDLCRunResponse(BaseModel):
    run_id: str
    status: str
    message: str


class SDLCAgentImproveResponse(BaseModel):
    agents_updated: list[str]
    skipped_reason: str


# ── Audit Reports ───────────────────────────────────────────────────────────


class SDLCAuditFinding(BaseModel):
    """A single audit finding with deterministic ID for delta tracking."""

    id: str
    category: str
    severity: str
    file: str
    line: int | None = None
    description: str
    suggestion: str = ""


class SDLCAuditReportSummary(BaseModel):
    """Compact representation for list views."""

    report_id: str
    status: str
    findings_count: int
    triggered_by: str | None = None
    started_at: str
    completed_at: str | None = None


class SDLCAuditDelta(BaseModel):
    """Delta between two consecutive audit reports."""

    new: list[SDLCAuditFinding] = []
    resolved: list[SDLCAuditFinding] = []
    unchanged_count: int = 0


class SDLCAuditReportFull(SDLCAuditReportSummary):
    """Full audit report including findings, delta, and markdown."""

    findings: list[SDLCAuditFinding] = []
    delta_vs_previous: SDLCAuditDelta | None = None
    previous_report_id: str | None = None
    fix_task_run_id: str | None = None
    fix_instructions: str | None = None
    markdown_report: str | None = None
    error_message: str | None = None


class SDLCAuditFixRequest(BaseModel):
    """Request to trigger SDLC agents to fix audit findings."""

    report_id: str = Field(..., description="Which audit report's findings to fix")
    instructions: str = Field(
        "", max_length=5000, description="Custom instructions for SDLC agents"
    )
    dry_run: bool = Field(True, description="Plan-only mode — no commits or deploys")


class SDLCAuditFixResponse(BaseModel):
    """Response after triggering fix pipeline."""

    task_id: str
    status: str
    message: str


# ── Search (search.py) ──────────────────────────────────────────────────────


class SearchResultItem(BaseModel):
    """A single search result."""

    type: str  # "ticker", "strategy", "page"
    title: str
    subtitle: str | None = None
    href: str
    icon: str | None = None

    model_config = ConfigDict(extra="forbid")


class UnifiedSearchResponse(BaseModel):
    query: str
    tickers: list[SearchResultItem] = []
    strategies: list[SearchResultItem] = []
    pages: list[SearchResultItem] = []

    model_config = ConfigDict(extra="forbid")


# ── Signals (signals.py) ────────────────────────────────────────────────────


class SignalCreateRequest(BaseModel):
    ticker: str = Field(..., max_length=20)
    action: str = Field(..., max_length=10)
    allocation_pct: float | None = None
    rationale: str | None = None
    strategy_id: int | None = None


class SignalFollowRequest(BaseModel):
    shares_traded: float | None = None
    execution_price: float | None = None


class SignalResponse(BaseModel):
    id: int
    leader_user_id: int
    ticker: str
    action: str
    allocation_pct: float | None
    rationale: str | None
    strategy_id: int | None
    deep_link_token: str
    signal_url: str
    created_at: datetime
    expires_at: datetime
    is_active: bool

    model_config = ConfigDict(from_attributes=True)


class SignalFollowResponse(BaseModel):
    id: int
    signal_id: int
    follower_user_id: int
    shares_traded: float | None
    execution_price: float | None
    created_at: datetime

    model_config = ConfigDict(from_attributes=True)


class ShareLinksResponse(BaseModel):
    whatsapp: str
    telegram: str
    copy_link: str


# ── Strategy Parameters (strategy_params.py) ────────────────────────────────


class PresetCreate(BaseModel):
    """Create a parameter preset."""

    name: str = Field(..., min_length=1, max_length=100)
    description: str | None = Field(None, max_length=500)
    parameter_values: dict = Field(..., description="Complete parameter override values")
    is_default: bool = Field(False, description="Mark as default preset for this strategy")


class PresetUpdate(BaseModel):
    """Update a parameter preset."""

    name: str | None = Field(None, min_length=1, max_length=100)
    description: str | None = Field(None, max_length=500)
    parameter_values: dict | None = Field(None)
    is_default: bool | None = None


class PreviewRequest(BaseModel):
    """Request screening preview with parameter overrides."""

    parameter_overrides: dict = Field(
        ...,
        description="Parameter values to use for screening preview",
    )


# ── Tax Harvesting (tax_harvesting.py) ──────────────────────────────────────


class TaxBracketEnum(StrEnum):
    bracket_0 = "0"
    bracket_15 = "15"
    bracket_20 = "20"


class TaxLotInput(BaseModel):
    """Input for a tax lot."""

    lot_id: str = Field(..., min_length=1)
    symbol: str = Field(..., min_length=1, max_length=10)
    shares: float = Field(..., gt=0)
    cost_basis: float = Field(..., gt=0)
    purchase_date: datetime
    current_price: float = Field(..., gt=0)


class IdentifyOpportunitiesRequest(BaseModel):
    """Request to identify harvesting opportunities."""

    tax_lots: list[TaxLotInput]
    tax_bracket: TaxBracketEnum = TaxBracketEnum.bracket_15
    min_loss_threshold: float = Field(default=100.0, ge=0)
    exclude_long_term: bool = False


class RecordHarvestRequest(BaseModel):
    """Request to record a harvest transaction."""

    symbol: str = Field(..., min_length=1, max_length=10)
    shares_sold: float = Field(..., gt=0)
    loss_amount: float = Field(..., gt=0)
    sale_date: datetime | None = None


class CheckWashSaleRequest(BaseModel):
    """Request to check wash sale violation."""

    symbol: str = Field(..., min_length=1, max_length=10)
    purchase_date: datetime | None = None


class YearEndStrategyRequest(BaseModel):
    """Request for year-end strategy calculation."""

    tax_lots: list[TaxLotInput]
    realized_gains: float = Field(..., ge=0, description="Already realized capital gains this year")
    tax_bracket: TaxBracketEnum = TaxBracketEnum.bracket_15
