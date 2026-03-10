"""
Tests for Backtesting Engine
"""

from datetime import datetime

import numpy as np
import pandas as pd
import pytest

from src.models.backtesting import (
    BacktestConfig,
    BacktestEngine,
    BacktestResult,
    BuyAndHoldStrategy,
    MomentumStrategy,
    Order,
    OrderSide,
    OrderType,
    Portfolio,
    Position,
    Trade,
)


class TestOrderAndPosition:
    """Tests for Order and Position classes."""

    def test_order_creation(self):
        order = Order(ticker="AAPL", side=OrderSide.BUY, quantity=100, order_type=OrderType.MARKET)

        assert order.ticker == "AAPL"
        assert order.side == OrderSide.BUY
        assert order.quantity == 100
        assert order.filled is False

    def test_position_properties(self):
        position = Position(ticker="AAPL", quantity=100, avg_cost=150.0)

        assert position.total_cost == 15000.0

    def test_trade_is_winner(self):
        winner = Trade(
            ticker="AAPL",
            side=OrderSide.SELL,
            quantity=100,
            entry_price=150.0,
            exit_price=160.0,
            entry_date=datetime(2023, 1, 1),
            exit_date=datetime(2023, 2, 1),
            pnl=1000.0,
            pnl_pct=0.0667,
            holding_days=31,
        )

        loser = Trade(
            ticker="AAPL",
            side=OrderSide.SELL,
            quantity=100,
            entry_price=150.0,
            exit_price=140.0,
            entry_date=datetime(2023, 1, 1),
            exit_date=datetime(2023, 2, 1),
            pnl=-1000.0,
            pnl_pct=-0.0667,
            holding_days=31,
        )

        assert winner.is_winner is True
        assert loser.is_winner is False


class TestBacktestConfig:
    """Tests for BacktestConfig."""

    def test_default_config(self):
        config = BacktestConfig()

        assert config.initial_capital == 100_000.0
        assert config.commission_rate == 0.001
        assert config.slippage_rate == 0.0005
        assert config.max_position_size == 0.10
        assert config.allow_shorting is False
        assert config.benchmark_ticker == "SPY"

    def test_custom_config(self):
        config = BacktestConfig(
            initial_capital=50_000.0, commission_rate=0.002, allow_shorting=True
        )

        assert config.initial_capital == 50_000.0
        assert config.commission_rate == 0.002
        assert config.allow_shorting is True


class TestPortfolio:
    """Tests for Portfolio class."""

    @pytest.fixture
    def portfolio(self):
        config = BacktestConfig(initial_capital=100_000.0, max_position_size=1.0)
        return Portfolio(config)

    def test_initial_state(self, portfolio):
        assert portfolio.cash == 100_000.0
        assert len(portfolio.positions) == 0
        assert portfolio.equity == 100_000.0

    def test_submit_order(self, portfolio):
        order = Order(ticker="AAPL", side=OrderSide.BUY, quantity=100, order_type=OrderType.MARKET)

        portfolio.submit_order(order)

        assert len(portfolio.pending_orders) == 1

    def test_execute_buy_order(self, portfolio):
        order = Order(
            ticker="AAPL",
            side=OrderSide.BUY,
            quantity=100,
            order_type=OrderType.MARKET,
            timestamp=datetime.now(),
        )

        portfolio.submit_order(order)

        prices = {"AAPL": 150.0}
        executed = portfolio.execute_orders(prices, datetime.now())

        assert len(executed) == 1
        assert "AAPL" in portfolio.positions
        assert portfolio.positions["AAPL"].quantity == 100
        assert portfolio.cash < 100_000.0  # Cash reduced

    def test_execute_sell_order(self, portfolio):
        # First buy
        buy_order = Order(
            ticker="AAPL",
            side=OrderSide.BUY,
            quantity=100,
            order_type=OrderType.MARKET,
            timestamp=datetime.now(),
        )
        portfolio.submit_order(buy_order)
        portfolio.execute_orders({"AAPL": 150.0}, datetime.now())

        # Then sell
        sell_order = Order(
            ticker="AAPL",
            side=OrderSide.SELL,
            quantity=100,
            order_type=OrderType.MARKET,
            timestamp=datetime.now(),
        )
        portfolio.submit_order(sell_order)
        executed = portfolio.execute_orders({"AAPL": 160.0}, datetime.now())

        assert len(executed) == 1
        assert "AAPL" not in portfolio.positions  # Position closed
        assert len(portfolio.trades) == 1

    def test_update_prices(self, portfolio):
        # Create position
        order = Order(
            ticker="AAPL",
            side=OrderSide.BUY,
            quantity=100,
            order_type=OrderType.MARKET,
            timestamp=datetime.now(),
        )
        portfolio.submit_order(order)
        portfolio.execute_orders({"AAPL": 150.0}, datetime.now())

        # Update prices
        portfolio.update_prices({"AAPL": 160.0}, datetime.now())

        assert portfolio.positions["AAPL"].market_value == 16_000.0


