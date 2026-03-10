"""Tests for src/api/routes/analysis – schemas and helpers."""

from __future__ import annotations

import pytest

try:
    from src.api.routes.analysis import (
        DeepAnalysisRequest,
        FundamentalAnalysisRequest,
        SentimentAnalysisRequest,
        TechnicalAnalysisRequest,
    )

    HAS_BASIC = True
except ImportError:
    HAS_BASIC = False

try:
    from src.api.routes.analysis import (
        CommitteeDebateRequest,
        CompareStocksRequest,
        StockScreenRequest,
    )

    HAS_ADVANCED = True
except ImportError:
    HAS_ADVANCED = False

try:
    from src.api.routes.analysis import ConceptExplanationRequest

    HAS_EXPLAIN = True
except ImportError:
    HAS_EXPLAIN = False

try:
    from src.api.routes.analysis import safe_float

    HAS_SAFE = True
except ImportError:
    HAS_SAFE = False


@pytest.mark.skipif(not HAS_SAFE, reason="No safe_float")
class TestSafeFloat:
    def test_normal(self):
        assert safe_float(3.14) == 3.14

    def test_none(self):
        assert safe_float(None) is None

    def test_inf(self):
        result = safe_float(float("inf"))
        assert result is None

    def test_neg_inf(self):
        result = safe_float(float("-inf"))
        assert result is None

    def test_nan(self):
        result = safe_float(float("nan"))
        assert result is None

    def test_zero(self):
        assert safe_float(0.0) == 0.0

    def test_negative(self):
        assert safe_float(-42.5) == -42.5


@pytest.mark.skipif(not HAS_BASIC, reason="Basic schemas not importable")
class TestAnalysisSchemas:
    def test_fundamental_request(self):
        r = FundamentalAnalysisRequest(symbol="AAPL")
        assert r.symbol == "AAPL"

    def test_fundamental_with_dcf(self):
        r = FundamentalAnalysisRequest(symbol="MSFT", include_dcf=True)
        assert r.include_dcf is True

    def test_technical_request(self):
        r = TechnicalAnalysisRequest(symbol="GOOGL")
        assert r.symbol == "GOOGL"

    def test_technical_with_timeframe(self):
        r = TechnicalAnalysisRequest(symbol="AAPL", timeframe="1M")
        assert r.timeframe == "1M"

    def test_sentiment_request(self):
        r = SentimentAnalysisRequest(symbol="AAPL")
        assert r.symbol == "AAPL"

    def test_sentiment_with_social(self):
        r = SentimentAnalysisRequest(symbol="TSLA", include_social=True)
        assert r.include_social is True

    def test_deep_request(self):
        r = DeepAnalysisRequest(symbol="AMZN")
        assert r.symbol == "AMZN"


@pytest.mark.skipif(not HAS_ADVANCED, reason="Advanced schemas not importable")
class TestAdvancedSchemas:
    def test_screen_request(self):
        r = StockScreenRequest()
        assert r is not None

    def test_screen_with_filters(self):
        r = (
            StockScreenRequest(
                sector="Technology",
                pe_ratio={"max": 30},
            )
            if hasattr(StockScreenRequest, "model_fields")
            else StockScreenRequest()
        )
        assert r is not None

    def test_compare_request(self):
        r = CompareStocksRequest(symbols=["AAPL", "MSFT"])
        assert len(r.symbols) == 2

    def test_compare_min_symbols(self):
        with pytest.raises(Exception):
            CompareStocksRequest(symbols=["AAPL"])  # Min 2

    def test_committee_request(self):
        r = CommitteeDebateRequest(
            symbol="AAPL",
            action="buy",
        )
        assert r.symbol == "AAPL"
        assert r.action == "buy"


@pytest.mark.skipif(not HAS_EXPLAIN, reason="No ConceptExplanationRequest")
class TestExplainSchema:
    def test_explain_request(self):
        r = ConceptExplanationRequest(concept="P/E ratio")
        assert r.concept == "P/E ratio"

    def test_explain_with_context(self):
        r = ConceptExplanationRequest(concept="DCF", context="valuation")
        assert r.context == "valuation"
