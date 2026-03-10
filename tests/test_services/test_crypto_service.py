"""
Crypto Service Tests

Comprehensive tests for:
- CryptoAsset dataclass and properties
- CryptoHolding computations
- CryptoPortfolio aggregation
- CryptoService methods (get_asset, get_top_assets, market overview, portfolio metrics)
- On-chain metrics
- Portfolio recommendations
"""

from datetime import datetime

import pytest

from src.services.crypto_service import (
    CryptoAsset,
    CryptoCategory,
    CryptoHolding,
    CryptoNetwork,
    CryptoPortfolio,
    CryptoService,
    OnChainMetrics,
    get_crypto_service,
)

# =============================================================================
# FIXTURES
# =============================================================================


@pytest.fixture
def service():
    svc = CryptoService()
    svc._price_cache.clear()
    return svc


@pytest.fixture
def btc_asset():
    return CryptoAsset(
        symbol="BTC",
        name="Bitcoin",
        network=CryptoNetwork.BITCOIN,
        category=CryptoCategory.LAYER_1,
        price_usd=67500.0,
        market_cap=1330000000000.0,
        volume_24h=28000000000.0,
        change_24h=2.5,
        change_7d=5.2,
        change_30d=-3.1,
        circulating_supply=19700000.0,
        max_supply=21000000.0,
        ath=73750.0,
        ath_date=datetime(2024, 3, 14),
        last_updated=datetime.now(),
    )


@pytest.fixture
def sample_holding():
    return CryptoHolding(
        symbol="BTC",
        name="Bitcoin",
        quantity=0.5,
        average_cost=60000.0,
        current_price=67500.0,
        network=CryptoNetwork.BITCOIN,
    )


@pytest.fixture
def sample_portfolio():
    holdings = [
        CryptoHolding(
            symbol="BTC",
            name="Bitcoin",
            quantity=0.5,
            average_cost=60000.0,
            current_price=67500.0,
            network=CryptoNetwork.BITCOIN,
        ),
        CryptoHolding(
            symbol="ETH",
            name="Ethereum",
            quantity=5.0,
            average_cost=3000.0,
            current_price=3450.0,
            network=CryptoNetwork.ETHEREUM,
        ),
    ]
    return CryptoPortfolio(holdings=holdings)


# =============================================================================
# CRYPTO ASSET TESTS
# =============================================================================


class TestCryptoAsset:
    """Test CryptoAsset dataclass and properties."""

    def test_fully_diluted_valuation(self, btc_asset):
        fdv = btc_asset.fully_diluted_valuation
        assert fdv is not None
        # 67500 × 21000000 = 1,417,500,000,000
        assert fdv == pytest.approx(67500.0 * 21000000.0, rel=1e-6)

    def test_fdv_none_without_max_supply(self):
        asset = CryptoAsset(
            symbol="ETH",
            name="Ethereum",
            network=CryptoNetwork.ETHEREUM,
            category=CryptoCategory.LAYER_1,
            price_usd=3450.0,
            market_cap=415e9,
            volume_24h=15e9,
            change_24h=3.2,
            change_7d=7.1,
            change_30d=1.5,
            circulating_supply=120e6,
            max_supply=None,
        )
        assert asset.fully_diluted_valuation is None

    def test_distance_from_ath(self, btc_asset):
        dist = btc_asset.distance_from_ath
        expected = ((73750 - 67500) / 73750) * 100
        assert dist == pytest.approx(expected, abs=0.1)

    def test_distance_from_ath_zero_ath(self):
        asset = CryptoAsset(
            symbol="X",
            name="X",
            network=CryptoNetwork.BITCOIN,
            category=CryptoCategory.LAYER_1,
            price_usd=100,
            market_cap=1e9,
            volume_24h=1e6,
            change_24h=0,
            change_7d=0,
            change_30d=0,
            circulating_supply=1e6,
            ath=0,
        )
        assert asset.distance_from_ath == 0.0

    def test_mcap_to_volume_ratio(self, btc_asset):
        ratio = btc_asset.mcap_to_volume_ratio
        expected = 1330000000000 / 28000000000
        assert ratio == pytest.approx(expected, rel=1e-6)

    def test_mcap_to_volume_ratio_zero_volume(self):
        asset = CryptoAsset(
            symbol="X",
            name="X",
            network=CryptoNetwork.BITCOIN,
            category=CryptoCategory.LAYER_1,
            price_usd=100,
            market_cap=1e9,
            volume_24h=0,
            change_24h=0,
            change_7d=0,
            change_30d=0,
            circulating_supply=1e6,
        )
        assert asset.mcap_to_volume_ratio == float("inf")

    def test_to_dict(self, btc_asset):
        d = btc_asset.to_dict()
        assert d["symbol"] == "BTC"
        assert d["name"] == "Bitcoin"
        assert d["network"] == "bitcoin"
        assert d["category"] == "layer_1"
        assert d["price_usd"] == 67500.0
        assert "market_cap" in d
        assert "volume_24h" in d
        assert "distance_from_ath" in d
        assert "fully_diluted_valuation" in d

    def test_to_dict_none_ath_date(self):
        asset = CryptoAsset(
            symbol="X",
            name="X",
            network=CryptoNetwork.BITCOIN,
            category=CryptoCategory.LAYER_1,
            price_usd=100,
            market_cap=1e9,
            volume_24h=1e6,
            change_24h=0,
            change_7d=0,
            change_30d=0,
            circulating_supply=1e6,
            ath_date=None,
        )
        d = asset.to_dict()
        assert d["ath_date"] is None


