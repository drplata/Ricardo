"""
Backtesting Engine

High-performance backtesting framework for investment strategies.
Supports transaction costs, slippage, position sizing, and walk-forward optimization.
"""

from abc import ABC, abstractmethod
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from enum import StrEnum
from typing import Any

import numpy as np
import pandas as pd

from src.config.constants import RISK_FREE_RATE as _FALLBACK_RATE
from src.utils.logger import get_logger

logger = get_logger(__name__)


class OrderType(StrEnum):
    """Order types supported by the backtest engine.

    Only MARKET orders are currently executed. The engine fills all orders
    at the next bar's price (T+1) with slippage applied.
    """

    MARKET = "market"


class OrderSide(StrEnum):
    """Order side."""

    BUY = "buy"
    SELL = "sell"


@dataclass
class Order:
    """Represents a trading order."""

    ticker: str
    side: OrderSide
    quantity: float
    order_type: OrderType = OrderType.MARKET
    limit_price: float | None = None
    stop_price: float | None = None
    timestamp: datetime = None
    filled: bool = False
    fill_price: float = 0.0
    fill_timestamp: datetime = None
    commission: float = 0.0
    slippage: float = 0.0


@dataclass
class Position:
    """Represents a portfolio position."""

    ticker: str
    quantity: float
    avg_cost: float
    market_value: float = 0.0
    unrealized_pnl: float = 0.0
    realized_pnl: float = 0.0
    entry_date: datetime | None = None  # Track when position was opened

    @property
    def total_cost(self) -> float:
        return self.quantity * self.avg_cost


@dataclass
class Trade:
    """Represents a completed trade."""

    ticker: str
    side: OrderSide
    quantity: float
    entry_price: float
    exit_price: float
    entry_date: datetime
    exit_date: datetime
    pnl: float
    pnl_pct: float
    holding_days: int
    commission: float = 0.0

    @property
    def is_winner(self) -> bool:
        return self.pnl > 0


@dataclass
class BacktestConfig:
    """Backtesting configuration."""

    initial_capital: float = 100_000.0
    commission_rate: float = 0.001  # 0.1% per trade
    slippage_rate: float = 0.0005  # 0.05% slippage
    max_position_size: float = 0.10  # 10% max per position
    allow_shorting: bool = False
    benchmark_ticker: str = "SPY"


@dataclass
class BacktestResult:
    """Complete backtest results."""

    # Time series
    equity_curve: pd.Series
    returns: pd.Series
    drawdown: pd.Series

    # Performance metrics
    total_return: float
    cagr: float
    sharpe_ratio: float
    sortino_ratio: float
    max_drawdown: float
    calmar_ratio: float

    # Risk metrics
    volatility: float
    downside_volatility: float
    var_95: float
    cvar_95: float

    # Trading metrics
    total_trades: int
    winning_trades: int
    losing_trades: int
    win_rate: float
    avg_win: float
    avg_loss: float
    profit_factor: float
    avg_holding_period: float

    # Extended risk metrics (defaulted)
    parametric_var_95: float = 0.0
    parametric_var_99: float = 0.0
    treynor_ratio: float = 0.0
    r_squared: float = 0.0
    avg_drawdown: float = 0.0
    recovery_time_days: float = 0.0

    # Benchmark comparison
    benchmark_return: float = None
    alpha: float = None
    beta: float = None
    information_ratio: float = None
    benchmark_equity_curve: pd.Series = None

    # Trade history
    trades: list[Trade] = field(default_factory=list)

    # Monthly/yearly returns
    monthly_returns: pd.Series = None
    yearly_returns: pd.Series = None


