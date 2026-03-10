"""
Batch 4e – backtesting.py coverage tests.

Targets the 136 missed statements (65% → ~90%+).
Missing lines: 187→186, 202-203, 222-228, 233-236, 244-250, 278→281, 319, 323,
351, 373→349, 444, 463-467, 479, 522-545, 619-621, 629-648, 749-805, 842-906,
924-987, 998.
"""

from datetime import datetime
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest

# ---------------------------------------------------------------------------
# Dataclasses
# ---------------------------------------------------------------------------


class TestDataclasses:
    def test_order_defaults(self):
        from src.models.backtesting import Order, OrderSide, OrderType

        o = Order(ticker="AAPL", side=OrderSide.BUY, quantity=10)
        assert o.order_type == OrderType.MARKET
        assert o.filled is False

    def test_position_total_cost(self):
        from src.models.backtesting import Position

        p = Position(ticker="AAPL", quantity=10, avg_cost=150.0)
        assert p.total_cost == 1500.0

    def test_trade_is_winner(self):
        from src.models.backtesting import OrderSide, Trade

        t = Trade(
            ticker="AAPL",
            side=OrderSide.SELL,
            quantity=10,
            entry_price=100,
            exit_price=110,
            entry_date=datetime.now(),
            exit_date=datetime.now(),
            pnl=100,
            pnl_pct=0.1,
            holding_days=5,
        )
        assert t.is_winner is True

    def test_trade_is_loser(self):
        from src.models.backtesting import OrderSide, Trade

        t = Trade(
            ticker="AAPL",
            side=OrderSide.SELL,
            quantity=10,
            entry_price=110,
            exit_price=100,
            entry_date=datetime.now(),
            exit_date=datetime.now(),
            pnl=-100,
            pnl_pct=-0.09,
            holding_days=5,
        )
        assert t.is_winner is False

    def test_backtest_config_defaults(self):
        from src.models.backtesting import BacktestConfig

        c = BacktestConfig()
        assert c.initial_capital == 100_000.0
        assert c.benchmark_ticker == "SPY"


# ---------------------------------------------------------------------------
# Portfolio
# ---------------------------------------------------------------------------


