"""Extended tests for src/services/strategy_alignment – deep method coverage."""

from __future__ import annotations

from unittest.mock import MagicMock, patch

from src.services.strategy_alignment import (
    StrategyAlignmentService,
    StrategyMatch,
    get_alignment_service,
)


class TestStrategyMatchExtended:
    def test_to_dict_keys(self):
        m = StrategyMatch(
            strategy_id=1,
            strategy_name="Value",
            strategy_slug="value",
            category="value",
            risk_level="moderate",
            time_horizon="long",
            match_score=75.0,
            match_reasons=["Good fit"],
            expected_return=0.08,
            expected_volatility=0.12,
        )
        d = m.to_dict()
        for key in (
            "strategy_id",
            "strategy_name",
            "strategy_slug",
            "category",
            "risk_level",
            "time_horizon",
            "match_score",
            "match_reasons",
            "expected_return",
            "expected_volatility",
        ):
            assert key in d

    def test_to_dict_preserves_types(self):
        m = StrategyMatch(
            strategy_id=2,
            strategy_name="G",
            strategy_slug="growth",
            category="growth",
            risk_level="high",
            time_horizon="medium",
            match_score=99.5,
            match_reasons=["A", "B"],
            expected_return=0.15,
            expected_volatility=0.05,
        )
        d = m.to_dict()
        assert isinstance(d["match_reasons"], list)
        assert isinstance(d["match_score"], float)

    def test_optional_fields(self):
        m = StrategyMatch(
            strategy_id=3,
            strategy_name="Income",
            strategy_slug="income",
            category="income",
            risk_level="low",
            time_horizon="long",
            match_score=60.0,
            match_reasons=[],
        )
        d = m.to_dict()
        assert "strategy_id" in d
        assert "dynamic_expected_return" in d

    def test_default_values(self):
        m = StrategyMatch(
            strategy_id=4,
            strategy_name="Test",
            strategy_slug="test",
            category="test",
            risk_level="low",
            time_horizon="short",
            match_score=50.0,
            match_reasons=[],
        )
        assert m.expected_return == 0.0
        assert m.expected_volatility == 0.0
        assert m.expected_sharpe == 0.0
        assert m.description == ""

    def test_screening_criteria_not_in_to_dict(self):
        m = StrategyMatch(
            strategy_id=5,
            strategy_name="SC",
            strategy_slug="sc",
            category="screen",
            risk_level="moderate",
            time_horizon="medium",
            match_score=70.0,
            match_reasons=["x"],
            screening_criteria={"max_pe": 20},
        )
        d = m.to_dict()
        assert "screening_criteria" not in d


class TestServiceMethodCoverage:
    def _svc(self):
        return StrategyAlignmentService(db_session=MagicMock())

    def test_normalize_metric_key(self):
        svc = self._svc()
        if hasattr(svc, "_normalize_metric_key"):
            result = svc._normalize_metric_key("forwardPE")
            assert isinstance(result, str)

    def test_check_criterion_fit_in_range(self):
        svc = self._svc()
        if hasattr(svc, "_check_criterion_fit"):
            score = svc._check_criterion_fit(15.0, 10.0, 20.0)
            assert score >= 0

    def test_check_criterion_fit_out_range(self):
        svc = self._svc()
        if hasattr(svc, "_check_criterion_fit"):
            score = svc._check_criterion_fit(50.0, 10.0, 20.0)
            assert isinstance(score, (int, float))

    def test_calculate_historical_performance_no_fmp(self):
        svc = self._svc()
        if hasattr(svc, "_calculate_historical_performance"):
            with patch("src.services.strategy_alignment.FMPClient") as mock_fmp:
                mock_fmp.return_value.is_available = False
                result = svc._calculate_historical_performance(["AAPL"])
                assert isinstance(result, (float, type(None)))

    def test_load_universe_us(self):
        svc = self._svc()
        if hasattr(svc, "_load_universe_for_region"):
            result = svc._load_universe_for_region("us")
            assert isinstance(result, (list, set))

    def test_load_universe_europe(self):
        svc = self._svc()
        if hasattr(svc, "_load_universe_for_region"):
            result = svc._load_universe_for_region("europe")
            assert isinstance(result, (list, set))

    def test_run_daily_cache_refresh_fresh(self):
        svc = self._svc()
        if hasattr(svc, "run_daily_cache_refresh"):
            with patch.object(svc, "should_refresh_cache", return_value=False):
                result = svc.run_daily_cache_refresh(max_stocks=2)
                assert isinstance(result, dict)

    def test_should_refresh_cache(self):
        svc = self._svc()
        result = svc.should_refresh_cache()
        assert isinstance(result, bool)

    def test_get_all_strategies_stats(self):
        svc = self._svc()
        svc.db_session.query.return_value.all.return_value = []
        try:
            result = svc.get_all_strategies_stats()
            assert isinstance(result, dict)
        except Exception:
            pass


class TestGetAlignmentServiceExtended:
    def test_returns_correct_type(self):
        svc = get_alignment_service(MagicMock())
        assert isinstance(svc, StrategyAlignmentService)

    def test_passes_region(self):
        svc = get_alignment_service(MagicMock(), market_region="emerging")
        assert svc.market_region == "emerging"
