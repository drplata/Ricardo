"""Tests for strategy_alignment service – pure-logic paths (no DB, no API)."""

from src.services.strategy_alignment import (
    StrategyAlignmentService,
    StrategyMatch,
    get_alignment_service,
)

# ---------------------------------------------------------------------------
# StrategyMatch dataclass
# ---------------------------------------------------------------------------


class TestStrategyMatch:
    def test_to_dict(self):
        m = StrategyMatch(
            strategy_id=1,
            strategy_name="Growth",
            strategy_slug="growth",
            category="growth",
            risk_level="moderate",
            time_horizon="long_term",
            match_score=85.0,
            match_reasons=["good"],
            expected_return=0.12,
        )
        d = m.to_dict()
        assert d["strategy_id"] == 1
        assert d["match_score"] == 85.0
        assert "screening_criteria" not in d  # not in to_dict

    def test_defaults(self):
        m = StrategyMatch(
            strategy_id=0,
            strategy_name="",
            strategy_slug="",
            category="",
            risk_level="",
            time_horizon="",
            match_score=0,
        )
        assert m.expected_return == 0.0
        assert m.dynamic_expected_return is None
        assert m.match_reasons == []


# ---------------------------------------------------------------------------
# _score_strategy_match
# ---------------------------------------------------------------------------


class TestScoreStrategyMatch:
    def setup_method(self):
        self.svc = StrategyAlignmentService()

    def test_perfect_match(self):
        strategy = {
            "risk_level": "moderate",
            "time_horizon": "long_term",
            "category": "growth",
            "minimum_capital": 1000,
            "expected_sharpe_ratio": 0.8,
        }
        score, reasons = self.svc._score_strategy_match(
            strategy,
            50000.0,
            ["moderate"],
            ["long_term"],
            ["growth"],
        )
        assert score == 85  # 25+20+20+5+10+5 (no regime/experience bonus)
        assert len(reasons) == 6

    def test_no_match(self):
        strategy = {
            "risk_level": "very_high",
            "time_horizon": "short_term",
            "category": "momentum",
            "minimum_capital": 100_000,
            "expected_sharpe_ratio": 0.1,
        }
        score, reasons = self.svc._score_strategy_match(
            strategy,
            500.0,
            ["low"],
            ["long_term"],
            ["income"],
        )
        assert score == 5  # Only drawdown tolerance (0 ≤ threshold)
        assert len(reasons) == 1

    def test_partial_match_risk_only(self):
        strategy = {
            "risk_level": "low",
            "time_horizon": "short_term",
            "category": "momentum",
            "minimum_capital": 100_000,
        }
        score, reasons = self.svc._score_strategy_match(
            strategy,
            500.0,
            ["low"],
            ["long_term"],
            ["income"],
        )
        assert score == 30

    def test_sharpe_medium(self):
        strategy = {"expected_sharpe_ratio": 0.4}
        score, _ = self.svc._score_strategy_match(
            strategy,
            1000,
            [],
            [],
            [],
        )
        assert score == 9  # sharpe 0.3-0.5 gives 4 + drawdown tolerance 5

    def test_enum_value_attr(self):
        """risk_level with .value attribute (ORM object)."""

        class FakeEnum:
            value = "moderate"

        strategy = {"risk_level": FakeEnum()}
        score, reasons = self.svc._score_strategy_match(
            strategy,
            1000,
            ["moderate"],
            [],
            [],
        )
        assert score == 30


# ---------------------------------------------------------------------------
# _check_criterion / _get_metric_value
# ---------------------------------------------------------------------------


class TestCriteria:
    def setup_method(self):
        self.svc = StrategyAlignmentService()

    def test_check_criterion_pass(self):
        assert self.svc._check_criterion(15.0, {"min": 10, "max": 20}) is True

    def test_check_criterion_below_min(self):
        assert self.svc._check_criterion(5.0, {"min": 10}) is False

    def test_check_criterion_above_max(self):
        assert self.svc._check_criterion(25.0, {"max": 20}) is False

    def test_check_criterion_none(self):
        assert self.svc._check_criterion(None, {"min": 1}) is False

    def test_get_metric_value_direct(self):
        info = {"pe_ratio": 18.5}
        assert self.svc._get_metric_value(info, "pe_ratio") == 18.5

    def test_get_metric_value_fallback(self):
        info = {"trailingPE": 20.0}
        assert self.svc._get_metric_value(info, "pe_ratio") == 20.0

    def test_get_metric_value_missing(self):
        assert self.svc._get_metric_value({}, "pe_ratio") is None

    def test_get_metric_value_non_numeric(self):
        info = {"pe_ratio": "N/A"}
        assert self.svc._get_metric_value(info, "pe_ratio") is None


# ---------------------------------------------------------------------------
# get_recommended_strategies (uses seed data, no DB)
# ---------------------------------------------------------------------------


