"""
Treasury Rate Service

Thin wrapper around ``MacroDataService`` for backward compatibility.

All logic has been consolidated into ``MacroDataService`` which provides:
- FRED → DBnomics → yfinance ^TNX failover for the risk-free rate
- Country-aware government bond yields
- Equity risk premium

New code should import directly from ``macro_data_service`` instead:

    from src.services.macro_data_service import get_risk_free_rate, get_equity_risk_premium
"""

from __future__ import annotations

import logging

from src.services.macro_data_service import (
    get_equity_risk_premium,  # noqa: F401 — re-export
    get_risk_free_rate,  # noqa: F401 — re-export
)

logger = logging.getLogger(__name__)

__all__ = ["get_risk_free_rate", "get_equity_risk_premium", "clear_cache"]


def clear_cache() -> None:
    """Clear the macro data service's in-memory cache.

    Preserved for backward compatibility with tests.
    """
    from src.services.macro_data_service import _cache

    _cache.clear()
    logger.debug("treasury_service: cleared MacroDataService cache")
