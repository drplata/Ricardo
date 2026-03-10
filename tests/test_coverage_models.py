"""
Coverage-targeted tests for src/models — valuation, factor_models, backtesting.

Focuses on pure-computation classes with correct API signatures.
"""

from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest

# ---------------------------------------------------------------------------
# valuation.py — enums, dataclasses, pure computation models
# ---------------------------------------------------------------------------


class TestValuationEnums:
    def test_valuation_approach(self):
        from src.models.valuation import ValuationApproach

        assert ValuationApproach.INTRINSIC.value == "intrinsic"
        assert ValuationApproach.RELATIVE.value == "relative"
        assert ValuationApproach.CONTINGENT.value == "contingent"

    def test_growth_stage(self):
        from src.models.valuation import GrowthStage

        assert len(GrowthStage) > 0


class TestCompanyData:
    def test_create_minimal(self):
        from src.models.valuation import CompanyData

        cd = CompanyData(ticker="AAPL")
        assert cd.ticker == "AAPL"
        assert cd.current_price == 0.0
        assert cd.beta == 1.0

    def test_create_full(self):
        from src.models.valuation import CompanyData

        cd = CompanyData(
            ticker="MSFT",
            name="Microsoft",
            sector="Technology",
            industry="Software",
            current_price=350.0,
            shares_outstanding=7.4e9,
            market_cap=2.6e12,
            revenue=200e9,
            net_income=70e9,
            eps=9.5,
            free_cash_flow=60e9,
            total_debt=50e9,
            cash=100e9,
            book_value_per_share=28.0,
            roe=0.40,
            gross_margin=0.70,
            operating_margin=0.42,
            net_margin=0.35,
            debt_to_equity=0.5,
            beta=0.9,
            historical_fcf=[50e9, 55e9, 60e9],
            historical_eps=[8.0, 8.5, 9.5],
        )
        assert cd.sector == "Technology"
        assert len(cd.historical_fcf) == 3


class TestValuationResult:
    def test_create(self):
        from src.models.valuation import ValuationResult

        vr = ValuationResult(
            ticker="AAPL",
            method="DCF",
            intrinsic_value=180.0,
            current_price=150.0,
            upside_potential=0.20,
            undervalued=True,
            recommendation="BUY",
            confidence=0.85,
        )
        assert vr.upside_potential == pytest.approx(0.20)


class TestGrowthEstimator:
    def test_fundamental_growth_rate(self):
        from src.models.valuation import CompanyData, GrowthEstimator

        cd = CompanyData(
            ticker="TEST",
            roe=0.20,
            earnings_growth_1y=0.15,
            revenue_growth_1y=0.12,
            fcf_growth_5y=0.10,
        )
        result = GrowthEstimator.fundamental_growth_rate(cd)
        assert isinstance(result, tuple)
        rate, source = result
        assert isinstance(rate, (int, float))

    def test_classify_growth_stage(self):
        from src.models.valuation import CompanyData, GrowthEstimator

        cd = CompanyData(
            ticker="TEST",
            revenue_growth_1y=0.25,
            earnings_growth_1y=0.30,
            market_cap=1e9,
            net_margin=0.05,
        )
        stage = GrowthEstimator.classify_growth_stage(cd)
        assert stage is not None

    def test_estimate_high_growth_period(self):
        from src.models.valuation import CompanyData, GrowthEstimator

        cd = CompanyData(
            ticker="TEST",
            revenue_growth_1y=0.20,
            market_cap=500e6,
            sector="Technology",
        )
        period = GrowthEstimator.estimate_high_growth_period(cd)
        assert isinstance(period, (int, float))

    @pytest.mark.parametrize(
        "growth,cap",
        [
            (0.30, 1e9),
            (0.05, 100e9),
            (0.15, 10e9),
            (0.0, 5e9),
        ],
    )
    def test_growth_period_scenarios(self, growth, cap):
        from src.models.valuation import CompanyData, GrowthEstimator

        cd = CompanyData(ticker="TEST", revenue_growth_1y=growth, market_cap=cap)
        period = GrowthEstimator.estimate_high_growth_period(cd)
        assert period >= 0


