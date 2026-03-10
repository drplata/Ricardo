"""
ESG (Environmental, Social, Governance) Scoring API Routes

Endpoints:
    GET  /esg/{symbol}          – ESG ratings for a single ticker
    POST /esg/batch             – ESG ratings for multiple tickers
    GET  /esg/{symbol}/disclosure – Detailed ESG disclosures
    GET  /esg/{symbol}/benchmark  – Peer benchmark comparison
    POST /esg/screen            – Screen tickers by ESG criteria
"""

import logging
from typing import Any

from fastapi import APIRouter, Depends, HTTPException

from src.api.dependencies import get_current_user
from src.services.esg_service import (
    filter_by_exclusions,
    get_esg_benchmark,
    get_esg_disclosure,
    get_esg_score,
    get_esg_scores_batch,
    screen_by_esg,
)

logger = logging.getLogger(__name__)

router = APIRouter()

from src.api.schemas.misc_schemas import (
    ESGBatchRequest as BatchRequest,
)
from src.api.schemas.misc_schemas import (
    ESGScreenRequest as ScreenRequest,
)

# ── Endpoints ───────────────────────────────────────────────────────────


@router.get("/esg/{symbol}", response_model=dict[str, Any])
async def get_esg_ratings(
    symbol: str,
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Get ESG ratings for a single ticker."""
    score = get_esg_score(symbol.upper())
    if score is None:
        raise HTTPException(status_code=404, detail=f"No ESG data for {symbol}")
    return score


@router.post("/esg/batch", response_model=dict[str, Any])
async def get_esg_batch(
    body: BatchRequest,
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Get ESG ratings for multiple tickers."""
    results = get_esg_scores_batch(body.symbols)
    return {
        "scores": results,
        "found": len(results),
        "requested": len(body.symbols),
    }


@router.get("/esg/{symbol}/disclosure", response_model=dict[str, Any])
async def get_esg_disclosure_endpoint(
    symbol: str,
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Get detailed ESG disclosures (controversies, involvement)."""
    data = get_esg_disclosure(symbol.upper())
    if data is None:
        raise HTTPException(status_code=404, detail=f"No ESG disclosures for {symbol}")
    return data


@router.get("/esg/{symbol}/benchmark", response_model=dict[str, Any])
async def get_esg_benchmark_endpoint(
    symbol: str,
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """Get ESG benchmark comparison against industry peers."""
    data = get_esg_benchmark(symbol.upper())
    if data is None:
        raise HTTPException(status_code=404, detail=f"No ESG benchmark for {symbol}")
    return data


@router.post("/esg/screen", response_model=dict[str, Any])
async def screen_esg(
    body: ScreenRequest,
    _user: dict = Depends(get_current_user),
) -> dict[str, Any]:
    """
    Screen tickers by ESG criteria and/or sector exclusions.

    Returns the filtered list of symbols that pass all criteria.
    """
    filtered = body.symbols

    # Apply sector exclusions first (fast, uses cached data)
    if body.exclude_sectors:
        filtered = filter_by_exclusions(filtered, body.exclude_sectors)

    # Apply score thresholds
    filtered = screen_by_esg(
        filtered,
        min_total_score=body.min_total_score,
        min_env_score=body.min_environment_score,
        min_social_score=body.min_social_score,
        min_gov_score=body.min_governance_score,
    )

    return {
        "symbols": filtered,
        "passed": len(filtered),
        "total": len(body.symbols),
    }
