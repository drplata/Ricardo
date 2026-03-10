#!/usr/bin/env python3
"""
One-time script to rewrite screening_criteria in strategies_seed.py.

Replaces non-evaluable text/boolean/list criteria with numeric {min/max}
thresholds that _get_metric_value can resolve.
"""

import os
import re
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

REWRITES: dict[str, dict] = {
    # ── Group A: Translatable ──────────────────────────────────
    "garp-growth-reasonable-price": {
        "peg_ratio": {"min": 0.5, "max": 1.5, "weight": 2.0},
        "earnings_growth": {"min": 0.10, "weight": 1.5},
        "roe": {"min": 0.15, "weight": 1.5},
        "debt_to_equity": {"max": 1.0, "weight": 1.0},
    },
    "net-net-working-capital": {
        "pb_ratio": {"max": 0.67},
        "current_ratio": {"min": 2.0},
        "market_cap": {"min": 50000000},
    },
    "dividend-value": {
        "dividend_yield": {"min": 0.03, "max": 0.08},
        "payout_ratio": {"max": 0.70},
        "dividend_growth_rate": {"min": 0.03},
        "pe_ratio": {"max": 20},
    },
    "contrarian-value": {
        "momentum_12m": {"max": -0.20},
        "pe_ratio": {"max": 12},
        "pb_ratio": {"max": 1.5},
    },
    "high-growth-momentum": {
        "revenue_growth": {"min": 0.25},
        "earnings_growth": {"min": 0.25},
        "above_50dma": {"min": 1},
        "above_200dma": {"min": 1},
    },
    "quality-growth": {
        "roic": {"min": 0.15},
        "gross_margin": {"min": 0.40},
        "revenue_growth": {"min": 0.08},
        "debt_to_equity": {"max": 0.50},
    },
    "small-cap-growth": {
        "market_cap": {"min": 300000000, "max": 2000000000},
        "revenue_growth": {"min": 0.20},
        "gross_margin": {"min": 0.30},
    },
    "disruptive-innovation": {
        "revenue_growth": {"min": 0.30},
        "gross_margin": {"min": 0.40},
        "market_cap": {"min": 1000000000},
    },
    "emerging-growth-leaders": {
        "market_cap": {"min": 2000000000, "max": 15000000000},
        "revenue_growth": {"min": 0.15},
        "momentum_12m": {"min": 0.0},
    },
    "price-momentum-12m": {
        "return_12m_excl_1m": {"min": 0.10},
        "above_200dma": {"min": 1},
    },
    "trend-following": {
        "above_200dma": {"min": 1},
        "trend_strength": {"min": 1.03},
    },
    "earnings-momentum": {
        "earnings_surprise_pct": {"min": 0.05},
        "earnings_growth": {"min": 0.05},
    },
    "52-week-high-momentum": {
        "pct_from_52w_high": {"max": -0.02},
    },
    "dividend-growth": {
        "dividend_growth_rate": {"min": 0.05},
        "dividend_yield": {"min": 0.015},
        "payout_ratio": {"max": 0.75},
    },
    "high-yield-dividend": {
        "dividend_yield": {"min": 0.04},
        "payout_ratio": {"max": 0.85},
        "profit_margin": {"min": 0.08},
    },
    "reit-income": {
        "dividend_yield": {"min": 0.035},
        "payout_ratio": {"max": 0.85},
        "debt_to_equity": {"max": 2.0},
    },
    "quality-factor": {
        "roe": {"min": 0.15},
        "roa": {"min": 0.08},
        "gross_margin": {"min": 0.35},
        "profit_margin": {"min": 0.10},
    },
    "wide-moat": {
        "roic": {"min": 0.15},
        "gross_margin": {"min": 0.40},
        "roe": {"min": 0.15},
        "market_cap": {"min": 10000000000},
    },
    "low-volatility-quality": {
        "volatility_annual": {"max": 0.20},
        "beta": {"max": 0.90},
        "roe": {"min": 0.12},
        "debt_to_equity": {"max": 0.60},
    },
    "consistent-earners": {
        "profit_margin": {"min": 0.08},
        "roe": {"min": 0.10},
        "volatility_annual": {"max": 0.20},
        "earnings_growth": {"min": 0.0},
    },
    "capital-efficiency": {
        "roic": {"min": 0.20},
        "operating_margin": {"min": 0.15},
        "profit_margin": {"min": 0.12},
    },
    "low-volatility": {
        "volatility_annual": {"max": 0.15},
        "beta": {"max": 0.80},
    },
    "fama-french-3-factor": {
        "market_cap": {"max": 10000000000},
        "pb_ratio": {"max": 1.5},
    },
    "fama-french-5-factor": {
        "market_cap": {"max": 10000000000},
        "pb_ratio": {"max": 1.5},
        "operating_margin": {"min": 0.15},
        "roic": {"min": 0.12},
    },
    "value-momentum-combo": {
        "pe_ratio": {"max": 20},
        "pb_ratio": {"max": 3.0},
        "momentum_12m": {"min": 0.0},
        "return_12m_excl_1m": {"min": 0.05},
    },
    "quality-value-momentum": {
        "roe": {"min": 0.12},
        "pe_ratio": {"max": 22},
        "momentum_12m": {"min": 0.0},
        "profit_margin": {"min": 0.08},
    },
    "technology-leaders": {
        "market_cap": {"min": 50000000000},
        "revenue_growth": {"min": 0.10},
        "gross_margin": {"min": 0.50},
    },
    "healthcare-innovation": {
        "revenue_growth": {"min": 0.10},
        "gross_margin": {"min": 0.40},
        "market_cap": {"min": 1000000000},
    },
    "clean-energy-transition": {
        "revenue_growth": {"min": 0.15},
        "momentum_12m": {"min": 0.0},
    },
    "artificial-intelligence-leaders": {
        "revenue_growth": {"min": 0.15},
        "gross_margin": {"min": 0.50},
        "market_cap": {"min": 10000000000},
    },
    "post-earnings-drift": {
        "earnings_surprise_pct": {"min": 0.10},
        "momentum_1m": {"min": 0.0},
    },
    "esg-integration": {
        "roe": {"min": 0.10},
        "profit_margin": {"min": 0.08},
        "market_cap": {"min": 5000000000},
    },
    "esg-leaders": {
        "roe": {"min": 0.12},
        "profit_margin": {"min": 0.10},
        "market_cap": {"min": 10000000000},
    },
    "impact-investing": {
        "revenue_growth": {"min": 0.05},
        "market_cap": {"min": 1000000000},
    },
    "carbon-transition": {
        "revenue_growth": {"min": 0.05},
        "market_cap": {"min": 5000000000},
    },
    "exclusionary-screening": {
        "market_cap": {"min": 1000000000},
    },
    "dogs-of-the-dow": {
        "dividend_yield": {"min": 0.03},
    },
    "magic-formula": {
        "ev_ebitda": {"max": 15},
        "roic": {"min": 0.15},
        "market_cap": {"min": 100000000},
    },
    "f-score-value": {
        "pb_ratio": {"max": 1.2},
        "roa": {"min": 0.03},
        "roe": {"min": 0.08},
        "current_ratio": {"min": 1.2},
    },
    "acquirers-multiple": {
        "ev_ebitda": {"max": 8},
        "market_cap": {"min": 200000000},
    },
    "buyback-champions": {
        "profit_margin": {"min": 0.10},
        "roe": {"min": 0.15},
        "market_cap": {"min": 5000000000},
    },
    "emerging-markets-value": {
        "pe_ratio": {"max": 12},
        "pb_ratio": {"max": 1.2},
    },
    "relative-strength-sector": {
        "momentum_6m": {"min": 0.05},
        "above_200dma": {"min": 1},
    },
    "mean-reversion-rsi": {
        "rsi_14d": {"max": 30},
        "above_200dma": {"min": 1},
    },
    "commodity-momentum": {
        "momentum_12m": {"min": 0.05},
    },
    # ── Group B: Allocation models — simplified to proxy filters ──
    "dual-momentum": {
        "momentum_12m": {"min": 0.0},
        "above_200dma": {"min": 1},
    },
    "minimum-variance": {
        "volatility_annual": {"max": 0.18},
        "beta": {"max": 0.90},
    },
    "volatility-targeting": {
        "volatility_20d": {"max": 0.15},
    },
    "managed-volatility": {
        "volatility_annual": {"max": 0.15},
    },
    "aqr-style-premia": {
        "pe_ratio": {"max": 20},
        "momentum_12m": {"min": 0.0},
        "volatility_annual": {"max": 0.25},
    },
    "sector-rotation": {
        "momentum_6m": {"min": 0.0},
        "above_200dma": {"min": 1},
    },
    "machine-learning-alpha": {
        "momentum_12m": {"min": 0.0},
        "roe": {"min": 0.10},
        "pe_ratio": {"max": 30},
    },
    "risk-parity": {
        "volatility_annual": {"max": 0.25},
    },
    "factor-timing": {
        "momentum_12m": {"min": 0.0},
        "pe_ratio": {"max": 25},
    },
    "systematic-global-macro": {
        "momentum_6m": {"min": 0.0},
    },
    "long-short-equity": {
        "roe": {"min": 0.12},
        "momentum_12m": {"min": 0.0},
        "pe_ratio": {"max": 25},
    },
    "market-neutral": {
        "beta": {"min": 0.8, "max": 1.2},
    },
    "global-macro-discretionary": {
        "momentum_6m": {"min": 0.0},
    },
    "moving-average-crossover": {
        "above_200dma": {"min": 1},
        "above_50dma": {"min": 1},
    },
    "turtle-trading": {
        "pct_from_52w_high": {"max": -0.02},
        "momentum_1m": {"min": 0.0},
    },
    "defensive-rotation": {
        "beta": {"max": 0.80},
        "volatility_annual": {"max": 0.18},
        "dividend_yield": {"min": 0.02},
    },
    "treasury-rotation": {
        "momentum_6m": {"min": 0.0},
    },
    "currency-carry": {
        "momentum_6m": {"min": 0.0},
    },
    "permanent-portfolio": {
        "momentum_12m": {"min": -0.10},
    },
    "60-40-balanced": {
        "momentum_12m": {"min": -0.10},
    },
    "all-weather-portfolio": {
        "momentum_12m": {"min": -0.10},
    },
    "golden-butterfly": {
        "momentum_12m": {"min": -0.10},
    },
    # ── Group C: Derivatives — proxy filters for underlying stocks ──
    "covered-call-income": {
        "market_cap": {"min": 50000000000},
        "volatility_annual": {"min": 0.15, "max": 0.40},
        "dividend_yield": {"min": 0.01},
    },
    "preferred-stock-income": {
        "dividend_yield": {"min": 0.05},
        "debt_to_equity": {"max": 1.5},
    },
    "vix-timing": {
        "volatility_annual": {"max": 0.25},
        "beta": {"max": 1.0},
    },
    "option-premium-selling": {
        "market_cap": {"min": 50000000000},
        "volatility_annual": {"min": 0.15, "max": 0.40},
    },
    # These remain empty — truly no stock-level proxy
    "tail-risk-hedging": {},
    "convertible-arbitrage": {},
    "leveraged-etf-decay": {},
    "vix-term-structure": {},
    # ── Group D: Event-driven — keep neutral ──
    "statistical-arbitrage": {},
    "merger-arbitrage": {},
    "spin-off-investing": {},
    "index-inclusion": {},
    "activist-investing": {},
    "insider-buying": {},
    "seasonal-trading": {},
}