class Portfolio:
    """
    Portfolio management for backtesting.

    Tracks positions, cash, and handles order execution.
    """

    def __init__(self, config: BacktestConfig):
        self.config = config
        self.cash = config.initial_capital
        self.positions: dict[str, Position] = {}
        self.pending_orders: list[Order] = []
        self.executed_orders: list[Order] = []
        self.trades: list[Trade] = []
        self._position_history: dict[str, list[tuple[datetime, float, float]]] = {}

    @property
    def equity(self) -> float:
        """Total portfolio value (cash + positions)."""
        position_value = sum(p.market_value for p in self.positions.values())
        return self.cash + position_value

    def update_prices(self, prices: dict[str, float], timestamp: datetime):
        """Update position market values with current prices."""
        for ticker, position in self.positions.items():
            if ticker in prices:
                position.market_value = position.quantity * prices[ticker]
                position.unrealized_pnl = position.market_value - position.total_cost

    def submit_order(self, order: Order):
        """Submit an order for execution."""
        order.timestamp = order.timestamp or datetime.now(UTC)
        self.pending_orders.append(order)

    def execute_orders(self, prices: dict[str, float], timestamp: datetime):
        """Execute pending orders at current prices."""
        executed = []

        for order in self.pending_orders:
            if order.ticker not in prices:
                logger.warning(f"No price for {order.ticker}, order skipped")
                continue

            price = prices[order.ticker]

            # Apply slippage
            if order.side == OrderSide.BUY:
                fill_price = price * (1 + self.config.slippage_rate)
            else:
                fill_price = price * (1 - self.config.slippage_rate)

            # Calculate commission
            trade_value = order.quantity * fill_price
            commission = trade_value * self.config.commission_rate

            # Check if we can execute
            if order.side == OrderSide.BUY:
                # Enforce max position size to prevent over-concentration
                if self.config.max_position_size < 1.0:
                    max_pos_val = self.config.max_position_size * self.equity
                    existing_val = (
                        self.positions[order.ticker].market_value
                        if order.ticker in self.positions
                        else 0.0
                    )
                    capacity = max_pos_val - existing_val
                    if capacity <= 0:
                        continue
                    size_limit = int(capacity / fill_price)
                    if size_limit < 1:
                        continue
                    if size_limit < order.quantity:
                        order.quantity = size_limit
                        trade_value = order.quantity * fill_price
                        commission = trade_value * self.config.commission_rate

                total_cost = trade_value + commission
                if total_cost > self.cash:
                    # Adjust quantity to fit available cash
                    max_qty = (self.cash - commission) / fill_price
                    if max_qty < 1:
                        continue
                    order.quantity = int(max_qty)
                    trade_value = order.quantity * fill_price
                    commission = trade_value * self.config.commission_rate
                    total_cost = trade_value + commission

                self.cash -= total_cost

                if order.ticker in self.positions:
                    pos = self.positions[order.ticker]
                    new_qty = pos.quantity + order.quantity
                    pos.avg_cost = (pos.total_cost + trade_value) / new_qty
                    pos.quantity = new_qty
                    pos.market_value = new_qty * fill_price
                    pos.unrealized_pnl = pos.market_value - pos.total_cost
                else:
                    self.positions[order.ticker] = Position(
                        ticker=order.ticker,
                        quantity=order.quantity,
                        avg_cost=fill_price,
                        market_value=order.quantity * fill_price,
                        entry_date=timestamp,
                    )

            else:  # SELL
                if order.ticker not in self.positions:
                    if not self.config.allow_shorting:
                        continue
                    # Short sell
                    self.positions[order.ticker] = Position(
                        ticker=order.ticker, quantity=-order.quantity, avg_cost=fill_price
                    )
                    self.cash += trade_value - commission
                else:
                    pos = self.positions[order.ticker]
                    sell_qty = min(order.quantity, pos.quantity)

                    # Calculate realized P&L
                    pnl = (fill_price - pos.avg_cost) * sell_qty
                    pos.realized_pnl += pnl

                    # Compute real holding period from entry_date
                    entry_dt = pos.entry_date or (timestamp - timedelta(days=1))
                    holding_days = max(1, (timestamp - entry_dt).days)

                    # Create trade record
                    trade = Trade(
                        ticker=order.ticker,
                        side=OrderSide.SELL,
                        quantity=sell_qty,
                        entry_price=pos.avg_cost,
                        exit_price=fill_price,
                        entry_date=entry_dt,
                        exit_date=timestamp,
                        pnl=pnl - commission,
                        pnl_pct=(fill_price - pos.avg_cost) / pos.avg_cost,
                        holding_days=holding_days,
                        commission=commission,
                    )
                    self.trades.append(trade)

                    self.cash += trade_value - commission

                    pos.quantity -= sell_qty
                    if pos.quantity <= 0:
                        del self.positions[order.ticker]

            order.filled = True
            order.fill_price = fill_price
            order.fill_timestamp = timestamp
            order.commission = commission
            executed.append(order)

        self.executed_orders.extend(executed)
        self.pending_orders = [o for o in self.pending_orders if not o.filled]

        return executed


class Strategy(ABC):
    """
    Base class for trading strategies.

    Implement generate_signals() to create custom strategies.
    """

    def __init__(self, name: str = "Strategy"):
        self.name = name
        self._params: dict[str, Any] = {}

    @abstractmethod
    def generate_signals(
        self, data: pd.DataFrame, current_positions: dict[str, Position], timestamp: datetime
    ) -> list[Order]:
        """
        Generate trading signals based on market data.

        Args:
            data: Historical OHLCV data up to current timestamp
            current_positions: Current portfolio positions
            timestamp: Current simulation timestamp

        Returns:
            List of orders to execute
        """
        pass

    def set_params(self, **params):
        """Set strategy parameters."""
        self._params.update(params)

    def get_params(self) -> dict[str, Any]:
        """Get strategy parameters."""
        return self._params.copy()


class MomentumStrategy(Strategy):
    """
    Simple momentum strategy for testing.

    Buys assets with positive momentum, sells with negative.
    """

    def __init__(self, lookback: int = 20, threshold: float = 0.0, position_size: float = 0.1):
        super().__init__("Momentum")
        self.lookback = lookback
        self.threshold = threshold
        self.position_size = position_size

    def generate_signals(
        self, data: pd.DataFrame, current_positions: dict[str, Position], timestamp: datetime
    ) -> list[Order]:
        orders = []

        # Get momentum (return over lookback period)
        for col in data.columns:
            if col == "Date" or "_" in col:  # Skip non-price columns
                continue

            prices = data[col].dropna()
            if len(prices) < self.lookback:
                continue

            momentum = prices.iloc[-1] / prices.iloc[-self.lookback] - 1

            ticker = col.replace("_Close", "") if "_Close" in col else col

            if momentum > self.threshold:
                # Buy signal
                if ticker not in current_positions:
                    orders.append(
                        Order(
                            ticker=ticker,
                            side=OrderSide.BUY,
                            quantity=100,  # Will be adjusted by portfolio
                            order_type=OrderType.MARKET,
                            timestamp=timestamp,
                        )
                    )
            elif momentum < -self.threshold:
                # Sell signal
                if ticker in current_positions:
                    orders.append(
                        Order(
                            ticker=ticker,
                            side=OrderSide.SELL,
                            quantity=current_positions[ticker].quantity,
                            order_type=OrderType.MARKET,
                            timestamp=timestamp,
                        )
                    )

        return orders


