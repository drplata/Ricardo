"""
Commodity Valuation Models

Implements:
    - Cost of Carry model (futures vs spot)
    - Supply / demand fundamental scoring
    - Seasonal pattern analysis

Requirement references: I.2.6
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field

from src.services.macro_data_service import get_risk_free_rate as _live_rfr

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class CommodityData:
    """Input data for commodity valuation."""

    ticker: str = ""
    name: str = ""
    spot_price: float = 0.0
    futures_price: float = 0.0  # Near-month futures price
    futures_expiry_days: int = 30  # Days until futures expiry
    storage_cost_annual: float = 0.0  # Annual storage cost per unit
    convenience_yield: float = 0.0  # Annual convenience yield (% of spot)
    risk_free_rate: float | None = None  # Resolved via MacroDataService if not supplied

    def __post_init__(self):
        if self.risk_free_rate is None:
            self.risk_free_rate = _live_rfr()

    inventory_level: str = ""  # "high", "normal", "low"
    demand_trend: str = ""  # "rising", "stable", "falling"
    supply_trend: str = ""  # "rising", "stable", "falling"
    seasonal_month: int = 0  # Current month (1-12) for seasonal analysis


@dataclass
class CommodityValuationResult:
    """Output of commodity valuation."""

    ticker: str
    asset_class: str = "commodity"
    theoretical_futures_price: float = 0.0  # Cost-of-carry implied price
    basis: float = 0.0  # Futures - Spot
    basis_pct: float = 0.0  # Basis as % of spot
    market_structure: str = ""  # "contango" or "backwardation"
    implied_convenience_yield: float = 0.0
    carry_cost_annual: float = 0.0
    supply_demand_score: float = 0.0  # -1 (bearish) to +1 (bullish)
    seasonal_bias: str = ""  # "bullish", "neutral", "bearish"
    recommendation: str = "hold"
    confidence: float = 0.5
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "ticker": self.ticker,
            "asset_class": self.asset_class,
            "theoretical_futures_price": round(self.theoretical_futures_price, 4),
            "basis": round(self.basis, 4),
            "basis_pct": round(self.basis_pct, 6),
            "market_structure": self.market_structure,
            "implied_convenience_yield": round(self.implied_convenience_yield, 6),
            "carry_cost_annual": round(self.carry_cost_annual, 4),
            "supply_demand_score": round(self.supply_demand_score, 4),
            "seasonal_bias": self.seasonal_bias,
            "recommendation": self.recommendation,
            "confidence": round(self.confidence, 4),
            "errors": self.errors,
        }


# ---------------------------------------------------------------------------
# Cost of Carry Model
# ---------------------------------------------------------------------------

# Seasonal patterns for major commodity groups (month → bias multiplier)
# Positive = historically bullish, negative = historically bearish
_SEASONAL_PATTERNS: dict[str, dict[int, float]] = {
    "energy": {
        1: -0.2,
        2: -0.1,
        3: 0.1,
        4: 0.3,
        5: 0.4,
        6: 0.5,
        7: 0.3,
        8: 0.2,
        9: 0.1,
        10: -0.1,
        11: -0.3,
        12: -0.2,
    },
    "grain": {
        1: -0.1,
        2: 0.0,
        3: 0.1,
        4: 0.2,
        5: 0.3,
        6: 0.5,
        7: 0.3,
        8: -0.2,
        9: -0.4,
        10: -0.3,
        11: -0.1,
        12: 0.0,
    },
    "metal": {
        1: 0.2,
        2: 0.3,
        3: 0.2,
        4: 0.1,
        5: 0.0,
        6: -0.1,
        7: -0.2,
        8: -0.1,
        9: 0.1,
        10: 0.2,
        11: 0.1,
        12: 0.0,
    },
    "default": {
        1: 0.0,
        2: 0.0,
        3: 0.0,
        4: 0.0,
        5: 0.0,
        6: 0.0,
        7: 0.0,
        8: 0.0,
        9: 0.0,
        10: 0.0,
        11: 0.0,
        12: 0.0,
    },
}

# Ticker → commodity group mapping
_COMMODITY_GROUPS: dict[str, str] = {
    "CL": "energy",
    "BZ": "energy",
    "NG": "energy",
    "RB": "energy",
    "HO": "energy",
    "USO": "energy",
    "GC": "metal",
    "SI": "metal",
    "HG": "metal",
    "PL": "metal",
    "PA": "metal",
    "GLD": "metal",
    "SLV": "metal",
    "ZC": "grain",
    "ZW": "grain",
    "ZS": "grain",
    "ZM": "grain",
    "ZL": "grain",
    "CT": "grain",
    "KC": "grain",
    "SB": "grain",
    "CC": "grain",
}


def _get_commodity_group(ticker: str) -> str:
    """Map a commodity ticker to its seasonal group."""
    base = ticker.upper().split("=")[0].split("/")[0]
    return _COMMODITY_GROUPS.get(base, "default")


def cost_of_carry(data: CommodityData) -> float:
    """
    Theoretical futures price via cost-of-carry model:

        F = S × e^{(r + c − y) × T}

    Where:
        S = spot price
        r = risk-free rate
        c = storage cost rate
        y = convenience yield
        T = time to expiry in years
    """
    if data.spot_price <= 0 or data.futures_expiry_days <= 0:
        return 0.0

    t_years = data.futures_expiry_days / 365.0
    storage_rate = data.storage_cost_annual / data.spot_price if data.spot_price > 0 else 0
    exponent = (data.risk_free_rate + storage_rate - data.convenience_yield) * t_years
    return data.spot_price * math.exp(exponent)


def implied_convenience_yield(data: CommodityData) -> float:
    """
    Back out the implied convenience yield from observed futures vs spot.

        y = r + c − ln(F/S) / T
    """
    if data.spot_price <= 0 or data.futures_price <= 0 or data.futures_expiry_days <= 0:
        return 0.0

    t_years = data.futures_expiry_days / 365.0
    storage_rate = data.storage_cost_annual / data.spot_price if data.spot_price > 0 else 0
    return (
        data.risk_free_rate
        + storage_rate
        - math.log(data.futures_price / data.spot_price) / t_years
    )


def supply_demand_score(data: CommodityData) -> float:
    """
    Heuristic supply/demand score from -1 (bearish) to +1 (bullish).

    Combines inventory level, demand trend, and supply trend.
    """
    score = 0.0

    inventory_map = {"low": 0.3, "normal": 0.0, "high": -0.3}
    demand_map = {"rising": 0.35, "stable": 0.0, "falling": -0.35}
    supply_map = {"rising": -0.35, "stable": 0.0, "falling": 0.35}

    score += inventory_map.get(data.inventory_level.lower(), 0.0)
    score += demand_map.get(data.demand_trend.lower(), 0.0)
    score += supply_map.get(data.supply_trend.lower(), 0.0)

    return max(-1.0, min(1.0, score))


def seasonal_bias(ticker: str, month: int) -> str:
    """Return seasonal bias for the commodity in the given month."""
    group = _get_commodity_group(ticker)
    patterns = _SEASONAL_PATTERNS.get(group, _SEASONAL_PATTERNS["default"])
    val = patterns.get(month, 0.0)
    if val >= 0.2:
        return "bullish"
    if val <= -0.2:
        return "bearish"
    return "neutral"


# ---------------------------------------------------------------------------
# Composite valuation
# ---------------------------------------------------------------------------


def composite_commodity_valuation(data: CommodityData) -> dict:
    """
    Run the full commodity valuation pipeline.

    Returns cost-of-carry analysis, market structure, supply/demand score,
    seasonal bias, and a recommendation.
    """
    result = CommodityValuationResult(ticker=data.ticker)
    errors: list[str] = []

    # --- Cost of carry ---
    try:
        result.theoretical_futures_price = cost_of_carry(data)
    except Exception as e:
        errors.append(f"Cost of carry failed: {e}")

    # --- Basis ---
    if data.spot_price > 0 and data.futures_price > 0:
        result.basis = data.futures_price - data.spot_price
        result.basis_pct = result.basis / data.spot_price
        result.market_structure = "contango" if result.basis > 0 else "backwardation"

    # --- Implied convenience yield ---
    try:
        result.implied_convenience_yield = implied_convenience_yield(data)
    except Exception as e:
        errors.append(f"Implied convenience yield failed: {e}")

    # --- Carry cost ---
    if data.spot_price > 0:
        storage_rate = data.storage_cost_annual / data.spot_price
        result.carry_cost_annual = data.risk_free_rate + storage_rate

    # --- Supply / demand ---
    result.supply_demand_score = supply_demand_score(data)

    # --- Seasonal ---
    if 1 <= data.seasonal_month <= 12:
        result.seasonal_bias = seasonal_bias(data.ticker, data.seasonal_month)

    # --- Recommendation ---
    signals: list[float] = []

    # Backwardation is bullish (supply tight); contango is bearish
    if data.spot_price > 0 and data.futures_price > 0:
        carry_signal = -result.basis_pct * 5  # amplify
        signals.append(max(-1, min(1, carry_signal)))

    if result.supply_demand_score != 0:
        signals.append(result.supply_demand_score)

    if signals:
        avg = sum(signals) / len(signals)
        if avg > 0.2:
            result.recommendation = "buy"
            result.confidence = min(0.85, 0.5 + abs(avg) * 0.3)
        elif avg < -0.2:
            result.recommendation = "sell"
            result.confidence = min(0.85, 0.5 + abs(avg) * 0.3)
        else:
            result.recommendation = "hold"
            result.confidence = 0.5

    result.errors = errors
    return result.to_dict()
