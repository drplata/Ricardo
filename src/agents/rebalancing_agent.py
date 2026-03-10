"""
Rebalancing Agent (v7.0 §6)

Autonomous agent that evaluates portfolio drift, checks suitability,
finds substitutes, and executes trades (or proposes them) based on
user-configured RebalancePreferences.

Three modes:
  - manual:     Detect drift → log RebalanceAction (status=planned) → notify user
  - semi_auto:  Detect drift → propose trades → user confirms → execute
  - full_auto:  Detect drift → evaluate suitability → execute trades automatically

Trigger types:
  - scheduled:      Celery beat (daily/weekly/monthly per prefs)
  - event_news:     News signal + sentiment drop
  - event_earnings: Earnings surprise
  - manual:         User-initiated from UI
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from decimal import Decimal
from typing import Any

from sqlalchemy.orm import Session

from src.database.broker_models import (
    RebalanceAction,
    RebalanceMode,
    RebalancePreferences,
    SyncedPosition,
    UnsuitableAction,
)

logger = logging.getLogger(__name__)


# ── DTOs ─────────────────────────────────────────────────────────────────────


class DriftItem:
    """A single position's drift from target weight."""

    def __init__(
        self,
        symbol: str,
        current_weight: float,
        target_weight: float,
        drift: float,
        market_value: float,
        shares: float,
    ):
        self.symbol = symbol
        self.current_weight = current_weight
        self.target_weight = target_weight
        self.drift = drift  # positive = overweight, negative = underweight
        self.market_value = market_value
        self.shares = shares


class RebalancePlan:
    """The output of the agent's analysis — a set of proposed actions."""

    def __init__(self):
        self.actions: list[dict[str, Any]] = []
        self.max_drift: float = 0.0
        self.needs_rebalance: bool = False
        self.total_trade_value: float = 0.0


# ── Agent ────────────────────────────────────────────────────────────────────