class SMACrossoverStrategy(Strategy):
    """Simple / Exponential Moving Average crossover strategy.

    Enters long when the short-window SMA crosses **above** the long-window
    SMA (golden cross) and exits when the short crosses **below** (death cross).
    """

    def __init__(
        self,
        short_window: int = 20,
        long_window: int = 50,
        position_size: float = 0.1,
    ):
        super().__init__("SMA Crossover")
        self.short_window = short_window
        self.long_window = long_window
        self.position_size = position_size

    def generate_signals(
        self,
        data: pd.DataFrame,
        current_positions: dict[str, Position],
        timestamp: datetime,
    ) -> list[Order]:
        orders: list[Order] = []

        if len(data) < self.long_window + 1:
            return orders

        for col in data.columns:
            if col == "Date" or "_" in col:
                continue

            prices = data[col].dropna()
            if len(prices) < self.long_window + 1:
                continue

            sma_short = prices.iloc[-self.short_window :].mean()
            sma_long = prices.iloc[-self.long_window :].mean()
            prev_short = prices.iloc[-self.short_window - 1 : -1].mean()
            prev_long = prices.iloc[-self.long_window - 1 : -1].mean()

            ticker = col.replace("_Close", "") if "_Close" in col else col

            # Golden cross — short crosses above long
            if prev_short <= prev_long and sma_short > sma_long:
                if ticker not in current_positions:
                    orders.append(
                        Order(
                            ticker=ticker,
                            side=OrderSide.BUY,
                            quantity=100,
                            order_type=OrderType.MARKET,
                            timestamp=timestamp,
                        )
                    )
            # Death cross — short crosses below long
            elif prev_short >= prev_long and sma_short < sma_long:
                if ticker in current_positions:
                    orders.append(
                        Order(
                            ticker=ticker,
                            side=OrderSide.SELL,
                            quantity=current_positions[ticker].quantity,
                            order_type=OrderType.MARKET,
                            timestamp=timestamp,
                        )
                    )

        return orders


class RSIStrategy(Strategy):
    """Relative Strength Index mean-reversion strategy.

    Buys when RSI drops below the *oversold* threshold (default 30)
    and sells when it rises above the *overbought* threshold (default 70).
    """

    def __init__(
        self,
        period: int = 14,
        oversold: float = 30.0,
        overbought: float = 70.0,
        position_size: float = 0.1,
    ):
        super().__init__("RSI")
        self.period = period
        self.oversold = oversold
        self.overbought = overbought
        self.position_size = position_size

    @staticmethod
    def _compute_rsi(prices: pd.Series, period: int) -> float:
        """Compute the current RSI value from a price series."""
        if len(prices) < period + 1:
            return 50.0  # neutral default
        deltas = prices.diff().iloc[1:]
        gains = deltas.clip(lower=0)
        losses = -deltas.clip(upper=0)
        avg_gain = gains.iloc[-period:].mean()
        avg_loss = losses.iloc[-period:].mean()
        if avg_loss == 0:
            return 100.0
        rs = avg_gain / avg_loss
        return 100.0 - (100.0 / (1.0 + rs))

    def generate_signals(
        self,
        data: pd.DataFrame,
        current_positions: dict[str, Position],
        timestamp: datetime,
    ) -> list[Order]:
        orders: list[Order] = []

        for col in data.columns:
            if col == "Date" or "_" in col:
                continue

            prices = data[col].dropna()
            if len(prices) < self.period + 2:
                continue

            rsi = self._compute_rsi(prices, self.period)
            ticker = col.replace("_Close", "") if "_Close" in col else col

            if rsi < self.oversold and ticker not in current_positions:
                orders.append(
                    Order(
                        ticker=ticker,
                        side=OrderSide.BUY,
                        quantity=100,
                        order_type=OrderType.MARKET,
                        timestamp=timestamp,
                    )
                )
            elif rsi > self.overbought and ticker in current_positions:
                orders.append(
                    Order(
                        ticker=ticker,
                        side=OrderSide.SELL,
                        quantity=current_positions[ticker].quantity,
                        order_type=OrderType.MARKET,
                        timestamp=timestamp,
                    )
                )

        return orders


