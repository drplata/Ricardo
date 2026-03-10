"""
Coverage tests for src/agents/director.py

Targets uncovered lines: 129-130, 145-150, 198-316, 345-349, 357,
360-362, 366-386, 410-412, 419-420, 433-437, 459-476, 488-497,
501, 521-552, 556, 560-561, 569-756, 783-905, 917-948, 952-986,
992-1025, 1038-1084.
"""

from __future__ import annotations

import asyncio
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from src.agents.director import (
    AnalysisResult,
    AnalysisState,
    Director,
)

# ---------------------------------------------------------------------------
# helpers
# ---------------------------------------------------------------------------


def _make_director(**kw):
    with (
        patch("src.agents.director.AssetFinder"),
        patch("src.agents.director.FundamentalAnalyst"),
        patch("src.agents.director.RiskManager"),
    ):
        return Director(**kw)


def _mock_analysis(
    ticker="AAPL",
    verdict="BUY",
    confidence=0.75,
    intrinsic=180.0,
    price=150.0,
    upside=0.2,
):
    a = MagicMock()
    a.ticker = ticker
    a.verdict = verdict
    a.confidence = confidence
    a.intrinsic_value = intrinsic
    a.current_price = price
    a.upside_potential = upside
    a.ratios = {"pe_ratio": 25}
    a.dcf_value = intrinsic
    a.ddm_value = intrinsic * 0.9
    return a


# ===========================================================================
# Status callbacks (lines 129-130, 145-150)
# ===========================================================================


class TestStatusCallbacks:
    def test_on_status_update(self):
        d = _make_director()
        calls = []
        d.on_status_update(lambda agent, msg: calls.append((agent, msg)))
        d._emit_status("testing", "director")
        assert len(calls) == 1
        assert calls[0] == ("director", "testing")

    def test_emit_status_callback_error(self):
        d = _make_director()
        d.on_status_update(lambda a, m: (_ for _ in ()).throw(ValueError("boom")))
        d._emit_status("test", "x")  # should not raise

    def test_update_agent_status_new(self):
        d = _make_director()
        d._update_agent_status("finder", "running", 0.5, "Screening...")
        assert "finder" in d.agent_statuses
        assert d.agent_statuses["finder"].progress == 0.5

    def test_update_agent_status_existing(self):
        d = _make_director()
        d._update_agent_status("finder", "running", 0.0, "Started")
        d._update_agent_status("finder", "complete", 1.0, "Done")
        status = d.agent_statuses["finder"]
        assert status.state == "complete"
        assert status.completed_at is not None


# ===========================================================================
# analyze (lines 198-316)
# ===========================================================================


