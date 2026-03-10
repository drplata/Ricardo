"""
Backtest Service

Provides backtesting capabilities for investment strategies using **real**
historical market data via yfinance and the BacktestEngine from
``src.models.backtesting``.

Replaces the earlier simulation-only implementation that fabricated returns
with ``numpy.random`` (see audit reports 2026-02-13, 2026-02-14).
"""

from __future__ import annotations

import asyncio
from datetime import UTC, date, datetime, timedelta
from typing import Any

import pandas as pd
import yfinance as yf

from src.database.strategy_models import InvestmentStrategy as Strategy
from src.models.backtesting import (
    BacktestConfig,
    BacktestEngine,
    BacktestResult,
    BuyAndHoldStrategy,
    MomentumStrategy,
    RSIStrategy,
    SMACrossoverStrategy,
)
from src.utils.logger import get_logger

logger = get_logger(__name__)

# ---------------------------------------------------------------------------
# Category → representative ticker basket (fallback when no aligned stocks)
# ---------------------------------------------------------------------------
_CATEGORY_TICKERS: dict[str, list[str]] = {
    "value": ["BRK-B", "JPM", "JNJ", "PG", "VZ", "IBM", "CVX", "XOM", "KO", "WMT"],
    "growth": ["NVDA", "AAPL", "MSFT", "GOOGL", "AMZN", "META", "TSLA", "CRM", "ADBE", "NFLX"],
    "momentum": ["NVDA", "AAPL", "MSFT", "GOOGL", "META", "AMD", "AVGO", "CRM", "ADBE", "NOW"],
    "income": ["JNJ", "PG", "KO", "PEP", "MCD", "VZ", "T", "XOM", "CVX", "IBM"],
    "quality": ["AAPL", "MSFT", "GOOGL", "UNH", "V", "MA", "JNJ", "PG", "HD", "ADBE"],
    "volatility": ["AAPL", "MSFT", "GOOGL", "AMZN", "META", "NVDA", "JPM", "BAC", "GS", "V"],
    "sector": ["XLK", "XLF", "XLV", "XLE", "XLI", "XLY", "XLP", "XLU", "XLRE", "XLB"],
    "esg": ["MSFT", "AAPL", "CRM", "ADBE", "NEE", "TSLA", "ENPH", "SEDG", "BEP", "DIS"],
    "thematic": ["NVDA", "AMD", "AVGO", "TSLA", "ENPH", "NET", "CRWD", "SNOW", "PLTR", "DDOG"],
    "macro": ["SPY", "TLT", "GLD", "UUP", "USO", "EEM", "VEA", "IEF", "DBC", "VNQ"],
    "quantitative": ["AAPL", "MSFT", "GOOGL", "AMZN", "META", "NVDA", "JPM", "V", "UNH", "HD"],
    "multi_factor": ["AAPL", "MSFT", "JNJ", "JPM", "V", "PG", "UNH", "HD", "MA", "NVDA"],
}
_DEFAULT_TICKERS = ["AAPL", "MSFT", "GOOGL", "AMZN", "JNJ", "JPM", "V", "PG", "UNH", "HD"]

# Max tickers to download per backtest (keep fast)
_MAX_TICKERS = 10


