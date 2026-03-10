"""
Tests for State Builder (Phase K.7c)

Covers:
- StateConfig defaults and customisation
- StateBuilder.observation_size computation
- OHLCV encoding (log-returns, zero-fill, shape mismatch)
- Portfolio weights encoding
- P/L encoding
- Regime one-hot encoding
- Technical features encoding
- Full build() pipeline
- Clipping of extreme values
"""

from __future__ import annotations

import numpy as np
import pytest

from src.models.state_builder import _REGIME_ORDER, StateBuilder, StateConfig

# ── Fixtures ─────────────────────────────────────────────────────────────────


@pytest.fixture
def default_config():
    return StateConfig(n_assets=3, lookback=5)


@pytest.fixture
def builder(default_config):
    return StateBuilder(default_config)


@pytest.fixture
def ohlcv_data():
    """Synthetic OHLCV data: (5, 3, 5) — 5 bars, 3 assets, 5 channels."""
    np.random.seed(42)
    base = np.array([100.0, 200.0, 50.0])
    data = np.zeros((5, 3, 5))
    for t in range(5):
        for ch in range(5):
            data[t, :, ch] = base * (1 + 0.01 * (t + ch))
    return data


# =============================================================================
# StateConfig
# =============================================================================


class TestStateConfig:
    """Tests for StateConfig defaults."""

    def test_defaults(self):
        cfg = StateConfig()
        assert cfg.lookback == 20
        assert cfg.n_assets == 5
        assert cfg.include_ohlcv is True
        assert cfg.include_portfolio is True
        assert cfg.include_pnl is True
        assert cfg.include_regime is True
        assert cfg.include_technicals is True
        assert len(cfg.technical_features) == 4

    def test_custom_values(self):
        cfg = StateConfig(n_assets=10, lookback=30, include_pnl=False)
        assert cfg.n_assets == 10
        assert cfg.lookback == 30
        assert cfg.include_pnl is False


# =============================================================================
# observation_size
# =============================================================================


class TestObservationSize:
    """Tests for StateBuilder.observation_size."""

    def test_full_config(self, builder, default_config):
        """All blocks enabled."""
        expected = (
            default_config.lookback * default_config.n_assets * 5  # OHLCV
            + default_config.n_assets
            + 1  # weights + cash
            + default_config.n_assets  # PnL
            + 7  # regime one-hot
            + len(default_config.technical_features) * default_config.n_assets  # techs
        )
        assert builder.observation_size == expected

    def test_ohlcv_only(self):
        cfg = StateConfig(
            n_assets=3,
            lookback=5,
            include_portfolio=False,
            include_pnl=False,
            include_regime=False,
            include_technicals=False,
        )
        b = StateBuilder(cfg)
        assert b.observation_size == 5 * 3 * 5  # 75

    def test_regime_only(self):
        cfg = StateConfig(
            n_assets=3,
            lookback=5,
            include_ohlcv=False,
            include_portfolio=False,
            include_pnl=False,
            include_technicals=False,
        )
        b = StateBuilder(cfg)
        assert b.observation_size == 7

    def test_cached(self, builder):
        """observation_size should be cached."""
        s1 = builder.observation_size
        s2 = builder.observation_size
        assert s1 == s2


# =============================================================================
# OHLCV Encoding
# =============================================================================


class TestOHLCVEncoding:
    """Tests for _encode_ohlcv."""

    def test_valid_ohlcv(self, builder, ohlcv_data, default_config):
        encoded = builder._encode_ohlcv(ohlcv_data)
        expected_len = default_config.lookback * default_config.n_assets * 5
        assert len(encoded) == expected_len
        assert encoded.dtype == np.float32

    def test_none_ohlcv(self, builder, default_config):
        encoded = builder._encode_ohlcv(None)
        expected_len = default_config.lookback * default_config.n_assets * 5
        assert len(encoded) == expected_len
        assert np.all(encoded == 0.0)

    def test_wrong_shape(self, builder, default_config):
        """Shape mismatch should zero-fill."""
        wrong = np.ones((10, 4, 5))  # 10 bars, 4 assets (mismatch)
        encoded = builder._encode_ohlcv(wrong)
        expected_len = default_config.lookback * default_config.n_assets * 5
        assert len(encoded) == expected_len
        assert np.all(encoded == 0.0)

    def test_log_returns(self, builder):
        """First bar should be zero (no prior bar)."""
        data = np.ones((5, 3, 5)) * 100.0
        data[1:] *= 1.01  # 1% increase each bar
        encoded = builder._encode_ohlcv(data)
        # First bar (15 values) should be ~0 (log-return of zeros)
        first_bar = encoded[:15]
        assert np.allclose(first_bar, 0.0, atol=1e-6)


# =============================================================================
# Portfolio Encoding
# =============================================================================


class TestPortfolioEncoding:
    """Tests for _encode_portfolio."""

    def test_valid_weights(self, builder):
        weights = np.array([0.5, 0.3, 0.2])
        encoded = builder._encode_portfolio(weights, cash_ratio=0.05)
        assert len(encoded) == 4  # 3 assets + 1 cash
        assert encoded[0] == pytest.approx(0.5)
        assert encoded[-1] == pytest.approx(0.05)

    def test_none_weights(self, builder):
        encoded = builder._encode_portfolio(None, cash_ratio=0.10)
        assert len(encoded) == 4
        assert encoded[-1] == pytest.approx(0.10)
        assert np.all(encoded[:3] == 0.0)

    def test_wrong_length(self, builder):
        """Wrong number of weights → zero-filled."""
        weights = np.array([0.5, 0.5])  # 2 instead of 3
        encoded = builder._encode_portfolio(weights, cash_ratio=0.0)
        assert len(encoded) == 4
        assert np.all(encoded[:3] == 0.0)