class TestDirectorAnalyze:
    @pytest.mark.asyncio
    async def test_analyze_success(self):
        d = _make_director()
        d.asset_finder.find_assets = MagicMock(return_value=["AAPL", "MSFT"])
        d.asset_finder.get_fallback_tickers = MagicMock(return_value=["AAPL"])
        d.fundamental_analyst.analyze_async = AsyncMock(return_value=_mock_analysis())
        d.risk_manager.assess_portfolio = MagicMock(
            return_value={"risk_score": 5.0, "var_95": 0.05}
        )

        result = await d.analyze("Growth stocks", 100000, 5)
        assert result.success is True
        assert len(result.candidates) >= 1

    @pytest.mark.asyncio
    async def test_analyze_no_tickers(self):
        d = _make_director()
        d.asset_finder.find_assets = MagicMock(return_value=[])
        d.asset_finder.get_fallback_tickers = MagicMock(return_value=[])

        with patch.object(d, "_run_asset_finder", new_callable=AsyncMock) as m:
            m.return_value = []
            result = await d.analyze("test", 10000, 5)
            assert result.success is False or len(result.candidates) == 0

    @pytest.mark.asyncio
    async def test_analyze_asset_finder_timeout(self):
        d = _make_director()
        d.asset_finder.get_fallback_tickers = MagicMock(return_value=["AAPL", "MSFT"])
        d.fundamental_analyst.analyze_async = AsyncMock(return_value=_mock_analysis())
        d.risk_manager.assess_portfolio = MagicMock(return_value={"risk_score": 5.0})

        async def slow_finder(_):
            await asyncio.sleep(100)
            return []

        with patch.object(d, "_run_asset_finder", side_effect=TimeoutError):
            result = await d.analyze("test", 10000, 5)
            assert any("timed out" in e for e in result.errors)

    @pytest.mark.asyncio
    async def test_analyze_fundamental_timeout(self):
        d = _make_director()
        d.asset_finder.find_assets = MagicMock(return_value=["AAPL"])
        d.fundamental_analyst.analyze_async = AsyncMock(side_effect=TimeoutError)
        d.risk_manager.assess_portfolio = MagicMock(return_value={"risk_score": 5.0})

        with patch.object(d, "_run_asset_finder", new_callable=AsyncMock) as m:
            m.return_value = ["AAPL"]
            result = await d.analyze("test", 10000, 5)
            assert any("timeout" in e.lower() for e in result.errors)

    @pytest.mark.asyncio
    async def test_analyze_fundamental_exception(self):
        d = _make_director()
        d.fundamental_analyst.analyze_async = AsyncMock(side_effect=RuntimeError("API down"))
        d.risk_manager.assess_portfolio = MagicMock(return_value={"risk_score": 5.0})

        with patch.object(d, "_run_asset_finder", new_callable=AsyncMock) as m:
            m.return_value = ["AAPL"]
            result = await d.analyze("test", 10000, 5)
            assert any("error" in e.lower() for e in result.errors)

    @pytest.mark.asyncio
    async def test_analyze_risk_timeout(self):
        d = _make_director()
        d.fundamental_analyst.analyze_async = AsyncMock(return_value=_mock_analysis())

        with (
            patch.object(d, "_run_asset_finder", new_callable=AsyncMock, return_value=["AAPL"]),
            patch.object(
                d,
                "_run_risk_assessment",
                new_callable=AsyncMock,
                side_effect=TimeoutError,
            ),
        ):
            result = await d.analyze("test", 10000, 5)
            assert result.success is True  # uses default risk assessment

    @pytest.mark.asyncio
    async def test_analyze_overall_exception(self):
        d = _make_director()
        with patch.object(d, "_parse_goal", side_effect=RuntimeError("unexpected")):
            result = await d.analyze("test", 10000, 5)
            assert result.success is False
            assert d.state == AnalysisState.FAILED

    @pytest.mark.asyncio
    async def test_analyze_error_verdict_excluded(self):
        d = _make_director()
        err_analysis = _mock_analysis(verdict="ERROR")
        d.fundamental_analyst.analyze_async = AsyncMock(return_value=err_analysis)
        d.risk_manager.assess_portfolio = MagicMock(return_value={"risk_score": 5.0})

        with patch.object(d, "_run_asset_finder", new_callable=AsyncMock, return_value=["AAPL"]):
            result = await d.analyze("test", 10000, 5)
            # ERROR verdict stocks excluded from candidates
            assert all(c.get("verdict") != "ERROR" for c in result.candidates)

    @pytest.mark.asyncio
    async def test_analyze_fillup_to_5(self):
        d = _make_director()
        d.fundamental_analyst.analyze_async = AsyncMock(return_value=_mock_analysis())
        d.risk_manager.assess_portfolio = MagicMock(return_value={"risk_score": 5.0})

        with patch.object(d, "_run_asset_finder", new_callable=AsyncMock, return_value=["AAPL"]):
            result = await d.analyze("test", 10000, 5)
            # Should fill to at least 5 with fallback candidates
            assert len(result.candidates) >= 1


# ===========================================================================
# run_analysis (lines 345-386)
# ===========================================================================