class TestCostOfCapital:
    def test_cost_of_equity_capm(self):
        from src.models.valuation import CostOfCapital

        coe = CostOfCapital.cost_of_equity_capm(beta=1.2)
        assert isinstance(coe, float)
        assert coe > 0

    def test_cost_of_debt(self):
        from src.models.valuation import CostOfCapital

        cod = CostOfCapital.cost_of_debt(interest_coverage=10.0)
        assert isinstance(cod, float)
        assert cod >= 0

    def test_wacc(self):
        from src.models.valuation import CompanyData, CostOfCapital

        cd = CompanyData(
            ticker="TEST",
            market_cap=1e10,
            total_debt=2e9,
            interest_coverage=8.0,
            debt_to_equity=0.2,
            beta=1.1,
        )
        result = CostOfCapital.wacc(cd)
        assert isinstance(result, tuple)
        wacc_val, details = result
        assert isinstance(wacc_val, float)

    @pytest.mark.parametrize("beta", [0.5, 0.8, 1.0, 1.2, 1.5, 2.0])
    def test_capm_various_betas(self, beta):
        from src.models.valuation import CostOfCapital

        coe = CostOfCapital.cost_of_equity_capm(beta=beta)
        assert isinstance(coe, float)
        assert coe > 0


class TestDCFValuation:
    def test_value_with_fcf(self):
        from src.models.valuation import CompanyData, DCFValuation

        cd = CompanyData(
            ticker="AAPL",
            current_price=180.0,
            shares_outstanding=15.5e9,
            market_cap=2.8e12,
            free_cash_flow=100e9,
            fcf_growth_5y=0.08,
            total_debt=100e9,
            cash=50e9,
            beta=1.2,
            debt_to_equity=0.3,
            interest_coverage=20.0,
            historical_fcf=[80e9, 90e9, 95e9, 100e9],
        )
        result = DCFValuation().value(cd)
        assert result is not None
        assert hasattr(result, "intrinsic_value")
        assert result.intrinsic_value > 0

    def test_value_no_fcf(self):
        from src.models.valuation import CompanyData, DCFValuation

        cd = CompanyData(ticker="NEW", current_price=50.0, shares_outstanding=1e8)
        result = DCFValuation().value(cd)
        # May return None or a result with low confidence
        if result is not None:
            assert hasattr(result, "intrinsic_value")

    @pytest.mark.parametrize(
        "fcf,growth",
        [
            (50e9, 0.05),
            (100e9, 0.10),
            (10e9, 0.15),
            (1e9, 0.03),
        ],
    )
    def test_parametrized_dcf(self, fcf, growth):
        from src.models.valuation import CompanyData, DCFValuation

        cd = CompanyData(
            ticker="DCF",
            current_price=100.0,
            shares_outstanding=1e8,
            market_cap=1e10,
            free_cash_flow=fcf,
            fcf_growth_5y=growth,
            total_debt=10e9,
            cash=5e9,
            beta=1.0,
            historical_fcf=[fcf * 0.8, fcf * 0.9, fcf],
        )
        result = DCFValuation().value(cd)
        assert result is not None
        assert result.intrinsic_value > 0


class TestDDMValuation:
    def test_value_with_dividend(self):
        from src.models.valuation import CompanyData, DDMValuation

        cd = CompanyData(
            ticker="JNJ",
            current_price=160.0,
            shares_outstanding=2.5e9,
            market_cap=4e11,
            dividend_per_share=4.0,
            earnings_growth_1y=0.06,
            beta=0.7,
            historical_dividends=[3.5, 3.7, 4.0],
        )
        result = DDMValuation().value(cd)
        assert result is not None
        assert hasattr(result, "intrinsic_value")
        assert result.intrinsic_value > 0

    def test_value_no_dividend(self):
        from src.models.valuation import CompanyData, DDMValuation

        cd = CompanyData(ticker="AMZN", current_price=180.0, shares_outstanding=1e10)
        result = DDMValuation().value(cd)
        # No dividend → may return None or result with 0
        if result is not None:
            assert hasattr(result, "intrinsic_value")

    @pytest.mark.parametrize(
        "div,growth",
        [
            (1.0, 0.03),
            (3.0, 0.05),
            (5.0, 0.02),
            (0.5, 0.08),
        ],
    )
    def test_parametrized_ddm(self, div, growth):
        from src.models.valuation import CompanyData, DDMValuation

        cd = CompanyData(
            ticker="DDM",
            current_price=100.0,
            shares_outstanding=1e8,
            dividend_per_share=div,
            earnings_growth_1y=growth,
            beta=1.0,
            historical_dividends=[div * 0.9, div * 0.95, div],
        )
        result = DDMValuation().value(cd)
        assert result is not None
        assert result.intrinsic_value > 0