# =============================================================================
# P/L Encoding
# =============================================================================


class TestPnLEncoding:
    """Tests for _encode_pnl."""

    def test_valid_pnl(self, builder):
        pnl = np.array([0.05, -0.02, 0.10])
        encoded = builder._encode_pnl(pnl)
        assert len(encoded) == 3
        np.testing.assert_allclose(encoded, pnl, atol=1e-6)

    def test_none_pnl(self, builder):
        encoded = builder._encode_pnl(None)
        assert len(encoded) == 3
        assert np.all(encoded == 0.0)

    def test_nan_handling(self, builder):
        pnl = np.array([0.05, np.nan, np.inf])
        encoded = builder._encode_pnl(pnl)
        assert np.isfinite(encoded).all()


# =============================================================================
# Regime Encoding
# =============================================================================


class TestRegimeEncoding:
    """Tests for _encode_regime."""

    def test_bull_regime(self, builder):
        encoded = builder._encode_regime("bull")
        assert len(encoded) == 7
        assert encoded[0] == 1.0  # bull is first
        assert sum(encoded) == 1.0

    def test_crisis_regime(self, builder):
        encoded = builder._encode_regime("crisis")
        assert encoded[6] == 1.0  # crisis is last
        assert sum(encoded) == 1.0

    def test_none_regime(self, builder):
        encoded = builder._encode_regime(None)
        assert len(encoded) == 7
        assert sum(encoded) == 0.0

    def test_unknown_regime(self, builder):
        encoded = builder._encode_regime("unknown_regime")
        assert sum(encoded) == 0.0

    def test_all_regimes(self, builder):
        """Each regime should activate a different position."""
        for i, regime in enumerate(_REGIME_ORDER):
            encoded = builder._encode_regime(regime)
            assert encoded[i] == 1.0
            assert sum(encoded) == 1.0


# =============================================================================
# Technical Features Encoding
# =============================================================================


class TestTechnicalEncoding:
    """Tests for _encode_technicals."""

    def test_valid_technicals(self, builder, default_config):
        techs = {
            "rsi_14": np.array([50.0, 60.0, 40.0]),
            "macd_hist": np.array([0.5, -0.3, 0.1]),
            "bb_pctb": np.array([0.7, 0.4, 0.9]),
            "atr_ratio": np.array([1.2, 0.8, 1.0]),
        }
        encoded = builder._encode_technicals(techs)
        expected_len = 4 * 3  # 4 features × 3 assets
        assert len(encoded) == expected_len

    def test_none_technicals(self, builder):
        encoded = builder._encode_technicals(None)
        assert len(encoded) == 4 * 3
        assert np.all(encoded == 0.0)

    def test_partial_technicals(self, builder):
        """Missing features → zero-filled for that feature."""
        techs = {"rsi_14": np.array([50.0, 60.0, 40.0])}
        encoded = builder._encode_technicals(techs)
        assert len(encoded) == 4 * 3
        # First 3 values should be rsi, rest should be 0
        assert encoded[0] == pytest.approx(50.0)
        assert np.all(encoded[3:] == 0.0)


# =============================================================================
# Full build()
# =============================================================================


class TestFullBuild:
    """Tests for the complete build() pipeline."""

    def test_full_build(self, builder, ohlcv_data):
        obs = builder.build(
            ohlcv=ohlcv_data,
            weights=np.array([0.4, 0.3, 0.3]),
            cash_ratio=0.05,
            unrealised_pnl=np.array([0.01, -0.02, 0.05]),
            regime="bull",
            technicals={
                "rsi_14": np.array([50, 60, 40]),
                "macd_hist": np.array([0.1, -0.1, 0.2]),
                "bb_pctb": np.array([0.5, 0.6, 0.4]),
                "atr_ratio": np.array([1.0, 1.1, 0.9]),
            },
        )
        assert len(obs) == builder.observation_size
        assert obs.dtype == np.float32

    def test_all_none(self, builder):
        """All inputs None → observation is all zeros (except zero-fill blocks)."""
        obs = builder.build()
        assert len(obs) == builder.observation_size
        assert obs.dtype == np.float32
        assert np.isfinite(obs).all()

    def test_clipping(self, builder):
        """Extreme values should be clipped to [-10, 10]."""
        # Create OHLCV with extreme log-returns
        extreme = np.ones((5, 3, 5)) * 100.0
        extreme[1] = 0.001  # Massive drop → huge negative log-return
        extreme[2] = 10000.0  # Massive spike → huge positive log-return
        obs = builder.build(ohlcv=extreme)
        assert np.all(obs >= -10.0)
        assert np.all(obs <= 10.0)

    def test_deterministic(self, builder, ohlcv_data):
        """Same inputs → same output."""
        kwargs = dict(
            ohlcv=ohlcv_data,
            weights=np.array([0.4, 0.3, 0.3]),
            regime="bear",
        )
        obs1 = builder.build(**kwargs)
        obs2 = builder.build(**kwargs)
        np.testing.assert_array_equal(obs1, obs2)
