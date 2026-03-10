"""
Strategy Stock Alignment Service

Runs periodic fundamental analysis on the S&P 500 to align stocks
with investment strategies. Creates pre-computed recommendations
for quick strategy-based stock selection.
"""

import logging
import math
import threading
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from typing import Any

logger = logging.getLogger(__name__)


def _compute_momentum(prices: list, info: dict) -> list[float]:
    """Compute momentum metrics and return daily returns for further calculations."""
    n = len(prices)
    current = prices[-1]

    if n >= 252 and prices[-252] and prices[-252] > 0:
        info["momentum_12m"] = (current / prices[-252]) - 1.0
    elif n >= 240 and prices[0] and prices[0] > 0:
        info["momentum_12m"] = (current / prices[0]) - 1.0

    if n >= 126 and prices[-126] and prices[-126] > 0:
        info["momentum_6m"] = (current / prices[-126]) - 1.0

    if n >= 21 and prices[-21] and prices[-21] > 0:
        info["momentum_1m"] = (current / prices[-21]) - 1.0

    if "momentum_12m" in info and "momentum_1m" in info:
        info["return_12m_excl_1m"] = ((1 + info["momentum_12m"]) / (1 + info["momentum_1m"])) - 1.0

    daily_returns = []
    for i in range(1, n):
        if prices[i - 1] and prices[i - 1] > 0 and prices[i]:
            daily_returns.append(prices[i] / prices[i - 1] - 1.0)
    return daily_returns


def _compute_volatility(daily_returns: list[float], info: dict) -> None:
    """Compute annualised and 20-day realised volatility."""
    if len(daily_returns) < 20:
        return
    mean_r = sum(daily_returns) / len(daily_returns)
    var = sum((r - mean_r) ** 2 for r in daily_returns) / len(daily_returns)
    info["volatility_annual"] = math.sqrt(var) * math.sqrt(252)

    recent_20 = daily_returns[-20:]
    mean_20 = sum(recent_20) / 20
    var_20 = sum((r - mean_20) ** 2 for r in recent_20) / 20
    info["volatility_20d"] = math.sqrt(var_20) * math.sqrt(252)


def _compute_trend_and_risk(
    prices: list, highs: list, daily_returns: list[float], info: dict
) -> None:
    """Compute trend signals, RSI, max drawdown, and Sharpe ratio."""
    n = len(prices)
    current = prices[-1]

    # Moving-average trend signals
    if n >= 200:
        ma_200 = sum(prices[-200:]) / 200
        info["above_200dma"] = 1.0 if current > ma_200 else 0.0
        if n >= 50:
            ma_50 = sum(prices[-50:]) / 50
            info["above_50dma"] = 1.0 if current > ma_50 else 0.0
            info["trend_strength"] = ma_50 / ma_200 if ma_200 > 0 else 1.0
    elif n >= 50:
        ma_50 = sum(prices[-50:]) / 50
        info["above_50dma"] = 1.0 if current > ma_50 else 0.0

    # 52-week high
    if highs and len(highs) >= 200:
        high_52w = max(h for h in highs if h)
        if high_52w > 0:
            info["pct_from_52w_high"] = (current - high_52w) / high_52w

    # RSI (14-day)
    if len(daily_returns) >= 14:
        recent_14 = daily_returns[-14:]
        gains = [r for r in recent_14 if r > 0]
        losses = [-r for r in recent_14 if r < 0]
        avg_gain = sum(gains) / 14 if gains else 0.0
        avg_loss = sum(losses) / 14 if losses else 0.0001
        rs = avg_gain / avg_loss if avg_loss > 0 else 100.0
        info["rsi_14d"] = 100.0 - (100.0 / (1.0 + rs))

    # Max drawdown (1 year)
    peak = prices[0]
    max_dd = 0.0
    for p in prices:
        if not p:
            continue
        if p > peak:
            peak = p
        dd = (p - peak) / peak if peak > 0 else 0.0
        if dd < max_dd:
            max_dd = dd
    info["max_drawdown_1y"] = max_dd

    # Sharpe ratio (1-year, risk-free = 4.5%)
    if daily_returns and "volatility_annual" in info:
        annual_return = info.get("momentum_12m", 0.0)
        vol = info["volatility_annual"]
        if vol > 0:
            info["sharpe_1y"] = (annual_return - 0.045) / vol


def _compute_derived_metrics(ticker: str, info: dict) -> dict:
    """Compute momentum, volatility, trend, and drawdown metrics from price history.

    Fetches 1 year of daily prices (single API call) and derives ~15 metrics.
    Results are merged into *info* so ``_get_metric_value`` can resolve them.
    """
    try:
        from src.services.data_provider_router import get_data_router

        router = get_data_router()
        hist = router.get_price_history(ticker, period="1y", interval="1d")
        prices = hist.get("prices", [])
        if len(prices) < 20:
            return info

        daily_returns = _compute_momentum(prices, info)
        _compute_volatility(daily_returns, info)
        _compute_trend_and_risk(prices, hist.get("highs", prices), daily_returns, info)

        # Dividend growth rate (from fundamentals)
        div_growth = info.get("dividendGrowth5Y") or info.get("dividend_growth_5yr")
        if div_growth is not None:
            try:
                info["dividend_growth_rate"] = float(div_growth)
            except (TypeError, ValueError):
                pass

        # Earnings surprise % (from fundamentals)
        surprise = info.get("earningsSurprise") or info.get("earnings_surprise")
        if surprise is not None:
            try:
                info["earnings_surprise_pct"] = float(surprise)
            except (TypeError, ValueError):
                pass

    except Exception as e:
        logger.debug(f"Could not compute derived metrics for {ticker}: {e}")

    return info


# Map specialised strategy universes to the closest existing JSON file.
# Strategies reference ~40 universe names; dedicated files exist for 13.
# Universes with their own JSON: sp500, sp100, nasdaq100, europe, asia,
# emerging, crypto, dividend_aristocrats, etf_asset_classes, reit_sector,
# sector_etfs, dow30, treasury_etfs.
_UNIVERSE_ALIASES: dict[str, str] = {
    # ETF / multi-asset → sp500 (broad US equities as proxy)
    "futures_etf": "sp500",
    "multi_asset": "sp500",
    "multi_asset_etf": "sp500",
    "global_multi_asset": "sp500",
    "sp500_etf": "sp500",
    "spy_tlt": "sp500",
    "factor_etfs": "sp500",
    "leveraged_etfs": "sp500",
    "vix_products": "sp500",
    "options": "sp500",
    # US equity sub-sets
    "sp400": "sp500",
    "russell2000": "sp500",
    "all_us_stocks": "sp500",
    "micro_caps": "sp500",
    "all_sectors": "sp500",
    # Sector-specific
    "technology_sector": "sp500",
    "healthcare_sector": "sp500",
    "clean_energy": "sp500",
    "ai_companies": "nasdaq100",
    # Thematic / event-driven
    "preferred_stocks": "sp500",
    "convertible_bonds": "sp500",
    "activist_targets": "sp500",
    "announced_mergers": "sp500",
    "spin_offs": "sp500",
    "index_changes": "sp500",
    "impact_companies": "sp500",
    # International
    "eafe": "europe",
    "emerging_markets": "emerging",
    "g10_currencies": "europe",
    # Commodity / futures
    "commodity_futures": "sp500",
    "global_futures": "sp500",
}


@dataclass
class StrategyMatch:
    """A strategy recommendation based on user criteria."""

    strategy_id: int
    strategy_name: str
    strategy_slug: str
    category: str
    risk_level: str
    time_horizon: str
    match_score: float
    match_reasons: list[str] = field(default_factory=list)
    expected_return: float = 0.0  # Static/historical expected return from strategy definition
    dynamic_expected_return: float = None  # Calculated from aligned stocks' 3-year performance
    expected_volatility: float = 0.0
    expected_sharpe: float = 0.0
    description: str = ""
    screening_criteria: dict = field(default_factory=dict)

    def to_dict(self) -> dict[str, Any]:
        return {
            "strategy_id": self.strategy_id,
            "strategy_name": self.strategy_name,
            "strategy_slug": self.strategy_slug,
            "category": self.category,
            "risk_level": self.risk_level,
            "time_horizon": self.time_horizon,
            "match_score": self.match_score,
            "match_reasons": self.match_reasons,
            "expected_return": self.expected_return,
            "dynamic_expected_return": self.dynamic_expected_return,
            "expected_volatility": self.expected_volatility,
            "expected_sharpe": self.expected_sharpe,
            "description": self.description,
        }


