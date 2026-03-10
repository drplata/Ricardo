"""
ETF Valuation Models

Holdings-based NAV analysis, expense ratio comparison, tracking error,
and premium/discount analysis for Exchange-Traded Funds.

Requirement reference: I.2.2
"""

from __future__ import annotations

import logging
from dataclasses import dataclass, field
from typing import Any

import numpy as np

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Data class
# ---------------------------------------------------------------------------


@dataclass
class ETFData:
    """Input data for ETF valuation."""

    ticker: str
    name: str = ""

    # Price / NAV
    market_price: float = 0.0
    nav_per_share: float = 0.0  # Net Asset Value per share
    shares_outstanding: float = 0.0

    # Fund characteristics
    expense_ratio: float = 0.0  # annual (e.g. 0.0003 for 0.03%)
    category: str = ""  # "US Large Cap Blend", "Total Bond Market", …
    benchmark_ticker: str = ""  # e.g. "^GSPC" for S&P 500

    # Performance data
    returns_1y: float = 0.0
    returns_3y: float = 0.0
    returns_5y: float = 0.0
    benchmark_return_1y: float = 0.0
    benchmark_return_3y: float = 0.0
    benchmark_return_5y: float = 0.0

    # Historical series (daily returns, most-recent-first)
    daily_returns: list[float] = field(default_factory=list)
    benchmark_daily_returns: list[float] = field(default_factory=list)

    # Historical NAV premium/discount (daily, most-recent-first)
    historical_premiums: list[float] = field(default_factory=list)

    # Peer universe (for expense ratio comparison)
    peer_expense_ratios: list[float] = field(default_factory=list)

    # Fund flow
    fund_flow_30d: float = 0.0  # net inflows (+) or outflows (-)
    aum: float = 0.0  # total AUM


# ---------------------------------------------------------------------------
# 1.  NAV Analysis
# ---------------------------------------------------------------------------


class ETFNavAnalysis:
    """Holdings-based Net Asset Value analysis.

    Compares the ETF's market price to its NAV per share.
    A persistent premium may indicate strong demand or illiquidity;
    a persistent discount may suggest poor tracking or outflows.
    """

    def analyze(self, data: ETFData) -> dict[str, Any]:
        if data.nav_per_share <= 0 or data.market_price <= 0:
            return {
                "model": "etf_nav",
                "error": "NAV or market price unavailable",
            }

        premium_pct = ((data.market_price - data.nav_per_share) / data.nav_per_share) * 100

        # Fair-value estimate = NAV
        intrinsic_value = data.nav_per_share
        upside = (intrinsic_value - data.market_price) / data.market_price

        return {
            "model": "etf_nav",
            "intrinsic_value": round(intrinsic_value, 4),
            "market_price": round(data.market_price, 4),
            "premium_discount_pct": round(premium_pct, 4),
            "upside_potential": round(upside, 4),
            "assessment": self._assess(premium_pct),
            "confidence": self._confidence(data),
        }

    @staticmethod
    def _assess(premium_pct: float) -> str:
        if premium_pct > 1.0:
            return "Trading at significant premium to NAV — caution"
        if premium_pct > 0.2:
            return "Slight premium to NAV"
        if premium_pct < -1.0:
            return "Trading at significant discount — potential opportunity"
        if premium_pct < -0.2:
            return "Slight discount to NAV"
        return "Trading near NAV — fairly valued"

    @staticmethod
    def _confidence(data: ETFData) -> float:
        """0-100 confidence score."""
        score = 60.0
        if data.nav_per_share > 0:
            score += 15
        if data.aum > 1e9:  # large fund
            score += 10
        if len(data.historical_premiums) >= 20:
            score += 15
        return min(100.0, score)


# ---------------------------------------------------------------------------
# 2.  Expense Ratio Comparison
# ---------------------------------------------------------------------------


class ETFExpenseRatioAnalysis:
    """Compare fund expense ratio against category peers."""

    def analyze(self, data: ETFData) -> dict[str, Any]:
        if not data.peer_expense_ratios:
            return {
                "model": "etf_expense_ratio",
                "expense_ratio_pct": round(data.expense_ratio * 100, 4),
                "assessment": "No peer data available for comparison",
                "confidence": 30.0,
            }

        peers = np.array(data.peer_expense_ratios)
        percentile = float(np.searchsorted(np.sort(peers), data.expense_ratio) / len(peers) * 100)
        median = float(np.median(peers))
        savings_vs_median = median - data.expense_ratio

        # On $100k invested for 10 years
        savings_10y = 100_000 * savings_vs_median * 10

        return {
            "model": "etf_expense_ratio",
            "expense_ratio_pct": round(data.expense_ratio * 100, 4),
            "category_median_pct": round(median * 100, 4),
            "percentile_rank": round(percentile, 1),
            "annual_savings_vs_median_pct": round(savings_vs_median * 100, 4),
            "savings_10y_on_100k": round(savings_10y, 2),
            "assessment": self._assess(percentile),
            "confidence": 70.0,
        }

    @staticmethod
    def _assess(percentile: float) -> str:
        if percentile <= 20:
            return "Very low cost — excellent fee efficiency"
        if percentile <= 40:
            return "Below-average cost — good value"
        if percentile <= 60:
            return "Average cost"
        if percentile <= 80:
            return "Above-average cost — consider alternatives"
        return "High cost — significantly above category average"


# ---------------------------------------------------------------------------
# 3.  Tracking Error
# ---------------------------------------------------------------------------


