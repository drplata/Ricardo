"""
Cryptocurrency API Routes

Endpoints for cryptocurrency data, portfolio management, and analytics.
"""

from typing import Any

from fastapi import APIRouter, Depends, HTTPException, Query

from src.api.dependencies import get_current_user
from src.database.models import User
from src.services.crypto_service import (
    CryptoCategory,
    CryptoHolding,
    CryptoNetwork,
    CryptoPortfolio,
    get_crypto_service,
)

router = APIRouter(tags=["Cryptocurrency"])

from src.api.schemas.misc_schemas import (
    CryptoCategoryEnum as CategoryEnum,
)
from src.core.memory_cache import TTLCache

_cache = TTLCache(max_size=64, default_ttl=300)
from src.api.schemas.misc_schemas import (
    CryptoPortfolioInput as PortfolioInput,
)
from src.api.schemas.misc_schemas import (
    CryptoRiskToleranceEnum as RiskToleranceEnum,
)

# =============================================================================
# ENDPOINTS
# =============================================================================


@router.get("/asset/{symbol}", response_model=dict[str, Any])
async def get_asset(symbol: str, current_user: User = Depends(get_current_user)):
    """
    Get cryptocurrency asset data by symbol.

    Returns price, market cap, volume, and performance metrics.
    """
    service = get_crypto_service()
    asset = await service.get_asset(symbol.upper())

    if not asset:
        raise HTTPException(status_code=404, detail=f"Asset {symbol} not found")

    return asset.to_dict()


@router.get("/assets", response_model=dict[str, Any])
async def get_assets(
    symbols: str = Query(..., description="Comma-separated symbols"),
    current_user: User = Depends(get_current_user),
):
    """
    Get multiple cryptocurrency assets.

    Example: /api/v1/crypto/assets?symbols=BTC,ETH,SOL
    """
    service = get_crypto_service()
    symbol_list = [s.strip().upper() for s in symbols.split(",")]
    assets = await service.get_assets(symbol_list)

    return {
        "assets": [a.to_dict() for a in assets],
        "count": len(assets),
        "requested": len(symbol_list),
    }


@router.get("/top", response_model=dict[str, Any])
async def get_top_assets(
    limit: int = Query(default=20, ge=1, le=100),
    category: CategoryEnum | None = None,
    current_user: User = Depends(get_current_user),
):
    """
    Get top cryptocurrencies by market cap.

    Optionally filter by category (layer_1, defi, etc.)
    """
    cache_key = TTLCache.make_key(
        "crypto_top", limit=limit, cat=category.value if category else "all"
    )
    cached = _cache.get(cache_key)
    if cached is not None:
        return cached

    service = get_crypto_service()

    cat = CryptoCategory(category.value) if category else None
    assets = await service.get_top_assets(limit=limit, category=cat)

    result = {
        "assets": [a.to_dict() for a in assets],
        "count": len(assets),
        "category": category.value if category else "all",
    }
    _cache.set(cache_key, result, ttl=300)
    return result


@router.get("/market-overview", response_model=dict[str, Any])
async def get_market_overview(current_user: User = Depends(get_current_user)):
    """
    Get cryptocurrency market overview.

    Returns total market cap, volume, BTC dominance, and top movers.
    """
    cache_key = TTLCache.make_key("crypto_market_overview")
    cached = _cache.get(cache_key)
    if cached is not None:
        return cached

    service = get_crypto_service()
    overview = await service.get_market_overview()
    _cache.set(cache_key, overview, ttl=300)
    return overview


@router.post("/portfolio/metrics", response_model=dict[str, Any])
def calculate_portfolio_metrics(
    portfolio: PortfolioInput,
    current_user: User = Depends(get_current_user),
):
    """
    Calculate metrics for a cryptocurrency portfolio.

    Returns total value, gains/losses, and breakdown by network.
    """
    service = get_crypto_service()

    holdings = [
        CryptoHolding(
            symbol=h.symbol.upper(),
            name=h.name,
            quantity=h.quantity,
            average_cost=h.average_cost,
            current_price=h.current_price,
            network=CryptoNetwork(h.network.value),
            wallet_address=h.wallet_address,
        )
        for h in portfolio.holdings
    ]

    crypto_portfolio = CryptoPortfolio(holdings=holdings)
    metrics = service.calculate_portfolio_metrics(crypto_portfolio)

    return {
        "portfolio": crypto_portfolio.to_dict(),
        "metrics": metrics,
    }


@router.get("/on-chain/{symbol}", response_model=dict[str, Any])
async def get_on_chain_metrics(symbol: str, current_user: User = Depends(get_current_user)):
    """
    Get on-chain metrics for a cryptocurrency.

    Includes active addresses, transaction count, TVL (for DeFi),
    staking ratio, and network revenue.
    """
    service = get_crypto_service()
    metrics = await service.get_on_chain_metrics(symbol.upper())

    if not metrics:
        raise HTTPException(
            status_code=404,
            detail=f"On-chain metrics not available for {symbol}",
        )

    return metrics.to_dict()


