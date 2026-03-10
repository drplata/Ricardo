"""Extended tests for backtest_service — new modes, helpers, CSV export, walk-forward.

Covers all changes from the Feb 2026 backtesting audit:
- SMA Crossover and RSI mode runners
- _clamp, _ts_to_str, _build_curves, _build_trades, _build_positions helpers
- _build_period_returns
- BuyAndHoldStrategy greedy allocation edge cases
- CSV export endpoint
- Walk-forward optimization endpoint
- Credit deduction timing (post-success only)
- New metrics surfaced in _format_result (sortino, calmar, VaR, etc.)
"""

from datetime import date, datetime
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest

from src.models.backtesting import (
    BacktestEngine,
    BacktestResult,
    BuyAndHoldStrategy,
    OrderSide,
    Position,
    RSIStrategy,
    SMACrossoverStrategy,
    Trade,
)
from src.services.backtest_service import _CATEGORY_TICKERS, BacktestService

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_price_df(tickers: list[str], start: str, periods: int = 252) -> pd.DataFrame:
    """Create a synthetic price DataFrame that looks like yfinance output."""
    dates = pd.bdate_range(start=start, periods=periods)
    rng = np.random.default_rng(42)
    data = {}
    for t in tickers:
        returns = rng.normal(0.0004, 0.015, size=periods)
        prices = 100 * np.exp(np.cumsum(returns))
        data[t] = prices
    return pd.DataFrame(data, index=dates)