class RebalancingAgent:
    """
    The rebalancing brain.

    Usage:
        agent = RebalancingAgent(db)
        plan = agent.evaluate(portfolio_id=5, trigger_type="scheduled")
        if plan.needs_rebalance:
            results = await agent.execute(plan, portfolio_id=5)
    """

    def __init__(self, db: Session):
        self.db = db

    def evaluate(
        self,
        portfolio_id: int,
        user_id: int,
        trigger_type: str = "manual",
        trigger_detail: dict | None = None,
    ) -> RebalancePlan:
        """
        Evaluate whether a portfolio needs rebalancing.

        Steps:
          1. Load preferences
          2. Load current synced positions
          3. Load target allocations from strategy
          4. Calculate drift per position
          5. Build action plan if drift exceeds threshold
        """
        plan = RebalancePlan()

        # 1. Load preferences
        prefs = (
            self.db.query(RebalancePreferences)
            .filter(
                RebalancePreferences.portfolio_id == portfolio_id,
                RebalancePreferences.user_id == user_id,
            )
            .first()
        )
        if not prefs or not prefs.is_active:
            logger.info(f"No active rebalance prefs for portfolio {portfolio_id}")
            return plan

        threshold = prefs.drift_threshold or 0.05

        # 2. Load synced positions for this portfolio
        positions = (
            self.db.query(SyncedPosition)
            .filter(
                SyncedPosition.user_id == user_id,
                SyncedPosition.portfolio_id == portfolio_id,
                SyncedPosition.is_tracked.is_(True),
            )
            .all()
        )
        if not positions:
            logger.info(f"No tracked positions for portfolio {portfolio_id}")
            return plan

        # 3. Load target allocations from strategy
        targets = self._load_target_allocations(portfolio_id)
        if not targets:
            logger.info(f"No target allocations for portfolio {portfolio_id}")
            return plan

        # 4. Calculate drift
        total_value = sum(float(p.market_value or 0) for p in positions)
        if total_value <= 0:
            return plan

        drift_items: list[DriftItem] = []
        for pos in positions:
            mv = float(pos.market_value or 0)
            current_weight = mv / total_value if total_value > 0 else 0
            target_weight = targets.get(pos.symbol, 0.0)
            drift = current_weight - target_weight

            drift_items.append(
                DriftItem(
                    symbol=pos.symbol,
                    current_weight=current_weight,
                    target_weight=target_weight,
                    drift=drift,
                    market_value=mv,
                    shares=float(pos.quantity or 0),
                )
            )

        # Check for target positions not in portfolio (underweight from 0)
        current_symbols = {p.symbol for p in positions}
        for ticker, tw in targets.items():
            if ticker not in current_symbols and tw > 0:
                drift_items.append(
                    DriftItem(
                        symbol=ticker,
                        current_weight=0.0,
                        target_weight=tw,
                        drift=-tw,
                        market_value=0.0,
                        shares=0.0,
                    )
                )

        # 4b. Check strategy signals (entry/exit criteria violations)
        signal_exit_items = self._check_strategy_signals(portfolio_id, user_id, drift_items)
        if signal_exit_items:
            drift_items.extend(signal_exit_items)

        # 5. Build plan
        plan.max_drift = max(abs(d.drift) for d in drift_items) if drift_items else 0.0
        has_signal_exits = len(signal_exit_items) > 0
        plan.needs_rebalance = plan.max_drift >= threshold or has_signal_exits

        if not plan.needs_rebalance:
            return plan

        mode = prefs.mode if hasattr(prefs.mode, "value") else RebalanceMode(prefs.mode)
        unsuitable = (
            prefs.unsuitable_action
            if hasattr(prefs.unsuitable_action, "value")
            else UnsuitableAction(prefs.unsuitable_action)
        )

        for item in drift_items:
            if abs(item.drift) < threshold:
                continue

            action = self._build_action(
                item=item,
                total_value=total_value,
                mode=mode,
                unsuitable=unsuitable,
                prefs=prefs,
                trigger_type=trigger_type,
                trigger_detail=trigger_detail,
                user_id=user_id,
                portfolio_id=portfolio_id,
            )
            if action:
                plan.actions.append(action)
                plan.total_trade_value += abs(action.get("trade_value", 0))

        return plan

    def _build_action(
        self,
        item: DriftItem,
        total_value: float,
        mode: RebalanceMode,
        unsuitable: UnsuitableAction,
        prefs: RebalancePreferences,
        trigger_type: str,
        trigger_detail: dict | None,
        user_id: int,
        portfolio_id: int,
    ) -> dict[str, Any] | None:
        """Build a single rebalance action for a drifted position."""
        # Check if this is a strategy signal exit (tagged by _check_strategy_signals)
        is_signal_exit = getattr(item, "_signal_exit", False)
        signal_reason = getattr(item, "_signal_reason", "")

        if is_signal_exit:
            # Strategy criteria violated — close entire position
            action_type = "signal_exit"
            trade_value = item.market_value
        elif item.drift > 0:
            action_type = "resize"  # overweight → sell some
            trade_value = item.drift * total_value
        elif item.current_weight == 0 and item.target_weight > 0:
            action_type = "add_position"  # new position
            trade_value = item.target_weight * total_value
        else:
            action_type = "resize"  # underweight → buy more
            trade_value = abs(item.drift) * total_value

        # Respect max_trade_size
        if prefs.max_trade_size:
            trade_value = min(trade_value, float(prefs.max_trade_size))

        # Estimate shares (if we have a price)
        shares = 0.0
        if item.market_value > 0 and item.shares > 0:
            price_est = item.market_value / item.shares
            shares = trade_value / price_est if price_est > 0 else 0

        # C1: Suitability check — uses FundamentalAnalyst, SentimentScout, TechnicalAnalyst
        is_suitable, suitability_score, suitability_reason = self._check_suitability(item.symbol)

        substitute_ticker: str | None = None
        if not is_suitable and unsuitable == UnsuitableAction.SELL_TO_CASH:
            action_type = "close_to_cash"
            trade_value = item.market_value
        elif not is_suitable and unsuitable == UnsuitableAction.AUTO_SUBSTITUTE:
            action_type = "substitute"
            # C2 + C3: Find substitute with sector exclusion
            excluded = list(prefs.excluded_sectors) if prefs.excluded_sectors else []
            substitutes = self._find_substitute(
                item.symbol, portfolio_id, excluded_sectors=excluded
            )
            if substitutes:
                substitute_ticker = substitutes[0]["ticker"]
        elif not is_suitable and unsuitable == UnsuitableAction.ASK:
            # Flag for user review — don't auto-trade
            action_type = "review_suitability"

        # Determine initial status based on mode
        if mode == RebalanceMode.FULL_AUTO:
            status = "pending_execution"
        elif mode == RebalanceMode.SEMI_AUTO:
            status = "pending_approval"
        else:
            status = "planned"

        mode_val = mode.value if hasattr(mode, "value") else mode

        return {
            "user_id": user_id,
            "portfolio_id": portfolio_id,
            "trigger_type": trigger_type,
            "trigger_detail": trigger_detail,
            "mode_used": mode_val,
            "action_type": action_type,
            "old_ticker": item.symbol if action_type != "add_position" else None,
            "new_ticker": (
                substitute_ticker
                if substitute_ticker
                else (item.symbol if action_type == "add_position" else None)
            ),
            "old_weight": round(item.current_weight, 6),
            "new_weight": round(item.target_weight, 6),
            "drift_amount": round(item.drift, 6),
            "shares_traded": round(shares, 6),
            "trade_value": round(trade_value, 2),
            "status": status,
            "suitability_score": round(suitability_score, 3),
            "suitability_reason": suitability_reason,
            "reason": (
                signal_reason
                if is_signal_exit
                else (
                    suitability_reason
                    if not is_suitable
                    else f"Drift {item.drift:+.2%} exceeds threshold {prefs.drift_threshold:.0%}"
                )
            ),
        }

    async def execute(
        self,
        plan: RebalancePlan,
        portfolio_id: int,
    ) -> dict[str, Any]:
        """
        Execute a rebalance plan.

        For full_auto mode: places orders through the broker adapter.
        For other modes: saves as RebalanceAction records for user review.

        Kill-switch guard: re-checks is_active immediately before execution
        so that toggling the switch halts any future automated trades.
        """
        # Kill switch — re-verify right before execution
        prefs = (
            self.db.query(RebalancePreferences)
            .filter(RebalancePreferences.portfolio_id == portfolio_id)
            .first()
        )
        if not prefs or not prefs.is_active:
            logger.warning(f"Kill switch active for portfolio {portfolio_id} — aborting execution")
            return {
                "actions_total": len(plan.actions),
                "executed": 0,
                "saved": 0,
                "errors": 0,
                "total_trade_value": 0,
                "halted": True,
                "reason": "Kill switch is active — rebalancing disabled for this portfolio",
            }

        # C8: Credit charging for full_auto rebalance (atomic with execution)
        has_full_auto = any(a.get("status") == "pending_execution" for a in plan.actions)
        if has_full_auto and plan.actions:
            try:
                from src.services.billing_service import BillingService

                billing = BillingService(self.db)
                rebal_user_id = plan.actions[0]["user_id"]
                credit_result = billing.deduct_credits_for_action(
                    rebal_user_id,
                    "auto_rebalance",
                    description=f"Auto-rebalance portfolio #{portfolio_id}",
                    metadata={"portfolio_id": portfolio_id},
                )
                if not credit_result.success:
                    logger.warning(
                        f"Insufficient credits for auto-rebalance on portfolio {portfolio_id}"
                    )
                    return {
                        "actions_total": len(plan.actions),
                        "executed": 0,
                        "saved": 0,
                        "errors": 0,
                        "total_trade_value": 0,
                        "halted": True,
                        "reason": "Insufficient credits for auto-rebalance",
                    }
            except Exception as e:
                logger.error(f"Credit check failed, proceeding anyway: {e}")

        executed = 0
        saved = 0
        errors = 0

        for action_data in plan.actions:
            try:
                # Save the action to the audit log
                db_action = RebalanceAction(
                    portfolio_id=action_data["portfolio_id"],
                    user_id=action_data["user_id"],
                    trigger_type=action_data["trigger_type"],
                    trigger_detail=action_data.get("trigger_detail"),
                    mode_used=action_data["mode_used"],
                    action_type=action_data["action_type"],
                    old_ticker=action_data.get("old_ticker"),
                    new_ticker=action_data.get("new_ticker"),
                    old_weight=action_data.get("old_weight"),
                    new_weight=action_data.get("new_weight"),
                    drift_amount=action_data.get("drift_amount"),
                    shares_traded=Decimal(str(action_data.get("shares_traded", 0))),
                    trade_value=Decimal(str(action_data.get("trade_value", 0))),
                    status=action_data["status"],
                    reason=action_data.get("reason"),
                )
                self.db.add(db_action)
                saved += 1

                # If full_auto and pending_execution → place order
                if action_data["status"] == "pending_execution":
                    order_result = await self._place_order(action_data)
                    if order_result:
                        db_action.order_id = order_result.get("order_id")
                        db_action.status = "executed"
                        db_action.completed_at = datetime.now(UTC)
                        executed += 1

                        # C7: Adjust allocations for close_to_cash
                        if action_data["action_type"] == "close_to_cash":
                            self._adjust_allocations_for_cash(
                                portfolio_id, action_data.get("old_ticker")
                            )
                    else:
                        db_action.status = "failed"
                        errors += 1

            except Exception as e:
                logger.error(f"Failed to process rebalance action: {e}", exc_info=True)
                errors += 1

        # Update last_rebalance_at
        prefs = (
            self.db.query(RebalancePreferences)
            .filter(RebalancePreferences.portfolio_id == portfolio_id)
            .first()
        )
        if prefs:
            prefs.last_rebalance_at = datetime.now(UTC)

        self.db.commit()

        # C9: Send rebalance notifications
        self._send_rebalance_notifications(
            user_id=plan.actions[0]["user_id"] if plan.actions else 0,
            portfolio_id=portfolio_id,
            executed=executed,
            saved=saved,
            errors=errors,
            total_trade_value=plan.total_trade_value,
        )

        return {
            "actions_total": len(plan.actions),
            "executed": executed,
            "saved": saved,
            "errors": errors,
            "total_trade_value": plan.total_trade_value,
            "completed_at": datetime.now(UTC).isoformat(),
        }

    async def _place_order(self, action: dict[str, Any]) -> dict[str, Any] | None:
        """Place a single order through the broker adapter."""
        try:
            from src.services.broker_adapter import BrokerAggregator, OrderRequest

            user_id = action["user_id"]
            agg = BrokerAggregator(self.db)
            adapter = agg.get_adapter(user_id)

            ticker = action.get("new_ticker") or action.get("old_ticker")
            if not ticker:
                return None

            # Determine side
            if action["action_type"] in ("close_to_cash",):
                side = "sell"
            elif action["drift_amount"] and action["drift_amount"] > 0:
                side = "sell"  # overweight → reduce
            else:
                side = "buy"  # underweight → increase

            shares = float(action.get("shares_traded", 0))
            if shares <= 0:
                return None

            order = OrderRequest(
                symbol=ticker,
                qty=shares,
                side=side,
                order_type="market",
            )

            result = await adapter.place_order(order)
            return {
                "order_id": result.order_id,
                "status": result.status,
                "filled_qty": result.filled_qty,
            }

        except Exception as e:
            logger.error(f"Order placement failed: {e}", exc_info=True)
            return None

    def _load_target_allocations(self, portfolio_id: int) -> dict[str, float]:
        """
        Load target allocations for a portfolio from its linked strategy.

        Returns: {ticker: weight} e.g. {"AAPL": 0.10, "MSFT": 0.08, ...}
        """
        try:
            from src.database.models import UserPortfolio

            portfolio = (
                self.db.query(UserPortfolio).filter(UserPortfolio.id == portfolio_id).first()
            )
            if not portfolio:
                return {}

            # Try to load from strategy_id
            strategy_id = getattr(portfolio, "strategy_id", None)
            if strategy_id:
                from src.database.models import Strategy

                strategy = self.db.query(Strategy).filter(Strategy.id == strategy_id).first()
                if strategy:
                    allocations = getattr(strategy, "target_allocations", None)
                    if isinstance(allocations, dict):
                        return allocations

            # Fallback: equal weight from current tracked positions
            positions = (
                self.db.query(SyncedPosition)
                .filter(
                    SyncedPosition.portfolio_id == portfolio_id,
                    SyncedPosition.is_tracked.is_(True),
                )
                .all()
            )
            if positions:
                w = round(1.0 / len(positions), 6)
                return {p.symbol: w for p in positions}

            return {}

        except Exception as e:
            logger.error(f"Failed to load target allocations: {e}")
            return {}

    def get_rebalance_history(
        self,
        user_id: int,
        portfolio_id: int | None = None,
        limit: int = 50,
    ) -> list[dict[str, Any]]:
        """Get rebalance action history."""
        q = self.db.query(RebalanceAction).filter(RebalanceAction.user_id == user_id)
        if portfolio_id:
            q = q.filter(RebalanceAction.portfolio_id == portfolio_id)

        actions = q.order_by(RebalanceAction.created_at.desc()).limit(limit).all()

        return [
            {
                "id": a.id,
                "portfolio_id": a.portfolio_id,
                "trigger_type": a.trigger_type,
                "mode_used": a.mode_used.value if hasattr(a.mode_used, "value") else a.mode_used,
                "action_type": a.action_type,
                "old_ticker": a.old_ticker,
                "new_ticker": a.new_ticker,
                "old_weight": a.old_weight,
                "new_weight": a.new_weight,
                "drift_amount": a.drift_amount,
                "shares_traded": float(a.shares_traded) if a.shares_traded else None,
                "trade_value": float(a.trade_value) if a.trade_value else None,
                "order_id": a.order_id,
                "status": a.status,
                "reason": a.reason,
                "created_at": a.created_at.isoformat() if a.created_at else None,
                "completed_at": a.completed_at.isoformat() if a.completed_at else None,
            }
            for a in actions
        ]

    # ── C1: Suitability Check ────────────────────────────────────────────────

    def _check_suitability(self, symbol: str) -> tuple[bool, float, str]:
        """
        Check if a position is still suitable using multi-agent analysis.

        Calls FundamentalAnalyst, SentimentScout, and TechnicalAnalyst to
        produce a weighted suitability score.

        Returns:
            (is_suitable, score_0_to_1, reason)
        """
        try:
            from src.agents.fundamental_analyst import FundamentalAnalyst
            from src.agents.sentiment_scout import SentimentScout
            from src.agents.technical_analyst import TechnicalAnalyst

            scores: list[tuple[str, float, float]] = []  # (name, normalised, weight)
            reasons: list[str] = []

            # Fundamental analysis (weight: 40%)
            try:
                fa = FundamentalAnalyst()
                fa_result = fa.analyze(symbol)
                if fa_result and fa_result.verdict != "ERROR":
                    verdict_map = {
                        "STRONG BUY": 0.95,
                        "BUY": 0.80,
                        "HOLD": 0.55,
                        "SELL": 0.25,
                        "STRONG SELL": 0.10,
                    }
                    norm = verdict_map.get(fa_result.verdict, 0.5)
                    scores.append(("fundamental", norm, 0.4))
                    if norm < 0.3:
                        reasons.append(f"Weak fundamentals (verdict: {fa_result.verdict})")
            except Exception as e:
                logger.warning(f"Fundamental analysis unavailable for {symbol}: {e}")

            # Sentiment analysis (weight: 30%)
            try:
                ss = SentimentScout()
                ss_result = ss.analyze(symbol)
                if ss_result:
                    norm = (ss_result.sentiment_score + 1) / 2  # -1..1 → 0..1
                    scores.append(("sentiment", norm, 0.3))
                    if ss_result.panic_detected:
                        reasons.append(f"Panic detected: {ss_result.panic_severity} severity")
                    elif norm < 0.25:
                        reasons.append(f"Negative sentiment ({ss_result.sentiment_label})")
            except Exception as e:
                logger.warning(f"Sentiment analysis unavailable for {symbol}: {e}")

            # Technical analysis (weight: 30%)
            try:
                ta = TechnicalAnalyst()
                ta_result = ta.analyze(symbol)
                if ta_result:
                    norm = (ta_result.composite_signal + 1) / 2  # -1..1 → 0..1
                    scores.append(("technical", norm, 0.3))
                    if ta_result.signal_label in ("strong_sell", "sell"):
                        reasons.append(f"Bearish technical signal ({ta_result.signal_label})")
            except Exception as e:
                logger.warning(f"Technical analysis unavailable for {symbol}: {e}")

            if not scores:
                return True, 0.5, "Analysis unavailable — assuming suitable"

            total_weight = sum(w for _, _, w in scores)
            weighted_score = sum(s * w for _, s, w in scores) / total_weight

            # Below 0.30 → unsuitable
            is_suitable = weighted_score >= 0.30
            reason = "; ".join(reasons) if reasons else "Position meets suitability criteria"

            logger.info(
                f"Suitability for {symbol}: score={weighted_score:.2f}, suitable={is_suitable}"
            )
            return is_suitable, weighted_score, reason

        except Exception as e:
            logger.error(f"Suitability check failed for {symbol}: {e}")
            return True, 0.5, "Suitability check error — assuming suitable"

    # ── Strategy Signal Check ────────────────────────────────────────────────

    def _check_strategy_signals(
        self,
        portfolio_id: int,
        user_id: int,
        existing_drift_items: list[DriftItem],
    ) -> list[DriftItem]:
        """
        Check strategy-linked positions for entry/exit criteria violations.

        Uses StrategySignalEvaluator to evaluate each position against its
        strategy's screening_criteria.  Positions that trigger an EXIT signal
        are returned as additional DriftItem entries so the plan builder can
        generate ``signal_exit`` actions.

        Positions already present in *existing_drift_items* are skipped to
        avoid duplicate actions.

        Returns:
            List of DriftItem for positions that should be exited due to
            strategy criteria violations.
        """
        try:
            from src.services.position_service import PositionService
            from src.services.strategy_signal_service import (
                StrategySignalEvaluator,
            )

            svc = PositionService(self.db)
            positions = svc.list_positions(portfolio_id)

            # Only evaluate positions linked to a strategy
            strategy_positions = [p for p in positions if p.strategy_id]
            if not strategy_positions:
                return []

            evaluator = StrategySignalEvaluator(self.db)
            exit_signals = evaluator.get_exit_signals(portfolio_id, positions=strategy_positions)

            if not exit_signals:
                return []

            # Symbols already in the drift list — skip duplicates
            existing_symbols = {d.symbol for d in existing_drift_items}

            signal_items: list[DriftItem] = []
            for sig in exit_signals:
                if sig.ticker in existing_symbols:
                    # Already has a drift-based action — log and skip
                    logger.info(f"Signal exit for {sig.ticker} skipped — already in drift plan")
                    continue

                # Find the matching Investment position for market value
                inv = next(
                    (p for p in strategy_positions if p.ticker == sig.ticker),
                    None,
                )
                if not inv:
                    continue

                mv = float(inv.current_value or 0)
                qty = float(inv.quantity or 0)

                # Create a drift item that represents a full exit
                item = DriftItem(
                    symbol=sig.ticker,
                    current_weight=1.0,  # placeholder — will be sold entirely
                    target_weight=0.0,
                    drift=1.0,  # max drift to ensure action is generated
                    market_value=mv,
                    shares=qty,
                )
                # Tag this item so _build_action can identify it
                item._signal_exit = True  # type: ignore[attr-defined]
                item._signal_reason = sig.reason  # type: ignore[attr-defined]
                signal_items.append(item)

                logger.info(
                    f"Strategy signal EXIT for {sig.ticker} in portfolio "
                    f"{portfolio_id}: {sig.reason}"
                )

            return signal_items

        except Exception as e:
            logger.warning(f"Strategy signal check failed for portfolio {portfolio_id}: {e}")
            return []

    # ── C2 + C3: Substitution Engine ─────────────────────────────────────────

    def _find_substitute(
        self,
        symbol: str,
        portfolio_id: int,
        excluded_sectors: list[str] | None = None,
        top_n: int = 3,
    ) -> list[dict[str, Any]]:
        """
        Find substitute assets for an unsuitable position.

        Uses AssetFinder to screen candidates, then FundamentalAnalyst
        and SentimentScout to rank them by fit score.

        C3: Candidates in excluded_sectors are filtered out.

        Returns:
            List of dicts [{ticker, score, reason}] ranked by fit score.
        """
        try:
            from src.agents.asset_finder import AssetFinder
            from src.agents.fundamental_analyst import FundamentalAnalyst
            from src.agents.sentiment_scout import SentimentScout

            strategy_type = self._get_strategy_type(portfolio_id)

            # Screen candidates
            finder = AssetFinder()
            candidates = finder.find_assets(strategy_type, max_results=15, fast_mode=True)

            # Remove original symbol and currently held positions
            current_pos = (
                self.db.query(SyncedPosition.symbol)
                .filter(
                    SyncedPosition.portfolio_id == portfolio_id,
                    SyncedPosition.is_tracked.is_(True),
                )
                .all()
            )
            held = {p.symbol for p in current_pos}
            candidates = [t for t in candidates if t != symbol and t not in held]

            # C3: Sector exclusion
            if excluded_sectors:
                candidates = self._filter_by_sector(candidates, excluded_sectors)

            if not candidates:
                logger.warning(f"No substitute candidates found for {symbol}")
                return []

            # Score top candidates with fundamental + sentiment
            fa = FundamentalAnalyst()
            ss = SentimentScout()
            scored: list[tuple[str, float, str]] = []

            for ticker in candidates[:10]:  # Limit API calls
                try:
                    score = 0.5
                    parts: list[str] = []

                    try:
                        fa_result = fa.analyze(ticker)
                        if fa_result and fa_result.verdict != "ERROR":
                            verdict_map = {
                                "STRONG BUY": 1.0,
                                "BUY": 0.8,
                                "HOLD": 0.5,
                                "SELL": 0.2,
                                "STRONG SELL": 0.0,
                            }
                            f_score = verdict_map.get(fa_result.verdict, 0.5)
                            score = score * 0.5 + f_score * 0.5
                            parts.append(f"fundamental={fa_result.verdict}")
                    except Exception as e:
                        logger.debug(
                            "Fundamental analysis unavailable for substitute %s: %s", ticker, e
                        )

                    try:
                        ss_result = ss.analyze(ticker)
                        if ss_result:
                            s_norm = (ss_result.sentiment_score + 1) / 2
                            score = score * 0.6 + s_norm * 0.4
                            parts.append(f"sentiment={ss_result.sentiment_label}")
                    except Exception as e:
                        logger.debug(
                            "Sentiment analysis unavailable for substitute %s: %s", ticker, e
                        )

                    reason = ", ".join(parts) if parts else "Strategy screen candidate"
                    scored.append((ticker, score, reason))

                except Exception as e:
                    logger.warning(f"Failed to score substitute {ticker}: {e}")

            scored.sort(key=lambda x: x[1], reverse=True)
            return [{"ticker": t, "score": round(s, 3), "reason": r} for t, s, r in scored[:top_n]]

        except Exception as e:
            logger.error(f"Substitute search failed for {symbol}: {e}")
            return []

    def _filter_by_sector(self, tickers: list[str], excluded_sectors: list[str]) -> list[str]:
        """Filter out tickers in excluded sectors using FMP profile data."""
        if not excluded_sectors:
            return tickers

        try:
            from src.services.data_provider_router import DataProviderRouter

            router = DataProviderRouter()
            excluded_lower = {s.lower() for s in excluded_sectors}
            result = []

            for ticker in tickers:
                try:
                    profile = router.get_company_profile(ticker)
                    sector = (profile.get("sector", "") or "").lower()
                    if sector not in excluded_lower:
                        result.append(ticker)
                except Exception as e:
                    logger.warning(
                        "Sector lookup failed for %s, including by default: %s", ticker, e
                    )
                    result.append(ticker)  # Fail-open: include if sector unknown

            return result
        except Exception as e:
            logger.warning("Sector exclusion filtering failed, returning unfiltered tickers: %s", e)
            return tickers

    def _get_strategy_type(self, portfolio_id: int) -> str:
        """Get the strategy type/category name for a portfolio."""
        try:
            from src.database.models import UserPortfolio

            portfolio = (
                self.db.query(UserPortfolio).filter(UserPortfolio.id == portfolio_id).first()
            )
            if portfolio and getattr(portfolio, "strategy_id", None):
                from src.database.strategy_models import InvestmentStrategy

                strategy = (
                    self.db.query(InvestmentStrategy)
                    .filter(InvestmentStrategy.id == portfolio.strategy_id)
                    .first()
                )
                if strategy and hasattr(strategy, "category"):
                    return (
                        strategy.category.value
                        if hasattr(strategy.category, "value")
                        else str(strategy.category)
                    )
            return "balanced"
        except Exception as e:
            logger.warning("Failed to get strategy type for portfolio %s: %s", portfolio_id, e)
            return "balanced"

    # ── C5: Event-Driven Triggers ────────────────────────────────────────────

    async def check_event_triggers(
        self,
        portfolio_id: int,
        user_id: int,
        event_type: str,
        event_data: dict[str, Any],
    ) -> RebalancePlan | None:
        """
        Check if an external event should trigger rebalancing.

        Event types:
            - news_signals: Strong buy/sell from SentimentScout
            - earnings:     Earnings surprise (beat/miss)
            - sentiment:    Sentiment divergence from consensus

        Only triggers if the portfolio has event_triggers enabled for
        the given event_type in RebalancePreferences.
        """
        prefs = (
            self.db.query(RebalancePreferences)
            .filter(
                RebalancePreferences.portfolio_id == portfolio_id,
                RebalancePreferences.user_id == user_id,
            )
            .first()
        )
        if not prefs or not prefs.is_active:
            return None

        event_config = prefs.event_triggers or {}
        if not event_config.get(event_type, False):
            logger.info(f"Event trigger '{event_type}' disabled for portfolio {portfolio_id}")
            return None

        # Check if the event affects any position in this portfolio
        affected_symbols = set(event_data.get("symbols", []))
        if not affected_symbols:
            return None

        positions = (
            self.db.query(SyncedPosition)
            .filter(
                SyncedPosition.portfolio_id == portfolio_id,
                SyncedPosition.is_tracked.is_(True),
            )
            .all()
        )
        held_symbols = {p.symbol for p in positions}
        overlap = affected_symbols & held_symbols

        if not overlap:
            return None

        logger.info(
            f"Event trigger '{event_type}' matched {len(overlap)} positions "
            f"in portfolio {portfolio_id}: {overlap}"
        )

        trigger_detail = {
            "event_type": event_type,
            "affected_symbols": list(overlap),
            **event_data,
        }

        plan = self.evaluate(
            portfolio_id=portfolio_id,
            user_id=user_id,
            trigger_type=f"event_{event_type}",
            trigger_detail=trigger_detail,
        )

        return plan if plan.needs_rebalance else None

    # ── C7: Close-to-Cash Allocation Adjustment ──────────────────────────────

    def _adjust_allocations_for_cash(self, portfolio_id: int, ticker: str | None) -> None:
        """
        Remove a ticker from target allocations and allocate its weight to cash.

        Called after a close_to_cash order is successfully placed.
        """
        if not ticker:
            return
        try:
            from src.database.models import UserPortfolio

            portfolio = (
                self.db.query(UserPortfolio).filter(UserPortfolio.id == portfolio_id).first()
            )
            if not portfolio or not getattr(portfolio, "strategy_id", None):
                return

            from src.database.strategy_models import InvestmentStrategy

            strategy = (
                self.db.query(InvestmentStrategy)
                .filter(InvestmentStrategy.id == portfolio.strategy_id)
                .first()
            )
            if not strategy:
                return

            target_alloc = getattr(strategy, "target_allocations", None)
            if isinstance(target_alloc, dict) and ticker in target_alloc:
                freed_weight = target_alloc.pop(ticker, 0)
                target_alloc["CASH"] = target_alloc.get("CASH", 0) + freed_weight
                strategy.target_allocations = target_alloc
                logger.info(
                    f"Adjusted allocations for portfolio {portfolio_id}: "
                    f"removed {ticker}, {freed_weight:.2%} → CASH"
                )
        except Exception as e:
            logger.warning(f"Failed to adjust allocations for close_to_cash: {e}")

    # ── C9: Rebalance Notifications ──────────────────────────────────────────

    def _send_rebalance_notifications(
        self,
        user_id: int,
        portfolio_id: int,
        executed: int,
        saved: int,
        errors: int,
        total_trade_value: float,
    ) -> None:
        """Send in-app + WebSocket notifications for rebalance events."""
        if not user_id or (executed == 0 and saved == 0):
            return

        try:
            import asyncio

            from src.services.notifications_service import get_notifications_service

            svc = get_notifications_service()

            if executed > 0:
                title = "Rebalance Executed"
                body = (
                    f"Auto-rebalance completed for portfolio #{portfolio_id}: "
                    f"{executed} trade(s) executed, ${total_trade_value:,.2f} total value."
                )
                if errors > 0:
                    body += f" {errors} action(s) failed."
                ntype = "success" if errors == 0 else "warning"
            elif saved > 0:
                title = "Rebalance Plan Ready"
                body = (
                    f"Portfolio #{portfolio_id} needs rebalancing: "
                    f"{saved} action(s) planned for your review."
                )
                ntype = "info"
            else:
                return

            coro = svc.create_notification(
                user_id=str(user_id),
                title=title,
                body=body,
                notification_type=ntype,
                action_url=f"/portfolios/{portfolio_id}/rebalance",
            )

            try:
                _loop = asyncio.get_running_loop()
                asyncio.ensure_future(coro)
            except RuntimeError:
                new_loop = asyncio.new_event_loop()
                try:
                    new_loop.run_until_complete(coro)
                finally:
                    new_loop.close()

        except Exception as e:
            logger.warning(f"Failed to send rebalance notification: {e}")