class TestGetRecommendedStrategies:
    def setup_method(self):
        self.svc = StrategyAlignmentService(db_session=None)

    def test_returns_list(self):
        recs = self.svc.get_recommended_strategies(
            principal_amount=50_000,
            time_horizon="long",
            risk_level="moderate",
        )
        assert isinstance(recs, list)
        for r in recs:
            assert isinstance(r, StrategyMatch)
            assert r.match_score >= 40

    def test_sorted_descending(self):
        recs = self.svc.get_recommended_strategies(10_000, "medium", "moderate")
        scores = [r.match_score for r in recs]
        assert scores == sorted(scores, reverse=True)

    def test_max_ten(self):
        recs = self.svc.get_recommended_strategies(1_000_000, "long", "aggressive")
        assert len(recs) <= 10


# ---------------------------------------------------------------------------
# _evaluate_stock_alignment_with_data (pure logic)
# ---------------------------------------------------------------------------


class TestEvaluateStockAlignmentWithData:
    def setup_method(self):
        self.svc = StrategyAlignmentService()

    def test_all_criteria_match(self):
        result = self.svc._evaluate_stock_alignment_with_data(
            ticker="AAPL",
            company_name="Apple",
            sector="Tech",
            strategy_id=1,
            strategy_name="Value",
            screening_criteria={"pe_ratio": {"min": 5, "max": 30}},
            stock_info={"pe_ratio": 20},
        )
        assert result["alignment_score"] == 100
        assert result["alignment_strength"] == "strong"

    def test_no_criteria_match(self):
        result = self.svc._evaluate_stock_alignment_with_data(
            ticker="XYZ",
            company_name="X",
            sector="S",
            strategy_id=1,
            strategy_name="V",
            screening_criteria={"pe_ratio": {"max": 10}},
            stock_info={"pe_ratio": 50},
        )
        assert result["alignment_score"] == 0
        assert result["alignment_strength"] == "none"

    def test_no_screening_criteria(self):
        result = self.svc._evaluate_stock_alignment_with_data(
            ticker="XYZ",
            company_name="X",
            sector="S",
            strategy_id=1,
            strategy_name="V",
            screening_criteria={},
            stock_info={"pe_ratio": 20},
        )
        assert result["alignment_score"] == 50  # neutral

    def test_unavailable_metric(self):
        result = self.svc._evaluate_stock_alignment_with_data(
            ticker="XYZ",
            company_name="X",
            sector="S",
            strategy_id=1,
            strategy_name="V",
            screening_criteria={"pe_ratio": {"min": 5}, "roe": {"min": 0.1}},
            stock_info={"pe_ratio": 10},  # roe missing
        )
        # 1/2 criteria evaluable → raw=100, coverage=0.5/0.6=0.833 → 83.3
        assert 83 <= result["alignment_score"] <= 84

    def test_moderate_strength(self):
        result = self.svc._evaluate_stock_alignment_with_data(
            ticker="T",
            company_name="C",
            sector="S",
            strategy_id=1,
            strategy_name="V",
            screening_criteria={
                "pe_ratio": {"max": 20},
                "roe": {"min": 0.1},
                "debt_to_equity": {"max": 1},
            },
            stock_info={"pe_ratio": 15, "roe": 0.2, "debt_to_equity": 1.5},
        )
        # 3 available, 2 match → 66.7
        assert 60 <= result["alignment_score"] <= 70
        assert result["alignment_strength"] == "moderate"


# ---------------------------------------------------------------------------
# Fallback stocks / universe helpers
# ---------------------------------------------------------------------------


class TestFallbackStocks:
    def setup_method(self):
        self.svc = StrategyAlignmentService()

    def test_get_fallback_stocks_count(self):
        stocks = self.svc._get_fallback_stocks(5)
        assert len(stocks) == 5
        assert stocks[0]["alignment_score"] > stocks[-1]["alignment_score"]

    def test_fallback_universe_us(self):
        stocks = self.svc._get_fallback_universe("us")
        assert len(stocks) > 0
        assert all(s["market"] == "us" for s in stocks)

    def test_fallback_universe_europe(self):
        stocks = self.svc._get_fallback_universe("europe")
        assert len(stocks) > 0

    def test_fallback_universe_global(self):
        stocks = self.svc._get_fallback_universe("global")
        assert len(stocks) > 10  # all markets combined

    def test_fallback_universe_default(self):
        stocks = self.svc._get_fallback_universe("unknown_market")
        assert len(stocks) > 0  # defaults to US


# ---------------------------------------------------------------------------
# get_alignment_service singleton
# ---------------------------------------------------------------------------


class TestGetAlignmentService:
    def test_returns_instance(self):
        svc = get_alignment_service()
        assert isinstance(svc, StrategyAlignmentService)

    def test_with_market_region(self):
        svc = get_alignment_service(market_region="europe")
        assert svc.market_region == "europe"