class BuyAndHoldStrategy(Strategy):
    """Buy-and-hold with whole shares — buy at day 1, hold until end.

    Allocation is computed once at construction time so ``generate_signals``
    can simply emit pre-computed orders on its first call and return ``[]``
    for every subsequent bar.

    Supports equal-weight (``allocations=None``) and score-weighted
    (``allocations={ticker: weight}``) modes.  A greedy second pass
    minimises idle cash by buying one more share of the cheapest
    affordable stock until cash is exhausted.
    """

    def __init__(
        self,
        initial_capital: float,
        ticker_prices: dict[str, float],
        allocations: dict[str, float] | None = None,
    ):
        super().__init__("BuyAndHold")
        self._orders: list[tuple[str, int]] = []
        self._has_bought = False
        self.idle_cash = 0.0

        tickers = [t for t, p in ticker_prices.items() if p > 0 and not pd.isna(p)]
        if not tickers:
            self.idle_cash = initial_capital
            return

        # --- weights --------------------------------------------------------
        if allocations:
            weights = {t: allocations.get(t, 0) for t in tickers}
        else:
            weights = {t: 1.0 / len(tickers) for t in tickers}
        total_w = sum(weights.values()) or 1.0
        weights = {t: w / total_w for t, w in weights.items()}

        # --- first pass: whole shares per target allocation ------------------
        remaining = initial_capital
        holdings: dict[str, int] = {}
        for ticker in tickers:
            price = ticker_prices[ticker]
            target = initial_capital * weights[ticker]
            qty = int(target / price)
            if qty >= 1:
                holdings[ticker] = qty
                remaining -= qty * price

        # --- second pass: greedy — keep buying cheapest affordable share ----
        # Loop until no single share can be purchased with remaining cash.
        while remaining > 0:
            cheapest = None
            cheapest_price = remaining + 1  # sentinel
            for t in tickers:
                p = ticker_prices[t]
                if p <= remaining and p < cheapest_price:
                    cheapest = t
                    cheapest_price = p
            if cheapest is None:
                break
            holdings[cheapest] = holdings.get(cheapest, 0) + 1
            remaining -= cheapest_price

        self._orders = [(t, q) for t, q in holdings.items() if q > 0]
        self.idle_cash = remaining

    # --- store weights so the service layer can include them in the response -
    @property
    def planned_orders(self) -> list[tuple[str, int]]:
        """Return the pre-computed ``(ticker, qty)`` pairs."""
        return list(self._orders)

    def generate_signals(
        self,
        data: pd.DataFrame,
        current_positions: dict[str, Position],
        timestamp: datetime,
    ) -> list[Order]:
        if self._has_bought:
            return []
        self._has_bought = True

        return [
            Order(
                ticker=ticker,
                side=OrderSide.BUY,
                quantity=qty,
                order_type=OrderType.MARKET,
                timestamp=timestamp,
            )
            for ticker, qty in self._orders
        ]