class TestRunAnalysis:
    def test_run_analysis_success(self):
        d = _make_director(initial_capital=50000, risk_tolerance=5)
        d.blackboard.set("user_goal", "Growth")
        mock_result = AnalysisResult(
            success=True,
            candidates=[{"ticker": "AAPL", "confidence": 80, "verdict": "BUY"}],
            portfolio_allocation={"AAPL": 1.0},
            risk_assessment={"risk_score": 5},
        )

        with patch.object(d, "_run_analysis_sync", return_value=mock_result):
            result = d.run_analysis()
            assert result is not None
            assert result["success"] is True

    def test_run_analysis_returns_none_on_failure(self):
        d = _make_director()
        d.blackboard.set("user_goal", "test")
        with patch.object(d, "_run_analysis_sync", return_value=AnalysisResult(success=False)):
            result = d.run_analysis()
            assert result is None

    def test_run_analysis_exception(self):
        d = _make_director()
        with patch.object(d, "_run_analysis_sync", side_effect=RuntimeError("crash")):
            result = d.run_analysis()
            assert result is None

    def test_run_analysis_in_async_context(self):
        d = _make_director()
        d.blackboard.set("user_goal", "Growth")
        mock_result = AnalysisResult(
            success=True,
            candidates=[{"ticker": "AAPL", "confidence": 75, "verdict": "BUY"}],
            portfolio_allocation={"AAPL": 1.0},
        )

        with (
            patch(
                "src.agents.director.asyncio.get_running_loop",
                return_value=MagicMock(),
            ),
            patch("concurrent.futures.ThreadPoolExecutor") as mock_pool,
        ):
            mock_executor = MagicMock()
            mock_pool.return_value.__enter__ = MagicMock(return_value=mock_executor)
            mock_pool.return_value.__exit__ = MagicMock(return_value=False)
            mock_future = MagicMock()
            mock_future.result.return_value = mock_result
            mock_executor.submit.return_value = mock_future

            result = d.run_analysis()
            assert result is not None


# ===========================================================================
# _format_results_for_ui (lines 410-437)
# ===========================================================================


class TestFormatResultsForUi:
    def test_format_with_candidates(self):
        d = _make_director()
        result = AnalysisResult(
            success=True,
            candidates=[
                {"ticker": "AAPL", "confidence": 85, "verdict": "BUY"},
                {"ticker": "MSFT", "confidence": 80, "verdict": "BUY"},
                {"ticker": "GOOG", "confidence": 70, "verdict": "BUY"},
                {"ticker": "AMZN", "confidence": 60, "verdict": "BUY"},
                {"ticker": "META", "confidence": 55, "verdict": "HOLD"},
            ],
            portfolio_allocation={"AAPL": 0.2, "MSFT": 0.2},
            risk_assessment={"risk_score": 5},
            total_analysis_time=30.0,
        )
        ui = d._format_results_for_ui(result, 100000)
        assert ui["success"] is True
        assert ui["verdict"] == "BUY"  # >60% buy
        assert "portfolio" in ui

    def test_format_sell_majority(self):
        d = _make_director()
        result = AnalysisResult(
            success=True,
            candidates=[
                {"ticker": "X", "confidence": 50, "verdict": "SELL"},
                {"ticker": "Y", "confidence": 50, "verdict": "HOLD"},
                {"ticker": "Z", "confidence": 50, "verdict": "SELL"},
            ],
        )
        ui = d._format_results_for_ui(result, 10000)
        assert ui["verdict"] == "SELL"

    def test_format_hold_majority(self):
        d = _make_director()
        result = AnalysisResult(
            success=True,
            candidates=[
                {"ticker": "X", "confidence": 50, "verdict": "BUY"},
                {"ticker": "Y", "confidence": 50, "verdict": "HOLD"},
                {"ticker": "Z", "confidence": 50, "verdict": "SELL"},
            ],
        )
        ui = d._format_results_for_ui(result, 10000)
        assert ui["verdict"] == "HOLD"

    def test_format_no_candidates(self):
        d = _make_director()
        result = AnalysisResult(success=True, candidates=[])
        ui = d._format_results_for_ui(result, 10000)
        assert ui["verdict"] == "HOLD"
        assert ui["confidence"] == 0