class TestMomentumStrategy:
    """Tests for MomentumStrategy."""

    def test_strategy_initialization(self):
        strategy = MomentumStrategy(lookback=20, threshold=0.02, position_size=0.1)

        assert strategy.lookback == 20
        assert strategy.threshold == 0.02
        assert strategy.name == "Momentum"

    def test_generate_signals_with_positive_momentum(self):
        strategy = MomentumStrategy(lookback=5, threshold=0.0)

        # Create upward trending data
        dates = pd.date_range(start="2023-01-01", periods=10, freq="B")
        data = pd.DataFrame(
            {"AAPL": [100, 102, 104, 106, 108, 110, 112, 114, 116, 118]}, index=dates
        )

        orders = strategy.generate_signals(data, {}, dates[-1])

        # Should generate buy signal for positive momentum
        buy_orders = [o for o in orders if o.side == OrderSide.BUY]
        assert len(buy_orders) > 0


class TestBacktestEngine:
    """Tests for BacktestEngine."""

    @pytest.fixture
    def sample_data(self):
        """Create sample price data."""
        dates = pd.date_range(start="2023-01-01", periods=252, freq="B")
        np.random.seed(42)

        # Create trending price data
        returns = np.random.normal(0.0005, 0.02, 252)
        prices = 100 * (1 + returns).cumprod()

        return pd.DataFrame({"AAPL": prices}, index=dates)

    def test_engine_initialization(self):
        config = BacktestConfig(initial_capital=50_000.0)
        engine = BacktestEngine(config)

        assert engine.config.initial_capital == 50_000.0

    def test_run_backtest(self, sample_data):
        config = BacktestConfig(initial_capital=100_000.0)
        engine = BacktestEngine(config)
        strategy = MomentumStrategy(lookback=20, threshold=0.0)

        result = engine.run(strategy, sample_data)

        assert isinstance(result, BacktestResult)
        assert len(result.equity_curve) > 0
        assert len(result.returns) > 0

    def test_backtest_result_metrics(self, sample_data):
        config = BacktestConfig(initial_capital=100_000.0)
        engine = BacktestEngine(config)
        strategy = MomentumStrategy(lookback=20, threshold=0.0)

        result = engine.run(strategy, sample_data)

        # Check all required metrics are calculated
        assert hasattr(result, "total_return")
        assert hasattr(result, "cagr")
        assert hasattr(result, "sharpe_ratio")
        assert hasattr(result, "sortino_ratio")
        assert hasattr(result, "max_drawdown")
        assert hasattr(result, "volatility")
        assert hasattr(result, "var_95")
        assert hasattr(result, "win_rate")

    def test_backtest_with_date_filter(self, sample_data):
        engine = BacktestEngine()
        strategy = MomentumStrategy()

        start_date = datetime(2023, 3, 1)
        end_date = datetime(2023, 6, 30)

        result = engine.run(strategy, sample_data, start_date=start_date, end_date=end_date)

        # Should only include data in date range
        assert result.equity_curve.index.min() >= start_date
        assert result.equity_curve.index.max() <= end_date


class TestBacktestResult:
    """Tests for BacktestResult dataclass."""

    def test_result_attributes(self):
        equity = pd.Series([100000, 101000, 102000])
        returns = pd.Series([0.01, 0.0099])
        drawdown = pd.Series([0, -0.01, 0])

        result = BacktestResult(
            equity_curve=equity,
            returns=returns,
            drawdown=drawdown,
            total_return=0.02,
            cagr=0.08,
            sharpe_ratio=1.5,
            sortino_ratio=2.0,
            max_drawdown=0.01,
            calmar_ratio=8.0,
            volatility=0.15,
            downside_volatility=0.10,
            var_95=-0.02,
            cvar_95=-0.03,
            total_trades=10,
            winning_trades=6,
            losing_trades=4,
            win_rate=0.6,
            avg_win=500,
            avg_loss=300,
            profit_factor=1.67,
            avg_holding_period=5,
            trades=[],
        )

        assert result.total_return == 0.02
        assert result.sharpe_ratio == 1.5
        assert result.win_rate == 0.6


