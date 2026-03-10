"""
State Representation Builder for RL Portfolio Optimization (Phase K.7c)

Converts raw market data + portfolio context + regime indicators into a
fixed-size numpy observation vector that the RL agent can process.

The observation is composed of **blocks** — each block is optional and can
be toggled via the ``StateConfig`` dataclass.  Block order is deterministic
so that a trained model always sees features in the same positions.

Observation layout (default config, 5 assets, lookback=20)::

    ┌─────────────────────────────────────────────────┐
    │ 1. Per-asset OHLCV features  (n_assets × lookback × 5)
    │ 2. Portfolio weights         (n_assets)
    │ 3. Cash ratio                (1)
    │ 4. Unrealised P/L per asset  (n_assets)
    │ 5. Regime one-hot            (7)
    │ 6. Technical features        (n_tech)
    │ 7. Macro features            (6)  [optional]
    └─────────────────────────────────────────────────┘

All values are clipped to [-10, 10] to prevent extreme outliers from
destabilising training.
"""

from __future__ import annotations

from dataclasses import dataclass, field

import numpy as np

from src.utils.logger import get_logger

logger = get_logger(__name__)

# The 7 regimes from regime_detection.py — order matters for one-hot.
_REGIME_ORDER = [
    "bull",
    "bear",
    "recovery",
    "correction",
    "high_volatility",
    "low_volatility",
    "crisis",
]

_CLIP_LO = -10.0
_CLIP_HI = 10.0


# ── Configuration ────────────────────────────────────────────────────────────


@dataclass
class StateConfig:
    """Controls which feature blocks are included in the observation."""

    lookback: int = 20
    """Number of historical bars to include."""

    include_ohlcv: bool = True
    """Per-asset log-return OHLCV features."""

    include_portfolio: bool = True
    """Current portfolio weights + cash ratio."""

    include_pnl: bool = True
    """Unrealised P/L per asset (as fraction of entry price)."""

    include_regime: bool = True
    """One-hot encoded market regime."""

    include_technicals: bool = True
    """RSI-14, MACD histogram, Bollinger %B, ATR ratio."""

    include_macro: bool = False
    """Macro-economic features (fed rate, inflation, yield spread,
    VIX, credit spread, unemployment).  Requires a ``macro_snapshot``
    dict to be passed to :meth:`StateBuilder.build`."""

    n_assets: int = 5
    """Number of assets in the portfolio universe."""

    technical_features: list[str] = field(
        default_factory=lambda: ["rsi_14", "macd_hist", "bb_pctb", "atr_ratio"],
    )

    macro_features: list[str] = field(
        default_factory=lambda: [
            "risk_free_rate",
            "inflation",
            "yield_spread",
            "vix",
            "credit_spread",
            "unemployment",
        ],
    )


# ── Builder ──────────────────────────────────────────────────────────────────