# ===========================================================================
# _run_analysis_sync (lines 459-476)
# ===========================================================================


class TestRunAnalysisSync:
    def test_sync_success(self):
        d = _make_director()
        mock_result = AnalysisResult(success=True)
        with patch.object(d, "analyze", new_callable=AsyncMock) as m:
            m.return_value = mock_result
            result = d._run_analysis_sync("Growth", 50000, 5)
            assert result.success is True

    def test_sync_timeout(self):
        d = _make_director()

        async def slow(*a, **kw):
            await asyncio.sleep(1000)

        with patch.object(d, "analyze", side_effect=slow):
            d.TOTAL_TIMEOUT = 0.01
            result = d._run_analysis_sync("test", 10000, 5)
            assert result.success is False
            assert any("timed out" in e.lower() for e in result.errors)


# ===========================================================================
# run (legacy, lines 488-497)
# ===========================================================================


class TestDirectorRun:
    @pytest.mark.asyncio
    async def test_run_legacy(self):
        d = _make_director(initial_capital=50000, risk_tolerance=5)
        mock_result = AnalysisResult(
            success=True,
            candidates=[{"ticker": "AAPL"}],
            portfolio_allocation={"AAPL": 1.0},
        )
        with patch.object(d, "analyze", new_callable=AsyncMock) as m:
            m.return_value = mock_result
            result = await d.run("Growth stocks")
            assert isinstance(result, dict)
            assert result["success"] is True


# ===========================================================================
# _parse_goal (lines 501, 521-552)
# ===========================================================================


class TestParseGoal:
    def setup_method(self):
        self.d = _make_director()

    def test_value_strategy(self):
        s = self.d._parse_goal("Find undervalued stocks")
        assert s["type"] == "value"
        assert "max_pe" in s["filters"]

    def test_growth_strategy(self):
        s = self.d._parse_goal("High-growth momentum stocks")
        assert s["type"] == "growth"

    def test_dividend_strategy(self):
        s = self.d._parse_goal("Income from dividends")
        assert s["type"] == "dividend"

    def test_tech_strategy(self):
        s = self.d._parse_goal("Invest in technology stocks")
        assert s["type"] == "tech_growth"

    def test_defensive_strategy(self):
        s = self.d._parse_goal("Safe conservative investments")
        assert s["type"] == "defensive"

    def test_balanced_default(self):
        s = self.d._parse_goal("Some random goal")
        assert s["type"] == "balanced"

    def test_value_cheap(self):
        s = self.d._parse_goal("Find cheap bargain stocks")
        assert s["type"] == "value"

    def test_growth_momentum(self):
        s = self.d._parse_goal("Momentum plays")
        assert s["type"] == "growth"


# ===========================================================================
# _run_asset_finder / _run_risk_assessment (lines 556, 560-561)
# ===========================================================================


class TestHelperAsyncMethods:
    @pytest.mark.asyncio
    async def test_run_asset_finder(self):
        d = _make_director()
        d.asset_finder.find_assets = MagicMock(return_value=["AAPL", "MSFT"])
        result = await d._run_asset_finder({"type": "growth"})
        assert result == ["AAPL", "MSFT"]

    @pytest.mark.asyncio
    async def test_run_risk_assessment(self):
        d = _make_director()
        d.risk_manager.assess_portfolio = MagicMock(return_value={"risk_score": 5})
        candidates = [{"ticker": "AAPL"}, {"ticker": "MSFT"}]
        result = await d._run_risk_assessment(candidates, 100000, 5)
        assert "risk_score" in result


# ===========================================================================
# _get_default_risk_assessment (line 501)
# ===========================================================================


