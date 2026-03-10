"""
Tax-Loss Harvesting API Routes

Endpoints for tax-loss harvesting opportunities and wash sale tracking.
All endpoints require authentication (user's financial data).
"""

from datetime import UTC, datetime, timedelta
from typing import Any

from fastapi import APIRouter, Depends, Query

from src.api.dependencies import get_current_user
from src.database.models import User
from src.services.tax_harvesting_service import (
    TaxBracket,
    TaxLot,
    get_tax_harvesting_service,
)

router = APIRouter(tags=["Tax Harvesting"])

from src.api.schemas.misc_schemas import (
    CheckWashSaleRequest,
    IdentifyOpportunitiesRequest,
    RecordHarvestRequest,
    TaxBracketEnum,
    YearEndStrategyRequest,
)

# =============================================================================
# ENDPOINTS
# =============================================================================


@router.post("/opportunities", response_model=dict[str, Any])
def identify_opportunities(
    request: IdentifyOpportunitiesRequest,
    _user: User = Depends(get_current_user),
):
    """
    Identify tax-loss harvesting opportunities from a portfolio.

    Analyzes tax lots to find positions with unrealized losses that can be
    harvested for tax benefits. Returns estimated tax savings and replacement
    securities to avoid wash sales.
    """
    service = get_tax_harvesting_service()

    # Convert input to TaxLot objects
    tax_lots = [
        TaxLot(
            lot_id=lot.lot_id,
            symbol=lot.symbol.upper(),
            shares=lot.shares,
            cost_basis=lot.cost_basis,
            purchase_date=lot.purchase_date,
            current_price=lot.current_price,
        )
        for lot in request.tax_lots
    ]

    # Map bracket enum to TaxBracket
    bracket_map = {
        TaxBracketEnum.bracket_0: TaxBracket.BRACKET_0,
        TaxBracketEnum.bracket_15: TaxBracket.BRACKET_15,
        TaxBracketEnum.bracket_20: TaxBracket.BRACKET_20,
    }
    tax_bracket = bracket_map.get(request.tax_bracket, TaxBracket.BRACKET_15)

    plan = service.identify_opportunities(
        tax_lots=tax_lots,
        tax_bracket=tax_bracket,
        min_loss_threshold=request.min_loss_threshold,
        exclude_long_term=request.exclude_long_term,
    )

    return plan.to_dict()


@router.post("/record-harvest", response_model=dict[str, Any])
def record_harvest(
    request: RecordHarvestRequest,
    _user: User = Depends(get_current_user),
):
    """
    Record a tax-loss harvest transaction.

    This starts the 30-day wash sale window for the symbol.
    Any purchase of the same or substantially identical security
    within this window will trigger a wash sale.
    """
    service = get_tax_harvesting_service()

    record = service.record_harvest(
        symbol=request.symbol.upper(),
        shares_sold=request.shares_sold,
        loss_amount=request.loss_amount,
        sale_date=request.sale_date,
    )

    return {
        "message": "Harvest recorded successfully",
        "wash_sale_window": record.to_dict(),
    }


@router.post("/check-wash-sale", response_model=dict[str, Any])
def check_wash_sale(
    request: CheckWashSaleRequest,
    _user: User = Depends(get_current_user),
):
    """
    Check if a purchase would trigger a wash sale violation.

    A wash sale occurs if you purchase substantially identical securities
    within 30 days before or after selling at a loss.
    """
    service = get_tax_harvesting_service()

    is_violation, record = service.check_wash_sale_violation(
        symbol=request.symbol.upper(),
        purchase_date=request.purchase_date,
    )

    return {
        "is_violation": is_violation,
        "symbol": request.symbol.upper(),
        "wash_sale_record": record.to_dict() if record else None,
        "recommendation": (
            f"Wait until {record.wash_sale_window_end.strftime('%Y-%m-%d')} to purchase {request.symbol}"
            if is_violation and record
            else f"Safe to purchase {request.symbol}"
        ),
    }


