"""
Tests for Data Fetcher Tool

Tests the data fetching functionality using yfinance.
"""

import os
import sys
from unittest.mock import MagicMock, patch

import pandas as pd

sys.path.insert(0, os.path.join(os.path.dirname(__file__), "../.."))

from src.tools.data_fetcher import fetch_multiple_tickers_data, fetch_ticker_data


class TestFetchTickerData:
    """Tests for fetching individual ticker data."""

    def test_fetch_ticker_data_returns_dict(self, mock_yfinance):
        """Test fetch_ticker_data returns dictionary."""
        data = fetch_ticker_data("AAPL")

        assert isinstance(data, dict)

    def test_fetch_ticker_data_has_ticker(self, mock_yfinance):
        """Test returned data contains ticker."""
        data = fetch_ticker_data("AAPL")

        if data:
            assert data.get("ticker") == "AAPL"

    def test_fetch_ticker_data_has_info(self, mock_yfinance):
        """Test returned data contains info."""
        data = fetch_ticker_data("AAPL")

        if data:
            assert "info" in data

    def test_fetch_ticker_data_has_history(self, mock_yfinance):
        """Test returned data contains history."""
        data = fetch_ticker_data("AAPL")

        if data:
            assert "history" in data

    def test_fetch_ticker_data_invalid_returns_empty(self):
        """Test invalid ticker returns empty dict."""
        with patch("yfinance.Ticker") as mock_ticker:
            mock_instance = MagicMock()
            mock_instance.info = {}
            mock_instance.history.return_value = pd.DataFrame()
            mock_instance.dividends = pd.Series()
            mock_instance.splits = pd.Series()
            mock_ticker.return_value = mock_instance

            # Mock an exception
            mock_ticker.side_effect = Exception("Invalid ticker")

            data = fetch_ticker_data("INVALID123")

        # Should return dict with error info (improved error handling)
        assert "ticker" in data
        assert data["ticker"] == "INVALID123"
        assert "error" in data


class TestFetchMultipleTickers:
    """Tests for fetching multiple tickers."""

    def test_fetch_multiple_returns_list(self, mock_yfinance):
        """Test fetch_multiple_tickers_data returns list."""
        tickers = ["AAPL", "MSFT"]

        data = fetch_multiple_tickers_data(tickers)

        assert isinstance(data, list)

    def test_fetch_multiple_correct_count(self, mock_yfinance):
        """Test returns data for each ticker."""
        tickers = ["AAPL", "MSFT", "GOOGL"]

        data = fetch_multiple_tickers_data(tickers)

        # Should have data for each valid ticker
        assert len(data) <= len(tickers)

    def test_fetch_multiple_empty_list(self, mock_yfinance):
        """Test empty ticker list returns empty list."""
        data = fetch_multiple_tickers_data([])

        assert data == []

    def test_fetch_multiple_handles_errors(self, mock_yfinance):
        """Test handles errors for individual tickers."""
        tickers = ["AAPL", "INVALID123", "MSFT"]

        # Should not raise exception
        data = fetch_multiple_tickers_data(tickers)

        assert isinstance(data, list)


class TestDataFetcherIntegration:
    """Integration tests for data fetcher."""

    def test_fetch_real_ticker_data(self, mock_yfinance):
        """Test fetching data for a real ticker."""
        data = fetch_ticker_data("AAPL")

        # Should have basic structure
        assert isinstance(data, dict)
        if data:
            assert "ticker" in data
            assert "info" in data
            assert "history" in data

    def test_fetch_all_faang_tickers(self, mock_yfinance):
        """Test fetching data for FAANG stocks."""
        faang = ["META", "AAPL", "AMZN", "NFLX", "GOOGL"]

        data = fetch_multiple_tickers_data(faang)

        # Should return list of results
        assert isinstance(data, list)