# =============================================================================
# CRYPTO HOLDING TESTS
# =============================================================================


class TestCryptoHolding:
    """Test CryptoHolding computations."""

    def test_total_cost(self, sample_holding):
        assert sample_holding.total_cost == pytest.approx(30000.0)

    def test_current_value(self, sample_holding):
        assert sample_holding.current_value == pytest.approx(33750.0)

    def test_unrealized_gain_loss(self, sample_holding):
        assert sample_holding.unrealized_gain_loss == pytest.approx(3750.0)

    def test_return_percent(self, sample_holding):
        expected = (3750.0 / 30000.0) * 100
        assert sample_holding.return_percent == pytest.approx(expected, abs=0.01)

    def test_return_percent_zero_cost(self):
        h = CryptoHolding(
            symbol="X",
            name="X",
            quantity=0,
            average_cost=0,
            current_price=100,
            network=CryptoNetwork.BITCOIN,
        )
        assert h.return_percent == 0.0

    def test_to_dict(self, sample_holding):
        d = sample_holding.to_dict()
        assert d["symbol"] == "BTC"
        assert d["quantity"] == 0.5
        assert "total_cost" in d
        assert "current_value" in d
        assert "unrealized_gain_loss" in d
        assert "return_percent" in d
        assert d["network"] == "bitcoin"

    def test_negative_return(self):
        h = CryptoHolding(
            symbol="BTC",
            name="Bitcoin",
            quantity=1.0,
            average_cost=70000.0,
            current_price=60000.0,
            network=CryptoNetwork.BITCOIN,
        )
        assert h.unrealized_gain_loss < 0
        assert h.return_percent < 0


# =============================================================================
# CRYPTO PORTFOLIO TESTS
# =============================================================================


class TestCryptoPortfolio:
    """Test CryptoPortfolio aggregation."""

    def test_total_value(self, sample_portfolio):
        # BTC: 0.5 × 67500 = 33750, ETH: 5 × 3450 = 17250
        assert sample_portfolio.total_value == pytest.approx(51_000, rel=0.01)

    def test_total_cost(self, sample_portfolio):
        # BTC: 0.5 × 60000 = 30000, ETH: 5 × 3000 = 15000
        assert sample_portfolio.total_cost == pytest.approx(45000.0)

    def test_total_gain_loss(self, sample_portfolio):
        assert sample_portfolio.total_gain_loss == pytest.approx(6000.0, rel=0.01)

    def test_total_return_percent(self, sample_portfolio):
        expected = (6000 / 45000) * 100
        assert sample_portfolio.total_return_percent == pytest.approx(expected, rel=0.01)

    def test_get_allocation(self, sample_portfolio):
        alloc = sample_portfolio.get_allocation()
        assert len(alloc) == 2
        # Sorted by value descending
        assert alloc[0]["symbol"] == "BTC"
        assert alloc[1]["symbol"] == "ETH"
        total_pct = sum(a["percentage"] for a in alloc)
        assert total_pct == pytest.approx(100.0, abs=0.1)

    def test_empty_portfolio(self):
        p = CryptoPortfolio()
        assert p.total_value == 0
        assert p.total_cost == 0
        assert p.total_return_percent == 0.0
        assert p.get_allocation() == []

    def test_to_dict(self, sample_portfolio):
        d = sample_portfolio.to_dict()
        assert "holdings" in d
        assert "total_value" in d
        assert "total_cost" in d
        assert "total_gain_loss" in d
        assert "allocation" in d


