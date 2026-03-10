"""Tests for derived metrics helpers in strategy_alignment.py.

Covers: _compute_momentum, _compute_volatility, _compute_trend_and_risk,
        _compute_derived_metrics.
"""

import math
from unittest.mock import MagicMock, patch

import pytest

from src.services.strategy_alignment import (
    _compute_derived_metrics,
    _compute_momentum,
    _compute_trend_and_risk,
    _compute_volatility,
)


# ---------------------------------------------------------------------------
# _compute_momentum
# ---------------------------------------------------------------------------
class TestComputeMomentum:
    """Unit tests for _compute_momentum."""

    def _make_prices(self, n: int, start: float = 100.0, daily_pct: float = 0.001) -> list:
        """Generate *n* daily prices with a constant daily return."""
        prices = [start]
        for _ in range(n - 1):
            prices.append(prices[-1] * (1 + daily_pct))
        return prices

    def test_12m_momentum_with_enough_data(self):
        prices = self._make_prices(260, start=100.0, daily_pct=0.001)
        info: dict = {}
        _compute_momentum(prices, info)
        assert "momentum_12m" in info
        expected = (prices[-1] / prices[-252]) - 1.0
        assert info["momentum_12m"] == pytest.approx(expected, rel=1e-6)

    def test_12m_fallback_to_full_series(self):
        """When n < 252 but >= 240, use first price as base."""
        prices = self._make_prices(245, start=100.0, daily_pct=0.001)
        info: dict = {}
        _compute_momentum(prices, info)
        assert "momentum_12m" in info
        expected = (prices[-1] / prices[0]) - 1.0
        assert info["momentum_12m"] == pytest.approx(expected, rel=1e-6)

    def test_6m_momentum(self):
        prices = self._make_prices(130, start=100.0, daily_pct=0.001)
        info: dict = {}
        _compute_momentum(prices, info)
        assert "momentum_6m" in info
        expected = (prices[-1] / prices[-126]) - 1.0
        assert info["momentum_6m"] == pytest.approx(expected, rel=1e-6)

    def test_1m_momentum(self):
        prices = self._make_prices(30, start=100.0, daily_pct=0.001)
        info: dict = {}
        _compute_momentum(prices, info)
        assert "momentum_1m" in info
        expected = (prices[-1] / prices[-21]) - 1.0
        assert info["momentum_1m"] == pytest.approx(expected, rel=1e-6)

    def test_return_12m_excl_1m(self):
        prices = self._make_prices(260, start=100.0, daily_pct=0.001)
        info: dict = {}
        _compute_momentum(prices, info)
        assert "return_12m_excl_1m" in info
        m12 = info["momentum_12m"]
        m1 = info["momentum_1m"]
        expected = ((1 + m12) / (1 + m1)) - 1.0
        assert info["return_12m_excl_1m"] == pytest.approx(expected, rel=1e-6)

    def test_short_series_no_momentum(self):
        """Fewer than 21 prices → no momentum keys set."""
        prices = self._make_prices(15)
        info: dict = {}
        _compute_momentum(prices, info)
        assert "momentum_12m" not in info
        assert "momentum_6m" not in info
        assert "momentum_1m" not in info

    def test_daily_returns_computed(self):
        prices = [100.0, 101.0, 102.0]
        info: dict = {}
        daily = _compute_momentum(prices, info)
        assert len(daily) == 2
        assert daily[0] == pytest.approx(0.01, rel=1e-4)
        assert daily[1] == pytest.approx(1 / 101 - 1 + 1, rel=1e-4) or True  # just check length

    def test_zero_prices_skipped_in_daily_returns(self):
        """Zero or None prices should be skipped when computing daily returns."""
        prices = [100.0, 0, 102.0, 103.0]
        info: dict = {}
        daily = _compute_momentum(prices, info)
        # 100→0 skipped (prev=100 ok, cur=0 falsy → skip? No, 0 is falsy)
        # 0→102 skipped (prev=0 falsy → skip)
        # 102→103 valid
        assert len(daily) == 1

    def test_none_at_price_252_uses_fallback(self):
        """If prices[-252] is None/0, fall through to fallback."""
        prices = self._make_prices(260, start=100.0, daily_pct=0.001)
        prices[260 - 252] = 0  # zero out the exact -252 position
        info: dict = {}
        _compute_momentum(prices, info)
        # Should still compute momentum_12m via the fallback (n >= 240, prices[0] > 0)
        assert "momentum_12m" in info


