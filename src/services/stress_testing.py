"""
Stress Testing & Scenario Analysis Service (Phase N.3)

Provides portfolio stress testing capabilities:
- N.3.1: Historical scenario replay (2008, COVID, 2022, dot-com)
- N.3.2: Custom scenario builder
- N.3.3: Factor stress testing
- N.3.4: Correlation breakdown analysis
- N.3.5: VaR/CVaR stress enhancement
"""

import logging
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)

# =============================================================================
# TICKER → SECTOR MAPPING (simplified)
# =============================================================================

TICKER_SECTOR_MAP: dict[str, str] = {
    # Technology
    "AAPL": "technology",
    "MSFT": "technology",
    "GOOGL": "technology",
    "GOOG": "technology",
    "META": "technology",
    "NVDA": "technology",
    "AMZN": "technology",
    "TSLA": "consumer_discretionary",
    "AMD": "technology",
    "INTC": "technology",
    "CRM": "technology",
    "ADBE": "technology",
    "NFLX": "technology",
    "ORCL": "technology",
    "CSCO": "technology",
    "AVGO": "technology",
    "QCOM": "technology",
    # Financials
    "JPM": "financials",
    "BAC": "financials",
    "WFC": "financials",
    "GS": "financials",
    "MS": "financials",
    "C": "financials",
    "BRK.B": "financials",
    "V": "financials",
    "MA": "financials",
    "AXP": "financials",
    # Healthcare
    "JNJ": "healthcare",
    "UNH": "healthcare",
    "PFE": "healthcare",
    "ABBV": "healthcare",
    "MRK": "healthcare",
    "LLY": "healthcare",
    "TMO": "healthcare",
    "ABT": "healthcare",
    # Consumer Staples
    "PG": "consumer_staples",
    "KO": "consumer_staples",
    "PEP": "consumer_staples",
    "WMT": "consumer_staples",
    "COST": "consumer_staples",
    "CL": "consumer_staples",
    # Energy
    "XOM": "energy",
    "CVX": "energy",
    "COP": "energy",
    "SLB": "energy",
    "EOG": "energy",
    # Industrials
    "CAT": "industrials",
    "BA": "industrials",
    "HON": "industrials",
    "UPS": "industrials",
    "GE": "industrials",
    "MMM": "industrials",
    "DE": "industrials",
    # Utilities
    "NEE": "utilities",
    "DUK": "utilities",
    "SO": "utilities",
    "D": "utilities",
    # Real Estate
    "AMT": "real_estate",
    "PLD": "real_estate",
    "CCI": "real_estate",
    "SPG": "real_estate",
    "O": "real_estate",
    # Materials
    "LIN": "materials",
    "APD": "materials",
    "SHW": "materials",
    "NEM": "materials",
    "FCX": "materials",
    # Consumer Discretionary
    "HD": "consumer_discretionary",
    "MCD": "consumer_discretionary",
    "NKE": "consumer_discretionary",
    "SBUX": "consumer_discretionary",
    "TGT": "consumer_discretionary",
    "LOW": "consumer_discretionary",
}

DEFAULT_SECTOR = "technology"


# =============================================================================
# HISTORICAL SCENARIOS
# =============================================================================