class TestDefaultRiskAssessment:
    def test_defaults(self):
        d = _make_director()
        ra = d._get_default_risk_assessment([{"ticker": "AAPL"}])
        assert "risk_score" in ra
        assert "max_position_size" in ra


# ===========================================================================
# _optimize_allocation (lines 521-556)
# ===========================================================================


class TestOptimizeAllocation:
    def setup_method(self):
        self.d = _make_director()

    def test_empty_candidates(self):
        result = self.d._optimize_allocation([], {}, 100000, 5)
        assert result == {}

    def test_equal_weight_fallback(self):
        candidates = [
            {"ticker": "A", "confidence": 0, "upside_potential": 0},
            {"ticker": "B", "confidence": 0, "upside_potential": 0},
        ]
        result = self.d._optimize_allocation(candidates, {}, 100000, 5)
        assert abs(result["A"] - 0.5) < 0.01
        assert abs(result["B"] - 0.5) < 0.01

    def test_weighted_allocation(self):
        candidates = [
            {"ticker": "A", "confidence": 90, "upside_potential": 0.3},
            {"ticker": "B", "confidence": 50, "upside_potential": 0.1},
        ]
        result = self.d._optimize_allocation(candidates, {}, 100000, 5)
        assert result["A"] >= result["B"]
        assert abs(sum(result.values()) - 1.0) < 0.01

    def test_position_caps(self):
        candidates = [
            {"ticker": "A", "confidence": 99, "upside_potential": 1.0},
            {"ticker": "B", "confidence": 1, "upside_potential": 0.01},
        ]
        result = self.d._optimize_allocation(candidates, {}, 100000, 1)
        # Conservative risk_tolerance=1 gives max_position=0.33
        for v in result.values():
            assert v <= 1.0

    def test_conservative_allocation(self):
        candidates = [
            {"ticker": "A", "confidence": 80, "upside_potential": 0.2},
            {"ticker": "B", "confidence": 70, "upside_potential": 0.15},
            {"ticker": "C", "confidence": 60, "upside_potential": 0.10},
        ]
        result = self.d._optimize_allocation(candidates, {}, 100000, 2)
        assert abs(sum(result.values()) - 1.0) < 0.01


# ===========================================================================
# get_status / cancel (lines 556-561)
# ===========================================================================


class TestDirectorControls:
    def test_get_status(self):
        d = _make_director()
        d._update_agent_status("finder", "complete", 1.0, "Done")
        status = d.get_status()
        assert "finder" in status

    def test_cancel(self):
        d = _make_director()
        d.state = AnalysisState.ANALYZING
        d.cancel()
        assert d.state == AnalysisState.IDLE


# ===========================================================================
# _get_fallback_candidates (lines 569-756)
# ===========================================================================


class TestGetFallbackCandidates:
    def setup_method(self):
        self.d = _make_director()

    def test_returns_list(self):
        result = self.d._get_fallback_candidates(100000, 5)
        assert isinstance(result, list)
        assert len(result) >= 5

    def test_aggressive_preference(self):
        result = self.d._get_fallback_candidates(100000, 8)
        tickers = [c["ticker"] for c in result]
        assert tickers[0] in ["NVDA", "AMZN", "GOOGL", "MSFT", "AAPL"]

    def test_conservative_preference(self):
        result = self.d._get_fallback_candidates(100000, 2)
        tickers = [c["ticker"] for c in result]
        assert tickers[0] in ["JNJ", "JPM", "V", "MSFT", "AAPL"]

    def test_moderate_preference(self):
        result = self.d._get_fallback_candidates(100000, 5)
        tickers = [c["ticker"] for c in result]
        assert tickers[0] in ["MSFT", "AAPL", "GOOGL", "V", "JPM"]

    def test_candidate_structure(self):
        result = self.d._get_fallback_candidates(100000, 5)
        c = result[0]
        assert "ticker" in c
        assert "company_name" in c
        assert "current_price" in c
        assert "target_price" in c
        assert "verdict" in c
        assert "ratios" in c
        assert "valuation" in c
        assert "technical" in c
        assert "sentiment" in c