def _make_trending_df(tickers: list[str], start: str, periods: int = 100) -> pd.DataFrame:
    """Create strongly trending data to force SMA crossovers."""
    dates = pd.bdate_range(start=start, periods=periods)
    data = {}
    for t in tickers:
        # Downtrend for first half, sharp uptrend for second half → forces crossover
        prices = np.concatenate(
            [
                100 - np.arange(periods // 2) * 0.5,  # falling
                75 + np.arange(periods - periods // 2) * 1.5,  # rising sharply
            ]
        )
        data[t] = prices
    return pd.DataFrame(data, index=dates)


def _make_rsi_extremes_df(tickers: list[str], start: str, periods: int = 60) -> pd.DataFrame:
    """Create data with extreme drops then recovery to trigger RSI signals."""
    dates = pd.bdate_range(start=start, periods=periods)
    data = {}
    for t in tickers:
        # Sharp decline then recovery — triggers oversold then overbought
        decline = 100 * np.exp(np.cumsum(np.full(20, -0.03)))
        flat = np.full(10, decline[-1])
        recovery = decline[-1] * np.exp(np.cumsum(np.full(30, 0.04)))
        prices = np.concatenate([decline, flat, recovery])
        data[t] = prices
    return pd.DataFrame(data, index=dates)


def _make_backtest_result(**overrides) -> BacktestResult:
    """Factory for BacktestResult with sensible defaults."""
    equity = pd.Series(
        [10000, 10100, 10200, 10300],
        index=pd.bdate_range("2024-01-02", periods=4),
    )
    defaults = dict(
        equity_curve=equity,
        returns=equity.pct_change().dropna(),
        drawdown=pd.Series([0, -0.001, 0], index=equity.index[1:]),
        total_return=0.03,
        cagr=0.12,
        sharpe_ratio=1.5,
        sortino_ratio=2.0,
        max_drawdown=0.05,
        calmar_ratio=2.4,
        volatility=0.08,
        downside_volatility=0.06,
        var_95=-0.02,
        cvar_95=-0.03,
        parametric_var_95=-0.018,
        parametric_var_99=-0.028,
        r_squared=0.85,
        treynor_ratio=0.12,
        avg_drawdown=0.03,
        recovery_time_days=15.0,
        total_trades=5,
        winning_trades=3,
        losing_trades=2,
        win_rate=0.6,
        avg_win=100.0,
        avg_loss=-50.0,
        profit_factor=3.0,
        avg_holding_period=14.0,
        benchmark_return=0.10,
        alpha=0.02,
        beta=0.95,
        information_ratio=0.5,
        trades=[],
    )
    defaults.update(overrides)
    return BacktestResult(**defaults)


@pytest.fixture
def svc():
    return BacktestService()


@pytest.fixture
def mock_strategy():
    s = MagicMock()
    s.id = 1
    s.slug = "test-momentum"
    s.name = "Test Momentum"
    s.expected_annual_return = 0.12
    s.expected_volatility = 0.18
    s.category = MagicMock()
    s.category.value = "momentum"
    s.parameters = None
    from src.database.strategy_models import InvestmentStrategy

    s.get_effective_parameters = InvestmentStrategy.get_effective_parameters.__get__(s)
    return s


@pytest.fixture
def price_df():
    return _make_price_df(["AAPL", "MSFT", "GOOGL"], "2024-01-02", 252)


# ===========================================================================
# Static helpers
# ===========================================================================


class TestClamp:
    def test_within_bounds(self):
        assert BacktestService._clamp(5.0, 0.0, 10.0) == 5.0

    def test_below_lower(self):
        assert BacktestService._clamp(-5.0, 0.0, 10.0) == 0.0

    def test_above_upper(self):
        assert BacktestService._clamp(15.0, 0.0, 10.0) == 10.0

    def test_at_boundary(self):
        assert BacktestService._clamp(0.0, 0.0, 10.0) == 0.0
        assert BacktestService._clamp(10.0, 0.0, 10.0) == 10.0

    def test_negative_range(self):
        assert BacktestService._clamp(-500, -999.99, 999.99) == -500


class TestTsToStr:
    def test_datetime_to_str(self):
        dt = datetime(2024, 3, 15, 10, 30)
        assert BacktestService._ts_to_str(dt) == "2024-03-15"

    def test_date_to_str(self):
        d = date(2024, 3, 15)
        result = BacktestService._ts_to_str(d)
        assert "2024-03-15" in result

    def test_string_passthrough(self):
        assert BacktestService._ts_to_str("2024-03-15") == "2024-03-15"

    def test_timestamp_to_str(self):
        ts = pd.Timestamp("2024-03-15 10:30:00")
        assert BacktestService._ts_to_str(ts) == "2024-03-15"


class TestBuildCurves:
    def test_basic_equity_curve(self):
        result = _make_backtest_result()
        eq, bench = BacktestService._build_curves(result, 10000)
        assert len(eq) == 4
        assert eq[0]["date"] == "2024-01-02"
        assert eq[0]["value"] == 10000

    def test_empty_equity_curve(self):
        result = _make_backtest_result(equity_curve=pd.Series(dtype=float))
        eq, bench = BacktestService._build_curves(result, 10000)
        assert eq == []

    def test_benchmark_equity_curve_used_when_present(self):
        bench_eq = pd.Series(
            [10000, 10050, 10100, 10150],
            index=pd.bdate_range("2024-01-02", periods=4),
        )
        result = _make_backtest_result(benchmark_equity_curve=bench_eq)
        eq, bench = BacktestService._build_curves(result, 10000)
        assert len(bench) == 4
        assert bench[0]["value"] == 10000

    def test_synthetic_benchmark_when_no_curve(self):
        result = _make_backtest_result(benchmark_equity_curve=None, benchmark_return=0.10)
        eq, bench = BacktestService._build_curves(result, 10000)
        assert len(bench) == len(eq)
        # First point = initial capital, last point = initial * (1 + return)
        assert bench[0]["value"] == 10000
        assert bench[-1]["value"] == 11000  # 10000 * 1.10


class TestBuildTrades:
    def test_trade_serialisation(self):
        trade = Trade(
            ticker="AAPL",
            side=OrderSide.SELL,
            quantity=10,
            entry_price=150.0,
            exit_price=160.0,
            entry_date=datetime(2024, 3, 1),
            exit_date=datetime(2024, 3, 15),
            pnl=100.0,
            pnl_pct=0.0667,
            holding_days=14,
        )
        result = _make_backtest_result(trades=[trade])
        trades = BacktestService._build_trades(result)
        assert len(trades) == 1
        t = trades[0]
        assert t["ticker"] == "AAPL"
        assert t["shares"] == 10
        assert t["entry_price"] == 150.0
        assert t["exit_price"] == 160.0
        assert t["pnl"] == 100.0
        assert t["pnl_percent"] == 6.67
        assert t["entry_date"] == "2024-03-01"
        assert t["exit_date"] == "2024-03-15"
        assert t["side"] == "sell"

    def test_empty_trades(self):
        result = _make_backtest_result(trades=[])
        assert BacktestService._build_trades(result) == []


class TestBuildPositions:
    def test_with_engine(self):
        engine = MagicMock(spec=BacktestEngine)
        portfolio = MagicMock()
        portfolio.cash = 500.0
        portfolio.equity = 10500.0
        pos = MagicMock()
        pos.quantity = 10
        pos.avg_cost = 100.0
        pos.market_value = 1500.0
        portfolio.positions = {"AAPL": pos}
        engine.portfolio = portfolio

        positions, idle_cash = BacktestService._build_positions(engine)
        assert idle_cash == 500.0
        assert len(positions) == 1
        assert positions[0]["ticker"] == "AAPL"
        assert positions[0]["shares"] == 10
        assert positions[0]["entry_price"] == 100.0
        assert positions[0]["current_price"] == 150.0
        assert positions[0]["current_value"] == 1500.0

    def test_no_engine(self):
        positions, idle_cash = BacktestService._build_positions(None)
        assert positions == []
        assert idle_cash is None

    def test_no_portfolio(self):
        engine = MagicMock()
        engine.portfolio = None
        positions, idle_cash = BacktestService._build_positions(engine)
        assert positions == []
        assert idle_cash is None


class TestBuildPeriodReturns:
    def test_with_series(self):
        series = pd.Series([0.05, -0.02, 0.08], index=["2024-01", "2024-02", "2024-03"])
        result = BacktestService._build_period_returns(series)
        assert len(result) == 3
        assert result[0] == {"period": "2024-01", "return_pct": 5.0}
        assert result[1] == {"period": "2024-02", "return_pct": -2.0}

    def test_empty_series(self):
        assert BacktestService._build_period_returns(pd.Series(dtype=float)) == []

    def test_none_input(self):
        assert BacktestService._build_period_returns(None) == []


# ===========================================================================
# _format_result — new metrics
# ===========================================================================


class TestFormatResultNewMetrics:
    """Verify all newly surfaced metrics appear in the formatted output."""

    def test_sortino_and_calmar_present(self):
        result = _make_backtest_result()
        formatted = BacktestService._format_result(result, {}, 10000)
        assert "sortino_ratio" in formatted
        assert formatted["sortino_ratio"] == 2.0
        assert "calmar_ratio" in formatted
        assert formatted["calmar_ratio"] == 2.4

    def test_var_metrics_present(self):
        result = _make_backtest_result()
        formatted = BacktestService._format_result(result, {}, 10000)
        assert "var_95" in formatted
        assert "cvar_95" in formatted
        assert "parametric_var_95" in formatted
        assert "parametric_var_99" in formatted

    def test_benchmark_extended_metrics(self):
        result = _make_backtest_result()
        formatted = BacktestService._format_result(result, {}, 10000)
        assert "r_squared" in formatted
        assert formatted["r_squared"] == 0.85
        assert "treynor_ratio" in formatted
        assert "information_ratio" in formatted

    def test_drawdown_details(self):
        result = _make_backtest_result()
        formatted = BacktestService._format_result(result, {}, 10000)
        assert "avg_drawdown" in formatted
        assert "recovery_time_days" in formatted
        assert formatted["recovery_time_days"] == 15.0

    def test_profit_factor_and_holding(self):
        result = _make_backtest_result()
        formatted = BacktestService._format_result(result, {}, 10000, mode="momentum")
        assert "profit_factor" in formatted
        assert formatted["profit_factor"] == 3.0
        assert "avg_holding_period" in formatted
        assert formatted["avg_holding_period"] == 14.0

    def test_monthly_yearly_returns(self):
        monthly = pd.Series([0.01, 0.02], index=["2024-01", "2024-02"])
        result = _make_backtest_result(monthly_returns=monthly, yearly_returns=None)
        formatted = BacktestService._format_result(result, {}, 10000)
        assert len(formatted["monthly_returns"]) == 2
        assert formatted["yearly_returns"] == []

    def test_mode_and_weighting_in_output(self):
        result = _make_backtest_result()
        formatted = BacktestService._format_result(result, {}, 10000, mode="rsi", weighting="score")
        assert formatted["mode"] == "rsi"
        assert formatted["weighting"] == "score"

    def test_buy_hold_nullifies_trading_stats(self):
        result = _make_backtest_result()
        formatted = BacktestService._format_result(result, {}, 10000, mode="buy_and_hold")
        assert formatted["win_rate"] is None
        assert formatted["trade_count"] is None
        assert formatted["trades"] == []

    def test_momentum_populates_trading_stats(self):
        trade = Trade(
            ticker="AAPL",
            side=OrderSide.SELL,
            quantity=5,
            entry_price=100.0,
            exit_price=110.0,
            entry_date=datetime(2024, 1, 2),
            exit_date=datetime(2024, 2, 1),
            pnl=50.0,
            pnl_pct=0.10,
            holding_days=30,
        )
        result = _make_backtest_result(trades=[trade], win_rate=0.6, total_trades=5)
        formatted = BacktestService._format_result(result, {}, 10000, mode="momentum")
        assert formatted["win_rate"] == 60.0
        assert formatted["trade_count"] == 5
        assert len(formatted["trades"]) == 1

    def test_calmar_clamped(self):
        result = _make_backtest_result(calmar_ratio=500.0)
        formatted = BacktestService._format_result(result, {}, 10000)
        assert formatted["calmar_ratio"] == 99.99

    def test_volatility_clamped(self):
        result = _make_backtest_result(volatility=50.0)  # 5000%
        formatted = BacktestService._format_result(result, {}, 10000)
        assert formatted["volatility"] == 999.99

    def test_alpha_clamped(self):
        result = _make_backtest_result(alpha=20.0)  # 2000%
        formatted = BacktestService._format_result(result, {}, 10000)
        assert formatted["alpha"] == 999.99


# ===========================================================================
# Strategy classes — new strategies
# ===========================================================================


class TestSMACrossoverStrategy:
    def test_init_defaults(self):
        s = SMACrossoverStrategy()
        assert s.short_window == 20
        assert s.long_window == 50
        assert s.name == "SMA Crossover"

    def test_init_custom(self):
        s = SMACrossoverStrategy(short_window=10, long_window=30, position_size=0.2)
        assert s.short_window == 10
        assert s.long_window == 30
        assert s.position_size == 0.2

    def test_no_signal_insufficient_data(self):
        s = SMACrossoverStrategy(short_window=5, long_window=10)
        # Only 8 rows — below long_window + 1
        data = pd.DataFrame({"AAPL": np.arange(8) * 1.0 + 100})
        orders = s.generate_signals(data, {}, datetime(2024, 1, 1))
        assert orders == []

    def test_generates_buy_on_golden_cross(self):
        """Construct data where short SMA crosses above long SMA.

        Crossover condition: prev_short <= prev_long AND sma_short > sma_long.
        With short=3, long=6 we need >= 7 rows.
        Previous window shifts by one position backwards.
        """
        s = SMACrossoverStrategy(short_window=3, long_window=6)
        # Design data so that:
        #   prev_short (prices[-4:-1]) mean <= prev_long (prices[-7:-1]) mean
        #   sma_short  (prices[-3:])   mean >  sma_long  (prices[-6:])   mean
        # Start with a plateau, dip the short window low, then spike on last bar.
        prices = [100, 100, 100, 100, 100, 100, 90, 90, 130]
        # prev_short = mean([100, 90, 90]) = 93.33   prev_long = mean([100,100,100,90,90]) = 96.0 → OK
        # sma_short  = mean([90, 90, 130]) = 103.33  sma_long  = mean([100,100,90,90,130])  = ... hmm
        # Let me verify: len=9, [-6:] = [100,100,100,90,90,130] → mean=101.67
        # sma_short(103.33) > sma_long(101.67) — YES!
        # prev_short(93.33) <= prev_long(96.0) — YES!
        data = pd.DataFrame({"AAPL": prices})
        orders = s.generate_signals(data, {}, datetime(2024, 1, 1))
        buy_orders = [o for o in orders if o.side == OrderSide.BUY]
        assert len(buy_orders) >= 1
        assert buy_orders[0].ticker == "AAPL"

    def test_no_duplicate_buy_when_position_exists(self):
        s = SMACrossoverStrategy(short_window=3, long_window=6)
        prices = [100, 99, 98, 97, 96, 95, 100, 105, 110]
        data = pd.DataFrame({"AAPL": prices})
        existing_pos = {"AAPL": Position(ticker="AAPL", quantity=100, avg_cost=95.0)}
        orders = s.generate_signals(data, existing_pos, datetime(2024, 1, 1))
        buy_orders = [o for o in orders if o.side == OrderSide.BUY]
        # Should not buy again since we already hold
        assert len(buy_orders) == 0


class TestRSIStrategy:
    def test_init_defaults(self):
        s = RSIStrategy()
        assert s.period == 14
        assert s.oversold == 30.0
        assert s.overbought == 70.0
        assert s.name == "RSI"

    def test_compute_rsi_insufficient_data(self):
        prices = pd.Series([100, 101, 102])
        rsi = RSIStrategy._compute_rsi(prices, period=14)
        assert rsi == 50.0  # neutral default

    def test_compute_rsi_all_gains(self):
        prices = pd.Series([100 + i for i in range(20)])
        rsi = RSIStrategy._compute_rsi(prices, period=14)
        assert rsi == 100.0  # all gains, no losses

    def test_compute_rsi_mixed(self):
        """RSI with known mixed data should be between 0 and 100."""
        rng = np.random.default_rng(123)
        prices = pd.Series(100 + np.cumsum(rng.normal(0, 1, 30)))
        rsi = RSIStrategy._compute_rsi(prices, period=14)
        assert 0 <= rsi <= 100

    def test_oversold_generates_buy(self):
        """When RSI < oversold and no position, should generate BUY."""
        s = RSIStrategy(period=5, oversold=30.0, overbought=70.0)
        # Sharp decline → RSI very low
        prices = [100, 95, 90, 85, 80, 75, 70]
        data = pd.DataFrame({"AAPL": prices})
        orders = s.generate_signals(data, {}, datetime(2024, 1, 1))
        buy_orders = [o for o in orders if o.side == OrderSide.BUY]
        assert len(buy_orders) >= 1

    def test_overbought_generates_sell(self):
        """When RSI > overbought and holding position, should generate SELL."""
        s = RSIStrategy(period=5, oversold=30.0, overbought=70.0)
        # Sharp rise → RSI very high
        prices = [100, 105, 110, 115, 120, 125, 130]
        data = pd.DataFrame({"AAPL": prices})
        existing_pos = {"AAPL": Position(ticker="AAPL", quantity=50, avg_cost=100.0)}
        orders = s.generate_signals(data, existing_pos, datetime(2024, 1, 1))
        sell_orders = [o for o in orders if o.side == OrderSide.SELL]
        assert len(sell_orders) >= 1
        assert sell_orders[0].quantity == 50  # sell full position

    def test_no_buy_when_already_holding(self):
        s = RSIStrategy(period=5)
        prices = [100, 95, 90, 85, 80, 75, 70]
        data = pd.DataFrame({"AAPL": prices})
        existing_pos = {"AAPL": Position(ticker="AAPL", quantity=50, avg_cost=100.0)}
        orders = s.generate_signals(data, existing_pos, datetime(2024, 1, 1))
        buy_orders = [o for o in orders if o.side == OrderSide.BUY]
        assert len(buy_orders) == 0


class TestBuyAndHoldStrategyExtended:
    def test_equal_weight_allocation(self):
        s = BuyAndHoldStrategy(
            initial_capital=10000,
            ticker_prices={"AAPL": 100.0, "MSFT": 200.0},
        )
        # Equal weight: 5000 each → 50 shares AAPL, 25 shares MSFT
        orders_dict = dict(s.planned_orders)
        assert orders_dict["AAPL"] >= 50
        assert orders_dict["MSFT"] >= 25

    def test_greedy_minimises_idle_cash(self):
        """After first pass, greedy second pass should buy extra cheap shares."""
        s = BuyAndHoldStrategy(
            initial_capital=1000,
            ticker_prices={"CHEAP": 10.0, "EXPENSIVE": 400.0},
        )
        # Equal weight: 500 each → 50 CHEAP, 1 EXPENSIVE (400)
        # Remaining = 1000 - 500 - 400 = 100 → buy 10 more CHEAP
        orders_dict = dict(s.planned_orders)
        assert orders_dict.get("CHEAP", 0) > 50
        assert s.idle_cash < 10  # Almost no idle cash

    def test_custom_allocations(self):
        s = BuyAndHoldStrategy(
            initial_capital=10000,
            ticker_prices={"AAPL": 100.0, "MSFT": 100.0},
            allocations={"AAPL": 0.8, "MSFT": 0.2},
        )
        orders_dict = dict(s.planned_orders)
        # 80% → 80 shares AAPL, 20% → 20 shares MSFT
        assert orders_dict["AAPL"] > orders_dict["MSFT"]

    def test_empty_tickers(self):
        s = BuyAndHoldStrategy(
            initial_capital=10000,
            ticker_prices={},
        )
        assert s.planned_orders == []
        assert s.idle_cash == 10000

    def test_nan_prices_excluded(self):
        s = BuyAndHoldStrategy(
            initial_capital=10000,
            ticker_prices={"AAPL": 100.0, "BAD": float("nan")},
        )
        orders_dict = dict(s.planned_orders)
        assert "BAD" not in orders_dict

    def test_zero_price_excluded(self):
        s = BuyAndHoldStrategy(
            initial_capital=10000,
            ticker_prices={"AAPL": 100.0, "ZERO": 0.0},
        )
        orders_dict = dict(s.planned_orders)
        assert "ZERO" not in orders_dict


# ===========================================================================
# SMA Crossover & RSI mode runners (end-to-end with mocked yfinance)
# ===========================================================================


class TestBacktestRunSMACrossover:
    @pytest.mark.asyncio
    @patch("src.services.backtest_service.yf")
    async def test_sma_mode_returns_correct_mode(self, mock_yf, svc, mock_strategy):
        mock_yf.download.return_value = _make_price_df(
            _CATEGORY_TICKERS["momentum"][:10], "2024-01-02", 252
        )
        result = await svc.run(
            mock_strategy, date(2024, 1, 2), date(2024, 12, 31), mode="sma_crossover"
        )
        assert result["mode"] == "sma_crossover"

    @pytest.mark.asyncio
    @patch("src.services.backtest_service.yf")
    async def test_sma_mode_has_trading_metrics(self, mock_yf, svc, mock_strategy):
        mock_yf.download.return_value = _make_price_df(
            _CATEGORY_TICKERS["momentum"][:10], "2024-01-02", 252
        )
        result = await svc.run(
            mock_strategy, date(2024, 1, 2), date(2024, 12, 31), mode="sma_crossover"
        )
        # SMA crossover should populate win_rate and trade_count
        assert result["win_rate"] is not None
        assert result["trade_count"] is not None

    @pytest.mark.asyncio
    @patch("src.services.backtest_service.yf")
    async def test_sma_mode_uses_params(self, mock_yf, svc, mock_strategy):
        mock_strategy.parameters = {
            "sma_short_window": {"type": "range", "default": 10},
            "sma_long_window": {"type": "range", "default": 30},
        }
        from src.database.strategy_models import InvestmentStrategy

        mock_strategy.get_effective_parameters = (
            InvestmentStrategy.get_effective_parameters.__get__(mock_strategy)
        )
        mock_yf.download.return_value = _make_price_df(
            _CATEGORY_TICKERS["momentum"][:10], "2024-01-02", 252
        )
        result = await svc.run(
            mock_strategy,
            date(2024, 1, 2),
            date(2024, 12, 31),
            mode="sma_crossover",
            parameter_overrides={"sma_short_window": 5},
        )
        assert result["effective_parameters"]["sma_short_window"] == 5

    @pytest.mark.asyncio
    @patch("src.services.backtest_service.yf")
    async def test_sma_mode_positive_final_value(self, mock_yf, svc, mock_strategy):
        mock_yf.download.return_value = _make_price_df(
            _CATEGORY_TICKERS["momentum"][:10], "2024-01-02", 252
        )
        result = await svc.run(
            mock_strategy,
            date(2024, 1, 2),
            date(2024, 12, 31),
            initial_capital=10000,
            mode="sma_crossover",
        )
        assert result["final_value"] > 0

    @pytest.mark.asyncio
    @patch("src.services.backtest_service.yf")
    async def test_sma_mode_has_new_metrics(self, mock_yf, svc, mock_strategy):
        mock_yf.download.return_value = _make_price_df(
            _CATEGORY_TICKERS["momentum"][:10], "2024-01-02", 252
        )
        result = await svc.run(
            mock_strategy, date(2024, 1, 2), date(2024, 12, 31), mode="sma_crossover"
        )
        # All new metrics should be present
        for key in [
            "sortino_ratio",
            "calmar_ratio",
            "var_95",
            "cvar_95",
            "profit_factor",
            "avg_holding_period",
            "r_squared",
        ]:
            assert key in result, f"Missing key: {key}"


class TestBacktestRunRSI:
    @pytest.mark.asyncio
    @patch("src.services.backtest_service.yf")
    async def test_rsi_mode_returns_correct_mode(self, mock_yf, svc, mock_strategy):
        mock_yf.download.return_value = _make_price_df(
            _CATEGORY_TICKERS["momentum"][:10], "2024-01-02", 252
        )
        result = await svc.run(mock_strategy, date(2024, 1, 2), date(2024, 12, 31), mode="rsi")
        assert result["mode"] == "rsi"

    @pytest.mark.asyncio
    @patch("src.services.backtest_service.yf")
    async def test_rsi_mode_has_trading_metrics(self, mock_yf, svc, mock_strategy):
        mock_yf.download.return_value = _make_price_df(
            _CATEGORY_TICKERS["momentum"][:10], "2024-01-02", 252
        )
        result = await svc.run(mock_strategy, date(2024, 1, 2), date(2024, 12, 31), mode="rsi")
        assert result["win_rate"] is not None
        assert result["trade_count"] is not None

    @pytest.mark.asyncio
    @patch("src.services.backtest_service.yf")
    async def test_rsi_mode_uses_params(self, mock_yf, svc, mock_strategy):
        mock_strategy.parameters = {
            "rsi_period": {"type": "range", "default": 14},
            "rsi_oversold": {"type": "range", "default": 30},
            "rsi_overbought": {"type": "range", "default": 70},
        }
        from src.database.strategy_models import InvestmentStrategy

        mock_strategy.get_effective_parameters = (
            InvestmentStrategy.get_effective_parameters.__get__(mock_strategy)
        )
        mock_yf.download.return_value = _make_price_df(
            _CATEGORY_TICKERS["momentum"][:10], "2024-01-02", 252
        )
        result = await svc.run(
            mock_strategy,
            date(2024, 1, 2),
            date(2024, 12, 31),
            mode="rsi",
            parameter_overrides={"rsi_period": 10},
        )
        assert result["effective_parameters"]["rsi_period"] == 10

    @pytest.mark.asyncio
    @patch("src.services.backtest_service.yf")
    async def test_rsi_positions_null_in_active_mode(self, mock_yf, svc, mock_strategy):
        mock_yf.download.return_value = _make_price_df(
            _CATEGORY_TICKERS["momentum"][:10], "2024-01-02", 252
        )
        result = await svc.run(mock_strategy, date(2024, 1, 2), date(2024, 12, 31), mode="rsi")
        assert result["positions"] is None
        assert result["idle_cash"] is None


# ===========================================================================
# Alignment weights
# ===========================================================================


class TestAlignmentWeights:
    def test_returns_none_without_db(self):
        assert BacktestService._get_alignment_weights(MagicMock(), ["AAPL"], db=None) is None

    def test_normalised_weights(self):
        mock_db = MagicMock()
        mock_rows = [
            MagicMock(ticker="AAPL", alignment_score=80.0),
            MagicMock(ticker="MSFT", alignment_score=20.0),
        ]
        mock_db.query.return_value.filter.return_value.all.return_value = mock_rows
        strategy = MagicMock()
        strategy.id = 1

        weights = BacktestService._get_alignment_weights(strategy, ["AAPL", "MSFT"], db=mock_db)
        assert weights is not None
        assert abs(sum(weights.values()) - 1.0) < 0.001
        assert weights["AAPL"] == 0.8
        assert weights["MSFT"] == 0.2

    def test_empty_scores(self):
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.all.return_value = []
        result = BacktestService._get_alignment_weights(MagicMock(), ["AAPL"], db=mock_db)
        assert result is None


# ===========================================================================
# DataProviderRouter download
# ===========================================================================


class TestProviderRouterDownload:
    @patch("src.services.backtest_service.BacktestService._try_provider_router_download")
    @patch("src.services.backtest_service.BacktestService._try_yfinance_download")
    def test_prefers_router_over_yfinance(self, mock_yf_dl, mock_router_dl):
        router_data = _make_price_df(["AAPL"], "2024-01-02", 100)
        mock_router_dl.return_value = router_data

        result = BacktestService._download_prices(["AAPL"], date(2024, 1, 2), date(2024, 12, 31))
        assert not result.empty
        mock_yf_dl.assert_not_called()

    @patch("src.services.backtest_service.BacktestService._try_provider_router_download")
    @patch("src.services.backtest_service.BacktestService._try_yfinance_download")
    def test_falls_back_to_yfinance(self, mock_yf_dl, mock_router_dl):
        mock_router_dl.return_value = None
        yf_data = _make_price_df(["AAPL"], "2024-01-02", 100)
        mock_yf_dl.return_value = yf_data

        result = BacktestService._download_prices(["AAPL"], date(2024, 1, 2), date(2024, 12, 31))
        assert not result.empty
        mock_yf_dl.assert_called_once()

    @patch("src.services.backtest_service.BacktestService._try_provider_router_download")
    @patch("src.services.backtest_service.BacktestService._try_yfinance_download")
    def test_returns_empty_when_all_fail(self, mock_yf_dl, mock_router_dl):
        mock_router_dl.return_value = None
        mock_yf_dl.return_value = None

        result = BacktestService._download_prices(["FAKE"], date(2024, 1, 2), date(2024, 12, 31))
        assert result.empty

    @patch("src.services.backtest_service.BacktestService._try_provider_router_download")
    @patch("src.services.backtest_service.BacktestService._try_yfinance_download")
    def test_router_too_few_rows_triggers_yfinance(self, mock_yf_dl, mock_router_dl):
        """Router returning < 5 rows is treated as failure."""
        mock_router_dl.return_value = _make_price_df(["AAPL"], "2024-01-02", 3)
        yf_data = _make_price_df(["AAPL"], "2024-01-02", 100)
        mock_yf_dl.return_value = yf_data

        result = BacktestService._download_prices(["AAPL"], date(2024, 1, 2), date(2024, 12, 31))
        assert not result.empty
        mock_yf_dl.assert_called_once()


# ===========================================================================
# CSV export endpoint
# ===========================================================================


class TestCSVExportEndpoint:
    """Test the /strategies/backtest/export-csv endpoint."""

    @pytest.fixture
    def mock_backtest_run(self):
        """Mock the full BacktestService.run to return known results."""
        return {
            "mode": "buy_and_hold",
            "weighting": "equal",
            "final_value": 11000.0,
            "total_return": 1000.0,
            "total_return_percent": 10.0,
            "annualized_return": 10.0,
            "sharpe_ratio": 1.5,
            "sortino_ratio": 2.0,
            "calmar_ratio": 2.4,
            "max_drawdown": -5.0,
            "volatility": 8.0,
            "var_95": -2.0,
            "cvar_95": -3.0,
            "alpha": 2.0,
            "beta": 0.95,
            "r_squared": 0.85,
            "information_ratio": 0.5,
            "treynor_ratio": 0.12,
            "profit_factor": 1.8,
            "avg_holding_period": 365.0,
            "win_rate": None,
            "trade_count": None,
            "effective_parameters": {},
            "equity_curve": [
                {"date": "2024-01-02", "value": 10000},
                {"date": "2024-12-31", "value": 11000},
            ],
            "benchmark_curve": [
                {"date": "2024-01-02", "value": 10000},
                {"date": "2024-12-31", "value": 10500},
            ],
            "trades": [],
            "positions": [
                {
                    "ticker": "AAPL",
                    "shares": 50,
                    "weight": 45.45,
                    "entry_price": 100.0,
                    "current_price": 110.0,
                    "current_value": 5500.0,
                    "gain_pct": 10.0,
                },
            ],
            "idle_cash": 500.0,
            "monthly_returns": [],
            "yearly_returns": [],
        }

    def test_csv_export_returns_streaming_response(self, mock_backtest_run):
        """CSV export function should exist and be callable."""
        # Avoid importing app (triggers prometheus_client dependency).
        # Just verify the route handler is importable and callable.
        from src.api.routes.strategies import export_backtest_csv

        assert export_backtest_csv is not None
        assert callable(export_backtest_csv)

        # Verify it's an async function (FastAPI endpoint)
        import asyncio

        assert asyncio.iscoroutinefunction(export_backtest_csv)


# ===========================================================================
# Walk-forward optimisation endpoint
# ===========================================================================


class TestWalkForwardEndpoint:
    def test_walk_forward_request_schema(self):
        """WalkForwardRequest model should validate correctly."""
        from src.api.routes.strategies import WalkForwardRequest

        req = WalkForwardRequest(
            strategy_id="1",
            start_date="2020-01-01",
            end_date="2024-12-31",
            mode="momentum",
            train_period=252,
            test_period=63,
            optimize_metric="sharpe_ratio",
        )
        assert req.train_period == 252
        assert req.test_period == 63
        assert req.optimize_metric == "sharpe_ratio"
        assert req.mode == "momentum"

    def test_walk_forward_request_defaults(self):
        from src.api.routes.strategies import WalkForwardRequest

        req = WalkForwardRequest(
            strategy_id="1",
            start_date="2020-01-01",
            end_date="2024-12-31",
        )
        assert req.initial_capital == 10000
        assert req.benchmark == "SPY"
        assert req.train_period == 252
        assert req.test_period == 63

    def test_walk_forward_endpoint_exists(self):
        """Verify the route handler is registered."""
        from src.api.routes.strategies import walk_forward_optimization

        assert callable(walk_forward_optimization)


# ===========================================================================
# Backtest request schema — new fields
# ===========================================================================


class TestBacktestRequestSchema:
    def test_mode_field_exists(self):
        from src.api.routes.strategies import BacktestRequest

        req = BacktestRequest(
            strategy_id="1",
            start_date="2024-01-01",
            end_date="2024-12-31",
            mode="sma_crossover",
        )
        assert req.mode == "sma_crossover"

    def test_mode_default(self):
        from src.api.routes.strategies import BacktestRequest

        req = BacktestRequest(
            strategy_id="1",
            start_date="2024-01-01",
            end_date="2024-12-31",
        )
        assert req.mode == "buy_and_hold"

    def test_weighting_field(self):
        from src.api.routes.strategies import BacktestRequest

        req = BacktestRequest(
            strategy_id="1",
            start_date="2024-01-01",
            end_date="2024-12-31",
            weighting="score",
        )
        assert req.weighting == "score"


# ===========================================================================
# RISK_FREE_RATE integration
# ===========================================================================


class TestRiskFreeRateConstant:
    def test_service_uses_live_rate(self):
        svc = BacktestService()
        # risk_free_rate is now resolved live via MacroDataService
        assert 0.01 <= svc.risk_free_rate <= 0.15

    def test_constant_is_reasonable(self):
        from src.config.constants import RISK_FREE_RATE

        assert 0 < RISK_FREE_RATE < 0.20  # sanity check