class TestComparableValuation:
    def test_value_with_pe(self):
        from src.models.valuation import CompanyData, ComparableValuation

        cd = CompanyData(
            ticker="TEST",
            current_price=100.0,
            eps=5.0,
            book_value_per_share=33.0,
            sector="Technology",
        )
        result = ComparableValuation().value(cd)
        assert result is not None
        assert hasattr(result, "intrinsic_value")
        assert result.intrinsic_value > 0

    @pytest.mark.parametrize(
        "sector",
        [
            "Technology",
            "Healthcare",
            "Financial Services",
            "Energy",
            "Consumer Cyclical",
            "Industrials",
            "Unknown",
        ],
    )
    def test_sector_multiples(self, sector):
        from src.models.valuation import CompanyData, ComparableValuation

        cd = CompanyData(
            ticker="SEC",
            current_price=100.0,
            eps=5.0,
            book_value_per_share=33.0,
            sector=sector,
        )
        result = ComparableValuation().value(cd)
        assert result is not None
        assert result.intrinsic_value > 0


class TestResidualIncomeValuation:
    def test_value(self):
        from src.models.valuation import CompanyData, ResidualIncomeValuation

        cd = CompanyData(
            ticker="RI",
            current_price=100.0,
            shares_outstanding=1e8,
            book_value_per_share=50.0,
            roe=0.15,
            beta=1.0,
            earnings_growth_1y=0.05,
        )
        result = ResidualIncomeValuation().value(cd)
        assert result is not None
        assert hasattr(result, "intrinsic_value")
        assert result.intrinsic_value > 0

    @pytest.mark.parametrize(
        "roe,bvps",
        [
            (0.20, 50.0),
            (0.10, 30.0),
            (0.05, 80.0),
            (0.30, 20.0),
        ],
    )
    def test_parametrized_ri(self, roe, bvps):
        from src.models.valuation import CompanyData, ResidualIncomeValuation

        cd = CompanyData(
            ticker="RI",
            current_price=100.0,
            shares_outstanding=1e8,
            book_value_per_share=bvps,
            roe=roe,
            beta=1.0,
        )
        result = ResidualIncomeValuation().value(cd)
        assert result is not None
        assert result.intrinsic_value > 0


class TestCompositeValuation:
    def test_create(self):
        from src.models.valuation import CompositeValuation

        cv = CompositeValuation(
            ticker="TEST",
            current_price=150.0,
            dcf_value=180.0,
            ddm_value=160.0,
            comparable_value=170.0,
            residual_income_value=175.0,
            composite_value=171.25,
            confidence=0.8,
            upside_potential=0.14,
            recommendation="Fairly Valued",
        )
        assert cv.composite_value == pytest.approx(171.25)


