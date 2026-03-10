"""
Adaptive Strategy Service (Phase K.7a)

Orchestrates the robo-advisor pipeline:

1. **Detect regime** — uses ``RuleBasedRegimeDetector`` on benchmark price
   data to classify the current market as bull, bear, crisis, etc.

2. **Adjust allocation** — takes the regime's default allocation (e.g.
   70 % equities in a bull market) and scales it by the user's
   ``risk_scale`` factor and optional per-asset-class constraints.

3. **Generate rebalance plan** — compares the user's current portfolio
   weights against the adjusted target weights and produces a list of
   buy/sell actions with dollar amounts.

4. **Record snapshot** — persists the regime detection + allocation
   decision into ``regime_snapshots`` for audit trail.

Data flow::

    Benchmark OHLCV → RegimeDetector.detect_regime()
                          ↓
                     RegimeState
                          ↓
        ┌─────────────────┴────────────────────┐
        │  adjust_allocation(regime, profile)   │
        └─────────────────┬────────────────────┘
                          ↓
                  target_weights dict
                          ↓
        ┌─────────────────┴────────────────────┐
        │  generate_rebalance_plan(portfolio,   │
        │       current_weights, targets)       │
        └─────────────────┬────────────────────┘
                          ↓
                  RebalancePlan (actions[])
"""

from __future__ import annotations

import math
from datetime import UTC, datetime
from typing import Any

from sqlalchemy.orm import Session

from src.database.models import User, UserPortfolio
from src.database.robo_advisor_models import RegimeSnapshot, RoboAdvisorProfile
from src.models.regime_detection import MarketRegime, RegimeState, RuleBasedRegimeDetector
from src.utils.logger import get_logger

logger = get_logger(__name__)


# ── Defaults ────────────────────────────────────────────────────────────────

_DEFAULT_RISK_SCALE = 1.0
_RISK_SCALE_MIN = 0.2
_RISK_SCALE_MAX = 2.0

# Minimum weight for any asset class (prevents zero-weight allocations)
_MIN_WEIGHT = 0.02

# Default allocation when no regime can be detected (balanced)
_FALLBACK_ALLOCATION: dict[str, float] = {
    "equities": 0.50,
    "bonds": 0.30,
    "cash": 0.15,
    "alternatives": 0.05,
}

_VALID_FREQUENCIES = {"daily", "weekly", "monthly", "quarterly"}


# ── Helpers ─────────────────────────────────────────────────────────────────


def _safe_float(val: Any, default: float = 0.0) -> float:
    """Convert value to finite float."""
    if val is None:
        return default
    try:
        f = float(val)
    except (TypeError, ValueError):
        return default
    if math.isnan(f) or math.isinf(f):
        return default
    return f


def _clamp(val: float, lo: float, hi: float) -> float:
    """Clamp *val* between *lo* and *hi*."""
    return max(lo, min(hi, val))


def _normalise_weights(weights: dict[str, float]) -> dict[str, float]:
    """Ensure weights sum to 1.0.  Returns a new dict."""
    total = sum(weights.values())
    if total <= 0:
        n = len(weights)
        return {k: 1.0 / n for k in weights}
    return {k: round(v / total, 4) for k, v in weights.items()}


def _apply_constraints(
    adj: dict[str, float],
    constraints: dict,
) -> dict[str, float]:
    """Lock constrained weights at their bounds, redistribute the rest.

    Uses a water-filling approach: identify violated constraints,
    clamp them, then redistribute the remaining budget (``1.0 − locked_sum``)
    proportionally to unconstrained weights.  The ``locked`` set
    persists across iterations so a locked weight is never rescaled.
    """
    adj = _normalise_weights(adj)
    locked: dict[str, float] = {}

    for _ in range(10):
        need_lock: dict[str, float] = {}
        for ac, bounds in constraints.items():
            if ac in adj and isinstance(bounds, dict) and ac not in locked:
                lo = bounds.get("min", 0.0)
                hi = bounds.get("max", 1.0)
                if adj[ac] < lo - 1e-9:
                    need_lock[ac] = lo
                elif adj[ac] > hi + 1e-9:
                    need_lock[ac] = hi

        if not need_lock:
            break

        locked.update(need_lock)
        for k, v in need_lock.items():
            adj[k] = v

        locked_sum = sum(adj[k] for k in locked)
        free_keys = [k for k in adj if k not in locked]
        free_sum = sum(adj[k] for k in free_keys)
        remaining = 1.0 - locked_sum

        if free_sum > 0 and remaining > 0:
            ratio = remaining / free_sum
            for k in free_keys:
                adj[k] = max(_MIN_WEIGHT, adj[k] * ratio)
        elif free_keys and remaining > 0:
            per_key = remaining / len(free_keys)
            for k in free_keys:
                adj[k] = per_key

    # Final pass: normalise ONLY free weights so total is exactly 1.0
    if locked:
        locked_sum = sum(adj[k] for k in locked)
        free_keys = [k for k in adj if k not in locked]
        free_sum = sum(adj[k] for k in free_keys)
        target_free = 1.0 - locked_sum
        if free_sum > 0 and target_free > 0:
            ratio = target_free / free_sum
            for k in free_keys:
                adj[k] *= ratio
        return adj

    return _normalise_weights(adj)


