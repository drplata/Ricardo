"""
AI Response Storage Models

Stores AI provider responses for:
- Audit compliance
- Cost tracking
- Performance analysis
- Debugging
"""

import enum
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    Numeric,
    String,
    Text,
)
from sqlalchemy import Enum as SQLEnum

from src.database.connection import JSONB as JSON
from src.database.connection import Base


def utc_now():
    """Return current UTC time (timezone-aware). Use instead of datetime.utcnow()."""
    return datetime.now(UTC)


class AIProvider(enum.StrEnum):
    """Supported AI providers."""

    GEMINI = "gemini"
    CLAUDE = "claude"
    GROK = "grok"


class AIRequestType(enum.StrEnum):
    """Types of AI requests."""

    ANALYSIS = "analysis"
    CODE_REVIEW = "code_review"
    FEATURE_RECOMMENDATION = "feature_recommendation"
    WEEKLY_SUMMARY = "weekly_summary"
    INCIDENT_EXPLANATION = "incident_explanation"
    CHAT = "chat"
    INVESTMENT_ANALYSIS = "investment_analysis"
    RISK_ASSESSMENT = "risk_assessment"
    NEWS_SIGNAL = "news_signal"
    AI_PROFESSOR = "ai_professor"
    AI_COMMITTEE = "ai_committee"
    SENTIMENT_ANALYSIS = "sentiment_analysis"
    STRATEGY_ALIGNMENT = "strategy_alignment"
    STOCK_VALUATION = "stock_valuation"
    COMPANY_DESCRIPTION = "company_description"
    OTHER = "other"


class ComplianceEventType(enum.StrEnum):
    """Types of compliance events for audit logging."""

    # Authentication
    USER_LOGIN = "user_login"
    USER_LOGOUT = "user_logout"
    LOGIN_FAILED = "login_failed"
    MFA_CHALLENGE = "mfa_challenge"
    PASSWORD_CHANGE = "password_change"

    # Trading
    TRADE_RECOMMENDATION = "trade_recommendation"
    TRADE_EXECUTION = "trade_execution"
    TRADE_CANCELLED = "trade_cancelled"
    ORDER_PLACED = "order_placed"
    ORDER_FILLED = "order_filled"

    # Suitability
    SUITABILITY_ASSESSMENT = "suitability_assessment"
    RISK_PROFILE_UPDATE = "risk_profile_update"

    # Disclosures
    DISCLOSURE_PRESENTED = "disclosure_presented"
    DISCLOSURE_ACKNOWLEDGED = "disclosure_acknowledged"

    # AI Usage
    AI_ANALYSIS_GENERATED = "ai_analysis_generated"
    AI_RECOMMENDATION = "ai_recommendation"

    # Data Access
    DATA_EXPORT = "data_export"
    DATA_ACCESS = "data_access"

    # Settings
    SETTINGS_CHANGE = "settings_change"


class ComplianceCategory(enum.StrEnum):
    """Categories for compliance audit logs."""

    AUTHENTICATION = "authentication"
    TRADING = "trading"
    SUITABILITY = "suitability"
    DISCLOSURE = "disclosure"
    AI_USAGE = "ai_usage"
    DATA_ACCESS = "data_access"
    SETTINGS = "settings"
    SYSTEM = "system"


class AIResponse(Base):
    """
    Stores AI provider responses for compliance and analytics.

    Retention: Per FINRA Rule 4511, maintain for 7 years.
    """

    __tablename__ = "ai_responses"

    response_id = Column(Integer, primary_key=True, autoincrement=True)

    # Provider info
    provider = Column(SQLEnum(AIProvider), nullable=False, index=True)
    model = Column(String(100), nullable=False)

    # Request details
    request_type = Column(SQLEnum(AIRequestType), nullable=False, index=True)
    prompt_hash = Column(String(64), nullable=True)  # SHA-256 of prompt (for dedup)
    prompt_preview = Column(Text, nullable=True)  # First 500 chars for debugging

    # Response
    response_content = Column(Text, nullable=True)
    response_parsed = Column(JSON, nullable=True)  # Structured response if applicable

    # Status
    success = Column(Boolean, default=True, nullable=False)
    error_message = Column(Text, nullable=True)
    was_fallback = Column(Boolean, default=False)  # Used fallback provider
    fallback_reason = Column(String(255), nullable=True)

    # Performance metrics
    latency_ms = Column(Integer, nullable=True)  # Response time in milliseconds

    # Token usage (for cost tracking)
    input_tokens = Column(Integer, nullable=True)
    output_tokens = Column(Integer, nullable=True)
    total_tokens = Column(Integer, nullable=True)
    estimated_cost_usd = Column(Numeric(10, 6), nullable=True)

    # Context
    user_id = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)
    session_id = Column(String(64), nullable=True)

    # Timestamps
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)

    __table_args__ = (
        Index("ix_ai_responses_provider_created", "provider", "created_at"),
        Index("ix_ai_responses_type_created", "request_type", "created_at"),
        Index("ix_ai_responses_user_created", "user_id", "created_at"),
        {"extend_existing": True},
    )

    def __repr__(self):
        return f"<AIResponse(id={self.response_id}, provider={self.provider}, type={self.request_type})>"

    def to_dict(self) -> dict[str, Any]:
        return {
            "response_id": self.response_id,
            "provider": self.provider.value if self.provider else None,
            "model": self.model,
            "request_type": self.request_type.value if self.request_type else None,
            "success": self.success,
            "was_fallback": self.was_fallback,
            "latency_ms": self.latency_ms,
            "total_tokens": self.total_tokens,
            "estimated_cost_usd": self.estimated_cost_usd,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }


class AIProviderConfig(Base):
    """
    Stores AI provider configuration for app and user sessions.

    Allows admin to set app-wide default and users to override per session.
    """

    __tablename__ = "ai_provider_config"

    config_id = Column(Integer, primary_key=True, autoincrement=True)

    # Scope: 'app' for global, or user_id for user-specific
    scope = Column(String(50), default="app", nullable=False)
    user_id = Column(Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=True)

    # Configuration
    primary_provider = Column(SQLEnum(AIProvider), default=AIProvider.GEMINI, nullable=False)
    fallback_provider = Column(SQLEnum(AIProvider), default=AIProvider.CLAUDE, nullable=True)
    fallback_enabled = Column(Boolean, default=True, nullable=False)

    # Per-provider model overrides (nullable → falls back to env/default)
    gemini_model = Column(String(100), nullable=True)
    claude_model = Column(String(100), nullable=True)
    grok_model = Column(String(100), nullable=True)

    # Limits
    max_tokens = Column(Integer, default=4000)
    temperature = Column(Float, default=0.7)

    # Timestamps
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    __table_args__ = (
        Index("ix_ai_provider_config_scope", "scope"),
        Index("ix_ai_provider_config_user", "user_id"),
        {"extend_existing": True},
    )

    def __repr__(self):
        return f"<AIProviderConfig(scope={self.scope}, primary={self.primary_provider})>"


class ComplianceAuditLog(Base):
    """
    Immutable compliance audit log for regulatory requirements.

    FINRA Rule 4511: 7 year retention
    SEC Rule 17a-4: Electronic records preservation
    MiFID II: Transaction reporting and record keeping
    """

    __tablename__ = "compliance_audit_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Event classification
    event_type = Column(SQLEnum(ComplianceEventType), nullable=False, index=True)
    category = Column(SQLEnum(ComplianceCategory), nullable=False, index=True)
    severity = Column(String(20), default="info")  # 'info', 'warning', 'critical'

    # Actor information
    actor_type = Column(String(50), nullable=False)  # 'user', 'system', 'ai'
    actor_id = Column(String(100), nullable=False)

    # Resource affected
    resource_type = Column(String(100), nullable=True)  # 'portfolio', 'order', 'recommendation'
    resource_id = Column(String(100), nullable=True)

    # Event details (JSON)
    details = Column(JSON, nullable=True)

    # Integrity verification (SHA-256 hash)
    integrity_hash = Column(String(64), nullable=True)

    # Regulatory reporting flags
    requires_reporting = Column(Boolean, default=False)
    reported_at = Column(DateTime, nullable=True)

    # Immutable timestamp
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)

    __table_args__ = (
        Index("ix_compliance_audit_event_type", "event_type", "created_at"),
        Index("ix_compliance_audit_actor", "actor_type", "actor_id", "created_at"),
        Index("ix_compliance_audit_category", "category", "created_at"),
        Index("ix_compliance_audit_reporting", "requires_reporting", "reported_at"),
        {"extend_existing": True},
    )

    def __repr__(self):
        return f"<ComplianceAuditLog(id={self.id}, type={self.event_type}, actor={self.actor_id})>"


# =============================================================================
# LLM RESPONSE CACHE (v6.0)
# =============================================================================