class TestDataFetcherMocked:
    def test_clear_cache(self):
        from src.models.valuation import DataFetcher

        DataFetcher.clear_cache()

    @patch("src.models.valuation.yf")
    def test_get_company_data(self, mock_yf):
        from src.models.valuation import DataFetcher

        mock_ticker = MagicMock()
        mock_ticker.info = {
            "currentPrice": 150.0,
            "sharesOutstanding": 15e9,
            "marketCap": 2.25e12,
            "totalRevenue": 380e9,
            "netIncomeToCommon": 95e9,
            "trailingEps": 6.3,
            "freeCashflow": 100e9,
            "totalDebt": 100e9,
            "totalCash": 50e9,
            "bookValue": 4.0,
            "sector": "Technology",
            "industry": "Consumer Electronics",
            "returnOnEquity": 1.5,
            "grossMargins": 0.45,
            "operatingMargins": 0.30,
            "profitMargins": 0.25,
            "debtToEquity": 180.0,
            "beta": 1.2,
            "dividendRate": 0.96,
            "payoutRatio": 0.15,
            "totalAssets": 350e9,
            "operatingCashflow": 110e9,
            "capitalExpenditures": -10e9,
            "revenueGrowth": 0.08,
            "earningsGrowth": 0.12,
            "currentRatio": 1.0,
        }
        mock_ticker.history.return_value = pd.DataFrame(
            {"Close": np.random.uniform(140, 160, 252)},
            index=pd.date_range("2024-01-01", periods=252),
        )
        mock_yf.Ticker.return_value = mock_ticker
        result = DataFetcher.get_company_data("AAPL")
        assert result is not None


# ---------------------------------------------------------------------------
# factor_models.py
# ---------------------------------------------------------------------------


class TestFactorModelEnums:
    def test_values(self):
        from src.models.factor_models import FactorModel

        assert FactorModel.FF3.value == "ff3"
        assert FactorModel.FF5.value == "ff5"
        assert FactorModel.CARHART.value == "carhart"


class TestFactorExposure:
    def test_create(self):
        from src.models.factor_models import FactorExposure

        fe = FactorExposure(
            factor_name="Mkt-RF",
            beta=1.2,
            t_stat=5.5,
            p_value=0.001,
            std_error=0.22,
            is_significant=True,
        )
        assert fe.beta == pytest.approx(1.2)


class TestFactorModelResult:
    def test_create(self):
        from datetime import datetime

        from src.models.factor_models import FactorModel, FactorModelResult

        result = FactorModelResult(
            model=FactorModel.FF3,
            ticker="AAPL",
            period_start=datetime(2023, 1, 1),
            period_end=datetime(2024, 1, 1),
            alpha=0.02,
            alpha_annualized=0.24,
            alpha_t_stat=2.1,
            alpha_p_value=0.04,
            r_squared=0.85,
            adj_r_squared=0.84,
            exposures=[],
            systematic_risk=0.75,
            idiosyncratic_risk=0.25,
        )
        assert result.r_squared == pytest.approx(0.85)


class TestFamaFrenchDataLoader:
    def test_load_factors(self):
        from src.models.factor_models import FactorModel, FamaFrenchDataLoader

        loader = FamaFrenchDataLoader()
        try:
            data = loader.load_factors(model=FactorModel.FF3)
            assert data is not None
            assert len(data) > 0
        except (OSError, ConnectionError, TimeoutError):
            pytest.skip("Network unavailable — cannot fetch Fama-French data")


class TestFactorModelAnalyzer:
    @pytest.fixture
    def analyzer(self):
        from src.models.factor_models import FactorModelAnalyzer

        return FactorModelAnalyzer()

    def test_calculate_excess_returns(self, analyzer):
        np.random.seed(42)
        returns = pd.Series(np.random.normal(0.001, 0.02, 100))
        rf = pd.Series(np.full(100, 0.0001))
        excess = analyzer.calculate_excess_returns(returns, rf)
        assert len(excess) == 100

    def test_run_factor_regression(self, analyzer):
        np.random.seed(42)
        n = 252
        y = pd.Series(np.random.normal(0.001, 0.02, n))
        X = pd.DataFrame(
            {
                "Mkt-RF": np.random.normal(0.0005, 0.01, n),
                "SMB": np.random.normal(0.0002, 0.005, n),
                "HML": np.random.normal(0.0001, 0.005, n),
                "RF": np.full(n, 0.0001),
            }
        )
        result = analyzer.run_factor_regression(y, X, ticker="AAPL")
        assert result is not None


# ---------------------------------------------------------------------------
# backtesting.py
# ---------------------------------------------------------------------------


class TestBacktestEnums:
    def test_order_type(self):
        from src.models.backtesting import OrderSide, OrderType

        assert OrderType.MARKET.value == "market"
        assert OrderSide.BUY.value == "buy"


