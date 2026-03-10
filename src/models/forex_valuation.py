"""
Forex Valuation Models

Purchasing Power Parity (PPP), Interest Rate Parity (IRP), and
Carry Trade Yield analysis for foreign exchange pairs.

Requirement reference: I.2.4
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Reference data
# ---------------------------------------------------------------------------

# Annual CPI indices for major economies (rebased to 100 in 2020)
# Updated periodically; these are illustrative defaults.
CPI_DATA: dict[str, float] = {
    "USD": 121.5,
    "EUR": 118.0,
    "GBP": 123.2,
    "JPY": 108.5,
    "CHF": 106.0,
    "CAD": 119.0,
    "AUD": 122.0,
    "NZD": 120.0,
    "CNY": 105.0,
    "SEK": 125.0,
    "NOK": 127.0,
    "SGD": 112.0,
    "HKD": 110.0,
    "MXN": 145.0,
    "BRL": 155.0,
    "INR": 140.0,
    "ZAR": 150.0,
    "TRY": 350.0,
}

# Central bank policy rates (approximate, Feb 2026)
POLICY_RATES: dict[str, float] = {
    "USD": 0.0425,
    "EUR": 0.0275,
    "GBP": 0.0425,
    "JPY": 0.0050,
    "CHF": 0.0075,
    "CAD": 0.0325,
    "AUD": 0.0385,
    "NZD": 0.0400,
    "CNY": 0.0310,
    "SEK": 0.0275,
    "NOK": 0.0400,
    "SGD": 0.0350,
    "HKD": 0.0425,
    "MXN": 0.0950,
    "BRL": 0.1375,
    "INR": 0.0625,
    "ZAR": 0.0750,
    "TRY": 0.4250,
}

# Big Mac PPP rates (The Economist, approximate)
BIG_MAC_PPP: dict[str, float] = {
    "EURUSD": 1.22,
    "GBPUSD": 1.38,
    "USDJPY": 78.0,
    "USDCHF": 0.85,
    "USDCAD": 1.22,
    "AUDUSD": 0.78,
    "NZDUSD": 0.72,
}


# ---------------------------------------------------------------------------
# Data class
# ---------------------------------------------------------------------------


@dataclass
class ForexPairData:
    """Input data for forex pair valuation."""

    pair: str  # e.g. "EURUSD"
    base_currency: str = ""  # "EUR"
    quote_currency: str = ""  # "USD"
    spot_rate: float = 0.0  # current market rate

    # Rates (annual)
    base_interest_rate: float | None = None
    quote_interest_rate: float | None = None

    # CPI indices
    base_cpi: float | None = None
    quote_cpi: float | None = None

    # Historical
    historical_rates: list[float] = field(default_factory=list)

    # Forward rates (from market)
    forward_rate_1y: float | None = None

    def __post_init__(self):
        """Auto-extract base/quote from pair string."""
        if not self.base_currency and len(self.pair) >= 6:
            self.base_currency = self.pair[:3].upper()
            self.quote_currency = self.pair[3:6].upper()

        # Auto-fill rates from reference data if not provided
        if self.base_interest_rate is None:
            self.base_interest_rate = POLICY_RATES.get(self.base_currency)
        if self.quote_interest_rate is None:
            self.quote_interest_rate = POLICY_RATES.get(self.quote_currency)
        if self.base_cpi is None:
            self.base_cpi = CPI_DATA.get(self.base_currency)
        if self.quote_cpi is None:
            self.quote_cpi = CPI_DATA.get(self.quote_currency)


# ---------------------------------------------------------------------------
# 1.  Purchasing Power Parity (PPP)
# ---------------------------------------------------------------------------


class ForexPPPModel:
    """
    Absolute & Relative Purchasing Power Parity.

    Absolute PPP:  S = P_domestic / P_foreign
    Relative PPP:  %ΔS ≈ π_domestic − π_foreign

    Where S = exchange rate, P = price level, π = inflation rate.

    The Big Mac Index (The Economist) is the most well-known PPP application.
    PPP is a LONG-RUN equilibrium concept — short-term deviations are normal.
    """

    def analyze(self, data: ForexPairData) -> dict[str, Any]:
        if data.base_cpi is None or data.quote_cpi is None:
            return {
                "model": "forex_ppp",
                "error": f"CPI data unavailable for {data.base_currency}/{data.quote_currency}",
                "confidence": 0.0,
            }

        if data.spot_rate <= 0:
            return {"model": "forex_ppp", "error": "Spot rate unavailable", "confidence": 0.0}

        # Relative PPP: fair value = spot × (CPI_quote / CPI_base)
        # This gives how much the pair "should" be worth based on price levels
        ppp_rate = data.spot_rate * (data.quote_cpi / data.base_cpi)

        # Big Mac PPP if available
        pair_key = f"{data.base_currency}{data.quote_currency}"
        big_mac_ppp = BIG_MAC_PPP.get(pair_key)

        # Misalignment
        misalignment = (data.spot_rate - ppp_rate) / ppp_rate * 100

        # Implied equilibrium
        upside = (ppp_rate - data.spot_rate) / data.spot_rate if data.spot_rate else 0

        result: dict[str, Any] = {
            "model": "forex_ppp",
            "spot_rate": round(data.spot_rate, 6),
            "ppp_fair_value": round(ppp_rate, 6),
            "misalignment_pct": round(misalignment, 2),
            "upside_potential": round(upside, 4),
            "base_cpi": data.base_cpi,
            "quote_cpi": data.quote_cpi,
        }

        if big_mac_ppp:
            bm_misalignment = (data.spot_rate - big_mac_ppp) / big_mac_ppp * 100
            result["big_mac_ppp"] = round(big_mac_ppp, 4)
            result["big_mac_misalignment_pct"] = round(bm_misalignment, 2)

        result["assessment"] = self._assess(misalignment)
        result["confidence"] = self._confidence(data)
        return result

    @staticmethod
    def _assess(mis: float) -> str:
        if mis > 20:
            return "Base currency significantly overvalued by PPP — expect long-run depreciation"
        if mis > 10:
            return "Base currency moderately overvalued by PPP"
        if mis < -20:
            return "Base currency significantly undervalued — expect long-run appreciation"
        if mis < -10:
            return "Base currency moderately undervalued"
        return "Near PPP equilibrium"

    @staticmethod
    def _confidence(data: ForexPairData) -> float:
        # PPP is a long-run model; confidence capped
        score = 40.0
        if data.base_cpi and data.quote_cpi:
            score += 15
        if data.base_currency in CPI_DATA and data.quote_currency in CPI_DATA:
            score += 10
        pair_key = f"{data.base_currency}{data.quote_currency}"
        if pair_key in BIG_MAC_PPP:
            score += 15
        # PPP is inherently a slow-converging model
        return min(70.0, score)


# ---------------------------------------------------------------------------
# 2.  Interest Rate Parity (IRP)
# ---------------------------------------------------------------------------


class ForexIRPModel:
    """
    Covered and Uncovered Interest Rate Parity.

    Covered IRP:  F/S = (1 + r_quote) / (1 + r_base)
    Where F = forward rate, S = spot rate.

    If the market forward differs from IRP-implied forward, there may be
    an arbitrage opportunity (covered) or a risk premium (uncovered).
    """

    def analyze(self, data: ForexPairData) -> dict[str, Any]:
        if data.base_interest_rate is None or data.quote_interest_rate is None:
            return {
                "model": "forex_irp",
                "error": "Interest rate data unavailable",
                "confidence": 0.0,
            }

        if data.spot_rate <= 0:
            return {"model": "forex_irp", "error": "Spot rate unavailable", "confidence": 0.0}

        rb = data.base_interest_rate
        rq = data.quote_interest_rate

        # IRP-implied 1-year forward
        irp_forward = data.spot_rate * (1 + rq) / (1 + rb)

        # Forward premium / discount
        forward_premium = (irp_forward - data.spot_rate) / data.spot_rate * 100

        # Interest rate differential (carry direction)
        rate_diff = rb - rq  # positive = base has higher rate

        result: dict[str, Any] = {
            "model": "forex_irp",
            "spot_rate": round(data.spot_rate, 6),
            "irp_forward_1y": round(irp_forward, 6),
            "forward_premium_pct": round(forward_premium, 4),
            "base_rate": round(rb * 100, 2),
            "quote_rate": round(rq * 100, 2),
            "rate_differential_pct": round(rate_diff * 100, 2),
        }

        # Compare with market forward if available
        if data.forward_rate_1y:
            basis = (data.forward_rate_1y - irp_forward) / irp_forward * 100
            result["market_forward_1y"] = round(data.forward_rate_1y, 6)
            result["forward_basis_pct"] = round(basis, 4)
            result["arbitrage_signal"] = abs(basis) > 0.5

        result["assessment"] = self._assess(forward_premium, rate_diff)
        result["confidence"] = self._confidence(data)
        return result

    @staticmethod
    def _assess(premium: float, diff: float) -> str:
        parts: list[str] = []
        if diff > 2:
            parts.append(f"Base currency yields {diff:.1f}% more — attracts carry flows")
        elif diff < -2:
            parts.append(f"Quote currency yields {abs(diff):.1f}% more — base may depreciate")
        else:
            parts.append("Interest rates near parity")

        if abs(premium) > 5:
            parts.append(
                f"Forward implies {premium:.1f}% {'premium' if premium > 0 else 'discount'}"
            )

        return "; ".join(parts)

    @staticmethod
    def _confidence(data: ForexPairData) -> float:
        score = 50.0
        if data.base_interest_rate is not None:
            score += 15
        if data.quote_interest_rate is not None:
            score += 15
        if data.forward_rate_1y:
            score += 10
        return min(90.0, score)


# ---------------------------------------------------------------------------
# 3.  Carry Trade Yield
# ---------------------------------------------------------------------------


class ForexCarryTradeModel:
    """
    Carry trade analysis — expected return from rate differential.

    Strategy: borrow in low-rate currency, invest in high-rate currency.
    Expected return = interest rate differential − expected depreciation.

    In practice, carry trades violate UIP (Uncovered Interest Parity)
    because high-rate currencies tend to depreciate LESS than IRP predicts
    (the "forward premium puzzle").
    """

    def analyze(self, data: ForexPairData) -> dict[str, Any]:
        if data.base_interest_rate is None or data.quote_interest_rate is None:
            return {
                "model": "forex_carry_trade",
                "error": "Interest rate data unavailable",
                "confidence": 0.0,
            }

        rb = data.base_interest_rate
        rq = data.quote_interest_rate

        # Carry = receive high rate − pay low rate
        carry_return = rb - rq  # annual, if long base/short quote
        is_positive_carry = carry_return > 0

        # Risk-adjusted carry (simple vol-adjusted Sharpe proxy)
        if len(data.historical_rates) >= 20:
            returns = np.diff(np.log(np.array(data.historical_rates)))
            vol = float(np.std(returns) * np.sqrt(252))
            sharpe = carry_return / vol if vol > 0 else 0
        else:
            vol = None
            sharpe = None

        # Direction recommendation
        if is_positive_carry:
            direction = f"Long {data.base_currency} / Short {data.quote_currency}"
        else:
            direction = f"Long {data.quote_currency} / Short {data.base_currency}"

        result: dict[str, Any] = {
            "model": "forex_carry_trade",
            "carry_return_annual_pct": round(carry_return * 100, 2),
            "abs_carry_pct": round(abs(carry_return) * 100, 2),
            "direction": direction,
            "positive_carry": is_positive_carry,
            "base_rate_pct": round(rb * 100, 2),
            "quote_rate_pct": round(rq * 100, 2),
        }

        if vol is not None:
            result["annualised_volatility"] = round(vol * 100, 2)
        if sharpe is not None:
            result["carry_sharpe_ratio"] = round(sharpe, 2)

        result["assessment"] = self._assess(carry_return, sharpe)
        result["confidence"] = self._confidence(data)
        return result

    @staticmethod
    def _assess(carry: float, sharpe: float | None) -> str:
        parts: list[str] = []
        if abs(carry) > 0.05:
            parts.append(f"High carry ({abs(carry) * 100:.1f}%) — attractive but risky")
        elif abs(carry) > 0.02:
            parts.append(f"Moderate carry ({abs(carry) * 100:.1f}%)")
        else:
            parts.append("Low carry — minimal rate differential")

        if sharpe is not None:
            if sharpe > 0.5:
                parts.append("favourable risk-adjusted return")
            elif sharpe < -0.5:
                parts.append("negative risk-adjusted return — avoid")

        return "; ".join(parts)

    @staticmethod
    def _confidence(data: ForexPairData) -> float:
        score = 40.0
        if data.base_interest_rate is not None:
            score += 15
        if data.quote_interest_rate is not None:
            score += 15
        if len(data.historical_rates) >= 60:
            score += 15
        if data.spot_rate > 0:
            score += 10
        return min(85.0, score)


# ---------------------------------------------------------------------------
# Composite Forex Valuation
# ---------------------------------------------------------------------------


def composite_forex_valuation(data: ForexPairData) -> dict[str, Any]:
    """Run PPP, IRP, and Carry Trade models and produce composite."""
    from src.models.valuation_registry import get_default_weights

    models: list[tuple[str, Any]] = [
        ("forex_ppp", ForexPPPModel()),
        ("forex_irp", ForexIRPModel()),
        ("forex_carry_trade", ForexCarryTradeModel()),
    ]

    results: list[dict[str, Any]] = []
    fair_values: list[tuple[float, float]] = []  # (rate, weight)
    weights = get_default_weights("forex")

    for name, model in models:
        try:
            r = model.analyze(data)
            results.append(r)
            fv = r.get("ppp_fair_value") or r.get("irp_forward_1y")
            if fv and fv > 0 and not r.get("error"):
                w = weights.get(name, 0.33)
                fair_values.append((fv, w))
        except Exception as e:
            logger.warning("Forex model %s failed: %s", name, e)
            results.append({"model": name, "error": str(e), "confidence": 0})

    # Composite fair value
    if fair_values:
        tw = sum(w for _, w in fair_values)
        composite_rate = sum(v * w for v, w in fair_values) / tw if tw else data.spot_rate
    else:
        composite_rate = data.spot_rate

    upside = (composite_rate - data.spot_rate) / data.spot_rate if data.spot_rate else 0
    avg_conf = sum(r.get("confidence", 0) for r in results) / len(results) if results else 0

    return {
        "pair": data.pair,
        "asset_class": "forex",
        "composite_fair_value": round(composite_rate, 6),
        "spot_rate": round(data.spot_rate, 6),
        "upside_potential": round(upside, 4),
        "recommendation": _recommendation(upside),
        "confidence": round(avg_conf, 1),
        "models": results,
    }


def _recommendation(upside: float) -> str:
    if upside > 0.10:
        return "STRONG_BUY"
    if upside > 0.03:
        return "BUY"
    if upside > -0.03:
        return "HOLD"
    if upside > -0.10:
        return "SELL"
    return "STRONG_SELL"
