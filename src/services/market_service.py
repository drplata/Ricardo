"""
Market Data Service

Provides market data functionality including:
- Real-time quotes
- Market status
- Sector performance
- Index data

Field name translation is driven by the provider_field_mappings table
when available, with hardcoded fallback for environments without a DB.
"""

import asyncio
import logging
from datetime import UTC, datetime, timedelta
from typing import Any
from zoneinfo import ZoneInfo

import requests

from src.config.settings import config

logger = logging.getLogger(__name__)

# FMP API configuration (primary data source) — read from centralized config
FMP_API_KEY = config.FMP_API_KEY
FMP_BASE_URL = config.FMP_STABLE_URL

# Try to import yfinance as fallback
try:
    import yfinance as yf

    YFINANCE_AVAILABLE = True
except ImportError:
    YFINANCE_AVAILABLE = False
    logger.warning("yfinance not available - using FMP only")


def _try_normalizer():
    """Return the DataNormalizer if DB is available, else None."""
    try:
        from src.services.data_normalizer import get_data_normalizer

        normalizer = get_data_normalizer()
        normalizer._ensure_loaded()
        if normalizer._loaded:
            return normalizer
    except Exception as e:
        logger.debug("DataNormalizer not available (DB may not be configured): %s", e)
    return None


class MarketService:
    """Service for fetching market data."""

    # Major indices
    INDICES = {
        "SPY": "S&P 500",
        "QQQ": "NASDAQ 100",
        "DIA": "Dow Jones",
        "IWM": "Russell 2000",
        "VIX": "Volatility Index",
    }

    # ETF to FMP index symbol mapping (FMP free tier doesn't have ETFs)
    ETF_TO_INDEX = {
        "SPY": "^GSPC",  # S&P 500 index
        "QQQ": "^IXIC",  # NASDAQ Composite (^NDX not available on free tier)
        "DIA": "^DJI",  # Dow Jones index
        "IWM": "^RUT",  # Russell 2000 index
        "VIX": "^VIX",  # VIX index
    }

    # Sector ETFs
    SECTORS = {
        "XLK": "Technology",
        "XLF": "Financials",
        "XLV": "Healthcare",
        "XLE": "Energy",
        "XLY": "Consumer Discretionary",
        "XLP": "Consumer Staples",
        "XLI": "Industrials",
        "XLB": "Materials",
        "XLU": "Utilities",
        "XLRE": "Real Estate",
        "XLC": "Communication Services",
    }

    _MAX_CACHE_SIZE = 500  # Evict oldest entries when exceeded

    def __init__(self):
        """Initialize market service."""
        self._cache: dict[str, tuple[datetime, Any]] = {}
        self._cache_ttl = 60  # 1 minute cache

    def _cache_set(self, key: str, data: Any) -> None:
        """Store *data* in the cache, evicting oldest entries if at capacity."""
        if len(self._cache) >= self._MAX_CACHE_SIZE:
            # Evict the oldest 10% of entries
            by_age = sorted(self._cache, key=lambda k: self._cache[k][0])
            for k in by_age[: max(1, len(by_age) // 10)]:
                del self._cache[k]
        self._cache[key] = (datetime.now(UTC), data)

    def is_market_open(self) -> bool:
        """Check if US market is currently open."""
        now = datetime.now(UTC)
        # Convert to Eastern Time with proper DST handling
        eastern = ZoneInfo("America/New_York")
        eastern_time = now.astimezone(eastern)

        # Check if weekday (Monday=0, Sunday=6)
        if eastern_time.weekday() >= 5:
            return False

        # Check if within market hours (9:30 AM - 4:00 PM ET)
        market_open = eastern_time.replace(hour=9, minute=30, second=0, microsecond=0)
        market_close = eastern_time.replace(hour=16, minute=0, second=0, microsecond=0)

        return market_open <= eastern_time <= market_close

    def get_next_market_open(self) -> datetime:
        """Get the next market open time."""
        now = datetime.now(UTC)
        eastern = ZoneInfo("America/New_York")
        eastern_time = now.astimezone(eastern)

        # Start from today's open time
        next_open = eastern_time.replace(hour=9, minute=30, second=0, microsecond=0)

        # If past today's open, move to next day
        if eastern_time >= next_open:
            next_open += timedelta(days=1)

        # Skip weekends
        while next_open.weekday() >= 5:
            next_open += timedelta(days=1)

        # Convert back to UTC
        return next_open.astimezone(UTC)

    async def get_quote(self, symbol: str) -> dict[str, Any]:
        """Get real-time quote for a symbol. Uses FMP as primary, yfinance as fallback."""
        # Check cache
        cache_key = f"quote_{symbol}"
        if cache_key in self._cache:
            cached_time, cached_data = self._cache[cache_key]
            if (datetime.now(UTC) - cached_time).total_seconds() < self._cache_ttl:
                return cached_data

        # Try FMP first (primary data source)
        if FMP_API_KEY:
            try:
                data = await self._fetch_quote_fmp(symbol)
                if data and data.get("price"):
                    self._cache_set(cache_key, data)
                    return data
            except Exception as e:
                logger.debug(f"FMP quote error for {symbol}: {e}")

        # Fall back to yfinance
        if YFINANCE_AVAILABLE:
            try:
                loop = asyncio.get_event_loop()
                data = await loop.run_in_executor(None, self._fetch_quote_sync, symbol)
                self._cache_set(cache_key, data)
                return data
            except Exception as e:
                logger.error(f"yfinance quote error for {symbol}: {e}")

        return self._get_fallback_quote(symbol)

    async def _fetch_quote_fmp(self, symbol: str) -> dict[str, Any]:
        """Fetch quote from FMP API. Uses DB field mappings when available."""
        # Map ETF symbols to index symbols for FMP (free tier doesn't have ETFs)
        fmp_symbol = self.ETF_TO_INDEX.get(symbol.upper(), symbol)

        url = f"{FMP_BASE_URL}/quote"
        loop = asyncio.get_event_loop()
        resp = await loop.run_in_executor(
            None,
            lambda: requests.get(
                url, params={"symbol": fmp_symbol, "apikey": FMP_API_KEY}, timeout=10
            ),
        )

        if resp.status_code == 200:
            data = resp.json()
            # Check if it's a premium error message
            if isinstance(data, dict) and "Premium" in str(data):
                return {}
            if data and len(data) > 0:
                q = data[0]
                price = q.get("price", 0)
                prev_close = q.get("previousClose", price)
                change = q.get("change", 0)
                change_percent = q.get("changesPercentage") or q.get("changePercentage", 0)

                # Scale index prices to ETF equivalent for display (approximate)
                scale = 1.0
                if symbol.upper() in self.ETF_TO_INDEX and fmp_symbol.startswith("^"):
                    scale_factors = {"SPY": 0.1, "QQQ": 0.023, "DIA": 0.025, "IWM": 0.1, "VIX": 1.0}
                    scale = scale_factors.get(symbol.upper(), 1.0)
                    price = price * scale
                    change = change * scale
                    prev_close = prev_close * scale

                # --- DB-driven normalisation (preferred) ---
                normalizer = _try_normalizer()
                if normalizer:
                    canonical = normalizer.normalize("fmp", "quote", q)
                    # Override with scaled values + original symbol
                    canonical["symbol"] = symbol
                    canonical["current_price"] = round(price, 2)
                    canonical["change"] = round(change, 2)
                    canonical["change_percent"] = round(change_percent, 2)
                    canonical["prev_close"] = round(prev_close, 2)
                    if scale != 1.0:
                        for k in ("high", "low", "open"):
                            if k in canonical and canonical[k]:
                                canonical[k] = round(canonical[k] * scale, 2)
                    # Rename canonical keys to match existing API contract
                    result = {
                        "symbol": canonical.get("symbol", symbol),
                        "price": canonical.get("current_price", round(price, 2)),
                        "change": canonical.get("change", round(change, 2)),
                        "change_percent": canonical.get("change_percent", round(change_percent, 2)),
                        "volume": canonical.get("volume", 0),
                        "high": canonical.get("high", price),
                        "low": canonical.get("low", price),
                        "open": canonical.get("open", prev_close),
                        "prev_close": canonical.get("prev_close", round(prev_close, 2)),
                        "market_cap": canonical.get("market_cap"),
                        "name": canonical.get("name") or self.INDICES.get(symbol.upper(), symbol),
                        "52_week_high": canonical.get("week_52_high"),
                        "52_week_low": canonical.get("week_52_low"),
                    }
                    return result

                # --- Hardcoded fallback (no DB) ---
                return {
                    "symbol": symbol,
                    "price": round(price, 2),
                    "change": round(change, 2),
                    "change_percent": round(change_percent, 2),
                    "volume": q.get("volume", 0),
                    "high": round(q.get("dayHigh", price) * scale, 2),
                    "low": round(q.get("dayLow", price) * scale, 2),
                    "open": round(q.get("open", prev_close) * scale, 2),
                    "prev_close": round(prev_close, 2),
                    "market_cap": q.get("marketCap"),
                    "name": self.INDICES.get(symbol.upper()) or q.get("name", symbol),
                    "52_week_high": q.get("yearHigh"),
                    "52_week_low": q.get("yearLow"),
                }
        return {}

    def _fetch_quote_sync(self, symbol: str) -> dict[str, Any]:
        """Synchronous quote fetch using yfinance. Uses DB mappings when available."""
        ticker = yf.Ticker(symbol)
        info = ticker.info

        # --- DB-driven normalisation (preferred) ---
        normalizer = _try_normalizer()
        if normalizer:
            canonical = normalizer.normalize("yfinance", "info", info)
            price = canonical.get("current_price", 0) or 0
            prev_close = canonical.get("prev_close", price) or price
            change = price - prev_close
            change_percent = (change / prev_close * 100) if prev_close else 0
            return {
                "symbol": symbol,
                "price": round(price, 2),
                "change": round(change, 2),
                "change_percent": round(change_percent, 2),
                "volume": canonical.get("volume", 0),
                "high": canonical.get("high", price),
                "low": canonical.get("low", price),
                "open": canonical.get("open", prev_close),
                "prev_close": round(prev_close, 2),
                "market_cap": canonical.get("market_cap"),
                "name": canonical.get("name", symbol),
            }

        # --- Hardcoded fallback (no DB) ---

        # Get current price
        price = info.get("regularMarketPrice") or info.get("currentPrice", 0)
        prev_close = info.get("regularMarketPreviousClose") or info.get("previousClose", price)

        change = price - prev_close
        change_percent = (change / prev_close * 100) if prev_close else 0

        return {
            "symbol": symbol,
            "price": round(price, 2),
            "change": round(change, 2),
            "change_percent": round(change_percent, 2),
            "volume": info.get("regularMarketVolume", 0),
            "high": info.get("regularMarketDayHigh", price),
            "low": info.get("regularMarketDayLow", price),
            "open": info.get("regularMarketOpen", prev_close),
            "prev_close": round(prev_close, 2),
            "market_cap": info.get("marketCap"),
            "name": info.get("shortName", symbol),
        }

    def _get_fallback_quote(self, symbol: str) -> dict[str, Any]:
        """Return fallback quote data when API unavailable."""
        # Fallback static data for common stocks and indices
        fallback_prices = {
            # Indices
            "SPY": 520.00,
            "QQQ": 445.00,
            "DIA": 425.00,
            "IWM": 210.00,
            "VIX": 15.50,
            # Popular stocks
            "AAPL": 185.00,
            "MSFT": 420.00,
            "GOOGL": 175.00,
            "GOOG": 176.00,
            "AMZN": 185.00,
            "NVDA": 880.00,
            "META": 510.00,
            "TSLA": 245.00,
            "JPM": 195.00,
            "V": 280.00,
            "JNJ": 155.00,
            "WMT": 175.00,
            "PG": 165.00,
            "MA": 470.00,
            "HD": 380.00,
            "DIS": 115.00,
            "NFLX": 630.00,
            "ADBE": 530.00,
            "CRM": 295.00,
            "INTC": 48.00,
            "AMD": 175.00,
            # Sector ETFs
            "XLK": 210.00,
            "XLV": 145.00,
            "XLF": 42.00,
            "XLE": 88.00,
            "XLY": 185.00,
            "XLP": 78.00,
            "XLI": 125.00,
            "XLB": 88.00,
            "XLU": 72.00,
            "XLRE": 42.00,
            "XLC": 82.00,
        }

        price = fallback_prices.get(symbol, 100.00)
        return {
            "symbol": symbol,
            "price": price,
            "change": 0,
            "change_percent": 0,
            "volume": 0,
            "high": price,
            "low": price,
            "open": price,
            "prev_close": price,
            "name": self.INDICES.get(symbol, symbol),
            "fallback": True,
        }

    async def get_indices(self) -> dict[str, dict[str, Any]]:
        """Get all major indices data (parallel via asyncio.gather)."""
        symbols = list(self.INDICES.keys())

        async def _safe_quote(symbol: str) -> tuple[str, dict[str, Any]]:
            try:
                return symbol, await self.get_quote(symbol)
            except Exception as e:
                logger.error(f"Error fetching index {symbol}: {e}")
                return symbol, self._get_fallback_quote(symbol)

        pairs = await asyncio.gather(*[_safe_quote(s) for s in symbols])
        return dict(pairs)

    async def get_sector_performance(self) -> dict[str, dict[str, Any]]:
        """Get sector ETF performance (parallel via asyncio.gather)."""

        async def _safe_sector(symbol: str, name: str) -> tuple[str, dict[str, Any]]:
            try:
                quote = await self.get_quote(symbol)
                return name, {
                    "symbol": symbol,
                    "change_percent": quote.get("change_percent", 0),
                    "price": quote.get("price", 0),
                }
            except Exception as e:
                logger.error(f"Error fetching sector {symbol}: {e}")
                return name, {"symbol": symbol, "change_percent": 0, "error": True}

        pairs = await asyncio.gather(*[_safe_sector(sym, nm) for sym, nm in self.SECTORS.items()])
        return dict(pairs)

    def get_market_hours(self) -> dict[str, Any]:
        """Get market hours information."""
        return {
            "regular_session": {"open": "09:30", "close": "16:00", "timezone": "America/New_York"},
            "pre_market": {"open": "04:00", "close": "09:30", "timezone": "America/New_York"},
            "after_hours": {"open": "16:00", "close": "20:00", "timezone": "America/New_York"},
        }

    async def get_price_history(self, symbol: str, interval: str = "1D") -> list[dict[str, Any]]:
        """
        Get historical price data for charting.

        Args:
            symbol: Stock ticker symbol
            interval: Time interval - 1D, 1W, 1M, 3M, 6M, 1Y, 5Y

        Returns:
            List of OHLCV data points
        """
        # Map interval to yfinance period and interval
        interval_map = {
            "1D": ("1d", "5m"),
            "1W": ("5d", "15m"),
            "1M": ("1mo", "1h"),
            "3M": ("3mo", "1d"),
            "6M": ("6mo", "1d"),
            "1Y": ("1y", "1d"),
            "5Y": ("5y", "1wk"),
        }

        period, yf_interval = interval_map.get(interval, ("3mo", "1d"))

        # Map interval to FMP days
        fmp_days_map = {
            "1D": 1,
            "1W": 5,
            "1M": 30,
            "3M": 90,
            "6M": 180,
            "1Y": 365,
            "5Y": 1825,
        }
        fmp_days = fmp_days_map.get(interval, 90)

        # Try FMP first
        if FMP_API_KEY:
            try:
                data = await self._fetch_history_fmp(symbol, fmp_days)
                if data and len(data) > 0:
                    return data
            except Exception as e:
                logger.debug(f"FMP history error for {symbol}: {e}")

        # Fall back to yfinance
        if YFINANCE_AVAILABLE:
            try:
                loop = asyncio.get_event_loop()
                data = await loop.run_in_executor(
                    None, self._fetch_history_sync, symbol, period, yf_interval
                )
                return data
            except Exception as e:
                logger.error(f"yfinance history error for {symbol}: {e}")

        return self._get_fallback_history(symbol, interval)

    async def _fetch_history_fmp(self, symbol: str, days: int) -> list[dict[str, Any]]:
        """Fetch historical prices from FMP API."""
        url = f"{FMP_BASE_URL}/historical-price-eod/light"
        loop = asyncio.get_event_loop()
        resp = await loop.run_in_executor(
            None,
            lambda: requests.get(url, params={"symbol": symbol, "apikey": FMP_API_KEY}, timeout=10),
        )

        if resp.status_code == 200:
            data = resp.json()
            if data and len(data) > 0:
                # FMP returns newest first, we need oldest first
                data = data[:days]
                data.reverse()

                result = []
                for item in data:
                    price = round(float(item.get("price", 0)), 2)
                    result.append(
                        {
                            "date": item.get("date"),
                            "open": price,
                            "high": price,  # EOD/light endpoint only has close price
                            "low": price,
                            "close": price,
                            "volume": int(item.get("volume", 0)),
                        }
                    )
                return result
        return []

    def _fetch_history_sync(self, symbol: str, period: str, interval: str) -> list[dict[str, Any]]:
        """Synchronous history fetch using yfinance."""
        ticker = yf.Ticker(symbol)
        hist = ticker.history(period=period, interval=interval)

        if hist.empty:
            # Raise exception to trigger fallback in caller
            raise ValueError(f"No price data returned for {symbol}")

        # 12-05 PERF: vectorised conversion instead of iterrows()
        hist = hist.copy()
        hist.index = hist.index.map(lambda x: x.isoformat() if hasattr(x, "isoformat") else str(x))
        result = hist.rename(
            columns={
                "Open": "open",
                "High": "high",
                "Low": "low",
                "Close": "close",
                "Volume": "volume",
            }
        )[["open", "high", "low", "close", "volume"]].assign(
            open=lambda d: d["open"].round(2),
            high=lambda d: d["high"].round(2),
            low=lambda d: d["low"].round(2),
            close=lambda d: d["close"].round(2),
            volume=lambda d: d["volume"].astype(int),
        )
        result.insert(0, "date", result.index)
        return result.to_dict(orient="records")

    # =====================================================================
    # TICKER SEARCH (local universe + FMP fallback + Redis cache)
    # =====================================================================

    _ticker_universe: list[dict[str, str]] | None = None

    @classmethod
    def _load_ticker_universe(cls) -> list[dict[str, str]]:
        """Load all tickers from data/universes/*.json into memory (once)."""
        if cls._ticker_universe is not None:
            return cls._ticker_universe

        import glob
        import json
        import pathlib

        base = pathlib.Path(__file__).resolve().parent.parent.parent / "data" / "universes"
        seen: dict[str, dict[str, str]] = {}

        for fp in sorted(glob.glob(str(base / "*.json"))):
            try:
                with open(fp) as fh:
                    data = json.load(fh)
                exchange = data.get("exchange", "")
                for stock in data.get("stocks", []):
                    sym = stock.get("symbol", "").upper()
                    if sym and sym not in seen:
                        seen[sym] = {
                            "symbol": sym,
                            "name": stock.get("name", ""),
                            "sector": stock.get("sector", ""),
                            "exchange": exchange,
                            "type": "stock",
                        }
            except Exception as e:
                logger.debug(f"Failed to load universe {fp}: {e}")

        cls._ticker_universe = list(seen.values())
        logger.info(f"Loaded {len(cls._ticker_universe)} tickers from local universes")
        return cls._ticker_universe

    async def search(self, query: str, limit: int = 20) -> list[dict[str, str]]:
        """
        Search tickers by symbol or company name.

        Strategy:
          1. Check Redis cache for this exact query
          2. Search local universe (in-memory, instant)
          3. If local results < limit, fall back to FMP API search
          4. Cache combined results in Redis for 24h
        """
        q = query.strip().upper()
        if not q:
            return []

        cache_key = f"ticker_search:{q}:{limit}"

        # 1) Redis cache check
        r = None
        try:
            from src.core.redis_pool import get_redis

            r = get_redis()
            if r:
                import json as _json

                cached = r.get(cache_key)
                if cached:
                    return _json.loads(cached)
        except Exception:
            r = None

        # 2) Search local universe (instant)
        universe = self._load_ticker_universe()
        q_lower = q.lower()

        # Exact symbol matches first, then prefix, then substring in name
        exact = []
        prefix = []
        contains = []

        for t in universe:
            sym_lower = t["symbol"].lower()
            name_lower = t["name"].lower()
            if sym_lower == q_lower:
                exact.append(t)
            elif sym_lower.startswith(q_lower):
                prefix.append(t)
            elif q_lower in name_lower or q_lower in sym_lower:
                contains.append(t)

        local_results = exact + prefix + contains

        # 3) If we have enough results locally, return them
        if len(local_results) >= limit:
            results = local_results[:limit]
            self._cache_search_results(r, cache_key, results)
            return results

        # 4) FMP API fallback for queries that don't match local universe
        fmp_results: list[dict[str, str]] = []
        try:
            from src.services.fmp_client import FMPClient

            client = FMPClient()
            if client.is_available:
                loop = asyncio.get_event_loop()
                fmp_results = await loop.run_in_executor(
                    None, lambda: client.search(query, limit=limit)
                )
        except Exception as e:
            logger.debug(f"FMP search fallback error: {e}")

        # Merge: local first, then FMP results not already in local
        seen_symbols = {item["symbol"] for item in local_results}
        for fr in fmp_results:
            if fr["symbol"] not in seen_symbols:
                local_results.append(fr)
                seen_symbols.add(fr["symbol"])

        results = local_results[:limit]
        self._cache_search_results(r, cache_key, results)
        return results

    @staticmethod
    def _cache_search_results(redis_client, cache_key: str, results: list[dict]) -> None:
        """Cache search results in Redis for 24 hours."""
        if redis_client is None:
            return
        try:
            import json as _json

            redis_client.setex(cache_key, 86400, _json.dumps(results))
        except Exception as e:
            logger.debug("Failed to cache search results in Redis: %s", e)

    def _get_fallback_history(self, symbol: str, interval: str) -> list[dict[str, Any]]:
        # Generate synthetic data based on interval
        from datetime import date

        base_price = 100.0
        if symbol in ["SPY"]:
            base_price = 520.0
        elif symbol in ["QQQ"]:
            base_price = 445.0

        # Number of data points based on interval
        points_map = {
            "1D": 78,  # 5-min intervals for trading day
            "1W": 32,  # 15-min intervals
            "1M": 22,  # 1h intervals (trading hours only)
            "3M": 63,  # Daily
            "6M": 126,  # Daily
            "1Y": 252,  # Daily
            "5Y": 260,  # Weekly
        }

        num_points = points_map.get(interval, 63)
        result = []

        for i in range(num_points):
            # Generate slight variation
            variation = (i % 10 - 5) * 0.5
            price = base_price + variation

            result.append(
                {
                    "date": (date.today() - timedelta(days=num_points - i)).isoformat(),
                    "open": round(price - 1, 2),
                    "high": round(price + 2, 2),
                    "low": round(price - 2, 2),
                    "close": round(price, 2),
                    "volume": 1000000 + i * 10000,
                    "fallback": True,
                }
            )

        return result


# Singleton instance
_market_service: MarketService | None = None


def get_market_service() -> MarketService:
    """Get the global market service instance."""
    global _market_service
    if _market_service is None:
        _market_service = MarketService()
    return _market_service
