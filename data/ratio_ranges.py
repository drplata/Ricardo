"""Reference data for financial ratio ranges by sector / industry.

J.3.3 — Provides the AI Professor with authoritative, sector-specific
benchmarks so explanations include "typical value" context.

Each ratio entry contains:
  - ``market_average``: broad market median
  - ``low`` / ``high``: general healthy-range boundaries
  - ``interpretation``: one-line meaning
  - ``sectors``: dict of sector-specific ``{low, typical, high}`` ranges

Sources: S&P 500 medians (FactSet, Morningstar, Aswath Damodaran)
as of January 2026.  Values are illustrative guidelines, not investment
advice.
"""

from __future__ import annotations

# ── Ratio definitions ────────────────────────────────────────────────────────

RATIO_RANGES: dict[str, dict] = {
    # ── Valuation ─────────────────────────────────────────────────────────
    "pe_ratio": {
        "name": "Price-to-Earnings (P/E)",
        "formula": "Market Price / Earnings Per Share",
        "market_average": 20.0,
        "low": 10.0,
        "high": 30.0,
        "interpretation": "Lower P/E may indicate undervaluation or low growth expectations; higher P/E suggests high growth expectations or overvaluation.",
        "sectors": {
            "technology": {"low": 20, "typical": 30, "high": 50},
            "healthcare": {"low": 15, "typical": 22, "high": 40},
            "financials": {"low": 8, "typical": 13, "high": 18},
            "utilities": {"low": 12, "typical": 17, "high": 22},
            "consumer_staples": {"low": 15, "typical": 22, "high": 28},
            "consumer_discretionary": {"low": 15, "typical": 25, "high": 40},
            "industrials": {"low": 14, "typical": 20, "high": 28},
            "energy": {"low": 6, "typical": 12, "high": 20},
            "materials": {"low": 10, "typical": 16, "high": 24},
            "real_estate": {"low": 20, "typical": 35, "high": 55},
            "communication_services": {"low": 12, "typical": 20, "high": 35},
        },
    },
    "pb_ratio": {
        "name": "Price-to-Book (P/B)",
        "formula": "Market Price / Book Value Per Share",
        "market_average": 3.5,
        "low": 1.0,
        "high": 5.0,
        "interpretation": "P/B < 1 may indicate undervaluation (or distress); P/B > 5 is common for asset-light tech companies.",
        "sectors": {
            "technology": {"low": 3, "typical": 8, "high": 20},
            "healthcare": {"low": 2, "typical": 5, "high": 12},
            "financials": {"low": 0.8, "typical": 1.3, "high": 2.0},
            "utilities": {"low": 1.2, "typical": 1.8, "high": 2.5},
            "consumer_staples": {"low": 3, "typical": 6, "high": 10},
            "consumer_discretionary": {"low": 2, "typical": 5, "high": 12},
            "industrials": {"low": 2, "typical": 4, "high": 7},
            "energy": {"low": 0.8, "typical": 1.5, "high": 2.5},
            "materials": {"low": 1, "typical": 2.5, "high": 4},
            "real_estate": {"low": 0.8, "typical": 1.5, "high": 3},
            "communication_services": {"low": 1.5, "typical": 3, "high": 6},
        },
    },
    "ps_ratio": {
        "name": "Price-to-Sales (P/S)",
        "formula": "Market Cap / Total Revenue",
        "market_average": 2.5,
        "low": 0.5,
        "high": 8.0,
        "interpretation": "P/S < 1 may signal a bargain; very high P/S (>10) requires strong revenue growth to justify.",
        "sectors": {
            "technology": {"low": 3, "typical": 7, "high": 15},
            "healthcare": {"low": 2, "typical": 5, "high": 12},
            "financials": {"low": 1, "typical": 3, "high": 5},
            "utilities": {"low": 1, "typical": 2, "high": 3},
            "consumer_staples": {"low": 1, "typical": 2, "high": 4},
            "consumer_discretionary": {"low": 1, "typical": 3, "high": 6},
            "industrials": {"low": 1, "typical": 2, "high": 4},
            "energy": {"low": 0.3, "typical": 1, "high": 2},
            "materials": {"low": 0.5, "typical": 1.5, "high": 3},
            "real_estate": {"low": 3, "typical": 7, "high": 15},
            "communication_services": {"low": 1.5, "typical": 4, "high": 8},
        },
    },
    "ev_ebitda": {
        "name": "EV/EBITDA",
        "formula": "Enterprise Value / EBITDA",
        "market_average": 14.0,
        "low": 6.0,
        "high": 20.0,
        "interpretation": "EV/EBITDA strips out capital structure effects; < 10 may be cheap, > 20 is expensive unless growth justifies it.",
        "sectors": {
            "technology": {"low": 15, "typical": 22, "high": 35},
            "healthcare": {"low": 10, "typical": 16, "high": 25},
            "financials": {"low": 6, "typical": 10, "high": 15},
            "utilities": {"low": 8, "typical": 12, "high": 16},
            "consumer_staples": {"low": 10, "typical": 15, "high": 20},
            "consumer_discretionary": {"low": 8, "typical": 14, "high": 22},
            "industrials": {"low": 8, "typical": 13, "high": 18},
            "energy": {"low": 3, "typical": 7, "high": 12},
            "materials": {"low": 5, "typical": 10, "high": 15},
            "real_estate": {"low": 12, "typical": 20, "high": 30},
            "communication_services": {"low": 8, "typical": 13, "high": 20},
        },
    },
    # ── Profitability ─────────────────────────────────────────────────────
    "roe": {
        "name": "Return on Equity (ROE)",
        "formula": "Net Income / Shareholder Equity × 100%",
        "market_average": 15.0,
        "low": 8.0,
        "high": 25.0,
        "unit": "%",
        "interpretation": "ROE > 15% is generally good; very high ROE (>30%) could signal high leverage. Negative equity makes ROE meaningless.",
        "sectors": {
            "technology": {"low": 15, "typical": 25, "high": 40},
            "healthcare": {"low": 10, "typical": 18, "high": 30},
            "financials": {"low": 8, "typical": 12, "high": 18},
            "utilities": {"low": 8, "typical": 10, "high": 14},
            "consumer_staples": {"low": 15, "typical": 25, "high": 40},
            "consumer_discretionary": {"low": 10, "typical": 20, "high": 35},
            "industrials": {"low": 10, "typical": 18, "high": 28},
            "energy": {"low": 5, "typical": 12, "high": 20},
            "materials": {"low": 8, "typical": 14, "high": 22},
            "real_estate": {"low": 3, "typical": 8, "high": 14},
            "communication_services": {"low": 8, "typical": 15, "high": 25},
        },
    },
    "roa": {
        "name": "Return on Assets (ROA)",
        "formula": "Net Income / Total Assets × 100%",
        "market_average": 6.0,
        "low": 3.0,
        "high": 12.0,
        "unit": "%",
        "interpretation": "ROA > 5% is solid for most industries; asset-heavy industries (utilities, banks) naturally have lower ROA.",
        "sectors": {
            "technology": {"low": 8, "typical": 14, "high": 25},
            "healthcare": {"low": 5, "typical": 10, "high": 18},
            "financials": {"low": 0.5, "typical": 1.2, "high": 2.0},
            "utilities": {"low": 2, "typical": 3.5, "high": 5},
            "consumer_staples": {"low": 5, "typical": 10, "high": 16},
            "consumer_discretionary": {"low": 4, "typical": 8, "high": 15},
            "industrials": {"low": 4, "typical": 7, "high": 12},
            "energy": {"low": 2, "typical": 6, "high": 12},
            "materials": {"low": 3, "typical": 6, "high": 10},
            "real_estate": {"low": 1, "typical": 3, "high": 6},
            "communication_services": {"low": 3, "typical": 7, "high": 12},
        },
    },
    "roic": {
        "name": "Return on Invested Capital (ROIC)",
        "formula": "NOPAT / Invested Capital × 100%",
        "market_average": 10.0,
        "low": 5.0,
        "high": 20.0,
        "unit": "%",
        "interpretation": "ROIC above WACC creates value; ROIC > 15% indicates a strong competitive moat.",
        "sectors": {
            "technology": {"low": 12, "typical": 20, "high": 35},
            "healthcare": {"low": 8, "typical": 14, "high": 25},
            "financials": {"low": 4, "typical": 8, "high": 14},
            "utilities": {"low": 3, "typical": 6, "high": 9},
            "consumer_staples": {"low": 10, "typical": 18, "high": 30},
            "consumer_discretionary": {"low": 8, "typical": 15, "high": 25},
            "industrials": {"low": 7, "typical": 12, "high": 20},
            "energy": {"low": 3, "typical": 8, "high": 15},
            "materials": {"low": 5, "typical": 9, "high": 15},
            "real_estate": {"low": 2, "typical": 5, "high": 9},
            "communication_services": {"low": 6, "typical": 10, "high": 18},
        },
    },
    "operating_margin": {
        "name": "Operating Margin",
        "formula": "Operating Income / Revenue × 100%",
        "market_average": 15.0,
        "low": 5.0,
        "high": 30.0,
        "unit": "%",
        "interpretation": "Higher margins indicate pricing power and operational efficiency. Margins vary widely by industry.",
        "sectors": {
            "technology": {"low": 15, "typical": 25, "high": 40},
            "healthcare": {"low": 10, "typical": 18, "high": 30},
            "financials": {"low": 20, "typical": 30, "high": 45},
            "utilities": {"low": 15, "typical": 22, "high": 30},
            "consumer_staples": {"low": 8, "typical": 14, "high": 22},
            "consumer_discretionary": {"low": 5, "typical": 12, "high": 22},
            "industrials": {"low": 6, "typical": 12, "high": 20},
            "energy": {"low": 5, "typical": 15, "high": 30},
            "materials": {"low": 5, "typical": 12, "high": 20},
            "real_estate": {"low": 15, "typical": 30, "high": 50},
            "communication_services": {"low": 10, "typical": 20, "high": 35},
        },
    },
    "free_cash_flow_yield": {
        "name": "Free Cash Flow Yield",
        "formula": "Free Cash Flow / Market Cap × 100%",
        "market_average": 4.0,
        "low": 2.0,
        "high": 8.0,
        "unit": "%",
        "interpretation": "FCF yield > 5% is attractive for value investors; < 2% may be overvalued unless growing rapidly.",
        "sectors": {
            "technology": {"low": 2, "typical": 4, "high": 7},
            "healthcare": {"low": 2, "typical": 4, "high": 7},
            "financials": {"low": 3, "typical": 6, "high": 10},
            "utilities": {"low": 3, "typical": 5, "high": 8},
            "consumer_staples": {"low": 3, "typical": 5, "high": 8},
            "consumer_discretionary": {"low": 2, "typical": 4, "high": 7},
            "industrials": {"low": 3, "typical": 5, "high": 8},
            "energy": {"low": 4, "typical": 8, "high": 14},
            "materials": {"low": 3, "typical": 5, "high": 9},
            "real_estate": {"low": 2, "typical": 4, "high": 7},
            "communication_services": {"low": 3, "typical": 5, "high": 8},
        },
    },
    # ── Leverage & Liquidity ──────────────────────────────────────────────
    "debt_to_equity": {
        "name": "Debt-to-Equity (D/E)",
        "formula": "Total Debt / Total Equity",
        "market_average": 1.0,
        "low": 0.0,
        "high": 2.0,
        "interpretation": "D/E < 0.5 is conservative; 0.5–1.5 is moderate; > 2 suggests high leverage (normal for financials/utilities).",
        "sectors": {
            "technology": {"low": 0, "typical": 0.4, "high": 1.0},
            "healthcare": {"low": 0.1, "typical": 0.5, "high": 1.2},
            "financials": {"low": 1, "typical": 3, "high": 8},
            "utilities": {"low": 0.8, "typical": 1.5, "high": 2.5},
            "consumer_staples": {"low": 0.3, "typical": 1.0, "high": 2.0},
            "consumer_discretionary": {"low": 0.2, "typical": 0.8, "high": 1.8},
            "industrials": {"low": 0.2, "typical": 0.7, "high": 1.5},
            "energy": {"low": 0.2, "typical": 0.5, "high": 1.2},
            "materials": {"low": 0.2, "typical": 0.6, "high": 1.2},
            "real_estate": {"low": 0.5, "typical": 1.2, "high": 2.5},
            "communication_services": {"low": 0.3, "typical": 0.9, "high": 2.0},
        },
    },
    "current_ratio": {
        "name": "Current Ratio",
        "formula": "Current Assets / Current Liabilities",
        "market_average": 1.5,
        "low": 1.0,
        "high": 3.0,
        "interpretation": "Current ratio < 1 may signal liquidity risk; > 3 might mean idle assets. 1.5–2.5 is generally healthy.",
        "sectors": {
            "technology": {"low": 1.5, "typical": 2.5, "high": 4.0},
            "healthcare": {"low": 1.2, "typical": 2.0, "high": 3.5},
            "financials": {"low": 0.8, "typical": 1.1, "high": 1.5},
            "utilities": {"low": 0.6, "typical": 0.9, "high": 1.3},
            "consumer_staples": {"low": 0.8, "typical": 1.2, "high": 1.8},
            "consumer_discretionary": {"low": 1.0, "typical": 1.5, "high": 2.5},
            "industrials": {"low": 1.0, "typical": 1.5, "high": 2.5},
            "energy": {"low": 0.8, "typical": 1.3, "high": 2.0},
            "materials": {"low": 1.0, "typical": 1.6, "high": 2.5},
            "real_estate": {"low": 0.5, "typical": 1.0, "high": 2.0},
            "communication_services": {"low": 0.8, "typical": 1.3, "high": 2.0},
        },
    },
    # ── Income / Dividends ────────────────────────────────────────────────
    "dividend_yield": {
        "name": "Dividend Yield",
        "formula": "Annual Dividends Per Share / Price Per Share × 100%",
        "market_average": 1.5,
        "low": 0.5,
        "high": 5.0,
        "unit": "%",
        "interpretation": "Yield > 4% is high (check sustainability); < 1% is typical for growth stocks. S&P 500 average is ~1.5%.",
        "sectors": {
            "technology": {"low": 0, "typical": 0.6, "high": 1.5},
            "healthcare": {"low": 0.5, "typical": 1.5, "high": 3.0},
            "financials": {"low": 1.0, "typical": 2.5, "high": 4.5},
            "utilities": {"low": 2.5, "typical": 3.5, "high": 5.5},
            "consumer_staples": {"low": 1.5, "typical": 2.8, "high": 4.0},
            "consumer_discretionary": {"low": 0.5, "typical": 1.5, "high": 3.0},
            "industrials": {"low": 0.8, "typical": 1.8, "high": 3.0},
            "energy": {"low": 1.5, "typical": 3.5, "high": 6.0},
            "materials": {"low": 1.0, "typical": 2.0, "high": 3.5},
            "real_estate": {"low": 2.5, "typical": 4.0, "high": 7.0},
            "communication_services": {"low": 0.5, "typical": 1.5, "high": 3.5},
        },
    },
    "payout_ratio": {
        "name": "Payout Ratio",
        "formula": "Dividends Paid / Net Income × 100%",
        "market_average": 35.0,
        "low": 15.0,
        "high": 75.0,
        "unit": "%",
        "interpretation": "Payout ratio > 80% may be unsustainable; < 30% leaves room for dividend growth. REITs often pay >90% by mandate.",
        "sectors": {
            "technology": {"low": 0, "typical": 20, "high": 40},
            "healthcare": {"low": 10, "typical": 30, "high": 50},
            "financials": {"low": 20, "typical": 35, "high": 55},
            "utilities": {"low": 50, "typical": 65, "high": 85},
            "consumer_staples": {"low": 30, "typical": 50, "high": 70},
            "consumer_discretionary": {"low": 10, "typical": 25, "high": 45},
            "industrials": {"low": 15, "typical": 30, "high": 50},
            "energy": {"low": 15, "typical": 35, "high": 60},
            "materials": {"low": 15, "typical": 30, "high": 50},
            "real_estate": {"low": 60, "typical": 80, "high": 100},
            "communication_services": {"low": 10, "typical": 30, "high": 55},
        },
    },
}

