"""Tests for tools/alternative_data.py – FRED client, OptionsFlow, Earnings."""

from datetime import datetime
from unittest.mock import MagicMock, patch

import pandas as pd

from src.tools.alternative_data import (
    EarningsAnalyzer,
    FREDClient,
    OptionsFlowAnalyzer,
)

# ---------------------------------------------------------------------------
# FREDClient
# ---------------------------------------------------------------------------


class TestFREDClient:
    def test_indicators_dict(self):
        assert isinstance(FREDClient.INDICATORS, dict)
        assert "DFF" in FREDClient.INDICATORS
        assert "UNRATE" in FREDClient.INDICATORS
        assert "VIXCLS" in FREDClient.INDICATORS

    def test_indicator_count(self):
        assert len(FREDClient.INDICATORS) >= 20

    def test_init_default_key(self):
        c = FREDClient()
        assert c.api_key == "DEMO_KEY"

    def test_init_custom_key(self):
        c = FREDClient(api_key="MY_KEY")
        assert c.api_key == "MY_KEY"

    def test_base_url(self):
        assert FREDClient.BASE_URL == "https://api.stlouisfed.org/fred"

    @patch("src.tools.alternative_data.requests.get")
    def test_get_series_success(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "observations": [
                {"date": "2024-01-01", "value": "5.33"},
                {"date": "2024-02-01", "value": "5.34"},
                {"date": "2024-03-01", "value": "."},  # missing
            ]
        }
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp

        c = FREDClient()
        result = c.get_series("DFF")
        assert isinstance(result, pd.Series)
        assert len(result) == 2  # skipped missing
        assert result.name == "DFF"

    @patch("src.tools.alternative_data.requests.get")
    def test_get_series_error(self, mock_get):
        mock_get.side_effect = Exception("API down")
        c = FREDClient()
        result = c.get_series("DFF")
        assert isinstance(result, pd.Series)
        assert result.empty

    @patch("src.tools.alternative_data.requests.get")
    def test_get_multiple_series(self, mock_get):
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "observations": [
                {"date": "2024-01-01", "value": "5.0"},
            ]
        }
        mock_resp.raise_for_status = MagicMock()
        mock_get.return_value = mock_resp

        c = FREDClient()
        result = c.get_multiple_series(["DFF", "UNRATE"])
        assert isinstance(result, pd.DataFrame)


# ---------------------------------------------------------------------------
# OptionsFlowAnalyzer
# ---------------------------------------------------------------------------


class TestOptionsFlowAnalyzer:
    def test_static_methods_exist(self):
        assert callable(OptionsFlowAnalyzer.analyze_put_call_ratio)
        assert callable(OptionsFlowAnalyzer.get_max_pain)


# ---------------------------------------------------------------------------
# EarningsAnalyzer
# ---------------------------------------------------------------------------


class TestEarningsAnalyzer:
    def test_get_earnings_calendar_returns_list(self):
        result = EarningsAnalyzer.get_earnings_calendar()
        assert isinstance(result, list)
        assert len(result) == 14

    def test_get_earnings_calendar_with_dates(self):
        start = datetime(2024, 6, 1)
        end = datetime(2024, 6, 14)
        result = EarningsAnalyzer.get_earnings_calendar(start, end)
        assert len(result) == 14  # always 14 sample entries
        assert "tickers" in result[0]