@router.get("/recommendations", response_model=dict[str, Any])
def get_portfolio_recommendations(
    risk_tolerance: RiskToleranceEnum = Query(..., description="Risk tolerance level"),
    investment_amount: float = Query(..., gt=0, description="Amount to invest in USD"),
    current_user: User = Depends(get_current_user),
):
    """
    Get crypto portfolio allocation recommendations.

    Based on risk tolerance:
    - conservative: Heavy BTC/ETH, some stablecoins
    - moderate: Balanced with some altcoins
    - aggressive: Higher allocation to altcoins
    """
    service = get_crypto_service()

    recommendations = service.get_portfolio_recommendations(
        risk_tolerance=risk_tolerance.value,
        investment_amount=investment_amount,
    )

    return recommendations


@router.get("/categories", response_model=dict[str, Any])
def list_categories(current_user: User = Depends(get_current_user)):
    """
    List available cryptocurrency categories.
    """
    return {
        "categories": [
            {
                "id": cat.value,
                "name": cat.value.replace("_", " ").title(),
                "description": _get_category_description(cat),
            }
            for cat in CryptoCategory
        ]
    }


@router.get("/networks", response_model=dict[str, Any])
def list_networks(current_user: User = Depends(get_current_user)):
    """
    List supported blockchain networks.
    """
    return {
        "networks": [
            {
                "id": net.value,
                "name": net.value.replace("_", " ").title(),
                "description": _get_network_description(net),
            }
            for net in CryptoNetwork
        ]
    }


def _get_category_description(category: CryptoCategory) -> str:
    """Get description for a category."""
    descriptions = {
        CryptoCategory.LAYER_1: "Base blockchain protocols (Bitcoin, Ethereum, Solana)",
        CryptoCategory.LAYER_2: "Scaling solutions built on top of Layer 1s",
        CryptoCategory.DEFI: "Decentralized finance protocols and tokens",
        CryptoCategory.NFT: "Non-fungible token platforms and marketplaces",
        CryptoCategory.GAMING: "Blockchain gaming and metaverse projects",
        CryptoCategory.STABLECOIN: "Tokens pegged to stable assets like USD",
        CryptoCategory.MEME: "Community-driven meme tokens",
        CryptoCategory.AI: "AI and machine learning focused projects",
        CryptoCategory.INFRASTRUCTURE: "Oracles, bridges, and infrastructure protocols",
        CryptoCategory.EXCHANGE: "Centralized and decentralized exchange tokens",
    }
    return descriptions.get(category, "")


def _get_network_description(network: CryptoNetwork) -> str:
    """Get description for a network."""
    descriptions = {
        CryptoNetwork.BITCOIN: "The original cryptocurrency network",
        CryptoNetwork.ETHEREUM: "Smart contract platform, home of DeFi and NFTs",
        CryptoNetwork.SOLANA: "High-speed, low-cost blockchain",
        CryptoNetwork.POLYGON: "Ethereum scaling solution",
        CryptoNetwork.AVALANCHE: "Fast, eco-friendly smart contract platform",
        CryptoNetwork.BNB: "Binance Smart Chain ecosystem",
        CryptoNetwork.CARDANO: "Research-driven blockchain platform",
        CryptoNetwork.ARBITRUM: "Ethereum Layer 2 optimistic rollup",
        CryptoNetwork.OPTIMISM: "Ethereum Layer 2 optimistic rollup",
        CryptoNetwork.BASE: "Coinbase's Ethereum Layer 2",
    }
    return descriptions.get(network, "")


@router.get("/education", response_model=dict[str, Any])
def get_crypto_education(current_user: User = Depends(get_current_user)):
    """
    Get educational content about cryptocurrency.
    """
    return {
        "topics": [
            {
                "title": "What is Cryptocurrency?",
                "content": "Cryptocurrency is digital or virtual currency secured by cryptography. Unlike traditional currencies, it operates on decentralized networks using blockchain technology.",
            },
            {
                "title": "Bitcoin vs Altcoins",
                "content": "Bitcoin was the first cryptocurrency. Altcoins ('alternative coins') refer to all other cryptocurrencies, including Ethereum, Solana, and thousands of others.",
            },
            {
                "title": "Understanding Market Cap",
                "content": "Market cap = Current Price × Circulating Supply. It measures the total value of a cryptocurrency and is used to rank assets by size.",
            },
            {
                "title": "DeFi (Decentralized Finance)",
                "content": "DeFi refers to financial services built on blockchain without traditional intermediaries. Examples include lending, borrowing, and trading platforms.",
            },
            {
                "title": "Staking",
                "content": "Staking involves locking up crypto to support network operations (like validating transactions) in exchange for rewards. It's common in Proof-of-Stake networks.",
            },
            {
                "title": "Gas Fees",
                "content": "Gas fees are transaction costs on networks like Ethereum. They compensate validators for processing transactions and vary based on network congestion.",
            },
        ],
        "risks": [
            "Extreme volatility - prices can move 20%+ in a day",
            "Regulatory uncertainty across different jurisdictions",
            "Security risks including exchange hacks and scams",
            "Technology risks - smart contract bugs, network failures",
            "Liquidity risks for smaller assets",
        ],
        "best_practices": [
            "Never invest more than you can afford to lose",
            "Use hardware wallets for long-term storage",
            "Enable 2FA on all exchange accounts",
            "Dollar-cost average instead of lump-sum investing",
            "Research projects thoroughly before investing",
            "Diversify across multiple assets and categories",
        ],
    }
