"""
Strategy Signal Evaluator — evaluates positions against strategy criteria.

For each position linked to a strategy, checks whether the stock still satisfies
the strategy's screening_criteria (fundamental + technical bounds) and structured
exit rules (stop-loss, trailing stop, MA cross).  Returns per-position signal
results that the RebalancingAgent can act on.

Usage:
    from src.services.strategy_signal_service import StrategySignalEvaluator

    evaluator = StrategySignalEvaluator(db)
    results = evaluator.evaluate_portfolio(portfolio_id)
    for r in results:
        if r.signal == SignalType.EXIT:
            print(f"{r.ticker}: exit signal — {r.reason}")
"""

import enum
import logging
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from src.database.models import Investment

logger = logging.getLogger(__name__)


# ─── Data Types ──────────────────────────────────────────────────────────────


class SignalType(enum.StrEnum):
    """Signal classification for a position."""

    HOLD = "hold"  # Criteria satisfied — keep position
    WATCH = "watch"  # Borderline — criteria weakening
    EXIT = "exit"  # Criteria violated — recommend exit


@dataclass
class CriterionResult:
    """Result of evaluating a single screening criterion."""

    name: str
    passed: bool | None  # None = data unavailable
    value: float | None  # Actual metric value
    min_bound: float | None
    max_bound: float | None
    weight: float


@dataclass
class SignalResult:
    """Full evaluation result for a single position."""

    ticker: str
    position_id: int
    strategy_id: int
    signal: SignalType
    confidence: float  # 0.0-1.0 (1.0 = strong hold, 0.0 = strong exit)
    criteria_results: list[CriterionResult] = field(default_factory=list)
    exit_triggers: list[str] = field(default_factory=list)
    reason: str = ""
    evaluated_at: str = ""

    def to_dict(self) -> dict[str, Any]:
        return {
            "ticker": self.ticker,
            "position_id": self.position_id,
            "strategy_id": self.strategy_id,
            "signal": self.signal.value,
            "confidence": round(self.confidence, 4),
            "criteria_results": [
                {
                    "name": c.name,
                    "passed": c.passed,
                    "value": c.value,
                    "min": c.min_bound,
                    "max": c.max_bound,
                    "weight": c.weight,
                }
                for c in self.criteria_results
            ],
            "exit_triggers": self.exit_triggers,
            "reason": self.reason,
            "evaluated_at": self.evaluated_at,
        }


# ─── Metric Resolution (reuses alignment pattern) ───────────────────────────

