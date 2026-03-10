"""
Tests for CryptoService production wiring (Phase I.3)

Covers:
- CryptoService.get_asset() with mock fallback
- CryptoService.get_top_assets()
- CryptoService.get_market_overview()
- CryptoService.get_on_chain_metrics()
- CryptoService.get_portfolio_recommendations()
- Cache eviction
- Provider integration (mocked)
"""

from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

import pytest

from src.services.crypto_service import (
    MOCK_CRYPTO_DATA,
    MOCK_ON_CHAIN_DATA,
    CryptoAsset,
    CryptoCategory,
    CryptoHolding,
    CryptoNetwork,
    CryptoPortfolio,
    CryptoService,
)


@pytest.fixture
def service():
    return CryptoService()


class TestGetAssetMockFallback:
    """When providers fail, CryptoService should fall back to mock data."""

    @pytest.mark.asyncio
    async def test_fallback_to_mock(self, service):
        """If no live quote, mock data is returned for known symbols."""
        with patch.object(service, "_fetch_live_quote", return_value=None):
            asset = await service.get_asset("BTC")
            assert asset is not None
            assert asset.symbol == "BTC"
            assert asset.price_usd > 0

    @pytest.mark.asyncio
    async def test_unknown_symbol_returns_none(self, service):
        """Unknown symbol with no live data returns None."""
        with patch.object(service, "_fetch_live_quote", return_value=None):
            asset = await service.get_asset("ZZZZZ")
            assert asset is None

    @pytest.mark.asyncio
    async def test_cache_hit(self, service):
        """Second call for same symbol should come from cache."""
        with patch.object(service, "_fetch_live_quote", return_value=None):
            asset1 = await service.get_asset("ETH")
            asset2 = await service.get_asset("ETH")
            assert asset1 is asset2  # Same object from cache


class TestGetAssetLiveData:
    """When providers return data, CryptoService should build from live."""

    @pytest.mark.asyncio
    async def test_live_quote_used(self, service):
        """Live quote data should be used to build CryptoAsset."""
        mock_quote = {
            "price": 99000.0,
            "change_percent": 3.5,
            "volume": 30000000000.0,
            "info": {
                "marketCap": 1950000000000.0,
                "circulatingSupply": 19700000.0,
                "maxSupply": 21000000.0,
                "fiftyTwoWeekHigh": 109000.0,
                "shortName": "Bitcoin USD",
            },
        }
        with (
            patch.object(service, "_fetch_live_quote", return_value=mock_quote),
            patch.object(service, "_fetch_live_fundamentals", return_value=None),
        ):
            asset = await service.get_asset("BTC")
            assert asset is not None
            assert asset.price_usd == 99000.0
            assert asset.symbol == "BTC"
            assert asset.market_cap == 1950000000000.0
            assert asset.max_supply == 21000000.0

    @pytest.mark.asyncio
    async def test_live_quote_zero_price_falls_back(self, service):
        """If live quote has price=0, fall back to mock."""
        mock_quote = {"price": 0}
        with patch.object(service, "_fetch_live_quote", return_value=mock_quote):
            asset = await service.get_asset("ETH")
            assert asset is not None
            # Should be mock data price
            assert asset.price_usd == MOCK_CRYPTO_DATA["ETH"].price_usd


class TestGetTopAssets:
    """Test get_top_assets with mock fallback."""

    @pytest.mark.asyncio
    async def test_returns_sorted_by_market_cap(self, service):
        """Assets should be sorted by market cap descending."""
        with patch.object(service, "_fetch_live_quote", return_value=None):
            assets = await service.get_top_assets(limit=5)
            assert len(assets) >= 1
            # Sorted descending
            for i in range(len(assets) - 1):
                assert assets[i].market_cap >= assets[i + 1].market_cap

    @pytest.mark.asyncio
    async def test_filter_by_category(self, service):
        """Category filter should work."""
        with patch.object(service, "_fetch_live_quote", return_value=None):
            assets = await service.get_top_assets(category=CryptoCategory.DEFI)
            for a in assets:
                assert a.category == CryptoCategory.DEFI


class TestGetMarketOverview:
    """Test market overview."""

    @pytest.mark.asyncio
    async def test_overview_structure(self, service):
        """Overview should have expected keys."""
        with patch.object(service, "_fetch_live_quote", return_value=None):
            overview = await service.get_market_overview()
            assert "total_market_cap" in overview
            assert "btc_dominance" in overview
            assert "eth_dominance" in overview
            assert "top_gainers" in overview
            assert "top_losers" in overview
            assert "asset_count" in overview

    @pytest.mark.asyncio
    async def test_overview_values_reasonable(self, service):
        """Basic sanity checks on overview values."""
        with patch.object(service, "_fetch_live_quote", return_value=None):
            overview = await service.get_market_overview()
            assert overview["total_market_cap"] > 0
            assert 0 <= overview["btc_dominance"] <= 100