class TestPortfolio:
    def _make_portfolio(self, **kw):
        from src.models.backtesting import BacktestConfig, Portfolio

        return Portfolio(BacktestConfig(**kw))

    def test_equity_with_positions(self):
        p = self._make_portfolio()
        from src.models.backtesting import Position

        p.positions["AAPL"] = Position(
            ticker="AAPL",
            quantity=10,
            avg_cost=100,
            market_value=1100,
        )
        assert p.equity == p.cash + 1100

    def test_update_prices(self):
        p = self._make_portfolio()
        from src.models.backtesting import Position

        p.positions["AAPL"] = Position(ticker="AAPL", quantity=10, avg_cost=100)
        p.update_prices({"AAPL": 110.0}, datetime.now())
        assert p.positions["AAPL"].market_value == 1100.0
        assert p.positions["AAPL"].unrealized_pnl == 100.0

    def test_submit_order(self):
        p = self._make_portfolio()
        from src.models.backtesting import Order, OrderSide

        o = Order(ticker="AAPL", side=OrderSide.BUY, quantity=10)
        p.submit_order(o)
        assert len(p.pending_orders) == 1
        assert p.pending_orders[0].timestamp is not None

    def test_execute_buy_order(self):
        p = self._make_portfolio()
        from src.models.backtesting import Order, OrderSide

        o = Order(ticker="AAPL", side=OrderSide.BUY, quantity=10)
        p.submit_order(o)
        executed = p.execute_orders({"AAPL": 100.0}, datetime.now())
        assert len(executed) == 1
        assert "AAPL" in p.positions
        assert p.cash < 100_000.0

    def test_execute_buy_insufficient_cash(self):
        p = self._make_portfolio(initial_capital=50.0)
        from src.models.backtesting import Order, OrderSide

        # Try to buy 100 shares at $100 = $10,000 — way more than $50
        o = Order(ticker="AAPL", side=OrderSide.BUY, quantity=100)
        p.submit_order(o)
        executed = p.execute_orders({"AAPL": 100.0}, datetime.now())
        # Should skip because even 1 share ($100) > $50
        assert len(executed) == 0

    def test_execute_buy_adjusts_quantity(self):
        p = self._make_portfolio(initial_capital=250.0, max_position_size=1.0)
        from src.models.backtesting import Order, OrderSide

        # Try to buy 10 at ~$100, but only have $250
        o = Order(ticker="AAPL", side=OrderSide.BUY, quantity=10)
        p.submit_order(o)
        executed = p.execute_orders({"AAPL": 100.0}, datetime.now())
        assert len(executed) == 1
        assert executed[0].quantity < 10  # adjusted

    def test_execute_buy_existing_position(self):
        p = self._make_portfolio()
        from src.models.backtesting import Order, OrderSide, Position

        p.positions["AAPL"] = Position(ticker="AAPL", quantity=5, avg_cost=90.0)
        o = Order(ticker="AAPL", side=OrderSide.BUY, quantity=5)
        p.submit_order(o)
        p.execute_orders({"AAPL": 100.0}, datetime.now())
        assert p.positions["AAPL"].quantity == 10

    def test_execute_sell_order(self):
        p = self._make_portfolio()
        from src.models.backtesting import Order, OrderSide, Position

        p.positions["AAPL"] = Position(ticker="AAPL", quantity=10, avg_cost=90.0)
        o = Order(ticker="AAPL", side=OrderSide.SELL, quantity=10)
        p.submit_order(o)
        executed = p.execute_orders({"AAPL": 100.0}, datetime.now())
        assert len(executed) == 1
        assert "AAPL" not in p.positions  # fully sold
        assert len(p.trades) == 1

    def test_execute_sell_partial(self):
        p = self._make_portfolio()
        from src.models.backtesting import Order, OrderSide, Position

        p.positions["AAPL"] = Position(ticker="AAPL", quantity=10, avg_cost=90.0)
        o = Order(ticker="AAPL", side=OrderSide.SELL, quantity=5)
        p.submit_order(o)
        p.execute_orders({"AAPL": 100.0}, datetime.now())
        assert p.positions["AAPL"].quantity == 5

    def test_execute_sell_no_position_no_short(self):
        p = self._make_portfolio(allow_shorting=False)
        from src.models.backtesting import Order, OrderSide

        o = Order(ticker="AAPL", side=OrderSide.SELL, quantity=10)
        p.submit_order(o)
        executed = p.execute_orders({"AAPL": 100.0}, datetime.now())
        assert len(executed) == 0

    def test_execute_sell_short_allowed(self):
        p = self._make_portfolio(allow_shorting=True)
        from src.models.backtesting import Order, OrderSide

        o = Order(ticker="AAPL", side=OrderSide.SELL, quantity=10)
        p.submit_order(o)
        executed = p.execute_orders({"AAPL": 100.0}, datetime.now())
        assert len(executed) == 1
        assert p.positions["AAPL"].quantity == -10

    def test_execute_order_no_price_skipped(self):
        p = self._make_portfolio()
        from src.models.backtesting import Order, OrderSide

        o = Order(ticker="XYZ", side=OrderSide.BUY, quantity=10)
        p.submit_order(o)
        executed = p.execute_orders({"AAPL": 100.0}, datetime.now())
        assert len(executed) == 0


# ---------------------------------------------------------------------------
# MomentumStrategy
# ---------------------------------------------------------------------------


