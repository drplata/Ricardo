"""
Cryptocurrency Valuation Models

Network Value to Transactions (NVT), Stock-to-Flow, Metcalfe's Law,
and supply analysis — the appropriate valuation toolkit for crypto assets.

You CANNOT apply DCF to crypto.  These models replace it.

Requirement reference: I.2.3
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data class
# ---------------------------------------------------------------------------


@dataclass
class CryptoValuationData:
    """Input data for crypto valuation models."""

    symbol: str
    name: str = ""

    # Market data
    price_usd: float = 0.0
    market_cap: float = 0.0
    volume_24h: float = 0.0

    # Supply
    circulating_supply: float = 0.0
    max_supply: float | None = None
    annual_issuance: float = 0.0  # new coins minted per year

    # On-chain
    active_addresses_24h: int = 0
    transaction_count_24h: int = 0
    transaction_volume_24h: float = 0.0  # in USD
    total_value_locked: float = 0.0  # DeFi TVL

    # Staking / mining
    hash_rate: float | None = None  # EH/s for PoW
    staking_ratio: float = 0.0  # fraction staked for PoS
    staking_yield: float = 0.0

    # Network
    network_revenue_24h: float = 0.0  # fees
    block_time_seconds: float = 0.0

    # Historical series (for regression)
    historical_prices: list[float] = field(default_factory=list)
    historical_active_addresses: list[int] = field(default_factory=list)
    historical_nvt: list[float] = field(default_factory=list)


# ---------------------------------------------------------------------------
# 1.  NVT Ratio  (Network Value to Transactions)
# ---------------------------------------------------------------------------


class CryptoNVTModel:
    """
    NVT Ratio — the crypto analogue of P/E ratio.

    NVT = Market Cap / Daily Transaction Volume (in USD)

    Interpretation (Woo, 2017):
    - NVT < 25   →  undervalued (high network usage relative to cap)
    - NVT 25-75  →  fairly valued
    - NVT > 75   →  overvalued or declining usage

    NVT Signal (smoothed variant) uses 90-day MA of tx volume.
    """

    # Historical median NVT by major crypto
    HISTORICAL_MEDIANS: dict[str, float] = {
        "BTC": 45.0,
        "ETH": 30.0,
        "SOL": 25.0,
        "DEFAULT": 40.0,
    }

    def analyze(self, data: CryptoValuationData) -> dict[str, Any]:
        if data.transaction_volume_24h <= 0:
            return {
                "model": "crypto_nvt",
                "error": "Transaction volume data unavailable",
                "confidence": 0.0,
            }

        nvt = data.market_cap / data.transaction_volume_24h
        median = self.HISTORICAL_MEDIANS.get(data.symbol, self.HISTORICAL_MEDIANS["DEFAULT"])

        # Fair value = median NVT × current tx volume
        fair_market_cap = median * data.transaction_volume_24h
        fair_price = fair_market_cap / data.circulating_supply if data.circulating_supply else 0
        upside = (fair_price - data.price_usd) / data.price_usd if data.price_usd else 0

        return {
            "model": "crypto_nvt",
            "nvt_ratio": round(nvt, 2),
            "historical_median_nvt": median,
            "intrinsic_value": round(fair_price, 4),
            "fair_market_cap": round(fair_market_cap, 2),
            "current_price": round(data.price_usd, 4),
            "upside_potential": round(upside, 4),
            "assessment": self._assess(nvt, median),
            "confidence": self._confidence(data),
        }

    @staticmethod
    def _assess(nvt: float, median: float) -> str:
        ratio = nvt / median if median else 1
        if ratio < 0.5:
            return "Significantly undervalued by NVT — high network utilisation"
        if ratio < 0.8:
            return "Undervalued by NVT"
        if ratio < 1.2:
            return "Fairly valued by NVT"
        if ratio < 2.0:
            return "Overvalued by NVT"
        return "Significantly overvalued by NVT — declining usage or speculative bubble"

    @staticmethod
    def _confidence(data: CryptoValuationData) -> float:
        score = 40.0
        if data.transaction_volume_24h > 1e9:
            score += 15
        if data.active_addresses_24h > 100_000:
            score += 15
        if len(data.historical_nvt) >= 30:
            score += 15
        if data.market_cap > 10e9:
            score += 15
        return min(100.0, score)


# ---------------------------------------------------------------------------
# 2.  Stock-to-Flow  (PlanB model — scarcity valuation)
# ---------------------------------------------------------------------------


class CryptoStockToFlowModel:
    """
    Stock-to-Flow ratio — scarcity-based valuation for supply-capped assets.

    S2F = circulating_supply / annual_issuance
    Model Price = exp(a) × S2F^b

    Fitted coefficients from PlanB's original 2019 regression on BTC:
      a ≈ 14.6, b ≈ 3.3  →  Model Price = e^14.6 × S2F^3.3

    This model is most applicable to Bitcoin and other supply-capped PoW coins.
    It is NOT applicable to inflationary tokens without a supply cap.
    """

    # Regression coefficients (ln(price) = a + b × ln(S2F))
    A = 14.6
    B = 3.3

    def analyze(self, data: CryptoValuationData) -> dict[str, Any]:
        if data.annual_issuance <= 0:
            return self._no_issuance_fallback(data)

        if data.circulating_supply <= 0:
            return {
                "model": "crypto_stock_to_flow",
                "error": "Supply data unavailable",
                "confidence": 0.0,
            }

        s2f = data.circulating_supply / data.annual_issuance

        # Model price using regression
        model_price = math.exp(self.A) * (s2f**self.B) / 1e8  # normalise
        # More conservative: use log-linear with known anchors
        # BTC S2F ~56 after halving 2024, model ~$100k
        if data.symbol == "BTC":
            model_price = self._btc_s2f_model(s2f)

        upside = (model_price - data.price_usd) / data.price_usd if data.price_usd else 0

        # Supply scarcity ratio
        supply_ratio = data.circulating_supply / data.max_supply if data.max_supply else None

        return {
            "model": "crypto_stock_to_flow",
            "stock_to_flow": round(s2f, 2),
            "model_price": round(model_price, 2),
            "current_price": round(data.price_usd, 2),
            "upside_potential": round(upside, 4),
            "supply_mined_pct": round(supply_ratio * 100, 2) if supply_ratio else None,
            "years_to_full_supply": (
                round((data.max_supply - data.circulating_supply) / data.annual_issuance, 1)
                if data.max_supply and data.annual_issuance > 0
                else None
            ),
            "assessment": self._assess(s2f, upside),
            "confidence": self._confidence(data),
        }

    @staticmethod
    def _btc_s2f_model(s2f: float) -> float:
        """BTC-specific S2F model with calibrated anchors.

        Uses known data points:
        - S2F ~25 (pre-2020 halving) → ~$10k
        - S2F ~50 (post-2020 halving) → ~$50k
        - S2F ~56 (post-2024 halving) → ~$80-100k
        """
        return 0.4 * (s2f**3.0)

    def _no_issuance_fallback(self, data: CryptoValuationData) -> dict[str, Any]:
        """Handle fully-minted coins or unknown issuance."""
        if data.max_supply and data.circulating_supply >= data.max_supply * 0.99:
            return {
                "model": "crypto_stock_to_flow",
                "stock_to_flow": float("inf"),
                "assessment": "Fully minted — maximum scarcity (S2F = ∞)",
                "supply_mined_pct": 100.0,
                "confidence": 50.0,
            }
        return {
            "model": "crypto_stock_to_flow",
            "error": "Annual issuance data unavailable — S2F not computable",
            "confidence": 0.0,
        }

    @staticmethod
    def _assess(s2f: float, upside: float) -> str:
        if s2f > 50:
            scarcity = "Very high scarcity"
        elif s2f > 20:
            scarcity = "Moderate scarcity"
        else:
            scarcity = "Low scarcity"

        if upside > 0.5:
            return f"{scarcity} — significantly below S2F model"
        if upside > 0.1:
            return f"{scarcity} — below S2F model"
        if upside > -0.1:
            return f"{scarcity} — near S2F model"
        return f"{scarcity} — above S2F model"

    @staticmethod
    def _confidence(data: CryptoValuationData) -> float:
        score = 30.0
        if data.max_supply and data.max_supply > 0:
            score += 20  # supply cap is fundamental to S2F
        if data.annual_issuance > 0:
            score += 20
        if data.symbol == "BTC":
            score += 20  # S2F was designed for BTC
        if data.market_cap > 50e9:
            score += 10
        return min(100.0, score)


# ---------------------------------------------------------------------------
# 3.  Metcalfe's Law  (network-effect valuation)
# ---------------------------------------------------------------------------


class CryptoMetcalfeModel:
    """
    Metcalfe's Law — network value proportional to n² (active addresses).

    V ∝ n²  where n = active addresses

    Generalised Metcalfe: V ∝ n^α  with α calibrated per network
    (typically 1.5–2.0 for crypto networks per academic research).

    Reference: Zhang et al. (2017), "Metcalfe's Law in Crypto"
    """

    # Calibrated exponents per network (from empirical fits)
    EXPONENTS: dict[str, float] = {
        "BTC": 1.69,
        "ETH": 1.43,
        "DEFAULT": 1.5,
    }

    # Calibration constants (ln(market_cap) = c + α × ln(active_addr))
    CONSTANTS: dict[str, float] = {
        "BTC": 4.0,
        "ETH": 5.5,
        "DEFAULT": 5.0,
    }

    def analyze(self, data: CryptoValuationData) -> dict[str, Any]:
        if data.active_addresses_24h <= 0:
            return {
                "model": "crypto_metcalfe",
                "error": "Active address data unavailable",
                "confidence": 0.0,
            }

        alpha = self.EXPONENTS.get(data.symbol, self.EXPONENTS["DEFAULT"])
        c = self.CONSTANTS.get(data.symbol, self.CONSTANTS["DEFAULT"])

        n = data.active_addresses_24h
        model_market_cap = math.exp(c) * (n**alpha)

        model_price = model_market_cap / data.circulating_supply if data.circulating_supply else 0
        upside = (model_price - data.price_usd) / data.price_usd if data.price_usd else 0

        return {
            "model": "crypto_metcalfe",
            "active_addresses": n,
            "metcalfe_exponent": alpha,
            "model_market_cap": round(model_market_cap, 2),
            "model_price": round(model_price, 2),
            "current_price": round(data.price_usd, 2),
            "upside_potential": round(upside, 4),
            "assessment": self._assess(upside),
            "confidence": self._confidence(data),
        }

    @staticmethod
    def _assess(upside: float) -> str:
        if upside > 0.5:
            return "Significantly undervalued by Metcalfe — network usage outpacing price"
        if upside > 0.1:
            return "Undervalued by Metcalfe"
        if upside > -0.1:
            return "Fairly valued by Metcalfe"
        if upside > -0.5:
            return "Overvalued by Metcalfe"
        return "Significantly overvalued — price far exceeds network fundamentals"

    @staticmethod
    def _confidence(data: CryptoValuationData) -> float:
        score = 30.0
        if data.active_addresses_24h > 500_000:
            score += 20
        elif data.active_addresses_24h > 50_000:
            score += 10
        if len(data.historical_active_addresses) >= 30:
            score += 20
        if data.market_cap > 10e9:
            score += 15
        if data.symbol in ("BTC", "ETH"):
            score += 15  # well-studied networks
        return min(100.0, score)


# ---------------------------------------------------------------------------
# 4.  Supply Analysis
# ---------------------------------------------------------------------------


class CryptoSupplyAnalysis:
    """
    Circulating vs max supply, fully diluted valuation, and dilution risk.

    Key metrics:
    - FDV / Market Cap ratio  (dilution risk)
    - Supply mined %  (scarcity floor)
    - Staking lock-up ratio  (reduces effective circulating supply)
    """

    def analyze(self, data: CryptoValuationData) -> dict[str, Any]:
        if data.circulating_supply <= 0 or data.price_usd <= 0:
            return {
                "model": "crypto_supply_analysis",
                "error": "Supply or price data unavailable",
                "confidence": 0.0,
            }

        market_cap = data.price_usd * data.circulating_supply
        fdv = data.price_usd * data.max_supply if data.max_supply else None
        fdv_ratio = fdv / market_cap if fdv and market_cap else None
        supply_mined = data.circulating_supply / data.max_supply * 100 if data.max_supply else None

        # Effective circulating supply (account for staking lock-up)
        effective_supply = data.circulating_supply * (1 - data.staking_ratio)
        effective_market_cap = data.price_usd * effective_supply

        result: dict[str, Any] = {
            "model": "crypto_supply_analysis",
            "circulating_supply": data.circulating_supply,
            "max_supply": data.max_supply,
            "supply_mined_pct": round(supply_mined, 2) if supply_mined else None,
            "market_cap": round(market_cap, 2),
            "fully_diluted_valuation": round(fdv, 2) if fdv else None,
            "fdv_to_mcap_ratio": round(fdv_ratio, 2) if fdv_ratio else None,
            "staking_ratio_pct": round(data.staking_ratio * 100, 2),
            "effective_circulating_supply": round(effective_supply, 2),
            "effective_market_cap": round(effective_market_cap, 2),
        }

        # Dilution risk assessment
        if fdv_ratio:
            if fdv_ratio > 5:
                result["dilution_risk"] = "VERY HIGH — >80% supply not yet circulating"
            elif fdv_ratio > 2:
                result["dilution_risk"] = "HIGH — significant future dilution"
            elif fdv_ratio > 1.3:
                result["dilution_risk"] = "MODERATE"
            else:
                result["dilution_risk"] = "LOW — most supply already circulating"
        else:
            result["dilution_risk"] = "UNKNOWN — no max supply cap"

        result["assessment"] = self._assess(supply_mined, fdv_ratio, data.staking_ratio)
        result["confidence"] = self._confidence(data)
        return result

    @staticmethod
    def _assess(
        supply_mined: float | None,
        fdv_ratio: float | None,
        staking_ratio: float,
    ) -> str:
        parts: list[str] = []
        if supply_mined is not None:
            if supply_mined > 90:
                parts.append("High scarcity (>90% mined)")
            elif supply_mined > 50:
                parts.append("Moderate supply emission remaining")
            else:
                parts.append("Significant future supply inflation")

        if fdv_ratio and fdv_ratio > 3:
            parts.append("high dilution risk")
        if staking_ratio > 0.5:
            parts.append(f"{staking_ratio * 100:.0f}% locked in staking")

        return "; ".join(parts) if parts else "Insufficient data for assessment"

    @staticmethod
    def _confidence(data: CryptoValuationData) -> float:
        score = 50.0
        if data.max_supply and data.max_supply > 0:
            score += 20
        if data.staking_ratio > 0:
            score += 10
        if data.market_cap > 1e9:
            score += 10
        if data.circulating_supply > 0:
            score += 10
        return min(100.0, score)


# ---------------------------------------------------------------------------
# Composite Crypto Valuation
# ---------------------------------------------------------------------------


def composite_crypto_valuation(data: CryptoValuationData) -> dict[str, Any]:
    """Run all applicable crypto models and produce a weighted composite.

    Weight allocation:
    - NVT: 30%  (if tx volume available)
    - S2F: 25%  (if supply-capped)
    - Metcalfe: 25%  (if active addresses available)
    - Supply: 20%  (always runs)
    """
    from src.models.valuation_registry import get_default_weights

    models: list[tuple[str, Any]] = [
        ("crypto_nvt", CryptoNVTModel()),
        ("crypto_stock_to_flow", CryptoStockToFlowModel()),
        ("crypto_metcalfe", CryptoMetcalfeModel()),
        ("crypto_supply_analysis", CryptoSupplyAnalysis()),
    ]

    results: list[dict[str, Any]] = []
    intrinsic_values: list[tuple[float, float]] = []  # (value, weight)

    weights = get_default_weights("crypto")

    for name, model in models:
        try:
            r = model.analyze(data)
            results.append(r)
            iv = r.get("intrinsic_value") or r.get("model_price")
            if iv and iv > 0 and not r.get("error"):
                w = weights.get(name, 0.25)
                intrinsic_values.append((iv, w))
        except Exception as e:
            logger.warning("Crypto model %s failed for %s: %s", name, data.symbol, e)
            results.append({"model": name, "error": str(e), "confidence": 0})

    # Weighted composite intrinsic value
    if intrinsic_values:
        total_w = sum(w for _, w in intrinsic_values)
        composite_price = sum(v * w for v, w in intrinsic_values) / total_w if total_w else 0
    else:
        composite_price = data.price_usd

    upside = (composite_price - data.price_usd) / data.price_usd if data.price_usd else 0
    avg_conf = sum(r.get("confidence", 0) for r in results) / len(results) if results else 0

    return {
        "ticker": data.symbol,
        "asset_class": "crypto",
        "composite_value": round(composite_price, 4),
        "current_price": round(data.price_usd, 4),
        "upside_potential": round(upside, 4),
        "recommendation": _recommendation(upside),
        "confidence": round(avg_conf, 1),
        "models": results,
    }


def _recommendation(upside: float) -> str:
    if upside > 0.30:
        return "STRONG_BUY"
    if upside > 0.10:
        return "BUY"
    if upside > -0.10:
        return "HOLD"
    if upside > -0.30:
        return "SELL"
    return "STRONG_SELL"