# Canonical criterion name → list of provider key aliases (try in order).
# This is the same map used by StrategyAlignmentService._get_metric_value()
# but kept here for independence from that service's class state.
METRIC_KEY_MAP: dict[str, list[str]] = {
    # Value metrics
    "pe_ratio": ["pe_ratio", "peRatio", "priceToEarningsRatio", "trailingPE", "forwardPE"],
    "pb_ratio": ["pb_ratio", "pbRatio", "priceToBookRatio", "priceToBook"],
    "peg_ratio": ["peg_ratio", "trailingPEG1Y", "priceToEarningsGrowthRatio", "pegRatio"],
    "ps_ratio": ["ps_ratio", "priceToSalesRatio", "priceToSalesTrailing12Months"],
    "ev_ebitda": ["ev_ebitda", "evToEBITDA", "enterpriseToEbitda"],
    "ev_revenue": ["ev_revenue", "enterpriseValueOverRevenue", "enterpriseToRevenue"],
    # Quality metrics
    "current_ratio": ["current_ratio", "currentRatio"],
    "quick_ratio": ["quick_ratio", "quickRatio"],
    "debt_to_equity": ["debt_to_equity", "debtToEquityRatio", "debtToEquity"],
    "roe": ["roe", "returnOnEquity"],
    "roic": ["roic", "returnOnCapitalEmployed", "roe", "returnOnEquity"],
    "roa": ["roa", "returnOnAssets"],
    "gross_margin": ["gross_margin", "grossProfitMargin", "grossMargins"],
    "operating_margin": ["operating_margin", "operatingProfitMargin", "operatingMargins"],
    "profit_margin": ["profit_margin", "netProfitMargin", "profitMargins"],
    "net_margin": ["profit_margin", "netProfitMargin", "profitMargins"],
    "ebitda_margin": ["ebitda_margin", "ebitdaMargin", "ebitdaMargins"],
    # Growth metrics
    "revenue_growth": ["revenue_growth", "revenueGrowth"],
    "revenue_growth_5yr": ["revenue_growth", "revenueGrowth"],
    "earnings_growth": [
        "earnings_growth",
        "netIncomeGrowth",
        "earningsGrowth",
        "earningsQuarterlyGrowth",
    ],
    "earnings_growth_5yr": ["earnings_growth", "netIncomeGrowth", "earningsGrowth"],
    "eps_growth": ["eps_growth", "epsgrowth", "epsGrowth", "earningsGrowth"],
    # Dividend metrics
    "dividend_yield": ["dividend_yield", "dividendYield", "divCash"],
    "payout_ratio": ["payout_ratio", "payoutRatio"],
    "dividend_growth_5yr": ["dividend_yield", "dividendYield"],
    "dividend_growth_rate": ["dividend_growth_rate", "dividendGrowth5Y"],
    # Risk / size metrics
    "beta": ["beta"],
    "market_cap": ["market_cap", "marketCap", "mktCap", "market_capitalization"],
    "current_price": ["current_price", "currentPrice", "price", "regularMarketPrice", "close"],
    # Aliases
    "trailing_pe": ["pe_ratio", "peRatio", "trailingPE"],
    "forward_pe": ["forward_pe", "forwardPE"],
    "price_to_book": ["pb_ratio", "pbRatio", "priceToBook"],
    "price_to_sales": ["ps_ratio", "priceToSalesTrailing12Months"],
    "free_cash_flow": ["free_cash_flow", "freeCashflow"],
    "operating_cash_flow": ["operatingCashflow"],
    "total_debt": ["total_debt", "totalDebt"],
    "total_cash": ["total_cash", "totalCash"],
    "book_value": ["book_value", "bookValuePerShare", "bookValue"],
    # Derived technical metrics (computed from price history)
    "momentum_12m": ["momentum_12m"],
    "momentum_6m": ["momentum_6m"],
    "momentum_1m": ["momentum_1m"],
    "return_12m_excl_1m": ["return_12m_excl_1m"],
    "volatility_annual": ["volatility_annual"],
    "volatility_20d": ["volatility_20d"],
    "above_200dma": ["above_200dma"],
    "above_50dma": ["above_50dma"],
    "trend_strength": ["trend_strength"],
    "pct_from_52w_high": ["pct_from_52w_high"],
    "rsi_14d": ["rsi_14d"],
    "max_drawdown_1y": ["max_drawdown_1y"],
    "sharpe_1y": ["sharpe_1y"],
    "earnings_surprise_pct": ["earnings_surprise_pct", "earningsSurprise"],
}


# ─── Evaluator Service ──────────────────────────────────────────────────────


