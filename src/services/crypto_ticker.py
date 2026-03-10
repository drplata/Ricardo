"""
Crypto Ticker Translator

Maps bare crypto symbols (BTC, ETH) to the format required by each
data provider:

    - Polygon:  X:BTCUSD
    - Tiingo:   btcusd
    - yfinance: BTC-USD
    - FMP:      BTCUSD

Also supports reverse translation (provider-specific → bare symbol).
"""

from __future__ import annotations

# Canonical metadata: bare symbol → (name, network, category)
# Used when creating CryptoAsset objects from raw provider data.
CRYPTO_METADATA: dict[str, dict[str, str]] = {
    "BTC": {"name": "Bitcoin", "network": "bitcoin", "category": "layer_1"},
    "ETH": {"name": "Ethereum", "network": "ethereum", "category": "layer_1"},
    "SOL": {"name": "Solana", "network": "solana", "category": "layer_1"},
    "LINK": {"name": "Chainlink", "network": "ethereum", "category": "infrastructure"},
    "AVAX": {"name": "Avalanche", "network": "avalanche", "category": "layer_1"},
    "MATIC": {"name": "Polygon", "network": "polygon", "category": "layer_2"},
    "POL": {"name": "Polygon", "network": "polygon", "category": "layer_2"},
    "UNI": {"name": "Uniswap", "network": "ethereum", "category": "defi"},
    "AAVE": {"name": "Aave", "network": "ethereum", "category": "defi"},
    "USDC": {"name": "USD Coin", "network": "ethereum", "category": "stablecoin"},
    "USDT": {"name": "Tether", "network": "ethereum", "category": "stablecoin"},
    "ARB": {"name": "Arbitrum", "network": "arbitrum", "category": "layer_2"},
    "OP": {"name": "Optimism", "network": "optimism", "category": "layer_2"},
    "ADA": {"name": "Cardano", "network": "cardano", "category": "layer_1"},
    "DOT": {"name": "Polkadot", "network": "ethereum", "category": "layer_1"},
    "DOGE": {"name": "Dogecoin", "network": "bitcoin", "category": "meme"},
    "SHIB": {"name": "Shiba Inu", "network": "ethereum", "category": "meme"},
    "XRP": {"name": "Ripple", "network": "ethereum", "category": "infrastructure"},
    "BNB": {"name": "BNB", "network": "bnb", "category": "layer_1"},
    "TRX": {"name": "Tron", "network": "ethereum", "category": "layer_1"},
    "NEAR": {"name": "NEAR Protocol", "network": "ethereum", "category": "layer_1"},
    "FET": {"name": "Fetch.ai", "network": "ethereum", "category": "ai"},
    "RNDR": {"name": "Render", "network": "ethereum", "category": "ai"},
    "INJ": {"name": "Injective", "network": "ethereum", "category": "defi"},
    "MKR": {"name": "Maker", "network": "ethereum", "category": "defi"},
    "CRV": {"name": "Curve", "network": "ethereum", "category": "defi"},
    "LDO": {"name": "Lido", "network": "ethereum", "category": "defi"},
    "ATOM": {"name": "Cosmos", "network": "ethereum", "category": "layer_1"},
    "FIL": {"name": "Filecoin", "network": "ethereum", "category": "infrastructure"},
    "GRT": {"name": "The Graph", "network": "ethereum", "category": "infrastructure"},
}

# Quote currencies supported (most crypto is quoted in USD)
DEFAULT_QUOTE = "USD"


def to_polygon(symbol: str, quote: str = DEFAULT_QUOTE) -> str:
    """BTC → X:BTCUSD"""
    symbol = _normalise(symbol)
    return f"X:{symbol}{quote}"


def to_tiingo(symbol: str, quote: str = DEFAULT_QUOTE) -> str:
    """BTC → btcusd"""
    symbol = _normalise(symbol)
    return f"{symbol}{quote}".lower()


def to_yfinance(symbol: str, quote: str = DEFAULT_QUOTE) -> str:
    """BTC → BTC-USD"""
    symbol = _normalise(symbol)
    return f"{symbol}-{quote}"


def to_fmp(symbol: str, quote: str = DEFAULT_QUOTE) -> str:
    """BTC → BTCUSD"""
    symbol = _normalise(symbol)
    return f"{symbol}{quote}"


def to_provider(provider_name: str, symbol: str, quote: str = DEFAULT_QUOTE) -> str:
    """Translate a bare symbol to the format needed by a specific provider."""
    translators = {
        "polygon": to_polygon,
        "tiingo": to_tiingo,
        "yfinance": to_yfinance,
        "fmp": to_fmp,
    }
    fn = translators.get(provider_name)
    if fn is None:
        raise ValueError(f"Unknown provider: {provider_name}")
    return fn(symbol, quote)


def from_provider(provider_ticker: str) -> str:
    """
    Reverse-translate a provider-specific ticker to a bare symbol.

    X:BTCUSD → BTC, btcusd → BTC, BTC-USD → BTC, BTCUSD → BTC
    """
    t = provider_ticker.upper()

    # X:BTCUSD → BTCUSD
    if t.startswith("X:"):
        t = t[2:]

    # BTC-USD → BTCUSD
    t = t.replace("-", "")

    # Strip trailing quote currency
    for quote in ("USD", "USDT", "EUR", "GBP", "JPY", "BTC", "ETH"):
        if t.endswith(quote) and len(t) > len(quote):
            candidate = t[: -len(quote)]
            if candidate in CRYPTO_METADATA:
                return candidate

    # Fallback: return as-is (may already be bare)
    return provider_ticker.upper()


def _normalise(symbol: str) -> str:
    """Strip common prefixes/suffixes and upper-case."""
    s = symbol.upper().strip()
    # Handle already-formatted tickers
    if s.startswith("X:"):
        s = s[2:]
    s = s.replace("-USD", "").replace("-USDT", "")
    for suffix in ("USD", "USDT"):
        if s.endswith(suffix) and len(s) > len(suffix):
            s = s[: -len(suffix)]
    return s