# ===========================================================================
# BuyAndHoldStrategy
# ===========================================================================


class TestBuyAndHoldStrategy:
    """Unit tests for the BuyAndHoldStrategy class."""

    def test_equal_weight_allocation(self):
        """Equal-weight splits capital evenly, buying whole shares."""
        prices = {"AAPL": 100.0, "MSFT": 50.0}
        s = BuyAndHoldStrategy(1000, prices)

        orders = dict(s.planned_orders)
        # $500 target each: 5 shares of AAPL, 10 shares of MSFT
        assert orders["AAPL"] == 5
        assert orders["MSFT"] == 10
        assert s.idle_cash >= 0
        assert s.idle_cash < 50  # Should be minimal

    def test_whole_shares_only(self):
        """No fractional shares — quantities must be integers."""
        prices = {"AAPL": 170.0, "MSFT": 380.0, "GOOGL": 140.0}
        s = BuyAndHoldStrategy(1000, prices)
        for _, qty in s.planned_orders:
            assert isinstance(qty, int)
            assert qty >= 1

    def test_greedy_second_pass(self):
        """Second pass should reduce idle cash by buying extra shares."""
        prices = {"A": 100.0, "B": 100.0}
        # Equal weight → $500 each → 5 shares each → $0 idle
        s = BuyAndHoldStrategy(1000, prices)
        total_invested = sum(qty * prices[t] for t, qty in s.planned_orders)
        assert total_invested == 1000.0
        assert s.idle_cash == 0.0

    def test_greedy_pass_buys_cheapest(self):
        """Second pass should prefer cheaper stocks to maximise deployment."""
        prices = {"EXPENSIVE": 300.0, "CHEAP": 10.0}
        # Equal: $500 each → 1 EXPENSIVE ($300 spent), 50 CHEAP ($500 spent)
        # Remaining: $200 → greedy can buy 20 more CHEAP
        s = BuyAndHoldStrategy(1000, prices)
        orders = dict(s.planned_orders)
        # 50 + 20 = 70 cheap, or close to that
        assert orders.get("CHEAP", 0) > 50
        assert s.idle_cash < 10  # Most cash should be deployed

    def test_single_expensive_stock(self):
        """If one stock is too expensive, capital goes to affordable ones."""
        prices = {"PRICEY": 9000.0, "BUDGET": 50.0}
        s = BuyAndHoldStrategy(1000, prices)
        orders = dict(s.planned_orders)
        assert "PRICEY" not in orders  # Can't afford at $9000
        assert orders["BUDGET"] >= 1
        assert s.idle_cash < 50

    def test_all_too_expensive(self):
        """All stocks too expensive → zero orders, full idle cash."""
        prices = {"X": 50000.0, "Y": 80000.0}
        s = BuyAndHoldStrategy(1000, prices)
        assert len(s.planned_orders) == 0
        assert s.idle_cash == 1000.0

    def test_zero_price_skipped(self):
        """Stocks with zero or NaN price are excluded."""
        prices = {"GOOD": 100.0, "ZERO": 0.0, "NAN": float("nan")}
        s = BuyAndHoldStrategy(1000, prices)
        tickers = [t for t, _ in s.planned_orders]
        assert "ZERO" not in tickers
        assert "NAN" not in tickers
        assert "GOOD" in tickers

    def test_score_weighted_allocation(self):
        """Score-weighted gives more shares to higher-scored stocks."""
        prices = {"HIGH": 100.0, "LOW": 100.0}
        allocations = {"HIGH": 0.8, "LOW": 0.2}
        s = BuyAndHoldStrategy(1000, prices, allocations=allocations)
        orders = dict(s.planned_orders)
        assert orders["HIGH"] > orders["LOW"]

    def test_generate_signals_once(self):
        """generate_signals should emit orders only on first call."""
        prices = {"AAPL": 100.0}
        s = BuyAndHoldStrategy(1000, prices)
        data = pd.DataFrame({"AAPL": [100, 101]})
        ts = datetime(2024, 1, 2)

        orders = s.generate_signals(data, {}, ts)
        assert len(orders) > 0
        assert all(o.side == OrderSide.BUY for o in orders)

        # Second call returns empty
        orders2 = s.generate_signals(data, {}, ts)
        assert orders2 == []

    def test_empty_prices(self):
        """Empty prices dict → full idle cash."""
        s = BuyAndHoldStrategy(1000, {})
        assert len(s.planned_orders) == 0
        assert s.idle_cash == 1000.0