# ── Service ─────────────────────────────────────────────────────────────────


class AdaptiveStrategyService:
    """
    Orchestrates the adaptive robo-advisor pipeline.

    Typical usage from an API route::

        svc = AdaptiveStrategyService(db)
        result = await svc.analyse(user_id=42, portfolio_id=7)
        # result = {
        #   "regime": {...},
        #   "allocation": {...},
        #   "rebalance_plan": {...},
        #   "snapshot_id": 123,
        # }
    """

    def __init__(self, db: Session):
        self.db = db
        self._detector = RuleBasedRegimeDetector()

    # ── Public API ──────────────────────────────────────────────────────

    async def analyse(
        self,
        user_id: int,
        portfolio_id: int | None = None,
        *,
        force_refresh: bool = False,
    ) -> dict[str, Any]:
        """
        Run the full robo-advisor pipeline for a user.

        1. Load or create ``RoboAdvisorProfile``.
        2. Fetch benchmark OHLCV data.
        3. Detect current regime.
        4. Adjust allocation for user preferences.
        5. If *portfolio_id* given, compute rebalance plan.
        6. Persist a ``RegimeSnapshot`` and return results.

        Returns:
            dict with keys ``regime``, ``allocation``, ``rebalance_plan``,
            ``snapshot_id``.
        """
        # 1. Load profile + user
        user = self.db.query(User).filter(User.id == user_id).first()
        if not user:
            raise ValueError(f"User {user_id} not found")

        profile = self._get_or_create_profile(user_id)

        # 2. Fetch benchmark data
        benchmark = profile.benchmark_symbol or "SPY"
        price_data = await self._fetch_benchmark_data(benchmark)

        # 3. Detect regime
        try:
            regime_state = self._detector.detect_regime(price_data)
        except Exception as exc:
            logger.warning(
                "Regime detection failed for benchmark=%s: %s",
                benchmark,
                exc,
            )
            regime_state = self._fallback_regime_state()

        # 4. Adjust allocation
        raw_alloc = dict(regime_state.recommended_allocation)
        adjusted_alloc = self._adjust_allocation(
            raw_alloc,
            risk_scale=profile.risk_scale or _DEFAULT_RISK_SCALE,
            constraints=profile.asset_constraints,
        )

        # 5. Rebalance plan
        rebalance_plan: dict[str, Any] | None = None
        if portfolio_id:
            rebalance_plan = self._compute_rebalance_plan(
                portfolio_id=portfolio_id,
                target_weights=adjusted_alloc,
                drift_threshold=profile.drift_threshold or 0.05,
            )

        # 6. Persist snapshot
        snapshot = self._record_snapshot(
            user_id=user_id,
            portfolio_id=portfolio_id,
            regime_state=regime_state,
            raw_allocation=raw_alloc,
            adjusted_allocation=adjusted_alloc,
            benchmark=benchmark,
        )
        self.db.commit()

        return {
            "regime": self._serialise_regime(regime_state),
            "allocation": {
                "raw": raw_alloc,
                "adjusted": adjusted_alloc,
            },
            "rebalance_plan": rebalance_plan,
            "snapshot_id": snapshot.id,
            "profile": self._serialise_profile(profile),
        }

    async def get_status(self, user_id: int) -> dict[str, Any]:
        """
        Return the most recent regime snapshot + profile for the user.
        Useful for the dashboard "current status" card.
        """
        profile = self._get_or_create_profile(user_id)
        latest = (
            self.db.query(RegimeSnapshot)
            .filter(RegimeSnapshot.user_id == user_id)
            .order_by(RegimeSnapshot.detected_at.desc())
            .first()
        )
        return {
            "profile": self._serialise_profile(profile),
            "latest_snapshot": self._serialise_snapshot(latest) if latest else None,
        }

    async def get_history(
        self,
        user_id: int,
        *,
        limit: int = 30,
        offset: int = 0,
    ) -> dict[str, Any]:
        """Return paginated regime snapshot history."""
        query = (
            self.db.query(RegimeSnapshot)
            .filter(RegimeSnapshot.user_id == user_id)
            .order_by(RegimeSnapshot.detected_at.desc())
        )
        total = query.count()
        snapshots = query.offset(offset).limit(limit).all()
        return {
            "total": total,
            "limit": limit,
            "offset": offset,
            "snapshots": [self._serialise_snapshot(s) for s in snapshots],
        }

    def update_preferences(
        self,
        user_id: int,
        *,
        risk_scale: float | None = None,
        rebalance_frequency: str | None = None,
        drift_threshold: float | None = None,
        auto_rebalance: bool | None = None,
        asset_constraints: dict | None = None,
        excluded_symbols: list[str] | None = None,
        benchmark_symbol: str | None = None,
    ) -> dict[str, Any]:
        """Update robo-advisor preferences for a user."""
        profile = self._get_or_create_profile(user_id)

        if risk_scale is not None:
            profile.risk_scale = _clamp(risk_scale, _RISK_SCALE_MIN, _RISK_SCALE_MAX)

        if rebalance_frequency is not None:
            freq = rebalance_frequency.lower().strip()
            if freq not in _VALID_FREQUENCIES:
                raise ValueError(
                    f"Invalid frequency '{freq}'. "
                    f"Must be one of: {', '.join(sorted(_VALID_FREQUENCIES))}"
                )
            profile.rebalance_frequency = freq

        if drift_threshold is not None:
            profile.drift_threshold = _clamp(drift_threshold, 0.01, 0.50)

        if auto_rebalance is not None:
            profile.auto_rebalance = auto_rebalance

        if asset_constraints is not None:
            self._validate_constraints(asset_constraints)
            profile.asset_constraints = asset_constraints

        if excluded_symbols is not None:
            profile.excluded_symbols = [s.upper().strip() for s in excluded_symbols if s.strip()]

        if benchmark_symbol is not None:
            profile.benchmark_symbol = benchmark_symbol.upper().strip()

        self.db.commit()
        self.db.refresh(profile)
        return self._serialise_profile(profile)

    # ── Private: Profile ────────────────────────────────────────────────

    def _get_or_create_profile(self, user_id: int) -> RoboAdvisorProfile:
        """Fetch or lazily create a default profile for the user."""
        profile = (
            self.db.query(RoboAdvisorProfile).filter(RoboAdvisorProfile.user_id == user_id).first()
        )
        if profile is None:
            profile = RoboAdvisorProfile(user_id=user_id)
            self.db.add(profile)
            self.db.flush()  # Assign ID without committing
        return profile

    # ── Private: Data Fetching ──────────────────────────────────────────

    async def _fetch_benchmark_data(self, symbol: str):
        """
        Fetch OHLCV data for the benchmark symbol using the data
        provider chain (FMP → Polygon → Tiingo → yfinance).
        """
        import pandas as pd

        try:
            from src.services.data_provider_router import DataProviderRouter

            router = DataProviderRouter()
            data = await router.get_price_history(symbol, period="1y")
            if data is not None and not data.empty:
                return data
        except Exception as exc:
            logger.warning(
                "DataProviderRouter failed for %s: %s — falling back to yfinance",
                symbol,
                exc,
            )

        # Last-resort fallback
        try:
            import yfinance as yf

            ticker = yf.Ticker(symbol)
            hist = ticker.history(period="1y")
            if hist is not None and not hist.empty:
                return hist
        except Exception as exc:
            logger.error("yfinance fallback also failed for %s: %s", symbol, exc)

        # Return empty DataFrame — will trigger fallback regime
        return pd.DataFrame()

    # ── Private: Allocation Adjustment ──────────────────────────────────

    @staticmethod
    def _adjust_allocation(
        raw: dict[str, float],
        *,
        risk_scale: float = 1.0,
        constraints: dict | None = None,
    ) -> dict[str, float]:
        """
        Scale the regime's default allocation by the user's risk factor
        and enforce any per-asset-class min/max constraints.

        Algorithm:
        1. Scale equities weight by *risk_scale*, redistribute the
           delta proportionally to bonds and cash.
        2. Lock constrained weights at their bounds, redistribute
           remaining budget among free weights (water-filling).
        """
        adj = dict(raw)
        scale = _clamp(risk_scale, _RISK_SCALE_MIN, _RISK_SCALE_MAX)

        # Step 1: Scale equities — excess goes to bonds/cash
        orig_eq = adj.get("equities", 0.50)
        new_eq = _clamp(orig_eq * scale, _MIN_WEIGHT, 0.95)
        delta = new_eq - orig_eq
        adj["equities"] = new_eq

        # Distribute excess/deficit proportionally to non-equity classes
        non_eq_keys = [k for k in adj if k != "equities"]
        non_eq_total = sum(adj[k] for k in non_eq_keys)
        if non_eq_total > 0 and non_eq_keys:
            for k in non_eq_keys:
                share = adj[k] / non_eq_total
                adj[k] = max(_MIN_WEIGHT, adj[k] - delta * share)

        # Step 2: Constraint-aware normalisation (water-filling).
        if constraints:
            return _apply_constraints(adj, constraints)

        return _normalise_weights(adj)

    @staticmethod
    def _validate_constraints(constraints: dict) -> None:
        """Raise ValueError if constraints are malformed."""
        if not isinstance(constraints, dict):
            raise ValueError("asset_constraints must be a JSON object")
        for k, v in constraints.items():
            if not isinstance(v, dict):
                raise ValueError(f"Constraint for '{k}' must be {{min, max}}")
            lo = v.get("min", 0.0)
            hi = v.get("max", 1.0)
            if not (0 <= lo <= hi <= 1):
                raise ValueError(f"Invalid bounds for '{k}': min={lo}, max={hi}")

    # ── Private: Rebalance Plan ─────────────────────────────────────────

    def _compute_rebalance_plan(
        self,
        portfolio_id: int,
        target_weights: dict[str, float],
        drift_threshold: float,
    ) -> dict[str, Any]:
        """
        Compare current portfolio weights vs target and produce
        buy/sell actions.

        Returns a plan dict with ``needs_rebalance``, ``actions``,
        ``max_drift``, and ``total_trade_value``.
        """
        portfolio = self.db.query(UserPortfolio).filter(UserPortfolio.id == portfolio_id).first()
        if not portfolio:
            return {
                "needs_rebalance": False,
                "actions": [],
                "max_drift": 0.0,
                "total_trade_value": 0.0,
                "error": f"Portfolio {portfolio_id} not found",
            }

        # Compute current asset-class weights from holdings
        current_weights = self._portfolio_asset_weights(portfolio)
        total_value = self._portfolio_total_value(portfolio)

        actions: list[dict[str, Any]] = []
        max_drift = 0.0

        for asset_class, target_w in target_weights.items():
            current_w = current_weights.get(asset_class, 0.0)
            drift = target_w - current_w
            abs_drift = abs(drift)
            max_drift = max(max_drift, abs_drift)

            if abs_drift >= drift_threshold:
                trade_value = drift * total_value
                actions.append(
                    {
                        "asset_class": asset_class,
                        "current_weight": round(current_w, 4),
                        "target_weight": round(target_w, 4),
                        "drift": round(drift, 4),
                        "action": "buy" if drift > 0 else "sell",
                        "trade_value": round(abs(trade_value), 2),
                    }
                )

        return {
            "needs_rebalance": len(actions) > 0,
            "actions": actions,
            "max_drift": round(max_drift, 4),
            "total_trade_value": round(sum(a["trade_value"] for a in actions), 2),
        }

    @staticmethod
    def _portfolio_asset_weights(portfolio: UserPortfolio) -> dict[str, float]:
        """
        Derive asset-class weights from portfolio holdings.

        This is a simplified mapping — in production, each holding's
        sector/asset-class would come from FMP profile data.  For now,
        we treat all holdings as "equities" and any cash balance as
        "cash".
        """
        total = 0.0
        equity_value = 0.0

        stocks = getattr(portfolio, "stocks", []) or []
        for stock in stocks:
            qty = _safe_float(getattr(stock, "quantity", 0))
            price = _safe_float(getattr(stock, "current_price", 0))
            val = qty * price
            equity_value += val
            total += val

        cash = _safe_float(getattr(portfolio, "cash_balance", 0))
        total += cash

        if total <= 0:
            return {"equities": 0.0, "bonds": 0.0, "cash": 1.0, "alternatives": 0.0}

        return {
            "equities": round(equity_value / total, 4),
            "bonds": 0.0,  # No bond holdings tracked yet
            "cash": round(cash / total, 4),
            "alternatives": 0.0,
        }

    @staticmethod
    def _portfolio_total_value(portfolio: UserPortfolio) -> float:
        """Total portfolio value (holdings + cash)."""
        total = _safe_float(getattr(portfolio, "cash_balance", 0))
        stocks = getattr(portfolio, "stocks", []) or []
        for stock in stocks:
            qty = _safe_float(getattr(stock, "quantity", 0))
            price = _safe_float(getattr(stock, "current_price", 0))
            total += qty * price
        return total

    # ── Private: Persistence ────────────────────────────────────────────

    def _record_snapshot(
        self,
        user_id: int,
        portfolio_id: int | None,
        regime_state: RegimeState,
        raw_allocation: dict,
        adjusted_allocation: dict,
        benchmark: str,
    ) -> RegimeSnapshot:
        """Persist a regime detection record."""
        snap = RegimeSnapshot(
            user_id=user_id,
            portfolio_id=portfolio_id,
            regime=regime_state.regime.value
            if hasattr(regime_state.regime, "value")
            else str(regime_state.regime),
            probability=_safe_float(regime_state.probability),
            risk_adjustment=_safe_float(regime_state.risk_adjustment, 1.0),
            avg_return=_safe_float(regime_state.avg_return),
            volatility=_safe_float(regime_state.volatility),
            sharpe_ratio=_safe_float(regime_state.sharpe_ratio),
            max_drawdown=_safe_float(regime_state.max_drawdown),
            likely_next_regime=(
                regime_state.likely_next_regime.value
                if hasattr(regime_state.likely_next_regime, "value")
                else str(regime_state.likely_next_regime)
            )
            if regime_state.likely_next_regime
            else None,
            transition_probability=_safe_float(regime_state.transition_probability),
            raw_allocation=raw_allocation,
            adjusted_allocation=adjusted_allocation,
            benchmark_symbol=benchmark,
        )
        self.db.add(snap)
        self.db.flush()
        return snap

    # ── Private: Fallback ───────────────────────────────────────────────

    @staticmethod
    def _fallback_regime_state() -> RegimeState:
        """Return a neutral regime state when detection fails."""
        return RegimeState(
            regime=MarketRegime.LOW_VOLATILITY,
            probability=0.5,
            start_date=datetime.now(UTC),
            duration_days=0,
            avg_return=0.0,
            volatility=0.0,
            sharpe_ratio=0.0,
            max_drawdown=0.0,
            likely_next_regime=MarketRegime.BULL,
            transition_probability=0.20,
            recommended_allocation=dict(_FALLBACK_ALLOCATION),
            risk_adjustment=1.0,
        )

    # ── Private: Serialisation ──────────────────────────────────────────

    @staticmethod
    def _serialise_regime(state: RegimeState) -> dict[str, Any]:
        """Convert RegimeState to JSON-safe dict."""
        return {
            "regime": state.regime.value if hasattr(state.regime, "value") else str(state.regime),
            "probability": round(_safe_float(state.probability), 3),
            "duration_days": state.duration_days,
            "avg_return": round(_safe_float(state.avg_return), 4),
            "volatility": round(_safe_float(state.volatility), 4),
            "sharpe_ratio": round(_safe_float(state.sharpe_ratio), 3),
            "max_drawdown": round(_safe_float(state.max_drawdown), 4),
            "likely_next_regime": (
                state.likely_next_regime.value
                if hasattr(state.likely_next_regime, "value")
                else str(state.likely_next_regime)
            )
            if state.likely_next_regime
            else None,
            "transition_probability": round(_safe_float(state.transition_probability), 3),
            "risk_adjustment": round(_safe_float(state.risk_adjustment, 1.0), 2),
        }

    @staticmethod
    def _serialise_profile(profile: RoboAdvisorProfile) -> dict[str, Any]:
        """Convert profile to JSON-safe dict."""
        return {
            "id": profile.id,
            "user_id": profile.user_id,
            "risk_scale": profile.risk_scale,
            "rebalance_frequency": profile.rebalance_frequency,
            "drift_threshold": profile.drift_threshold,
            "auto_rebalance": profile.auto_rebalance,
            "asset_constraints": profile.asset_constraints,
            "excluded_symbols": profile.excluded_symbols,
            "benchmark_symbol": profile.benchmark_symbol,
        }

    @staticmethod
    def _serialise_snapshot(snap: RegimeSnapshot) -> dict[str, Any]:
        """Convert a RegimeSnapshot ORM object to JSON-safe dict."""
        return {
            "id": snap.id,
            "regime": snap.regime,
            "probability": snap.probability,
            "risk_adjustment": snap.risk_adjustment,
            "avg_return": snap.avg_return,
            "volatility": snap.volatility,
            "sharpe_ratio": snap.sharpe_ratio,
            "max_drawdown": snap.max_drawdown,
            "likely_next_regime": snap.likely_next_regime,
            "transition_probability": snap.transition_probability,
            "raw_allocation": snap.raw_allocation,
            "adjusted_allocation": snap.adjusted_allocation,
            "benchmark_symbol": snap.benchmark_symbol,
            "detected_at": (snap.detected_at.isoformat() if snap.detected_at else None),
        }