class LLMResponseCache(Base):
    """
    Unified cache for all LLM responses across providers.

    Identical queries (same prompt_hash + feature_type + context_hash) are
    served from cache without consuming API credits or tokens.

    Cache TTL varies by feature type (see CACHE_TTL_MAP).
    """

    __tablename__ = "llm_response_cache"

    # Cache TTL defaults by feature type (seconds)
    CACHE_TTL_MAP = {
        "ai_professor": 30 * 86400,  # 30 days
        "ai_committee": 24 * 3600,  # 24 hours
        "sentiment_analysis": 6 * 3600,  # 6 hours
        "news_signal": 3600,  # 1 hour
        "agent_analysis": 12 * 3600,  # 12 hours
        "strategy_alignment": 7 * 86400,  # 7 days
        "stock_valuation": 24 * 3600,  # 24 hours
        "default": 24 * 3600,  # 24 hours fallback
    }

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Cache key components
    prompt_hash = Column(String(64), nullable=False, index=True)  # SHA-256
    feature_type = Column(String(50), nullable=False, index=True)
    context_hash = Column(String(64), nullable=True)  # Hash of additional context

    # Original prompt (for debugging/audit)
    prompt_text = Column(Text, nullable=True)

    # Response
    response_text = Column(Text, nullable=False)
    response_structured = Column(JSON, nullable=True)

    # Provider info
    provider_used = Column(String(20), nullable=False)  # gemini, claude, grok
    model_used = Column(String(100), nullable=False)

    # Metrics
    latency_ms = Column(Integer, nullable=True)
    prompt_tokens = Column(Integer, nullable=True)
    completion_tokens = Column(Integer, nullable=True)
    total_tokens = Column(Integer, nullable=True)
    estimated_cost_usd = Column(Numeric(10, 6), nullable=True)

    # Cache management
    cache_ttl_seconds = Column(Integer, nullable=False, default=86400)
    hit_count = Column(Integer, nullable=False, default=0)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)
    last_accessed_at = Column(DateTime(timezone=True), default=utc_now)

    __table_args__ = (
        Index("ix_llm_cache_lookup", "prompt_hash", "feature_type", "context_hash"),
        Index("ix_llm_cache_expires", "expires_at"),
        {"extend_existing": True},
    )

    def __repr__(self):
        return (
            f"<LLMResponseCache(id={self.id}, feature={self.feature_type}, "
            f"provider={self.provider_used}, hits={self.hit_count})>"
        )

    def to_dict(self) -> dict[str, Any]:
        return {
            "id": self.id,
            "feature_type": self.feature_type,
            "provider_used": self.provider_used,
            "model_used": self.model_used,
            "latency_ms": self.latency_ms,
            "total_tokens": self.total_tokens,
            "estimated_cost_usd": self.estimated_cost_usd,
            "hit_count": self.hit_count,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "expires_at": self.expires_at.isoformat() if self.expires_at else None,
        }


class LLMProviderHealthLog(Base):
    """
    Tracks health of each LLM provider for monitoring and circuit breaker decisions.
    """

    __tablename__ = "llm_provider_health_logs"

    id = Column(Integer, primary_key=True, autoincrement=True)
    provider_name = Column(String(20), nullable=False, index=True)  # gemini, claude, grok
    model = Column(String(100), nullable=True)
    is_success = Column(Boolean, nullable=False)
    latency_ms = Column(Integer, nullable=True)
    error_type = Column(String(50), nullable=True)  # timeout, rate_limit, auth, server_error
    error_message = Column(Text, nullable=True)
    tokens_used = Column(Integer, nullable=True)
    created_at = Column(DateTime(timezone=True), default=utc_now, nullable=False, index=True)

    __table_args__ = (
        Index("ix_llm_health_provider_time", "provider_name", "created_at"),
        {"extend_existing": True},
    )


# =============================================================================
# AI COMPANY DESCRIPTIONS (cached AI-generated summaries)
# =============================================================================


class AICompanyDescription(Base):
    """
    Caches AI-generated company descriptions built from FMP profile,
    SEC 10-K filings, and recent news.

    TTL: 30 days (company fundamentals change slowly).
    Hit count tracks popularity for cache eviction decisions.
    """

    __tablename__ = "ai_company_descriptions"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Lookup key
    ticker = Column(String(20), nullable=False, unique=True, index=True)
    company_name = Column(String(255), nullable=True)

    # AI-generated description
    description = Column(Text, nullable=False)

    # Source data snapshot (JSON) — for audit/debugging
    source_data = Column(JSON, nullable=True)

    # Generation metadata
    ai_provider = Column(String(20), nullable=False)  # gemini, claude, grok
    model_used = Column(String(100), nullable=False)
    prompt_tokens = Column(Integer, nullable=True)
    completion_tokens = Column(Integer, nullable=True)
    estimated_cost_usd = Column(Numeric(10, 6), nullable=True)

    # Cache management
    hit_count = Column(Integer, nullable=False, default=0)
    generated_at = Column(DateTime(timezone=True), default=utc_now, nullable=False)
    expires_at = Column(DateTime(timezone=True), nullable=False, index=True)

    __table_args__ = (
        Index("ix_company_desc_ticker_expires", "ticker", "expires_at"),
        {"extend_existing": True},
    )