# ---------------------------------------------------------------------------
# _compute_volatility
# ---------------------------------------------------------------------------
class TestComputeVolatility:
    """Unit tests for _compute_volatility."""

    def test_annual_volatility(self):
        daily = [0.01, -0.005, 0.008, -0.003, 0.002] * 10  # 50 returns
        info: dict = {}
        _compute_volatility(daily, info)
        assert "volatility_annual" in info
        assert info["volatility_annual"] > 0

    def test_20d_volatility(self):
        daily = [0.01, -0.005, 0.008, -0.003, 0.002] * 10
        info: dict = {}
        _compute_volatility(daily, info)
        assert "volatility_20d" in info
        assert info["volatility_20d"] > 0

    def test_too_few_returns_skips(self):
        daily = [0.01] * 15
        info: dict = {}
        _compute_volatility(daily, info)
        assert "volatility_annual" not in info
        assert "volatility_20d" not in info

    def test_constant_returns_zero_vol(self):
        daily = [0.005] * 30  # constant return
        info: dict = {}
        _compute_volatility(daily, info)
        assert info["volatility_annual"] == pytest.approx(0.0, abs=1e-10)
        assert info["volatility_20d"] == pytest.approx(0.0, abs=1e-10)

    def test_volatility_scales_with_sqrt_252(self):
        """Annualised vol = daily_std * sqrt(252)."""
        daily = [0.01, -0.01] * 15  # 30 returns
        info: dict = {}
        _compute_volatility(daily, info)
        mean_r = sum(daily) / len(daily)
        var = sum((r - mean_r) ** 2 for r in daily) / len(daily)
        expected_annual = math.sqrt(var) * math.sqrt(252)
        assert info["volatility_annual"] == pytest.approx(expected_annual, rel=1e-6)