class BacktestEngine:
    """
    High-performance backtesting engine.

    Features:
    - Event-driven simulation with T+1 execution (no look-ahead bias)
    - Transaction cost modeling
    - Position sizing
    - Walk-forward optimization
    - Performance analytics

    IMPORTANT: Orders generated on bar T are executed at bar T+1 to prevent
    look-ahead bias. This is the industry-standard approach.
    """

    def __init__(
        self,
        config: BacktestConfig = None,
        execution_delay: int = 1,
        macro_service: object | None = None,
    ):
        """
        Initialize backtest engine.

        Args:
            config: Backtest configuration
            execution_delay: Bars to wait before executing orders (default 1 = T+1 execution)
            macro_service: Optional MacroDataService for live risk-free rate
        """
        self.config = config or BacktestConfig()
        self.portfolio = None
        self._results: BacktestResult = None
        self.execution_delay = execution_delay
        self._pending_orders_queue: list[tuple[int, Order]] = []  # (execution_bar, order)
        self._macro = macro_service

    def _calculate_benchmark_stats(
        self,
        data: pd.DataFrame,
        returns: pd.Series,
        initial_capital: float | None = None,
    ) -> tuple[float | None, float | None, float | None, float | None, pd.Series | None]:
        """Download benchmark data and compute return, alpha, beta, information ratio,
        and the benchmark equity curve (normalised to *initial_capital*).

        Uses DataProviderRouter (FMP → Polygon → Tiingo → yfinance) for reliable
        price history, falling back to direct yfinance if the router is unavailable.

        Returns:
            (benchmark_return, alpha, beta, information_ratio, bench_equity) — all
            None on failure.
        """
        bench_close = self._fetch_benchmark_close(data)
        if bench_close is None or len(bench_close) < 30:
            return None, None, None, None, None

        try:
            bench_returns = bench_close.pct_change().dropna()

            aligned_returns, aligned_bench = returns.align(bench_returns, join="inner")

            if len(aligned_returns) <= 30:
                return None, None, None, None, None

            benchmark_return = (1 + aligned_bench).prod() - 1

            cov = np.cov(aligned_returns, aligned_bench)
            beta = cov[0, 1] / cov[1, 1] if cov[1, 1] != 0 else 0
            alpha = aligned_returns.mean() * 252 - beta * aligned_bench.mean() * 252

            tracking_error = (aligned_returns - aligned_bench).std() * np.sqrt(252)
            excess_return = aligned_returns.mean() * 252 - aligned_bench.mean() * 252
            information_ratio = excess_return / tracking_error if tracking_error > 0 else 0

            # Build benchmark equity curve (normalise to initial capital)
            cap = initial_capital or self.config.initial_capital
            bench_equity = (bench_close / bench_close.iloc[0]) * cap

            return benchmark_return, alpha, beta, information_ratio, bench_equity
        except Exception as e:
            logger.warning("Could not calculate benchmark stats: %s", e)
            return None, None, None, None, None

    def _fetch_benchmark_close(self, data: pd.DataFrame) -> pd.Series | None:
        """Fetch benchmark close prices using DataProviderRouter with 4-level failover.

        Falls back to direct yfinance if the router is unavailable.
        Returns a DatetimeIndex-aligned pd.Series of close prices, or None.
        """
        ticker = self.config.benchmark_ticker
        start = data.index[0]
        end = data.index[-1]
        period = self._days_to_period((end - start).days if hasattr(end - start, "days") else 365)

        # Attempt 1: DataProviderRouter (FMP → Polygon → Tiingo → yfinance)
        result = self._fetch_via_router(ticker, period, data)
        if result is not None:
            return result

        # Attempt 2: Direct yfinance fallback
        return self._fetch_via_yfinance(ticker, start, end)

    @staticmethod
    def _days_to_period(days: int) -> str:
        """Convert a day count to the closest DataProviderRouter period string."""
        thresholds = [
            (35, "1mo"),
            (100, "3mo"),
            (200, "6mo"),
            (400, "1y"),
            (800, "2y"),
            (2000, "5y"),
        ]
        for limit, period in thresholds:
            if days <= limit:
                return period
        return "10y"

    @staticmethod
    def _align_tz(bench_index: pd.DatetimeIndex, data_index: pd.Index) -> pd.DatetimeIndex:
        """Align benchmark index timezone with the strategy data index."""
        data_tz = getattr(data_index, "tz", None)
        bench_tz = getattr(bench_index, "tz", None)

        if data_tz is not None:
            if bench_tz is None:
                return bench_index.tz_localize(data_tz)
            return bench_index.tz_convert(data_tz)
        if bench_tz is not None:
            return bench_index.tz_localize(None)
        return bench_index

    def _fetch_via_router(self, ticker: str, period: str, data: pd.DataFrame) -> pd.Series | None:
        """Try DataProviderRouter for benchmark price history."""
        try:
            from src.services.data_provider_router import DataProviderRouter

            router = DataProviderRouter()
            result = router.get_price_history(ticker, period=period, interval="1d")

            if "error" in result or not result.get("prices") or not result.get("dates"):
                return None

            parsed_dates = pd.to_datetime(result["dates"], utc=True, errors="coerce")
            bench_close = pd.Series(result["prices"], index=parsed_dates, dtype=float).dropna()
            bench_close.index = self._align_tz(bench_close.index, data.index)

            if len(bench_close) <= 30:
                return None

            logger.info(
                "Benchmark %s loaded via DataProviderRouter (%s): %d points",
                ticker,
                result.get("_provider", "unknown"),
                len(bench_close),
            )
            return bench_close
        except Exception as e:
            logger.warning("DataProviderRouter benchmark fetch failed for %s: %s", ticker, e)
            return None

    @staticmethod
    def _fetch_via_yfinance(ticker: str, start: Any, end: Any) -> pd.Series | None:
        """Try direct yfinance download for benchmark price history."""
        try:
            import yfinance as yf

            bench = yf.download(ticker, start=start, end=end, progress=False)
            if bench.empty:
                return None

            if isinstance(bench.columns, pd.MultiIndex):
                bench_close = bench["Close"][ticker]
            else:
                bench_close = bench["Close"]

            if len(bench_close) <= 30:
                return None

            logger.info("Benchmark %s loaded via yfinance: %d points", ticker, len(bench_close))
            return bench_close
        except Exception as e:
            logger.warning("yfinance benchmark fetch failed for %s: %s", ticker, e)
            return None

    @staticmethod
    def _normalize_date_tz(dt: datetime | None, index_tz_aware: bool) -> datetime | None:
        """Align a datetime's tz-awareness with the DataFrame index."""
        if dt is None:
            return None
        if index_tz_aware and dt.tzinfo is None:
            return dt.replace(tzinfo=UTC)
        if not index_tz_aware and dt.tzinfo is not None:
            return dt.replace(tzinfo=None)
        return dt

    def run(
        self,
        strategy: Strategy,
        data: pd.DataFrame,
        start_date: datetime = None,
        end_date: datetime = None,
    ) -> BacktestResult:
        """
        Run backtest simulation.

        Args:
            strategy: Trading strategy to test
            data: Historical price data (DataFrame with date index)
            start_date: Start of backtest period
            end_date: End of backtest period

        Returns:
            BacktestResult with full analytics
        """
        # Prepare data — normalize timezone awareness for comparison
        idx_tz_aware = hasattr(data.index, "tz") and data.index.tz is not None
        start_date = self._normalize_date_tz(start_date, idx_tz_aware)
        end_date = self._normalize_date_tz(end_date, idx_tz_aware)
        if start_date:
            data = data[data.index >= start_date]
        if end_date:
            data = data[data.index <= end_date]

        if len(data) < 2:
            raise ValueError("Insufficient data for backtesting")

        # Initialize portfolio
        self.portfolio = Portfolio(self.config)
        self._pending_orders_queue = []

        # Track equity curve — record initial state (all cash, no positions)
        equity_history = [self.portfolio.equity]
        timestamps = [data.index[0]]

        # Run simulation
        for i in range(1, len(data)):
            current_data = data.iloc[: i + 1]
            timestamp = data.index[i]

            # Get current prices (handle multi-column format)
            if len(data.columns) == 1:
                prices = {data.columns[0]: data.iloc[i, 0]}
            else:
                prices = {}
                for col in data.columns:
                    if not col.endswith(("_Open", "_High", "_Low", "_Volume")):
                        ticker = col.replace("_Close", "") if "_Close" in col else col
                        prices[ticker] = data[col].iloc[i]

            # Update position values
            self.portfolio.update_prices(prices, timestamp)

            # Execute pending orders that have reached their execution bar (T+1 execution)
            orders_to_execute = []
            remaining_orders = []
            for exec_bar, order in self._pending_orders_queue:
                if i >= exec_bar:
                    orders_to_execute.append(order)
                else:
                    remaining_orders.append((exec_bar, order))
            self._pending_orders_queue = remaining_orders

            # Execute the pending orders at current bar's price
            for order in orders_to_execute:
                self.portfolio.submit_order(order)
            self.portfolio.execute_orders(prices, timestamp)

            # Generate NEW signals based on current data (but don't execute until T+1)
            new_orders = strategy.generate_signals(
                current_data, self.portfolio.positions.copy(), timestamp
            )

            # Queue new orders for execution at bar i + execution_delay
            for order in new_orders:
                self._pending_orders_queue.append((i + self.execution_delay, order))

            # Record equity
            equity_history.append(self.portfolio.equity)
            timestamps.append(timestamp)

        # Create equity curve series
        equity_curve = pd.Series(equity_history, index=timestamps)

        # Calculate returns
        returns = equity_curve.pct_change().dropna()

        # Get benchmark returns if available
        (
            benchmark_return,
            alpha,
            beta,
            information_ratio,
            bench_equity,
        ) = self._calculate_benchmark_stats(data, returns)

        # Calculate metrics
        result = self._calculate_metrics(
            equity_curve=equity_curve,
            returns=returns,
            trades=self.portfolio.trades,
            benchmark_return=benchmark_return,
            alpha=alpha,
            beta=beta,
            information_ratio=information_ratio,
        )
        result.benchmark_equity_curve = bench_equity

        self._results = result
        return result

    def _calculate_metrics(
        self,
        equity_curve: pd.Series,
        returns: pd.Series,
        trades: list[Trade],
        benchmark_return: float = None,
        alpha: float = None,
        beta: float = None,
        information_ratio: float = None,
    ) -> BacktestResult:
        """Calculate comprehensive performance metrics."""

        # Total and CAGR
        total_return = (equity_curve.iloc[-1] / equity_curve.iloc[0]) - 1
        days = (equity_curve.index[-1] - equity_curve.index[0]).days
        years = days / 365.25
        cagr = (1 + total_return) ** (1 / years) - 1 if years > 0 else 0

        # Volatility
        volatility = returns.std() * np.sqrt(252)

        # Downside volatility (for Sortino)
        negative_returns = returns[returns < 0]
        downside_vol = (
            negative_returns.std() * np.sqrt(252) if len(negative_returns) > 0 else volatility
        )

        # Sharpe ratio — use live rate if macro service is available
        rf = _FALLBACK_RATE
        if self._macro is not None:
            try:
                rf = self._macro.get_risk_free_rate()
            except Exception:
                pass  # fall back to static constant
        else:
            # No macro service injected — use module-level convenience
            try:
                from src.services.macro_data_service import get_risk_free_rate

                rf = get_risk_free_rate()
            except Exception:
                pass
        sharpe = (cagr - rf) / volatility if volatility > 0 else 0

        # Sortino ratio
        sortino = (cagr - rf) / downside_vol if downside_vol > 0 else 0

        # Drawdown
        cummax = equity_curve.cummax()
        drawdown = (equity_curve - cummax) / cummax
        max_drawdown = abs(drawdown.min())

        # Calmar ratio
        calmar = cagr / max_drawdown if max_drawdown > 0 else 0

        # VaR and CVaR
        var_95 = np.percentile(returns, 5)
        cvar_95 = (
            returns[returns <= var_95].mean() if len(returns[returns <= var_95]) > 0 else var_95
        )

        # Parametric VaR (Gaussian)
        try:
            from scipy import stats as sp_stats

            mu_r = float(returns.mean())
            sigma_r = float(returns.std())
            z_95 = sp_stats.norm.ppf(0.05)  # -1.645
            z_99 = sp_stats.norm.ppf(0.01)  # -2.326
            parametric_var_95 = abs(mu_r + z_95 * sigma_r)
            parametric_var_99 = abs(mu_r + z_99 * sigma_r)
        except Exception:
            parametric_var_95 = abs(var_95)
            parametric_var_99 = abs(np.percentile(returns, 1))

        # Treynor Ratio
        treynor = (cagr - rf) / beta if beta and beta != 0 else 0.0

        # R-squared vs benchmark — uses the same benchmark ticker as other stats
        r_squared = 0.0
        if benchmark_return is not None and beta is not None:
            bench_ticker = self.config.benchmark_ticker
            try:
                bench_close = self._fetch_benchmark_close(pd.DataFrame(index=equity_curve.index))
                if bench_close is not None and len(bench_close) > 30:
                    bench_ret = bench_close.pct_change().dropna()
                    aligned_r, aligned_b = returns.align(bench_ret, join="inner")
                    if len(aligned_r) > 20:
                        corr = aligned_r.corr(aligned_b)
                        r_squared = float(corr**2) if not np.isnan(corr) else 0.0
            except Exception as e:
                logger.debug("Failed to compute R-squared for %s: %s", bench_ticker, e)

        # Average drawdown
        avg_drawdown = abs(float(drawdown.mean())) if not drawdown.empty else 0.0

        # Recovery time (avg days from trough back to peak)
        recovery_times = []
        in_dd = False
        dd_start = 0
        for idx_i in range(len(drawdown)):
            if drawdown.iloc[idx_i] < -0.01 and not in_dd:
                in_dd = True
                dd_start = idx_i
            elif drawdown.iloc[idx_i] >= 0 and in_dd:
                in_dd = False
                recovery_times.append(idx_i - dd_start)
        recovery_time_days = float(np.mean(recovery_times)) if recovery_times else 0.0

        # Trading metrics
        total_trades = len(trades)
        winning_trades = len([t for t in trades if t.is_winner])
        losing_trades = total_trades - winning_trades

        win_rate = winning_trades / total_trades if total_trades > 0 else 0

        wins = [t.pnl for t in trades if t.is_winner]
        losses = [abs(t.pnl) for t in trades if not t.is_winner]

        avg_win = np.mean(wins) if wins else 0
        avg_loss = np.mean(losses) if losses else 0

        gross_profit = sum(wins)
        gross_loss = sum(losses)
        profit_factor = gross_profit / gross_loss if gross_loss > 0 else float("inf")

        avg_holding = np.mean([t.holding_days for t in trades]) if trades else 0

        # Monthly returns (using 'ME' = Month End instead of deprecated 'M')
        monthly_returns = returns.resample("ME").apply(lambda x: (1 + x).prod() - 1)
        yearly_returns = returns.resample("YE").apply(lambda x: (1 + x).prod() - 1)

        return BacktestResult(
            equity_curve=equity_curve,
            returns=returns,
            drawdown=drawdown,
            total_return=total_return,
            cagr=cagr,
            sharpe_ratio=sharpe,
            sortino_ratio=sortino,
            max_drawdown=max_drawdown,
            calmar_ratio=calmar,
            volatility=volatility,
            downside_volatility=downside_vol,
            var_95=var_95,
            cvar_95=cvar_95,
            parametric_var_95=parametric_var_95,
            parametric_var_99=parametric_var_99,
            treynor_ratio=treynor,
            r_squared=r_squared,
            avg_drawdown=avg_drawdown,
            recovery_time_days=recovery_time_days,
            total_trades=total_trades,
            winning_trades=winning_trades,
            losing_trades=losing_trades,
            win_rate=win_rate,
            avg_win=avg_win,
            avg_loss=avg_loss,
            profit_factor=profit_factor,
            avg_holding_period=avg_holding,
            benchmark_return=benchmark_return,
            alpha=alpha,
            beta=beta,
            information_ratio=information_ratio,
            trades=trades,
            monthly_returns=monthly_returns,
            yearly_returns=yearly_returns,
        )

    def run_walk_forward(
        self,
        strategy: Strategy,
        data: pd.DataFrame,
        train_period: int = 252,  # 1 year training
        test_period: int = 63,  # 3 months test
        param_grid: dict[str, list[Any]] = None,
        optimize_metric: str = "sharpe_ratio",
    ) -> dict[str, Any]:
        """
        Run walk-forward optimization.

        Args:
            strategy: Strategy to optimize
            data: Historical data
            train_period: Training window size (days)
            test_period: Test window size (days)
            param_grid: Parameter grid for optimization
            optimize_metric: Metric to maximize

        Returns:
            Walk-forward results
        """
        results = []
        optimal_params = []

        start_idx = train_period

        while start_idx + test_period < len(data):
            # Training period
            train_start = start_idx - train_period
            train_end = start_idx
            train_data = data.iloc[train_start:train_end]

            # Find optimal parameters
            best_params = strategy.get_params()
            best_score = float("-inf")

            if param_grid:
                from itertools import product

                keys = list(param_grid.keys())
                for values in product(*param_grid.values()):
                    params = dict(zip(keys, values))
                    strategy.set_params(**params)

                    try:
                        result = self.run(strategy, train_data)
                        score = getattr(result, optimize_metric)

                        if score > best_score:
                            best_score = score
                            best_params = params.copy()
                    except Exception:
                        continue

                strategy.set_params(**best_params)

            # Test period
            test_start = start_idx
            test_end = min(start_idx + test_period, len(data))
            test_data = data.iloc[test_start:test_end]

            result = self.run(strategy, test_data)
            results.append(
                {
                    "period_start": data.index[test_start],
                    "period_end": data.index[test_end - 1],
                    "return": result.total_return,
                    "sharpe": result.sharpe_ratio,
                    "max_drawdown": result.max_drawdown,
                    "params": best_params.copy(),
                }
            )

            optimal_params.append(best_params)
            start_idx += test_period

        # Aggregate results
        return {
            "periods": results,
            "avg_return": np.mean([r["return"] for r in results]),
            "avg_sharpe": np.mean([r["sharpe"] for r in results]),
            "avg_drawdown": np.mean([r["max_drawdown"] for r in results]),
            "optimal_params": optimal_params,
        }


