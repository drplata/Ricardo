# File: /robo-advisor/robo-advisor/src/config/settings.py

import os
import sys
import warnings
from pathlib import Path

# Load .env file from project root
from dotenv import load_dotenv

from src.config.constants import DCF_DISCOUNT_RATE as _DCF_DISCOUNT_RATE
from src.config.constants import DEFAULT_WACC as _DEFAULT_WACC

# Application version — single source of truth
APP_VERSION = "7.1.0"

# Find the project root (where .env file is located)
_current_file = Path(__file__).resolve()
_project_root = _current_file.parent.parent.parent  # src/config/settings.py -> project root
_env_file = _project_root / ".env"

if _env_file.exists():
    load_dotenv(_env_file)
else:
    # Try alternative locations
    load_dotenv()  # Load from current working directory


def _validate_production_security():
    """
    Validate critical security settings in production.

    Raises:
        SystemExit: If critical security settings are missing in production
    """
    environment = os.getenv("ENVIRONMENT", "development").lower()

    if environment in ("production", "prod", "staging"):
        jwt_secret = os.getenv("JWT_SECRET_KEY", "")

        # Check DATABASE_URL is not SQLite in production
        db_url = os.getenv("DATABASE_URL", "")
        if not db_url or db_url.startswith("sqlite"):
            print("\n" + "=" * 60, file=sys.stderr)
            print("🚨 CRITICAL CONFIGURATION ERROR 🚨", file=sys.stderr)
            print("=" * 60, file=sys.stderr)
            print("DATABASE_URL is missing or set to SQLite!", file=sys.stderr)
            print(f"Current value: {db_url!r}", file=sys.stderr)
            print("\nProduction requires PostgreSQL. Set:", file=sys.stderr)
            print("  DATABASE_URL=postgresql://user:pass@host:5432/dbname", file=sys.stderr)
            print("=" * 60 + "\n", file=sys.stderr)
            sys.exit(1)

        # Check JWT secret is set and strong enough
        if not jwt_secret:
            print("\n" + "=" * 60, file=sys.stderr)
            print("🚨 CRITICAL SECURITY ERROR 🚨", file=sys.stderr)
            print("=" * 60, file=sys.stderr)
            print("JWT_SECRET_KEY is not configured for production!", file=sys.stderr)
            print("\nGenerate a secure key with:", file=sys.stderr)
            print("  python -c 'import secrets; print(secrets.token_hex(32))'", file=sys.stderr)
            print("\nThen set it in your environment:", file=sys.stderr)
            print("  export JWT_SECRET_KEY=<your-generated-key>", file=sys.stderr)
            print("=" * 60 + "\n", file=sys.stderr)
            sys.exit(1)

        if len(jwt_secret) < 32:
            warnings.warn(
                "JWT_SECRET_KEY is less than 32 characters. "
                "Consider using a longer key for production security.",
                UserWarning,
            )

        # Warn about other missing production configs
        if not os.getenv("STRIPE_API_KEY"):
            warnings.warn(
                "STRIPE_API_KEY not configured. Payment features will be disabled.", UserWarning
            )


# Run validation on import (only affects production)
_validate_production_security()


