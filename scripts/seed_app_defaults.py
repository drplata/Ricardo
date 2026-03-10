"""
Seed remaining configuration tables: ai_provider_config, system_settings,
announcement_banners, and system_alerts.

Usage:
    python -m scripts.seed_app_defaults
"""

import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from src.database.admin_models import AnnouncementBanner, SystemAlertModel
from src.database.ai_models import AIProvider, AIProviderConfig
from src.database.connection import get_db_session
from src.database.models import SystemSetting

logging.basicConfig(level=logging.INFO, format="%(levelname)s: %(message)s")
logger = logging.getLogger(__name__)


# ============================================================================
# AI Provider Config — global defaults
# ============================================================================

AI_PROVIDER_CONFIG_SEED = [
    {
        "scope": "app",
        "user_id": None,
        "primary_provider": AIProvider.GEMINI,
        "fallback_provider": AIProvider.CLAUDE,
        "fallback_enabled": True,
        "max_tokens": 4000,
        "temperature": 0.7,
    },
    {
        "scope": "analysis",
        "user_id": None,
        "primary_provider": AIProvider.GEMINI,
        "fallback_provider": AIProvider.CLAUDE,
        "fallback_enabled": True,
        "max_tokens": 8000,
        "temperature": 0.3,
    },
    {
        "scope": "chat",
        "user_id": None,
        "primary_provider": AIProvider.GEMINI,
        "fallback_provider": AIProvider.GROK,
        "fallback_enabled": True,
        "max_tokens": 2000,
        "temperature": 0.8,
    },
]


# ============================================================================
# System Settings — runtime configuration
# (key, category, value, value_type, description, is_sensitive, is_editable)
# ============================================================================

SYSTEM_SETTINGS_SEED: list[tuple[str, str, str, str, str, bool, bool]] = [
    # ── General ────────────────────────────────────────────────────────
    (
        "app_name",
        "general",
        "Strategy Investor",
        "string",
        "Application display name",
        False,
        True,
    ),
    (
        "app_version",
        "general",
        "7.0.0",
        "string",
        "Current application version",
        False,
        False,
    ),
    (
        "support_email",
        "general",
        "support@strategyinvestor.com",
        "string",
        "Support contact email",
        False,
        True,
    ),
    (
        "default_currency",
        "general",
        "USD",
        "string",
        "Default display currency",
        False,
        True,
    ),
    (
        "default_language",
        "general",
        "en",
        "string",
        "Default UI language",
        False,
        True,
    ),
    (
        "terms_of_service_url",
        "general",
        "https://strategyinvestor.com/terms",
        "string",
        "Terms of service URL",
        False,
        True,
    ),
    (
        "privacy_policy_url",
        "general",
        "https://strategyinvestor.com/privacy",
        "string",
        "Privacy policy URL",
        False,
        True,
    ),
    # ── Security ───────────────────────────────────────────────────────
    (
        "min_password_length",
        "security",
        "8",
        "int",
        "Minimum password characters",
        False,
        True,
    ),
    (
        "max_login_attempts",
        "security",
        "5",
        "int",
        "Failed attempts before lockout",
        False,
        True,
    ),
    (
        "lockout_duration_minutes",
        "security",
        "30",
        "int",
        "Account lockout period after max failures",
        False,
        True,
    ),
    (
        "jwt_access_expire_minutes",
        "security",
        "60",
        "int",
        "JWT access token lifetime",
        True,
        True,
    ),
    (
        "jwt_refresh_expire_days",
        "security",
        "30",
        "int",
        "JWT refresh token lifetime",
        True,
        True,
    ),
    (
        "require_2fa_admin",
        "security",
        "true",
        "bool",
        "Require 2FA for admin accounts",
        False,
        False,
    ),
    (
        "session_timeout_minutes",
        "security",
        "1440",
        "int",
        "Session TTL (24 hours)",
        False,
        True,
    ),
    # ── Trading ────────────────────────────────────────────────────────
    (
        "market_open_time",
        "trading",
        "09:30",
        "string",
        "US market open (Eastern)",
        False,
        False,
    ),
    (
        "market_close_time",
        "trading",
        "16:00",
        "string",
        "US market close (Eastern)",
        False,
        False,
    ),
    (
        "max_order_value_usd",
        "trading",
        "1000000",
        "float",
        "Maximum single order value",
        False,
        True,
    ),
    (
        "min_order_value_usd",
        "trading",
        "1",
        "float",
        "Minimum single order value",
        False,
        True,
    ),
    (
        "default_paper_balance",
        "trading",
        "100000",
        "float",
        "Default paper-trading starting balance",
        False,
        True,
    ),
    (
        "max_portfolios_per_user",
        "trading",
        "10",
        "int",
        "Maximum portfolios a user can create",
        False,
        True,
    ),
    (
        "max_watchlists_per_user",
        "trading",
        "20",
        "int",
        "Maximum watchlists per user",
        False,
        True,
    ),
    # ── UI ─────────────────────────────────────────────────────────────
    (
        "default_theme",
        "ui",
        "dark",
        "string",
        "Default colour theme (dark / light)",
        False,
        True,
    ),
    (
        "items_per_page",
        "ui",
        "25",
        "int",
        "Default pagination size",
        False,
        True,
    ),
    (
        "chart_default_period",
        "ui",
        "1Y",
        "string",
        "Default chart period (1D/1W/1M/3M/6M/1Y/5Y)",
        False,
        True,
    ),
    (
        "show_beta_badge",
        "ui",
        "false",
        "bool",
        "Display beta badge on experimental features",
        False,
        True,
    ),
]