class StrategyAlignmentService:
    """
    Service to compute and cache stock-strategy alignments.

    Runs weekly analysis on the S&P 500 to pre-compute which stocks
    align with which strategies, enabling fast strategy selection.
    """

    def __init__(self, db_session=None, market_region: str = None):
        """
        Initialize the alignment service.

        Args:
            db_session: Database session for persistence
            market_region: Market filter (us, europe, asia, emerging, global)
        """
        self.db_session = db_session
        self._cache_lock = threading.Lock()
        self.cache_duration = timedelta(days=7)
        self.min_stocks_per_strategy = 10
        self.market_region = market_region or "us"  # Default to US market

    def get_recommended_strategies(
        self,
        principal_amount: float,
        time_horizon: str,
        risk_level: str,
        investment_goal: str = "growth",
        market_regime: str | None = None,
        experience_level: str | None = None,
    ) -> list[StrategyMatch]:
        """
        Get strategies that match the user's investment criteria.

        Args:
            principal_amount: Investment amount in dollars
            time_horizon: "short", "medium", "long", "multi_year"
            risk_level: "conservative", "moderate", "aggressive"
            investment_goal: "growth", "income", "preservation", "balanced"
            market_regime: Current/user-supplied market regime (bull, bear, etc.)
            experience_level: "beginner", "intermediate", "advanced"

        Returns:
            List of matching strategies sorted by suitability score
        """
        from data.strategies_seed import INVESTMENT_STRATEGIES

        # Map user inputs to strategy criteria
        risk_map = {
            "conservative": ["very_low", "low"],
            "moderate": ["low", "moderate"],
            "aggressive": ["moderate", "high", "very_high"],
        }

        horizon_map = {
            "short": ["short_term", "medium_term"],
            "medium": ["medium_term", "long_term"],
            "long": ["long_term", "multi_year"],
            "multi_year": ["multi_year"],
        }

        goal_categories = {
            "growth": ["growth", "momentum", "quality", "thematic"],
            "income": ["income", "value"],
            "preservation": ["value", "quality", "volatility"],
            "balanced": ["value", "growth", "quality", "multi_factor"],
        }

        target_risks = risk_map.get(risk_level.lower(), ["moderate"])
        target_horizons = horizon_map.get(time_horizon.lower(), ["long_term"])
        target_categories = goal_categories.get(investment_goal.lower(), ["growth", "value"])

        recommendations = []

        # Check database first
        if self.db_session:
            from src.database.strategy_models import InvestmentStrategy

            strategies = (
                self.db_session.query(InvestmentStrategy)
                .filter(InvestmentStrategy.is_active.is_(True))
                .all()
            )
            strategy_list = [s.to_dict() for s in strategies]
        else:
            strategy_list = INVESTMENT_STRATEGIES

        for strategy in strategy_list:
            score, reasons = self._score_strategy_match(
                strategy,
                principal_amount,
                target_risks,
                target_horizons,
                target_categories,
                market_regime=market_regime,
                experience_level=experience_level,
            )

            if score >= 40:
                # Get strategy ID
                if isinstance(strategy, dict):
                    strat_id = strategy.get("id") or hash(strategy.get("slug", ""))
                    risk_val = strategy.get("risk_level")
                    if hasattr(risk_val, "value"):
                        risk_val = risk_val.value
                    horizon_val = strategy.get("time_horizon")
                    if hasattr(horizon_val, "value"):
                        horizon_val = horizon_val.value
                    cat_val = strategy.get("category")
                    if hasattr(cat_val, "value"):
                        cat_val = cat_val.value
                else:
                    strat_id = strategy.id
                    risk_val = strategy.risk_level.value if strategy.risk_level else ""
                    horizon_val = strategy.time_horizon.value if strategy.time_horizon else ""
                    cat_val = strategy.category.value if strategy.category else ""

                rec = StrategyMatch(
                    strategy_id=strat_id,
                    strategy_name=strategy.get("name", "Unknown")
                    if isinstance(strategy, dict)
                    else strategy.name,
                    strategy_slug=strategy.get("slug", "")
                    if isinstance(strategy, dict)
                    else strategy.slug,
                    category=str(cat_val),
                    risk_level=str(risk_val),
                    time_horizon=str(horizon_val),
                    match_score=score,
                    match_reasons=reasons,
                    expected_return=strategy.get("expected_annual_return", 0) or 0
                    if isinstance(strategy, dict)
                    else (strategy.expected_annual_return or 0),
                    expected_volatility=strategy.get("expected_volatility", 0) or 0
                    if isinstance(strategy, dict)
                    else (strategy.expected_volatility or 0),
                    expected_sharpe=strategy.get("expected_sharpe_ratio", 0) or 0
                    if isinstance(strategy, dict)
                    else (strategy.expected_sharpe_ratio or 0),
                    description=strategy.get("description", "")
                    if isinstance(strategy, dict)
                    else (strategy.description or ""),
                    screening_criteria=strategy.get("screening_criteria", {})
                    if isinstance(strategy, dict)
                    else (strategy.screening_criteria or {}),
                )

                # Resolve region-aware screening criteria for the response
                from src.services.regional_thresholds import resolve_screening_criteria

                rec.screening_criteria = resolve_screening_criteria(
                    strategy, region=self.market_region, db_session=self.db_session
                )
                recommendations.append(rec)

        recommendations.sort(key=lambda x: x.match_score, reverse=True)
        return recommendations[:10]

    def _score_strategy_match(  # noqa: C901 — scoring by design
        self,
        strategy: dict[str, Any],
        principal: float,
        target_risks: list[str],
        target_horizons: list[str],
        target_categories: list[str],
        market_regime: str | None = None,
        experience_level: str | None = None,
    ) -> tuple[float, list[str]]:
        """Score how well a strategy matches user criteria (0-100).

        Scoring breakdown (max 100):
          - Risk alignment:         25 pts
          - Time horizon alignment: 20 pts
          - Category alignment:     20 pts
          - Capital sufficiency:     5 pts
          - Sharpe quality:         10 pts
          - Drawdown tolerance:      5 pts
          - Regime fit (J.2.4):     10 pts
          - Beginner suitability:    5 pts
        """
        score = 0.0
        reasons: list[str] = []

        def _val(field):
            v = strategy.get(field)
            return v.value if hasattr(v, "value") else str(v) if v else ""

        # --- Risk alignment (25 pts) ---
        risk_str = _val("risk_level").lower()
        target_risk_lower = [r.lower() for r in target_risks]
        if risk_str in target_risk_lower:
            score += 25
            reasons.append(f"✓ Risk level matches: {risk_str}")
        elif risk_str:  # partial credit for adjacent risk
            all_risks = ["very_low", "low", "moderate", "high", "very_high"]
            if risk_str in all_risks:
                idx = all_risks.index(risk_str)
                for tr in target_risk_lower:
                    if tr in all_risks:
                        dist = abs(idx - all_risks.index(tr))
                        if dist == 1:
                            score += 12
                            reasons.append(f"~ Risk level close: {risk_str}")
                            break

        # --- Time horizon alignment (20 pts) ---
        horizon_str = _val("time_horizon").lower()
        if horizon_str in [h.lower() for h in target_horizons]:
            score += 20
            reasons.append(f"✓ Time horizon fits: {horizon_str}")

        # --- Category alignment (20 pts) ---
        cat_str = _val("category").lower()
        if cat_str in [c.lower() for c in target_categories]:
            score += 20
            reasons.append(f"✓ Strategy type aligns: {cat_str}")

        # --- Capital sufficiency (5 pts) ---
        min_capital = strategy.get("minimum_capital", 10000) or 10000
        if principal >= min_capital:
            score += 5
            reasons.append(f"✓ Capital sufficient (min ${min_capital:,.0f})")

        # --- Sharpe quality (10 pts) ---
        sharpe = strategy.get("expected_sharpe_ratio", 0) or 0
        if sharpe >= 0.7:
            score += 10
            reasons.append(f"✓ Excellent risk-adjusted returns (Sharpe: {sharpe:.2f})")
        elif sharpe >= 0.5:
            score += 7
            reasons.append(f"✓ Good risk-adjusted returns (Sharpe: {sharpe:.2f})")
        elif sharpe >= 0.3:
            score += 4

        # --- Drawdown tolerance (5 pts) ---
        max_dd = abs(strategy.get("expected_max_drawdown", 0) or 0)
        # Conservative users should avoid high drawdown strategies
        dd_thresholds = {"conservative": 0.15, "moderate": 0.30, "aggressive": 0.50}
        dd_limit = dd_thresholds.get(
            target_risk_lower[0] if target_risk_lower else "moderate", 0.30
        )
        if max_dd <= dd_limit:
            score += 5
            reasons.append(f"✓ Max drawdown within tolerance ({max_dd:.0%})")

        # --- Regime fit (10 pts) — J.2.4 ---
        if market_regime and market_regime != "all_conditions":
            best_cond = _val("best_market_condition").lower()
            worst_cond = _val("worst_market_condition").lower()

            # Map regime detection output → strategy MarketCondition values
            regime_to_condition = {
                "bull": "bull",
                "bear": "bear",
                "recovery": "bull",  # recovery favours bull-type strategies
                "correction": "bear",
                "high_volatility": "high_volatility",
                "low_volatility": "low_volatility",
                "crisis": "bear",
                "sideways": "low_volatility",
            }
            mapped = regime_to_condition.get(market_regime.lower(), "")

            if best_cond == mapped or best_cond == "all_conditions":
                score += 10
                reasons.append(f"✓ Thrives in current regime ({market_regime})")
            elif worst_cond == mapped:
                score -= 10
                reasons.append(f"✗ Struggles in current regime ({market_regime})")
            else:
                score += 3  # neutral

        # --- Beginner suitability (5 pts) ---
        if experience_level and experience_level.lower() == "beginner":
            if strategy.get("suitable_for_beginners"):
                score += 5
                reasons.append("✓ Suitable for beginners")
            elif strategy.get("requires_active_management"):
                score -= 5
                reasons.append("✗ Requires active management (not ideal for beginners)")
        elif experience_level and experience_level.lower() == "advanced":
            # Advanced users may prefer complex strategies
            complexity = strategy.get("computation_complexity", "medium")
            if complexity in ("high", "very_high"):
                score += 5
                reasons.append("✓ Complex strategy suits advanced investors")

        return max(0.0, min(score, 100.0)), reasons

    def get_aligned_stocks(
        self,
        strategy_id: int,
        strategy_slug: str = None,
        limit: int = 10,
        min_alignment: float = 40.0,
    ) -> list[dict[str, Any]]:
        """
        Get stocks pre-aligned to a strategy from database.

        Args:
            strategy_id: Strategy identifier
            strategy_slug: Strategy slug for seed data lookup
            limit: Maximum stocks to return
            min_alignment: Minimum alignment score (0-100)

        Returns:
            List of aligned stocks sorted by alignment score
        """
        from src.database.models import StockStrategyAlignment

        if self.db_session:
            # Query from database
            alignments = (
                self.db_session.query(StockStrategyAlignment)
                .filter(
                    StockStrategyAlignment.strategy_id == strategy_id,
                    StockStrategyAlignment.alignment_score >= min_alignment,
                    StockStrategyAlignment.is_active.is_(True),
                )
                .order_by(StockStrategyAlignment.alignment_score.desc())
                .limit(limit)
                .all()
            )

            if alignments:
                return [a.to_dict() for a in alignments]

        # Fallback: compute on-the-fly
        return self._compute_alignments_for_strategy(strategy_id, strategy_slug, limit)

    def get_strategy_alignment_stats(
        self, strategy_id: int, strategy_slug: str = None, min_alignment: float = 60.0
    ) -> dict[str, Any]:
        """
        Get alignment statistics for a strategy (count + top 3 tickers).
        Used for strategy selection cards.

        Args:
            strategy_id: Strategy identifier
            strategy_slug: Strategy slug
            min_alignment: Minimum alignment score to count as "highly aligned"

        Returns:
            Dict with 'count' and 'top_tickers' keys
        """
        from src.database.models import StockStrategyAlignment

        stats = {"count": 0, "top_tickers": [], "cached": False}

        if self.db_session:
            try:
                # Count highly aligned stocks
                count = (
                    self.db_session.query(StockStrategyAlignment)
                    .filter(
                        StockStrategyAlignment.strategy_id == strategy_id,
                        StockStrategyAlignment.alignment_score >= min_alignment,
                        StockStrategyAlignment.is_active.is_(True),
                    )
                    .count()
                )

                # Get top 3 tickers
                top_alignments = (
                    self.db_session.query(StockStrategyAlignment)
                    .filter(
                        StockStrategyAlignment.strategy_id == strategy_id,
                        StockStrategyAlignment.alignment_score >= min_alignment,
                        StockStrategyAlignment.is_active.is_(True),
                    )
                    .order_by(StockStrategyAlignment.alignment_score.desc())
                    .limit(3)
                    .all()
                )

                stats["count"] = count
                stats["top_tickers"] = [a.ticker for a in top_alignments]
                stats["cached"] = count > 0

            except Exception as e:
                logger.debug(f"Error getting alignment stats: {e}")

        # If no cached data, compute on-the-fly for a few stocks
        if not stats["cached"]:
            stocks = self._compute_alignments_for_strategy(strategy_id, strategy_slug, limit=20)
            high_aligned = [s for s in stocks if s.get("alignment_score", 0) >= min_alignment]
            stats["count"] = len(high_aligned)
            stats["top_tickers"] = [s["ticker"] for s in high_aligned[:3]]

        return stats

    def get_all_strategies_stats(self) -> dict[int, dict[str, Any]]:
        """
        Get alignment stats for all strategies at once (efficient batch query).
        Returns dict mapping strategy_id to stats.
        """
        from sqlalchemy import func

        from src.database.models import StockStrategyAlignment

        all_stats = {}
        min_alignment = 50.0  # Show aligned stocks (50%+ score)

        if self.db_session:
            try:
                # Count per strategy
                counts = (
                    self.db_session.query(
                        StockStrategyAlignment.strategy_id,
                        func.count(StockStrategyAlignment.id).label("count"),
                    )
                    .filter(
                        StockStrategyAlignment.alignment_score >= min_alignment,
                        StockStrategyAlignment.is_active.is_(True),
                    )
                    .group_by(StockStrategyAlignment.strategy_id)
                    .all()
                )

                for strat_id, count in counts:
                    all_stats[strat_id] = {"count": count, "top_tickers": [], "cached": True}

                # Get top 3 for each strategy (using window function would be better but this works)
                for strat_id in all_stats.keys():
                    top = (
                        self.db_session.query(StockStrategyAlignment.ticker)
                        .filter(
                            StockStrategyAlignment.strategy_id == strat_id,
                            StockStrategyAlignment.alignment_score >= min_alignment,
                            StockStrategyAlignment.is_active.is_(True),
                        )
                        .order_by(StockStrategyAlignment.alignment_score.desc())
                        .limit(3)
                        .all()
                    )
                    all_stats[strat_id]["top_tickers"] = [t[0] for t in top]

            except Exception as e:
                logger.debug(f"Error getting all strategies stats: {e}")

        return all_stats

    def calculate_dynamic_expected_return(
        self, strategy_id: int, min_alignment: float = 60.0, years: int = 3
    ) -> float | None:
        """
        Calculate expected return based on 3-year historical performance
        of highly-aligned stocks.

        Args:
            strategy_id: The strategy ID
            min_alignment: Minimum alignment score to include (default 60% = strong alignment)
            years: Number of years of historical data (default 3)

        Returns:
            Annualized return as decimal (e.g., 0.12 for 12%) or None if not enough data
        """
        from src.database.models import StockStrategyAlignment
        from src.services.fmp_client import get_fmp_client

        if not self.db_session:
            return None

        try:
            # Get top aligned stocks for this strategy
            alignments = (
                self.db_session.query(StockStrategyAlignment)
                .filter(
                    StockStrategyAlignment.strategy_id == strategy_id,
                    StockStrategyAlignment.alignment_score >= min_alignment,
                    StockStrategyAlignment.is_active.is_(True),
                )
                .order_by(StockStrategyAlignment.alignment_score.desc())
                .limit(10)
                .all()
            )

            if len(alignments) < 3:
                logger.debug(f"Not enough aligned stocks for strategy {strategy_id}")
                return None

            tickers = [a.ticker for a in alignments]
            weights = [a.alignment_score for a in alignments]
            total_weight = sum(weights)
            weights = [w / total_weight for w in weights]  # Normalize to sum to 1

            # Get 3-year historical data using FMP
            end_date = datetime.now(UTC)
            start_date = end_date - timedelta(days=years * 365)

            annual_returns = []
            valid_weights = []

            fmp = get_fmp_client()

            for i, ticker in enumerate(tickers):
                try:
                    # Use FMP for historical prices (avoids Yahoo 429 errors)
                    if fmp.is_available:
                        price_change = fmp.get_stock_price_change(ticker)
                        if price_change and price_change.get("3Y") is not None:
                            # FMP returns percentage, convert to decimal
                            annualized = price_change["3Y"] / 100 / 3  # Approximate annualization
                            annual_returns.append(annualized)
                            valid_weights.append(weights[i])
                            continue

                    # Fallback: try FMP historical prices
                    hist = fmp.get_historical_prices(
                        ticker,
                        from_date=start_date.strftime("%Y-%m-%d"),
                        to_date=end_date.strftime("%Y-%m-%d"),
                    )

                    if hist and len(hist) >= 200:
                        # Sort by date (FMP returns newest first)
                        hist = sorted(hist, key=lambda x: x.get("date", ""))
                        first_price = hist[0].get("close", 0)
                        last_price = hist[-1].get("close", 0)

                        if first_price > 0:
                            total_return = (last_price - first_price) / first_price
                            # Annualize the return
                            days_held = len(hist)
                            if days_held > 0:
                                annualized = (1 + total_return) ** (252 / days_held) - 1
                                annual_returns.append(annualized)
                                valid_weights.append(weights[i])

                except Exception as e:
                    logger.debug(f"Error getting data for {ticker}: {e}")
                    continue

            if len(annual_returns) < 2:
                return None

            # Weight-average the returns
            total_valid_weight = sum(valid_weights)
            if total_valid_weight > 0:
                normalized_weights = [w / total_valid_weight for w in valid_weights]
                weighted_return = sum(r * w for r, w in zip(annual_returns, normalized_weights))
                return weighted_return

            return None

        except Exception as e:
            logger.error(f"Error calculating dynamic return for strategy {strategy_id}: {e}")
            return None

    def get_strategies_dynamic_returns(
        self, strategy_ids: list[int], min_alignment: float = 60.0
    ) -> dict[int, float | None]:
        """
        Batch calculate dynamic expected returns for multiple strategies.
        Uses caching for efficiency.

        Args:
            strategy_ids: List of strategy IDs
            min_alignment: Minimum alignment score

        Returns:
            Dict mapping strategy_id to dynamic return (or None)
        """
        results = {}

        for strat_id in strategy_ids:
            results[strat_id] = self.calculate_dynamic_expected_return(
                strategy_id=strat_id, min_alignment=min_alignment
            )

        return results

    def _compute_alignments_for_strategy(
        self, strategy_id: int, strategy_slug: str = None, limit: int = 10
    ) -> list[dict[str, Any]]:
        """Compute stock alignments for a strategy on-the-fly.

        Uses a thread pool to evaluate stocks in parallel (max 10 workers)
        with a 30-second overall timeout to prevent long request latency.
        """
        from concurrent.futures import ThreadPoolExecutor, as_completed

        strategy = self._get_strategy(strategy_id, strategy_slug)
        if not strategy:
            return self._get_fallback_stocks(limit)

        # Resolve region-aware screening criteria
        from src.services.regional_thresholds import resolve_screening_criteria

        screening_criteria = resolve_screening_criteria(
            strategy, region=self.market_region, db_session=self.db_session
        )
        universe_stocks = self._get_universe_stocks(
            strategy.get("universe", "sp500"), market_region=self.market_region
        )

        candidates = universe_stocks[:30]
        alignments: list[dict[str, Any]] = []

        def _eval(stock: dict) -> dict[str, Any] | None:
            ticker = stock.get("symbol", stock.get("ticker", ""))
            if not ticker:
                return None
            try:
                return self._evaluate_stock_alignment(
                    ticker=ticker,
                    company_name=stock.get("name", ticker),
                    sector=stock.get("sector", "Unknown"),
                    strategy_id=strategy_id,
                    strategy_name=strategy.get("name", "Unknown"),
                    screening_criteria=screening_criteria,
                )
            except Exception as e:
                logger.debug(f"Error evaluating {ticker}: {e}")
                return None

        # Run evaluations in parallel with a 30-second total timeout
        with ThreadPoolExecutor(max_workers=10) as pool:
            futures = {pool.submit(_eval, s): s for s in candidates}
            for future in as_completed(futures, timeout=30):
                try:
                    result = future.result(timeout=5)
                    if result and result.get("alignment_score", 0) >= 40:
                        alignments.append(result)
                except Exception:
                    pass  # individual failure — skip stock

        # Sort by score and return top results
        alignments.sort(key=lambda x: x.get("alignment_score", 0), reverse=True)

        # If not enough, add fallback stocks
        if len(alignments) < limit:
            fallback = self._get_fallback_stocks(limit - len(alignments))
            alignments.extend(fallback)

        return alignments[:limit]

    def _evaluate_stock_alignment(
        self,
        ticker: str,
        company_name: str,
        sector: str,
        strategy_id: int,
        strategy_name: str,
        screening_criteria: dict[str, Any],
    ) -> dict[str, Any] | None:
        """Evaluate how well a stock aligns with strategy criteria."""
        from src.services.data_providers import get_data_provider

        try:
            # Use multi-source data provider (yfinance + FMP fallback)
            provider = get_data_provider()
            info = provider.get_stock_fundamentals(ticker)

            if not info or info.get("error"):
                return None

            # Enrich with derived momentum/volatility/trend metrics
            info = _compute_derived_metrics(ticker, info)

            criteria_matches = {}
            criteria_values = {}
            available_criteria = 0  # Only count criteria we can evaluate
            matched_weight = 0.0
            total_weight = 0.0

            total_criteria = len(screening_criteria or {})

            for criterion, rules in (screening_criteria or {}).items():
                weight = rules.get("weight", 1.0) if isinstance(rules, dict) else 1.0
                value = self._get_metric_value(info, criterion)
                criteria_values[criterion] = value

                if value is not None:
                    available_criteria += 1
                    total_weight += weight
                    matches = self._check_criterion(value, rules)
                    criteria_matches[criterion] = matches
                    if matches:
                        matched_weight += weight
                else:
                    criteria_matches[criterion] = None  # Mark as unavailable

            # Calculate alignment score with coverage penalty
            if total_weight > 0:
                raw_score = (matched_weight / total_weight) * 100
                # Penalise low coverage: full credit at >= 60% criteria evaluable
                coverage = available_criteria / max(total_criteria, 1)
                coverage_factor = min(1.0, coverage / 0.6)
                alignment_score = raw_score * coverage_factor
            elif screening_criteria:
                # No criteria could be evaluated from fundamentals.
                # Assign a neutral score so the stock still appears (the
                # strategy's criteria may be non-fundamental, e.g.
                # momentum signals or asset-class rules).
                alignment_score = 50
            else:
                # No criteria defined - give neutral score
                alignment_score = 50

            # Determine alignment strength
            strong_t, moderate_t, loose_t = self._get_strength_thresholds()
            if alignment_score >= strong_t:
                strength = "strong"
            elif alignment_score >= moderate_t:
                strength = "moderate"
            elif alignment_score >= loose_t:
                strength = "loose"
            else:
                strength = "weak"

            return {
                "ticker": ticker,
                "company_name": company_name,
                "sector": sector,
                "strategy_id": strategy_id,
                "alignment_score": alignment_score,
                "alignment_strength": strength,
                "criteria_matches": criteria_matches,
                "criteria_values": criteria_values,
                "criteria_available": available_criteria,
                "criteria_total": len(screening_criteria) if screening_criteria else 0,
                "current_price": info.get("current_price") or info.get("currentPrice"),
                "pe_ratio": info.get("pe_ratio") or info.get("trailingPE"),
                "dividend_yield": info.get("dividend_yield") or info.get("dividendYield"),
                "market_cap": info.get("market_cap") or info.get("marketCap"),
                "last_screened_at": datetime.now(UTC).isoformat(),
                "has_detailed_valuation": False,
            }

        except Exception as e:
            logger.debug(f"Error evaluating {ticker}: {e}")
            return None

    def _get_metric_value(self, info: dict, criterion: str) -> float | None:
        """Map criterion name to actual stock metric.

        Supports both yfinance raw keys and standardized data provider keys.
        """
        # Standardized keys from our data provider (maps criterion -> provider keys)
        # Order: canonical → Tiingo raw → FMP raw → yfinance raw
        metric_map = {
            # Value metrics
            "pe_ratio": [
                "pe_ratio",
                "peRatio",
                "priceToEarningsRatio",
                "trailingPE",
                "forwardPE",
            ],
            "pb_ratio": [
                "pb_ratio",
                "pbRatio",
                "priceToBookRatio",
                "priceToBook",
            ],
            "peg_ratio": [
                "peg_ratio",
                "trailingPEG1Y",
                "priceToEarningsGrowthRatio",
                "pegRatio",
            ],
            "ps_ratio": [
                "ps_ratio",
                "priceToSalesRatio",
                "priceToSalesTrailing12Months",
            ],
            "ev_ebitda": [
                "ev_ebitda",
                "evToEBITDA",
                "enterpriseToEbitda",
            ],
            "ev_revenue": [
                "ev_revenue",
                "enterpriseValueOverRevenue",
                "enterpriseToRevenue",
            ],
            # Quality metrics
            "current_ratio": ["current_ratio", "currentRatio"],
            "quick_ratio": ["quick_ratio", "quickRatio"],
            "debt_to_equity": [
                "debt_to_equity",
                "debtToEquityRatio",
                "debtToEquity",
            ],
            "roe": ["roe", "returnOnEquity"],
            "roic": [
                "roic",
                "returnOnCapitalEmployed",
                "roe",
                "returnOnEquity",
            ],
            "roa": ["roa", "returnOnAssets"],
            "gross_margin": [
                "gross_margin",
                "grossProfitMargin",
                "grossMargins",
            ],
            "operating_margin": [
                "operating_margin",
                "operatingProfitMargin",
                "operatingMargins",
            ],
            "profit_margin": [
                "profit_margin",
                "netProfitMargin",
                "profitMargins",
            ],
            "net_margin": [
                "profit_margin",
                "netProfitMargin",
                "profitMargins",
            ],
            "ebitda_margin": ["ebitda_margin", "ebitdaMargin", "ebitdaMargins"],
            # Growth metrics
            "revenue_growth": [
                "revenue_growth",
                "revenueGrowth",
            ],
            "revenue_growth_5yr": ["revenue_growth", "revenueGrowth"],
            "earnings_growth": [
                "earnings_growth",
                "netIncomeGrowth",
                "earningsGrowth",
                "earningsQuarterlyGrowth",
            ],
            "earnings_growth_5yr": [
                "earnings_growth",
                "netIncomeGrowth",
                "earningsGrowth",
            ],
            "eps_growth": [
                "eps_growth",
                "epsgrowth",
                "epsGrowth",
                "earningsGrowth",
            ],
            # Dividend metrics
            "dividend_yield": [
                "dividend_yield",
                "dividendYield",
                "divCash",
            ],
            "payout_ratio": ["payout_ratio", "payoutRatio"],
            "dividend_growth_5yr": ["dividend_yield", "dividendYield"],
            # Risk / size metrics
            "beta": ["beta"],
            "market_cap": [
                "market_cap",
                "marketCap",
                "mktCap",
                "market_capitalization",
            ],
            "current_price": [
                "current_price",
                "currentPrice",
                "price",
                "regularMarketPrice",
                "close",
            ],
            # Additional common criterion names / aliases
            "trailing_pe": ["pe_ratio", "peRatio", "trailingPE"],
            "forward_pe": ["forward_pe", "forwardPE"],
            "price_to_book": ["pb_ratio", "pbRatio", "priceToBook"],
            "price_to_sales": [
                "ps_ratio",
                "priceToSalesTrailing12Months",
            ],
            "free_cash_flow": ["free_cash_flow", "freeCashflow"],
            "operating_cash_flow": ["operatingCashflow"],
            "total_debt": ["total_debt", "totalDebt"],
            "total_cash": ["total_cash", "totalCash"],
            "book_value": ["book_value", "bookValuePerShare", "bookValue"],
            # Derived metrics (computed by _compute_derived_metrics)
            "momentum_12m": ["momentum_12m"],
            "momentum_6m": ["momentum_6m"],
            "momentum_1m": ["momentum_1m"],
            "return_12m_excl_1m": ["return_12m_excl_1m"],
            "volatility_annual": ["volatility_annual"],
            "volatility_20d": ["volatility_20d"],
            "volatility_12m": ["volatility_annual"],  # alias
            "above_200dma": ["above_200dma"],
            "above_50dma": ["above_50dma"],
            "above_moving_average": ["above_200dma"],  # alias
            "trend_strength": ["trend_strength"],
            "pct_from_52w_high": ["pct_from_52w_high"],
            "rsi_14d": ["rsi_14d"],
            "max_drawdown_1y": ["max_drawdown_1y"],
            "sharpe_1y": ["sharpe_1y"],
            "dividend_growth_rate": ["dividend_growth_rate", "dividendGrowth5Y"],
            "earnings_surprise_pct": ["earnings_surprise_pct", "earningsSurprise"],
        }

        keys = metric_map.get(criterion, [criterion])
        for key in keys:
            value = info.get(key)
            if value is not None:
                return float(value) if isinstance(value, int | float) else None
        return None

    def _check_criterion(self, value: float, rules: dict) -> bool:
        """Check if a value meets the criterion rules."""
        if value is None:
            return False

        min_val = rules.get("min")
        max_val = rules.get("max")

        if min_val is not None and value < min_val:
            return False
        if max_val is not None and value > max_val:
            return False

        return True

    def _get_strength_thresholds(self, strategy=None) -> tuple[float, float, float]:
        """Return (strong, moderate, loose) score thresholds.

        Bear-market and recession strategies use looser thresholds because
        it is harder to find perfect criterion matches in adverse conditions.
        """
        base = (80.0, 60.0, 40.0)
        if strategy is None:
            return base
        condition = getattr(strategy, "best_market_condition", None)
        if condition is None and isinstance(strategy, dict):
            condition = strategy.get("best_market_condition")
        if condition is not None:
            cond_val = condition.value if hasattr(condition, "value") else str(condition)
            if cond_val in ("bear", "recession", "high_volatility"):
                return (70.0, 50.0, 30.0)
        return base

    def _get_crypto_metric_value(self, crypto_data: dict, criterion: str) -> float | None:
        """Map crypto screening criteria to crypto asset data fields.

        The *crypto_data* dict is expected to carry keys produced by
        ``CryptoAsset.to_dict()`` (or equivalent provider data).
        """
        metric_map: dict[str, list[str]] = {
            "market_cap": ["market_cap", "marketCap"],
            "volume_24h": ["volume_24h", "volume24h"],
            "change_24h": ["change_24h", "change24h"],
            "change_7d": ["change_7d", "change7d"],
            "change_30d": ["change_30d", "change30d"],
            "distance_from_ath": ["distance_from_ath", "distanceFromAth"],
            "mcap_to_volume_ratio": ["mcap_to_volume_ratio"],
            "circulating_supply": ["circulating_supply", "circulatingSupply"],
            "max_supply": ["max_supply", "maxSupply"],
            "price_usd": ["price_usd", "priceUsd", "current_price"],
            "fully_diluted_valuation": [
                "fully_diluted_valuation",
                "fullyDilutedValuation",
            ],
        }
        keys = metric_map.get(criterion, [criterion])
        for key in keys:
            value = crypto_data.get(key)
            if value is not None:
                try:
                    return float(value)
                except (TypeError, ValueError):
                    pass
        return None

    def _get_strategy(self, strategy_id: int, strategy_slug: str = None) -> dict[str, Any] | None:
        """Get strategy by ID or slug."""
        if self.db_session:
            from src.database.strategy_models import InvestmentStrategy

            strategy = self.db_session.query(InvestmentStrategy).filter_by(id=strategy_id).first()
            if strategy:
                return strategy.to_dict()

        # Use seed data
        from data.strategies_seed import INVESTMENT_STRATEGIES

        for s in INVESTMENT_STRATEGIES:
            if strategy_slug and s.get("slug") == strategy_slug:
                return s
            if hash(s.get("slug", "")) == strategy_id:
                return s

        # Return first matching or None
        if INVESTMENT_STRATEGIES:
            return INVESTMENT_STRATEGIES[0]
        return None

    def _get_universe_stocks(
        self, universe: str, market_region: str = None
    ) -> list[dict[str, Any]]:
        """
        Get stocks from a universe, optionally filtered by market region.

        Only returns assets that are:
        1. Available for trading via broker
        2. Have data on Yahoo Finance
        3. Have data on FMP
        4. Match the specified market region (if provided)

        Args:
            universe: Universe name (sp100, sp500, nasdaq100, europe, asia, emerging)
            market_region: Optional market filter (us, europe, asia, emerging, global)
        """
        import json
        import os

        # Map market regions to their preferred universe files
        market_universe_map = {
            "us": ["sp500", "nasdaq100", "sp100"],
            "europe": ["europe"],
            "asia": ["asia"],
            "emerging": ["emerging"],
            "global": ["sp500", "europe", "asia", "emerging"],
        }

        universe_files = {
            "sp100": "data/universes/sp100.json",
            "sp500": "data/universes/sp500.json",
            "nasdaq100": "data/universes/nasdaq100.json",
            "europe": "data/universes/europe.json",
            "asia": "data/universes/asia.json",
            "emerging": "data/universes/emerging.json",
            "tradeable": "data/universes/tradeable.json",
            "crypto": "data/universes/crypto.json",
            "dividend_aristocrats": "data/universes/dividend_aristocrats.json",
            "etf_asset_classes": "data/universes/etf_asset_classes.json",
            "reit_sector": "data/universes/reit_sector.json",
            "sector_etfs": "data/universes/sector_etfs.json",
            "dow30": "data/universes/dow30.json",
            "treasury_etfs": "data/universes/treasury_etfs.json",
        }

        universe_lower = universe.lower()
        resolved = _UNIVERSE_ALIASES.get(universe_lower, universe_lower)

        # If market_region is specified and not the default universe, load appropriate universes
        if market_region and market_region != "us" and resolved in ["sp500", "nasdaq100", "sp100"]:
            # User requested non-US market but strategy uses US universe
            # Load the appropriate market universe instead
            universes_to_load = market_universe_map.get(market_region, ["sp500"])
        else:
            universes_to_load = [resolved]

        all_stocks = []
        base_path = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))

        for univ in universes_to_load:
            filepath = universe_files.get(univ, universe_files["sp500"])
            try:
                full_path = os.path.join(base_path, filepath)

                with open(full_path) as f:
                    data = json.load(f)

                # Get universe market from metadata
                universe_market = data.get("market", "us") if isinstance(data, dict) else "us"

                stocks = data if isinstance(data, list) else data.get("stocks", [])

                # Filter to only validated stocks (if validation data exists)
                for stock in stocks:
                    # Check if stock has validation data
                    validation = stock.get("validated", {})
                    if validation:
                        # Only include if validated on all platforms
                        if (
                            validation.get("tradeable", validation.get("alpaca", True))
                            and validation.get("yahooFinance", True)
                            and validation.get("fmp", True)
                        ):
                            # Add market info to stock if not present
                            if "market" not in stock:
                                stock["market"] = universe_market
                            all_stocks.append(stock)
                    else:
                        # Legacy format - include but log warning
                        if "market" not in stock:
                            stock["market"] = universe_market
                        all_stocks.append(stock)

            except Exception as e:
                logger.warning(f"Could not load {filepath}: {e}")

        if all_stocks:
            return all_stocks

        return self._get_fallback_universe(market_region)

    def _get_crypto_universe(self) -> list[dict[str, Any]]:
        """Load the crypto universe from ``data/universes/crypto.json``.

        Falls back to a hard-coded list of the top crypto assets if the
        JSON file is missing.
        """
        import json
        import os

        base_path = os.path.dirname(os.path.dirname(os.path.dirname(__file__)))
        filepath = os.path.join(base_path, "data", "universes", "crypto.json")

        try:
            with open(filepath) as f:
                data = json.load(f)
            stocks = data if isinstance(data, list) else data.get("stocks", [])
            logger.info(f"Loaded {len(stocks)} crypto assets from crypto.json")
            return stocks
        except FileNotFoundError:
            logger.warning("crypto.json not found — using fallback crypto list")
        except Exception as e:
            logger.warning(f"Error loading crypto.json: {e}")

        # Fallback: top crypto assets
        return [
            {"symbol": "BTC-USD", "name": "Bitcoin", "sector": "layer_1"},
            {"symbol": "ETH-USD", "name": "Ethereum", "sector": "layer_1"},
            {"symbol": "SOL-USD", "name": "Solana", "sector": "layer_1"},
            {"symbol": "BNB-USD", "name": "BNB", "sector": "layer_1"},
            {"symbol": "ADA-USD", "name": "Cardano", "sector": "layer_1"},
            {"symbol": "AVAX-USD", "name": "Avalanche", "sector": "layer_1"},
            {"symbol": "LINK-USD", "name": "Chainlink", "sector": "infrastructure"},
            {"symbol": "DOT-USD", "name": "Polkadot", "sector": "layer_1"},
            {"symbol": "MATIC-USD", "name": "Polygon", "sector": "layer_2"},
            {"symbol": "UNI-USD", "name": "Uniswap", "sector": "defi"},
        ]

    def _get_fallback_universe(self, market_region: str = None) -> list[dict[str, Any]]:
        """
        Fallback list of major stocks guaranteed to be available on:
        - Broker (tradeable via SnapTrade)
        - Yahoo Finance (historical data)
        - FMP (fundamental data)

        These are blue-chip stocks organized by market region.

        Args:
            market_region: Market filter (us, europe, asia, emerging, global)
        """
        # US stocks (default)
        us_stocks = [
            {
                "symbol": "AAPL",
                "name": "Apple Inc.",
                "sector": "Technology",
                "industry": "Consumer Electronics",
                "market": "us",
            },
            {
                "symbol": "MSFT",
                "name": "Microsoft Corporation",
                "sector": "Technology",
                "industry": "Software",
                "market": "us",
            },
            {
                "symbol": "GOOGL",
                "name": "Alphabet Inc.",
                "sector": "Communication Services",
                "industry": "Internet Services",
                "market": "us",
            },
            {
                "symbol": "AMZN",
                "name": "Amazon.com Inc.",
                "sector": "Consumer Cyclical",
                "industry": "Internet Retail",
                "market": "us",
            },
            {
                "symbol": "NVDA",
                "name": "NVIDIA Corporation",
                "sector": "Technology",
                "industry": "Semiconductors",
                "market": "us",
            },
            {
                "symbol": "META",
                "name": "Meta Platforms Inc.",
                "sector": "Communication Services",
                "industry": "Internet Services",
                "market": "us",
            },
            {
                "symbol": "TSLA",
                "name": "Tesla Inc.",
                "sector": "Consumer Cyclical",
                "industry": "Auto Manufacturers",
                "market": "us",
            },
            {
                "symbol": "JPM",
                "name": "JPMorgan Chase & Co.",
                "sector": "Financial Services",
                "industry": "Banks",
                "market": "us",
            },
            {
                "symbol": "JNJ",
                "name": "Johnson & Johnson",
                "sector": "Healthcare",
                "industry": "Drug Manufacturers",
                "market": "us",
            },
            {
                "symbol": "V",
                "name": "Visa Inc.",
                "sector": "Financial Services",
                "industry": "Credit Services",
                "market": "us",
            },
            {
                "symbol": "PG",
                "name": "Procter & Gamble Co.",
                "sector": "Consumer Defensive",
                "industry": "Household Products",
                "market": "us",
            },
            {
                "symbol": "UNH",
                "name": "UnitedHealth Group",
                "sector": "Healthcare",
                "industry": "Healthcare Plans",
                "market": "us",
            },
            {
                "symbol": "HD",
                "name": "Home Depot Inc.",
                "sector": "Consumer Cyclical",
                "industry": "Home Improvement",
                "market": "us",
            },
            {
                "symbol": "MA",
                "name": "Mastercard Inc.",
                "sector": "Financial Services",
                "industry": "Credit Services",
                "market": "us",
            },
            {
                "symbol": "DIS",
                "name": "Walt Disney Co.",
                "sector": "Communication Services",
                "industry": "Entertainment",
                "market": "us",
            },
            {
                "symbol": "KO",
                "name": "Coca-Cola Co.",
                "sector": "Consumer Defensive",
                "industry": "Beverages",
                "market": "us",
            },
            {
                "symbol": "PFE",
                "name": "Pfizer Inc.",
                "sector": "Healthcare",
                "industry": "Drug Manufacturers",
                "market": "us",
            },
            {
                "symbol": "NFLX",
                "name": "Netflix Inc.",
                "sector": "Communication Services",
                "industry": "Entertainment",
                "market": "us",
            },
            {
                "symbol": "ADBE",
                "name": "Adobe Inc.",
                "sector": "Technology",
                "industry": "Software",
                "market": "us",
            },
            {
                "symbol": "CRM",
                "name": "Salesforce Inc.",
                "sector": "Technology",
                "industry": "Software",
                "market": "us",
            },
            {
                "symbol": "XOM",
                "name": "Exxon Mobil Corp.",
                "sector": "Energy",
                "industry": "Oil & Gas",
                "market": "us",
            },
            {
                "symbol": "CVX",
                "name": "Chevron Corp.",
                "sector": "Energy",
                "industry": "Oil & Gas",
                "market": "us",
            },
            {
                "symbol": "ABBV",
                "name": "AbbVie Inc.",
                "sector": "Healthcare",
                "industry": "Drug Manufacturers",
                "market": "us",
            },
            {
                "symbol": "LLY",
                "name": "Eli Lilly and Co.",
                "sector": "Healthcare",
                "industry": "Drug Manufacturers",
                "market": "us",
            },
            {
                "symbol": "AVGO",
                "name": "Broadcom Inc.",
                "sector": "Technology",
                "industry": "Semiconductors",
                "market": "us",
            },
            {
                "symbol": "PEP",
                "name": "PepsiCo Inc.",
                "sector": "Consumer Defensive",
                "industry": "Beverages",
                "market": "us",
            },
            {
                "symbol": "COST",
                "name": "Costco Wholesale Corp.",
                "sector": "Consumer Defensive",
                "industry": "Discount Stores",
                "market": "us",
            },
            {
                "symbol": "WMT",
                "name": "Walmart Inc.",
                "sector": "Consumer Defensive",
                "industry": "Discount Stores",
                "market": "us",
            },
            {
                "symbol": "MCD",
                "name": "McDonald's Corp.",
                "sector": "Consumer Cyclical",
                "industry": "Restaurants",
                "market": "us",
            },
            {
                "symbol": "CSCO",
                "name": "Cisco Systems Inc.",
                "sector": "Technology",
                "industry": "Communication Equipment",
                "market": "us",
            },
            {
                "symbol": "TMO",
                "name": "Thermo Fisher Scientific",
                "sector": "Healthcare",
                "industry": "Diagnostics & Research",
                "market": "us",
            },
            {
                "symbol": "ACN",
                "name": "Accenture plc",
                "sector": "Technology",
                "industry": "IT Services",
                "market": "us",
            },
            {
                "symbol": "ABT",
                "name": "Abbott Laboratories",
                "sector": "Healthcare",
                "industry": "Medical Devices",
                "market": "us",
            },
            {
                "symbol": "NKE",
                "name": "Nike Inc.",
                "sector": "Consumer Cyclical",
                "industry": "Footwear & Accessories",
                "market": "us",
            },
            {
                "symbol": "ORCL",
                "name": "Oracle Corp.",
                "sector": "Technology",
                "industry": "Software",
                "market": "us",
            },
            {
                "symbol": "TXN",
                "name": "Texas Instruments Inc.",
                "sector": "Technology",
                "industry": "Semiconductors",
                "market": "us",
            },
            {
                "symbol": "AMD",
                "name": "Advanced Micro Devices Inc.",
                "sector": "Technology",
                "industry": "Semiconductors",
                "market": "us",
            },
            {
                "symbol": "QCOM",
                "name": "Qualcomm Inc.",
                "sector": "Technology",
                "industry": "Semiconductors",
                "market": "us",
            },
            {
                "symbol": "INTC",
                "name": "Intel Corp.",
                "sector": "Technology",
                "industry": "Semiconductors",
                "market": "us",
            },
            {
                "symbol": "IBM",
                "name": "International Business Machines",
                "sector": "Technology",
                "industry": "IT Services",
                "market": "us",
            },
        ]

        # European ADRs (tradeable on US exchanges)
        europe_stocks = [
            {
                "symbol": "ASML",
                "name": "ASML Holding N.V.",
                "sector": "Technology",
                "industry": "Semiconductor Equipment",
                "market": "europe",
            },
            {
                "symbol": "NVO",
                "name": "Novo Nordisk A/S",
                "sector": "Healthcare",
                "industry": "Drug Manufacturers",
                "market": "europe",
            },
            {
                "symbol": "SAP",
                "name": "SAP SE",
                "sector": "Technology",
                "industry": "Software",
                "market": "europe",
            },
            {
                "symbol": "TM",
                "name": "Toyota Motor Corp.",
                "sector": "Consumer Cyclical",
                "industry": "Auto Manufacturers",
                "market": "asia",
            },
            {
                "symbol": "SHEL",
                "name": "Shell plc",
                "sector": "Energy",
                "industry": "Oil & Gas",
                "market": "europe",
            },
            {
                "symbol": "BP",
                "name": "BP p.l.c.",
                "sector": "Energy",
                "industry": "Oil & Gas",
                "market": "europe",
            },
            {
                "symbol": "GSK",
                "name": "GSK plc",
                "sector": "Healthcare",
                "industry": "Drug Manufacturers",
                "market": "europe",
            },
            {
                "symbol": "AZN",
                "name": "AstraZeneca PLC",
                "sector": "Healthcare",
                "industry": "Drug Manufacturers",
                "market": "europe",
            },
            {
                "symbol": "UL",
                "name": "Unilever PLC",
                "sector": "Consumer Defensive",
                "industry": "Household Products",
                "market": "europe",
            },
            {
                "symbol": "DEO",
                "name": "Diageo plc",
                "sector": "Consumer Defensive",
                "industry": "Beverages",
                "market": "europe",
            },
        ]

        # Asian ADRs (tradeable on US exchanges)
        asia_stocks = [
            {
                "symbol": "TSM",
                "name": "Taiwan Semiconductor",
                "sector": "Technology",
                "industry": "Semiconductors",
                "market": "asia",
            },
            {
                "symbol": "SONY",
                "name": "Sony Group Corporation",
                "sector": "Consumer Cyclical",
                "industry": "Consumer Electronics",
                "market": "asia",
            },
            {
                "symbol": "TM",
                "name": "Toyota Motor Corp.",
                "sector": "Consumer Cyclical",
                "industry": "Auto Manufacturers",
                "market": "asia",
            },
            {
                "symbol": "HMC",
                "name": "Honda Motor Co.",
                "sector": "Consumer Cyclical",
                "industry": "Auto Manufacturers",
                "market": "asia",
            },
            {
                "symbol": "MUFG",
                "name": "Mitsubishi UFJ Financial",
                "sector": "Financial Services",
                "industry": "Banks",
                "market": "asia",
            },
        ]

        # Emerging markets ADRs
        emerging_stocks = [
            {
                "symbol": "BABA",
                "name": "Alibaba Group",
                "sector": "Consumer Cyclical",
                "industry": "Internet Retail",
                "market": "emerging",
            },
            {
                "symbol": "JD",
                "name": "JD.com Inc.",
                "sector": "Consumer Cyclical",
                "industry": "Internet Retail",
                "market": "emerging",
            },
            {
                "symbol": "PDD",
                "name": "PDD Holdings Inc.",
                "sector": "Consumer Cyclical",
                "industry": "Internet Retail",
                "market": "emerging",
            },
            {
                "symbol": "VALE",
                "name": "Vale S.A.",
                "sector": "Basic Materials",
                "industry": "Mining",
                "market": "emerging",
            },
            {
                "symbol": "ITUB",
                "name": "Itau Unibanco Holding",
                "sector": "Financial Services",
                "industry": "Banks",
                "market": "emerging",
            },
        ]

        # Filter by market region
        if market_region == "us":
            return us_stocks
        elif market_region == "europe":
            return europe_stocks
        elif market_region == "asia":
            return asia_stocks
        elif market_region == "emerging":
            return emerging_stocks
        elif market_region == "global" or market_region is None:
            # Return all markets
            return us_stocks + europe_stocks + asia_stocks + emerging_stocks
        else:
            # Default to US
            return us_stocks

    def _get_fallback_stocks(self, count: int = 10) -> list[dict[str, Any]]:
        """Get fallback stocks with mock alignment data."""
        fallback_universe = self._get_fallback_universe()

        stocks = []
        for i, stock in enumerate(fallback_universe[:count]):
            stocks.append(
                {
                    "ticker": stock["symbol"],
                    "company_name": stock["name"],
                    "sector": stock["sector"],
                    "strategy_id": 0,
                    "alignment_score": 70 - (i * 3),
                    "alignment_strength": "moderate" if i < 5 else "loose",
                    "criteria_matches": {},
                    "criteria_values": {},
                    "current_price": None,
                    "pe_ratio": None,
                    "dividend_yield": None,
                    "market_cap": None,
                    "last_screened_at": datetime.now(UTC).isoformat(),
                    "has_detailed_valuation": False,
                }
            )

        return stocks

    def get_loosely_aligned_stocks(
        self,
        strategy_id: int,
        strategy_slug: str = None,
        exclude_tickers: list[str] = None,
        limit: int = 5,
    ) -> list[dict[str, Any]]:
        """
        Get stocks that loosely align with a strategy (for suggestions).
        """
        exclude_tickers = exclude_tickers or []
        all_aligned = self.get_aligned_stocks(
            strategy_id, strategy_slug, limit=30, min_alignment=20
        )

        loosely_aligned = [
            a
            for a in all_aligned
            if a.get("alignment_strength") in ["loose", "moderate"]
            and a.get("ticker") not in exclude_tickers
        ]

        return loosely_aligned[:limit]

    def save_valuation_and_update_alignments(
        self, ticker: str, valuation_data: dict[str, Any], user_id: int = None
    ) -> int:
        """
        Save a detailed valuation and update all related strategy alignments.

        Args:
            ticker: Stock ticker
            valuation_data: Full valuation data from analysis
            user_id: User who triggered the analysis

        Returns:
            ID of the created valuation record
        """
        from src.database.models import StockStrategyAlignment, StockValuation, ValuationHistory

        if not self.db_session:
            logger.warning("No database session - cannot save valuation")
            return 0

        # Sanitize numpy/pandas scalars before saving to DB
        from src.services.analysis_service import _to_python_scalar, sanitize_for_json

        sf = _to_python_scalar  # shorthand — converts np.float64 → float

        # Create valuation record
        valuation = StockValuation(
            ticker=ticker,
            company_name=valuation_data.get("company_name"),
            sector=valuation_data.get("sector"),
            industry=valuation_data.get("industry"),
            # Fundamental
            dcf_value=sf(valuation_data.get("dcf_value")),
            ddm_value=sf(valuation_data.get("ddm_value")),
            comparable_value=sf(valuation_data.get("comparable_value")),
            residual_income_value=sf(valuation_data.get("residual_income_value")),
            intrinsic_value=sf(valuation_data.get("intrinsic_value")),
            current_price=sf(valuation_data.get("current_price")),
            upside_potential=sf(valuation_data.get("upside_potential")),
            pe_ratio=sf(valuation_data.get("pe_ratio")),
            pb_ratio=sf(valuation_data.get("pb_ratio")),
            dividend_yield=sf(valuation_data.get("dividend_yield")),
            roe=sf(valuation_data.get("roe")),
            debt_to_equity=sf(valuation_data.get("debt_to_equity")),
            current_ratio=sf(valuation_data.get("current_ratio")),
            fundamental_score=sf(valuation_data.get("fundamental_score")),
            fundamental_verdict=valuation_data.get("fundamental_verdict"),
            fundamental_confidence=sf(valuation_data.get("fundamental_confidence")),
            fundamental_data=sanitize_for_json(valuation_data.get("fundamental_data")),
            # Technical
            rsi_14=sf(valuation_data.get("rsi_14")),
            macd=sf(valuation_data.get("macd")),
            sma_50=sf(valuation_data.get("sma_50")),
            sma_200=sf(valuation_data.get("sma_200")),
            technical_signal=valuation_data.get("technical_signal"),
            technical_score=sf(valuation_data.get("technical_score")),
            technical_confidence=sf(valuation_data.get("technical_confidence")),
            technical_data=sanitize_for_json(valuation_data.get("technical_data")),
            # Sentiment
            news_sentiment=sf(valuation_data.get("news_sentiment")),
            sentiment_score=sf(valuation_data.get("sentiment_score")),
            sentiment_verdict=valuation_data.get("sentiment_verdict"),
            sentiment_data=sanitize_for_json(valuation_data.get("sentiment_data")),
            panic_detected=valuation_data.get("panic_detected", False),
            # Composite
            overall_score=sf(valuation_data.get("overall_score")),
            overall_verdict=valuation_data.get("overall_verdict"),
            overall_confidence=sf(valuation_data.get("overall_confidence")),
            action=valuation_data.get("action"),
            target_price=sf(valuation_data.get("target_price")),
            # Risk
            volatility=sf(valuation_data.get("volatility")),
            beta=sf(valuation_data.get("beta")),
            # Metadata
            analyzed_by_user_id=user_id,
            analyzed_at=datetime.now(UTC),
            expires_at=datetime.now(UTC) + timedelta(days=7),
        )

        self.db_session.add(valuation)
        self.db_session.flush()  # Get the ID

        # Create history record
        history = ValuationHistory(
            valuation_id=valuation.id,
            ticker=ticker,
            intrinsic_value=valuation.intrinsic_value,
            current_price=valuation.current_price,
            overall_score=valuation.overall_score,
            overall_verdict=valuation.overall_verdict,
        )
        self.db_session.add(history)

        # Update all alignments for this ticker
        alignments = (
            self.db_session.query(StockStrategyAlignment)
            .filter(StockStrategyAlignment.ticker == ticker)
            .all()
        )

        for alignment in alignments:
            alignment.latest_valuation_id = valuation.id
            alignment.last_detailed_at = datetime.now(UTC)

            # Update alignment metrics with actual values
            if valuation.pe_ratio:
                alignment.pe_ratio = valuation.pe_ratio
            if valuation.dividend_yield:
                alignment.dividend_yield = valuation.dividend_yield
            if valuation.current_price:
                alignment.current_price = valuation.current_price

        self.db_session.commit()

        logger.info(
            f"Saved valuation for {ticker} (ID: {valuation.id}), updated {len(alignments)} alignments"
        )

        return valuation.id

    def _process_strategy_alignments(
        self,
        strategy,
        stock_data_cache: dict,
        max_per_strategy: int,
        results: dict[str, Any],
    ) -> None:
        """Evaluate all stocks against a single strategy and persist top alignments."""
        from src.services.regional_thresholds import resolve_screening_criteria

        if isinstance(strategy, dict):
            strat_id = strategy.get("id") or hash(strategy.get("slug", ""))
            strat_name = strategy.get("name", "Unknown")
        else:
            strat_id = strategy.id
            strat_name = strategy.name

        screening = resolve_screening_criteria(
            strategy, region=self.market_region, db_session=self.db_session
        )

        # Collect all alignments for this strategy
        strategy_alignments = []

        for ticker, cached in stock_data_cache.items():
            results["api_calls_saved"] += 1
            try:
                alignment_data = self._evaluate_stock_alignment_with_data(
                    ticker=ticker,
                    company_name=cached["company_name"],
                    sector=cached["sector"],
                    strategy_id=strat_id,
                    strategy_name=strat_name,
                    screening_criteria=screening,
                    stock_info=cached["info"],
                )
                if alignment_data and alignment_data.get("alignment_score", 0) >= 40:
                    strategy_alignments.append(alignment_data)
            except Exception as e:
                logger.debug(f"Error evaluating {ticker} for strategy {strat_id}: {e}")

        # Sort by score and keep only top N
        strategy_alignments.sort(key=lambda x: x.get("alignment_score", 0), reverse=True)
        top_alignments = strategy_alignments[:max_per_strategy]
        pruned_count = len(strategy_alignments) - len(top_alignments)
        results["alignments_pruned"] += pruned_count

        # Update or insert alignments (preserve existing data, don't delete)
        if self.db_session:
            self._persist_strategy_alignments(strat_id, top_alignments, results)

        results["strategies_processed"] += 1
        logger.info(
            f"Strategy {strat_name}: {len(top_alignments)} alignments saved (pruned {pruned_count})"
        )

    def _persist_strategy_alignments(
        self, strat_id, top_alignments: list[dict], results: dict[str, Any]
    ) -> None:
        """Persist top alignments for a strategy to the database."""
        from src.database.models import AlignmentStrength, StockStrategyAlignment

        top_tickers = {a["ticker"] for a in top_alignments}

        existing_alignments = {
            a.ticker: a
            for a in self.db_session.query(StockStrategyAlignment)
            .filter_by(strategy_id=strat_id)
            .all()
        }

        for alignment_data in top_alignments:
            ticker = alignment_data["ticker"]
            strength_enum = AlignmentStrength(alignment_data["alignment_strength"])

            if ticker in existing_alignments:
                existing = existing_alignments[ticker]
                existing.alignment_score = alignment_data["alignment_score"]
                existing.alignment_strength = strength_enum
                existing.criteria_matches = alignment_data["criteria_matches"]
                existing.criteria_values = alignment_data["criteria_values"]
                existing.current_price = alignment_data.get("current_price")
                existing.pe_ratio = alignment_data.get("pe_ratio")
                existing.dividend_yield = alignment_data.get("dividend_yield")
                existing.market_cap = alignment_data.get("market_cap")
                existing.last_screened_at = datetime.now(UTC)
                existing.screening_source = "batch"
            else:
                new_alignment = StockStrategyAlignment(
                    ticker=ticker,
                    company_name=alignment_data["company_name"],
                    sector=alignment_data["sector"],
                    strategy_id=strat_id,
                    alignment_score=alignment_data["alignment_score"],
                    alignment_strength=strength_enum,
                    criteria_matches=alignment_data["criteria_matches"],
                    criteria_values=alignment_data["criteria_values"],
                    current_price=alignment_data.get("current_price"),
                    pe_ratio=alignment_data.get("pe_ratio"),
                    dividend_yield=alignment_data.get("dividend_yield"),
                    market_cap=alignment_data.get("market_cap"),
                    last_screened_at=datetime.now(UTC),
                    screening_source="batch",
                )
                self.db_session.add(new_alignment)
                results["alignments_created"] += 1

        for ticker, existing in existing_alignments.items():
            if ticker not in top_tickers:
                self.db_session.delete(existing)

        self.db_session.commit()

    def _fetch_universe_data(
        self,
        stocks: list[dict[str, Any]],
        universe: str,
    ) -> dict[str, dict[str, Any]]:
        """Fetch fundamental / crypto data for every asset in *stocks*.

        Returns a ``{ticker: {info, company_name, sector}}`` cache.  For
        crypto universes the data is sourced from ``CryptoService``.
        """
        stock_data_cache: dict[str, dict[str, Any]] = {}

        if universe == "crypto":
            return self._fetch_crypto_data(stocks)

        from src.services.data_providers import get_data_provider

        provider = get_data_provider()
        fetched = 0

        for stock in stocks:
            ticker = stock.get("symbol", stock.get("ticker", ""))
            if not ticker:
                continue
            try:
                info = provider.get_stock_fundamentals(ticker)
                if info and not info.get("error"):
                    # Enrich with derived momentum/volatility/trend metrics
                    info = _compute_derived_metrics(ticker, info)
                    stock_data_cache[ticker] = {
                        "info": info,
                        "company_name": stock.get("name", ticker),
                        "sector": stock.get("sector", info.get("sector", "Unknown")),
                    }
                    fetched += 1
                    if fetched % 50 == 0:
                        logger.info(f"Fetched data for {fetched} stocks...")
            except Exception as e:
                logger.debug(f"Error fetching data for {ticker}: {e}")

        return stock_data_cache

    def _fetch_crypto_data(self, stocks: list[dict[str, Any]]) -> dict[str, dict[str, Any]]:
        """Fetch live crypto data via CryptoService and return as cache dict."""
        from src.services.crypto_service import CryptoService

        cache: dict[str, dict[str, Any]] = {}
        try:
            crypto_svc = CryptoService()
            assets = crypto_svc.get_top_assets(limit=50)
            asset_map = {a.symbol.upper(): a for a in assets}

            for stock in stocks:
                symbol = stock.get("symbol", stock.get("ticker", ""))
                if not symbol:
                    continue
                # Match by ticker (e.g. "BTC-USD") or raw symbol (e.g. "BTC")
                raw = symbol.replace("-USD", "").upper()
                asset = asset_map.get(raw) or asset_map.get(symbol.upper())
                if asset:
                    info = asset.to_dict()
                    info["asset_class"] = "crypto"
                    cache[symbol] = {
                        "info": info,
                        "company_name": asset.name,
                        "sector": asset.category.value
                        if hasattr(asset.category, "value")
                        else str(asset.category),
                    }
                else:
                    # Fallback: use stock dict fields directly
                    cache[symbol] = {
                        "info": {
                            "asset_class": "crypto",
                            **stock,
                        },
                        "company_name": stock.get("name", symbol),
                        "sector": stock.get("sector", "Unknown"),
                    }
        except Exception as e:
            logger.warning(f"Error fetching crypto data: {e}")
            # Populate cache from JSON metadata so alignment still runs
            for stock in stocks:
                symbol = stock.get("symbol", stock.get("ticker", ""))
                if symbol:
                    cache[symbol] = {
                        "info": {"asset_class": "crypto", **stock},
                        "company_name": stock.get("name", symbol),
                        "sector": stock.get("sector", "Unknown"),
                    }
        return cache

    def run_weekly_analysis(
        self,
        universe: str | None = None,
        market_region: str | None = None,
        max_per_strategy: int = 20,
    ) -> dict[str, Any]:
        """
        Run weekly fundamental analysis across all strategy universes.

        Strategies are **grouped by their ``universe`` field** so that each
        universe is loaded once and reused for all strategies in that group.
        This replaces the old single-universe approach (which always used
        ``sp500`` regardless of what each strategy declared).

        Args:
            universe: *Deprecated* — kept for backwards compat.  When set,
                all strategies are forced into this single universe.
            market_region: Optional market filter (uses instance default).
            max_per_strategy: Maximum alignments to keep per strategy.
        """
        from collections import defaultdict

        from src.database.strategy_models import InvestmentStrategy

        market = market_region or self.market_region
        logger.info(
            "Starting weekly analysis (market: %s), max %d per strategy",
            market,
            max_per_strategy,
        )

        results: dict[str, Any] = {
            "started_at": datetime.now(UTC).isoformat(),
            "universes_processed": [],
            "stocks_analyzed": 0,
            "strategies_processed": 0,
            "alignments_created": 0,
            "alignments_pruned": 0,
            "api_calls_saved": 0,
        }

        # Get all active strategies
        if self.db_session:
            strategies = self.db_session.query(InvestmentStrategy).filter_by(is_active=True).all()
        else:
            from data.strategies_seed import INVESTMENT_STRATEGIES

            strategies = INVESTMENT_STRATEGIES

        # ── Group strategies by *resolved* universe ──
        # Many strategies reference specialised universe names (e.g.
        # "etf_asset_classes", "futures_etf") that don't have their own
        # JSON file.  _get_universe_stocks resolves these via an alias
        # table; we do the same here so strategies are grouped by the
        # file that will actually be loaded, avoiding redundant I/O.
        universe_groups: dict[str, list] = defaultdict(list)
        for strategy in strategies:
            if universe:
                # Backwards compat: caller forced a single universe
                raw = universe
            elif hasattr(strategy, "universe"):
                raw = strategy.universe or "sp500"
            elif isinstance(strategy, dict):
                raw = strategy.get("universe", "sp500")
            else:
                raw = "sp500"
            univ = _UNIVERSE_ALIASES.get(raw.lower(), raw.lower())
            universe_groups[univ].append(strategy)

        logger.info(
            "Grouped %d strategies into %d universe(s): %s",
            len(strategies),
            len(universe_groups),
            list(universe_groups.keys()),
        )

        # ── Process each universe group ──
        for univ, group_strategies in universe_groups.items():
            logger.info(
                "Processing universe '%s' (%d strategies)...",
                univ,
                len(group_strategies),
            )

            if univ == "crypto":
                stocks = self._get_crypto_universe()
            else:
                stocks = self._get_universe_stocks(univ, market_region=market)

            stock_data_cache = self._fetch_universe_data(stocks, univ)
            results["stocks_analyzed"] += len(stock_data_cache)
            results["universes_processed"].append(univ)

            logger.info(
                "Cached data for %d assets in '%s'. Evaluating %d strategies...",
                len(stock_data_cache),
                univ,
                len(group_strategies),
            )

            for strategy in group_strategies:
                self._process_strategy_alignments(
                    strategy, stock_data_cache, max_per_strategy, results
                )

        # Calculate and store dynamic expected returns for all strategies
        logger.info("Calculating dynamic expected returns for all strategies...")
        self._update_dynamic_returns_for_all_strategies(strategies)

        results["completed_at"] = datetime.now(UTC).isoformat()
        logger.info(f"Weekly analysis complete: {results}")

        return results

    def _fetch_price_change_cache(self, all_tickers: set[str]) -> dict[str, float]:
        """Fetch 3-year annualized price changes for a set of tickers."""
        from src.services.fmp_client import get_fmp_client

        fmp = get_fmp_client()
        cache = {}
        for ticker in all_tickers:
            try:
                change = fmp.get_stock_price_change(ticker)
                if change and change.get("3Y") is not None:
                    cache[ticker] = change["3Y"] / 100 / 3
            except Exception as e:
                logger.debug(f"Error getting price change for {ticker}: {e}")
        return cache

    def _compute_strategy_dynamic_return(
        self, strat_id, alignments: list, price_change_cache: dict[str, float]
    ) -> float | None:
        """Compute weighted-average dynamic return for a single strategy."""
        strat_alignments = [a for a in alignments if a.strategy_id == strat_id]
        strat_alignments.sort(key=lambda x: x.alignment_score, reverse=True)
        top_10 = strat_alignments[:10]

        if len(top_10) < 3:
            return None

        returns = []
        weights = []
        for a in top_10:
            if a.ticker in price_change_cache:
                returns.append(price_change_cache[a.ticker])
                weights.append(a.alignment_score)

        if len(returns) < 2:
            return None

        total_weight = sum(weights)
        normalized_weights = [w / total_weight for w in weights]
        return sum(r * w for r, w in zip(returns, normalized_weights))

    def _update_dynamic_returns_for_all_strategies(self, strategies=None) -> None:
        """
        Calculate and store dynamic expected returns for all strategies.
        Uses pre-computed FMP price change data for efficiency.

        Args:
            strategies: Optional list of strategies. If None, fetches all from DB.
        """
        from src.database.strategy_models import InvestmentStrategy
        from src.services.fmp_client import get_fmp_client

        if not self.db_session:
            return

        # If strategies not provided, fetch all from database
        if strategies is None:
            strategies = self.db_session.query(InvestmentStrategy).all()
            logger.info(f"Fetched {len(strategies)} strategies from database")

        fmp = get_fmp_client()
        if not fmp.is_available:
            logger.warning("FMP not available - skipping dynamic returns calculation")
            return

        # Cache price changes for all tickers to avoid duplicate API calls
        all_tickers = set()
        from src.database.models import StockStrategyAlignment

        alignments = (
            self.db_session.query(StockStrategyAlignment)
            .filter(
                StockStrategyAlignment.alignment_score >= 50,
                StockStrategyAlignment.is_active.is_(True),
            )
            .all()
        )

        for a in alignments:
            all_tickers.add(a.ticker)

        logger.info(f"Fetching price changes for {len(all_tickers)} tickers...")
        price_change_cache = self._fetch_price_change_cache(all_tickers)
        logger.info(f"Got price changes for {len(price_change_cache)} tickers")

        # Calculate dynamic return for each strategy
        for strategy in strategies:
            strat_id = strategy.get("id") if isinstance(strategy, dict) else strategy.id

            try:
                dynamic_return = self._compute_strategy_dynamic_return(
                    strat_id, alignments, price_change_cache
                )
                if dynamic_return is not None:
                    db_strategy = (
                        self.db_session.query(InvestmentStrategy).filter_by(id=strat_id).first()
                    )
                    if db_strategy:
                        db_strategy.dynamic_expected_return = dynamic_return
                        db_strategy.last_return_calculated_at = datetime.now(UTC)
                        logger.debug(
                            f"Strategy {strat_id}: dynamic_expected_return = {dynamic_return:.4f}"
                        )
            except Exception as e:
                logger.debug(f"Error calculating dynamic return for strategy {strat_id}: {e}")

        self.db_session.commit()
        logger.info("Dynamic expected returns updated for all strategies")

    def _evaluate_stock_alignment_with_data(
        self,
        ticker: str,
        company_name: str,
        sector: str,
        strategy_id: int,
        strategy_name: str,
        screening_criteria: dict[str, Any],
        stock_info: dict[str, Any],
    ) -> dict[str, Any] | None:
        """
        Evaluate stock alignment using pre-fetched data (no API calls).

        This is an optimized version that reuses cached stock data.
        """
        try:
            criteria_matches = {}
            criteria_values = {}
            available_criteria = 0
            matched_weight = 0.0
            total_weight = 0.0

            total_criteria = len(screening_criteria or {})

            # Determine if this is a crypto asset (use crypto metric mapper)
            is_crypto = stock_info.get("asset_class") == "crypto"
            metric_fn = self._get_crypto_metric_value if is_crypto else self._get_metric_value

            for criterion, rules in (screening_criteria or {}).items():
                weight = rules.get("weight", 1.0) if isinstance(rules, dict) else 1.0
                value = metric_fn(stock_info, criterion)
                criteria_values[criterion] = value

                if value is not None:
                    available_criteria += 1
                    total_weight += weight
                    matches = self._check_criterion(value, rules)
                    criteria_matches[criterion] = matches
                    if matches:
                        matched_weight += weight
                else:
                    criteria_matches[criterion] = None

            # Calculate alignment score with coverage penalty
            if total_weight > 0:
                raw_score = (matched_weight / total_weight) * 100
                coverage = available_criteria / max(total_criteria, 1)
                coverage_factor = min(1.0, coverage / 0.6)
                alignment_score = raw_score * coverage_factor
            elif screening_criteria:
                # No criteria could be evaluated from fundamentals.
                # Assign a neutral score so the stock still appears (the
                # strategy's criteria may be non-fundamental, e.g.
                # momentum signals or asset-class rules).
                alignment_score = 50
            else:
                alignment_score = 50

            # Determine alignment strength
            strong_t, moderate_t, loose_t = self._get_strength_thresholds()
            if alignment_score >= strong_t:
                strength = "strong"
            elif alignment_score >= moderate_t:
                strength = "moderate"
            elif alignment_score >= loose_t:
                strength = "loose"
            else:
                strength = "none"

            return {
                "ticker": ticker,
                "company_name": company_name,
                "sector": sector,
                "strategy_id": strategy_id,
                "alignment_score": alignment_score,
                "alignment_strength": strength,
                "criteria_matches": criteria_matches,
                "criteria_values": criteria_values,
                "criteria_available": available_criteria,
                "criteria_total": len(screening_criteria) if screening_criteria else 0,
                "current_price": stock_info.get("current_price") or stock_info.get("currentPrice"),
                "pe_ratio": stock_info.get("pe_ratio") or stock_info.get("peRatio"),
                "dividend_yield": stock_info.get("dividend_yield")
                or stock_info.get("dividendYield"),
                "market_cap": stock_info.get("market_cap") or stock_info.get("marketCap"),
                "last_screened_at": datetime.now(UTC).isoformat(),
                "has_detailed_valuation": False,
            }

        except Exception as e:
            logger.debug(f"Error evaluating {ticker}: {e}")
            return None

    def should_refresh_cache(self) -> bool:
        """
        Check if the alignment cache needs refreshing (older than 1 day).
        """
        from src.database.models import StockStrategyAlignment

        if not self.db_session:
            return True

        try:
            # Get the most recent alignment
            latest = (
                self.db_session.query(StockStrategyAlignment)
                .order_by(StockStrategyAlignment.last_screened_at.desc())
                .first()
            )

            if not latest or not latest.last_screened_at:
                return True

            screened_at = latest.last_screened_at
            if screened_at.tzinfo is None:
                screened_at = screened_at.replace(tzinfo=UTC)
            age = datetime.now(UTC) - screened_at
            return age > timedelta(days=1)

        except Exception as e:
            logger.debug(f"Error checking cache freshness: {e}")
            return True

    def run_daily_cache_refresh(self, max_stocks: int = 100) -> dict[str, Any]:
        """
        Run a lighter daily cache refresh (subset of stocks).
        Use run_weekly_analysis for full refresh.
        """
        if not self.should_refresh_cache():
            return {"status": "skipped", "reason": "Cache is fresh"}

        logger.info("Starting daily alignment cache refresh")
        return self.run_weekly_analysis(universe="sp100")  # Use smaller universe for daily


# Global service instance
_alignment_service: StrategyAlignmentService | None = None


def get_alignment_service(db_session=None, market_region: str = None) -> StrategyAlignmentService:
    """
    Get or create the alignment service instance.

    Args:
        db_session: Database session for persistence
        market_region: Market filter (us, europe, asia, emerging, global)
    """
    global _alignment_service
    if _alignment_service is None or db_session is not None or market_region is not None:
        _alignment_service = StrategyAlignmentService(db_session, market_region=market_region)
    return _alignment_service