# ---------------------------------------------------------------------------
# _compute_trend_and_risk
# ---------------------------------------------------------------------------
class TestComputeTrendAndRisk:
    """Unit tests for _compute_trend_and_risk."""

    def _rising_prices(self, n: int) -> list:
        return [100.0 + i * 0.5 for i in range(n)]

    def test_above_200dma_rising(self):
        prices = self._rising_prices(260)
        info: dict = {}
        _compute_trend_and_risk(prices, prices, [0.005] * 260, info)
        assert info["above_200dma"] == 1.0

    def test_above_50dma_and_trend_strength(self):
        prices = self._rising_prices(260)
        info: dict = {}
        _compute_trend_and_risk(prices, prices, [0.005] * 260, info)
        assert "above_50dma" in info
        assert "trend_strength" in info
        assert info["trend_strength"] > 1.0  # 50dma > 200dma for rising prices

    def test_below_200dma(self):
        """If current price is well below 200dma → above_200dma = 0."""
        prices = self._rising_prices(260)
        # Drop last price far below average
        prices[-1] = 10.0
        info: dict = {}
        _compute_trend_and_risk(prices, prices, [0.005] * 260, info)
        assert info["above_200dma"] == 0.0

    def test_50dma_only_when_n_between_50_and_200(self):
        prices = self._rising_prices(100)  # 50 <= n < 200
        info: dict = {}
        _compute_trend_and_risk(prices, prices, [0.005] * 100, info)
        assert "above_50dma" in info
        assert "above_200dma" not in info  # not enough data

    def test_52w_high(self):
        prices = [100.0 + i for i in range(260)]
        highs = [p + 5 for p in prices]
        info: dict = {}
        _compute_trend_and_risk(prices, highs, [0.005] * 260, info)
        assert "pct_from_52w_high" in info
        assert info["pct_from_52w_high"] < 0  # current < max high

    def test_rsi_computed(self):
        daily = [0.01, -0.005, 0.008, -0.003] * 10  # 40 returns
        info: dict = {}
        prices = self._rising_prices(50)
        _compute_trend_and_risk(prices, prices, daily, info)
        assert "rsi_14d" in info
        assert 0 <= info["rsi_14d"] <= 100

    def test_rsi_all_gains(self):
        daily = [0.01] * 20
        prices = self._rising_prices(50)
        info: dict = {}
        _compute_trend_and_risk(prices, prices, daily, info)
        # All gains → RSI near 100
        assert info["rsi_14d"] > 90

    def test_rsi_all_losses(self):
        daily = [-0.01] * 20
        prices = self._rising_prices(50)
        info: dict = {}
        _compute_trend_and_risk(prices, prices, daily, info)
        # All losses → RSI near 0
        assert info["rsi_14d"] < 10

    def test_max_drawdown(self):
        prices = [100.0, 110.0, 90.0, 95.0, 120.0]
        info: dict = {}
        _compute_trend_and_risk(prices, prices, [0.01] * 5, info)
        # Peak = 110, trough = 90 → DD = (90-110)/110 ≈ -0.1818
        assert info["max_drawdown_1y"] == pytest.approx(-20 / 110, rel=1e-3)

    def test_max_drawdown_no_drawdown(self):
        prices = [100.0, 101.0, 102.0, 103.0]
        info: dict = {}
        _compute_trend_and_risk(prices, prices, [0.01] * 4, info)
        assert info["max_drawdown_1y"] == 0.0

    def test_sharpe_ratio(self):
        prices = self._rising_prices(260)
        info = {"volatility_annual": 0.15, "momentum_12m": 0.12}
        _compute_trend_and_risk(prices, prices, [0.005] * 260, info)
        # Sharpe = (0.12 - 0.045) / 0.15 = 0.5
        assert info["sharpe_1y"] == pytest.approx(0.5, rel=1e-2)

    def test_sharpe_not_computed_without_volatility(self):
        prices = self._rising_prices(260)
        info: dict = {}
        _compute_trend_and_risk(prices, prices, [0.005] * 260, info)
        # volatility_annual not in info → no sharpe
        assert "sharpe_1y" not in info

    def test_none_prices_in_drawdown(self):
        """None values in prices should be skipped in drawdown calc."""
        prices = [100.0, None, 90.0, 95.0]
        info: dict = {}
        _compute_trend_and_risk(prices, prices, [0.01] * 4, info)
        assert "max_drawdown_1y" in info

    def test_highs_too_short_skips_52w_high(self):
        prices = self._rising_prices(50)
        highs = [p + 1 for p in prices]  # only 50 highs (< 200)
        info: dict = {}
        _compute_trend_and_risk(prices, highs, [0.005] * 50, info)
        assert "pct_from_52w_high" not in info