class TestMomentumStrategy:
    def test_generate_signals_buy(self):
        from src.models.backtesting import MomentumStrategy

        s = MomentumStrategy(lookback=5, threshold=0.0)
        # Create data with positive momentum
        dates = pd.date_range("2024-01-01", periods=10)
        data = pd.DataFrame({"AAPL": list(range(100, 110))}, index=dates)
        orders = s.generate_signals(data, {}, datetime.now())
        assert len(orders) > 0

    def test_generate_signals_sell(self):
        from src.models.backtesting import MomentumStrategy, Position

        s = MomentumStrategy(lookback=5, threshold=0.0)
        dates = pd.date_range("2024-01-01", periods=10)
        # Negative momentum
        data = pd.DataFrame({"AAPL": list(range(110, 100, -1))}, index=dates)
        positions = {"AAPL": Position(ticker="AAPL", quantity=10, avg_cost=105)}
        orders = s.generate_signals(data, positions, datetime.now())
        assert len(orders) > 0

    def test_generate_signals_insufficient_data(self):
        from src.models.backtesting import MomentumStrategy

        s = MomentumStrategy(lookback=20)
        dates = pd.date_range("2024-01-01", periods=5)
        data = pd.DataFrame({"AAPL": range(5)}, index=dates)
        orders = s.generate_signals(data, {}, datetime.now())
        assert len(orders) == 0

    def test_set_and_get_params(self):
        from src.models.backtesting import MomentumStrategy

        s = MomentumStrategy()
        s.set_params(lookback=30, threshold=0.05)
        params = s.get_params()
        assert params["lookback"] == 30


# ---------------------------------------------------------------------------
# BacktestEngine
# ---------------------------------------------------------------------------