# ============================================================================
# SMOLAGENTS TOOLS
# ============================================================================

from smolagents import tool


@tool
def backtest_momentum_strategy(
    ticker: str,
    lookback: int = 20,
    threshold: float = 0.0,
    initial_capital: float = 100000,
    years: int = 3,
) -> str:
    """
    Backtest a momentum strategy on a single stock.

    Args:
        ticker: Stock ticker to backtest
        lookback: Number of days for momentum calculation
        threshold: Minimum momentum threshold to trigger trade
        initial_capital: Starting capital
        years: Number of years to backtest

    Returns:
        Backtest performance summary
    """
    import yfinance as yf

    end_date = datetime.now(UTC)
    start_date = end_date - timedelta(days=years * 365)

    # Download data
    data = yf.download(ticker, start=start_date, end=end_date, progress=False)
    if data.empty:
        return f"No data found for {ticker}"

    # Prepare data
    if isinstance(data.columns, pd.MultiIndex):
        price_data = data["Close"]
    else:
        price_data = data[["Close"]]
        price_data.columns = [ticker]

    # Create strategy and config
    strategy = MomentumStrategy(lookback=lookback, threshold=threshold)
    config = BacktestConfig(initial_capital=initial_capital)

    # Run backtest
    engine = BacktestEngine(config)
    result = engine.run(strategy, price_data)

    # Format results
    lines = [
        f"# Momentum Strategy Backtest: {ticker}",
        f"**Period:** {start_date.strftime('%Y-%m-%d')} to {end_date.strftime('%Y-%m-%d')}",
        f"**Lookback:** {lookback} days | **Threshold:** {threshold:.2%}",
        "",
        "## Performance Metrics",
        f"- Total Return: {result.total_return:.2%}",
        f"- CAGR: {result.cagr:.2%}",
        f"- Sharpe Ratio: {result.sharpe_ratio:.2f}",
        f"- Sortino Ratio: {result.sortino_ratio:.2f}",
        f"- Max Drawdown: {result.max_drawdown:.2%}",
        f"- Calmar Ratio: {result.calmar_ratio:.2f}",
        "",
        "## Risk Metrics",
        f"- Annual Volatility: {result.volatility:.2%}",
        f"- VaR (95%): {result.var_95:.2%}",
        f"- CVaR (95%): {result.cvar_95:.2%}",
        "",
        "## Trading Statistics",
        f"- Total Trades: {result.total_trades}",
        f"- Win Rate: {result.win_rate:.1%}",
        f"- Profit Factor: {result.profit_factor:.2f}",
        f"- Avg Win: ${result.avg_win:,.2f}",
        f"- Avg Loss: ${result.avg_loss:,.2f}",
    ]

    if result.benchmark_return is not None:
        lines.extend(
            [
                "",
                "## Benchmark Comparison (SPY)",
                f"- Benchmark Return: {result.benchmark_return:.2%}",
                f"- Alpha: {result.alpha:.2%}",
                f"- Beta: {result.beta:.2f}",
                f"- Information Ratio: {result.information_ratio:.2f}",
            ]
        )

    return "\n".join(lines)


