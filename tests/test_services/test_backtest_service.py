"""Tests for backtest_service – real BacktestEngine backed by mocked yfinance data."""

from datetime import date, datetime
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest

from src.services.backtest_service import _CATEGORY_TICKERS, _DEFAULT_TICKERS, BacktestService

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------


def _make_price_df(tickers: list[str], start: str, periods: int = 252) -> pd.DataFrame:
    """Create a synthetic price DataFrame that looks like yfinance output."""
    dates = pd.bdate_range(start=start, periods=periods)
    rng = np.random.default_rng(42)
    data = {}
    for t in tickers:
        # Random walk with upward drift
        returns = rng.normal(0.0004, 0.015, size=periods)
        prices = 100 * np.exp(np.cumsum(returns))
        data[t] = prices
    df = pd.DataFrame(data, index=dates)
    return df


@pytest.fixture
def svc():
    return BacktestService()


@pytest.fixture
def mock_strategy():
    s = MagicMock()
    s.id = 1
    s.slug = "test-momentum"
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
    """252 trading days of synthetic close prices for 3 tickers."""
    return _make_price_df(["AAPL", "MSFT", "GOOGL"], "2024-01-02", 252)


# ---------------------------------------------------------------------------
# _get_tickers_for_strategy
# ---------------------------------------------------------------------------


class TestGetTickersForStrategy:
    def test_category_fallback(self, mock_strategy):
        tickers = BacktestService._get_tickers_for_strategy(mock_strategy, db=None)
        assert isinstance(tickers, list)
        assert len(tickers) > 0
        # Should match momentum category
        assert tickers == _CATEGORY_TICKERS["momentum"][:10]

    def test_unknown_category_uses_defaults(self, mock_strategy):
        mock_strategy.category.value = "nonexistent_category"
        tickers = BacktestService._get_tickers_for_strategy(mock_strategy, db=None)
        assert tickers == _DEFAULT_TICKERS

    def test_db_alignments_preferred(self, mock_strategy):
        """When DB has aligned tickers, those are used."""
        mock_db = MagicMock()
        mock_rows = [MagicMock(ticker="TSLA"), MagicMock(ticker="NVDA"), MagicMock(ticker="AMD")]
        mock_db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = mock_rows
        tickers = BacktestService._get_tickers_for_strategy(mock_strategy, db=mock_db)
        assert tickers == ["TSLA", "NVDA", "AMD"]

    def test_db_too_few_alignments_falls_back(self, mock_strategy):
        """If DB returns < 3 aligned tickers, fall back to category."""
        mock_db = MagicMock()
        mock_rows = [MagicMock(ticker="TSLA")]  # Only 1
        mock_db.query.return_value.filter.return_value.order_by.return_value.limit.return_value.all.return_value = mock_rows
        tickers = BacktestService._get_tickers_for_strategy(mock_strategy, db=mock_db)
        # Should fall back to category
        assert len(tickers) >= 3


# ---------------------------------------------------------------------------
# _download_prices
# ---------------------------------------------------------------------------


class TestDownloadPrices:
    @patch("src.services.backtest_service.yf")
    def test_returns_dataframe(self, mock_yf, price_df):
        mock_yf.download.return_value = price_df
        result = BacktestService._download_prices(
            ["AAPL", "MSFT", "GOOGL"],
            date(2024, 1, 2),
            date(2024, 12, 31),
        )
        assert isinstance(result, pd.DataFrame)
        assert len(result) > 0

    @patch("src.services.backtest_service.yf")
    def test_empty_download(self, mock_yf):
        mock_yf.download.return_value = pd.DataFrame()
        result = BacktestService._download_prices(["FAKE"], date(2024, 1, 1), date(2024, 12, 31))
        assert result.empty

    @patch("src.services.backtest_service.yf")
    def test_handles_multi_index(self, mock_yf, price_df):
        # Simulate yfinance multi-index output
        arrays = [
            ["Close"] * 3,
            ["AAPL", "MSFT", "GOOGL"],
        ]
        tuples = list(zip(*arrays))
        mi = pd.MultiIndex.from_tuples(tuples, names=["Price", "Ticker"])
        multi_df = pd.DataFrame(price_df.values, index=price_df.index, columns=mi)
        mock_yf.download.return_value = multi_df

        result = BacktestService._download_prices(
            ["AAPL", "MSFT", "GOOGL"],
            date(2024, 1, 2),
            date(2024, 12, 31),
        )
        assert len(result.columns) == 3