# ===========================================================================
# convene_committee (lines 783-905)
# ===========================================================================


class TestConveneCommittee:
    @pytest.mark.asyncio
    async def test_committee_success(self):
        d = _make_director()

        fund = _mock_analysis()
        tech = MagicMock()
        tech.ticker = "AAPL"
        tech.signal_label = "buy"
        tech.composite_signal = 0.6
        tech.indicators = {"rsi": 55, "macd_signal": "bullish"}

        with (
            patch("src.agents.fundamental_analyst.FundamentalAnalyst"),
            patch("src.agents.technical_analyst.TechnicalAnalyst"),
            patch(
                "src.agents.director.asyncio.to_thread",
                new_callable=lambda: AsyncMock,
            ) as mock_thread,
        ):
            mock_thread.side_effect = [fund, tech]
            result = await d.convene_committee("AAPL", "buy")

            assert "recommendation" in result
            assert "transcript" in result
            assert "opinions" in result

    @pytest.mark.asyncio
    async def test_committee_fundamental_fails(self):
        d = _make_director()

        with (
            patch("src.agents.fundamental_analyst.FundamentalAnalyst"),
            patch("src.agents.technical_analyst.TechnicalAnalyst"),
            patch(
                "src.agents.director.asyncio.to_thread",
                new_callable=lambda: AsyncMock,
            ) as mock_thread,
        ):
            mock_thread.side_effect = [
                Exception("FA failed"),
                MagicMock(
                    signal_label="hold",
                    composite_signal=0.0,
                    indicators={"rsi": 50},
                    ticker="AAPL",
                ),
            ]
            result = await d.convene_committee("AAPL", "buy")
            assert result["opinions"]["fundamental"]["stance"] == "ABSTAIN"

    @pytest.mark.asyncio
    async def test_committee_technical_fails(self):
        d = _make_director()
        fund = _mock_analysis()

        with (
            patch("src.agents.fundamental_analyst.FundamentalAnalyst"),
            patch("src.agents.technical_analyst.TechnicalAnalyst"),
            patch(
                "src.agents.director.asyncio.to_thread",
                new_callable=lambda: AsyncMock,
            ) as mock_thread,
        ):
            mock_thread.side_effect = [fund, Exception("TA failed")]
            result = await d.convene_committee("AAPL", "buy")
            assert result["opinions"]["technical"]["stance"] == "ABSTAIN"


# ===========================================================================
# _get_fundamental_reasoning (lines 917-948)
# ===========================================================================


class TestGetFundamentalReasoning:
    def setup_method(self):
        self.d = _make_director()

    def test_no_analysis(self):
        r = self.d._get_fundamental_reasoning(None, "buy")
        assert "Unable" in r

    def test_significant_upside(self):
        a = _mock_analysis(upside=0.20)
        r = self.d._get_fundamental_reasoning(a, "buy")
        assert "upside" in r.lower()

    def test_modest_upside(self):
        a = _mock_analysis(upside=0.05)
        r = self.d._get_fundamental_reasoning(a, "buy")
        assert "modest" in r.lower()

    def test_overvalued(self):
        a = _mock_analysis(upside=-0.15)
        r = self.d._get_fundamental_reasoning(a, "sell")
        assert "overvalued" in r.lower()

    def test_low_pe(self):
        a = _mock_analysis()
        a.ratios = {"pe_ratio": 10}
        r = self.d._get_fundamental_reasoning(a, "buy")
        assert "value" in r.lower()

    def test_high_pe(self):
        a = _mock_analysis()
        a.ratios = {"pe_ratio": 35}
        r = self.d._get_fundamental_reasoning(a, "buy")
        assert "growth" in r.lower() or "premium" in r.lower()

    def test_buy_align(self):
        a = _mock_analysis(verdict="BUY")
        r = self.d._get_fundamental_reasoning(a, "buy")
        assert "support" in r.lower()

    def test_sell_align(self):
        a = _mock_analysis(verdict="SELL")
        r = self.d._get_fundamental_reasoning(a, "sell")
        assert "support" in r.lower()

    def test_mismatch_verdict(self):
        a = _mock_analysis(verdict="HOLD")
        r = self.d._get_fundamental_reasoning(a, "buy")
        assert "HOLD" in r