# ============================================================================
# Announcement Banners
# ============================================================================

ANNOUNCEMENT_BANNERS_SEED = [
    {
        "message": (
            "🚀 Welcome to Strategy Investor! "
            "Explore 87 investment strategies, AI-powered analysis, "
            "and real-time market data."
        ),
        "banner_type": "info",
        "link_url": "/strategies",
        "link_text": "Browse Strategies",
        "is_active": True,
        "created_by": "system",
    },
]


# ============================================================================
# System Alerts
# ============================================================================

SYSTEM_ALERTS_SEED = [
    {
        "title": "Platform Launched",
        "message": (
            "Strategy Investor v7.0 is live. "
            "All systems operational — 4 data providers, 3 AI providers, "
            "87 strategies, and real-time market data are fully active."
        ),
        "severity": "info",
        "is_active": True,
        "created_by": "system",
        "target_users": None,
    },
]


# ============================================================================
# Seed function
# ============================================================================


def seed_app_defaults() -> None:
    """Idempotent seed for ai_provider_config, system_settings, banners, alerts."""
    with get_db_session() as db:
        # ── ai_provider_config ──
        existing_scopes = {
            r[0] for r in db.query(AIProviderConfig.scope).filter_by(user_id=None).all()
        }
        ai_created = 0
        for cfg in AI_PROVIDER_CONFIG_SEED:
            if cfg["scope"] in existing_scopes:
                continue
            db.add(AIProviderConfig(**cfg))
            ai_created += 1
        db.commit()
        logger.info(
            "ai_provider_config: %d created, %d already existed",
            ai_created,
            len(AI_PROVIDER_CONFIG_SEED) - ai_created,
        )

        # ── system_settings ──
        existing_keys = {r[0] for r in db.query(SystemSetting.key).all()}
        ss_created = 0
        for key, category, value, value_type, desc, sensitive, editable in SYSTEM_SETTINGS_SEED:
            if key in existing_keys:
                continue
            db.add(
                SystemSetting(
                    key=key,
                    category=category,
                    value=value,
                    value_type=value_type,
                    description=desc,
                    is_sensitive=sensitive,
                    is_editable=editable,
                )
            )
            ss_created += 1
        db.commit()
        logger.info(
            "system_settings: %d created, %d already existed",
            ss_created,
            len(SYSTEM_SETTINGS_SEED) - ss_created,
        )

        # ── announcement_banners ──
        existing_banners = db.query(AnnouncementBanner).count()
        ab_created = 0
        if existing_banners == 0:
            for banner in ANNOUNCEMENT_BANNERS_SEED:
                db.add(AnnouncementBanner(**banner))
                ab_created += 1
            db.commit()
        logger.info(
            "announcement_banners: %d created, %d already existed",
            ab_created,
            existing_banners,
        )

        # ── system_alerts ──
        existing_alerts = db.query(SystemAlertModel).count()
        sa_created = 0
        if existing_alerts == 0:
            for alert in SYSTEM_ALERTS_SEED:
                db.add(SystemAlertModel(**alert))
                sa_created += 1
            db.commit()
        logger.info(
            "system_alerts: %d created, %d already existed",
            sa_created,
            existing_alerts,
        )

    logger.info("✅ App defaults seeded successfully")


if __name__ == "__main__":
    seed_app_defaults()
