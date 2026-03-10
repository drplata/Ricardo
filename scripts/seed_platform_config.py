"""
Seed Platform Configuration & System Config

Populates the platform_config and system_config tables with sensible
production defaults: feature flags, integration toggles, UI settings,
and core system parameters.

Usage:
    python -m scripts.seed_platform_config
"""

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.database.admin_models import PlatformConfig
from src.database.connection import get_db_session
from src.database.models import SystemConfig

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)

# ============================================================================
# Platform Config (key, value, category, description)
# ============================================================================

PLATFORM_CONFIG_SEED: list[tuple[str, str, str, str]] = [
    # ── Feature flags ──────────────────────────────────────────────────
    ("enable_paper_trading", "true", "feature_flag", "Allow users to paper-trade"),
    ("enable_live_trading", "true", "feature_flag", "Allow real brokerage trading"),
    ("enable_crypto", "true", "feature_flag", "Show crypto analysis features"),
    ("enable_options", "true", "feature_flag", "Show options analysis features"),
    ("enable_ai_analysis", "true", "feature_flag", "Enable AI-powered stock analysis"),
    ("enable_backtesting", "true", "feature_flag", "Enable strategy backtesting"),
    ("enable_custom_strategies", "true", "feature_flag", "Allow user-created strategies"),
    ("enable_social_features", "false", "feature_flag", "Social sharing & leaderboards"),
    ("maintenance_mode", "false", "feature_flag", "Put entire app in maintenance mode"),
    ("enable_data_export", "true", "feature_flag", "Allow CSV/Excel/PDF data exports"),
    ("enable_notifications", "true", "feature_flag", "Push and in-app notifications"),
    ("enable_affiliate_links", "true", "feature_flag", "Show book recommendation affiliate links"),
    # ── System ─────────────────────────────────────────────────────────
    ("max_portfolios_per_user", "10", "system", "Max portfolios a single user can create"),
    ("max_watchlists_per_user", "20", "system", "Max watchlists per user"),
    ("max_custom_strategies_per_user", "5", "system", "Max custom strategies per user"),
    ("session_timeout_minutes", "1440", "system", "Session TTL in minutes (24 h)"),
    ("default_currency", "USD", "system", "Default display currency"),
    ("default_market", "US", "system", "Default market for stock search"),
    ("alignment_cache_ttl_hours", "24", "system", "Hours before alignment data is stale"),
    ("fundamental_cache_ttl_hours", "168", "system", "Hours before fundamental data is stale (7d)"),
    ("max_api_requests_per_minute", "60", "system", "Rate limit per user per minute"),
    ("free_tier_daily_credits", "50", "system", "Daily compute credits for free-tier users"),
    # ── Integration ────────────────────────────────────────────────────
    ("fmp_enabled", "true", "integration", "Financial Modeling Prep provider active"),
    ("polygon_enabled", "true", "integration", "Polygon.io (Massive) provider active"),
    ("tiingo_enabled", "true", "integration", "Tiingo provider active"),
    ("yfinance_enabled", "true", "integration", "yfinance provider active"),
    ("snaptrade_enabled", "true", "integration", "SnapTrade broker aggregator active"),
    ("stripe_enabled", "true", "integration", "Stripe billing active"),
    ("sendgrid_enabled", "true", "integration", "SendGrid email delivery active"),
    # ── UI ─────────────────────────────────────────────────────────────
    ("default_theme", "dark", "ui", "Default colour theme (dark / light)"),
    ("items_per_page", "25", "ui", "Default pagination size"),
    ("chart_default_period", "1Y", "ui", "Default chart period (1D/1W/1M/3M/6M/1Y/5Y)"),
    ("show_beta_features", "false", "ui", "Display features flagged as beta"),
    ("default_language", "en", "ui", "Default UI language"),
]

# ============================================================================
# System Config (key, value, description)
# ============================================================================

SYSTEM_CONFIG_SEED: list[tuple[str, str | None, str | None]] = [
    ("app_name", "Strategy Investor", "Application display name"),
    ("app_version", "7.0.0", "Current application version"),
    ("support_email", "support@strategyinvestor.com", "Support contact email"),
    ("terms_url", "https://strategyinvestor.com/terms", "Terms of service URL"),
    ("privacy_url", "https://strategyinvestor.com/privacy", "Privacy policy URL"),
    ("min_password_length", "8", "Minimum password character count"),
    ("max_login_attempts", "5", "Failed login attempts before lockout"),
    ("lockout_duration_minutes", "30", "Account lockout period after max failures"),
    ("jwt_access_token_expire_minutes", "60", "JWT access token lifetime"),
    ("jwt_refresh_token_expire_days", "30", "JWT refresh token lifetime"),
    ("market_open_time", "09:30", "US market open (ET)"),
    ("market_close_time", "16:00", "US market close (ET)"),
    ("max_order_value_usd", "1000000", "Max single order value in USD"),
    ("min_order_value_usd", "1", "Min single order value in USD"),
    ("data_retention_days", "365", "How long to keep historical data"),
    ("audit_log_retention_days", "730", "How long to keep audit logs (2 years)"),
]


# ============================================================================
# Seed function
# ============================================================================


def seed_platform_config() -> None:
    """Idempotent seed for platform_config and system_config tables."""
    with get_db_session() as db:
        # ── platform_config ──
        existing_keys = {r[0] for r in db.query(PlatformConfig.key).all()}
        pc_created = 0
        for key, value, category, description in PLATFORM_CONFIG_SEED:
            if key in existing_keys:
                continue
            db.add(
                PlatformConfig(
                    key=key,
                    value=value,
                    category=category,
                    description=description,
                )
            )
            pc_created += 1
        db.commit()
        logger.info(
            "platform_config: %d created, %d already existed",
            pc_created,
            len(PLATFORM_CONFIG_SEED) - pc_created,
        )

        # ── system_config ──
        existing_keys = {r[0] for r in db.query(SystemConfig.key).all()}
        sc_created = 0
        for key, value, description in SYSTEM_CONFIG_SEED:
            if key in existing_keys:
                continue
            db.add(SystemConfig(key=key, value=value, description=description))
            sc_created += 1
        db.commit()
        logger.info(
            "system_config: %d created, %d already existed",
            sc_created,
            len(SYSTEM_CONFIG_SEED) - sc_created,
        )

    logger.info("✅ Platform & system config seeded successfully")


if __name__ == "__main__":
    seed_platform_config()
