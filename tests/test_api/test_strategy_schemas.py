"""Tests for src/api/routes/strategies – schemas."""

from __future__ import annotations

from src.api.routes.strategies import (
    BacktestRequest,
    StrategyCreate,
    StrategyRecommendRequest,
    StrategySubscribe,
)


class TestRecommendationRequest:
    def test_valid(self):
        r = StrategyRecommendRequest(
            principal=10000.0,
            time_horizon="medium",
            risk_level="moderate",
            investment_goal="growth",
        )
        assert r.principal == 10000.0
        assert r.risk_level == "moderate"


class TestCreateRequest:
    def test_valid(self):
        r = StrategyCreate(
            name="My Strategy",
            category="growth",
            description="Custom growth strategy",
            parameters={"sector": "tech"},
        )
        assert r.name == "My Strategy"


class TestBacktestRequest:
    def test_valid(self):
        r = BacktestRequest(
            strategy_id="s1",
            start_date="2020-01-01",
            end_date="2025-01-01",
            initial_capital=10000.0,
        )
        assert r.strategy_id == "s1"


class TestSubscribeRequest:
    def test_valid(self):
        r = StrategySubscribe(strategy_id="s1", capital_allocation=5000.0)
        assert r.strategy_id == "s1"
        assert r.capital_allocation == 5000.0