@router.get("/wash-sale-calendar", response_model=dict[str, Any])
def get_wash_sale_calendar(
    days_back: int = Query(default=60, ge=0, le=365),
    days_forward: int = Query(default=60, ge=0, le=365),
    _user: User = Depends(get_current_user),
):
    """
    Get a calendar of wash sale windows.

    Shows all active and recent wash sale windows for planning purposes.
    """
    service = get_tax_harvesting_service()

    start_date = datetime.now(UTC) - timedelta(days=days_back)
    end_date = datetime.now(UTC) + timedelta(days=days_forward)

    calendar = service.get_wash_sale_calendar(start_date, end_date)

    return {
        "period": {
            "start": start_date.isoformat(),
            "end": end_date.isoformat(),
        },
        "events": calendar,
        "active_count": sum(1 for e in calendar if e.get("is_active", False)),
    }


@router.post("/year-end-strategy", response_model=dict[str, Any])
def calculate_year_end_strategy(
    request: YearEndStrategyRequest,
    _user: User = Depends(get_current_user),
):
    """
    Calculate optimal year-end tax-loss harvesting strategy.

    Takes into account:
    - Already realized capital gains
    - Available harvestable losses
    - Annual loss deduction limit ($3,000)
    - Carryforward opportunities
    """
    service = get_tax_harvesting_service()

    tax_lots = [
        TaxLot(
            lot_id=lot.lot_id,
            symbol=lot.symbol.upper(),
            shares=lot.shares,
            cost_basis=lot.cost_basis,
            purchase_date=lot.purchase_date,
            current_price=lot.current_price,
        )
        for lot in request.tax_lots
    ]

    bracket_map = {
        TaxBracketEnum.bracket_0: TaxBracket.BRACKET_0,
        TaxBracketEnum.bracket_15: TaxBracket.BRACKET_15,
        TaxBracketEnum.bracket_20: TaxBracket.BRACKET_20,
    }
    tax_bracket = bracket_map.get(request.tax_bracket, TaxBracket.BRACKET_15)

    strategy = service.calculate_year_end_strategy(
        tax_lots=tax_lots,
        realized_gains=request.realized_gains,
        tax_bracket=tax_bracket,
    )

    return strategy


@router.get("/replacement-securities/{symbol}", response_model=dict[str, Any])
def get_replacement_securities(
    symbol: str,
    _user: User = Depends(get_current_user),
):
    """
    Get replacement securities for a symbol to avoid wash sales.

    Returns similar but not substantially identical securities that
    can maintain market exposure while avoiding wash sale rules.
    """
    from src.services.tax_harvesting_service import REPLACEMENT_MAPPING

    symbol = symbol.upper()
    replacements = REPLACEMENT_MAPPING.get(symbol, [])

    return {
        "symbol": symbol,
        "replacements": replacements,
        "notes": [
            "These are similar securities but not substantially identical.",
            "They can be purchased immediately after selling at a loss.",
            "Consult a tax professional for your specific situation.",
        ]
        if replacements
        else [
            f"No pre-configured replacements for {symbol}.",
            "Consider similar sector ETFs or competitors in the same industry.",
        ],
    }


@router.get("/rules", response_model=dict[str, Any])
def get_tax_rules(_user: User = Depends(get_current_user)):
    """
    Get summary of tax-loss harvesting rules and limits.
    """
    return {
        "wash_sale_rule": {
            "description": "Cannot repurchase substantially identical securities within 30 days before or after a sale at a loss",
            "window_days": 30,
            "before_and_after": True,
            "total_window": 61,
            "penalty": "Loss is disallowed and added to cost basis of new shares",
        },
        "annual_limits": {
            "loss_against_gains": "Unlimited - losses can fully offset capital gains",
            "loss_against_income": "$3,000 per year ($1,500 if married filing separately)",
            "carryforward": "Unlimited - excess losses carry forward indefinitely",
        },
        "holding_periods": {
            "short_term": "Assets held 1 year or less - taxed as ordinary income",
            "long_term": "Assets held more than 1 year - preferential tax rates (0%, 15%, or 20%)",
        },
        "capital_gains_rates_2024": {
            "0_percent": "Single filers: up to $47,025 taxable income",
            "15_percent": "Single filers: $47,026 to $518,900",
            "20_percent": "Single filers: over $518,900",
        },
        "best_practices": [
            "Harvest losses before year-end to offset gains",
            "Use replacement securities to maintain market exposure",
            "Track all wash sale windows carefully",
            "Consider both short-term and long-term positions",
            "Consult a tax professional for complex situations",
        ],
    }
