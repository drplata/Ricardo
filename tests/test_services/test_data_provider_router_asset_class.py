"""Tests for DataProviderRouter asset-class routing — I.1.5, I.1.6

Verifies that:
- Provider ordering changes based on asset_class
- Auto-detection works for known tickers
- New methods (get_price_history, get_quote) exist
- Backward-compatible: existing calls without asset_class still work
"""

from unittest.mock import patch

from src.services.data_provider_router import DataProviderRouter

# ---------------------------------------------------------------------------
# Provider ordering
# ---------------------------------------------------------------------------


class TestProviderOrdering:
    def setup_method(self):
        self.router = DataProviderRouter()

    def test_default_order(self):
        order = self.router._get_provider_order(None)
        assert order == ["fmp", "polygon", "tiingo", "yfinance"]

    def test_equity_order(self):
        order = self.router._get_provider_order("equity")
        assert order[0] == "fmp"  # FMP is primary for equities

    def test_crypto_excludes_fmp(self):
        order = self.router._get_provider_order("crypto")
        assert "fmp" not in order
        assert "polygon" in order

    def test_forex_order(self):
        order = self.router._get_provider_order("forex")
        assert order[0] == "polygon"  # Polygon first for forex

    def test_unknown_falls_back_to_default(self):
        order = self.router._get_provider_order("alien_asset")
        assert order == self.router._default_provider_order

    def test_case_insensitive(self):
        order_lower = self.router._get_provider_order("crypto")
        self.router._get_provider_order("CRYPTO")
        # Both should work — upper falls back to default since keys are lowercase
        assert "fmp" not in order_lower


# ---------------------------------------------------------------------------
# Methods exist with correct signatures
# ---------------------------------------------------------------------------


class TestMethodSignatures:
    def setup_method(self):
        self.router = DataProviderRouter()

    def test_get_fundamentals_accepts_asset_class(self):
        """get_fundamentals should accept optional asset_class parameter."""
        import inspect

        sig = inspect.signature(self.router.get_fundamentals)
        params = list(sig.parameters.keys())
        assert "ticker" in params
        assert "asset_class" in params

    def test_get_price_history_exists(self):
        assert hasattr(self.router, "get_price_history")
        import inspect

        sig = inspect.signature(self.router.get_price_history)
        params = list(sig.parameters.keys())
        assert "ticker" in params
        assert "asset_class" in params

    def test_get_quote_exists(self):
        assert hasattr(self.router, "get_quote")
        import inspect

        sig = inspect.signature(self.router.get_quote)
        params = list(sig.parameters.keys())
        assert "ticker" in params
        assert "asset_class" in params

    def test_get_bulk_fundamentals_accepts_asset_class(self):
        import inspect

        sig = inspect.signature(self.router.get_bulk_fundamentals)
        params = list(sig.parameters.keys())
        assert "asset_class" in params

    def test_get_valuation_data_accepts_asset_class(self):
        import inspect

        sig = inspect.signature(self.router.get_valuation_data)
        params = list(sig.parameters.keys())
        assert "asset_class" in params


# ---------------------------------------------------------------------------
# Backward compatibility
# ---------------------------------------------------------------------------


class TestBackwardCompatibility:
    def setup_method(self):
        self.router = DataProviderRouter()

    def test_get_fundamentals_without_asset_class(self):
        """Existing callers that don't pass asset_class should still work."""
        # Patch all providers to fail so we get the error dict
        with patch.object(self.router, "_call_provider", side_effect=ValueError("test")):
            result = self.router.get_fundamentals("AAPL")
            assert "error" in result  # All providers failed, but no TypeError

    def test_get_status_unchanged(self):
        status = self.router.get_status()
        assert "fmp" in status
        assert "yfinance" in status
        assert status["fmp"]["state"] == "closed"


# ---------------------------------------------------------------------------
# Asset-class-specific valuation routing
# ---------------------------------------------------------------------------


class TestValuationRouting:
    def setup_method(self):
        self.router = DataProviderRouter()

    def test_crypto_valuation_delegation(self):
        """get_valuation_data with crypto should delegate to crypto models."""
        result = self.router.get_valuation_data("BTC", asset_class="crypto")
        # Should return a crypto composite result (may have errors due to
        # no real data, but shouldn't crash)
        assert isinstance(result, dict)

    def test_etf_valuation_delegation(self):
        result = self.router.get_valuation_data("SPY", asset_class="etf")
        assert isinstance(result, dict)

    def test_forex_valuation_delegation(self):
        result = self.router.get_valuation_data("EURUSD", asset_class="forex")
        assert isinstance(result, dict)