HISTORICAL_SCENARIOS: dict[str, dict[str, Any]] = {
    "2008_financial_crisis": {
        "name": "2008 Financial Crisis",
        "description": "Global financial meltdown triggered by subprime mortgage crisis",
        "period": "Sep 2008 - Mar 2009",
        "market_return": -0.55,
        "sector_shocks": {
            "financials": -0.83,
            "real_estate": -0.65,
            "consumer_discretionary": -0.55,
            "industrials": -0.50,
            "technology": -0.45,
            "energy": -0.40,
            "materials": -0.45,
            "healthcare": -0.25,
            "consumer_staples": -0.15,
            "utilities": -0.20,
        },
        "correlation_spike": 0.85,
        "volatility_multiplier": 3.5,
        "recovery_months": 48,
    },
    "2020_covid_crash": {
        "name": "2020 COVID Crash",
        "period": "Feb 2020 - Mar 2020",
        "description": "Pandemic-driven market crash with fastest 30% decline in history",
        "market_return": -0.34,
        "sector_shocks": {
            "energy": -0.60,
            "real_estate": -0.40,
            "financials": -0.38,
            "industrials": -0.35,
            "consumer_discretionary": -0.30,
            "materials": -0.28,
            "technology": -0.20,
            "healthcare": -0.10,
            "consumer_staples": -0.08,
            "utilities": -0.12,
        },
        "correlation_spike": 0.90,
        "volatility_multiplier": 4.0,
        "recovery_months": 5,
    },
    "2022_rate_hikes": {
        "name": "2022 Rate Hike Cycle",
        "period": "Jan 2022 - Dec 2022",
        "description": "Aggressive Fed rate hikes to combat inflation",
        "market_return": -0.19,
        "sector_shocks": {
            "technology": -0.33,
            "consumer_discretionary": -0.37,
            "real_estate": -0.28,
            "financials": -0.12,
            "healthcare": -0.05,
            "energy": 0.60,
            "utilities": 0.01,
            "consumer_staples": -0.01,
            "industrials": -0.07,
            "materials": -0.13,
        },
        "correlation_spike": 0.70,
        "volatility_multiplier": 2.0,
        "recovery_months": 14,
    },
    "dotcom_bubble": {
        "name": "Dot-Com Bubble Burst",
        "period": "Mar 2000 - Oct 2002",
        "description": "Technology sector collapse after speculative bubble",
        "market_return": -0.49,
        "sector_shocks": {
            "technology": -0.78,
            "consumer_discretionary": -0.40,
            "industrials": -0.30,
            "financials": -0.20,
            "healthcare": -0.10,
            "energy": 0.05,
            "consumer_staples": 0.10,
            "utilities": 0.02,
            "materials": -0.15,
            "real_estate": -0.05,
        },
        "correlation_spike": 0.65,
        "volatility_multiplier": 2.5,
        "recovery_months": 56,
    },
}

# =============================================================================
# FACTOR DEFINITIONS
# =============================================================================

FACTOR_DEFINITIONS: dict[str, dict[str, Any]] = {
    "momentum": {
        "name": "Momentum",
        "description": "Trend-following factor — winners continue winning",
        "typical_premium": 0.06,
        "sector_sensitivity": {
            "technology": 1.4,
            "consumer_discretionary": 1.2,
            "financials": 1.0,
            "industrials": 0.9,
            "healthcare": 0.7,
            "consumer_staples": 0.4,
            "utilities": 0.3,
            "energy": 1.1,
            "materials": 0.8,
            "real_estate": 0.6,
        },
    },
    "value": {
        "name": "Value",
        "description": "Buy cheap, sell expensive — price-to-fundamentals",
        "typical_premium": 0.04,
        "sector_sensitivity": {
            "financials": 1.3,
            "energy": 1.2,
            "industrials": 1.0,
            "materials": 1.0,
            "consumer_discretionary": 0.9,
            "healthcare": 0.8,
            "consumer_staples": 0.7,
            "real_estate": 0.8,
            "technology": 0.5,
            "utilities": 0.6,
        },
    },
    "quality": {
        "name": "Quality",
        "description": "High profitability, low debt, stable earnings",
        "typical_premium": 0.03,
        "sector_sensitivity": {
            "technology": 1.2,
            "healthcare": 1.1,
            "consumer_staples": 1.0,
            "industrials": 0.9,
            "financials": 0.8,
            "consumer_discretionary": 0.7,
            "utilities": 0.6,
            "materials": 0.7,
            "energy": 0.5,
            "real_estate": 0.6,
        },
    },
    "size": {
        "name": "Size (Small-Cap)",
        "description": "Small-cap premium — smaller firms earn higher returns",
        "typical_premium": 0.02,
        "sector_sensitivity": {
            "technology": 1.3,
            "consumer_discretionary": 1.1,
            "industrials": 1.0,
            "healthcare": 1.0,
            "materials": 0.9,
            "financials": 0.8,
            "energy": 0.7,
            "consumer_staples": 0.5,
            "utilities": 0.4,
            "real_estate": 0.6,
        },
    },
    "volatility": {
        "name": "Low Volatility",
        "description": "Low-volatility anomaly — less risky stocks outperform",
        "typical_premium": 0.02,
        "sector_sensitivity": {
            "utilities": 1.4,
            "consumer_staples": 1.3,
            "healthcare": 1.1,
            "real_estate": 1.0,
            "financials": 0.8,
            "industrials": 0.7,
            "materials": 0.6,
            "consumer_discretionary": 0.5,
            "energy": 0.5,
            "technology": 0.4,
        },
    },
}