# ── Strategy parameter guidance ──────────────────────────────────────────────
# J.3.2: conservative / moderate / aggressive settings per common param

STRATEGY_PARAMETER_GUIDANCE: dict[str, dict] = {
    "pe_max": {
        "name": "Maximum P/E Ratio",
        "description": "Upper limit for Price-to-Earnings when screening stocks.",
        "conservative": {"value": 15, "rationale": "Focus on established, fairly-valued companies"},
        "moderate": {
            "value": 25,
            "rationale": "Balanced: allows growth stocks with reasonable valuations",
        },
        "aggressive": {
            "value": 50,
            "rationale": "Accepts high-growth names with premium valuations",
        },
    },
    "pb_max": {
        "name": "Maximum P/B Ratio",
        "description": "Upper limit for Price-to-Book when screening stocks.",
        "conservative": {"value": 1.5, "rationale": "Deep value — close to book value"},
        "moderate": {"value": 4, "rationale": "Moderate premium — most blue chips"},
        "aggressive": {"value": 15, "rationale": "Asset-light tech / high-growth names"},
    },
    "div_yield_min": {
        "name": "Minimum Dividend Yield (%)",
        "description": "Minimum dividend yield for income-focused strategies.",
        "conservative": {
            "value": 3.0,
            "rationale": "Solid income stream, well above market average",
        },
        "moderate": {
            "value": 1.5,
            "rationale": "Accepts lower yield for dividend growth potential",
        },
        "aggressive": {"value": 0.0, "rationale": "Dividends not required — total return focus"},
    },
    "market_cap_min": {
        "name": "Minimum Market Cap",
        "description": "Smallest market cap tier to include in the strategy.",
        "conservative": {"value": "large", "rationale": "Large-cap only — most stable, liquid"},
        "moderate": {
            "value": "mid",
            "rationale": "Mid-cap and above — balance of growth & stability",
        },
        "aggressive": {"value": "micro", "rationale": "All caps — maximum opportunity set"},
    },
    "roe_min": {
        "name": "Minimum ROE (%)",
        "description": "Return on equity floor for quality screening.",
        "conservative": {"value": 15, "rationale": "High-quality operators only"},
        "moderate": {"value": 10, "rationale": "Solid profitability baseline"},
        "aggressive": {"value": 5, "rationale": "Allows turnaround candidates"},
    },
    "debt_equity_max": {
        "name": "Maximum Debt-to-Equity",
        "description": "Upper limit on leverage ratio.",
        "conservative": {"value": 0.5, "rationale": "Low leverage — minimal financial risk"},
        "moderate": {"value": 1.5, "rationale": "Moderate leverage — most sectors"},
        "aggressive": {"value": 3.0, "rationale": "Accepts higher leverage for leveraged returns"},
    },
    "max_drawdown_tolerance": {
        "name": "Max Drawdown Tolerance (%)",
        "description": "Largest peak-to-trough decline the investor can tolerate.",
        "conservative": {
            "value": 15,
            "rationale": "Low pain threshold — capital preservation focus",
        },
        "moderate": {"value": 30, "rationale": "Accepts normal market corrections"},
        "aggressive": {"value": 50, "rationale": "High risk tolerance — stay the course"},
    },
    "sharpe_min": {
        "name": "Minimum Sharpe Ratio",
        "description": "Risk-adjusted return floor.",
        "conservative": {"value": 0.8, "rationale": "Excellent risk-adjusted returns only"},
        "moderate": {"value": 0.5, "rationale": "Good risk/reward trade-off"},
        "aggressive": {"value": 0.2, "rationale": "Accepts lower Sharpe for high absolute returns"},
    },
    "rebalance_frequency": {
        "name": "Rebalance Frequency",
        "description": "How often the portfolio is rebalanced.",
        "conservative": {"value": "quarterly", "rationale": "Less trading, lower costs"},
        "moderate": {"value": "monthly", "rationale": "Regular adjustments without over-trading"},
        "aggressive": {
            "value": "weekly",
            "rationale": "Frequent rebalancing for tactical strategies",
        },
    },
    "concentration_max": {
        "name": "Maximum Position Size (%)",
        "description": "Largest allocation to a single holding.",
        "conservative": {"value": 5, "rationale": "Highly diversified — max 5% per holding"},
        "moderate": {"value": 10, "rationale": "Standard diversification"},
        "aggressive": {"value": 25, "rationale": "Concentrated bets on high-conviction ideas"},
    },
}