# ---------------------------------------------------------------------------
# _format_result
# ---------------------------------------------------------------------------


class TestFormatResult:
    def test_has_required_keys(self):
        """Formatted result must have all keys the API route expects."""
        from src.models.backtesting import BacktestResult, OrderSide, Trade

        equity = pd.Series(
            [10000, 10100, 10200, 10300],
            index=pd.bdate_range("2024-01-02", periods=4),
        )
        returns = equity.pct_change().dropna()
        trade = Trade(
            ticker="AAPL",
            side=OrderSide.SELL,
            quantity=10,
            entry_price=150.0,
            exit_price=155.0,
            entry_date=datetime(2024, 1, 3),
            exit_date=datetime(2024, 1, 5),
            pnl=50.0,
            pnl_pct=0.0333,
            holding_days=2,
        )
        result = BacktestResult(
            equity_curve=equity,
            returns=returns,
            drawdown=pd.Series([0, 0, 0], index=equity.index[1:]),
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
            total_trades=1,
            winning_trades=1,
            losing_trades=0,
            win_rate=1.0,
            avg_win=50.0,
            avg_loss=0.0,
            profit_factor=float("inf"),
            avg_holding_period=2.0,
            benchmark_return=0.10,
            alpha=0.02,
            beta=0.95,
            trades=[trade],
        )

        formatted = BacktestService._format_result(result, {"lookback": 20}, 10000, mode="momentum")

        required_keys = {
            "effective_parameters",
            "final_value",
            "total_return",
            "total_return_percent",
            "annualized_return",
            "sharpe_ratio",
            "max_drawdown",
            "volatility",
            "win_rate",
            "trade_count",
            "benchmark_return",
            "alpha",
            "beta",
            "equity_curve",
            "benchmark_curve",
            "trades",
            "mode",
            "weighting",
            "positions",
            "idle_cash",
        }
        assert required_keys.issubset(formatted.keys())
        assert formatted["mode"] == "momentum"
        assert formatted["win_rate"] is not None
        assert formatted["trade_count"] is not None

    def test_equity_curve_is_list_of_dicts(self):
        from src.models.backtesting import BacktestResult

        equity = pd.Series(
            [10000, 10100],
            index=pd.bdate_range("2024-01-02", periods=2),
        )
        result = BacktestResult(
            equity_curve=equity,
            returns=equity.pct_change().dropna(),
            drawdown=pd.Series([0], index=equity.index[1:]),
            total_return=0.01,
            cagr=0.04,
            sharpe_ratio=1.0,
            sortino_ratio=1.2,
            max_drawdown=0.01,
            calmar_ratio=4.0,
            volatility=0.04,
            downside_volatility=0.03,
            var_95=-0.01,
            cvar_95=-0.015,
            total_trades=0,
            winning_trades=0,
            losing_trades=0,
            win_rate=0.0,
            avg_win=0.0,
            avg_loss=0.0,
            profit_factor=0.0,
            avg_holding_period=0.0,
            trades=[],
        )

        formatted = BacktestService._format_result(result, {}, 10000)
        assert isinstance(formatted["equity_curve"], list)
        assert len(formatted["equity_curve"]) == 2
        assert "date" in formatted["equity_curve"][0]
        assert "value" in formatted["equity_curve"][0]

    def test_trade_format(self):
        from src.models.backtesting import BacktestResult, OrderSide, Trade

        trade = Trade(
            ticker="MSFT",
            side=OrderSide.SELL,
            quantity=5,
            entry_price=400.0,
            exit_price=420.0,
            entry_date=datetime(2024, 3, 1),
            exit_date=datetime(2024, 3, 15),
            pnl=100.0,
            pnl_pct=0.05,
            holding_days=14,
        )
        equity = pd.Series(
            [10000, 10100],
            index=pd.bdate_range("2024-01-02", periods=2),
        )
        result = BacktestResult(
            equity_curve=equity,
            returns=equity.pct_change().dropna(),
            drawdown=pd.Series([0], index=equity.index[1:]),
            total_return=0.01,
            cagr=0.04,
            sharpe_ratio=1.0,
            sortino_ratio=1.0,
            max_drawdown=0.01,
            calmar_ratio=4.0,
            volatility=0.04,
            downside_volatility=0.03,
            var_95=-0.01,
            cvar_95=-0.015,
            total_trades=1,
            winning_trades=1,
            losing_trades=0,
            win_rate=1.0,
            avg_win=100.0,
            avg_loss=0.0,
            profit_factor=float("inf"),
            avg_holding_period=14.0,
            trades=[trade],
        )

        formatted = BacktestService._format_result(result, {}, 10000, mode="momentum")
        t = formatted["trades"][0]
        assert t["ticker"] == "MSFT"
        assert t["shares"] == 5
        assert t["pnl"] == 100.0
        assert t["pnl_percent"] == 5.0
        assert t["entry_date"] == "2024-03-01"
        assert t["exit_date"] == "2024-03-15"


