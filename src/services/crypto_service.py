"""
Cryptocurrency Service

Support for cryptocurrency assets, pricing, metrics, and portfolio integration.

Data pipeline:
    CryptoService  →  DataProviderRouter (asset_class="crypto")
                       ├─ Polygon (X:BTCUSD)
                       ├─ Tiingo  (btcusd)
                       └─ yfinance (BTC-USD)

    Falls back to MOCK_CRYPTO_DATA when all providers fail.
"""

from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import Enum
from typing import Any

from src.utils.logger import get_logger

logger = get_logger(__name__)


class CryptoNetwork(Enum):
    """Blockchain networks."""

    BITCOIN = "bitcoin"
    ETHEREUM = "ethereum"
    SOLANA = "solana"
    POLYGON = "polygon"
    AVALANCHE = "avalanche"
    BNB = "bnb"
    CARDANO = "cardano"
    ARBITRUM = "arbitrum"
    OPTIMISM = "optimism"
    BASE = "base"


class CryptoCategory(Enum):
    """Cryptocurrency categories."""

    LAYER_1 = "layer_1"
    LAYER_2 = "layer_2"
    DEFI = "defi"
    NFT = "nft"
    GAMING = "gaming"
    STABLECOIN = "stablecoin"
    MEME = "meme"
    AI = "ai"
    INFRASTRUCTURE = "infrastructure"
    EXCHANGE = "exchange"


@dataclass
class CryptoAsset:
    """
    Represents a cryptocurrency asset.
    """

    symbol: str
    name: str
    network: CryptoNetwork
    category: CryptoCategory
    price_usd: float
    market_cap: float
    volume_24h: float
    change_24h: float
    change_7d: float
    change_30d: float
    circulating_supply: float
    max_supply: float | None = None
    ath: float = 0.0
    ath_date: datetime | None = None
    atl: float = 0.0
    atl_date: datetime | None = None
    last_updated: datetime | None = None

    @property
    def fully_diluted_valuation(self) -> float | None:
        """Fully diluted market cap if max supply known."""
        if self.max_supply:
            return self.price_usd * self.max_supply
        return None

    @property
    def distance_from_ath(self) -> float:
        """Percentage below all-time high."""
        if self.ath > 0:
            return ((self.ath - self.price_usd) / self.ath) * 100
        return 0.0

    @property
    def mcap_to_volume_ratio(self) -> float:
        """Market cap to 24h volume ratio (liquidity indicator)."""
        if self.volume_24h > 0:
            return self.market_cap / self.volume_24h
        return float("inf")

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "name": self.name,
            "network": self.network.value,
            "category": self.category.value,
            "price_usd": round(self.price_usd, 8),
            "market_cap": round(self.market_cap, 2),
            "volume_24h": round(self.volume_24h, 2),
            "change_24h": round(self.change_24h, 2),
            "change_7d": round(self.change_7d, 2),
            "change_30d": round(self.change_30d, 2),
            "circulating_supply": self.circulating_supply,
            "max_supply": self.max_supply,
            "ath": round(self.ath, 8),
            "ath_date": self.ath_date.isoformat() if self.ath_date else None,
            "distance_from_ath": round(self.distance_from_ath, 2),
            "mcap_to_volume_ratio": round(self.mcap_to_volume_ratio, 2)
            if self.mcap_to_volume_ratio != float("inf")
            else None,
            "fully_diluted_valuation": round(self.fully_diluted_valuation, 2)
            if self.fully_diluted_valuation
            else None,
            "last_updated": self.last_updated.isoformat() if self.last_updated else None,
        }


@dataclass
class CryptoHolding:
    """
    A cryptocurrency holding in a portfolio.
    """

    symbol: str
    name: str
    quantity: float
    average_cost: float
    current_price: float
    network: CryptoNetwork
    wallet_address: str | None = None

    @property
    def total_cost(self) -> float:
        return self.quantity * self.average_cost

    @property
    def current_value(self) -> float:
        return self.quantity * self.current_price

    @property
    def unrealized_gain_loss(self) -> float:
        return self.current_value - self.total_cost

    @property
    def return_percent(self) -> float:
        if self.total_cost > 0:
            return (self.unrealized_gain_loss / self.total_cost) * 100
        return 0.0

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "name": self.name,
            "quantity": self.quantity,
            "average_cost": round(self.average_cost, 8),
            "current_price": round(self.current_price, 8),
            "total_cost": round(self.total_cost, 2),
            "current_value": round(self.current_value, 2),
            "unrealized_gain_loss": round(self.unrealized_gain_loss, 2),
            "return_percent": round(self.return_percent, 2),
            "network": self.network.value,
            "wallet_address": self.wallet_address,
        }