# ── Helper functions ─────────────────────────────────────────────────────────


def get_ratio_info(ratio_key: str) -> dict | None:
    """Return the full ratio entry, or None if unknown."""
    return RATIO_RANGES.get(ratio_key)


def get_sector_range(ratio_key: str, sector: str) -> dict | None:
    """Return ``{low, typical, high}`` for a ratio + sector pair."""
    entry = RATIO_RANGES.get(ratio_key)
    if not entry:
        return None
    return entry.get("sectors", {}).get(sector.lower().replace(" ", "_"))


def classify_ratio_value(
    ratio_key: str,
    value: float,
    sector: str | None = None,
) -> str:
    """Classify a ratio value as low / typical / high / very_high.

    If *sector* is provided, sector-specific thresholds are used;
    otherwise the broad-market range applies.
    """
    entry = RATIO_RANGES.get(ratio_key)
    if not entry:
        return "unknown"

    if sector:
        sr = get_sector_range(ratio_key, sector)
        if sr:
            if value < sr["low"]:
                return "low"
            elif value <= sr["high"]:
                return "typical"
            else:
                return "high"

    # Broad-market fallback
    if value < entry["low"]:
        return "low"
    elif value <= entry["high"]:
        return "typical"
    else:
        return "high"


def format_ratio_context_for_prompt(ratio_key: str) -> str:
    """Build a short text block the AI Professor prompt can inject.

    Returns an empty string if the ratio is unknown.
    """
    entry = RATIO_RANGES.get(ratio_key)
    if not entry:
        return ""

    unit = entry.get("unit", "x")
    lines = [
        f"📊 **{entry['name']}** — {entry['interpretation']}",
        f"   Formula: {entry['formula']}",
        f"   Market average: {entry['market_average']}{unit}  |  Healthy range: {entry['low']}–{entry['high']}{unit}",
        "   Sector benchmarks:",
    ]
    for sector, rng in entry["sectors"].items():
        label = sector.replace("_", " ").title()
        lines.append(
            f"     • {label}: {rng['low']}–{rng['high']}{unit} (typical ≈ {rng['typical']}{unit})"
        )
    return "\n".join(lines)