class Config:
    # Environment Configuration
    DEBUG = os.getenv("DEBUG", "false").lower() == "true"
    ENVIRONMENT = os.getenv("ENVIRONMENT", "development")  # 'development', 'staging', 'production'

    # API Keys (legacy — yfinance is open-source and requires no key)
    YFINANCE_API_KEY = os.getenv("YFINANCE_API_KEY", "")
    HF_TOKEN = os.getenv("HF_TOKEN", "")  # Hugging Face API token

    # Claude AI Configuration (Anthropic)
    ANTHROPIC_API_KEY = os.getenv("ANTHROPIC_API_KEY", "")
    CLAUDE_MODEL = os.getenv("CLAUDE_MODEL", "claude-sonnet-4-20250514")

    # Grok AI Configuration (xAI)
    GROK_API_KEY = os.getenv("GROK_API_KEY", "")
    GROK_MODEL = os.getenv("GROK_MODEL", "grok-2-latest")

    # Google Gemini AI Configuration (Primary)
    GEMINI_API_KEY = os.getenv("GEMINI_API_KEY", "")
    GEMINI_MODEL = os.getenv("GEMINI_MODEL", "gemini-2.0-flash")
    GEMINI_TIMEOUT = int(os.getenv("GEMINI_TIMEOUT", "120"))
    GEMINI_MAX_RPM = int(os.getenv("GEMINI_MAX_RPM", "60"))

    # Data Provider API Keys (Polygon / Tiingo / FMP / FRED)
    FMP_API_KEY = os.getenv("FMP_API_KEY", "")
    FMP_STABLE_URL = os.getenv("FMP_STABLE_URL", "https://financialmodelingprep.com/stable")
    FMP_V3_URL = os.getenv("FMP_V3_URL", "https://financialmodelingprep.com/api/v3")
    FMP_V4_URL = os.getenv("FMP_V4_URL", "https://financialmodelingprep.com/api/v4")
    POLYGON_API_KEY = os.getenv("POLYGON_API_KEY", "")
    TIINGO_API_TOKEN = os.getenv("TIINGO_API_TOKEN", "")
    FRED_API_KEY = os.getenv("FRED_API_KEY", "")

    # AI Provider Configuration
    # Provider priority chain: comma-separated (e.g., "gemini,claude,grok")
    LLM_PROVIDER_PRIORITY = os.getenv("LLM_PROVIDER_PRIORITY", "gemini,claude,grok")
    DEFAULT_AI_PROVIDER = os.getenv("DEFAULT_AI_PROVIDER", "gemini")  # Primary provider
    AI_FALLBACK_ENABLED = os.getenv("AI_FALLBACK_ENABLED", "true").lower() == "true"
    AI_RESPONSE_STORAGE_ENABLED = os.getenv("AI_RESPONSE_STORAGE_ENABLED", "true").lower() == "true"

    # LLM Cache Configuration
    LLM_CACHE_ENABLED = os.getenv("LLM_CACHE_ENABLED", "true").lower() == "true"
    LLM_CACHE_DEFAULT_TTL = int(os.getenv("LLM_CACHE_DEFAULT_TTL", "86400"))  # 24h
    LLM_CIRCUIT_BREAKER_THRESHOLD = int(os.getenv("LLM_CIRCUIT_BREAKER_THRESHOLD", "3"))
    LLM_CIRCUIT_BREAKER_RESET_SECONDS = int(os.getenv("LLM_CIRCUIT_BREAKER_RESET_SECONDS", "60"))

    # SnapTrade Broker Integration
    SNAPTRADE_CLIENT_ID = os.getenv("SNAPTRADE_CLIENT_ID", "")
    SNAPTRADE_CONSUMER_KEY = os.getenv("SNAPTRADE_CONSUMER_KEY", "")
    SNAPTRADE_REDIRECT_URI = os.getenv(
        "SNAPTRADE_REDIRECT_URI", "https://strategy-investor.com/broker/callback/"
    )

    # Broker credential encryption (Fernet)
    BROKER_ENCRYPTION_KEY = os.getenv("BROKER_ENCRYPTION_KEY", "")

    # Paper Trading Configuration
    PAPER_TRADING_DEFAULT_BALANCE = int(os.getenv("PAPER_TRADING_DEFAULT_BALANCE", "100000"))
    PAPER_TRADING_ENFORCE_MARKET_HOURS = (
        os.getenv("PAPER_TRADING_ENFORCE_MARKET_HOURS", "false").lower() == "true"
    )
    BROKER_PRIORITY = os.getenv("BROKER_PRIORITY", "snaptrade,paper")

    # Live Trading Configuration
    LIVE_TRADING_ENABLED = os.getenv("LIVE_TRADING_ENABLED", "false").lower() == "true"
    SHOW_PRODUCTION_WARNINGS = os.getenv("SHOW_PRODUCTION_WARNINGS", "true").lower() == "true"

    # Compliance Configuration (SEC, FINRA, MiFID II for non-custodial advisor)
    COMPLIANCE_MODE = os.getenv("COMPLIANCE_MODE", "standard")  # 'standard', 'strict'
    AUDIT_LOG_RETENTION_DAYS = int(
        os.getenv("AUDIT_LOG_RETENTION_DAYS", "2555")
    )  # 7 years for FINRA
    REQUIRE_SUITABILITY_CHECK = os.getenv("REQUIRE_SUITABILITY_CHECK", "true").lower() == "true"
    MAX_RECOMMENDATION_AGE_HOURS = int(os.getenv("MAX_RECOMMENDATION_AGE_HOURS", "24"))

    # AI Ops Notifications
    SMTP_HOST = os.getenv("SMTP_HOST", "smtp.gmail.com")
    SMTP_PORT = int(os.getenv("SMTP_PORT", "587"))
    SMTP_USER = os.getenv("SMTP_USER", "")
    SMTP_PASSWORD = os.getenv("SMTP_PASSWORD", "")
    NOTIFICATION_EMAIL_FROM = os.getenv("NOTIFICATION_EMAIL_FROM", "")
    ADMIN_NOTIFICATION_EMAILS = os.getenv("ADMIN_NOTIFICATION_EMAILS", "")  # Comma-separated

    # LLM Configuration
    LLM_MODEL = os.getenv("LLM_MODEL", "deepseek-ai/DeepSeek-V3-0324")  # Default LLM model

    # Database Configuration
    DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///robo_advisor.db")

    # Redis Configuration
    REDIS_URL = os.getenv("REDIS_URL", "redis://localhost:6379/0")

    # Security Configuration
    JWT_SECRET_KEY = os.getenv("JWT_SECRET_KEY", "")
    CORS_ORIGINS = os.getenv("CORS_ORIGINS", "")  # Comma-separated allowed origins

    # Logging Configuration
    LOG_LEVEL = os.getenv("LOG_LEVEL", "INFO")

    # Financial Analysis Settings (sourced from constants.py)
    DEFAULT_WACC = _DEFAULT_WACC  # Weighted Average Cost of Capital
    DEFAULT_GROWTH_RATE = 0.05  # Default growth rate for projections
    MAX_TICKERS = 10  # Maximum number of tickers to analyze
    RISK_TOLERANCE_THRESHOLD = 0.7  # Threshold for risk tolerance

    # Valuation Model Settings (sourced from constants.py)
    DCF_DISCOUNT_RATE = _DCF_DISCOUNT_RATE  # Default discount rate for DCF
    DDM_GROWTH_RATE = 0.03  # Default growth rate for DDM
    COMPARABLE_PE_RATIO = 15.0  # Default P/E ratio for comparable analysis

    # Sentiment Analysis Settings
    SENTIMENT_THRESHOLD = 0.1  # Minimum sentiment score to consider positive

    # Other Constants
    ASSET_UNIVERSE = os.getenv("ASSET_UNIVERSE", "SP100")  # Default asset universe
    MOCK_MODE = os.getenv("MOCK_MODE", "False") == "True"  # Enable mock data mode for testing

    # Stripe Payment Configuration
    STRIPE_API_KEY = os.getenv("STRIPE_API_KEY", "")  # Stripe secret key (sk_...)
    STRIPE_PUBLISHABLE_KEY = os.getenv(
        "STRIPE_PUBLISHABLE_KEY", ""
    )  # Stripe publishable key (pk_...)
    STRIPE_WEBHOOK_SECRET = os.getenv(
        "STRIPE_WEBHOOK_SECRET", ""
    )  # Webhook endpoint secret (whsec_...)

    # Billing Configuration
    SUBSCRIPTION_TRIAL_DAYS = int(os.getenv("SUBSCRIPTION_TRIAL_DAYS", "7"))
    CREDIT_RATE_PER_DOLLAR_PROFIT = float(
        os.getenv("CREDIT_RATE_PER_DOLLAR_PROFIT", "0.10")
    )  # $1 credit per $10 profit
    MIN_CREDIT_WARNING_THRESHOLD = float(os.getenv("MIN_CREDIT_WARNING_THRESHOLD", "5.0"))

    # ── SDLC Agentic System ────────────────────────────────────────────────
    # Master switch — must be 'true' before any pipeline runs
    SDLC_ENABLED = os.getenv("SDLC_ENABLED", "false").lower() == "true"
    # Dedicated Anthropic API key for SDLC (falls back to ANTHROPIC_API_KEY)
    SDLC_ANTHROPIC_API_KEY = os.getenv("SDLC_ANTHROPIC_API_KEY", os.getenv("ANTHROPIC_API_KEY", ""))
    # Model IDs
    SDLC_OPUS_MODEL = os.getenv("SDLC_OPUS_MODEL", "claude-opus-4-6")
    SDLC_SONNET_MODEL = os.getenv("SDLC_SONNET_MODEL", "claude-sonnet-4-6")
    # Sonnet token budget: 40% of 200K context window
    SDLC_SONNET_TOKEN_BUDGET = int(os.getenv("SDLC_SONNET_TOKEN_BUDGET", "80000"))
    # GitHub webhook secret (HMAC-SHA256)
    SDLC_GITHUB_WEBHOOK_SECRET = os.getenv("SDLC_GITHUB_WEBHOOK_SECRET", "")
    # GitHub PAT for creating issues and commenting
    SDLC_GITHUB_TOKEN = os.getenv("SDLC_GITHUB_TOKEN", "")
    # Sentry: auto-fix enabled guard (default off — safe default)
    SDLC_SENTRY_AUTO_FIX_ENABLED = (
        os.getenv("SDLC_SENTRY_AUTO_FIX_ENABLED", "false").lower() == "true"
    )
    # Sentry webhook secret (optional — unsigned allowed in non-prod)
    SDLC_SENTRY_WEBHOOK_SECRET = os.getenv("SDLC_SENTRY_WEBHOOK_SECRET", "")
    # Absolute path to the git repo on the local or deploy host
    SDLC_GIT_REPO_PATH = os.getenv("SDLC_GIT_REPO_PATH", str(Path(__file__).parent.parent.parent))
    # Production deploy host (SSH)
    SDLC_DEPLOY_HOST = os.getenv("SDLC_DEPLOY_HOST", "strategy-investor.com")
    # Path to SSH private key for deploy host access
    SDLC_DEPLOY_SSH_KEY_PATH = os.getenv("SDLC_DEPLOY_SSH_KEY_PATH", "~/.ssh/id_ed25519")
    # Health check URL polled by MonitoringAgent
    SDLC_HEALTHCHECK_URL = os.getenv(
        "SDLC_HEALTHCHECK_URL", "https://api.strategy-investor.com/api/health"
    )
    # Cost cap per pipeline run in USD — raises BudgetExceededError if exceeded
    SDLC_MAX_COST_PER_RUN_USD = float(os.getenv("SDLC_MAX_COST_PER_RUN_USD", "10.0"))
    # Pattern detection: how many memories must share type+tags to trigger alert
    SDLC_MEMORY_PATTERN_THRESHOLD = int(os.getenv("SDLC_MEMORY_PATTERN_THRESHOLD", "3"))
    # Weekly relevance decay multiplier applied to memories older than 30 days
    SDLC_MEMORY_RELEVANCE_DECAY_RATE = float(os.getenv("SDLC_MEMORY_RELEVANCE_DECAY_RATE", "0.95"))
    # Minimum agent quality score before re-invocation is triggered
    SDLC_AGENT_MIN_QUALITY_SCORE = int(os.getenv("SDLC_AGENT_MIN_QUALITY_SCORE", "7"))

    # Deploy webhook token — CI sends this to trigger pull-based deploys
    DEPLOY_WEBHOOK_TOKEN = os.getenv("DEPLOY_WEBHOOK_TOKEN", "")


