"""Tests for src/tools/technical_indicators.py"""

import numpy as np
import pandas as pd
import pytest

from src.tools.technical_indicators import (
    calculate_bollinger_bands,
    calculate_exponential_moving_average,
    calculate_macd,
    calculate_moving_average,
    calculate_relative_strength_index,
)


@pytest.fixture
def price_series():
    """Generate a synthetic price series for testing."""
    np.random.seed(42)
    prices = 100 + np.cumsum(np.random.randn(100) * 0.5)
    return pd.Series(prices, name="Close")


class TestMovingAverage:
    def test_basic(self, price_series):
        ma = calculate_moving_average(price_series, 10)
        assert isinstance(ma, pd.Series)
        assert len(ma) == len(price_series)
        assert ma.iloc[:9].isna().all()  # First 9 values NaN
        assert not np.isnan(ma.iloc[9])

    def test_window_1_equals_original(self, price_series):
        ma = calculate_moving_average(price_series, 1)
        pd.testing.assert_series_equal(ma, price_series, check_names=False)

    def test_constant_series(self):
        data = pd.Series([5.0] * 20)
        ma = calculate_moving_average(data, 5)
        assert np.allclose(ma.dropna(), 5.0)


class TestEMA:
    def test_basic(self, price_series):
        ema = calculate_exponential_moving_average(price_series, 10)
        assert isinstance(ema, pd.Series)
        assert len(ema) == len(price_series)
        assert not ema.isna().any()  # EMA has no NaN

    def test_responsiveness(self, price_series):
        short_ema = calculate_exponential_moving_average(price_series, 5)
        long_ema = calculate_exponential_moving_average(price_series, 20)
        # Short EMA should be more responsive to recent prices
        assert short_ema.std() > long_ema.std()


class TestRSI:
    def test_basic(self, price_series):
        rsi = calculate_relative_strength_index(price_series)
        valid = rsi.dropna()
        assert len(valid) > 0
        assert (valid >= 0).all()
        assert (valid <= 100).all()

    def test_custom_period(self, price_series):
        rsi7 = calculate_relative_strength_index(price_series, period=7)
        rsi21 = calculate_relative_strength_index(price_series, period=21)
        assert rsi7.dropna().iloc[0] != rsi21.dropna().iloc[0]

    def test_rising_prices(self):
        rising = pd.Series(range(1, 101), dtype=float)
        rsi = calculate_relative_strength_index(rising, period=14)
        valid = rsi.dropna()
        assert valid.iloc[-1] > 80  # Should be overbought

    def test_falling_prices(self):
        falling = pd.Series(range(100, 0, -1), dtype=float)
        rsi = calculate_relative_strength_index(falling, period=14)
        valid = rsi.dropna()
        assert valid.iloc[-1] < 20  # Should be oversold


class TestBollingerBands:
    def test_basic(self, price_series):
        bb = calculate_bollinger_bands(price_series)
        assert isinstance(bb, pd.DataFrame)
        assert "upper_band" in bb.columns
        assert "lower_band" in bb.columns

    def test_upper_above_lower(self, price_series):
        bb = calculate_bollinger_bands(price_series)
        valid = bb.dropna()
        assert (valid["upper_band"] >= valid["lower_band"]).all()

    def test_custom_params(self, price_series):
        bb_narrow = calculate_bollinger_bands(price_series, window=20, num_std_dev=1)
        bb_wide = calculate_bollinger_bands(price_series, window=20, num_std_dev=3)
        v_n = bb_narrow.dropna()
        v_w = bb_wide.dropna()
        width_narrow = (v_n["upper_band"] - v_n["lower_band"]).mean()
        width_wide = (v_w["upper_band"] - v_w["lower_band"]).mean()
        assert width_wide > width_narrow


class TestMACD:
    def test_basic(self, price_series):
        macd = calculate_macd(price_series)
        assert isinstance(macd, pd.DataFrame)
        assert "macd" in macd.columns
        assert "signal_line" in macd.columns

    def test_lengths_match(self, price_series):
        macd = calculate_macd(price_series)
        assert len(macd) == len(price_series)

    def test_macd_is_short_minus_long(self, price_series):
        short_ema = calculate_exponential_moving_average(price_series, 12)
        long_ema = calculate_exponential_moving_average(price_series, 26)
        expected_macd = short_ema - long_ema
        actual_macd = calculate_macd(price_series)["macd"]
        pd.testing.assert_series_equal(actual_macd, expected_macd, check_names=False)