def _get_sector(ticker: str) -> str:
    """Look up sector for a ticker, default to technology."""
    return TICKER_SECTOR_MAP.get(ticker.upper(), DEFAULT_SECTOR)


def _normalize_holdings(
    holdings: list[dict[str, Any]],
) -> tuple[list[dict[str, Any]], float]:
    """Normalise raw holdings into a consistent format and compute total value.

    Returns (normalised_holdings, total_portfolio_value).
    Each normalised holding has: ticker, weight, value, sector.
    """
    total_value = 0.0
    for h in holdings:
        v = float(h.get("value") or h.get("current_value") or 0)
        total_value += v

    if total_value <= 0:
        # Fall back to equal-weighting if no value information
        total_value = 100_000.0
        n = len(holdings) or 1
        equal_val = total_value / n
        return [
            {
                "ticker": h.get("ticker", "UNKNOWN"),
                "weight": 1.0 / n,
                "value": equal_val,
                "sector": _get_sector(h.get("ticker", "")),
            }
            for h in holdings
        ], total_value

    normalised = []
    for h in holdings:
        v = float(h.get("value") or h.get("current_value") or 0)
        normalised.append(
            {
                "ticker": h.get("ticker", "UNKNOWN"),
                "weight": v / total_value if total_value else 0,
                "value": v,
                "sector": _get_sector(h.get("ticker", "")),
            }
        )
    return normalised, total_value


# =============================================================================
# STRESS TESTING SERVICE
# =============================================================================


