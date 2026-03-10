"""
API Route Modules

Imports all route modules for the FastAPI application.
"""

from src.api.routes.admin import router as admin_router
from src.api.routes.alerts import router as alerts_router
from src.api.routes.analysis import router as analysis_router
from src.api.routes.analytics_advanced import router as analytics_advanced_router
from src.api.routes.api_keys import router as api_keys_router
from src.api.routes.auth import router as auth_router
from src.api.routes.billing import router as billing_router
from src.api.routes.book_recommendations import router as book_recommendations_router
from src.api.routes.broker import router as broker_router
from src.api.routes.calendars import router as calendars_router
from src.api.routes.chat import router as chat_router
from src.api.routes.community import router as community_router
from src.api.routes.compliance import router as compliance_router
from src.api.routes.content import router as content_router
from src.api.routes.crypto import router as crypto_router
from src.api.routes.currency import router as currency_router
from src.api.routes.custom_strategies import router as custom_strategies_router
from src.api.routes.data_export import router as data_export_router
from src.api.routes.deploy import router as deploy_router
from src.api.routes.esg import router as esg_router
from src.api.routes.health import router as health_router
from src.api.routes.i18n import router as i18n_router
from src.api.routes.macro import router as macro_router
from src.api.routes.market import router as market_router
from src.api.routes.market_movers import router as market_movers_router
from src.api.routes.news import router as news_router
from src.api.routes.notifications import router as notifications_router
from src.api.routes.options import router as options_router
from src.api.routes.portfolios import router as portfolios_router
from src.api.routes.positions import router as positions_router
from src.api.routes.reports import router as reports_router
from src.api.routes.rl_models import router as rl_models_router
from src.api.routes.robo_advisor import router as robo_advisor_router
from src.api.routes.sdlc import router as sdlc_router
from src.api.routes.sec_edgar import router as sec_edgar_router
from src.api.routes.signal_distribution import router as signal_distribution_router
from src.api.routes.signals import router as signals_router
from src.api.routes.snaptrade_webhook import router as snaptrade_webhook_router
from src.api.routes.stock_compare import router as stock_compare_router
from src.api.routes.strategies import router as strategies_router
from src.api.routes.strategy_params import router as strategy_params_router
from src.api.routes.stress_test import router as stress_test_router
from src.api.routes.tax_harvesting import router as tax_harvesting_router
from src.api.routes.trading import router as trading_router
from src.api.routes.users import router as users_router
from src.api.routes.webhooks import router as webhooks_router
from src.api.routes.websocket import router as websocket_router

__all__ = [
    "auth_router",
    "users_router",
    "portfolios_router",
    "analysis_router",
    "trading_router",
    "strategies_router",
    "strategy_params_router",
    "billing_router",
    "market_router",
    "admin_router",
    "compliance_router",
    "websocket_router",
    "notifications_router",
    "api_keys_router",
    "webhooks_router",
    "health_router",
    "data_export_router",
    "reports_router",
    "options_router",
    "tax_harvesting_router",
    "crypto_router",
    "community_router",
    "custom_strategies_router",
    "book_recommendations_router",
    "broker_router",
    "chat_router",
    "analytics_advanced_router",
    "news_router",
    "snaptrade_webhook_router",
    "stress_test_router",
    "esg_router",
    "sec_edgar_router",
    "signal_distribution_router",
    "signals_router",
    "macro_router",
    "market_movers_router",
    "calendars_router",
    "sdlc_router",
    "stock_compare_router",
    "alerts_router",
    "content_router",
    "currency_router",
    "i18n_router",
    "rl_models_router",
    "robo_advisor_router",
    "positions_router",
    "deploy_router",
]
