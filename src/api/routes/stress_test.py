"""
Stress Testing & Scenario Analysis API Routes (Phase N.3)

POST /analytics/stress-test — run stress test / scenario analysis on a portfolio.
GET  /analytics/stress-test/scenarios — list available historical scenarios.
GET  /analytics/stress-test/factors — list available risk factors.
"""

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Request, status
from sqlalchemy.orm import Session

from src.api.dependencies import get_current_user, get_db, require_credits
from src.api.rate_limit import limiter
from src.database.models import User, UserPortfolio
from src.services.stress_testing import StressTestingService

logger = logging.getLogger(__name__)
router = APIRouter()

_service = StressTestingService()

from src.api.schemas.analytics_schemas import (
    StressTestRequest,
)

# =============================================================================
# HELPERS
# =============================================================================


def _resolve_holdings(
    request: StressTestRequest,
    db: Session,
    user: User,
) -> list[dict[str, Any]]:
    """Return a list of holding dicts from the request payload or DB."""
    if request.holdings:
        return [h.model_dump() for h in request.holdings]

    if request.portfolio_id is not None:
        portfolio = (
            db.query(UserPortfolio)
            .filter(
                UserPortfolio.id == request.portfolio_id,
                UserPortfolio.user_id == user.id,
            )
            .first()
        )
        if not portfolio:
            raise HTTPException(
                status_code=status.HTTP_404_NOT_FOUND,
                detail=f"Portfolio {request.portfolio_id} not found",
            )

        holdings: list[dict[str, Any]] = []
        for inv in portfolio.investments:
            if inv.is_deleted:
                continue
            holdings.append(
                {
                    "ticker": inv.ticker,
                    "value": float(inv.current_value or (inv.quantity * inv.purchase_price)),
                }
            )
        if not holdings:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Portfolio has no active holdings",
            )
        return holdings

    raise HTTPException(
        status_code=status.HTTP_400_BAD_REQUEST,
        detail="Provide either 'portfolio_id' or 'holdings'",
    )


# =============================================================================
# ENDPOINTS
# =============================================================================


@router.post("/analytics/stress-test", response_model=dict[str, Any])
@limiter.limit("10/minute")
async def run_stress_test(
    request: Request,
    body: StressTestRequest,
    current_user: User = Depends(get_current_user),
    credit_info: dict = Depends(require_credits("stress_test")),
    db: Session = Depends(get_db),
) -> dict[str, Any]:
    """Run a stress test / scenario analysis on a portfolio.

    **Scenario types and their parameters:**

    - **historical** — `parameters.scenario_name` (str): one of
      `2008_financial_crisis`, `2020_covid_crash`, `2022_rate_hikes`, `dotcom_bubble`.
    - **custom** — `parameters.market_drop_pct` (float), `parameters.sector_rotations`
      (dict), `parameters.rate_change_bps` (int), `parameters.inflation_spike_pct` (float).
    - **factor** — `parameters.factor_name` (str): one of `momentum`, `value`,
      `quality`, `size`, `volatility`. Optional `parameters.reversal_magnitude` (float, default 1.0).
    - **correlation** — `parameters.target_correlation` (float, 0–1, default 0.95).
    - **stressed_var** — `parameters.var_confidence` (float, default 0.95),
      `parameters.stressed_volatility_multiplier` (float, default 2.0).
    - **reverse** — `parameters.target_loss_pct` (float, default 0.30).

    **Cost:** 3 credits.
    """
    holdings = _resolve_holdings(body, db, current_user)
    params = body.parameters

    try:
        match body.scenario:
            case "historical":
                scenario_name = params.get("scenario_name", "2008_financial_crisis")
                result = _service.historical_scenario(holdings, scenario_name)

            case "custom":
                result = _service.custom_scenario(holdings, params)

            case "factor":
                factor_name = params.get("factor_name")
                if not factor_name:
                    raise HTTPException(
                        status_code=status.HTTP_400_BAD_REQUEST,
                        detail="parameters.factor_name is required for factor stress test",
                    )
                magnitude = float(params.get("reversal_magnitude", 1.0))
                result = _service.factor_stress_test(holdings, factor_name, magnitude)

            case "correlation":
                target = float(params.get("target_correlation", 0.95))
                result = _service.correlation_breakdown(holdings, target)

            case "stressed_var":
                confidence = float(params.get("var_confidence", 0.95))
                multiplier = float(params.get("stressed_volatility_multiplier", 2.0))
                result = _service.stressed_var(holdings, confidence, multiplier)

            case "reverse":
                target_loss = float(params.get("target_loss_pct", 0.30))
                result = _service.reverse_stress_test(holdings, target_loss)

            case _:
                raise HTTPException(
                    status_code=status.HTTP_400_BAD_REQUEST,
                    detail=(
                        f"Unknown scenario type '{body.scenario}'. "
                        "Use: historical, custom, factor, correlation, stressed_var, reverse"
                    ),
                )

    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        ) from exc

    return result


@router.get("/analytics/stress-test/scenarios", response_model=list[dict[str, Any]])
@limiter.limit("30/minute")
async def list_scenarios(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    """List available historical stress-test scenarios (no credit cost)."""
    return StressTestingService.list_scenarios()


@router.get("/analytics/stress-test/factors", response_model=list[dict[str, Any]])
@limiter.limit("30/minute")
async def list_factors(
    request: Request,
    current_user: User = Depends(get_current_user),
) -> list[dict[str, Any]]:
    """List available risk factors for factor stress testing (no credit cost)."""
    return StressTestingService.list_factors()