def build_ratio_ranges_prompt_block() -> str:
    """Return the full reference block for inclusion in the system prompt."""
    blocks = []
    for key in RATIO_RANGES:
        blocks.append(format_ratio_context_for_prompt(key))
    return "\n\n".join(blocks)


def format_parameter_guidance_for_prompt(param_key: str) -> str:
    """Build a text block explaining conservative/moderate/aggressive for a param."""
    entry = STRATEGY_PARAMETER_GUIDANCE.get(param_key)
    if not entry:
        return ""

    lines = [
        f"⚙️ **{entry['name']}** — {entry['description']}",
    ]
    for level in ("conservative", "moderate", "aggressive"):
        g = entry[level]
        lines.append(f"   {level.title()}: {g['value']} — {g['rationale']}")
    return "\n".join(lines)


def build_parameter_guidance_prompt_block() -> str:
    """Return the full parameter guidance block for the system prompt."""
    blocks = []
    for key in STRATEGY_PARAMETER_GUIDANCE:
        blocks.append(format_parameter_guidance_for_prompt(key))
    return "\n\n".join(blocks)


# ── Regional Ratio Benchmarks ────────────────────────────────────────────────
# Geographic-level adjustments for key screening thresholds.
# Source: S&P 500, STOXX 600, TOPIX, MSCI EM medians (Damodaran, FactSet)
# as of January 2026.
#
# Usage: When a strategy's region is not "us", these benchmarks can inform
# the regional threshold overrides in ``strategy_regional_thresholds``.