# ---------------------------------------------------------------------------
# run (async, end-to-end with mocked yfinance)
# ---------------------------------------------------------------------------


class TestBacktestRunMomentum:
    """Existing momentum-mode tests (now explicitly passing mode='momentum')."""

    @pytest.mark.asyncio
    @patch("src.services.backtest_service.yf")
    async def test_run_returns_required_keys(self, mock_yf, svc, mock_strategy):
        mock_yf.download.return_value = _make_price_df(
            _CATEGORY_TICKERS["momentum"][:10], "2024-01-02", 252
        )
        result = await svc.run(mock_strategy, date(2024, 1, 2), date(2024, 12, 31), mode="momentum")
        required = {
            "final_value",
            "total_return",
            "total_return_percent",
            "annualized_return",
            "sharpe_ratio",
            "max_drawdown",
            "volatility",
            "win_rate",
            "trade_count",
            "equity_curve",
            "trades",
            "mode",
            "weighting",
        }
        assert required.issubset(result.keys())
        assert result["mode"] == "momentum"

    @pytest.mark.asyncio
    @patch("src.services.backtest_service.yf")
    async def test_run_positive_final_value(self, mock_yf, svc, mock_strategy):
        mock_yf.download.return_value = _make_price_df(
            _CATEGORY_TICKERS["momentum"][:10], "2024-01-02", 252
        )
        result = await svc.run(
            mock_strategy,
            date(2024, 1, 2),
            date(2024, 12, 31),
            initial_capital=10000,
            mode="momentum",
        )
        assert result["final_value"] > 0

    @pytest.mark.asyncio
    async def test_run_risk_free_rate(self, svc):
        # risk_free_rate is now resolved live via MacroDataService;
        # just verify it's a sane positive decimal.
        assert 0.01 <= svc.risk_free_rate <= 0.15

    @pytest.mark.asyncio
    @patch("src.services.backtest_service.yf")
    async def test_run_equity_curve_not_empty(self, mock_yf, svc, mock_strategy):
        mock_yf.download.return_value = _make_price_df(
            _CATEGORY_TICKERS["momentum"][:10], "2024-01-02", 252
        )
        result = await svc.run(mock_strategy, date(2024, 1, 2), date(2024, 12, 31), mode="momentum")
        assert len(result["equity_curve"]) > 0
        assert "date" in result["equity_curve"][0]
        assert "value" in result["equity_curve"][0]

    @pytest.mark.asyncio
    @patch("src.services.backtest_service.yf")
    async def test_run_trades_have_real_format(self, mock_yf, svc, mock_strategy):
        mock_yf.download.return_value = _make_price_df(
            _CATEGORY_TICKERS["momentum"][:10], "2024-01-02", 252
        )
        result = await svc.run(mock_strategy, date(2024, 1, 2), date(2024, 12, 31), mode="momentum")
        if result["trades"]:
            t = result["trades"][0]
            required_keys = {
                "ticker",
                "entry_date",
                "exit_date",
                "entry_price",
                "exit_price",
                "shares",
                "pnl",
                "pnl_percent",
                "side",
            }
            assert required_keys.issubset(t.keys())

    @pytest.mark.asyncio
    @patch("src.services.backtest_service.yf")
    async def test_run_with_custom_benchmark(self, mock_yf, svc, mock_strategy):
        mock_yf.download.return_value = _make_price_df(
            _CATEGORY_TICKERS["momentum"][:10], "2024-01-02", 252
        )
        result = await svc.run(
            mock_strategy,
            date(2024, 1, 2),
            date(2024, 12, 31),
            benchmark="QQQ",
            mode="momentum",
        )
        assert "final_value" in result

    @pytest.mark.asyncio
    @patch("src.services.backtest_service.yf")
    async def test_run_raises_on_no_data(self, mock_yf, svc, mock_strategy):
        mock_yf.download.return_value = pd.DataFrame()
        with pytest.raises(ValueError, match="sufficient price data"):
            await svc.run(mock_strategy, date(2024, 1, 2), date(2024, 12, 31))

    @pytest.mark.asyncio
    @patch("src.services.backtest_service.yf")
    async def test_run_with_parameter_overrides(self, mock_yf, svc, mock_strategy):
        mock_strategy.parameters = {
            "momentum_lookback": {"type": "range", "default": 20},
            "max_position_size": {"type": "range", "default": 0.10},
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
            parameter_overrides={"momentum_lookback": 10},
            mode="momentum",
        )
        assert result["effective_parameters"]["momentum_lookback"] == 10