@dataclass
class CryptoPortfolio:
    """
    A cryptocurrency portfolio.
    """

    holdings: list[CryptoHolding] = field(default_factory=list)

    @property
    def total_value(self) -> float:
        return sum(h.current_value for h in self.holdings)

    @property
    def total_cost(self) -> float:
        return sum(h.total_cost for h in self.holdings)

    @property
    def total_gain_loss(self) -> float:
        return self.total_value - self.total_cost

    @property
    def total_return_percent(self) -> float:
        if self.total_cost > 0:
            return (self.total_gain_loss / self.total_cost) * 100
        return 0.0

    def get_allocation(self) -> list[dict]:
        """Get allocation breakdown."""
        if self.total_value == 0:
            return []

        return [
            {
                "symbol": h.symbol,
                "name": h.name,
                "value": round(h.current_value, 2),
                "percentage": round((h.current_value / self.total_value) * 100, 2),
            }
            for h in sorted(self.holdings, key=lambda x: x.current_value, reverse=True)
        ]

    def to_dict(self) -> dict:
        return {
            "holdings": [h.to_dict() for h in self.holdings],
            "total_value": round(self.total_value, 2),
            "total_cost": round(self.total_cost, 2),
            "total_gain_loss": round(self.total_gain_loss, 2),
            "total_return_percent": round(self.total_return_percent, 2),
            "allocation": self.get_allocation(),
        }


@dataclass
class OnChainMetrics:
    """
    On-chain metrics for a cryptocurrency.
    """

    symbol: str
    active_addresses_24h: int = 0
    transaction_count_24h: int = 0
    avg_transaction_value: float = 0.0
    total_value_locked: float = 0.0  # For DeFi protocols
    staking_ratio: float = 0.0  # For PoS chains
    hash_rate: float | None = None  # For PoW chains
    block_time_seconds: float = 0.0
    gas_price_gwei: float | None = None  # For Ethereum-based
    network_revenue_24h: float = 0.0

    def to_dict(self) -> dict:
        return {
            "symbol": self.symbol,
            "active_addresses_24h": self.active_addresses_24h,
            "transaction_count_24h": self.transaction_count_24h,
            "avg_transaction_value": round(self.avg_transaction_value, 2),
            "total_value_locked": round(self.total_value_locked, 2),
            "staking_ratio": round(self.staking_ratio * 100, 2),
            "hash_rate": self.hash_rate,
            "block_time_seconds": round(self.block_time_seconds, 2),
            "gas_price_gwei": round(self.gas_price_gwei, 2) if self.gas_price_gwei else None,
            "network_revenue_24h": round(self.network_revenue_24h, 2),
        }


# =============================================================================
# MOCK DATA (Replace with real API integration)
# =============================================================================

