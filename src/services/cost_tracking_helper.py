"""
Cost Tracking Helper

Lightweight helper for recording API call costs in the api_cost_tracking table.
Used by all external-facing services (AI, data providers, broker) to instrument
spend in a consistent way.

Usage:
    from src.services.cost_tracking_helper import track_api_cost

    track_api_cost(
        db=session,
        provider="gemini",
        call_type="gemini-2.0-flash",
        tokens_in=500,
        tokens_out=200,
        estimated_cost=0.00035,
    )
"""

import logging
from decimal import Decimal

from sqlalchemy.orm import Session

logger = logging.getLogger(__name__)


def track_api_cost(
    db: Session | None,
    provider: str,
    call_type: str,
    *,
    tokens_in: int = 0,
    tokens_out: int = 0,
    calls: int = 1,
    estimated_cost: float = 0.0,
) -> None:
    """
    Record a single API cost entry.

    Silently returns on failure (cost tracking should never break the caller).
    If db is None the call is a no-op — allows services that run without a
    database session (e.g. during tests) to call this safely.
    """
    if db is None:
        return

    try:
        from src.database.cost_models import ApiCostTracking

        record = ApiCostTracking(
            provider=provider,
            call_type=call_type,
            tokens_in=tokens_in or None,
            tokens_out=tokens_out or None,
            calls=calls,
            estimated_cost_usd=Decimal(str(estimated_cost)) if estimated_cost else None,
        )
        db.add(record)
        db.flush()
    except Exception as e:
        logger.debug(f"Cost tracking failed (non-critical): {e}")