class StateBuilder:
    """Builds fixed-size observation vectors from heterogeneous market data.

    Usage::

        builder = StateBuilder(StateConfig(n_assets=5, lookback=20))
        obs_size = builder.observation_size

        obs = builder.build(
            ohlcv=ohlcv_array,       # shape (lookback, n_assets, 5)
            weights=weight_vector,    # shape (n_assets,)
            cash_ratio=0.05,
            unrealised_pnl=pnl_vec,  # shape (n_assets,)
            regime="bull",
            technicals=tech_dict,    # {"rsi_14": arr, "macd_hist": arr, ...}
        )
    """

    def __init__(self, config: StateConfig | None = None) -> None:
        self.cfg = config or StateConfig()
        self._obs_size: int | None = None

    # ── public API ───────────────────────────────────────────────────────

    @property
    def observation_size(self) -> int:
        """Return the total length of the flattened observation vector."""
        if self._obs_size is None:
            self._obs_size = self._compute_obs_size()
        return self._obs_size

    def build(
        self,
        ohlcv: np.ndarray | None = None,
        weights: np.ndarray | None = None,
        cash_ratio: float = 0.0,
        unrealised_pnl: np.ndarray | None = None,
        regime: str | None = None,
        technicals: dict[str, np.ndarray] | None = None,
        macro_snapshot: dict[str, float | None] | None = None,
    ) -> np.ndarray:
        """Assemble the observation vector from component blocks.

        Missing blocks are zero-filled so the vector length never changes.

        Args:
            ohlcv: shape ``(lookback, n_assets, 5)`` — OHLCV bars.
                   Internally converted to log-returns for stationarity.
            weights: shape ``(n_assets,)`` — current portfolio weights.
            cash_ratio: fraction of portfolio held in cash [0, 1].
            unrealised_pnl: shape ``(n_assets,)`` — P/L as fraction of entry.
            regime: one of the 7 ``MarketRegime`` string values.
            technicals: dict mapping feature names to per-asset arrays of
                        shape ``(n_assets,)``.
            macro_snapshot: dict from ``MacroDataService.get_macro_snapshot()``
                           with keys like ``risk_free_rate``, ``vix``, etc.
                           Only used when ``include_macro=True``.

        Returns:
            1-D float32 array of length :pyattr:`observation_size`.
        """
        parts: list[np.ndarray] = []

        # 1. OHLCV block
        if self.cfg.include_ohlcv:
            parts.append(self._encode_ohlcv(ohlcv))

        # 2. Portfolio weights + cash
        if self.cfg.include_portfolio:
            parts.append(self._encode_portfolio(weights, cash_ratio))

        # 3. Unrealised P/L
        if self.cfg.include_pnl:
            parts.append(self._encode_pnl(unrealised_pnl))

        # 4. Regime one-hot
        if self.cfg.include_regime:
            parts.append(self._encode_regime(regime))

        # 5. Technical features
        if self.cfg.include_technicals:
            parts.append(self._encode_technicals(technicals))

        # 6. Macro-economic features
        if self.cfg.include_macro:
            parts.append(self._encode_macro(macro_snapshot))

        obs = np.concatenate(parts).astype(np.float32)
        np.clip(obs, _CLIP_LO, _CLIP_HI, out=obs)

        # Sanity check
        if len(obs) != self.observation_size:
            logger.warning(
                "Observation length mismatch: got %d, expected %d",
                len(obs),
                self.observation_size,
            )

        return obs

    # ── private encoders ─────────────────────────────────────────────────

    def _encode_ohlcv(self, ohlcv: np.ndarray | None) -> np.ndarray:
        """Encode OHLCV data as log-returns, flatten to 1-D."""
        size = self.cfg.lookback * self.cfg.n_assets * 5
        if ohlcv is None:
            return np.zeros(size, dtype=np.float32)

        arr = np.asarray(ohlcv, dtype=np.float64)

        # Ensure correct shape
        expected = (self.cfg.lookback, self.cfg.n_assets, 5)
        if arr.shape != expected:
            logger.warning("OHLCV shape %s != expected %s, zero-filling", arr.shape, expected)
            return np.zeros(size, dtype=np.float32)

        # Convert prices to log-returns for stationarity.
        # First bar becomes zeros (no prior bar to compare).
        with np.errstate(divide="ignore", invalid="ignore"):
            log_ret = np.diff(np.log(np.maximum(arr, 1e-8)), axis=0)

        # Pad first row with zeros so shape stays (lookback, n_assets, 5)
        pad = np.zeros((1, self.cfg.n_assets, 5), dtype=np.float64)
        log_ret = np.concatenate([pad, log_ret], axis=0)

        # Replace NaN/Inf
        log_ret = np.nan_to_num(log_ret, nan=0.0, posinf=0.0, neginf=0.0)

        return log_ret.flatten().astype(np.float32)

    def _encode_portfolio(self, weights: np.ndarray | None, cash_ratio: float) -> np.ndarray:
        """Encode portfolio weights (n_assets) + cash (1)."""
        size = self.cfg.n_assets + 1
        if weights is None:
            out = np.zeros(size, dtype=np.float32)
            out[-1] = float(cash_ratio)
            return out

        w = np.asarray(weights, dtype=np.float32).flatten()
        if len(w) != self.cfg.n_assets:
            logger.warning("Weights length %d != n_assets %d", len(w), self.cfg.n_assets)
            w = np.zeros(self.cfg.n_assets, dtype=np.float32)

        return np.append(w, float(cash_ratio)).astype(np.float32)

    def _encode_pnl(self, unrealised_pnl: np.ndarray | None) -> np.ndarray:
        """Encode unrealised P/L as fraction of entry price."""
        if unrealised_pnl is None:
            return np.zeros(self.cfg.n_assets, dtype=np.float32)

        arr = np.asarray(unrealised_pnl, dtype=np.float32).flatten()
        if len(arr) != self.cfg.n_assets:
            return np.zeros(self.cfg.n_assets, dtype=np.float32)

        return np.nan_to_num(arr, nan=0.0, posinf=0.0, neginf=0.0)

    def _encode_regime(self, regime: str | None) -> np.ndarray:
        """One-hot encode the market regime (7 classes)."""
        vec = np.zeros(len(_REGIME_ORDER), dtype=np.float32)
        if regime and regime in _REGIME_ORDER:
            vec[_REGIME_ORDER.index(regime)] = 1.0
        return vec

    def _encode_technicals(self, technicals: dict[str, np.ndarray] | None) -> np.ndarray:
        """Encode technical features — one value per asset per feature."""
        n_feats = len(self.cfg.technical_features)
        size = n_feats * self.cfg.n_assets
        if technicals is None:
            return np.zeros(size, dtype=np.float32)

        parts = []
        for feat_name in self.cfg.technical_features:
            if feat_name in technicals:
                v = np.asarray(technicals[feat_name], dtype=np.float32).flatten()
                if len(v) != self.cfg.n_assets:
                    v = np.zeros(self.cfg.n_assets, dtype=np.float32)
            else:
                v = np.zeros(self.cfg.n_assets, dtype=np.float32)
            parts.append(np.nan_to_num(v, nan=0.0, posinf=0.0, neginf=0.0))

        return np.concatenate(parts)

    # ── Macro encoder ────────────────────────────────────────────────────

    # Normalisation parameters (approximate 5-year rolling stats).
    # Each tuple is (mean, std) — values are z-scored so the RL agent
    # sees a roughly standard-normal distribution.
    _MACRO_NORM: dict[str, tuple[float, float]] = {
        "risk_free_rate": (0.03, 0.015),  # ~3% ± 1.5%
        "inflation": (0.025, 0.012),  # ~2.5% ± 1.2%
        "yield_spread": (0.80, 0.70),  # ~0.80% ± 0.70%
        "vix": (18.0, 6.0),  # ~18 ± 6
        "credit_spread": (3.5, 1.5),  # ~3.5% ± 1.5%
        "unemployment": (0.05, 0.015),  # ~5% ± 1.5%
    }

    def _encode_macro(self, snapshot: dict[str, float | None] | None) -> np.ndarray:
        """Encode macro-economic features as a z-scored vector.

        Each feature is normalised using approximate 5-year statistics
        so the RL agent sees values centred around zero.  Missing values
        are encoded as 0.0 (neutral).
        """
        n_feats = len(self.cfg.macro_features)
        if snapshot is None:
            return np.zeros(n_feats, dtype=np.float32)

        vec = np.zeros(n_feats, dtype=np.float32)
        for i, feat in enumerate(self.cfg.macro_features):
            raw = snapshot.get(feat)
            if not isinstance(raw, int | float):
                continue
            mean, std = self._MACRO_NORM.get(feat, (0.0, 1.0))
            if std < 1e-9:
                std = 1.0
            vec[i] = (float(raw) - mean) / std

        return np.nan_to_num(vec, nan=0.0, posinf=0.0, neginf=0.0)

    # ── helpers ──────────────────────────────────────────────────────────

    def _compute_obs_size(self) -> int:
        """Compute total observation length from config."""
        total = 0
        if self.cfg.include_ohlcv:
            total += self.cfg.lookback * self.cfg.n_assets * 5  # OHLCV
        if self.cfg.include_portfolio:
            total += self.cfg.n_assets + 1  # weights + cash
        if self.cfg.include_pnl:
            total += self.cfg.n_assets  # unrealised P/L
        if self.cfg.include_regime:
            total += len(_REGIME_ORDER)  # one-hot regime
        if self.cfg.include_technicals:
            total += len(self.cfg.technical_features) * self.cfg.n_assets
        if self.cfg.include_macro:
            total += len(self.cfg.macro_features)
        return total