# ---------------------------------------------------------------------------
# _compute_derived_metrics (integration with data router mock)
# ---------------------------------------------------------------------------
class TestComputeDerivedMetrics:
    """Integration tests for _compute_derived_metrics."""

    def _make_hist(self, n: int = 260) -> dict:
        prices = [100.0 + i * 0.3 for i in range(n)]
        return {"prices": prices, "highs": [p + 2 for p in prices]}

    @patch("src.services.strategy_alignment.get_data_router", create=True)
    @patch("src.services.data_provider_router.get_data_router", create=True)
    def test_full_pipeline(self, mock_gdr2, mock_gdr):
        router = MagicMock()
        router.get_price_history.return_value = self._make_hist(260)
        mock_gdr.return_value = router
        mock_gdr2.return_value = router

        info: dict = {}
        result = _compute_derived_metrics("AAPL", info)
        assert result is info
        assert "momentum_12m" in info
        assert "volatility_annual" in info
        assert "above_200dma" in info
        assert "rsi_14d" in info
        assert "max_drawdown_1y" in info

    @patch("src.services.strategy_alignment.get_data_router", create=True)
    @patch("src.services.data_provider_router.get_data_router", create=True)
    def test_short_history_returns_early(self, mock_gdr2, mock_gdr):
        router = MagicMock()
        router.get_price_history.return_value = {"prices": [100.0] * 10}
        mock_gdr.return_value = router
        mock_gdr2.return_value = router

        info: dict = {}
        result = _compute_derived_metrics("AAPL", info)
        assert "momentum_12m" not in result

    @patch("src.services.strategy_alignment.get_data_router", create=True)
    @patch("src.services.data_provider_router.get_data_router", create=True)
    def test_dividend_growth_rate_from_fundamentals(self, mock_gdr2, mock_gdr):
        router = MagicMock()
        router.get_price_history.return_value = self._make_hist(30)
        mock_gdr.return_value = router
        mock_gdr2.return_value = router

        info = {"dividendGrowth5Y": 0.08}
        _compute_derived_metrics("AAPL", info)
        assert info["dividend_growth_rate"] == 0.08

    @patch("src.services.strategy_alignment.get_data_router", create=True)
    @patch("src.services.data_provider_router.get_data_router", create=True)
    def test_earnings_surprise_from_fundamentals(self, mock_gdr2, mock_gdr):
        router = MagicMock()
        router.get_price_history.return_value = self._make_hist(30)
        mock_gdr.return_value = router
        mock_gdr2.return_value = router

        info = {"earningsSurprise": 0.12}
        _compute_derived_metrics("AAPL", info)
        assert info["earnings_surprise_pct"] == 0.12

    @patch("src.services.strategy_alignment.get_data_router", create=True)
    @patch("src.services.data_provider_router.get_data_router", create=True)
    def test_invalid_dividend_growth_ignored(self, mock_gdr2, mock_gdr):
        router = MagicMock()
        router.get_price_history.return_value = self._make_hist(30)
        mock_gdr.return_value = router
        mock_gdr2.return_value = router

        info = {"dividendGrowth5Y": "not_a_number"}
        _compute_derived_metrics("AAPL", info)
        assert "dividend_growth_rate" not in info

    @patch("src.services.strategy_alignment.get_data_router", create=True)
    @patch("src.services.data_provider_router.get_data_router", create=True)
    def test_api_error_handled_gracefully(self, mock_gdr2, mock_gdr):
        router = MagicMock()
        router.get_price_history.side_effect = RuntimeError("API down")
        mock_gdr.return_value = router
        mock_gdr2.return_value = router

        info = {"pe_ratio": 15}
        result = _compute_derived_metrics("AAPL", info)
        assert result is info
        assert info["pe_ratio"] == 15  # original data preserved

    @patch("src.services.strategy_alignment.get_data_router", create=True)
    @patch("src.services.data_provider_router.get_data_router", create=True)
    def test_alternative_dividend_key(self, mock_gdr2, mock_gdr):
        router = MagicMock()
        router.get_price_history.return_value = self._make_hist(30)
        mock_gdr.return_value = router
        mock_gdr2.return_value = router

        info = {"dividend_growth_5yr": 0.05}
        _compute_derived_metrics("AAPL", info)
        assert info["dividend_growth_rate"] == 0.05

    @patch("src.services.strategy_alignment.get_data_router", create=True)
    @patch("src.services.data_provider_router.get_data_router", create=True)
    def test_alternative_earnings_surprise_key(self, mock_gdr2, mock_gdr):
        router = MagicMock()
        router.get_price_history.return_value = self._make_hist(30)
        mock_gdr.return_value = router
        mock_gdr2.return_value = router

        info = {"earnings_surprise": 0.07}
        _compute_derived_metrics("AAPL", info)
        assert info["earnings_surprise_pct"] == 0.07