# =============================================================================
# ON-CHAIN METRICS TESTS
# =============================================================================


class TestOnChainMetrics:
    """Test OnChainMetrics dataclass."""

    def test_to_dict(self):
        m = OnChainMetrics(
            symbol="BTC",
            active_addresses_24h=950000,
            transaction_count_24h=350000,
            avg_transaction_value=15000.0,
            hash_rate=620.0,
            block_time_seconds=600,
            network_revenue_24h=15000000.0,
        )
        d = m.to_dict()
        assert d["symbol"] == "BTC"
        assert d["active_addresses_24h"] == 950000
        assert d["hash_rate"] == 620.0
        assert d["staking_ratio"] == 0.0  # default, PoW chain

    def test_eth_metrics_with_staking(self):
        m = OnChainMetrics(
            symbol="ETH",
            active_addresses_24h=550000,
            transaction_count_24h=1200000,
            total_value_locked=55e9,
            staking_ratio=0.27,
            gas_price_gwei=25.0,
        )
        d = m.to_dict()
        assert d["staking_ratio"] == 27.0  # Converted to %
        assert d["gas_price_gwei"] == 25.0
        assert d["total_value_locked"] == 55000000000.0


# =============================================================================
# CRYPTO SERVICE TESTS
# =============================================================================


class TestCryptoServiceGetAsset:
    """Test CryptoService.get_asset()."""

    @pytest.mark.asyncio
    async def test_get_known_asset(self, service):
        asset = await service.get_asset("BTC")
        assert asset is not None
        assert asset.symbol == "BTC"
        assert asset.name == "Bitcoin"

    @pytest.mark.asyncio
    async def test_get_unknown_asset(self, service):
        asset = await service.get_asset("XXXYZ")
        assert asset is None

    @pytest.mark.asyncio
    async def test_case_insensitive(self, service):
        asset = await service.get_asset("btc")
        assert asset is not None
        assert asset.symbol == "BTC"

    @pytest.mark.asyncio
    async def test_caching(self, service):
        a1 = await service.get_asset("BTC")
        a2 = await service.get_asset("BTC")
        assert a1 is a2  # Same cached object


class TestCryptoServiceGetAssets:
    """Test CryptoService.get_assets()."""

    @pytest.mark.asyncio
    async def test_get_multiple(self, service):
        assets = await service.get_assets(["BTC", "ETH", "SOL"])
        assert len(assets) == 3
        symbols = {a.symbol for a in assets}
        assert symbols == {"BTC", "ETH", "SOL"}

    @pytest.mark.asyncio
    async def test_get_with_unknown(self, service):
        assets = await service.get_assets(["BTC", "XXXYZ"])
        assert len(assets) == 1
        assert assets[0].symbol == "BTC"


class TestCryptoServiceTopAssets:
    """Test CryptoService.get_top_assets()."""

    @pytest.mark.asyncio
    async def test_top_assets_sorted_by_market_cap(self, service):
        assets = await service.get_top_assets(limit=5)
        assert len(assets) <= 5
        # Should be sorted descending by market cap
        for i in range(len(assets) - 1):
            assert assets[i].market_cap >= assets[i + 1].market_cap

    @pytest.mark.asyncio
    async def test_top_assets_filter_by_category(self, service):
        assets = await service.get_top_assets(category=CryptoCategory.LAYER_2)
        for asset in assets:
            assert asset.category == CryptoCategory.LAYER_2

    @pytest.mark.asyncio
    async def test_top_assets_limit(self, service):
        assets = await service.get_top_assets(limit=2)
        assert len(assets) <= 2