# Load configuration
config = Config()


class Settings:
    """
    Settings class for dependency injection.

    Provides a structured way to access configuration values.
    """

    def __init__(self):
        self._config = config

    # Database
    @property
    def database_url(self) -> str:
        return self._config.DATABASE_URL

    # Stripe
    @property
    def stripe_api_key(self) -> str:
        return self._config.STRIPE_API_KEY

    @property
    def stripe_publishable_key(self) -> str:
        return self._config.STRIPE_PUBLISHABLE_KEY

    @property
    def stripe_webhook_secret(self) -> str:
        return self._config.STRIPE_WEBHOOK_SECRET

    # Claude AI
    @property
    def anthropic_api_key(self) -> str:
        return self._config.ANTHROPIC_API_KEY

    @property
    def claude_model(self) -> str:
        return self._config.CLAUDE_MODEL

    # Grok AI
    @property
    def grok_api_key(self) -> str:
        return self._config.GROK_API_KEY

    @property
    def grok_model(self) -> str:
        return self._config.GROK_MODEL

    # Notifications
    @property
    def smtp_host(self) -> str:
        return self._config.SMTP_HOST

    @property
    def smtp_port(self) -> int:
        return self._config.SMTP_PORT

    @property
    def smtp_user(self) -> str:
        return self._config.SMTP_USER

    @property
    def smtp_password(self) -> str:
        return self._config.SMTP_PASSWORD

    @property
    def notification_email_from(self) -> str:
        return self._config.NOTIFICATION_EMAIL_FROM

    @property
    def admin_notification_emails(self) -> list:
        emails = self._config.ADMIN_NOTIFICATION_EMAILS
        return [e.strip() for e in emails.split(",") if e.strip()]

    # Data Providers (Polygon / Tiingo)
    @property
    def polygon_api_key(self) -> str:
        return self._config.POLYGON_API_KEY

    @property
    def tiingo_api_token(self) -> str:
        return self._config.TIINGO_API_TOKEN

    # Billing
    @property
    def subscription_trial_days(self) -> int:
        return self._config.SUBSCRIPTION_TRIAL_DAYS

    @property
    def credit_rate_per_dollar_profit(self) -> float:
        return self._config.CREDIT_RATE_PER_DOLLAR_PROFIT

    @property
    def min_credit_warning_threshold(self) -> float:
        return self._config.MIN_CREDIT_WARNING_THRESHOLD

    # Gemini AI
    @property
    def gemini_api_key(self) -> str:
        return self._config.GEMINI_API_KEY

    @property
    def gemini_model(self) -> str:
        return self._config.GEMINI_MODEL

    @property
    def gemini_timeout(self) -> int:
        return self._config.GEMINI_TIMEOUT

    # AI Provider
    @property
    def default_ai_provider(self) -> str:
        return self._config.DEFAULT_AI_PROVIDER

    @property
    def llm_provider_priority(self) -> list[str]:
        return [p.strip() for p in self._config.LLM_PROVIDER_PRIORITY.split(",") if p.strip()]

    @property
    def ai_fallback_enabled(self) -> bool:
        return self._config.AI_FALLBACK_ENABLED

    @property
    def ai_response_storage_enabled(self) -> bool:
        return self._config.AI_RESPONSE_STORAGE_ENABLED

    # LLM Cache
    @property
    def llm_cache_enabled(self) -> bool:
        return self._config.LLM_CACHE_ENABLED

    @property
    def llm_cache_default_ttl(self) -> int:
        return self._config.LLM_CACHE_DEFAULT_TTL

    # SnapTrade
    @property
    def snaptrade_client_id(self) -> str:
        return self._config.SNAPTRADE_CLIENT_ID

    @property
    def snaptrade_consumer_key(self) -> str:
        return self._config.SNAPTRADE_CONSUMER_KEY

    # Live Trading
    @property
    def live_trading_enabled(self) -> bool:
        return self._config.LIVE_TRADING_ENABLED

    @property
    def show_production_warnings(self) -> bool:
        return self._config.SHOW_PRODUCTION_WARNINGS

    # Security
    @property
    def jwt_secret_key(self) -> str:
        return self._config.JWT_SECRET_KEY

    @property
    def cors_origins(self) -> str:
        return self._config.CORS_ORIGINS

    # Compliance
    @property
    def compliance_mode(self) -> str:
        return self._config.COMPLIANCE_MODE

    @property
    def audit_log_retention_days(self) -> int:
        return self._config.AUDIT_LOG_RETENTION_DAYS

    @property
    def require_suitability_check(self) -> bool:
        return self._config.REQUIRE_SUITABILITY_CHECK

    @property
    def max_recommendation_age_hours(self) -> int:
        return self._config.MAX_RECOMMENDATION_AGE_HOURS


# Singleton settings instance
_settings: Settings = None


def get_settings() -> Settings:
    """Get the global settings instance."""
    global _settings
    if _settings is None:
        _settings = Settings()
    return _settings
