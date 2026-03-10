"""
Data Provider Router with Circuit Breaker and Failover

Wraps StockDataProvider with:
- Per-provider circuit breakers (auto-disable failing providers)
- Automatic failover from FMP → yfinance and back
- Health logging to ProviderHealthLog table
- Configurable retry with exponential backoff

Usage:
    router = get_data_router()
    data = router.get_fundamentals("AAPL")
"""

import logging
import time
from typing import Any

from src.utils.resilience import CircuitBreaker, CircuitState

logger = logging.getLogger(__name__)


# Backward-compatible aliases so existing tests and admin frontend can
# reference the old names without changes.
ProviderCircuitState = CircuitState
DataProviderCircuit = CircuitBreaker


# =============================================================================
# DATA PROVIDER ROUTER
# =============================================================================


class DataProviderRouter:
    """
    Resilient data provider with automatic failover.

    Wraps the existing StockDataProvider but adds circuit breakers
    so that a failing provider (e.g. FMP 429) is automatically skipped
    and requests are routed to the healthy fallback.

    Supports per-asset-class provider ordering so that e.g. crypto
    requests skip FMP (which doesn't support crypto) and route to
    providers that do.
    """

    # Per-asset-class provider ordering
    # Keys match AssetClassCategory values from valuation_registry
    _PROVIDER_ORDER_BY_ASSET_CLASS: dict[str, list[str]] = {
        "equity": ["fmp", "polygon", "tiingo", "yfinance"],
        "etf": ["fmp", "polygon", "tiingo", "yfinance"],
        "crypto": ["polygon", "tiingo", "yfinance"],  # FMP has no crypto
        "forex": ["polygon", "fmp", "tiingo", "yfinance"],
        "fixed_income": ["fmp", "polygon", "tiingo", "yfinance"],
        "commodity": ["polygon", "fmp", "tiingo", "yfinance"],
        "options": ["polygon", "fmp", "tiingo", "yfinance"],
    }

    def __init__(self):
        self._circuits = {
            "fmp": CircuitBreaker(name="fmp", failure_threshold=5, reset_timeout=120),
            "yfinance": CircuitBreaker(name="yfinance", failure_threshold=3, reset_timeout=60),
            "polygon": CircuitBreaker(name="polygon", failure_threshold=5, reset_timeout=120),
            "tiingo": CircuitBreaker(name="tiingo", failure_threshold=5, reset_timeout=120),
        }
        # Default provider priority: FMP first (paid), Polygon second, Tiingo third, yfinance fallback
        self._default_provider_order = ["fmp", "polygon", "tiingo", "yfinance"]

        logger.info("DataProviderRouter initialized with circuit breakers")

    def _get_provider_order(self, asset_class: str | None = None) -> list[str]:
        """Return provider ordering for a given asset class."""
        if asset_class:
            return self._PROVIDER_ORDER_BY_ASSET_CLASS.get(
                asset_class.lower(), self._default_provider_order
            )
        return self._default_provider_order

    def get_fundamentals(self, ticker: str, asset_class: str | None = None) -> dict[str, Any]:
        """
        Fetch fundamentals with automatic failover.

        Tries providers in order (adjusted for asset_class), skipping any
        with open circuits.  Returns merged data from the first successful provider.

        Args:
            ticker: Ticker symbol
            asset_class: Optional asset class hint (equity, etf, crypto, forex, …).
                         When provided the provider ordering is optimised for that
                         asset class.  If *None*, auto-detection is attempted.
        """
        # Auto-detect asset class if not provided
        if asset_class is None:
            try:
                from src.models.valuation_registry import detect_asset_class

                asset_class = detect_asset_class(ticker)
            except Exception as e:
                logger.warning("Asset class detection failed for %s: %s", ticker, e)

        provider_order = self._get_provider_order(asset_class)
        errors: list[str] = []

        for provider_name in provider_order:
            circuit = self._circuits[provider_name]
            can_exec, reason = circuit.can_execute()

            if not can_exec:
                logger.debug(f"Skipping {provider_name}: {reason}")
                errors.append(f"{provider_name}: {reason}")
                continue

            start = time.time()
            try:
                data = self._call_provider(provider_name, ticker, asset_class=asset_class)
                latency_ms = int((time.time() - start) * 1000)

                # Validate we got meaningful data
                if not data or data.get("error"):
                    raise ValueError(data.get("error", "Empty response"))

                # Check for minimum viable data — crypto may not have company_name
                has_price = data.get("current_price") is not None or data.get("price") is not None
                has_name = data.get("company_name") is not None or data.get("name") is not None
                if not has_price and not has_name:
                    raise ValueError("No price or company name returned")

                circuit.record_success()
                self._log_health(provider_name, True, latency_ms, ticker=ticker)

                data["_provider"] = provider_name
                data["_latency_ms"] = latency_ms
                return data

            except Exception as e:
                latency_ms = int((time.time() - start) * 1000)
                error_msg = str(e)[:200]
                circuit.record_failure(error_msg)
                self._log_health(
                    provider_name,
                    False,
                    latency_ms,
                    error_type=type(e).__name__,
                    error_message=error_msg,
                    ticker=ticker,
                )
                errors.append(f"{provider_name}: {error_msg}")
                logger.warning(f"Provider {provider_name} failed for {ticker}: {error_msg}")

        # All providers failed
        logger.error(f"All data providers failed for {ticker}: {errors}")
        return {
            "ticker": ticker,
            "error": "All data providers failed",
            "provider_errors": errors,
        }

    def get_bulk_fundamentals(
        self, tickers: list[str], asset_class: str | None = None
    ) -> dict[str, dict[str, Any]]:
        """Fetch fundamentals for multiple tickers with failover per ticker."""
        from concurrent.futures import ThreadPoolExecutor, as_completed

        results = {}
        max_workers = min(len(tickers), 8)
        with ThreadPoolExecutor(max_workers=max_workers) as executor:
            future_to_ticker = {
                executor.submit(self.get_fundamentals, ticker, asset_class): ticker
                for ticker in tickers
            }
            for future in as_completed(future_to_ticker):
                ticker = future_to_ticker[future]
                try:
                    results[ticker] = future.result()
                except Exception as e:
                    logger.error("Bulk fundamentals failed for %s: %s", ticker, e)
                    results[ticker] = {"ticker": ticker, "error": str(e)}
        return results

    def get_valuation_data(self, ticker: str, asset_class: str | None = None) -> dict[str, Any]:
        """Get valuation data with failover (FMP has DCF, yfinance does not).

        For non-equity asset classes, delegates to the appropriate composite
        valuation function in the valuation models.
        """
        # Auto-detect asset class
        if asset_class is None:
            try:
                from src.models.valuation_registry import detect_asset_class

                asset_class = detect_asset_class(ticker)
            except Exception as e:
                logger.warning(
                    "Asset class detection failed for %s, defaulting to equity: %s", ticker, e
                )
                asset_class = "equity"

        # Route to asset-class-specific composite valuation
        if asset_class == "crypto":
            return self._crypto_valuation(ticker)
        if asset_class == "etf":
            return self._etf_valuation(ticker)
        if asset_class == "forex":
            return self._forex_valuation(ticker)

        # Default: equity valuation via provider
        from src.services.data_providers import get_data_provider

        provider = get_data_provider()
        try:
            return provider.get_valuation_data(ticker)
        except Exception as e:
            logger.warning(f"Valuation data failed for {ticker}: {e}")
            return {"ticker": ticker, "error": str(e)}

    def get_price_history(
        self,
        ticker: str,
        period: str = "1y",
        interval: str = "1d",
        asset_class: str | None = None,
    ) -> dict[str, Any]:
        """Fetch price history with automatic failover.

        Uses asset_class to choose the right provider ordering.
        """
        if asset_class is None:
            try:
                from src.models.valuation_registry import detect_asset_class

                asset_class = detect_asset_class(ticker)
            except Exception as e:
                logger.warning(
                    "Asset class detection failed for %s in price history: %s", ticker, e
                )

        provider_order = self._get_provider_order(asset_class)

        for provider_name in provider_order:
            circuit = self._circuits[provider_name]
            can_exec, reason = circuit.can_execute()
            if not can_exec:
                continue

            start = time.time()
            try:
                data = self._call_price_history(
                    provider_name, ticker, period, interval, asset_class=asset_class
                )
                circuit.record_success()
                self._log_health(
                    provider_name,
                    True,
                    int((time.time() - start) * 1000),
                    ticker=ticker,
                )
                data["_provider"] = provider_name
                return data
            except Exception as e:
                latency_ms = int((time.time() - start) * 1000)
                circuit.record_failure(str(e)[:200])
                self._log_health(
                    provider_name,
                    False,
                    latency_ms,
                    error_type=type(e).__name__,
                    error_message=str(e)[:200],
                    ticker=ticker,
                )

        return {"ticker": ticker, "error": "All providers failed for price history"}

    def get_quote(self, ticker: str, asset_class: str | None = None) -> dict[str, Any]:
        """Fetch a real-time quote with automatic failover."""
        if asset_class is None:
            try:
                from src.models.valuation_registry import detect_asset_class

                asset_class = detect_asset_class(ticker)
            except Exception as e:
                logger.warning("Asset class detection failed for %s in quote: %s", ticker, e)

        provider_order = self._get_provider_order(asset_class)

        for provider_name in provider_order:
            circuit = self._circuits[provider_name]
            can_exec, _ = circuit.can_execute()
            if not can_exec:
                continue

            start = time.time()
            try:
                data = self._call_quote(provider_name, ticker, asset_class=asset_class)
                circuit.record_success()
                self._log_health(
                    provider_name,
                    True,
                    int((time.time() - start) * 1000),
                    ticker=ticker,
                )
                data["_provider"] = provider_name
                return data
            except Exception as e:
                latency_ms = int((time.time() - start) * 1000)
                circuit.record_failure(str(e)[:200])
                self._log_health(
                    provider_name,
                    False,
                    latency_ms,
                    error_type=type(e).__name__,
                    error_message=str(e)[:200],
                    ticker=ticker,
                )

        return {"ticker": ticker, "error": "All providers failed for quote"}

    # -----------------------------------------------------------------
    # Asset-class-specific composite valuation helpers
    # -----------------------------------------------------------------

    def _crypto_valuation(self, ticker: str) -> dict[str, Any]:
        """Fetch live data then delegate to crypto composite valuation."""
        try:
            from src.models.crypto_valuation import CryptoValuationData, composite_crypto_valuation

            symbol = ticker.replace("-USD", "").replace("USD", "")

            # Pull live fundamentals + quote from providers
            fund = self.get_fundamentals(ticker, asset_class="crypto")
            info = fund.get("info", {}) if not fund.get("error") else {}

            price = float(
                fund.get("current_price")
                or fund.get("price", 0)
                or info.get("regularMarketPrice", 0)
                or 0
            )
            market_cap = float(fund.get("market_cap") or info.get("marketCap", 0) or 0)
            volume = float(
                fund.get("volume") or info.get("volume24Hr", 0) or info.get("volume", 0) or 0
            )
            circ = float(info.get("circulatingSupply", 0) or 0)
            max_sup = float(info.get("maxSupply", 0) or 0) or None

            data = CryptoValuationData(
                symbol=symbol,
                price_usd=price,
                market_cap=market_cap,
                volume_24h=volume,
                circulating_supply=circ or (market_cap / price if price > 0 else 0),
                max_supply=max_sup,
            )
            return composite_crypto_valuation(data)
        except Exception as e:
            return {"ticker": ticker, "error": f"Crypto valuation failed: {e}"}

    def _etf_valuation(self, ticker: str) -> dict[str, Any]:
        """Fetch live data then delegate to ETF composite valuation."""
        try:
            from src.models.etf_valuation import ETFData, composite_etf_valuation

            fund = self.get_fundamentals(ticker, asset_class="etf")
            info = fund.get("info", {}) if not fund.get("error") else {}

            price = float(
                fund.get("current_price")
                or fund.get("price", 0)
                or info.get("regularMarketPrice", 0)
                or 0
            )

            data = ETFData(
                ticker=ticker,
                name=str(
                    fund.get("company_name") or fund.get("name") or info.get("shortName", ticker)
                ),
                market_price=price,
                nav_per_share=float(info.get("navPrice", 0) or 0),
                expense_ratio=float(info.get("annualReportExpenseRatio", 0) or 0),
                category=str(info.get("category", "") or ""),
                aum=float(info.get("totalAssets", 0) or 0),
                returns_1y=float(info.get("ytdReturn", 0) or 0),
            )
            return composite_etf_valuation(data)
        except Exception as e:
            return {"ticker": ticker, "error": f"ETF valuation failed: {e}"}

    def _forex_valuation(self, ticker: str) -> dict[str, Any]:
        """Fetch live spot rate then delegate to forex composite valuation."""
        try:
            from src.models.forex_valuation import ForexPairData, composite_forex_valuation

            # Try to get a live quote for the pair
            quote = self.get_quote(ticker, asset_class="forex")
            spot = float(quote.get("price", 0) or 0) if not quote.get("error") else 0.0

            data = ForexPairData(pair=ticker, spot_rate=spot)
            return composite_forex_valuation(data)
        except Exception as e:
            return {"ticker": ticker, "error": f"Forex valuation failed: {e}"}

    def _call_provider(
        self, provider_name: str, ticker: str, *, asset_class: str | None = None
    ) -> dict[str, Any]:
        """Call a specific provider directly (uses singletons where possible).

        When *asset_class* is ``"crypto"`` the ticker is translated to the
        format required by each provider (e.g. ``X:BTCUSD`` for Polygon).
        """
        is_crypto = asset_class == "crypto"

        if is_crypto:
            from src.services.crypto_ticker import to_provider

            provider_ticker = to_provider(provider_name, ticker)
        else:
            provider_ticker = ticker

        if provider_name == "fmp":
            from src.services.data_providers import FMP_API_KEY, get_data_provider

            if not FMP_API_KEY:
                raise ValueError("FMP_API_KEY not configured")
            p = get_data_provider()
            orig_fmp_only = p.fmp_only
            p.fmp_only = True
            try:
                return p.get_stock_fundamentals(provider_ticker)
            finally:
                p.fmp_only = orig_fmp_only

        elif provider_name == "yfinance":
            if is_crypto:
                import yfinance as yf

                stock = yf.Ticker(provider_ticker)
                info = stock.info or {}
                price = (
                    info.get("regularMarketPrice")
                    or info.get("currentPrice")
                    or info.get("previousClose")
                    or 0
                )
                if not price:
                    raise ValueError(f"No crypto data for {provider_ticker}")
                return {
                    "ticker": ticker,
                    "current_price": price,
                    "price": price,
                    "name": info.get("shortName", ticker),
                    "company_name": info.get("shortName", ticker),
                    "market_cap": info.get("marketCap"),
                    "volume": info.get("volume24Hr") or info.get("volume"),
                    "source": "yfinance",
                    "info": info,
                }

            from src.services.data_providers import get_data_provider

            p = get_data_provider()
            return p._fetch_yfinance_with_rate_limit(provider_ticker)

        elif provider_name == "polygon":
            from src.services.polygon_client import get_polygon_client

            client = get_polygon_client()
            if not client.is_available:
                raise ValueError("POLYGON_API_KEY not configured")

            if is_crypto:
                quote = client.get_crypto_quote(provider_ticker)
                quote["current_price"] = quote.get("price")
                quote["name"] = ticker
                quote["company_name"] = ticker
                return quote

            return client.get_stock_fundamentals(provider_ticker)

        elif provider_name == "tiingo":
            from src.services.tiingo_client import get_tiingo_client

            client = get_tiingo_client()
            if not client.is_available:
                raise ValueError("TIINGO_API_TOKEN not configured")

            if is_crypto:
                quote = client.get_crypto_quote(provider_ticker)
                quote["current_price"] = quote.get("price")
                quote["name"] = ticker
                quote["company_name"] = ticker
                return quote

            return client.get_stock_fundamentals(provider_ticker)

        else:
            raise ValueError(f"Unknown provider: {provider_name}")

    def _call_price_history(
        self,
        provider_name: str,
        ticker: str,
        period: str,
        interval: str,
        *,
        asset_class: str | None = None,
    ) -> dict[str, Any]:
        """Fetch price history from a specific provider.

        Crypto tickers are translated to the provider-specific format.
        """
        is_crypto = asset_class == "crypto"

        if is_crypto:
            from src.services.crypto_ticker import to_provider

            provider_ticker = to_provider(provider_name, ticker)
        else:
            provider_ticker = ticker

        if provider_name == "yfinance":
            import yfinance as yf

            stock = yf.Ticker(provider_ticker)
            hist = stock.history(period=period, interval=interval)
            if hist.empty:
                raise ValueError(f"No history for {provider_ticker}")
            return {
                "ticker": ticker,
                "period": period,
                "interval": interval,
                "prices": hist["Close"].tolist(),
                "dates": [d.isoformat() for d in hist.index],
                "volumes": hist["Volume"].tolist() if "Volume" in hist.columns else [],
            }

        elif provider_name == "polygon":
            from src.services.polygon_client import get_polygon_client

            client = get_polygon_client()
            if not client.is_available:
                raise ValueError("POLYGON_API_KEY not configured")

            if is_crypto:
                return client.get_crypto_price_history(
                    provider_ticker, period=period, interval=interval
                )

            return client.get_price_history(provider_ticker, period=period, interval=interval)

        elif provider_name == "tiingo":
            from src.services.tiingo_client import get_tiingo_client

            client = get_tiingo_client()
            if not client.is_available:
                raise ValueError("TIINGO_API_TOKEN not configured")

            if is_crypto:
                return client.get_crypto_price_history(
                    provider_ticker, period=period, interval=interval
                )

            return client.get_price_history(provider_ticker, period=period, interval=interval)

        elif provider_name == "fmp":
            from datetime import datetime as _dt
            from datetime import timedelta as _td

            from src.services.fmp_client import FMPClient

            fmp = FMPClient()
            period_map = {
                "1d": 1,
                "5d": 5,
                "1mo": 30,
                "3mo": 90,
                "6mo": 180,
                "1y": 365,
                "2y": 730,
                "5y": 1826,
                "10y": 3652,
            }
            days = period_map.get(period, 365)
            end = _dt.now()
            start = end - _td(days=days)
            bars = fmp.get_historical_prices(
                provider_ticker,
                from_date=start.strftime("%Y-%m-%d"),
                to_date=end.strftime("%Y-%m-%d"),
            )
            if not bars:
                raise ValueError(f"No FMP price history for {provider_ticker}")
            # FMP returns newest-first; reverse for chronological order
            bars = list(reversed(bars))
            return {
                "ticker": ticker,
                "period": period,
                "interval": interval,
                "prices": [b.get("close", 0) for b in bars],
                "dates": [b.get("date", "") for b in bars],
                "volumes": [b.get("volume", 0) for b in bars],
                "opens": [b.get("open", 0) for b in bars],
                "highs": [b.get("high", 0) for b in bars],
                "lows": [b.get("low", 0) for b in bars],
            }

        raise ValueError(f"Unknown provider: {provider_name}")

    def _call_quote(
        self, provider_name: str, ticker: str, *, asset_class: str | None = None
    ) -> dict[str, Any]:
        """Fetch a quote from a specific provider.

        Crypto tickers are translated to the provider-specific format.
        """
        is_crypto = asset_class == "crypto"

        if is_crypto:
            from src.services.crypto_ticker import to_provider

            provider_ticker = to_provider(provider_name, ticker)
        else:
            provider_ticker = ticker

        if provider_name == "yfinance":
            import yfinance as yf

            stock = yf.Ticker(provider_ticker)
            info = stock.info or {}
            price = (
                info.get("regularMarketPrice")
                or info.get("currentPrice")
                or info.get("previousClose")
                or 0
            )
            if not price:
                raise ValueError(f"No quote for {provider_ticker}")
            return {"ticker": ticker, "price": price, "info": info}

        elif provider_name == "polygon":
            from src.services.polygon_client import get_polygon_client

            client = get_polygon_client()
            if not client.is_available:
                raise ValueError("POLYGON_API_KEY not configured")

            if is_crypto:
                return client.get_crypto_quote(provider_ticker)

            return client.get_quote(provider_ticker)

        elif provider_name == "tiingo":
            from src.services.tiingo_client import get_tiingo_client

            client = get_tiingo_client()
            if not client.is_available:
                raise ValueError("TIINGO_API_TOKEN not configured")

            if is_crypto:
                return client.get_crypto_quote(provider_ticker)

            return client.get_quote(provider_ticker)

        elif provider_name == "fmp":
            from src.services.data_providers import get_data_provider

            p = get_data_provider()
            return p.get_quote(provider_ticker)

        raise ValueError(f"Unknown provider: {provider_name}")

    def _log_health(
        self,
        provider_name: str,
        success: bool,
        latency_ms: int = 0,
        error_type: str | None = None,
        error_message: str | None = None,
        ticker: str | None = None,
    ):
        """Log provider health (best-effort, never raises)."""
        try:
            logger.debug(
                f"DataProvider health: {provider_name} "
                f"{'OK' if success else 'FAIL'} {latency_ms}ms "
                f"{f'ticker={ticker}' if ticker else ''} "
                f"{f'error={error_type}' if error_type else ''}"
            )
        except Exception as e:
            logger.warning("Health logging failed for %s: %s", provider_name, e)

    def get_status(self) -> dict[str, Any]:
        """Get status of all provider circuit breakers."""
        from datetime import UTC, datetime

        return {
            name: {
                "state": circuit.state.value,
                "failure_count": circuit.failure_count,
                "success_count": circuit.successes,
                "last_failure": (
                    datetime.fromtimestamp(circuit.last_failure_time, tz=UTC).isoformat()
                    if circuit.last_failure_time
                    else None
                ),
            }
            for name, circuit in self._circuits.items()
        }

    def reset_circuit(self, provider_name: str):
        """Reset a provider's circuit breaker to CLOSED."""
        circuit = self._circuits.get(provider_name)
        if circuit:
            circuit.reset()
            logger.info(f"Data provider circuit {provider_name} reset")


# =============================================================================
# SINGLETON
# =============================================================================

_router: DataProviderRouter | None = None


def get_data_router() -> DataProviderRouter:
    """Get the global data provider router instance."""
    global _router
    if _router is None:
        _router = DataProviderRouter()
    return _router