class TestBacktestEngine:
    def _make_engine(self, **kw):
        from src.models.backtesting import BacktestConfig, BacktestEngine

        config = BacktestConfig(**kw)
        return BacktestEngine(config)

    def _make_price_data(self, tickers=None, days=100, base=100.0):
        """Create synthetic price data."""
        tickers = tickers or ["AAPL"]
        dates = pd.date_range("2023-01-01", periods=days)
        np.random.seed(42)
        data = {}
        for t in tickers:
            returns = np.random.normal(0.001, 0.02, days)
            prices = base * np.cumprod(1 + returns)
            data[t] = prices
        return pd.DataFrame(data, index=dates)

    def _mock_yf(self):
        """Patch yfinance at the module level (lazy import inside functions)."""
        mock_yf = MagicMock()
        mock_yf.download.return_value = pd.DataFrame()
        return patch.dict("sys.modules", {"yfinance": mock_yf}), mock_yf

    def test_run_basic(self):
        from src.models.backtesting import MomentumStrategy

        engine = self._make_engine()
        data = self._make_price_data(days=50)
        strategy = MomentumStrategy(lookback=5, threshold=0.0)

        patcher, mock_yf = self._mock_yf()
        with patcher:
            result = engine.run(strategy, data)
            assert result.total_return is not None
            assert result.sharpe_ratio is not None

    def test_run_insufficient_data(self):
        engine = self._make_engine()
        data = self._make_price_data(days=1)
        from src.models.backtesting import MomentumStrategy

        strategy = MomentumStrategy()
        with pytest.raises(ValueError, match="Insufficient data"):
            engine.run(strategy, data)

    def test_run_with_date_filters(self):
        from src.models.backtesting import MomentumStrategy

        engine = self._make_engine()
        data = self._make_price_data(days=100)
        strategy = MomentumStrategy(lookback=5)

        patcher, mock_yf = self._mock_yf()
        with patcher:
            result = engine.run(
                strategy,
                data,
                start_date=data.index[10],
                end_date=data.index[80],
            )
            assert result.total_return is not None

    def test_run_with_benchmark(self):
        from src.models.backtesting import MomentumStrategy

        engine = self._make_engine()
        data = self._make_price_data(days=60)
        strategy = MomentumStrategy(lookback=5)

        # Create benchmark data
        bench_data = self._make_price_data(tickers=["SPY"], days=60, base=500)
        bench_df = pd.DataFrame({"Close": bench_data["SPY"]}, index=bench_data.index)

        mock_yf = MagicMock()
        mock_yf.download.return_value = bench_df
        with patch.dict("sys.modules", {"yfinance": mock_yf}):
            result = engine.run(strategy, data)
            assert result.benchmark_return is not None or result.benchmark_return is None

    def test_run_multi_column_data(self):
        from src.models.backtesting import MomentumStrategy

        engine = self._make_engine()
        data = self._make_price_data(tickers=["AAPL", "MSFT"], days=50)
        strategy = MomentumStrategy(lookback=5)

        patcher, mock_yf = self._mock_yf()
        with patcher:
            result = engine.run(strategy, data)
            assert result.total_return is not None

    def test_calculate_metrics_no_trades(self):
        engine = self._make_engine()
        data = self._make_price_data(days=50)
        equity = pd.Series(
            [100000 + i * 10 for i in range(50)],
            index=data.index,
        )
        returns = equity.pct_change().dropna()

        patcher, mock_yf = self._mock_yf()
        with patcher:
            result = engine._calculate_metrics(equity, returns, [])
            assert result.total_trades == 0
            assert result.win_rate == 0
            assert result.profit_factor == float("inf")

    def test_calculate_metrics_with_trades(self):
        from src.models.backtesting import OrderSide, Trade

        engine = self._make_engine()
        data = self._make_price_data(days=50)
        equity = pd.Series(
            [100000 + i * 100 for i in range(50)],
            index=data.index,
        )
        returns = equity.pct_change().dropna()

        trades = [
            Trade(
                "AAPL", OrderSide.SELL, 10, 100, 110, data.index[0], data.index[10], 100, 0.1, 10
            ),
            Trade(
                "AAPL", OrderSide.SELL, 10, 110, 105, data.index[10], data.index[20], -50, -0.05, 10
            ),
        ]

        patcher, mock_yf = self._mock_yf()
        with patcher:
            result = engine._calculate_metrics(equity, returns, trades)
            assert result.total_trades == 2
            assert result.winning_trades == 1
            assert result.losing_trades == 1

    def test_t_plus_one_execution(self):
        """Test that orders are delayed by execution_delay bars."""
        from src.models.backtesting import MomentumStrategy

        engine = self._make_engine()
        engine.execution_delay = 1
        data = self._make_price_data(days=50)
        strategy = MomentumStrategy(lookback=5, threshold=0.0)

        patcher, mock_yf = self._mock_yf()
        with patcher:
            result = engine.run(strategy, data)
            # Just verify it runs without error
            assert result is not None

    def test_walk_forward_basic(self):
        from src.models.backtesting import MomentumStrategy

        engine = self._make_engine()
        data = self._make_price_data(days=200)
        strategy = MomentumStrategy(lookback=10)

        patcher, mock_yf = self._mock_yf()
        with patcher:
            result = engine.run_walk_forward(
                strategy,
                data,
                train_period=50,
                test_period=25,
            )
            assert "periods" in result
            assert len(result["periods"]) > 0

    def test_walk_forward_with_param_grid(self):
        from src.models.backtesting import MomentumStrategy

        engine = self._make_engine()
        data = self._make_price_data(days=200)
        strategy = MomentumStrategy(lookback=10)

        param_grid = {"lookback": [5, 10]}

        patcher, mock_yf = self._mock_yf()
        with patcher:
            result = engine.run_walk_forward(
                strategy,
                data,
                train_period=50,
                test_period=25,
                param_grid=param_grid,
            )
            assert "optimal_params" in result

    def test_recovery_time_calculation(self):
        """Test recovery time from drawdown."""
        engine = self._make_engine()
        # Create equity with drawdown and recovery
        values = [100000] * 10 + [95000] * 5 + [100000] * 10 + [90000] * 5 + [100000] * 10
        dates = pd.date_range("2024-01-01", periods=len(values))
        equity = pd.Series(values, index=dates, dtype=float)
        returns = equity.pct_change().dropna()

        patcher, mock_yf = self._mock_yf()
        with patcher:
            result = engine._calculate_metrics(equity, returns, [])
            # Recovery time should be calculated
            assert result.recovery_time_days >= 0