@tool
def compare_strategy_performance(
    tickers: list[str], strategy_type: str = "momentum", years: int = 3
) -> str:
    """
    Compare strategy performance across multiple stocks.

    Args:
        tickers: List of stock tickers to compare
        strategy_type: Type of strategy ("momentum", "mean_reversion")
        years: Number of years to backtest

    Returns:
        Comparison table of results
    """
    import yfinance as yf

    end_date = datetime.now(UTC)
    start_date = end_date - timedelta(days=years * 365)

    results = []

    for ticker in tickers:
        try:
            data = yf.download(ticker, start=start_date, end=end_date, progress=False)
            if data.empty:
                continue

            if isinstance(data.columns, pd.MultiIndex):
                price_data = data["Close"]
            else:
                price_data = data[["Close"]]
                price_data.columns = [ticker]

            strategy = MomentumStrategy(lookback=20, threshold=0.0)
            engine = BacktestEngine(BacktestConfig())
            result = engine.run(strategy, price_data)

            results.append(
                {
                    "ticker": ticker,
                    "return": result.total_return,
                    "sharpe": result.sharpe_ratio,
                    "max_dd": result.max_drawdown,
                    "win_rate": result.win_rate,
                    "trades": result.total_trades,
                }
            )
        except Exception as e:
            logger.warning(f"Could not backtest {ticker}: {e}")

    if not results:
        return "No successful backtests"

    # Build comparison table
    lines = [
        "# Strategy Performance Comparison",
        f"**Strategy:** {strategy_type.title()}",
        f"**Period:** {years} years",
        "",
        "| Ticker | Return | Sharpe | Max DD | Win Rate | Trades |",
        "|--------|--------|--------|--------|----------|--------|",
    ]

    for r in sorted(results, key=lambda x: x["sharpe"], reverse=True):
        lines.append(
            f"| {r['ticker']} | {r['return']:.1%} | {r['sharpe']:.2f} | "
            f"{r['max_dd']:.1%} | {r['win_rate']:.0%} | {r['trades']} |"
        )

    # Summary stats
    avg_return = np.mean([r["return"] for r in results])
    avg_sharpe = np.mean([r["sharpe"] for r in results])

    lines.extend(
        ["", f"**Average Return:** {avg_return:.2%}", f"**Average Sharpe:** {avg_sharpe:.2f}"]
    )

    return "\n".join(lines)