class TestCryptoServiceMarketOverview:
    """Test CryptoService.get_market_overview()."""

    @pytest.mark.asyncio
    async def test_market_overview_fields(self, service):
        overview = await service.get_market_overview()
        assert "total_market_cap" in overview
        assert "total_volume_24h" in overview
        assert "btc_dominance" in overview
        assert "eth_dominance" in overview
        assert "top_gainers" in overview
        assert "top_losers" in overview
        assert "asset_count" in overview

    @pytest.mark.asyncio
    async def test_market_overview_btc_dominance(self, service):
        overview = await service.get_market_overview()
        assert 0 < overview["btc_dominance"] < 100

    @pytest.mark.asyncio
    async def test_top_gainers_losers_populated(self, service):
        overview = await service.get_market_overview()
        assert len(overview["top_gainers"]) > 0
        assert len(overview["top_losers"]) > 0


class TestCryptoServicePortfolioMetrics:
    """Test CryptoService.calculate_portfolio_metrics()."""

    def test_portfolio_metrics(self, service, sample_portfolio):
        metrics = service.calculate_portfolio_metrics(sample_portfolio)
        assert metrics["total_value"] > 0
        assert metrics["total_cost"] > 0
        assert metrics["holding_count"] == 2
        assert "network_breakdown" in metrics
        assert "best_performer" in metrics
        assert "worst_performer" in metrics

    def test_empty_portfolio_metrics(self, service):
        empty = CryptoPortfolio()
        metrics = service.calculate_portfolio_metrics(empty)
        assert metrics["total_value"] == 0
        assert metrics["holding_count"] == 0


class TestCryptoServiceOnChain:
    """Test CryptoService.get_on_chain_metrics()."""

    @pytest.mark.asyncio
    async def test_btc_on_chain(self, service):
        metrics = await service.get_on_chain_metrics("BTC")
        assert metrics is not None
        assert metrics.symbol == "BTC"
        assert metrics.hash_rate is not None

    @pytest.mark.asyncio
    async def test_eth_on_chain(self, service):
        metrics = await service.get_on_chain_metrics("ETH")
        assert metrics is not None
        assert metrics.total_value_locked > 0
        assert metrics.staking_ratio > 0

    @pytest.mark.asyncio
    async def test_unknown_on_chain(self, service):
        metrics = await service.get_on_chain_metrics("XXXYZ")
        assert metrics is None


class TestCryptoServiceRecommendations:
    """Test CryptoService.get_portfolio_recommendations()."""

    def test_conservative(self, service):
        recs = service.get_portfolio_recommendations("conservative", 10000)
        assert recs["risk_tolerance"] == "conservative"
        assert recs["investment_amount"] == 10000
        assert len(recs["recommendations"]) > 0
        # Conservative should have BTC and ETH heavy
        symbols = {r["symbol"] for r in recs["recommendations"]}
        assert "BTC" in symbols
        assert "ETH" in symbols

    def test_aggressive(self, service):
        recs = service.get_portfolio_recommendations("aggressive", 10000)
        assert len(recs["recommendations"]) >= 5  # More diversified

    def test_allocations_sum_to_100(self, service):
        recs = service.get_portfolio_recommendations("moderate", 10000)
        total_pct = sum(r["allocation_percent"] for r in recs["recommendations"])
        assert total_pct == pytest.approx(100.0, abs=0.1)

    def test_amounts_sum_to_investment(self, service):
        recs = service.get_portfolio_recommendations("moderate", 10000)
        total_amount = sum(r["amount_usd"] for r in recs["recommendations"])
        assert total_amount == pytest.approx(10000.0, abs=1)

    def test_recommendation_fields(self, service):
        recs = service.get_portfolio_recommendations("moderate", 5000)
        for r in recs["recommendations"]:
            assert "symbol" in r
            assert "name" in r
            assert "allocation_percent" in r
            assert "amount_usd" in r
            assert "quantity" in r
            assert "current_price" in r

    def test_notes_present(self, service):
        recs = service.get_portfolio_recommendations("moderate", 10000)
        assert len(recs["notes"]) > 0


# =============================================================================
# SINGLETON TEST
# =============================================================================


class TestCryptoSingleton:
    def test_singleton_returns_same_instance(self):
        s1 = get_crypto_service()
        s2 = get_crypto_service()
        assert s1 is s2

    def test_singleton_is_crypto_service(self):
        s = get_crypto_service()
        assert isinstance(s, CryptoService)