def rewrite_criteria_in_file(filepath: str) -> int:
    """Replace screening_criteria blocks in strategies_seed.py.

    Returns the number of strategies rewritten.
    """
    with open(filepath) as f:
        content = f.read()

    count = 0
    for slug, new_criteria in REWRITES.items():
        # Find the strategy block by its slug
        slug_pattern = rf'"slug":\s*"{re.escape(slug)}"'
        slug_match = re.search(slug_pattern, content)
        if not slug_match:
            print(f"  WARNING: slug '{slug}' not found in file")
            continue

        # Find the screening_criteria block that follows this slug
        # Look for "screening_criteria": { ... } within the next 500 chars
        search_start = slug_match.start()
        search_region = content[search_start : search_start + 2000]

        criteria_match = re.search(
            r'"screening_criteria":\s*\{',
            search_region,
        )
        if not criteria_match:
            print(f"  WARNING: no screening_criteria found for '{slug}'")
            continue

        # Find the matching closing brace
        criteria_start_abs = search_start + criteria_match.start()
        # Find the opening brace position
        brace_start = content.index("{", criteria_start_abs + len('"screening_criteria"'))

        depth = 0
        brace_end = brace_start
        for i in range(brace_start, len(content)):
            if content[i] == "{":
                depth += 1
            elif content[i] == "}":
                depth -= 1
                if depth == 0:
                    brace_end = i
                    break

        # Build replacement
        if new_criteria:
            # Format the new criteria dict
            lines = ['"screening_criteria": {']
            items = list(new_criteria.items())
            for j, (key, val) in enumerate(items):
                comma = "," if j < len(items) - 1 else ""
                lines.append(f'            "{key}": {val}{comma}')
            lines.append("        }")
            new_block = "\n".join(lines)
        else:
            new_block = '"screening_criteria": {}'

        # Fix Python dict formatting to JSON-like (True -> true won't work in Python)
        # Actually keep Python-valid formatting

        content = content[:criteria_start_abs] + new_block + content[brace_end + 1 :]
        count += 1

    with open(filepath, "w") as f:
        f.write(content)

    return count


if __name__ == "__main__":
    filepath = os.path.join(
        os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
        "data",
        "strategies_seed.py",
    )
    print(f"Rewriting screening criteria in: {filepath}")
    n = rewrite_criteria_in_file(filepath)
    print(f"Done. Rewrote {n} strategies.")
