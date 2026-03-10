"""Tests for src/api/routes/analysis – Schema validation + safe_float helper."""

import pytest

from src.api.routes.analysis import (
    CommitteeDebateRequest,
    CompareStocksRequest,
    DeepAnalysisRequest,
    FundamentalAnalysisRequest,
    SentimentAnalysisRequest,
    StockScreenRequest,
    TechnicalAnalysisRequest,
    safe_float,
)

# ── safe_float ───────────────────────────────────────────────


class TestSafeFloat:
    def test_normal_float(self):
        assert safe_float(3.14) == 3.14

    def test_none(self):
        assert safe_float(None) is None

    def test_nan(self):
        assert safe_float(float("nan")) is None

    def test_inf(self):
        assert safe_float(float("inf")) is None

    def test_neg_inf(self):
        assert safe_float(float("-inf")) is None

    def test_zero(self):
        assert safe_float(0.0) == 0.0

    def test_negative(self):
        assert safe_float(-5.5) == -5.5

    def test_integer(self):
        assert safe_float(42) == 42


# ── FundamentalAnalysisRequest ───────────────────────────────


class TestFundamentalAnalysisRequest:
    def test_valid(self):
        r = FundamentalAnalysisRequest(symbol="AAPL")
        assert r.symbol == "AAPL"
        assert r.include_dcf is False

    def test_with_dcf(self):
        r = FundamentalAnalysisRequest(symbol="MSFT", include_dcf=True)
        assert r.include_dcf is True

    def test_empty_symbol_rejected(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            FundamentalAnalysisRequest(symbol="")

    def test_long_symbol_rejected(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            FundamentalAnalysisRequest(symbol="A" * 11)


# ── TechnicalAnalysisRequest ─────────────────────────────────


class TestTechnicalAnalysisRequest:
    def test_defaults(self):
        r = TechnicalAnalysisRequest(symbol="GOOG")
        assert r.timeframe == "1D"
        assert "sma" in r.indicators

    def test_valid_timeframes(self):
        for tf in ["1D", "1W", "1M", "3M", "1Y"]:
            r = TechnicalAnalysisRequest(symbol="X", timeframe=tf)
            assert r.timeframe == tf

    def test_invalid_timeframe(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            TechnicalAnalysisRequest(symbol="X", timeframe="5Y")


# ── SentimentAnalysisRequest ─────────────────────────────────


class TestSentimentAnalysisRequest:
    def test_defaults(self):
        r = SentimentAnalysisRequest(symbol="TSLA")
        assert r.include_social is True
        assert r.include_news is True


# ── DeepAnalysisRequest ──────────────────────────────────────


class TestDeepAnalysisRequest:
    def test_defaults(self):
        r = DeepAnalysisRequest(symbol="NVDA")
        assert r.force_refresh is False

    def test_force_refresh(self):
        r = DeepAnalysisRequest(symbol="NVDA", force_refresh=True)
        assert r.force_refresh is True


# ── StockScreenRequest ───────────────────────────────────────


class TestStockScreenRequest:
    def test_defaults(self):
        r = StockScreenRequest()
        assert r.limit == 50
        assert r.market_cap_min is None
        assert r.sector is None

    def test_custom_values(self):
        r = StockScreenRequest(
            market_cap_min=1e9,
            pe_ratio_max=25.0,
            dividend_yield_min=0.02,
            sector="Technology",
            limit=100,
        )
        assert r.market_cap_min == 1e9
        assert r.limit == 100

    def test_limit_bounds(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            StockScreenRequest(limit=0)
        with pytest.raises(ValidationError):
            StockScreenRequest(limit=501)


# ── CompareStocksRequest ─────────────────────────────────────


class TestCompareStocksRequest:
    def test_valid(self):
        r = CompareStocksRequest(symbols=["AAPL", "MSFT"])
        assert len(r.symbols) == 2

    def test_default_metrics(self):
        r = CompareStocksRequest(symbols=["A", "B"])
        assert "price" in r.metrics
        assert "pe_ratio" in r.metrics

    def test_too_few_symbols(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            CompareStocksRequest(symbols=["AAPL"])

    def test_too_many_symbols(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            CompareStocksRequest(symbols=[f"S{i}" for i in range(11)])


# ── CommitteeDebateRequest ───────────────────────────────────


class TestCommitteeDebateRequest:
    def test_valid_actions(self):
        for action in ["buy", "sell", "hold", "evaluate"]:
            r = CommitteeDebateRequest(symbol="AAPL", action=action)
            assert r.action == action

    def test_invalid_action(self):
        from pydantic import ValidationError

        with pytest.raises(ValidationError):
            CommitteeDebateRequest(symbol="AAPL", action="short")

    def test_default_action(self):
        r = CommitteeDebateRequest(symbol="AAPL")
        assert r.action == "evaluate"

    def test_context_optional(self):
        r = CommitteeDebateRequest(symbol="AAPL")
        assert r.context is None
