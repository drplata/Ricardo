"""
Batch 4e – alternative_data.py coverage tests.

Targets the 154 missed statements (29% → ~80%+).
Missing lines: 101, 103, 105, 136→134, 151-215, 257-299, 306-352,
396-426, 449-498, 512-556, 570-604, 615-682.
"""

from datetime import datetime, timedelta
from unittest.mock import MagicMock, patch

import pandas as pd

# ---------------------------------------------------------------------------
# FREDClient
# ---------------------------------------------------------------------------


class TestFREDClient:
    def _make_client(self, api_key="TEST_KEY"):
        from src.tools.alternative_data import FREDClient

        return FREDClient(api_key=api_key)

    def test_init_default_key(self):
        from src.tools.alternative_data import FREDClient

        c = FREDClient()
        assert c.api_key == "DEMO_KEY"

    def test_get_series_success(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()
        mock_resp.json.return_value = {
            "observations": [
                {"date": "2024-01-01", "value": "5.25"},
                {"date": "2024-01-02", "value": "5.30"},
                {"date": "2024-01-03", "value": "."},  # missing value
            ]
        }
        with patch("src.tools.alternative_data.requests.get", return_value=mock_resp):
            result = c.get_series("DFF")
            assert len(result) == 2
            assert result.iloc[0] == 5.25

    def test_get_series_with_params(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()
        mock_resp.json.return_value = {"observations": [{"date": "2024-01-01", "value": "3.5"}]}
        with patch("src.tools.alternative_data.requests.get", return_value=mock_resp) as mock_get:
            result = c.get_series(
                "DFF",
                start_date=datetime(2024, 1, 1),
                end_date=datetime(2024, 6, 1),
                frequency="m",
            )
            assert len(result) == 1
            call_params = mock_get.call_args
            assert "observation_start" in call_params[1]["params"]

    def test_get_series_exception(self):
        c = self._make_client()
        with patch("src.tools.alternative_data.requests.get", side_effect=Exception("fail")):
            result = c.get_series("DFF")
            assert result.empty

    def test_get_multiple_series(self):
        c = self._make_client()
        mock_resp = MagicMock()
        mock_resp.raise_for_status = MagicMock()
        mock_resp.json.return_value = {"observations": [{"date": "2024-01-01", "value": "5.0"}]}
        with patch("src.tools.alternative_data.requests.get", return_value=mock_resp):
            df = c.get_multiple_series(["DFF", "UNRATE"])
            assert isinstance(df, pd.DataFrame)

    def test_get_economic_dashboard(self):
        c = self._make_client()
        # Mock get_multiple_series to return data
        dates = pd.date_range("2019-01-01", periods=300, freq="D")
        data = {
            "DFF": pd.Series(range(300), index=dates, dtype=float),
            "DGS10": pd.Series(range(300), index=dates, dtype=float),
            "T10Y2Y": pd.Series([-0.5] * 300, index=dates, dtype=float),  # inverted
            "UNRATE": pd.Series([3.5] * 250 + [4.0] * 50, index=dates, dtype=float),
            "CPIAUCSL": pd.Series(range(300), index=dates, dtype=float),
            "VIXCLS": pd.Series([35.0] * 300, index=dates, dtype=float),  # high VIX
        }
        df = pd.DataFrame(data)
        with patch.object(c, "get_multiple_series", return_value=df):
            result = c.get_economic_dashboard(lookback_years=1)
            assert "indicators" in result
            assert "signals" in result
            assert result["recession_probability"] > 0

    def test_economic_dashboard_low_vix(self):
        c = self._make_client()
        dates = pd.date_range("2019-01-01", periods=300, freq="D")
        data = {
            "VIXCLS": pd.Series([10.0] * 300, index=dates, dtype=float),
        }
        df = pd.DataFrame(data)
        with patch.object(c, "get_multiple_series", return_value=df):
            result = c.get_economic_dashboard()
            signals = [s["signal"] for s in result["signals"]]
            assert "Low VIX" in signals

    def test_economic_dashboard_normal_vix(self):
        c = self._make_client()
        dates = pd.date_range("2019-01-01", periods=300, freq="D")
        data = {
            "VIXCLS": pd.Series([20.0] * 300, index=dates, dtype=float),
        }
        df = pd.DataFrame(data)
        with patch.object(c, "get_multiple_series", return_value=df):
            result = c.get_economic_dashboard()
            signals = [s["signal"] for s in result["signals"]]
            assert "High VIX" not in signals
            assert "Low VIX" not in signals


# ---------------------------------------------------------------------------
# OptionsFlowAnalyzer
# ---------------------------------------------------------------------------


class TestOptionsFlowAnalyzer:
    def test_analyze_put_call_ratio_bearish(self):
        from src.tools.alternative_data import OptionsFlowAnalyzer

        mock_calls = pd.DataFrame({"volume": [100], "openInterest": [500]})
        mock_puts = pd.DataFrame({"volume": [200], "openInterest": [300]})
        mock_opts = MagicMock()
        mock_opts.calls = mock_calls
        mock_opts.puts = mock_puts

        mock_stock = MagicMock()
        mock_stock.options = ["2024-03-15"]
        mock_stock.option_chain.return_value = mock_opts

        with self._mock_yf(mock_stock):
            result = OptionsFlowAnalyzer.analyze_put_call_ratio("AAPL")
            assert result["sentiment"] == "bearish"
            assert result["put_call_ratio_volume"] == 2.0

    def test_analyze_put_call_ratio_bullish(self):
        from src.tools.alternative_data import OptionsFlowAnalyzer

        mock_calls = pd.DataFrame({"volume": [300], "openInterest": [500]})
        mock_puts = pd.DataFrame({"volume": [100], "openInterest": [300]})
        mock_opts = MagicMock()
        mock_opts.calls = mock_calls
        mock_opts.puts = mock_puts

        mock_stock = MagicMock()
        mock_stock.options = ["2024-03-15"]
        mock_stock.option_chain.return_value = mock_opts

        with self._mock_yf(mock_stock):
            result = OptionsFlowAnalyzer.analyze_put_call_ratio("AAPL")
            assert result["sentiment"] == "bullish"

    def test_analyze_put_call_ratio_no_options(self):
        from src.tools.alternative_data import OptionsFlowAnalyzer

        mock_stock = MagicMock()
        mock_stock.options = []

        with self._mock_yf(mock_stock):
            result = OptionsFlowAnalyzer.analyze_put_call_ratio("AAPL")
            assert "error" in result

    def test_analyze_put_call_ratio_exception(self):
        from src.tools.alternative_data import OptionsFlowAnalyzer

        mock_stock = MagicMock()
        mock_stock.options = ["2024-03-15"]
        mock_stock.option_chain.side_effect = Exception("fail")

        with self._mock_yf(mock_stock):
            result = OptionsFlowAnalyzer.analyze_put_call_ratio("AAPL")
            assert "error" in result

    def _mock_yf(self, mock_stock):
        """Create a yfinance module mock with Ticker returning mock_stock."""
        mock_yf = MagicMock()
        mock_yf.Ticker.return_value = mock_stock
        return patch.dict("sys.modules", {"yfinance": mock_yf})

    def test_analyze_put_call_zero_call_volume(self):
        from src.tools.alternative_data import OptionsFlowAnalyzer

        mock_calls = pd.DataFrame({"volume": [0], "openInterest": [0]})
        mock_puts = pd.DataFrame({"volume": [100], "openInterest": [300]})
        mock_opts = MagicMock()
        mock_opts.calls = mock_calls
        mock_opts.puts = mock_puts

        mock_stock = MagicMock()
        mock_stock.options = ["2024-03-15"]
        mock_stock.option_chain.return_value = mock_opts

        with self._mock_yf(mock_stock):
            result = OptionsFlowAnalyzer.analyze_put_call_ratio("AAPL")
            assert result["put_call_ratio_volume"] == 0

    def test_get_max_pain_success(self):
        from src.tools.alternative_data import OptionsFlowAnalyzer

        mock_calls = pd.DataFrame(
            {
                "strike": [100.0, 110.0],
                "openInterest": [500, 300],
                "volume": [100, 50],
            }
        )
        mock_puts = pd.DataFrame(
            {
                "strike": [100.0, 90.0],
                "openInterest": [400, 200],
                "volume": [80, 40],
            }
        )
        mock_opts = MagicMock()
        mock_opts.calls = mock_calls
        mock_opts.puts = mock_puts

        mock_stock = MagicMock()
        mock_stock.options = ["2024-03-15"]
        mock_stock.option_chain.return_value = mock_opts
        mock_stock.info = {"regularMarketPrice": 105.0}

        with self._mock_yf(mock_stock):
            result = OptionsFlowAnalyzer.get_max_pain("AAPL")
            assert "max_pain_strike" in result
            assert "current_price" in result

    def test_get_max_pain_no_options(self):
        from src.tools.alternative_data import OptionsFlowAnalyzer

        mock_stock = MagicMock()
        mock_stock.options = []

        with self._mock_yf(mock_stock):
            result = OptionsFlowAnalyzer.get_max_pain("AAPL")
            assert "error" in result

    def test_get_max_pain_exception(self):
        from src.tools.alternative_data import OptionsFlowAnalyzer

        mock_stock = MagicMock()
        mock_stock.options = ["2024-03-15"]
        mock_stock.option_chain.side_effect = Exception("fail")

        with self._mock_yf(mock_stock):
            result = OptionsFlowAnalyzer.get_max_pain("AAPL")
            assert "error" in result


# ---------------------------------------------------------------------------
# EarningsAnalyzer
# ---------------------------------------------------------------------------


class TestEarningsAnalyzer:
    def test_get_earnings_calendar(self):
        from src.tools.alternative_data import EarningsAnalyzer

        cal = EarningsAnalyzer.get_earnings_calendar()
        assert len(cal) == 14

    def test_get_earnings_calendar_custom_dates(self):
        from src.tools.alternative_data import EarningsAnalyzer

        start = datetime(2024, 1, 1)
        end = datetime(2024, 1, 7)
        cal = EarningsAnalyzer.get_earnings_calendar(start, end)
        assert len(cal) == 14  # always 14 entries

    def test_analyze_earnings_history_success(self):
        from src.tools.alternative_data import EarningsAnalyzer

        mock_earnings = pd.DataFrame(
            {
                "epsActual": [1.5, 1.2, 1.8, 1.0],
                "epsEstimate": [1.3, 1.4, 1.5, 1.1],
            }
        )
        mock_stock = MagicMock()
        mock_stock.earnings_history = mock_earnings

        mock_yf = MagicMock()
        mock_yf.Ticker.return_value = mock_stock
        with patch.dict("sys.modules", {"yfinance": mock_yf}):
            result = EarningsAnalyzer.analyze_earnings_history("AAPL")
            assert result["quarters_analyzed"] == 4
            assert "beat_rate" in result
            assert "avg_surprise_pct" in result

    def test_analyze_earnings_history_no_data(self):
        from src.tools.alternative_data import EarningsAnalyzer

        mock_stock = MagicMock()
        mock_stock.earnings_history = None

        mock_yf = MagicMock()
        mock_yf.Ticker.return_value = mock_stock
        with patch.dict("sys.modules", {"yfinance": mock_yf}):
            result = EarningsAnalyzer.analyze_earnings_history("XYZ")
            assert "error" in result

    def test_analyze_earnings_history_empty_df(self):
        from src.tools.alternative_data import EarningsAnalyzer

        mock_stock = MagicMock()
        mock_stock.earnings_history = pd.DataFrame()

        mock_yf = MagicMock()
        mock_yf.Ticker.return_value = mock_stock
        with patch.dict("sys.modules", {"yfinance": mock_yf}):
            result = EarningsAnalyzer.analyze_earnings_history("XYZ")
            assert "error" in result

    def test_analyze_earnings_history_exception(self):
        from src.tools.alternative_data import EarningsAnalyzer

        mock_stock = MagicMock()
        mock_stock.earnings_history = MagicMock(side_effect=Exception("fail"))
        # Access to .empty raises the exception
        type(mock_stock).earnings_history = property(
            lambda self: (_ for _ in ()).throw(Exception("fail"))
        )

        mock_yf = MagicMock()
        mock_yf.Ticker.return_value = mock_stock
        with patch.dict("sys.modules", {"yfinance": mock_yf}):
            result = EarningsAnalyzer.analyze_earnings_history("XYZ")
            assert "error" in result


# ---------------------------------------------------------------------------
# OptionsFlow dataclass
# ---------------------------------------------------------------------------


class TestOptionsFlowDataclass:
    def test_options_flow_creation(self):
        from src.tools.alternative_data import OptionsFlow

        flow = OptionsFlow(
            ticker="AAPL",
            timestamp=datetime.now(),
            strike=150.0,
            expiry=datetime.now() + timedelta(days=30),
            call_put="call",
            premium=5.0,
            volume=1000,
            open_interest=5000,
            implied_volatility=0.3,
            delta=0.5,
            unusual_activity=True,
        )
        assert flow.ticker == "AAPL"
        assert flow.unusual_activity is True