class BacktestService:
    """
    Service for backtesting investment strategies against real market data.

    Uses the real ``BacktestEngine`` from ``src.models.backtesting`` with
    historical prices fetched via yfinance.
    """

    def __init__(self):
        from src.services.macro_data_service import get_risk_free_rate

        self.risk_free_rate = get_risk_free_rate()

    # ------------------------------------------------------------------
    # Ticker resolution
    # ------------------------------------------------------------------

    @staticmethod
    def _get_tickers_for_strategy(strategy: Strategy, db=None) -> list[str]:
        """Resolve tickers for a strategy.

        Priority:
        1. Top-aligned tickers from ``StockStrategyAlignment`` (if *db* given)
        2. Category-based fallback from ``_CATEGORY_TICKERS``
        3. ``_DEFAULT_TICKERS``
        """
        # Try database alignments first
        if db is not None:
            try:
                from src.database.models import StockStrategyAlignment

                rows = (
                    db.query(StockStrategyAlignment.ticker)
                    .filter(
                        StockStrategyAlignment.strategy_id == strategy.id,
                        StockStrategyAlignment.alignment_score.isnot(None),
                    )
                    .order_by(StockStrategyAlignment.alignment_score.desc())
                    .limit(_MAX_TICKERS)
                    .all()
                )
                tickers = [r.ticker for r in rows if r.ticker]
                if len(tickers) >= 3:
                    return tickers
            except Exception as exc:
                logger.debug("Could not query aligned tickers: %s", exc)

        # Fallback to category basket
        cat_key = strategy.category.value.lower() if strategy.category else "balanced"
        return _CATEGORY_TICKERS.get(cat_key, _DEFAULT_TICKERS)[:_MAX_TICKERS]

    # ------------------------------------------------------------------
    # Historical price download
    # ------------------------------------------------------------------

    @staticmethod
    def _download_prices(
        tickers: list[str],
        start: date,
        end: date,
    ) -> pd.DataFrame:
        """Download close prices for *tickers* via DataProviderRouter (FMP-first).

        Returns a DataFrame indexed by date with one column per ticker.
        Tickers with no data are silently dropped.

        Provider priority: FMP → Polygon → Tiingo → yfinance (via
        DataProviderRouter circuit-breaker failover).  Falls back to
        direct yfinance batch download only when the router fails entirely.
        """
        # Primary: DataProviderRouter (FMP first, with circuit-breaker failover)
        close = BacktestService._try_provider_router_download(tickers, start, end)
        if close is not None and not close.empty and len(close) >= 5:
            return close

        # Fallback: direct yfinance batch download
        logger.warning(
            "DataProviderRouter failed for %s, falling back to direct yfinance",
            tickers[:3],
        )
        close = BacktestService._try_yfinance_download(tickers, start, end)
        if close is not None and not close.empty:
            return close

        return pd.DataFrame()

    @staticmethod
    def _try_yfinance_download(
        tickers: list[str],
        start: date,
        end: date,
    ) -> pd.DataFrame | None:
        """Attempt to download via yfinance with one retry."""
        import time as _time

        start_str = start.isoformat()
        end_str = (end + timedelta(days=1)).isoformat()  # yf end is exclusive

        for attempt in range(2):
            try:
                raw = yf.download(
                    tickers,
                    start=start_str,
                    end=end_str,
                    progress=False,
                    threads=True,
                )
            except Exception as exc:
                logger.warning("yfinance download attempt %d failed: %s", attempt + 1, exc)
                if attempt == 0:
                    _time.sleep(1)  # brief pause before retry
                    continue
                return None

            if raw is None or raw.empty:
                if attempt == 0:
                    _time.sleep(1)
                    continue
                return None

            # Extract Close prices
            if isinstance(raw.columns, pd.MultiIndex):
                close = raw["Close"]
            elif "Close" in raw.columns:
                close = raw[["Close"]]
                close.columns = tickers[:1]
            else:
                close = raw

            close = close.dropna(axis=1, how="all")
            close = close.ffill().bfill()
            return close

        return None

    @staticmethod
    def _try_provider_router_download(
        tickers: list[str],
        start: date,
        end: date,
    ) -> pd.DataFrame | None:
        """Primary: fetch per-ticker history via DataProviderRouter.

        The router uses FMP as the primary provider (paid, most reliable),
        with circuit-breaker failover to Polygon → Tiingo → yfinance.
        """
        try:
            from src.services.data_provider_router import DataProviderRouter

            router = DataProviderRouter()
        except Exception as exc:
            logger.warning("Could not initialise DataProviderRouter: %s", exc)
            return None

        # Convert date range to an approximate period string for the router
        days = (end - start).days
        if days <= 30:
            period = "1mo"
        elif days <= 90:
            period = "3mo"
        elif days <= 180:
            period = "6mo"
        elif days <= 365:
            period = "1y"
        elif days <= 730:
            period = "2y"
        elif days <= 1825:
            period = "5y"
        else:
            period = "max"

        frames: dict[str, pd.Series] = {}
        for ticker in tickers[:_MAX_TICKERS]:
            try:
                data = router.get_price_history(ticker, period=period, interval="1d")
                prices = data.get("prices", [])
                dates = data.get("dates", [])
                if prices and dates and len(prices) == len(dates):
                    idx = pd.to_datetime(dates, utc=True)
                    series = pd.Series(prices, index=idx, name=ticker, dtype=float)
                    # Filter to the requested range
                    series = series.loc[
                        (series.index >= pd.Timestamp(start, tz="UTC"))
                        & (series.index <= pd.Timestamp(end, tz="UTC"))
                    ]
                    if len(series) >= 5:
                        frames[ticker] = series
            except Exception as exc:
                logger.debug("Provider router failed for %s: %s", ticker, exc)

        if not frames:
            return None

        close = pd.DataFrame(frames)
        close = close.ffill().bfill()
        logger.info(
            "DataProviderRouter fallback returned %d rows × %d tickers",
            len(close),
            len(close.columns),
        )
        return close

    # ------------------------------------------------------------------
    # Alignment-score weights for score-weighted allocation
    # ------------------------------------------------------------------

    @staticmethod
    def _get_alignment_weights(
        strategy: Strategy,
        tickers: list[str],
        db=None,
    ) -> dict[str, float] | None:
        """Query ``StockStrategyAlignment`` scores and normalise to weights.

        Returns a dict mapping ticker → weight (summing to 1.0), or ``None``
        when scores are unavailable (caller should fall back to equal-weight).
        """
        if db is None:
            return None
        try:
            from src.database.models import StockStrategyAlignment

            rows = (
                db.query(
                    StockStrategyAlignment.ticker,
                    StockStrategyAlignment.alignment_score,
                )
                .filter(
                    StockStrategyAlignment.strategy_id == strategy.id,
                    StockStrategyAlignment.alignment_score.isnot(None),
                    StockStrategyAlignment.ticker.in_(tickers),
                )
                .all()
            )
            scores = {r.ticker: float(r.alignment_score) for r in rows if r.alignment_score}
            if not scores:
                return None
            total = sum(scores.values())
            if total <= 0:
                return None
            return {t: s / total for t, s in scores.items()}
        except Exception as exc:
            logger.debug("Could not query alignment weights: %s", exc)
            return None

    # ------------------------------------------------------------------
    # Preview entry point (no persisted strategy required)
    # ------------------------------------------------------------------

    async def run_preview(
        self,
        name: str,
        category: str,
        tickers: list[str] | None,
        start_date: date,
        end_date: date,
        initial_capital: float = 10000.0,
        benchmark: str = "SPY",
        mode: str = "buy_and_hold",
        weighting: str = "equal",
    ) -> dict[str, Any]:
        """
        Run a backtest preview without a persisted strategy.

        Uses an explicit ticker list or falls back to the category basket.
        Returns the same dict shape as :meth:`run`.
        """
        # Resolve tickers: explicit list → category basket → default
        if not tickers:
            cat_key = category.lower().replace(" ", "_")
            tickers = _CATEGORY_TICKERS.get(cat_key, _DEFAULT_TICKERS)[:_MAX_TICKERS]
        else:
            tickers = tickers[:_MAX_TICKERS]

        try:
            price_data = await asyncio.get_event_loop().run_in_executor(
                None, self._download_prices, tickers, start_date, end_date
            )
            if price_data is None or price_data.empty:
                return {"error": "No price data available for the selected tickers/period"}

            # Reuse the mode-specific runners with default params
            effective_params: dict[str, Any] = {}
            if mode == "momentum":
                result, engine = await self._run_momentum(
                    effective_params,
                    price_data,
                    initial_capital,
                    benchmark,
                    start_date,
                    end_date,
                )
            elif mode == "sma_crossover":
                result, engine = await self._run_sma_crossover(
                    effective_params,
                    price_data,
                    initial_capital,
                    benchmark,
                    start_date,
                    end_date,
                )
            elif mode == "rsi":
                result, engine = await self._run_rsi(
                    effective_params,
                    price_data,
                    initial_capital,
                    benchmark,
                    start_date,
                    end_date,
                )
            else:
                result, engine = await self._run_buy_and_hold(
                    price_data,
                    initial_capital,
                    benchmark,
                    start_date,
                    end_date,
                )

            return self._format_result(
                result,
                effective_params,
                initial_capital,
                mode=mode,
                weighting=weighting,
                engine=engine,
            )
        except Exception as exc:
            logger.error("Preview backtest failed for '%s': %s", name, exc, exc_info=True)
            return {"error": f"Preview backtest failed: {exc}"}

    # ------------------------------------------------------------------
    # Main entry point
    # ------------------------------------------------------------------

    async def run(
        self,
        strategy: Strategy,
        start_date: date,
        end_date: date,
        initial_capital: float = 10000.0,
        benchmark: str = "SPY",
        parameter_overrides: dict[str, Any] | None = None,
        db=None,
        mode: str = "buy_and_hold",
        weighting: str = "equal",
    ) -> dict[str, Any]:
        """
        Run a backtest for a strategy using real historical prices.

        Args:
            strategy: Strategy to backtest
            start_date: Start date for backtest
            end_date: End date for backtest
            initial_capital: Starting capital
            benchmark: Benchmark symbol for comparison
            parameter_overrides: Optional parameter overrides for this run
            db: Optional SQLAlchemy session for querying aligned tickers
            mode: ``"buy_and_hold"`` (default), ``"momentum"``,
                  ``"sma_crossover"``, or ``"rsi"``
            weighting: ``"equal"`` (default, 1/N) or ``"score"``
                       (alignment-score-proportional)

        Returns:
            Dict with backtest results (same shape as API contract)
        """
        try:
            effective_params = strategy.get_effective_parameters(parameter_overrides)

            # Resolve tickers
            tickers = self._get_tickers_for_strategy(strategy, db)

            # Download prices (CPU-bound I/O wrapped in executor)
            price_data = await asyncio.get_event_loop().run_in_executor(
                None, self._download_prices, tickers, start_date, end_date
            )

            if price_data.empty or len(price_data) < 5:
                logger.warning(
                    "Insufficient price data for %s (got %d rows), falling back to default tickers",
                    strategy.slug,
                    len(price_data),
                )
                price_data = await asyncio.get_event_loop().run_in_executor(
                    None, self._download_prices, _DEFAULT_TICKERS, start_date, end_date
                )
                if price_data.empty or len(price_data) < 5:
                    raise ValueError("Could not fetch sufficient price data for backtest")

            # ----- Route to strategy by mode --------------------------------
            if mode == "momentum":
                result, engine = await self._run_momentum(
                    effective_params,
                    price_data,
                    initial_capital,
                    benchmark,
                    start_date,
                    end_date,
                )
            elif mode == "sma_crossover":
                result, engine = await self._run_sma_crossover(
                    effective_params,
                    price_data,
                    initial_capital,
                    benchmark,
                    start_date,
                    end_date,
                )
            elif mode == "rsi":
                result, engine = await self._run_rsi(
                    effective_params,
                    price_data,
                    initial_capital,
                    benchmark,
                    start_date,
                    end_date,
                )
            else:
                # Default: buy_and_hold
                allocations: dict[str, float] | None = None
                if weighting == "score":
                    allocations = self._get_alignment_weights(
                        strategy, list(price_data.columns), db
                    )
                result, engine = await self._run_buy_and_hold(
                    price_data,
                    initial_capital,
                    benchmark,
                    start_date,
                    end_date,
                    allocations,
                )

            return self._format_result(
                result,
                effective_params,
                initial_capital,
                mode=mode,
                weighting=weighting,
                engine=engine,
            )

        except Exception as e:
            logger.error("Backtest error for %s: %s", strategy.slug, e)
            raise

    # ------------------------------------------------------------------
    # Mode runners
    # ------------------------------------------------------------------

    async def _run_momentum(
        self,
        effective_params: dict[str, Any],
        price_data: pd.DataFrame,
        initial_capital: float,
        benchmark: str,
        start_date: date,
        end_date: date,
    ) -> tuple[BacktestResult, BacktestEngine]:
        """Run the original momentum-trading backtest."""
        lookback = int(effective_params.get("momentum_lookback", 20))
        threshold = float(effective_params.get("momentum_threshold", 0.0))
        position_size = float(effective_params.get("max_position_size", 0.10))
        commission = float(effective_params.get("commission_rate", 0.001))
        slippage = float(effective_params.get("slippage_rate", 0.0005))

        config = BacktestConfig(
            initial_capital=initial_capital,
            commission_rate=commission,
            slippage_rate=slippage,
            max_position_size=position_size,
            benchmark_ticker=benchmark,
        )

        bt_strategy = MomentumStrategy(
            lookback=lookback,
            threshold=threshold,
            position_size=position_size,
        )

        engine = BacktestEngine(config)

        result: BacktestResult = await asyncio.get_event_loop().run_in_executor(
            None,
            engine.run,
            bt_strategy,
            price_data,
            datetime.combine(start_date, datetime.min.time(), tzinfo=UTC),
            datetime.combine(end_date, datetime.min.time(), tzinfo=UTC),
        )
        return result, engine

    async def _run_buy_and_hold(
        self,
        price_data: pd.DataFrame,
        initial_capital: float,
        benchmark: str,
        start_date: date,
        end_date: date,
        allocations: dict[str, float] | None = None,
    ) -> tuple[BacktestResult, BacktestEngine]:
        """Run a buy-and-hold backtest with whole shares."""
        # Extract first-bar prices for allocation computation
        first_bar = price_data.iloc[0]
        ticker_prices = {
            col: float(first_bar[col])
            for col in price_data.columns
            if pd.notna(first_bar[col]) and float(first_bar[col]) > 0
        }

        bt_strategy = BuyAndHoldStrategy(
            initial_capital=initial_capital,
            ticker_prices=ticker_prices,
            allocations=allocations,
        )

        config = BacktestConfig(
            initial_capital=initial_capital,
            commission_rate=0.001,  # 0.1% commission on entry
            slippage_rate=0.0005,  # 0.05% slippage on entry
            max_position_size=1.0,  # No per-position cap for B&H
            benchmark_ticker=benchmark,
        )

        # execution_delay=0 so orders execute at the same bar they're generated
        engine = BacktestEngine(config, execution_delay=0)

        result: BacktestResult = await asyncio.get_event_loop().run_in_executor(
            None,
            engine.run,
            bt_strategy,
            price_data,
            datetime.combine(start_date, datetime.min.time(), tzinfo=UTC),
            datetime.combine(end_date, datetime.min.time(), tzinfo=UTC),
        )
        return result, engine

    async def _run_sma_crossover(
        self,
        effective_params: dict[str, Any],
        price_data: pd.DataFrame,
        initial_capital: float,
        benchmark: str,
        start_date: date,
        end_date: date,
    ) -> tuple[BacktestResult, BacktestEngine]:
        """Run SMA crossover (golden/death cross) backtest."""
        short_window = int(effective_params.get("sma_short_window", 20))
        long_window = int(effective_params.get("sma_long_window", 50))
        position_size = float(effective_params.get("max_position_size", 0.10))
        commission = float(effective_params.get("commission_rate", 0.001))
        slippage = float(effective_params.get("slippage_rate", 0.0005))

        config = BacktestConfig(
            initial_capital=initial_capital,
            commission_rate=commission,
            slippage_rate=slippage,
            max_position_size=position_size,
            benchmark_ticker=benchmark,
        )

        bt_strategy = SMACrossoverStrategy(
            short_window=short_window,
            long_window=long_window,
            position_size=position_size,
        )

        engine = BacktestEngine(config)

        result: BacktestResult = await asyncio.get_event_loop().run_in_executor(
            None,
            engine.run,
            bt_strategy,
            price_data,
            datetime.combine(start_date, datetime.min.time(), tzinfo=UTC),
            datetime.combine(end_date, datetime.min.time(), tzinfo=UTC),
        )
        return result, engine

    async def _run_rsi(
        self,
        effective_params: dict[str, Any],
        price_data: pd.DataFrame,
        initial_capital: float,
        benchmark: str,
        start_date: date,
        end_date: date,
    ) -> tuple[BacktestResult, BacktestEngine]:
        """Run RSI mean-reversion backtest."""
        period = int(effective_params.get("rsi_period", 14))
        oversold = float(effective_params.get("rsi_oversold", 30.0))
        overbought = float(effective_params.get("rsi_overbought", 70.0))
        position_size = float(effective_params.get("max_position_size", 0.10))
        commission = float(effective_params.get("commission_rate", 0.001))
        slippage = float(effective_params.get("slippage_rate", 0.0005))

        config = BacktestConfig(
            initial_capital=initial_capital,
            commission_rate=commission,
            slippage_rate=slippage,
            max_position_size=position_size,
            benchmark_ticker=benchmark,
        )

        bt_strategy = RSIStrategy(
            period=period,
            oversold=oversold,
            overbought=overbought,
            position_size=position_size,
        )

        engine = BacktestEngine(config)

        result: BacktestResult = await asyncio.get_event_loop().run_in_executor(
            None,
            engine.run,
            bt_strategy,
            price_data,
            datetime.combine(start_date, datetime.min.time(), tzinfo=UTC),
            datetime.combine(end_date, datetime.min.time(), tzinfo=UTC),
        )
        return result, engine

    # ------------------------------------------------------------------
    # Result formatting — preserve the existing API contract
    # ------------------------------------------------------------------

    @staticmethod
    def _clamp(value: float, lo: float, hi: float) -> float:
        """Clamp a value to [lo, hi] to prevent nonsensical display values."""
        return max(lo, min(hi, value))

    @staticmethod
    def _ts_to_str(ts: Any) -> str:
        """Convert a timestamp/date to an ISO date string."""
        return str(ts.date()) if hasattr(ts, "date") else str(ts)

    @staticmethod
    def _build_curves(
        result: BacktestResult,
        initial_capital: float,
    ) -> tuple[list[dict[str, Any]], list[dict[str, Any]]]:
        """Build equity and benchmark curve lists from a BacktestResult."""
        equity_curve: list[dict[str, Any]] = []
        if result.equity_curve is not None and not result.equity_curve.empty:
            for ts, val in result.equity_curve.items():
                equity_curve.append(
                    {"date": BacktestService._ts_to_str(ts), "value": round(float(val), 2)}
                )

        benchmark_curve: list[dict[str, Any]] = []
        if result.benchmark_equity_curve is not None and not result.benchmark_equity_curve.empty:
            for ts, val in result.benchmark_equity_curve.items():
                benchmark_curve.append(
                    {"date": BacktestService._ts_to_str(ts), "value": round(float(val), 2)}
                )
        elif result.benchmark_return is not None and equity_curve:
            bench_total = float(result.benchmark_return)
            n = len(equity_curve)
            for i, pt in enumerate(equity_curve):
                frac = i / max(n - 1, 1)
                bench_val = initial_capital * (1 + bench_total * frac)
                benchmark_curve.append({"date": pt["date"], "value": round(bench_val, 2)})

        return equity_curve, benchmark_curve

    @staticmethod
    def _build_trades(result: BacktestResult) -> list[dict[str, Any]]:
        """Build serialised trade list from BacktestResult."""
        trades: list[dict[str, Any]] = []
        for t in result.trades:
            trades.append(
                {
                    "ticker": t.ticker,
                    "entry_date": BacktestService._ts_to_str(t.entry_date),
                    "exit_date": BacktestService._ts_to_str(t.exit_date),
                    "entry_price": round(t.entry_price, 2),
                    "exit_price": round(t.exit_price, 2),
                    "shares": int(t.quantity),
                    "pnl": round(t.pnl, 2),
                    "pnl_percent": round(t.pnl_pct * 100, 2),
                    "side": t.side.value if hasattr(t.side, "value") else str(t.side),
                }
            )
        return trades

    @staticmethod
    def _build_positions(
        engine: BacktestEngine | None,
    ) -> tuple[list[dict[str, Any]], float | None]:
        """Build positions snapshot and idle cash from engine state."""
        positions: list[dict[str, Any]] = []
        idle_cash: float | None = None
        if not engine or not engine.portfolio:
            return positions, idle_cash

        portfolio = engine.portfolio
        idle_cash = round(portfolio.cash, 2)
        for ticker, pos in portfolio.positions.items():
            entry_price = pos.avg_cost
            current_price = pos.market_value / pos.quantity if pos.quantity else 0
            current_value = pos.market_value
            gain_pct = ((current_price - entry_price) / entry_price * 100) if entry_price else 0
            positions.append(
                {
                    "ticker": ticker,
                    "shares": int(pos.quantity),
                    "weight": round(current_value / (portfolio.equity or 1) * 100, 2),
                    "entry_price": round(entry_price, 2),
                    "current_price": round(current_price, 2),
                    "current_value": round(current_value, 2),
                    "gain_pct": round(gain_pct, 2),
                }
            )
        positions.sort(key=lambda p: p["current_value"], reverse=True)
        return positions, idle_cash

    @staticmethod
    def _build_period_returns(
        series: Any,
    ) -> list[dict[str, Any]]:
        """Convert a monthly/yearly return Series to a list of dicts."""
        if series is None or (hasattr(series, "empty") and series.empty):
            return []
        return [
            {"period": str(idx), "return_pct": round(float(val) * 100, 2)}
            for idx, val in series.items()
        ]

    @staticmethod
    def _format_result(
        result: BacktestResult,
        effective_params: dict[str, Any],
        initial_capital: float,
        *,
        mode: str = "buy_and_hold",
        weighting: str = "equal",
        engine: BacktestEngine | None = None,
    ) -> dict[str, Any]:
        """Convert ``BacktestResult`` to the dict format the API route expects."""

        is_bh = mode == "buy_and_hold"

        final_value = initial_capital * (1 + result.total_return)
        total_return_dollars = final_value - initial_capital

        equity_curve, benchmark_curve = BacktestService._build_curves(result, initial_capital)

        _c = BacktestService._clamp

        payload: dict[str, Any] = {
            "mode": mode,
            "weighting": weighting,
            "effective_parameters": effective_params,
            "final_value": round(final_value, 2),
            "total_return": round(total_return_dollars, 2),
            # All percentage fields are sent as percentage numbers (72.01 = 72.01%)
            # so the frontend can display them directly without conversion.
            "total_return_percent": round(result.total_return * 100, 2),
            "annualized_return": round(result.cagr * 100, 2),
            "sharpe_ratio": round(result.sharpe_ratio, 2),
            "sortino_ratio": round(result.sortino_ratio, 2),
            "calmar_ratio": round(_c(result.calmar_ratio, -99.99, 99.99), 2),
            "max_drawdown": round(-abs(result.max_drawdown) * 100, 2),
            "volatility": round(_c(result.volatility * 100, 0, 999.99), 2),
            "downside_volatility": round(_c(result.downside_volatility * 100, 0, 999.99), 2),
            # Risk metrics
            "var_95": round(result.var_95 * 100, 4),
            "cvar_95": round(result.cvar_95 * 100, 4),
            "parametric_var_95": round(result.parametric_var_95 * 100, 4),
            "parametric_var_99": round(result.parametric_var_99 * 100, 4),
            # Benchmark comparison
            "benchmark_return": round(result.benchmark_return * 100, 2)
            if result.benchmark_return is not None
            else None,
            "alpha": round(_c(result.alpha * 100, -999.99, 999.99), 2)
            if result.alpha is not None
            else None,
            "beta": round(_c(result.beta, -10.0, 10.0), 2) if result.beta is not None else None,
            "r_squared": round(result.r_squared, 4),
            "treynor_ratio": round(_c(result.treynor_ratio, -99.99, 99.99), 4)
            if result.beta is not None
            else None,
            "information_ratio": round(_c(result.information_ratio, -99.99, 99.99), 2)
            if result.information_ratio is not None
            else None,
            # Drawdown detail
            "avg_drawdown": round(result.avg_drawdown * 100, 2),
            "recovery_time_days": round(result.recovery_time_days, 1),
            # Trading stats
            "profit_factor": round(_c(result.profit_factor, 0, 999.99), 2),
            "avg_holding_period": round(result.avg_holding_period, 1),
            # Period breakdowns
            "monthly_returns": BacktestService._build_period_returns(result.monthly_returns),
            "yearly_returns": BacktestService._build_period_returns(result.yearly_returns),
            # Time series
            "equity_curve": equity_curve,
            "benchmark_curve": benchmark_curve,
        }

        # Trading metrics — null for buy-and-hold, populated for active strategies
        if is_bh:
            positions, idle_cash = BacktestService._build_positions(engine)
            payload["win_rate"] = None
            payload["trade_count"] = None
            payload["trades"] = []
            payload["positions"] = positions
            payload["idle_cash"] = idle_cash
        else:
            payload["win_rate"] = round(result.win_rate * 100, 2)
            payload["trade_count"] = result.total_trades
            payload["trades"] = BacktestService._build_trades(result)
            payload["positions"] = None
            payload["idle_cash"] = None

        return payload