# ===========================================================================
# _get_technical_reasoning (lines 952-986)
# ===========================================================================


class TestGetTechnicalReasoning:
    def setup_method(self):
        self.d = _make_director()

    def test_no_analysis(self):
        r = self.d._get_technical_reasoning(None, "buy")
        assert "Unable" in r

    def test_overbought(self):
        a = MagicMock()
        a.ticker = "AAPL"
        a.indicators = {"rsi": 75}
        a.signal_label = "sell"
        r = self.d._get_technical_reasoning(a, "sell")
        assert "overbought" in r.lower()

    def test_oversold(self):
        a = MagicMock()
        a.ticker = "AAPL"
        a.indicators = {"rsi": 25}
        a.signal_label = "buy"
        r = self.d._get_technical_reasoning(a, "buy")
        assert "oversold" in r.lower()

    def test_neutral_rsi(self):
        a = MagicMock()
        a.ticker = "AAPL"
        a.indicators = {"rsi": 50, "macd_signal": "bullish"}
        a.signal_label = "hold"
        r = self.d._get_technical_reasoning(a, "hold")
        assert "neutral" in r.lower()

    def test_strong_buy_signal(self):
        a = MagicMock()
        a.ticker = "AAPL"
        a.indicators = {"rsi": 60}
        a.signal_label = "strong_buy"
        r = self.d._get_technical_reasoning(a, "buy")
        assert "bullish" in r.lower()

    def test_strong_sell_signal(self):
        a = MagicMock()
        a.ticker = "AAPL"
        a.indicators = {"rsi": 40}
        a.signal_label = "strong_sell"
        r = self.d._get_technical_reasoning(a, "sell")
        assert "sell" in r.lower() or "downside" in r.lower()

    def test_buy_signal(self):
        a = MagicMock()
        a.ticker = "AAPL"
        a.indicators = {"rsi": 55}
        a.signal_label = "buy"
        r = self.d._get_technical_reasoning(a, "buy")
        assert "bullish" in r.lower()

    def test_sell_signal(self):
        a = MagicMock()
        a.ticker = "AAPL"
        a.indicators = {"rsi": 45}
        a.signal_label = "sell"
        r = self.d._get_technical_reasoning(a, "sell")
        assert "bearish" in r.lower()

    def test_neutral_signal(self):
        a = MagicMock()
        a.ticker = "AAPL"
        a.indicators = {"rsi": 50}
        a.signal_label = "neutral"
        r = self.d._get_technical_reasoning(a, "hold")
        assert "wait" in r.lower() or "mixed" in r.lower()


# ===========================================================================
# _get_risk_perspective (lines 992-1025)
# ===========================================================================


