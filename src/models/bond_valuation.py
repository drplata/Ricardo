"""
Fixed Income Valuation Models

Implements:
    - Yield to Maturity (YTM)
    - Duration & Convexity
    - Credit spread analysis

Requirement references: I.2.5
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data classes
# ---------------------------------------------------------------------------


@dataclass
class BondData:
    """Input data for fixed-income valuation."""

    ticker: str = ""
    coupon_rate: float = 0.0  # Annual coupon rate (e.g. 0.05 = 5%)
    face_value: float = 1000.0  # Par value
    market_price: float = 0.0  # Current market price
    years_to_maturity: float = 10.0  # Years until maturity
    frequency: int = 2  # Coupon payments per year (2 = semi-annual)
    credit_rating: str = ""  # e.g. "AAA", "BBB+"
    benchmark_yield: float = 0.0  # Risk-free benchmark yield for spread calc
    callable: bool = False
    call_price: float | None = None
    call_date_years: float | None = None  # Years until first call date


@dataclass
class BondValuationResult:
    """Output of fixed-income valuation."""

    ticker: str
    asset_class: str = "fixed_income"
    ytm: float = 0.0  # Yield to Maturity
    ytc: float | None = None  # Yield to Call (if callable)
    current_yield: float = 0.0  # Annual coupon / price
    macaulay_duration: float = 0.0
    modified_duration: float = 0.0
    convexity: float = 0.0
    credit_spread: float = 0.0  # Spread over benchmark
    dv01: float = 0.0  # Dollar value of a basis point
    fair_value: float = 0.0  # Theoretical price at benchmark + spread
    price_if_rates_up_100bp: float = 0.0
    price_if_rates_down_100bp: float = 0.0
    recommendation: str = "hold"
    confidence: float = 0.5
    errors: list[str] = field(default_factory=list)

    def to_dict(self) -> dict:
        return {
            "ticker": self.ticker,
            "asset_class": self.asset_class,
            "ytm": round(self.ytm, 6),
            "ytc": round(self.ytc, 6) if self.ytc is not None else None,
            "current_yield": round(self.current_yield, 6),
            "macaulay_duration": round(self.macaulay_duration, 4),
            "modified_duration": round(self.modified_duration, 4),
            "convexity": round(self.convexity, 4),
            "credit_spread": round(self.credit_spread, 6),
            "dv01": round(self.dv01, 4),
            "fair_value": round(self.fair_value, 2),
            "price_if_rates_up_100bp": round(self.price_if_rates_up_100bp, 2),
            "price_if_rates_down_100bp": round(self.price_if_rates_down_100bp, 2),
            "recommendation": self.recommendation,
            "confidence": round(self.confidence, 4),
            "errors": self.errors,
        }


# ---------------------------------------------------------------------------
# Yield to Maturity — Newton-Raphson solver
# ---------------------------------------------------------------------------


def calculate_ytm(bond: BondData) -> float:
    """
    Calculate Yield to Maturity using Newton-Raphson.

    YTM is the discount rate that equates the present value of a bond's
    cash flows (coupons + face value) to its current market price.
    """
    if bond.market_price <= 0 or bond.years_to_maturity <= 0:
        return 0.0

    n_periods = int(bond.years_to_maturity * bond.frequency)
    coupon = (bond.coupon_rate * bond.face_value) / bond.frequency

    # Initial guess: current yield adjusted
    guess = bond.coupon_rate if bond.coupon_rate > 0 else 0.05

    for _ in range(200):
        r = guess / bond.frequency
        if r <= -1:
            r = 0.001

        # PV of cash flows
        pv = 0.0
        dpv = 0.0  # derivative
        for t in range(1, n_periods + 1):
            discount = (1 + r) ** t
            pv += coupon / discount
            dpv -= t * coupon / ((1 + r) ** (t + 1))

        pv += bond.face_value / ((1 + r) ** n_periods)
        dpv -= n_periods * bond.face_value / ((1 + r) ** (n_periods + 1))

        diff = pv - bond.market_price
        if abs(diff) < 1e-8:
            break

        if abs(dpv) < 1e-12:
            break

        guess -= (diff / dpv) * bond.frequency

    return max(guess, 0.0)


def calculate_ytc(bond: BondData) -> float | None:
    """Calculate Yield to Call for callable bonds."""
    if not bond.callable or bond.call_price is None or bond.call_date_years is None:
        return None

    call_bond = BondData(
        coupon_rate=bond.coupon_rate,
        face_value=bond.call_price,
        market_price=bond.market_price,
        years_to_maturity=bond.call_date_years,
        frequency=bond.frequency,
    )
    return calculate_ytm(call_bond)


# ---------------------------------------------------------------------------
# Duration & Convexity
# ---------------------------------------------------------------------------


def calculate_duration_convexity(bond: BondData, ytm: float) -> tuple[float, float, float]:
    """
    Calculate Macaulay Duration, Modified Duration, and Convexity.

    Macaulay Duration: weighted-average time to receive cash flows.
    Modified Duration: price sensitivity to yield changes.
    Convexity: second-order price sensitivity (curvature).
    """
    n_periods = int(bond.years_to_maturity * bond.frequency)
    coupon = (bond.coupon_rate * bond.face_value) / bond.frequency
    r = ytm / bond.frequency

    if r <= -1 or n_periods == 0:
        return 0.0, 0.0, 0.0

    pv_total = 0.0
    mac_dur_num = 0.0
    conv_num = 0.0

    for t in range(1, n_periods + 1):
        cf = coupon if t < n_periods else coupon + bond.face_value
        discount = (1 + r) ** t
        pv_cf = cf / discount

        pv_total += pv_cf
        mac_dur_num += t * pv_cf
        conv_num += t * (t + 1) * cf / ((1 + r) ** (t + 2))

    if pv_total <= 0:
        return 0.0, 0.0, 0.0

    # Macaulay duration (in periods) → convert to years
    mac_duration = (mac_dur_num / pv_total) / bond.frequency
    # Modified duration
    mod_duration = mac_duration / (1 + r)
    # Convexity (in years²)
    convexity = conv_num / (pv_total * bond.frequency**2)

    return mac_duration, mod_duration, convexity


# ---------------------------------------------------------------------------
# Price scenarios
# ---------------------------------------------------------------------------


def bond_price_at_yield(bond: BondData, annual_yield: float) -> float:
    """Calculate theoretical bond price at a given yield."""
    n_periods = int(bond.years_to_maturity * bond.frequency)
    coupon = (bond.coupon_rate * bond.face_value) / bond.frequency
    r = annual_yield / bond.frequency

    if r <= -1 or n_periods == 0:
        return bond.face_value

    pv = sum(coupon / (1 + r) ** t for t in range(1, n_periods + 1))
    pv += bond.face_value / (1 + r) ** n_periods
    return pv


# ---------------------------------------------------------------------------
# Composite valuation
# ---------------------------------------------------------------------------


def composite_bond_valuation(bond: BondData) -> dict:
    """
    Run the full fixed-income valuation pipeline.

    Returns a dict with YTM, duration, convexity, credit spread,
    scenario prices, and a recommendation.
    """
    result = BondValuationResult(ticker=bond.ticker)
    errors: list[str] = []

    # --- YTM ---
    try:
        result.ytm = calculate_ytm(bond)
    except Exception as e:
        errors.append(f"YTM calculation failed: {e}")
        logger.warning("YTM error for %s: %s", bond.ticker, e)

    # --- YTC (callable bonds) ---
    try:
        result.ytc = calculate_ytc(bond)
    except Exception as e:
        errors.append(f"YTC calculation failed: {e}")

    # --- Current yield ---
    if bond.market_price > 0:
        result.current_yield = (bond.coupon_rate * bond.face_value) / bond.market_price

    # --- Duration & Convexity ---
    try:
        mac_dur, mod_dur, conv = calculate_duration_convexity(bond, result.ytm)
        result.macaulay_duration = mac_dur
        result.modified_duration = mod_dur
        result.convexity = conv
    except Exception as e:
        errors.append(f"Duration/convexity failed: {e}")
        logger.warning("Duration error for %s: %s", bond.ticker, e)

    # --- Credit spread ---
    if bond.benchmark_yield > 0:
        result.credit_spread = result.ytm - bond.benchmark_yield

    # --- DV01 (Dollar Value of 01) ---
    try:
        price_up = bond_price_at_yield(bond, result.ytm + 0.0001)
        price_down = bond_price_at_yield(bond, result.ytm - 0.0001)
        result.dv01 = abs(price_down - price_up) / 2
    except Exception as e:
        logger.warning("DV01 calculation failed for %s: %s", bond.ticker, e)

    # --- Fair value at benchmark + current spread ---
    try:
        fair_yield = bond.benchmark_yield + result.credit_spread
        result.fair_value = bond_price_at_yield(bond, fair_yield)
    except Exception as e:
        logger.warning(
            "Fair value calculation failed for %s, using market price: %s", bond.ticker, e
        )
        result.fair_value = bond.market_price

    # --- Rate scenario analysis ---
    try:
        result.price_if_rates_up_100bp = bond_price_at_yield(bond, result.ytm + 0.01)
        result.price_if_rates_down_100bp = bond_price_at_yield(bond, result.ytm - 0.01)
    except Exception as e:
        logger.warning("Rate scenario analysis failed for %s: %s", bond.ticker, e)

    # --- Recommendation ---
    if bond.market_price > 0 and result.fair_value > 0:
        premium = (bond.market_price - result.fair_value) / result.fair_value
        if premium < -0.03:
            result.recommendation = "buy"
            result.confidence = min(0.9, 0.6 + abs(premium))
        elif premium > 0.03:
            result.recommendation = "sell"
            result.confidence = min(0.9, 0.6 + abs(premium))
        else:
            result.recommendation = "hold"
            result.confidence = 0.5

    result.errors = errors
    return result.to_dict()