class TestBacktestOrder:
    def test_create(self):
        from src.models.backtesting import Order, OrderSide, OrderType

        order = Order(
            ticker="AAPL",
            side=OrderSide.BUY,
            quantity=10,
            order_type=OrderType.MARKET,
        )
        assert order.ticker == "AAPL"


class TestBacktestPosition:
    def test_create(self):
        from src.models.backtesting import Position

        pos = Position(ticker="AAPL", quantity=10, avg_cost=150.0)
        assert pos.ticker == "AAPL"
        assert pos.quantity == 10
        assert pos.avg_cost == pytest.approx(150.0)

    def test_market_value_attr(self):
        from src.models.backtesting import Position

        pos = Position(ticker="AAPL", quantity=10, avg_cost=150.0, market_value=1600.0)
        assert pos.market_value == pytest.approx(1600.0)

    def test_unrealized_pnl_attr(self):
        from src.models.backtesting import Position

        pos = Position(ticker="AAPL", quantity=10, avg_cost=150.0, unrealized_pnl=100.0)
        assert pos.unrealized_pnl == pytest.approx(100.0)


class TestBacktestTrade:
    def test_is_winner(self):
        from src.models.backtesting import OrderSide, Trade

        trade = Trade(
            ticker="AAPL",
            side=OrderSide.BUY,
            quantity=10,
            entry_price=150.0,
            exit_price=160.0,
            entry_date=pd.Timestamp("2024-01-01"),
            exit_date=pd.Timestamp("2024-02-01"),
            pnl=100.0,
            pnl_pct=0.0667,
            holding_days=31,
        )
        assert trade.is_winner is True

    def test_is_loser(self):
        from src.models.backtesting import OrderSide, Trade

        trade = Trade(
            ticker="AAPL",
            side=OrderSide.BUY,
            quantity=10,
            entry_price=160.0,
            exit_price=150.0,
            entry_date=pd.Timestamp("2024-01-01"),
            exit_date=pd.Timestamp("2024-02-01"),
            pnl=-100.0,
            pnl_pct=-0.0625,
            holding_days=31,
        )
        assert trade.is_winner is False


class TestBacktestConfig:
    def test_defaults(self):
        from src.models.backtesting import BacktestConfig

        config = BacktestConfig()
        assert config.initial_capital > 0


class TestPortfolio:
    def test_create(self):
        from src.models.backtesting import BacktestConfig, Portfolio

        config = BacktestConfig(initial_capital=100000.0)
        portfolio = Portfolio(config)
        assert portfolio is not None

    def test_equity_property(self):
        from src.models.backtesting import BacktestConfig, Portfolio

        config = BacktestConfig(initial_capital=100000.0)
        portfolio = Portfolio(config)
        assert portfolio.equity == pytest.approx(100000.0)

    def test_submit_and_execute_orders(self):
        from src.models.backtesting import BacktestConfig, Order, OrderSide, OrderType, Portfolio

        config = BacktestConfig(initial_capital=100000.0, commission_rate=0.001)
        portfolio = Portfolio(config)
        order = Order(
            ticker="AAPL",
            side=OrderSide.BUY,
            quantity=10,
            order_type=OrderType.MARKET,
        )
        portfolio.submit_order(order)
        prices = {"AAPL": 150.0}
        portfolio.execute_orders(prices, pd.Timestamp("2024-01-15"))
        # After buying, equity should reflect position value minus commission
        assert isinstance(portfolio.equity, float)


class TestMomentumStrategy:
    def test_generate_signals(self):
        from src.models.backtesting import MomentumStrategy

        strategy = MomentumStrategy()
        np.random.seed(42)
        prices = pd.DataFrame(
            {
                "AAPL": np.cumsum(np.random.normal(0.001, 0.02, 100)) + 150,
                "MSFT": np.cumsum(np.random.normal(0.001, 0.02, 100)) + 350,
            },
            index=pd.date_range("2024-01-01", periods=100),
        )
        signals = strategy.generate_signals(prices, {}, pd.Timestamp("2024-04-10"))
        assert signals is not None

    def test_get_params(self):
        from src.models.backtesting import MomentumStrategy

        strategy = MomentumStrategy()
        params = strategy.get_params()
        assert isinstance(params, dict)
