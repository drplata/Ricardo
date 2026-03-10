"""
Currency conversion API routes.

Provides exchange rate lookups and currency conversion for the frontend
display-currency feature.  Public endpoints (no auth required) — rates
are cached server-side for 30 minutes.
"""

from fastapi import APIRouter, HTTPException, Query

from src.services.currency_service import SUPPORTED_CURRENCIES, get_currency_service

router = APIRouter(prefix="/currency", tags=["Currency"])


@router.get("/rate")
async def get_exchange_rate(
    from_currency: str = Query("USD", alias="from", description="Source currency code"),
    to: str = Query(..., description="Target currency code"),
):
    """Return the exchange rate from one currency to another."""
    from_currency = from_currency.upper()
    to = to.upper()

    if from_currency not in SUPPORTED_CURRENCIES:
        raise HTTPException(status_code=400, detail=f"Unsupported currency: {from_currency}")
    if to not in SUPPORTED_CURRENCIES:
        raise HTTPException(status_code=400, detail=f"Unsupported currency: {to}")

    if from_currency == to:
        return {"from": from_currency, "to": to, "rate": 1.0}

    service = get_currency_service()
    _, rate = service.convert(1.0, from_currency, to)

    if rate is None:
        raise HTTPException(status_code=502, detail="Unable to fetch exchange rates")

    return {"from": from_currency, "to": to, "rate": round(rate, 6)}


@router.get("/supported")
async def list_supported_currencies():
    """Return the list of supported currencies with symbols and names."""
    return {
        "currencies": [
            {"code": code, "symbol": sym, "name": name}
            for code, (sym, name) in SUPPORTED_CURRENCIES.items()
        ]
    }