MOCK_CRYPTO_DATA = {
    "BTC": CryptoAsset(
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
        last_updated=datetime.now(UTC),
    ),
    "ETH": CryptoAsset(
        symbol="ETH",
        name="Ethereum",
        network=CryptoNetwork.ETHEREUM,
        category=CryptoCategory.LAYER_1,
        price_usd=3450.0,
        market_cap=415000000000.0,
        volume_24h=15000000000.0,
        change_24h=3.2,
        change_7d=7.1,
        change_30d=1.5,
        circulating_supply=120000000.0,
        max_supply=None,
        ath=4891.0,
        ath_date=datetime(2021, 11, 16),
        last_updated=datetime.now(UTC),
    ),
    "SOL": CryptoAsset(
        symbol="SOL",
        name="Solana",
        network=CryptoNetwork.SOLANA,
        category=CryptoCategory.LAYER_1,
        price_usd=175.0,
        market_cap=81000000000.0,
        volume_24h=3500000000.0,
        change_24h=4.1,
        change_7d=12.3,
        change_30d=25.0,
        circulating_supply=463000000.0,
        max_supply=None,
        ath=260.0,
        ath_date=datetime(2021, 11, 6),
        last_updated=datetime.now(UTC),
    ),
    "LINK": CryptoAsset(
        symbol="LINK",
        name="Chainlink",
        network=CryptoNetwork.ETHEREUM,
        category=CryptoCategory.INFRASTRUCTURE,
        price_usd=18.5,
        market_cap=11000000000.0,
        volume_24h=650000000.0,
        change_24h=1.8,
        change_7d=3.5,
        change_30d=-5.2,
        circulating_supply=600000000.0,
        max_supply=1000000000.0,
        ath=52.88,
        ath_date=datetime(2021, 5, 10),
        last_updated=datetime.now(UTC),
    ),
    "AVAX": CryptoAsset(
        symbol="AVAX",
        name="Avalanche",
        network=CryptoNetwork.AVALANCHE,
        category=CryptoCategory.LAYER_1,
        price_usd=38.0,
        market_cap=15000000000.0,
        volume_24h=450000000.0,
        change_24h=2.1,
        change_7d=8.5,
        change_30d=12.0,
        circulating_supply=394000000.0,
        max_supply=720000000.0,
        ath=146.22,
        ath_date=datetime(2021, 11, 21),
        last_updated=datetime.now(UTC),
    ),
    "MATIC": CryptoAsset(
        symbol="MATIC",
        name="Polygon",
        network=CryptoNetwork.POLYGON,
        category=CryptoCategory.LAYER_2,
        price_usd=0.58,
        market_cap=5400000000.0,
        volume_24h=280000000.0,
        change_24h=1.5,
        change_7d=4.2,
        change_30d=-2.1,
        circulating_supply=9300000000.0,
        max_supply=10000000000.0,
        ath=2.92,
        ath_date=datetime(2021, 12, 27),
        last_updated=datetime.now(UTC),
    ),
    "UNI": CryptoAsset(
        symbol="UNI",
        name="Uniswap",
        network=CryptoNetwork.ETHEREUM,
        category=CryptoCategory.DEFI,
        price_usd=11.5,
        market_cap=6900000000.0,
        volume_24h=180000000.0,
        change_24h=2.8,
        change_7d=6.1,
        change_30d=15.0,
        circulating_supply=600000000.0,
        max_supply=1000000000.0,
        ath=44.97,
        ath_date=datetime(2021, 5, 3),
        last_updated=datetime.now(UTC),
    ),
    "AAVE": CryptoAsset(
        symbol="AAVE",
        name="Aave",
        network=CryptoNetwork.ETHEREUM,
        category=CryptoCategory.DEFI,
        price_usd=145.0,
        market_cap=2100000000.0,
        volume_24h=95000000.0,
        change_24h=3.5,
        change_7d=8.2,
        change_30d=20.0,
        circulating_supply=15000000.0,
        max_supply=16000000.0,
        ath=666.86,
        ath_date=datetime(2021, 5, 18),
        last_updated=datetime.now(UTC),
    ),
    "USDC": CryptoAsset(
        symbol="USDC",
        name="USD Coin",
        network=CryptoNetwork.ETHEREUM,
        category=CryptoCategory.STABLECOIN,
        price_usd=1.0,
        market_cap=33000000000.0,
        volume_24h=5500000000.0,
        change_24h=0.0,
        change_7d=0.0,
        change_30d=0.0,
        circulating_supply=33000000000.0,
        max_supply=None,
        ath=1.0,
        last_updated=datetime.now(UTC),
    ),
    "ARB": CryptoAsset(
        symbol="ARB",
        name="Arbitrum",
        network=CryptoNetwork.ARBITRUM,
        category=CryptoCategory.LAYER_2,
        price_usd=1.05,
        market_cap=3500000000.0,
        volume_24h=250000000.0,
        change_24h=2.0,
        change_7d=5.5,
        change_30d=8.0,
        circulating_supply=3350000000.0,
        max_supply=10000000000.0,
        ath=2.40,
        ath_date=datetime(2024, 1, 12),
        last_updated=datetime.now(UTC),
    ),
}