# ---------------------------------------------------------------------------
# Buy-and-hold mode (default)
# ---------------------------------------------------------------------------


class TestBacktestRunBuyAndHold:
    """Tests for the buy-and-hold backtest mode."""

    @pytest.mark.asyncio
    @patch("src.services.backtest_service.yf")
    async def test_default_mode_is_buy_and_hold(self, mock_yf, svc, mock_strategy):
        mock_yf.download.return_value = _make_price_df(
            _CATEGORY_TICKERS["momentum"][:10], "2024-01-02", 252
        )
        result = await svc.run(mock_strategy, date(2024, 1, 2), date(2024, 12, 31))
        assert result["mode"] == "buy_and_hold"
        assert result["weighting"] == "equal"

    @pytest.mark.asyncio
    @patch("src.services.backtest_service.yf")
    async def test_positions_in_result(self, mock_yf, svc, mock_strategy):
        mock_yf.download.return_value = _make_price_df(
            _CATEGORY_TICKERS["momentum"][:10], "2024-01-02", 252
        )
        result = await svc.run(mock_strategy, date(2024, 1, 2), date(2024, 12, 31))
        assert result["positions"] is not None
        assert isinstance(result["positions"], list)
        assert len(result["positions"]) > 0
        pos = result["positions"][0]
        assert "ticker" in pos
        assert "shares" in pos
        assert "entry_price" in pos
        assert "current_price" in pos
        assert "current_value" in pos
        assert "gain_pct" in pos
        assert "weight" in pos

    @pytest.mark.asyncio
    @patch("src.services.backtest_service.yf")
    async def test_idle_cash_in_result(self, mock_yf, svc, mock_strategy):
        mock_yf.download.return_value = _make_price_df(
            _CATEGORY_TICKERS["momentum"][:10], "2024-01-02", 252
        )
        result = await svc.run(mock_strategy, date(2024, 1, 2), date(2024, 12, 31))
        assert result["idle_cash"] is not None
        assert isinstance(result["idle_cash"], float)
        assert result["idle_cash"] >= 0

    @pytest.mark.asyncio
    @patch("src.services.backtest_service.yf")
    async def test_trading_metrics_null_for_buy_hold(self, mock_yf, svc, mock_strategy):
        mock_yf.download.return_value = _make_price_df(
            _CATEGORY_TICKERS["momentum"][:10], "2024-01-02", 252
        )
        result = await svc.run(mock_strategy, date(2024, 1, 2), date(2024, 12, 31))
        assert result["win_rate"] is None
        assert result["trade_count"] is None
        assert result["trades"] == []

    @pytest.mark.asyncio
    @patch("src.services.backtest_service.yf")
    async def test_buy_hold_positive_final_value(self, mock_yf, svc, mock_strategy):
        mock_yf.download.return_value = _make_price_df(
            _CATEGORY_TICKERS["momentum"][:10], "2024-01-02", 252
        )
        result = await svc.run(
            mock_strategy, date(2024, 1, 2), date(2024, 12, 31), initial_capital=10000
        )
        assert result["final_value"] > 0
        # Idle cash + sum(position values) should ≈ final_value
        pos_total = sum(p["current_value"] for p in result["positions"])
        assert abs(pos_total + result["idle_cash"] - result["final_value"]) < 1.0

    @pytest.mark.asyncio
    @patch("src.services.backtest_service.yf")
    async def test_score_weighted_mode(self, mock_yf, svc, mock_strategy):
        """Score weighting falls back to equal when no DB scores."""
        mock_yf.download.return_value = _make_price_df(
            _CATEGORY_TICKERS["momentum"][:10], "2024-01-02", 252
        )
        result = await svc.run(
            mock_strategy,
            date(2024, 1, 2),
            date(2024, 12, 31),
            weighting="score",
        )
        assert result["weighting"] == "score"
        assert result["positions"] is not None