class TestOnChainMetrics:
    """Test on-chain metrics with mock fallback."""

    @pytest.mark.asyncio
    async def test_mock_fallback_btc(self, service):
        """BTC on-chain should fall back to mock data."""
        with patch("yfinance.Ticker", side_effect=Exception("no yfinance")):
            # Force yfinance import to fail
            metrics = await service.get_on_chain_metrics("BTC")
            assert metrics is not None
            assert metrics.symbol == "BTC"
            assert metrics.active_addresses_24h > 0

    @pytest.mark.asyncio
    async def test_mock_fallback_eth(self, service):
        """ETH on-chain should have staking_ratio."""
        metrics = MOCK_ON_CHAIN_DATA.get("ETH")
        assert metrics is not None
        assert metrics.staking_ratio > 0

    @pytest.mark.asyncio
    async def test_unknown_symbol_returns_none(self, service):
        """Unknown symbol with no yfinance data returns None."""
        with patch("yfinance.Ticker", side_effect=Exception("no data")):
            metrics = await service.get_on_chain_metrics("UNKNOWN")
            assert metrics is None


class TestPortfolioRecommendations:
    """Test portfolio recommendations."""

    def test_conservative_allocation(self, service):
        """Conservative should have BTC, ETH, USDC."""
        result = service.get_portfolio_recommendations("conservative", 10000.0)
        symbols = [r["symbol"] for r in result["recommendations"]]
        assert "BTC" in symbols
        assert "ETH" in symbols

    def test_aggressive_has_more_altcoins(self, service):
        """Aggressive should have more diverse allocation."""
        result = service.get_portfolio_recommendations("aggressive", 10000.0)
        assert len(result["recommendations"]) >= 6

    def test_amounts_sum_to_investment(self, service):
        """All recommended amounts should sum to investment amount."""
        result = service.get_portfolio_recommendations("moderate", 10000.0)
        total = sum(r["amount_usd"] for r in result["recommendations"])
        assert abs(total - 10000.0) < 1.0  # Allow rounding

    def test_notes_present(self, service):
        """Risk notes should be included."""
        result = service.get_portfolio_recommendations("moderate", 5000.0)
        assert len(result["notes"]) >= 1


class TestCacheEviction:
    """Test cache management."""

    @pytest.mark.asyncio
    async def test_cache_evicts_expired(self, service):
        """Expired entries should be evicted."""
        service._cache_max_size = 2

        # Manually insert expired entry
        expired_time = datetime.now(UTC) - timedelta(minutes=10)
        mock_asset = MOCK_CRYPTO_DATA["BTC"]
        service._price_cache["OLD"] = (mock_asset, expired_time)
        service._price_cache["OLD2"] = (mock_asset, expired_time)

        # Trigger eviction via _evict_cache_if_needed
        service._evict_cache_if_needed()

        # Expired entries should be gone
        assert "OLD" not in service._price_cache


class TestCryptoServiceIntegration:
    """Integration tests for CryptoService → DataProviderRouter path."""

    def test_fetch_live_quote_calls_router(self, service):
        """_fetch_live_quote should call DataProviderRouter.get_quote."""
        mock_router = MagicMock()
        mock_router.get_quote.return_value = {"price": 50000.0, "ticker": "BTC"}

        with patch("src.services.data_provider_router.get_data_router", return_value=mock_router):
            result = service._fetch_live_quote("BTC")
            mock_router.get_quote.assert_called_once_with("BTC", asset_class="crypto")
            assert result["price"] == 50000.0

    def test_fetch_live_quote_returns_none_on_error(self, service):
        """_fetch_live_quote returns None when router errors."""
        with patch(
            "src.services.data_provider_router.get_data_router",
            return_value=MagicMock(
                get_quote=MagicMock(return_value={"error": "All providers failed"})
            ),
        ):
            result = service._fetch_live_quote("BTC")
            assert result is None

    def test_fetch_live_fundamentals_calls_router(self, service):
        """_fetch_live_fundamentals should call get_fundamentals."""
        mock_router = MagicMock()
        mock_router.get_fundamentals.return_value = {"market_cap": 1_000_000_000_000}

        with patch("src.services.data_provider_router.get_data_router", return_value=mock_router):
            result = service._fetch_live_fundamentals("BTC")
            mock_router.get_fundamentals.assert_called_once_with("BTC", asset_class="crypto")
            assert result["market_cap"] == 1_000_000_000_000