class StressTestingService:
    """Portfolio stress testing and scenario analysis engine."""

    # -----------------------------------------------------------------
    # N.3.1  Historical Scenario Replay
    # -----------------------------------------------------------------

    def historical_scenario(
        self,
        portfolio_holdings: list[dict[str, Any]],
        scenario_name: str,
    ) -> dict[str, Any]:
        """Replay a historical crisis scenario on the portfolio.

        Args:
            portfolio_holdings: List of holdings with ticker/value/weight.
            scenario_name: Key in HISTORICAL_SCENARIOS.

        Returns:
            Dict with projected_return, max_drawdown, recovery estimate,
            per-holding impacts, and risk metrics.
        """
        scenario = HISTORICAL_SCENARIOS.get(scenario_name)
        if not scenario:
            available = list(HISTORICAL_SCENARIOS.keys())
            raise ValueError(f"Unknown scenario '{scenario_name}'. Available: {available}")

        holdings, total_value = _normalize_holdings(portfolio_holdings)
        sector_shocks = scenario["sector_shocks"]

        # Per-holding impact
        holdings_impact: list[dict[str, Any]] = []
        weighted_return = 0.0

        for h in holdings:
            shock = sector_shocks.get(h["sector"], scenario["market_return"])
            holding_impact = h["value"] * shock
            holdings_impact.append(
                {
                    "ticker": h["ticker"],
                    "weight": round(h["weight"], 4),
                    "sector": h["sector"],
                    "projected_return": round(shock, 4),
                    "impact": round(holding_impact, 2),
                }
            )
            weighted_return += h["weight"] * shock

        max_drawdown = scenario["market_return"] * (
            1 + (scenario["volatility_multiplier"] - 1) * 0.3
        )
        portfolio_impact = total_value * weighted_return

        # Stressed VaR/CVaR estimates (simple parametric)
        vol = abs(weighted_return) * scenario["volatility_multiplier"] * 0.3
        stressed_var_95 = weighted_return - 1.645 * vol
        stressed_cvar_95 = weighted_return - 2.063 * vol

        # Sector impact summary
        sector_impacts: dict[str, float] = {}
        for h in holdings_impact:
            sector_impacts[h["sector"]] = h["projected_return"]

        return {
            "scenario": scenario_name,
            "scenario_name": scenario["name"],
            "description": scenario["description"],
            "period": scenario["period"],
            "projected_return": round(weighted_return, 4),
            "max_drawdown": round(max_drawdown, 4),
            "recovery_time_months": scenario["recovery_months"],
            "portfolio_impact": round(portfolio_impact, 2),
            "total_portfolio_value": round(total_value, 2),
            "risk_metrics": {
                "stressed_var_95": round(stressed_var_95, 4),
                "stressed_cvar_95": round(stressed_cvar_95, 4),
                "correlation_spike": scenario["correlation_spike"],
                "volatility_multiplier": scenario["volatility_multiplier"],
            },
            "sector_impacts": sector_impacts,
            "holdings_impact": holdings_impact,
        }

    # -----------------------------------------------------------------
    # N.3.2  Custom Scenario Builder
    # -----------------------------------------------------------------

    def custom_scenario(
        self,
        portfolio_holdings: list[dict[str, Any]],
        params: dict[str, Any],
    ) -> dict[str, Any]:
        """Build and apply a user-defined stress scenario.

        Args:
            portfolio_holdings: List of holdings.
            params: Dict with optional keys:
                - market_drop_pct (float): Overall market drop, e.g. 0.30 for -30%.
                - sector_rotations (dict[str, float]): Per-sector shocks.
                - rate_change_bps (int): Interest rate change in basis points.
                - inflation_spike_pct (float): Inflation shock, e.g. 0.03 for +3%.

        Returns:
            Analysis result dict.
        """
        holdings, total_value = _normalize_holdings(portfolio_holdings)

        market_drop = float(params.get("market_drop_pct", 0.20))
        sector_rotations: dict[str, float] = params.get("sector_rotations", {})
        rate_change_bps = int(params.get("rate_change_bps", 0))
        inflation_spike = float(params.get("inflation_spike_pct", 0.0))

        # Rate sensitivity by sector (bps → return impact)
        rate_sensitivity = {
            "technology": -0.0004,
            "real_estate": -0.0006,
            "utilities": -0.0005,
            "financials": 0.0002,
            "consumer_discretionary": -0.0003,
            "industrials": -0.0002,
            "healthcare": -0.0001,
            "consumer_staples": -0.0001,
            "energy": 0.0001,
            "materials": -0.0002,
        }

        # Inflation sensitivity by sector
        inflation_sensitivity = {
            "energy": 0.5,
            "materials": 0.3,
            "real_estate": -0.4,
            "technology": -0.3,
            "consumer_discretionary": -0.5,
            "financials": 0.1,
            "industrials": -0.1,
            "healthcare": -0.1,
            "consumer_staples": 0.0,
            "utilities": -0.2,
        }

        holdings_impact: list[dict[str, Any]] = []
        weighted_return = 0.0

        for h in holdings:
            sector = h["sector"]

            # Base market drop
            shock = -market_drop

            # Sector rotation overlay
            shock += sector_rotations.get(sector, 0.0)

            # Rate change impact
            rate_sens = rate_sensitivity.get(sector, -0.0002)
            shock += rate_sens * rate_change_bps

            # Inflation impact
            infl_sens = inflation_sensitivity.get(sector, 0.0)
            shock += infl_sens * inflation_spike

            holding_impact = h["value"] * shock
            holdings_impact.append(
                {
                    "ticker": h["ticker"],
                    "weight": round(h["weight"], 4),
                    "sector": sector,
                    "projected_return": round(shock, 4),
                    "impact": round(holding_impact, 2),
                }
            )
            weighted_return += h["weight"] * shock

        portfolio_impact = total_value * weighted_return

        # Estimate max drawdown (custom scenarios have ~1.5x peak-to-trough)
        max_drawdown = weighted_return * 1.5

        # Rough recovery estimate (months ≈ 12 * severity²)
        severity = abs(weighted_return)
        recovery_months = max(3, int(12 * severity * 4))

        return {
            "scenario": "custom",
            "scenario_name": "Custom Scenario",
            "description": (
                f"Market drop {market_drop:.0%}, "
                f"rate change {rate_change_bps:+d}bps, "
                f"inflation spike {inflation_spike:+.1%}"
            ),
            "parameters": {
                "market_drop_pct": market_drop,
                "sector_rotations": sector_rotations,
                "rate_change_bps": rate_change_bps,
                "inflation_spike_pct": inflation_spike,
            },
            "projected_return": round(weighted_return, 4),
            "max_drawdown": round(max_drawdown, 4),
            "recovery_time_months": recovery_months,
            "portfolio_impact": round(portfolio_impact, 2),
            "total_portfolio_value": round(total_value, 2),
            "risk_metrics": {
                "stressed_var_95": round(weighted_return - 1.645 * abs(weighted_return) * 0.4, 4),
                "stressed_cvar_95": round(weighted_return - 2.063 * abs(weighted_return) * 0.4, 4),
            },
            "sector_impacts": {h["sector"]: h["projected_return"] for h in holdings_impact},
            "holdings_impact": holdings_impact,
        }

    # -----------------------------------------------------------------
    # N.3.3  Factor Stress Testing
    # -----------------------------------------------------------------

    def factor_stress_test(
        self,
        portfolio_holdings: list[dict[str, Any]],
        factor_name: str,
        reversal_magnitude: float = 1.0,
    ) -> dict[str, Any]:
        """Simulate factor premium reversal on the portfolio.

        Args:
            portfolio_holdings: List of holdings.
            factor_name: One of momentum, value, quality, size, volatility.
            reversal_magnitude: How many multiples of the factor premium reverse
                                (1.0 = full reversal, 2.0 = double reversal).

        Returns:
            Analysis result dict.
        """
        factor = FACTOR_DEFINITIONS.get(factor_name)
        if not factor:
            available = list(FACTOR_DEFINITIONS.keys())
            raise ValueError(f"Unknown factor '{factor_name}'. Available: {available}")

        holdings, total_value = _normalize_holdings(portfolio_holdings)

        premium = factor["typical_premium"]
        sector_sens = factor["sector_sensitivity"]

        holdings_impact: list[dict[str, Any]] = []
        weighted_return = 0.0

        for h in holdings:
            sensitivity = sector_sens.get(h["sector"], 0.5)
            # Reversal = losing the premium × sensitivity × magnitude
            shock = -premium * sensitivity * reversal_magnitude
            holding_impact = h["value"] * shock
            holdings_impact.append(
                {
                    "ticker": h["ticker"],
                    "weight": round(h["weight"], 4),
                    "sector": h["sector"],
                    "factor_sensitivity": round(sensitivity, 2),
                    "projected_return": round(shock, 4),
                    "impact": round(holding_impact, 2),
                }
            )
            weighted_return += h["weight"] * shock

        portfolio_impact = total_value * weighted_return

        return {
            "scenario": "factor_stress",
            "scenario_name": f"{factor['name']} Factor Reversal",
            "description": (
                f"{factor['description']} — simulating {reversal_magnitude:.1f}x "
                f"premium reversal ({premium:.1%} typical premium)"
            ),
            "factor": factor_name,
            "reversal_magnitude": reversal_magnitude,
            "typical_premium": premium,
            "projected_return": round(weighted_return, 4),
            "portfolio_impact": round(portfolio_impact, 2),
            "total_portfolio_value": round(total_value, 2),
            "risk_metrics": {
                "factor_exposure": round(
                    sum(h["weight"] * sector_sens.get(h["sector"], 0.5) for h in holdings),
                    4,
                ),
                "max_factor_loss": round(-premium * reversal_magnitude, 4),
            },
            "holdings_impact": holdings_impact,
        }

    # -----------------------------------------------------------------
    # N.3.4  Correlation Breakdown Analysis
    # -----------------------------------------------------------------

    def correlation_breakdown(
        self,
        portfolio_holdings: list[dict[str, Any]],
        target_correlation: float = 0.95,
    ) -> dict[str, Any]:
        """Model portfolio impact when correlations spike toward 1.0.

        When correlations increase, diversification benefit shrinks and
        portfolio volatility rises.  We estimate the increase in portfolio
        risk using a simplified equal-correlation model.

        Args:
            portfolio_holdings: List of holdings.
            target_correlation: Stressed pairwise correlation (0.0–1.0).

        Returns:
            Analysis result dict with diversification loss metrics.
        """
        target_correlation = max(0.0, min(1.0, target_correlation))
        holdings, total_value = _normalize_holdings(portfolio_holdings)
        n = len(holdings)

        if n == 0:
            return {"error": "No holdings provided"}

        weights = np.array([h["weight"] for h in holdings])

        # Assume baseline individual volatility ~20% and normal correlation ~0.30
        baseline_vol = 0.20
        normal_correlation = 0.30

        # Portfolio vol under normal correlation
        # σ_p² = Σwᵢ²σ² + Σᵢ≠ⱼ wᵢwⱼρσ²
        w_sq_sum = float(np.sum(weights**2))
        w_cross_sum = float(np.sum(weights) ** 2 - w_sq_sum)

        normal_port_var = (
            w_sq_sum * baseline_vol**2 + w_cross_sum * normal_correlation * baseline_vol**2
        )
        normal_port_vol = float(np.sqrt(max(normal_port_var, 0)))

        # Portfolio vol under stressed correlation
        stressed_port_var = (
            w_sq_sum * baseline_vol**2 + w_cross_sum * target_correlation * baseline_vol**2
        )
        stressed_port_vol = float(np.sqrt(max(stressed_port_var, 0)))

        # Diversification ratio
        undiversified_vol = float(np.sum(weights * baseline_vol))
        normal_div_ratio = normal_port_vol / undiversified_vol if undiversified_vol else 1.0
        stressed_div_ratio = stressed_port_vol / undiversified_vol if undiversified_vol else 1.0

        vol_increase = (stressed_port_vol / normal_port_vol - 1) if normal_port_vol else 0
        diversification_loss = (
            1 - (stressed_div_ratio / normal_div_ratio) if normal_div_ratio else 0
        )

        # Implied VaR at 95% confidence (1-day, scaled to annual by *√252 already baked in vol)
        normal_var_95 = -1.645 * normal_port_vol
        stressed_var_95 = -1.645 * stressed_port_vol

        return {
            "scenario": "correlation_breakdown",
            "scenario_name": "Correlation Breakdown",
            "description": (
                f"All pairwise correlations spike from {normal_correlation:.2f} "
                f"to {target_correlation:.2f}"
            ),
            "target_correlation": target_correlation,
            "normal_correlation": normal_correlation,
            "num_holdings": n,
            "total_portfolio_value": round(total_value, 2),
            "risk_metrics": {
                "normal_portfolio_vol": round(normal_port_vol, 4),
                "stressed_portfolio_vol": round(stressed_port_vol, 4),
                "volatility_increase_pct": round(vol_increase, 4),
                "normal_var_95": round(normal_var_95, 4),
                "stressed_var_95": round(stressed_var_95, 4),
                "var_increase_pct": round(
                    (stressed_var_95 / normal_var_95 - 1) if normal_var_95 else 0, 4
                ),
                "normal_diversification_ratio": round(normal_div_ratio, 4),
                "stressed_diversification_ratio": round(stressed_div_ratio, 4),
                "diversification_loss_pct": round(diversification_loss, 4),
            },
            "portfolio_impact": round(
                total_value * stressed_var_95 - total_value * normal_var_95, 2
            ),
        }

    # -----------------------------------------------------------------
    # N.3.5  Stressed VaR / CVaR
    # -----------------------------------------------------------------

    def stressed_var(
        self,
        portfolio_holdings: list[dict[str, Any]],
        var_confidence: float = 0.95,
        stressed_volatility_multiplier: float = 2.0,
    ) -> dict[str, Any]:
        """Calculate VaR and CVaR under a stressed volatility regime.

        Uses a simple parametric approach: multiply normal volatility by the
        stress multiplier and recalculate VaR/CVaR.

        Args:
            portfolio_holdings: List of holdings.
            var_confidence: Confidence level (0.90, 0.95, 0.99).
            stressed_volatility_multiplier: How much vol increases (e.g. 2.0 = 2x).

        Returns:
            Dict with normal and stressed VaR/CVaR.
        """
        holdings, total_value = _normalize_holdings(portfolio_holdings)

        if not holdings:
            return {"error": "No holdings provided"}

        weights = np.array([h["weight"] for h in holdings])

        # Sector-level base volatilities (annualised)
        sector_vols = {
            "technology": 0.28,
            "consumer_discretionary": 0.25,
            "energy": 0.32,
            "financials": 0.24,
            "healthcare": 0.20,
            "industrials": 0.22,
            "materials": 0.24,
            "consumer_staples": 0.14,
            "utilities": 0.15,
            "real_estate": 0.22,
        }

        # Individual holding vols
        vols = np.array([sector_vols.get(h["sector"], 0.22) for h in holdings])

        # Normal portfolio vol (assume ~0.30 avg correlation)
        avg_corr = 0.30
        port_var_normal = float(
            np.sum((weights * vols) ** 2)
            + avg_corr * (np.sum(weights * vols) ** 2 - np.sum((weights * vols) ** 2))
        )
        port_vol_normal = float(np.sqrt(max(port_var_normal, 0)))

        # Stressed portfolio vol
        port_vol_stressed = port_vol_normal * stressed_volatility_multiplier

        # Clamp var_confidence to valid range to avoid division by zero
        var_confidence = max(0.5, min(var_confidence, 0.9999))

        # Z-scores
        from scipy.stats import norm as sp_norm  # noqa: PLC0415

        z_var = sp_norm.ppf(var_confidence)
        z_cvar = sp_norm.pdf(z_var) / (1 - var_confidence)

        # Normal metrics
        normal_var = -z_var * port_vol_normal
        normal_cvar = -z_cvar * port_vol_normal

        # Stressed metrics
        stressed_var_val = -z_var * port_vol_stressed
        stressed_cvar_val = -z_cvar * port_vol_stressed

        return {
            "scenario": "stressed_var",
            "scenario_name": f"Stressed VaR ({var_confidence:.0%})",
            "description": (
                f"VaR/CVaR under {stressed_volatility_multiplier:.1f}x volatility stress"
            ),
            "confidence_level": var_confidence,
            "stressed_volatility_multiplier": stressed_volatility_multiplier,
            "total_portfolio_value": round(total_value, 2),
            "risk_metrics": {
                "normal_portfolio_vol": round(port_vol_normal, 4),
                "stressed_portfolio_vol": round(port_vol_stressed, 4),
                "normal_var": round(normal_var, 4),
                "normal_cvar": round(normal_cvar, 4),
                "stressed_var": round(stressed_var_val, 4),
                "stressed_cvar": round(stressed_cvar_val, 4),
                "normal_var_dollars": round(total_value * normal_var, 2),
                "normal_cvar_dollars": round(total_value * normal_cvar, 2),
                "stressed_var_dollars": round(total_value * stressed_var_val, 2),
                "stressed_cvar_dollars": round(total_value * stressed_cvar_val, 2),
            },
        }

    # -----------------------------------------------------------------
    # N.3.5 (cont.)  Reverse Stress Test
    # -----------------------------------------------------------------

    def reverse_stress_test(
        self,
        portfolio_holdings: list[dict[str, Any]],
        target_loss_pct: float = 0.30,
    ) -> dict[str, Any]:
        """Find market conditions that would cause the specified loss.

        Works backwards from a target portfolio loss to determine the
        required market drop and correlation environment.

        Args:
            portfolio_holdings: List of holdings.
            target_loss_pct: Desired loss as positive fraction (0.30 = -30%).

        Returns:
            Dict describing the market conditions needed for the loss.
        """
        holdings, total_value = _normalize_holdings(portfolio_holdings)

        if not holdings:
            return {"error": "No holdings provided"}

        target_loss_pct = abs(target_loss_pct)

        # Determine sector concentration
        sector_weights: dict[str, float] = {}
        for h in holdings:
            sector_weights[h["sector"]] = sector_weights.get(h["sector"], 0) + h["weight"]

        # The most concentrated sector is most vulnerable
        top_sector = max(sector_weights, key=sector_weights.get)  # type: ignore[arg-type]
        top_weight = sector_weights[top_sector]

        # Required uniform market drop if everything falls equally
        required_market_drop = target_loss_pct

        # Sector-specific scenario: if top sector absorbs more of the loss
        if top_weight > 0.3:
            # Concentrated portfolio → top sector falls more, others less
            top_sector_drop = target_loss_pct / top_weight * 0.8
            other_drop = target_loss_pct * 0.2 / (1 - top_weight) if top_weight < 1 else 0
        else:
            top_sector_drop = target_loss_pct * 1.2
            other_drop = target_loss_pct * 0.9

        # Required correlation for loss to occur at given vol
        baseline_vol = 0.20
        required_vol = target_loss_pct / 1.645  # For 95% VaR
        required_corr = min(0.99, max(0.0, (required_vol / baseline_vol) ** 2))

        # Required vol multiplier
        vol_multiplier = required_vol / baseline_vol if baseline_vol else 1

        # Approximate scenario matches
        matching_scenarios = []
        for key, sc in HISTORICAL_SCENARIOS.items():
            if abs(sc["market_return"]) >= target_loss_pct * 0.7:
                matching_scenarios.append(
                    {
                        "scenario": key,
                        "name": sc["name"],
                        "market_return": sc["market_return"],
                        "similarity": round(
                            1 - abs(abs(sc["market_return"]) - target_loss_pct) / target_loss_pct,
                            2,
                        ),
                    }
                )
        matching_scenarios.sort(key=lambda x: x["similarity"], reverse=True)

        return {
            "scenario": "reverse_stress",
            "scenario_name": "Reverse Stress Test",
            "description": (
                f"Market conditions required for a {target_loss_pct:.0%} portfolio loss"
            ),
            "target_loss_pct": round(target_loss_pct, 4),
            "target_loss_dollars": round(total_value * target_loss_pct, 2),
            "total_portfolio_value": round(total_value, 2),
            "required_conditions": {
                "uniform_market_drop": round(required_market_drop, 4),
                "top_sector": top_sector,
                "top_sector_weight": round(top_weight, 4),
                "top_sector_required_drop": round(min(top_sector_drop, 1.0), 4),
                "other_sectors_drop": round(min(other_drop, 1.0), 4),
                "required_correlation": round(required_corr, 4),
                "required_vol_multiplier": round(vol_multiplier, 2),
            },
            "sector_concentration": {
                k: round(v, 4)
                for k, v in sorted(sector_weights.items(), key=lambda x: x[1], reverse=True)
            },
            "similar_historical_scenarios": matching_scenarios[:3],
        }

    # -----------------------------------------------------------------
    # Public: list available scenarios / factors
    # -----------------------------------------------------------------

    @staticmethod
    def list_scenarios() -> list[dict[str, str]]:
        """Return metadata for all available historical scenarios."""
        return [
            {
                "id": key,
                "name": sc["name"],
                "period": sc["period"],
                "description": sc["description"],
                "market_return": sc["market_return"],
            }
            for key, sc in HISTORICAL_SCENARIOS.items()
        ]

    @staticmethod
    def list_factors() -> list[dict[str, Any]]:
        """Return metadata for all available factors."""
        return [
            {
                "id": key,
                "name": f["name"],
                "description": f["description"],
                "typical_premium": f["typical_premium"],
            }
            for key, f in FACTOR_DEFINITIONS.items()
        ]