class StrategySignalEvaluator:
    """
    Evaluates portfolio positions against their linked strategy's criteria.

    For each position that has a ``strategy_id``, loads the strategy's
    ``screening_criteria`` JSON and checks whether the stock's current
    fundamentals and technical metrics still satisfy the bounds.

    Thresholds:
        confidence >= 0.60  →  HOLD
        0.35 <= confidence < 0.60  →  WATCH
        confidence < 0.35  →  EXIT

    Additionally checks structured exit conditions:
        - Stop-loss: price dropped more than X% from entry
        - Trailing stop: price dropped more than X% from recent high
        - MA cross: price below 200-day MA (for momentum strategies)
    """

    # Confidence thresholds
    HOLD_THRESHOLD = 0.60
    WATCH_THRESHOLD = 0.35

    # Default exit rule parameters (used when strategy doesn't specify)
    DEFAULT_STOP_LOSS_PCT = 0.25  # 25% from entry
    DEFAULT_TRAILING_STOP_PCT = 0.20  # 20% from high
    DEFAULT_MA_PERIOD = 200

    def __init__(self, db: Session):
        self.db = db

    # ─── Public API ─────────────────────────────────────────────────────────

    def evaluate_portfolio(
        self,
        portfolio_id: int,
        *,
        positions: list[Investment] | None = None,
    ) -> list[SignalResult]:
        """
        Evaluate all strategy-linked positions in a portfolio.

        Args:
            portfolio_id: Portfolio to evaluate.
            positions: Pre-loaded positions (optional, avoids extra query).

        Returns:
            List of SignalResult for each strategy-linked position.
        """
        if positions is None:
            from src.services.position_service import PositionService

            svc = PositionService(self.db)
            positions = svc.list_positions(portfolio_id)

        # Only evaluate positions that are linked to a strategy
        strategy_positions = [p for p in positions if p.strategy_id]
        if not strategy_positions:
            return []

        # Group positions by strategy to batch-load strategy data
        strategies_cache: dict[int, dict] = {}
        results: list[SignalResult] = []

        for pos in strategy_positions:
            strategy = self._get_strategy(pos.strategy_id, strategies_cache)
            if not strategy:
                logger.warning(
                    f"Strategy {pos.strategy_id} not found for position {pos.ticker} (id={pos.id})"
                )
                continue

            result = self.evaluate_position(pos, strategy)
            results.append(result)

        return results

    def evaluate_position(
        self,
        position: Investment,
        strategy: dict[str, Any],
    ) -> SignalResult:
        """
        Evaluate a single position against its strategy's criteria.

        Args:
            position: The Investment position to evaluate.
            strategy: Strategy dict with screening_criteria, exit_rules, etc.

        Returns:
            SignalResult with signal type, confidence, and details.
        """
        ticker = position.ticker
        strategy_id = position.strategy_id or strategy.get("id", 0)
        now = datetime.now(UTC).isoformat()

        # 1. Fetch live market data for the stock
        stock_info = self._fetch_stock_data(ticker)
        if not stock_info:
            # Can't evaluate without data — default to WATCH
            return SignalResult(
                ticker=ticker,
                position_id=position.id,
                strategy_id=strategy_id,
                signal=SignalType.WATCH,
                confidence=0.50,
                reason="Market data unavailable — cannot evaluate criteria",
                evaluated_at=now,
            )

        # 2. Evaluate screening criteria (fundamental + technical bounds)
        screening_criteria = strategy.get("screening_criteria") or {}
        criteria_results, criteria_confidence = self._evaluate_screening_criteria(
            stock_info, screening_criteria
        )

        # 3. Check structured exit conditions
        exit_triggers = self._check_exit_conditions(position, stock_info, strategy)

        # 4. Compute composite confidence
        # If any hard exit trigger fires, cap confidence at WATCH level
        if exit_triggers:
            confidence = min(criteria_confidence, self.WATCH_THRESHOLD - 0.01)
        else:
            confidence = criteria_confidence

        # 5. Classify signal
        if confidence >= self.HOLD_THRESHOLD:
            signal = SignalType.HOLD
        elif confidence >= self.WATCH_THRESHOLD:
            signal = SignalType.WATCH
        else:
            signal = SignalType.EXIT

        # 6. Build human-readable reason
        reason = self._build_reason(signal, criteria_results, exit_triggers, confidence)

        return SignalResult(
            ticker=ticker,
            position_id=position.id,
            strategy_id=strategy_id,
            signal=signal,
            confidence=confidence,
            criteria_results=criteria_results,
            exit_triggers=exit_triggers,
            reason=reason,
            evaluated_at=now,
        )

    # ─── Screening Criteria Evaluation ──────────────────────────────────────

    def _evaluate_screening_criteria(
        self,
        stock_info: dict[str, Any],
        screening_criteria: dict[str, Any],
    ) -> tuple[list[CriterionResult], float]:
        """
        Evaluate screening criteria against live stock data.

        Returns:
            (list of CriterionResult, confidence score 0.0-1.0)
        """
        if not screening_criteria:
            # No criteria defined — neutral confidence
            return [], 0.70

        results: list[CriterionResult] = []
        matched_weight = 0.0
        total_weight = 0.0

        for criterion_name, rules in screening_criteria.items():
            if not isinstance(rules, dict):
                continue

            weight = rules.get("weight", 1.0)
            min_bound = rules.get("min")
            max_bound = rules.get("max")

            # Resolve metric value from stock data
            value = self._get_metric_value(stock_info, criterion_name)

            if value is not None:
                total_weight += weight
                passed = self._check_criterion(value, rules)
                if passed:
                    matched_weight += weight
            else:
                passed = None  # Data unavailable

            results.append(
                CriterionResult(
                    name=criterion_name,
                    passed=passed,
                    value=round(value, 4) if value is not None else None,
                    min_bound=min_bound,
                    max_bound=max_bound,
                    weight=weight,
                )
            )

        # Calculate confidence with coverage factor
        if total_weight > 0:
            raw_confidence = matched_weight / total_weight
            # Apply coverage penalty — if we could only evaluate <60% of
            # criteria, reduce confidence proportionally
            total_criteria = len(screening_criteria)
            evaluated = sum(1 for r in results if r.passed is not None)
            coverage = evaluated / max(total_criteria, 1)
            coverage_factor = min(1.0, coverage / 0.60)
            confidence = raw_confidence * coverage_factor
        else:
            confidence = 0.70  # No evaluable criteria — neutral

        return results, confidence

    @staticmethod
    def _check_criterion(value: float, rules: dict) -> bool:
        """Check if a metric value satisfies min/max bounds."""
        if value is None:
            return False

        min_val = rules.get("min")
        max_val = rules.get("max")

        if min_val is not None and value < min_val:
            return False
        if max_val is not None and value > max_val:
            return False

        return True

    # ─── Exit Condition Checks ──────────────────────────────────────────────

    def _check_exit_conditions(
        self,
        position: Investment,
        stock_info: dict[str, Any],
        strategy: dict[str, Any],
    ) -> list[str]:
        """
        Check structured exit conditions beyond screening criteria.

        Returns list of triggered exit reason strings.
        """
        triggers: list[str] = []

        current_price = self._get_metric_value(stock_info, "current_price")
        if current_price is None or current_price <= 0:
            return triggers

        entry_price = float(position.avg_cost or position.purchase_price or 0)
        if entry_price <= 0:
            return triggers

        # Parse exit rules for structured parameters
        exit_rules = strategy.get("exit_rules") or {}
        strategy_category = strategy.get("category", "")

        # 1. Stop-loss check
        stop_loss_pct = self._parse_stop_loss(exit_rules)
        if stop_loss_pct and current_price < entry_price * (1 - stop_loss_pct):
            loss_pct = (entry_price - current_price) / entry_price * 100
            triggers.append(
                f"Stop-loss triggered: down {loss_pct:.1f}% from entry "
                f"(threshold: {stop_loss_pct * 100:.0f}%)"
            )

        # 2. Trailing stop check (price from recent high)
        pct_from_high = stock_info.get("pct_from_52w_high")
        trailing_pct = self._parse_trailing_stop(exit_rules)
        if pct_from_high is not None and trailing_pct:
            # pct_from_52w_high is negative (e.g., -0.15 = 15% below high)
            if abs(pct_from_high) > trailing_pct:
                triggers.append(
                    f"Trailing stop triggered: {abs(pct_from_high) * 100:.1f}% "
                    f"below 52-week high (threshold: {trailing_pct * 100:.0f}%)"
                )

        # 3. MA cross check (for momentum strategies)
        if self._is_momentum_strategy(strategy_category):
            above_200dma = stock_info.get("above_200dma")
            if above_200dma is not None and above_200dma < 1.0:
                triggers.append("Price below 200-day moving average (momentum strategy)")

            above_50dma = stock_info.get("above_50dma")
            if above_50dma is not None and above_50dma < 1.0:
                triggers.append("Price below 50-day moving average (momentum strategy)")

        # 4. RSI extreme check
        rsi = stock_info.get("rsi_14d")
        if rsi is not None and rsi > 80:
            triggers.append(f"RSI extremely overbought: {rsi:.1f} (>80 — consider profit taking)")

        return triggers

    def _parse_stop_loss(self, exit_rules: dict) -> float | None:
        """Extract stop-loss percentage from exit rules."""
        stop_text = exit_rules.get("stop_loss", "")
        if not stop_text:
            return self.DEFAULT_STOP_LOSS_PCT

        # Try to parse percentage from text like "7-8% hard stop from entry"
        return self._extract_percentage(stop_text) or self.DEFAULT_STOP_LOSS_PCT

    def _parse_trailing_stop(self, exit_rules: dict) -> float | None:
        """Extract trailing stop percentage from exit rules."""
        # Check for trailing stop text
        for key in ("trailing_stop", "profit_target", "technical"):
            text = exit_rules.get(key, "")
            if "trailing" in text.lower():
                pct = self._extract_percentage(text)
                if pct:
                    return pct

        return self.DEFAULT_TRAILING_STOP_PCT

    @staticmethod
    def _extract_percentage(text: str) -> float | None:
        """Extract a percentage value from human-readable text."""
        import re

        # Match patterns like "7-8%", "25%", "7.5%"
        match = re.search(r"(\d+(?:\.\d+)?)\s*%", text)
        if match:
            return float(match.group(1)) / 100.0
        return None

    @staticmethod
    def _is_momentum_strategy(category: str) -> bool:
        """Check if strategy category is momentum-based."""
        momentum_categories = {
            "momentum",
            "trend_following",
            "growth",
            "technical",
            "quantitative_momentum",
            "high_growth_momentum",
        }
        return (category or "").lower().replace(" ", "_") in momentum_categories

    # ─── Data Fetching ──────────────────────────────────────────────────────

    def _fetch_stock_data(self, ticker: str) -> dict[str, Any] | None:
        """
        Fetch fundamental + derived technical data for a ticker.

        Uses DataProviderRouter (FMP → Polygon → Tiingo → yfinance) for
        fundamentals and computes derived metrics (momentum, volatility,
        MA signals, RSI, drawdown) from price history.
        """
        try:
            from src.services.data_provider_router import get_data_router

            router = get_data_router()
            info = router.get_stock_fundamentals(ticker) or {}

            # Compute derived technical metrics from price history
            from src.services.strategy_alignment import _compute_derived_metrics

            info = _compute_derived_metrics(ticker, info)

            return info

        except Exception as e:
            logger.warning(f"Failed to fetch stock data for {ticker}: {e}")
            return None

    @staticmethod
    def _get_metric_value(stock_info: dict, criterion: str) -> float | None:
        """Map criterion name to actual stock metric value."""
        keys = METRIC_KEY_MAP.get(criterion, [criterion])
        for key in keys:
            value = stock_info.get(key)
            if value is not None:
                try:
                    return float(value)
                except (TypeError, ValueError):
                    continue
        return None

    # ─── Strategy Loading ───────────────────────────────────────────────────

    def _get_strategy(
        self,
        strategy_id: int,
        cache: dict[int, dict],
    ) -> dict[str, Any] | None:
        """Load strategy dict, caching to avoid repeated DB queries."""
        if strategy_id in cache:
            return cache[strategy_id]

        from src.database.strategy_models import InvestmentStrategy

        strategy = (
            self.db.query(InvestmentStrategy).filter(InvestmentStrategy.id == strategy_id).first()
        )

        if strategy:
            data = {
                "id": strategy.id,
                "name": strategy.name,
                "slug": strategy.slug,
                "category": strategy.category,
                "screening_criteria": strategy.screening_criteria or {},
                "entry_rules": strategy.entry_rules or {},
                "exit_rules": strategy.exit_rules or {},
                "parameters": strategy.parameters or {},
            }
            cache[strategy_id] = data
            return data

        cache[strategy_id] = None
        return None

    # ─── Reason Formatting ──────────────────────────────────────────────────

    @staticmethod
    def _build_reason(
        signal: SignalType,
        criteria_results: list[CriterionResult],
        exit_triggers: list[str],
        confidence: float,
    ) -> str:
        """Build a human-readable summary of the evaluation."""
        parts: list[str] = []

        # Summary line
        evaluated = [c for c in criteria_results if c.passed is not None]
        passed = [c for c in evaluated if c.passed]
        failed = [c for c in evaluated if not c.passed]

        if evaluated:
            parts.append(
                f"Screening: {len(passed)}/{len(evaluated)} criteria met "
                f"(confidence: {confidence:.0%})"
            )

        if failed:
            failed_names = [c.name for c in failed[:3]]
            parts.append(f"Failed: {', '.join(failed_names)}")

        if exit_triggers:
            parts.append(f"Exit triggers: {'; '.join(exit_triggers[:2])}")

        if signal == SignalType.EXIT:
            parts.append("Recommendation: EXIT — strategy criteria no longer met")
        elif signal == SignalType.WATCH:
            parts.append("Recommendation: WATCH — criteria weakening")
        else:
            parts.append("Recommendation: HOLD — criteria satisfied")

        return " | ".join(parts)

    # ─── Batch Evaluation (for scheduled tasks) ─────────────────────────────

    def evaluate_all_user_portfolios(
        self,
        user_id: int,
    ) -> dict[int, list[SignalResult]]:
        """
        Evaluate all strategy-linked positions across all of a user's portfolios.

        Returns:
            dict mapping portfolio_id → list of SignalResult
        """
        from src.database.models import UserPortfolio
        from src.services.position_service import PositionService

        portfolios = (
            self.db.query(UserPortfolio)
            .filter(UserPortfolio.user_id == user_id, UserPortfolio.is_deleted.is_(False))
            .all()
        )

        svc = PositionService(self.db)
        results: dict[int, list[SignalResult]] = {}

        for portfolio in portfolios:
            positions = svc.list_positions(portfolio.id)
            portfolio_results = self.evaluate_portfolio(portfolio.id, positions=positions)
            if portfolio_results:
                results[portfolio.id] = portfolio_results

        return results

    def get_exit_signals(
        self,
        portfolio_id: int,
        *,
        positions: list[Investment] | None = None,
    ) -> list[SignalResult]:
        """
        Convenience method: returns only EXIT signals for a portfolio.

        Used by the RebalancingAgent to identify positions that should be
        closed or substituted due to strategy criteria violations.
        """
        all_results = self.evaluate_portfolio(portfolio_id, positions=positions)
        return [r for r in all_results if r.signal == SignalType.EXIT]

    def get_watch_signals(
        self,
        portfolio_id: int,
        *,
        positions: list[Investment] | None = None,
    ) -> list[SignalResult]:
        """
        Convenience method: returns only WATCH signals for a portfolio.

        Used for notifications — positions that may need attention soon.
        """
        all_results = self.evaluate_portfolio(portfolio_id, positions=positions)
        return [r for r in all_results if r.signal == SignalType.WATCH]