class CryptoService:
    """
    Service for cryptocurrency data and portfolio management.

    Fetches live data from DataProviderRouter (Polygon → Tiingo → yfinance)
    and falls back to MOCK_CRYPTO_DATA when all providers fail.
    """

    def __init__(self):
        self._price_cache: dict[str, tuple[CryptoAsset, datetime]] = {}
        self._cache_ttl = timedelta(minutes=5)
        self._cache_max_size = 200

    # -----------------------------------------------------------------
    # Internal: provider-backed fetch
    # -----------------------------------------------------------------

    def _fetch_live_quote(self, symbol: str) -> dict[str, Any] | None:
        """
        Fetch a live crypto quote via DataProviderRouter.

        Returns a raw dict with at least ``price`` or returns *None*
        if all providers fail.
        """
        try:
            from src.services.data_provider_router import get_data_router

            router = get_data_router()
            data = router.get_quote(symbol, asset_class="crypto")
            if data and not data.get("error"):
                return data
        except Exception as e:
            logger.debug("Live crypto quote failed for %s: %s", symbol, e)
        return None

    def _fetch_live_fundamentals(self, symbol: str) -> dict[str, Any] | None:
        """Fetch fundamentals (market cap, volume, etc.) from providers."""
        try:
            from src.services.data_provider_router import get_data_router

            router = get_data_router()
            data = router.get_fundamentals(symbol, asset_class="crypto")
            if data and not data.get("error"):
                return data
        except Exception as e:
            logger.debug("Live crypto fundamentals failed for %s: %s", symbol, e)
        return None

    def _build_asset_from_provider(
        self, symbol: str, quote: dict[str, Any], fundamentals: dict[str, Any] | None = None
    ) -> CryptoAsset:
        """
        Construct a CryptoAsset from live provider data.

        Missing fields get sensible defaults.
        """
        from src.services.crypto_ticker import CRYPTO_METADATA

        meta = CRYPTO_METADATA.get(symbol.upper(), {})
        network_str = meta.get("network", "ethereum")
        category_str = meta.get("category", "layer_1")

        try:
            network = CryptoNetwork(network_str)
        except ValueError:
            network = CryptoNetwork.ETHEREUM

        try:
            category = CryptoCategory(category_str)
        except ValueError:
            category = CryptoCategory.LAYER_1

        price = float(quote.get("price", 0))
        fund = fundamentals or {}

        # Try to extract market cap from fundamentals or yfinance info
        market_cap = float(fund.get("market_cap", 0) or fund.get("marketCap", 0) or 0)
        volume_24h = float(
            quote.get("volume", 0) or fund.get("volume", 0) or fund.get("volume24h", 0) or 0
        )

        # yfinance puts extra info in a nested dict
        yf_info = quote.get("info", {})
        if not market_cap and yf_info:
            market_cap = float(yf_info.get("marketCap", 0) or 0)
        if not volume_24h and yf_info:
            volume_24h = float(yf_info.get("volume24Hr", 0) or yf_info.get("volume", 0) or 0)

        circulating = float(
            yf_info.get("circulatingSupply", 0)
            or fund.get("circulating_supply", 0)
            or (market_cap / price if price > 0 else 0)
        )
        max_supply = yf_info.get("maxSupply") or fund.get("max_supply")
        max_supply = float(max_supply) if max_supply else None

        # Change metrics — yfinance has regularMarketChangePercent
        change_24h = float(quote.get("change_percent", 0) or 0)
        if not change_24h and yf_info:
            change_24h = float(yf_info.get("regularMarketChangePercent", 0) or 0)

        # ATH
        ath = float(yf_info.get("fiftyTwoWeekHigh", 0) or 0)

        return CryptoAsset(
            symbol=symbol.upper(),
            name=meta.get("name", yf_info.get("shortName", symbol.upper())),
            network=network,
            category=category,
            price_usd=price,
            market_cap=market_cap,
            volume_24h=volume_24h,
            change_24h=change_24h,
            change_7d=0.0,  # Requires separate historical calc
            change_30d=0.0,
            circulating_supply=circulating,
            max_supply=max_supply,
            ath=ath,
            last_updated=datetime.now(UTC),
        )

    # -----------------------------------------------------------------
    # Public API
    # -----------------------------------------------------------------

    async def get_asset(self, symbol: str) -> CryptoAsset | None:
        """
        Get cryptocurrency asset data.

        Tries live providers first, falls back to mock data.

        Args:
            symbol: Cryptocurrency symbol (e.g., "BTC", "ETH")

        Returns:
            CryptoAsset or None if not found
        """
        symbol = symbol.upper()

        # Check cache
        if symbol in self._price_cache:
            asset, cached_at = self._price_cache[symbol]
            if datetime.now(UTC) - cached_at < self._cache_ttl:
                return asset

        # Try live data
        asset: CryptoAsset | None = None
        quote = self._fetch_live_quote(symbol)
        if quote and quote.get("price"):
            fundamentals = self._fetch_live_fundamentals(symbol)
            try:
                asset = self._build_asset_from_provider(symbol, quote, fundamentals)
                logger.info("Fetched live crypto data for %s (price=%.2f)", symbol, asset.price_usd)
            except Exception as e:
                logger.warning("Failed to build CryptoAsset from live data for %s: %s", symbol, e)
                asset = None

        # Fallback to mock data
        if asset is None:
            asset = MOCK_CRYPTO_DATA.get(symbol)
            if asset:
                logger.debug("Using mock data for crypto %s", symbol)

        if asset:
            self._evict_cache_if_needed()
            self._price_cache[symbol] = (asset, datetime.now(UTC))

        return asset

    async def get_assets(self, symbols: list[str]) -> list[CryptoAsset]:
        """Get multiple cryptocurrency assets."""
        assets = []
        for symbol in symbols:
            asset = await self.get_asset(symbol)
            if asset:
                assets.append(asset)
        return assets

    async def get_top_assets(
        self,
        limit: int = 20,
        category: CryptoCategory | None = None,
    ) -> list[CryptoAsset]:
        """
        Get top cryptocurrencies by market cap.

        Fetches live data for known symbols; falls back to mock for any
        that fail.

        Args:
            limit: Number of assets to return
            category: Filter by category (optional)

        Returns:
            List of CryptoAsset sorted by market cap
        """
        from src.services.crypto_ticker import CRYPTO_METADATA

        # Build from live + mock
        all_symbols = list(CRYPTO_METADATA.keys())
        assets: list[CryptoAsset] = []
        seen: set[str] = set()

        for symbol in all_symbols:
            asset = await self.get_asset(symbol)
            if asset and asset.symbol not in seen:
                assets.append(asset)
                seen.add(asset.symbol)

        # Also include any mock assets not in CRYPTO_METADATA
        for sym, mock_asset in MOCK_CRYPTO_DATA.items():
            if sym not in seen:
                assets.append(mock_asset)
                seen.add(sym)

        if category:
            assets = [a for a in assets if a.category == category]

        # Sort by market cap descending
        assets.sort(key=lambda x: x.market_cap, reverse=True)

        return assets[:limit]

    async def get_market_overview(self) -> dict:
        """
        Get cryptocurrency market overview.

        Returns market stats including total cap, dominance, trending.
        """
        # Fetch top assets to get real data
        assets = await self.get_top_assets(limit=50)
        if not assets:
            assets = list(MOCK_CRYPTO_DATA.values())

        total_market_cap = sum(
            a.market_cap for a in assets if a.category != CryptoCategory.STABLECOIN
        )
        total_volume_24h = sum(a.volume_24h for a in assets)

        # Bitcoin dominance
        btc = next((a for a in assets if a.symbol == "BTC"), None)
        btc_dominance = (btc.market_cap / total_market_cap * 100) if btc and total_market_cap else 0

        # Ethereum dominance
        eth = next((a for a in assets if a.symbol == "ETH"), None)
        eth_dominance = (eth.market_cap / total_market_cap * 100) if eth and total_market_cap else 0

        # Top gainers/losers (exclude stablecoins)
        non_stable = [a for a in assets if a.category != CryptoCategory.STABLECOIN]
        sorted_by_change = sorted(non_stable, key=lambda x: x.change_24h, reverse=True)
        top_gainers = [
            {"symbol": a.symbol, "name": a.name, "change_24h": a.change_24h}
            for a in sorted_by_change[:3]
        ]
        top_losers = [
            {"symbol": a.symbol, "name": a.name, "change_24h": a.change_24h}
            for a in sorted_by_change[-3:]
        ]

        return {
            "total_market_cap": round(total_market_cap, 2),
            "total_volume_24h": round(total_volume_24h, 2),
            "btc_dominance": round(btc_dominance, 2),
            "eth_dominance": round(eth_dominance, 2),
            "top_gainers": top_gainers,
            "top_losers": top_losers,
            "asset_count": len(non_stable),
        }

    def calculate_portfolio_metrics(self, portfolio: CryptoPortfolio) -> dict:
        """
        Calculate portfolio metrics and analytics.

        Args:
            portfolio: CryptoPortfolio object

        Returns:
            Portfolio metrics dictionary
        """
        if not portfolio.holdings:
            return {
                "total_value": 0,
                "total_cost": 0,
                "total_gain_loss": 0,
                "total_return_percent": 0,
                "holding_count": 0,
            }

        # Category breakdown
        _category_values: dict[str, float] = {}
        network_values: dict[str, float] = {}

        for holding in portfolio.holdings:
            cat = holding.network.value
            network_values[cat] = network_values.get(cat, 0) + holding.current_value

        # Best/worst performers
        sorted_holdings = sorted(
            portfolio.holdings,
            key=lambda x: x.return_percent,
            reverse=True,
        )

        return {
            "total_value": round(portfolio.total_value, 2),
            "total_cost": round(portfolio.total_cost, 2),
            "total_gain_loss": round(portfolio.total_gain_loss, 2),
            "total_return_percent": round(portfolio.total_return_percent, 2),
            "holding_count": len(portfolio.holdings),
            "network_breakdown": {
                k: round(v / portfolio.total_value * 100, 2) for k, v in network_values.items()
            }
            if portfolio.total_value > 0
            else {},
            "best_performer": {
                "symbol": sorted_holdings[0].symbol,
                "return_percent": round(sorted_holdings[0].return_percent, 2),
            }
            if sorted_holdings
            else None,
            "worst_performer": {
                "symbol": sorted_holdings[-1].symbol,
                "return_percent": round(sorted_holdings[-1].return_percent, 2),
            }
            if sorted_holdings
            else None,
        }

    async def get_on_chain_metrics(self, symbol: str) -> OnChainMetrics | None:
        """
        Get on-chain metrics for a cryptocurrency.

        Attempts to pull data from yfinance / provider metadata,
        falls back to mock on-chain data.
        """
        symbol = symbol.upper()

        # Try to build partial on-chain data from yfinance info
        metrics: OnChainMetrics | None = None
        try:
            import yfinance as yf

            from src.services.crypto_ticker import to_yfinance

            ticker_str = to_yfinance(symbol)
            stock = yf.Ticker(ticker_str)
            info = stock.info or {}

            # yfinance exposes some useful metadata
            volume = float(info.get("volume24Hr", 0) or info.get("volume", 0) or 0)
            price = float(info.get("regularMarketPrice", 0) or 0)

            if volume > 0 and price > 0:
                avg_tx_value = volume / max(1, volume / (price * 100))  # rough estimate

                # Start from mock data if available, overlay live fields
                mock = MOCK_ON_CHAIN_DATA.get(symbol)
                metrics = OnChainMetrics(
                    symbol=symbol,
                    active_addresses_24h=mock.active_addresses_24h if mock else 0,
                    transaction_count_24h=int(volume / max(price, 1)),
                    avg_transaction_value=round(avg_tx_value, 2),
                    hash_rate=mock.hash_rate if mock else None,
                    block_time_seconds=mock.block_time_seconds if mock else 0.0,
                    total_value_locked=mock.total_value_locked if mock else 0.0,
                    staking_ratio=mock.staking_ratio if mock else 0.0,
                    gas_price_gwei=mock.gas_price_gwei if mock else None,
                    network_revenue_24h=mock.network_revenue_24h if mock else 0.0,
                )
                logger.debug("Built partial on-chain metrics for %s from yfinance", symbol)
        except Exception as e:
            logger.debug("yfinance on-chain fetch failed for %s: %s", symbol, e)

        # Fall back to mock on-chain data for well-known assets
        if metrics is None:
            metrics = MOCK_ON_CHAIN_DATA.get(symbol)

        return metrics

    def get_portfolio_recommendations(
        self,
        risk_tolerance: str,
        investment_amount: float,
    ) -> dict:
        """
        Get crypto portfolio allocation recommendations.

        Uses live prices when available, falls back to mock.

        Args:
            risk_tolerance: "conservative", "moderate", or "aggressive"
            investment_amount: Amount to invest

        Returns:
            Recommended allocation
        """
        allocations = {
            "conservative": {
                "BTC": 0.60,
                "ETH": 0.30,
                "USDC": 0.10,
            },
            "moderate": {
                "BTC": 0.45,
                "ETH": 0.30,
                "SOL": 0.10,
                "LINK": 0.05,
                "AVAX": 0.05,
                "USDC": 0.05,
            },
            "aggressive": {
                "BTC": 0.30,
                "ETH": 0.25,
                "SOL": 0.15,
                "LINK": 0.10,
                "ARB": 0.05,
                "UNI": 0.05,
                "AAVE": 0.05,
                "AVAX": 0.05,
            },
        }

        allocation = allocations.get(risk_tolerance, allocations["moderate"])

        recommendations = []
        for symbol, weight in allocation.items():
            # Try cache (populated by recent get_asset calls) then mock
            price: float = 0
            name: str = symbol

            if symbol in self._price_cache:
                cached_asset, _ = self._price_cache[symbol]
                price = cached_asset.price_usd
                name = cached_asset.name
            else:
                # Quick live quote attempt
                quote = self._fetch_live_quote(symbol)
                if quote and quote.get("price"):
                    price = float(quote["price"])
                    from src.services.crypto_ticker import CRYPTO_METADATA

                    name = CRYPTO_METADATA.get(symbol, {}).get("name", symbol)

            # Fallback to mock
            if price <= 0:
                mock = MOCK_CRYPTO_DATA.get(symbol)
                if mock:
                    price = mock.price_usd
                    name = mock.name

            if price > 0:
                amount = investment_amount * weight
                quantity = amount / price
                recommendations.append(
                    {
                        "symbol": symbol,
                        "name": name,
                        "allocation_percent": weight * 100,
                        "amount_usd": round(amount, 2),
                        "quantity": round(quantity, 8),
                        "current_price": round(price, 8),
                    }
                )

        return {
            "risk_tolerance": risk_tolerance,
            "investment_amount": investment_amount,
            "recommendations": recommendations,
            "notes": [
                "This is not financial advice.",
                "Cryptocurrency investments are highly volatile.",
                "Consider dollar-cost averaging for large investments.",
                "Keep a portion in stablecoins for flexibility.",
            ],
        }

    # -----------------------------------------------------------------
    # Cache management
    # -----------------------------------------------------------------

    def _evict_cache_if_needed(self) -> None:
        """Evict expired entries and enforce max cache size."""
        now = datetime.now(UTC)
        if len(self._price_cache) >= self._cache_max_size:
            expired = [k for k, (_, t) in self._price_cache.items() if now - t >= self._cache_ttl]
            for k in expired:
                del self._price_cache[k]
            if len(self._price_cache) >= self._cache_max_size:
                oldest = sorted(self._price_cache, key=lambda k: self._price_cache[k][1])
                for k in oldest[: len(oldest) // 5 or 1]:
                    del self._price_cache[k]

    async def get_price_history(
        self,
        symbol: str,
        period: str = "1y",
        interval: str = "1d",
    ) -> dict[str, Any]:
        """
        Get historical price data for a cryptocurrency.

        Delegates to DataProviderRouter.get_price_history().
        """
        try:
            from src.services.data_provider_router import get_data_router

            router = get_data_router()
            return router.get_price_history(
                symbol, period=period, interval=interval, asset_class="crypto"
            )
        except Exception as e:
            logger.warning("Price history failed for %s: %s", symbol, e)
            return {"ticker": symbol, "error": str(e)}


# =============================================================================
# MOCK ON-CHAIN DATA (fallback for I.3.2)
# =============================================================================

MOCK_ON_CHAIN_DATA: dict[str, OnChainMetrics] = {
    "BTC": OnChainMetrics(
        symbol="BTC",
        active_addresses_24h=950000,
        transaction_count_24h=350000,
        avg_transaction_value=15000.0,
        hash_rate=620.0,
        block_time_seconds=600,
        network_revenue_24h=15000000.0,
    ),
    "ETH": OnChainMetrics(
        symbol="ETH",
        active_addresses_24h=550000,
        transaction_count_24h=1200000,
        avg_transaction_value=450.0,
        total_value_locked=55000000000.0,
        staking_ratio=0.27,
        block_time_seconds=12,
        gas_price_gwei=25.0,
        network_revenue_24h=8000000.0,
    ),
    "SOL": OnChainMetrics(
        symbol="SOL",
        active_addresses_24h=2500000,
        transaction_count_24h=45000000,
        avg_transaction_value=85.0,
        total_value_locked=5500000000.0,
        staking_ratio=0.65,
        block_time_seconds=0.4,
        network_revenue_24h=1500000.0,
    ),
}


# =============================================================================
# SINGLETON
# =============================================================================

_crypto_service: CryptoService | None = None


def get_crypto_service() -> CryptoService:
    """Get the crypto service singleton."""
    global _crypto_service
    if _crypto_service is None:
        _crypto_service = CryptoService()
    return _crypto_service