class ETFTrackingErrorAnalysis:
    """Measure how well the ETF tracks its benchmark index."""

    def analyze(self, data: ETFData) -> dict[str, Any]:
        if len(data.daily_returns) < 20 or len(data.benchmark_daily_returns) < 20:
            # Fall back to annual return comparison
            return self._annual_comparison(data)

        fund = np.array(data.daily_returns[: min(len(data.daily_returns), 252)])
        bench = np.array(
            data.benchmark_daily_returns[: min(len(data.benchmark_daily_returns), 252)]
        )
        n = min(len(fund), len(bench))
        fund, bench = fund[:n], bench[:n]

        diff = fund - bench
        tracking_error = float(np.std(diff, ddof=1) * np.sqrt(252))  # annualised
        information_ratio = float(np.mean(diff) * 252 / (tracking_error + 1e-10))
        correlation = float(np.corrcoef(fund, bench)[0, 1]) if n >= 2 else 0.0

        return {
            "model": "etf_tracking_error",
            "tracking_error_annualised": round(tracking_error, 4),
            "information_ratio": round(information_ratio, 4),
            "correlation": round(correlation, 6),
            "days_analysed": n,
            "assessment": self._assess(tracking_error),
            "confidence": min(90.0, 50 + n * 0.15),
        }

    def _annual_comparison(self, data: ETFData) -> dict[str, Any]:
        diff_1y = data.returns_1y - data.benchmark_return_1y
        return {
            "model": "etf_tracking_error",
            "return_difference_1y": round(diff_1y, 4),
            "fund_return_1y": round(data.returns_1y, 4),
            "benchmark_return_1y": round(data.benchmark_return_1y, 4),
            "assessment": "Limited data — annual comparison only",
            "confidence": 35.0,
        }

    @staticmethod
    def _assess(te: float) -> str:
        if te < 0.005:
            return "Excellent tracking — very low error"
        if te < 0.02:
            return "Good tracking"
        if te < 0.05:
            return "Moderate tracking error — acceptable for active ETFs"
        return "High tracking error — investigate cause"


# ---------------------------------------------------------------------------
# 4.  Premium / Discount to NAV
# ---------------------------------------------------------------------------


class ETFPremiumDiscountAnalysis:
    """Historical premium/discount pattern analysis."""

    def analyze(self, data: ETFData) -> dict[str, Any]:
        if data.nav_per_share <= 0 or data.market_price <= 0:
            return {
                "model": "etf_premium_discount",
                "error": "NAV or price unavailable",
                "confidence": 0.0,
            }

        current = (data.market_price - data.nav_per_share) / data.nav_per_share * 100

        result: dict[str, Any] = {
            "model": "etf_premium_discount",
            "current_premium_pct": round(current, 4),
        }

        if len(data.historical_premiums) >= 5:
            arr = np.array(data.historical_premiums)
            result.update(
                {
                    "avg_premium_pct": round(float(np.mean(arr)), 4),
                    "std_premium_pct": round(float(np.std(arr, ddof=1)), 4),
                    "max_premium_pct": round(float(np.max(arr)), 4),
                    "min_premium_pct": round(float(np.min(arr)), 4),
                    "z_score": round(
                        (current - float(np.mean(arr))) / (float(np.std(arr, ddof=1)) + 1e-10),
                        2,
                    ),
                    "days_analysed": len(arr),
                }
            )

        result["assessment"] = self._assess(current)
        result["confidence"] = self._confidence(data)
        return result

    @staticmethod
    def _assess(prem: float) -> str:
        if prem > 2.0:
            return "Elevated premium — may revert"
        if prem > 0.5:
            return "Modest premium"
        if prem < -2.0:
            return "Deep discount — potential opportunity or structural issue"
        if prem < -0.5:
            return "Modest discount"
        return "Trading near NAV"

    @staticmethod
    def _confidence(data: ETFData) -> float:
        score = 40.0
        if data.nav_per_share > 0:
            score += 20
        if len(data.historical_premiums) >= 60:
            score += 20
        if data.aum > 500e6:
            score += 10
        if data.aum > 5e9:
            score += 10
        return min(100.0, score)


# ---------------------------------------------------------------------------
# Composite ETF Valuation
# ---------------------------------------------------------------------------


def composite_etf_valuation(data: ETFData) -> dict[str, Any]:
    """Run all four ETF models and produce a weighted composite."""
    results: list[dict[str, Any]] = []

    models = [
        ("etf_nav", ETFNavAnalysis()),
        ("etf_expense_ratio", ETFExpenseRatioAnalysis()),
        ("etf_tracking_error", ETFTrackingErrorAnalysis()),
        ("etf_premium_discount", ETFPremiumDiscountAnalysis()),
    ]

    for name, model in models:
        try:
            r = model.analyze(data)
            results.append(r)
        except Exception as e:
            logger.warning("ETF model %s failed: %s", name, e)
            results.append({"model": name, "error": str(e), "confidence": 0})

    # Weighted confidence
    total_conf = sum(r.get("confidence", 0) for r in results)
    avg_conf = total_conf / len(results) if results else 0

    # Intrinsic value comes from NAV analysis
    nav_result = next((r for r in results if r.get("model") == "etf_nav"), {})
    intrinsic = nav_result.get("intrinsic_value", data.nav_per_share or data.market_price)

    upside = (intrinsic - data.market_price) / data.market_price if data.market_price else 0

    return {
        "ticker": data.ticker,
        "asset_class": "etf",
        "intrinsic_value": round(intrinsic, 4),
        "market_price": round(data.market_price, 4),
        "upside_potential": round(upside, 4),
        "recommendation": _recommendation(upside),
        "confidence": round(avg_conf, 1),
        "models": results,
    }


def _recommendation(upside: float) -> str:
    if upside > 0.15:
        return "STRONG_BUY"
    if upside > 0.05:
        return "BUY"
    if upside > -0.05:
        return "HOLD"
    if upside > -0.15:
        return "SELL"
    return "STRONG_SELL"