@tool
def get_backtest_metrics_explanation() -> str:
    """
    Get explanations of backtest performance metrics.

    Returns:
        Detailed explanation of each metric
    """
    return """
# Backtest Metrics Guide

## Return Metrics
- **Total Return**: Overall portfolio gain/loss over the period
- **CAGR**: Compound Annual Growth Rate - annualized return
- **Alpha**: Excess return above benchmark after adjusting for risk
- **Beta**: Sensitivity to market movements

## Risk-Adjusted Metrics
- **Sharpe Ratio**: Return per unit of total risk (volatility)
  - > 1.0 = Good, > 2.0 = Very Good, > 3.0 = Excellent
- **Sortino Ratio**: Return per unit of downside risk
  - Better than Sharpe for asymmetric return distributions
- **Calmar Ratio**: CAGR / Max Drawdown
  - Higher is better, indicates return per unit of drawdown risk
- **Information Ratio**: Excess return over benchmark / tracking error
  - Measures skill in outperforming benchmark

## Risk Metrics
- **Volatility**: Annualized standard deviation of returns
- **Max Drawdown**: Largest peak-to-trough decline
- **VaR (95%)**: Worst expected daily loss 95% of the time
- **CVaR (95%)**: Expected loss when VaR is exceeded

## Trading Metrics
- **Win Rate**: Percentage of profitable trades
- **Profit Factor**: Gross profit / Gross loss
  - > 1.5 = Good, > 2.0 = Very Good
- **Average Win/Loss**: Mean profit/loss per trade
- **Average Holding Period**: Mean trade duration

## Interpretation Tips
1. High Sharpe but high drawdown = risky strategy
2. Low win rate can still be profitable with good risk/reward
3. Many trades with small wins can erode returns via costs
4. Compare alpha to benchmark before/after fees
"""