REGIONAL_RATIO_BENCHMARKS: dict[str, dict[str, dict[str, float]]] = {
    "pe_ratio": {
        "us": {"low": 10, "typical": 20, "high": 35},
        "europe": {"low": 8, "typical": 15, "high": 25},
        "asia": {"low": 8, "typical": 14, "high": 22},
        "emerging": {"low": 6, "typical": 12, "high": 20},
        "global": {"low": 8, "typical": 17, "high": 30},
    },
    "pb_ratio": {
        "us": {"low": 1.0, "typical": 3.5, "high": 8.0},
        "europe": {"low": 0.7, "typical": 1.8, "high": 4.0},
        "asia": {"low": 0.6, "typical": 1.5, "high": 3.5},
        "emerging": {"low": 0.5, "typical": 1.3, "high": 3.0},
        "global": {"low": 0.7, "typical": 2.2, "high": 5.5},
    },
    "dividend_yield": {
        "us": {"low": 0.005, "typical": 0.015, "high": 0.035},
        "europe": {"low": 0.015, "typical": 0.030, "high": 0.055},
        "asia": {"low": 0.010, "typical": 0.025, "high": 0.045},
        "emerging": {"low": 0.015, "typical": 0.030, "high": 0.060},
        "global": {"low": 0.010, "typical": 0.022, "high": 0.045},
    },
    "roe": {
        "us": {"low": 0.08, "typical": 0.18, "high": 0.30},
        "europe": {"low": 0.06, "typical": 0.12, "high": 0.22},
        "asia": {"low": 0.05, "typical": 0.10, "high": 0.20},
        "emerging": {"low": 0.05, "typical": 0.12, "high": 0.25},
        "global": {"low": 0.06, "typical": 0.14, "high": 0.25},
    },
    "debt_to_equity": {
        "us": {"low": 0.2, "typical": 0.8, "high": 2.0},
        "europe": {"low": 0.3, "typical": 1.0, "high": 2.5},
        "asia": {"low": 0.2, "typical": 0.7, "high": 1.8},
        "emerging": {"low": 0.2, "typical": 0.6, "high": 1.5},
        "global": {"low": 0.2, "typical": 0.8, "high": 2.0},
    },
    "operating_margin": {
        "us": {"low": 0.05, "typical": 0.15, "high": 0.30},
        "europe": {"low": 0.04, "typical": 0.10, "high": 0.22},
        "asia": {"low": 0.03, "typical": 0.08, "high": 0.18},
        "emerging": {"low": 0.03, "typical": 0.10, "high": 0.20},
        "global": {"low": 0.04, "typical": 0.12, "high": 0.25},
    },
    "revenue_growth": {
        "us": {"low": 0.03, "typical": 0.08, "high": 0.25},
        "europe": {"low": 0.02, "typical": 0.05, "high": 0.15},
        "asia": {"low": 0.03, "typical": 0.08, "high": 0.20},
        "emerging": {"low": 0.05, "typical": 0.12, "high": 0.30},
        "global": {"low": 0.03, "typical": 0.07, "high": 0.20},
    },
}


def get_regional_benchmark(ratio_key: str, region: str) -> dict[str, float] | None:
    """Return regional benchmark {low, typical, high} for a ratio.

    Args:
        ratio_key: E.g. "pe_ratio", "dividend_yield".
        region: E.g. "us", "europe", "asia", "emerging", "global".

    Returns:
        Dict with ``low``, ``typical``, ``high`` keys, or ``None``.
    """
    return REGIONAL_RATIO_BENCHMARKS.get(ratio_key, {}).get(region)