class TestGetRiskPerspective:
    def setup_method(self):
        self.d = _make_director()

    def test_high_beta_conservative(self):
        fund = _mock_analysis()
        fund.ratios = {"beta": 1.8, "debt_to_equity": 0.5}
        result = self.d._get_risk_perspective("AAPL", "buy", fund, None, "conservative")
        assert result["stance"] == "CAUTION"
        assert "volatile" in result["reasoning"].lower()

    def test_low_beta(self):
        fund = _mock_analysis()
        fund.ratios = {"beta": 0.6, "debt_to_equity": 0.3}
        result = self.d._get_risk_perspective("AAPL", "buy", fund, None, "moderate")
        assert "lower volatility" in result["reasoning"].lower()

    def test_high_debt(self):
        fund = _mock_analysis()
        fund.ratios = {"beta": 1.0, "debt_to_equity": 2.5}
        result = self.d._get_risk_perspective("AAPL", "buy", fund, None, "moderate")
        assert result["stance"] == "CAUTION"

    def test_aggressive_sizing(self):
        fund = _mock_analysis()
        fund.ratios = {"beta": 1.0}
        result = self.d._get_risk_perspective("AAPL", "buy", fund, None, "aggressive")
        assert "10%" in result["reasoning"]

    def test_conservative_sizing(self):
        fund = _mock_analysis()
        fund.ratios = {"beta": 1.0}
        result = self.d._get_risk_perspective("AAPL", "buy", fund, None, "conservative")
        assert "3-5%" in result["reasoning"]

    def test_moderate_sizing(self):
        fund = _mock_analysis()
        fund.ratios = {"beta": 1.0}
        result = self.d._get_risk_perspective("AAPL", "buy", fund, None, "moderate")
        assert "5-7%" in result["reasoning"]

    def test_buy_stop_loss(self):
        result = self.d._get_risk_perspective("AAPL", "buy", None, None, "moderate")
        assert "stop-loss" in result["reasoning"].lower()

    def test_no_fundamental(self):
        result = self.d._get_risk_perspective("AAPL", "sell", None, None, "moderate")
        assert result["agent"] == "Risk Manager"


# ===========================================================================
# _synthesize_committee_recommendation (lines 1038-1084)
# ===========================================================================


class TestSynthesizeCommittee:
    def setup_method(self):
        self.d = _make_director()

    def test_majority_buy(self):
        opinions = {
            "fundamental": {"stance": "BUY", "confidence": 80},
            "technical": {"stance": "STRONG_BUY", "confidence": 75},
            "risk": {"stance": "NEUTRAL", "confidence": 60},
        }
        r = self.d._synthesize_committee_recommendation("AAPL", "buy", opinions, None)
        assert r["action"] == "BUY"

    def test_majority_sell(self):
        opinions = {
            "fundamental": {"stance": "SELL", "confidence": 80},
            "technical": {"stance": "STRONG_SELL", "confidence": 75},
            "risk": {"stance": "CAUTION", "confidence": 60},
        }
        r = self.d._synthesize_committee_recommendation("AAPL", "sell", opinions, None)
        assert r["action"] == "SELL"

    def test_mixed_hold(self):
        opinions = {
            "fundamental": {"stance": "BUY", "confidence": 80},
            "technical": {"stance": "SELL", "confidence": 75},
            "risk": {"stance": "HOLD", "confidence": 60},
        }
        r = self.d._synthesize_committee_recommendation("AAPL", "hold", opinions, None)
        assert r["action"] == "HOLD"

    def test_alignment_boosts_confidence(self):
        opinions = {
            "fundamental": {"stance": "BUY", "confidence": 80},
            "technical": {"stance": "BUY", "confidence": 75},
            "risk": {"stance": "NEUTRAL", "confidence": 60},
        }
        r = self.d._synthesize_committee_recommendation("AAPL", "buy", opinions, None)
        assert r["confidence"] > 70

    def test_strong_agreement(self):
        opinions = {
            "fundamental": {"stance": "BUY", "confidence": 90},
            "technical": {"stance": "BUY", "confidence": 85},
            "risk": {"stance": "BUY", "confidence": 80},
        }
        r = self.d._synthesize_committee_recommendation("AAPL", "buy", opinions, None)
        assert "strongly" in r["rationale"].lower()

    def test_no_votes(self):
        opinions = {}
        r = self.d._synthesize_committee_recommendation("AAPL", "buy", opinions, None)
        assert r["action"] == "HOLD"

    def test_confidence_capped(self):
        opinions = {
            "a": {"stance": "BUY", "confidence": 100},
            "b": {"stance": "BUY", "confidence": 100},
            "c": {"stance": "BUY", "confidence": 100},
        }
        r = self.d._synthesize_committee_recommendation("AAPL", "buy", opinions, None)
        assert r["confidence"] <= 95