class TestBuildAssetFromProvider:
    """Test _build_asset_from_provider with various provider responses."""

    def test_build_from_yfinance_response(self, service):
        """Build CryptoAsset from a typical yfinance response."""
        quote = {
            "price": 95000.0,
            "change_percent": 2.5,
            "volume": 25000000000.0,
            "info": {
                "shortName": "Bitcoin USD",
                "marketCap": 1870000000000.0,
                "circulatingSupply": 19700000.0,
                "maxSupply": 21000000.0,
                "fiftyTwoWeekHigh": 109000.0,
                "regularMarketChangePercent": 2.5,
            },
        }
        asset = service._build_asset_from_provider("BTC", quote)
        assert asset.symbol == "BTC"
        assert asset.price_usd == 95000.0
        assert asset.name == "Bitcoin"
        assert asset.network == CryptoNetwork.BITCOIN
        assert asset.category == CryptoCategory.LAYER_1
        assert asset.market_cap == 1870000000000.0
        assert asset.max_supply == 21000000.0
        assert asset.ath == 109000.0

    def test_build_from_polygon_response(self, service):
        """Build CryptoAsset from a Polygon-style response."""
        quote = {
            "price": 3500.0,
            "volume": 15000000000.0,
            "change_percent": 1.8,
        }
        fundamentals = {"market_cap": 420000000000.0}
        asset = service._build_asset_from_provider("ETH", quote, fundamentals)
        assert asset.symbol == "ETH"
        assert asset.price_usd == 3500.0
        assert asset.market_cap == 420000000000.0

    def test_build_unknown_symbol(self, service):
        """Unknown symbol should still produce a valid CryptoAsset."""
        quote = {"price": 1.5, "volume": 1000000}
        asset = service._build_asset_from_provider("NEWCOIN", quote)
        assert asset.symbol == "NEWCOIN"
        assert asset.price_usd == 1.5
        assert asset.network == CryptoNetwork.ETHEREUM  # default


class TestCryptoDataclasses:
    """Test CryptoAsset, CryptoHolding, CryptoPortfolio dataclasses."""

    def test_crypto_asset_fdv(self):
        asset = CryptoAsset(
            symbol="BTC",
            name="Bitcoin",
            network=CryptoNetwork.BITCOIN,
            category=CryptoCategory.LAYER_1,
            price_usd=100000.0,
            market_cap=1970000000000.0,
            volume_24h=30000000000.0,
            change_24h=2.0,
            change_7d=5.0,
            change_30d=10.0,
            circulating_supply=19700000.0,
            max_supply=21000000.0,
        )
        assert asset.fully_diluted_valuation == 100000.0 * 21000000.0

    def test_crypto_asset_no_max_supply(self):
        asset = CryptoAsset(
            symbol="ETH",
            name="Ethereum",
            network=CryptoNetwork.ETHEREUM,
            category=CryptoCategory.LAYER_1,
            price_usd=3500.0,
            market_cap=420000000000.0,
            volume_24h=15000000000.0,
            change_24h=1.5,
            change_7d=3.0,
            change_30d=-1.0,
            circulating_supply=120000000.0,
            max_supply=None,
        )
        assert asset.fully_diluted_valuation is None

    def test_crypto_asset_to_dict(self):
        mock_btc = MOCK_CRYPTO_DATA["BTC"]
        d = mock_btc.to_dict()
        assert d["symbol"] == "BTC"
        assert "price_usd" in d
        assert "market_cap" in d

    def test_crypto_holding_properties(self):
        holding = CryptoHolding(
            symbol="BTC",
            name="Bitcoin",
            quantity=0.5,
            average_cost=60000.0,
            current_price=95000.0,
            network=CryptoNetwork.BITCOIN,
        )
        assert holding.total_cost == 30000.0
        assert holding.current_value == 47500.0
        assert holding.unrealized_gain_loss == 17500.0
        assert holding.return_percent > 0

    def test_crypto_portfolio(self):
        portfolio = CryptoPortfolio(
            holdings=[
                CryptoHolding("BTC", "Bitcoin", 1.0, 50000.0, 95000.0, CryptoNetwork.BITCOIN),
                CryptoHolding("ETH", "Ethereum", 10.0, 2000.0, 3500.0, CryptoNetwork.ETHEREUM),
            ]
        )
        assert portfolio.total_value == 95000.0 + 35000.0
        assert len(portfolio.get_allocation()) == 2
