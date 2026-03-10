"""
Comprehensive tests for src/api/routes/analysis.py

Targets 223 missed lines out of 331 total (30% → ~90%+ coverage).
Covers fundamental, technical, sentiment, deep analysis, streaming,
explain, compare, committee, screening, quote, popular concepts,
and helper functions.
"""

import json
from datetime import UTC, datetime
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from fastapi.testclient import TestClient

from src.api.main import app

# ────────────────────────────────────────────────────────────────────
# Fixtures
# ────────────────────────────────────────────────────────────────────


@pytest.fixture
def client():
    return TestClient(app)


@pytest.fixture
def mock_user():
    u = MagicMock()
    u.id = 1
    u.username = "testuser"
    u.email = "test@example.com"
    u.role = "user"
    u.is_active = True
    u.email_verified = True
    u.jurisdiction = "US"
    u.trading_enabled = True
    u.terms_accepted_at = datetime.now(UTC)
    u.terms_version = "1.0"
    u.risk_tolerance = MagicMock()
    u.risk_tolerance.value = "moderate"
    u.is_super_admin = False
    return u


@pytest.fixture
def mock_db():
    db = MagicMock()
    db.query.return_value.filter.return_value.first.return_value = None
    db.query.return_value.filter.return_value.all.return_value = []
    chain = db.query.return_value.order_by.return_value
    chain.limit.return_value.all.return_value = []
    return db


def _credit_check_result(**overrides):
    """Build a credit-check dict mirroring CreditChecker output."""
    base = {
        "can_perform": True,
        "reason": None,
        "current_balance": 500,
        "cost": 5,
        "balance_after": 495,
        "user_tier": "pro",
        "credits_deducted": 5,
        "is_unlimited": False,
    }
    base.update(overrides)
    return base


@pytest.fixture(autouse=True)
def override_deps(mock_user, mock_db):
    from src.api.dependencies import get_current_user, get_db

    # Mark user as superadmin → CreditChecker returns
    # unlimited access without hitting BillingService.
    mock_user.is_super_admin = True

    app.dependency_overrides[get_current_user] = lambda: mock_user
    app.dependency_overrides[get_db] = lambda: mock_db
    yield mock_db
    app.dependency_overrides.clear()


# ────────────────────────────────────────────────────────────────────
# Helper: safe_float
# ────────────────────────────────────────────────────────────────────


class TestSafeFloat:
    """Tests for the safe_float helper."""

    def test_none_returns_none(self):
        from src.api.routes.analysis import safe_float

        assert safe_float(None) is None

    def test_normal_float(self):
        from src.api.routes.analysis import safe_float

        assert safe_float(3.14) == 3.14

    def test_nan_returns_none(self):
        from src.api.routes.analysis import safe_float

        assert safe_float(float("nan")) is None

    def test_inf_returns_none(self):
        from src.api.routes.analysis import safe_float

        assert safe_float(float("inf")) is None

    def test_neg_inf_returns_none(self):
        from src.api.routes.analysis import safe_float

        assert safe_float(float("-inf")) is None

    def test_int_passthrough(self):
        from src.api.routes.analysis import safe_float

        assert safe_float(42) == 42

    def test_zero(self):
        from src.api.routes.analysis import safe_float

        assert safe_float(0.0) == 0.0


# ────────────────────────────────────────────────────────────────────
# Helper: _get_metric_value
# ────────────────────────────────────────────────────────────────────


class TestGetMetricValue:
    """Tests for the _get_metric_value helper."""

    def test_price_from_quote(self):
        from src.api.routes.analysis import _get_metric_value

        q = {"price": 150.0}
        f = {}
        assert _get_metric_value(q, f, "price") == 150.0

    def test_pe_ratio_from_fundamentals(self):
        from src.api.routes.analysis import _get_metric_value

        q = {}
        f = {"pe_ratio": 25.5}
        assert _get_metric_value(q, f, "pe_ratio") == 25.5

    def test_unknown_metric_returns_none(self):
        from src.api.routes.analysis import _get_metric_value

        assert _get_metric_value({}, {}, "unknown") is None

    def test_market_cap(self):
        from src.api.routes.analysis import _get_metric_value

        f = {"market_cap": 2_000_000_000}
        assert _get_metric_value({}, f, "market_cap") == 2_000_000_000

    def test_52w_high(self):
        from src.api.routes.analysis import _get_metric_value

        q = {"52_week_high": 200.0}
        assert _get_metric_value(q, {}, "52w_high") == 200.0

    def test_52w_low(self):
        from src.api.routes.analysis import _get_metric_value

        q = {"52_week_low": 80.0}
        assert _get_metric_value(q, {}, "52w_low") == 80.0

    def test_volume(self):
        from src.api.routes.analysis import _get_metric_value

        q = {"volume": 1_000_000}
        assert _get_metric_value(q, {}, "volume") == 1_000_000

    def test_change(self):
        from src.api.routes.analysis import _get_metric_value

        q = {"change_percent": 2.5}
        assert _get_metric_value(q, {}, "change") == 2.5

    def test_dividend_yield(self):
        from src.api.routes.analysis import _get_metric_value

        f = {"dividend_yield": 1.8}
        assert _get_metric_value({}, f, "dividend_yield") == 1.8

    def test_beta(self):
        from src.api.routes.analysis import _get_metric_value

        f = {"beta": 1.2}
        assert _get_metric_value({}, f, "beta") == 1.2


# ────────────────────────────────────────────────────────────────────
# Fundamental Analysis
# ────────────────────────────────────────────────────────────────────


class TestFundamentalAnalysis:
    """POST /api/v1/analysis/fundamental"""

    @patch(
        "src.agents.fundamental_analyst.FundamentalAnalyst",
        create=True,
    )
    @patch("src.services.billing_service.BillingService")
    def test_fundamental_success(self, mock_billing_cls, mock_agent_cls, client):
        agent = MagicMock()
        agent.analyze.return_value = {"score": 8}
        mock_agent_cls.return_value = agent
        billing = MagicMock()
        billing.get_credit_balance.return_value = 100
        mock_billing_cls.return_value = billing

        resp = client.post(
            "/api/v1/analysis/fundamental",
            json={"symbol": "AAPL"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["symbol"] == "AAPL"
        assert "analysis" in data

    @patch(
        "src.agents.fundamental_analyst.FundamentalAnalyst",
        create=True,
    )
    @patch("src.services.billing_service.BillingService")
    def test_fundamental_with_dcf(self, mock_billing_cls, mock_agent_cls, client):
        agent = MagicMock()
        agent.analyze.return_value = {"score": 7}
        agent.dcf_valuation.return_value = {"intrinsic": 200}
        mock_agent_cls.return_value = agent
        billing = MagicMock()
        billing.get_credit_balance.return_value = 100
        mock_billing_cls.return_value = billing

        resp = client.post(
            "/api/v1/analysis/fundamental",
            json={"symbol": "AAPL", "include_dcf": True},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "dcf_valuation" in data
        assert data["credits_used"] == 20

    @patch("src.services.billing_service.BillingService")
    def test_fundamental_dcf_insufficient_credits(self, mock_billing_cls, client):
        billing = MagicMock()
        billing.get_credit_balance.return_value = 10
        mock_billing_cls.return_value = billing

        resp = client.post(
            "/api/v1/analysis/fundamental",
            json={"symbol": "AAPL", "include_dcf": True},
        )
        assert resp.status_code == 402
        body = resp.json()
        assert body["details"]["required"] == 20

    @patch(
        "src.agents.fundamental_analyst.FundamentalAnalyst",
        create=True,
    )
    @patch("src.services.billing_service.BillingService")
    def test_fundamental_agent_error(self, mock_billing_cls, mock_agent_cls, client):
        mock_agent_cls.return_value.analyze.side_effect = RuntimeError("boom")
        billing = MagicMock()
        billing.get_credit_balance.return_value = 100
        mock_billing_cls.return_value = billing

        resp = client.post(
            "/api/v1/analysis/fundamental",
            json={"symbol": "AAPL"},
        )
        assert resp.status_code == 500

    def test_fundamental_invalid_symbol(self, client):
        resp = client.post(
            "/api/v1/analysis/fundamental",
            json={"symbol": ""},
        )
        assert resp.status_code == 422


# ────────────────────────────────────────────────────────────────────
# Technical Analysis
# ────────────────────────────────────────────────────────────────────


class TestTechnicalAnalysis:
    """POST /api/v1/analysis/technical"""

    @patch(
        "src.agents.technical_analyst.TechnicalAnalystAgent",
        create=True,
    )
    def test_technical_success(self, mock_agent_cls, client):
        agent = MagicMock()
        agent.analyze.return_value = {"trend": "bullish"}
        mock_agent_cls.return_value = agent

        resp = client.post(
            "/api/v1/analysis/technical",
            json={"symbol": "MSFT"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["symbol"] == "MSFT"
        assert data["timeframe"] == "1D"
        assert "analysis" in data

    @patch(
        "src.agents.technical_analyst.TechnicalAnalystAgent",
        create=True,
    )
    def test_technical_custom_timeframe(self, mock_agent_cls, client):
        agent = MagicMock()
        agent.analyze.return_value = {"trend": "bearish"}
        mock_agent_cls.return_value = agent

        resp = client.post(
            "/api/v1/analysis/technical",
            json={
                "symbol": "TSLA",
                "timeframe": "1W",
                "indicators": ["rsi"],
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["timeframe"] == "1W"
        assert data["indicators_used"] == ["rsi"]

    @patch(
        "src.agents.technical_analyst.TechnicalAnalystAgent",
        create=True,
    )
    def test_technical_agent_error(self, mock_agent_cls, client):
        mock_agent_cls.return_value.analyze.side_effect = RuntimeError("fail")
        resp = client.post(
            "/api/v1/analysis/technical",
            json={"symbol": "GOOG"},
        )
        assert resp.status_code == 500

    def test_technical_invalid_timeframe(self, client):
        resp = client.post(
            "/api/v1/analysis/technical",
            json={"symbol": "GOOG", "timeframe": "5Y"},
        )
        assert resp.status_code == 422


# ────────────────────────────────────────────────────────────────────
# Sentiment Analysis
# ────────────────────────────────────────────────────────────────────


class TestSentimentAnalysis:
    """POST /api/v1/analysis/sentiment"""

    @patch(
        "src.agents.sentiment_scout.SentimentScoutAgent",
        create=True,
    )
    def test_sentiment_success(self, mock_agent_cls, client):
        agent = MagicMock()
        agent.analyze.return_value = {"score": 0.8}
        mock_agent_cls.return_value = agent

        resp = client.post(
            "/api/v1/analysis/sentiment",
            json={"symbol": "NVDA"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["symbol"] == "NVDA"
        assert "sentiment" in data
        assert data["sources"]["news"]
        assert data["sources"]["social"]

    @patch(
        "src.agents.sentiment_scout.SentimentScoutAgent",
        create=True,
    )
    def test_sentiment_no_social(self, mock_agent_cls, client):
        agent = MagicMock()
        agent.analyze.return_value = {"score": 0.5}
        mock_agent_cls.return_value = agent

        resp = client.post(
            "/api/v1/analysis/sentiment",
            json={
                "symbol": "META",
                "include_social": False,
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert not data["sources"]["social"]

    @patch(
        "src.agents.sentiment_scout.SentimentScoutAgent",
        create=True,
    )
    def test_sentiment_agent_error(self, mock_agent_cls, client):
        mock_agent_cls.return_value.analyze.side_effect = RuntimeError("boom")
        resp = client.post(
            "/api/v1/analysis/sentiment",
            json={"symbol": "AMZN"},
        )
        assert resp.status_code == 500


# ────────────────────────────────────────────────────────────────────
# Deep Analysis
# ────────────────────────────────────────────────────────────────────


class TestDeepAnalysis:
    """POST /api/v1/analysis/deep"""

    @patch("src.services.analysis_service.AnalysisService")
    def test_deep_success(self, mock_svc_cls, client):
        result = MagicMock()
        result.to_dict.return_value = {"full": "data"}
        result.action = "buy"
        result.target_price = 180.0
        result.stop_loss_price = 150.0
        result.overall_score = 8.5
        result.overall_confidence = 0.85
        result.from_cache = False
        result.analysis_duration_ms = 1200
        mock_svc_cls.return_value.run_deep_analysis.return_value = result

        resp = client.post(
            "/api/v1/analysis/deep",
            json={"symbol": "AAPL"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["symbol"] == "AAPL"
        assert data["action"] == "buy"
        assert data["target_price"] == 180.0
        assert "disclaimer" in data

    @patch("src.services.analysis_service.AnalysisService")
    def test_deep_force_refresh(self, mock_svc_cls, client):
        result = MagicMock()
        result.to_dict.return_value = {}
        result.action = "hold"
        result.target_price = None
        result.stop_loss_price = None
        result.overall_score = 5.0
        result.overall_confidence = 0.5
        result.from_cache = False
        result.analysis_duration_ms = 2000
        mock_svc_cls.return_value.run_deep_analysis.return_value = result

        resp = client.post(
            "/api/v1/analysis/deep",
            json={"symbol": "TSLA", "force_refresh": True},
        )
        assert resp.status_code == 200

    @patch("src.services.analysis_service.AnalysisService")
    def test_deep_nan_scores(self, mock_svc_cls, client):
        """Ensure NaN/inf scores are cleaned to None."""
        result = MagicMock()
        result.to_dict.return_value = {}
        result.action = "hold"
        result.target_price = float("inf")
        result.stop_loss_price = float("nan")
        result.overall_score = float("-inf")
        result.overall_confidence = float("nan")
        result.from_cache = False
        result.analysis_duration_ms = 500
        mock_svc_cls.return_value.run_deep_analysis.return_value = result

        resp = client.post(
            "/api/v1/analysis/deep",
            json={"symbol": "GME"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["target_price"] is None
        assert data["stop_loss_price"] is None
        assert data["overall_score"] is None
        assert data["overall_confidence"] is None

    @patch("src.services.analysis_service.AnalysisService")
    def test_deep_service_error(self, mock_svc_cls, client):
        mock_svc_cls.return_value.run_deep_analysis.side_effect = RuntimeError("crash")
        resp = client.post(
            "/api/v1/analysis/deep",
            json={"symbol": "AAPL"},
        )
        assert resp.status_code == 500


# ────────────────────────────────────────────────────────────────────
# Stream Analysis (SSE)
# ────────────────────────────────────────────────────────────────────


class TestStreamAnalysis:
    """POST /api/v1/analysis/stream"""

    @patch("src.services.unified_ai_service.UnifiedAIService")
    def test_stream_success(self, mock_ai_cls, client):
        async def fake_stream(**_kw):
            yield {"type": "delta", "content": "Hello"}
            yield {"type": "complete", "content": "", "usage": {}}

        svc = MagicMock()
        svc.analyze_streaming = fake_stream
        mock_ai_cls.return_value = svc

        resp = client.post(
            "/api/v1/analysis/stream",
            json={"prompt": "Analyze AAPL"},
        )
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        body = resp.text
        assert "event: delta" in body
        assert "Hello" in body

    @patch("src.services.unified_ai_service.UnifiedAIService")
    def test_stream_with_system_prompt(self, mock_ai_cls, client):
        async def fake_stream(**_kw):
            yield {"type": "delta", "content": "result"}

        svc = MagicMock()
        svc.analyze_streaming = fake_stream
        mock_ai_cls.return_value = svc

        resp = client.post(
            "/api/v1/analysis/stream",
            json={
                "prompt": "Tell me about TSLA",
                "system_prompt": "You are a financial analyst",
                "max_tokens": 500,
                "temperature": 0.3,
            },
        )
        assert resp.status_code == 200

    @patch("src.services.unified_ai_service.UnifiedAIService")
    def test_stream_error_event(self, mock_ai_cls, client):
        async def failing_stream(**_kw):
            raise RuntimeError("AI down")
            yield  # pragma: no cover — makes it a generator

        svc = MagicMock()
        svc.analyze_streaming = failing_stream
        mock_ai_cls.return_value = svc

        resp = client.post(
            "/api/v1/analysis/stream",
            json={"prompt": "Analyze GOOG"},
        )
        assert resp.status_code == 200
        assert "event: error" in resp.text

    def test_stream_invalid_payload(self, client):
        resp = client.post(
            "/api/v1/analysis/stream",
            json={"prompt": ""},
        )
        assert resp.status_code == 422


# ────────────────────────────────────────────────────────────────────
# Stream Explain (SSE)
# ────────────────────────────────────────────────────────────────────


class TestStreamExplain:
    """POST /api/v1/analysis/explain/stream"""

    @patch("src.services.unified_ai_service.UnifiedAIService")
    def test_explain_stream_success(self, mock_ai_cls, client):
        async def fake_stream(**_kw):
            yield {"type": "delta", "content": "P/E is..."}
            yield {"type": "complete", "content": ""}

        svc = MagicMock()
        svc.analyze_streaming = fake_stream
        mock_ai_cls.return_value = svc

        resp = client.post(
            "/api/v1/analysis/explain/stream",
            json={"concept": "P/E Ratio"},
        )
        assert resp.status_code == 200
        assert "text/event-stream" in resp.headers["content-type"]
        assert "P/E is..." in resp.text

    @patch("src.services.unified_ai_service.UnifiedAIService")
    def test_explain_stream_with_context(self, mock_ai_cls, client):
        async def fake_stream(**_kw):
            yield {"type": "delta", "content": "In context..."}

        svc = MagicMock()
        svc.analyze_streaming = fake_stream
        mock_ai_cls.return_value = svc

        resp = client.post(
            "/api/v1/analysis/explain/stream",
            json={
                "concept": "RSI",
                "context": "for day trading",
            },
        )
        assert resp.status_code == 200

    @patch("src.services.unified_ai_service.UnifiedAIService")
    def test_explain_stream_error(self, mock_ai_cls, client):
        async def failing_stream(**_kw):
            raise RuntimeError("fail")
            yield  # pragma: no cover

        svc = MagicMock()
        svc.analyze_streaming = failing_stream
        mock_ai_cls.return_value = svc

        resp = client.post(
            "/api/v1/analysis/explain/stream",
            json={"concept": "Beta"},
        )
        assert resp.status_code == 200
        assert "event: error" in resp.text


# ────────────────────────────────────────────────────────────────────
# Stock Screening
# ────────────────────────────────────────────────────────────────────


class TestScreenStocks:
    """POST /api/v1/analysis/screen"""

    def test_screen_success(self, client):
        mock_svc = MagicMock()
        mock_svc.screen = AsyncMock(
            return_value=[
                {"symbol": "AAPL"},
                {"symbol": "MSFT"},
            ]
        )
        mock_mod = MagicMock()
        mock_mod.ScreeningService.return_value = mock_svc

        import sys

        with patch.dict(
            sys.modules,
            {"src.services.screening_service": mock_mod},
        ):
            resp = client.post(
                "/api/v1/analysis/screen",
                json={"sector": "Technology", "limit": 10},
            )
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 2

    def test_screen_with_filters(self, client):
        mock_svc = MagicMock()
        mock_svc.screen = AsyncMock(return_value=[])
        mock_mod = MagicMock()
        mock_mod.ScreeningService.return_value = mock_svc

        import sys

        with patch.dict(
            sys.modules,
            {"src.services.screening_service": mock_mod},
        ):
            resp = client.post(
                "/api/v1/analysis/screen",
                json={
                    "market_cap_min": 1_000_000,
                    "pe_ratio_max": 30.0,
                    "rsi_min": 30,
                    "rsi_max": 70,
                    "volume_min": 100_000,
                    "limit": 50,
                },
            )
        assert resp.status_code == 200

    def test_screen_error(self, client):
        mock_svc = MagicMock()
        mock_svc.screen = AsyncMock(side_effect=RuntimeError("err"))
        mock_mod = MagicMock()
        mock_mod.ScreeningService.return_value = mock_svc

        import sys

        with patch.dict(
            sys.modules,
            {"src.services.screening_service": mock_mod},
        ):
            resp = client.post(
                "/api/v1/analysis/screen",
                json={},
            )
        assert resp.status_code == 500


class TestAdvancedScreen:
    """POST /api/v1/analysis/screen/advanced"""

    def test_advanced_screen_stub(self, client):
        resp = client.post(
            "/api/v1/analysis/screen/advanced",
            json={"body": {"limit": 10}, "custom_filters": None},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "implementation pending" in data["message"]


# ────────────────────────────────────────────────────────────────────
# Compare Stocks
# ────────────────────────────────────────────────────────────────────


class TestCompareStocks:
    """POST /api/v1/analysis/compare"""

    @patch("src.services.market_service.MarketService")
    def test_compare_success(self, mock_mkt_cls, client):
        svc = MagicMock()
        svc.get_quote = AsyncMock(return_value={"price": 150, "volume": 1_000_000})
        svc.get_fundamentals = AsyncMock(return_value={"pe_ratio": 25, "market_cap": 2e12})
        mock_mkt_cls.return_value = svc

        resp = client.post(
            "/api/v1/analysis/compare",
            json={
                "symbols": ["AAPL", "MSFT"],
                "metrics": ["price", "pe_ratio"],
            },
        )
        assert resp.status_code == 200
        data = resp.json()
        assert "AAPL" in data["comparison"]
        assert "MSFT" in data["comparison"]

    @patch("src.services.market_service.MarketService")
    def test_compare_default_metrics(self, mock_mkt_cls, client):
        svc = MagicMock()
        svc.get_quote = AsyncMock(return_value={})
        svc.get_fundamentals = AsyncMock(return_value={})
        mock_mkt_cls.return_value = svc

        resp = client.post(
            "/api/v1/analysis/compare",
            json={"symbols": ["GOOG", "META"]},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert len(data["symbols"]) == 2

    @patch("src.services.market_service.MarketService")
    def test_compare_service_error(self, mock_mkt_cls, client):
        svc = MagicMock()
        svc.get_quote = AsyncMock(side_effect=RuntimeError("fail"))
        mock_mkt_cls.return_value = svc

        resp = client.post(
            "/api/v1/analysis/compare",
            json={"symbols": ["AAPL", "MSFT"]},
        )
        assert resp.status_code == 500

    def test_compare_too_few_symbols(self, client):
        resp = client.post(
            "/api/v1/analysis/compare",
            json={"symbols": ["AAPL"]},
        )
        assert resp.status_code == 422


# ────────────────────────────────────────────────────────────────────
# Committee Debate
# ────────────────────────────────────────────────────────────────────


class TestCommitteeDebate:
    """POST /api/v1/analysis/committee"""

    @patch("src.agents.director.Director")
    def test_committee_success(self, mock_dir_cls, client):
        director = MagicMock()
        director.convene_committee = AsyncMock(
            return_value={
                "transcript": [{"agent": "FA", "msg": "buy"}],
                "opinions": {"FA": "bullish"},
                "recommendation": "buy",
                "confidence": 0.9,
                "key_factors": ["strong growth"],
                "risks": ["valuation"],
            }
        )
        mock_dir_cls.return_value = director

        resp = client.post(
            "/api/v1/analysis/committee",
            json={"symbol": "AAPL", "action": "buy"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["symbol"] == "AAPL"
        assert data["action_evaluated"] == "buy"
        assert data["recommendation"] == "buy"
        assert "disclaimer" in data

    @patch("src.agents.director.Director")
    def test_committee_with_context(self, mock_dir_cls, client):
        director = MagicMock()
        director.convene_committee = AsyncMock(
            return_value={
                "transcript": [],
                "opinions": {},
                "recommendation": "hold",
                "confidence": 0.6,
                "key_factors": [],
                "risks": [],
            }
        )
        mock_dir_cls.return_value = director

        resp = client.post(
            "/api/v1/analysis/committee",
            json={
                "symbol": "TSLA",
                "action": "evaluate",
                "context": "Recent earnings miss",
            },
        )
        assert resp.status_code == 200

    @patch("src.agents.director.Director")
    def test_committee_no_risk_tolerance(self, mock_dir_cls, client, mock_user):
        mock_user.risk_tolerance = None
        director = MagicMock()
        director.convene_committee = AsyncMock(
            return_value={
                "transcript": [],
                "opinions": {},
                "recommendation": "hold",
                "confidence": 0.5,
            }
        )
        mock_dir_cls.return_value = director

        resp = client.post(
            "/api/v1/analysis/committee",
            json={"symbol": "NVDA", "action": "hold"},
        )
        assert resp.status_code == 200

    @patch("src.agents.director.Director")
    def test_committee_error(self, mock_dir_cls, client):
        director = MagicMock()
        director.convene_committee = AsyncMock(side_effect=RuntimeError("fail"))
        mock_dir_cls.return_value = director

        resp = client.post(
            "/api/v1/analysis/committee",
            json={"symbol": "GOOG", "action": "sell"},
        )
        assert resp.status_code == 500

    def test_committee_invalid_action(self, client):
        resp = client.post(
            "/api/v1/analysis/committee",
            json={"symbol": "AAPL", "action": "yolo"},
        )
        assert resp.status_code == 422


# ────────────────────────────────────────────────────────────────────
# Quote
# ────────────────────────────────────────────────────────────────────


class TestGetQuote:
    """GET /api/v1/analysis/quote/{symbol}"""

    @patch("src.services.market_service.MarketService")
    def test_quote_success(self, mock_mkt_cls, client):
        svc = MagicMock()
        svc.get_quote = AsyncMock(
            return_value={
                "price": 175.0,
                "change": 2.5,
                "change_percent": 1.4,
                "volume": 50_000_000,
                "high": 176.0,
                "low": 173.0,
                "open": 174.0,
                "previous_close": 172.5,
            }
        )
        mock_mkt_cls.return_value = svc

        resp = client.get("/api/v1/analysis/quote/aapl")
        assert resp.status_code == 200
        data = resp.json()
        assert data["symbol"] == "AAPL"
        assert data["price"] == 175.0

    @patch("src.services.market_service.MarketService")
    def test_quote_error(self, mock_mkt_cls, client):
        svc = MagicMock()
        svc.get_quote = AsyncMock(side_effect=RuntimeError("fail"))
        mock_mkt_cls.return_value = svc

        resp = client.get("/api/v1/analysis/quote/XYZ")
        assert resp.status_code == 500


# ────────────────────────────────────────────────────────────────────
# Explain Concept (non-streaming)
# ────────────────────────────────────────────────────────────────────


class TestExplainConcept:
    """POST /api/v1/analysis/explain"""

    @patch("src.api.routes.analysis._generate_explanation_with_claude")
    def test_explain_cache_hit(self, mock_claude, client, mock_db):
        """Cached explanation returns immediately, 0 credits."""
        cached = MagicMock()
        cached.explanation = "PE is price over earnings"
        cached.explanation_simple = "Price vs profit"
        cached.category = "valuation"
        cached.query_count = 5
        mock_db.query.return_value.filter.return_value.first.return_value = cached

        resp = client.post(
            "/api/v1/analysis/explain",
            json={"concept": "P/E Ratio"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["from_cache"]
        assert data["credits_used"] == 0

    @patch("src.api.routes.analysis._generate_explanation_with_claude")
    def test_explain_claude_success(self, mock_claude, client, mock_db):
        """No cache → Claude generates explanation."""
        # First call returns None (cache miss), second None too
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_claude.return_value = {
            "explanation": "Beta measures volatility",
            "simple": "How jumpy a stock is",
            "category": "risk",
        }

        resp = client.post(
            "/api/v1/analysis/explain",
            json={"concept": "Beta"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert not data["from_cache"]
        assert data["ai_source"] == "claude"

    @patch("src.api.routes.analysis._generate_explanation_with_grok")
    @patch("src.api.routes.analysis._generate_explanation_with_claude")
    def test_explain_claude_fails_grok_fallback(self, mock_claude, mock_grok, client, mock_db):
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_claude.side_effect = RuntimeError("Claude down")
        mock_grok.return_value = {
            "explanation": "Grok says...",
            "simple": "Simple grok",
            "category": "general",
        }

        resp = client.post(
            "/api/v1/analysis/explain",
            json={"concept": "DCF"},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert data["ai_source"] == "grok"

    @patch("src.api.routes.analysis._generate_explanation_with_grok")
    @patch("src.api.routes.analysis._generate_explanation_with_claude")
    def test_explain_all_providers_fail(self, mock_claude, mock_grok, client, mock_db):
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_claude.side_effect = RuntimeError("Claude down")
        mock_grok.side_effect = RuntimeError("Grok down")

        resp = client.post(
            "/api/v1/analysis/explain",
            json={"concept": "DDM"},
        )
        assert resp.status_code == 503

    @patch("src.api.routes.analysis._generate_explanation_with_claude")
    def test_explain_refresh_skips_cache(self, mock_claude, client, mock_db):
        """refresh=True should skip cache lookup."""
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_claude.return_value = {
            "explanation": "Fresh explanation",
            "simple": "Fresh simple",
            "category": "valuation",
        }

        resp = client.post(
            "/api/v1/analysis/explain",
            json={"concept": "Market Cap", "refresh": True},
        )
        assert resp.status_code == 200
        data = resp.json()
        assert not data["from_cache"]

    @patch("src.api.routes.analysis._generate_explanation_with_claude")
    def test_explain_updates_existing_cache(self, mock_claude, client, mock_db):
        """Refresh with existing DB entry updates it."""
        existing = MagicMock()
        existing.query_count = 3

        # First call = cache miss (refresh), second = existing
        mock_db.query.return_value.filter.return_value.first.side_effect = [None, existing]

        mock_claude.return_value = {
            "explanation": "Updated",
            "simple": "Simple updated",
            "category": "valuation",
        }

        resp = client.post(
            "/api/v1/analysis/explain",
            json={"concept": "EPS", "refresh": True},
        )
        assert resp.status_code == 200

    @patch("src.api.routes.analysis._generate_explanation_with_claude")
    def test_explain_cache_save_error(self, mock_claude, client, mock_db):
        """Cache save failure still returns the result."""
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_db.commit.side_effect = RuntimeError("DB err")
        mock_claude.return_value = {
            "explanation": "Works",
            "simple": "Simple",
            "category": "general",
        }

        resp = client.post(
            "/api/v1/analysis/explain",
            json={"concept": "ROE"},
        )
        assert resp.status_code == 200
        assert resp.json()["explanation"] == "Works"

    @patch("src.api.routes.analysis._generate_explanation_with_claude")
    def test_explain_cache_lookup_error(self, mock_claude, client, mock_db):
        """Cache lookup failure falls through to AI."""
        mock_db.query.return_value.filter.return_value.first.side_effect = RuntimeError("DB err")
        mock_claude.return_value = {
            "explanation": "Fallback",
            "simple": "FB",
            "category": "general",
        }

        resp = client.post(
            "/api/v1/analysis/explain",
            json={"concept": "EBITDA"},
        )
        assert resp.status_code == 200

    @patch("src.api.routes.analysis._generate_explanation_with_claude")
    def test_explain_with_context(self, mock_claude, client, mock_db):
        mock_db.query.return_value.filter.return_value.first.return_value = None
        mock_claude.return_value = {
            "explanation": "Contextual",
            "simple": "Simple",
            "category": "technical",
        }

        resp = client.post(
            "/api/v1/analysis/explain",
            json={
                "concept": "RSI",
                "context": "for swing trading",
            },
        )
        assert resp.status_code == 200


# ────────────────────────────────────────────────────────────────────
# Popular Concepts
# ────────────────────────────────────────────────────────────────────


class TestPopularConcepts:
    """GET /api/v1/analysis/concepts/popular"""

    def test_popular_success(self, client, mock_db):
        row1 = MagicMock()
        row1.concept_name = "P/E Ratio"
        row1.explanation_simple = "Price vs earnings"
        row1.category = "valuation"
        row1.query_count = 100
        row2 = MagicMock()
        row2.concept_name = "Beta"
        row2.explanation_simple = "Volatility measure"
        row2.category = "risk"
        row2.query_count = 50

        chain = mock_db.query.return_value
        chain.order_by.return_value.limit.return_value.all.return_value = [row1, row2]

        resp = client.get("/api/v1/analysis/concepts/popular")
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 2
        assert data["concepts"][0]["name"] == "P/E Ratio"

    def test_popular_with_limit(self, client, mock_db):
        chain = mock_db.query.return_value
        chain.order_by.return_value.limit.return_value.all.return_value = []

        resp = client.get("/api/v1/analysis/concepts/popular?limit=5")
        assert resp.status_code == 200
        data = resp.json()
        assert data["count"] == 0

    def test_popular_db_error(self, client, mock_db):
        mock_db.query.side_effect = RuntimeError("DB fail")

        resp = client.get("/api/v1/analysis/concepts/popular")
        assert resp.status_code == 200
        data = resp.json()
        assert data["concepts"] == []
        assert data["count"] == 0

    def test_popular_invalid_limit(self, client):
        resp = client.get("/api/v1/analysis/concepts/popular?limit=0")
        assert resp.status_code == 422

    def test_popular_limit_too_high(self, client):
        resp = client.get("/api/v1/analysis/concepts/popular?limit=999")
        assert resp.status_code == 422


# ────────────────────────────────────────────────────────────────────
# Claude explanation helper
# ────────────────────────────────────────────────────────────────────


class TestGenerateExplanationWithClaude:
    """_generate_explanation_with_claude helper."""

    @patch("anthropic.Anthropic")
    @patch.dict("os.environ", {"ANTHROPIC_API_KEY": "sk-test"})
    def test_claude_json_response(self, mock_anthropic):
        from src.api.routes.analysis import (
            _generate_explanation_with_claude,
        )

        payload = json.dumps(
            {
                "explanation": "It measures...",
                "simple": "Simple ver",
                "category": "valuation",
            }
        )
        msg = MagicMock()
        msg.content = [MagicMock(text=payload)]
        mock_anthropic.return_value.messages.create.return_value = msg

        result = _generate_explanation_with_claude("P/E Ratio")
        assert result["explanation"] == "It measures..."
        assert result["category"] == "valuation"

    @patch("anthropic.Anthropic")
    @patch.dict("os.environ", {"ANTHROPIC_API_KEY": "sk-test"})
    def test_claude_non_json_response(self, mock_anthropic):
        from src.api.routes.analysis import (
            _generate_explanation_with_claude,
        )

        msg = MagicMock()
        msg.content = [MagicMock(text="Just plain text")]
        mock_anthropic.return_value.messages.create.return_value = msg

        result = _generate_explanation_with_claude("Beta")
        assert result["explanation"] == "Just plain text"
        assert result["category"] == "general"

    @patch("anthropic.Anthropic")
    @patch.dict("os.environ", {"ANTHROPIC_API_KEY": "sk-test"})
    def test_claude_embedded_json(self, mock_anthropic):
        from src.api.routes.analysis import (
            _generate_explanation_with_claude,
        )

        txt = 'Here is the answer: {"explanation": "E", "simple": "S", "category": "risk"}'
        msg = MagicMock()
        msg.content = [MagicMock(text=txt)]
        mock_anthropic.return_value.messages.create.return_value = msg

        result = _generate_explanation_with_claude("VaR")
        assert result["category"] == "risk"

    @patch("anthropic.Anthropic")
    @patch.dict("os.environ", {"ANTHROPIC_API_KEY": "sk-test"})
    def test_claude_with_context(self, mock_anthropic):
        from src.api.routes.analysis import (
            _generate_explanation_with_claude,
        )

        payload = json.dumps(
            {
                "explanation": "Contextual",
                "simple": "S",
                "category": "technical",
            }
        )
        msg = MagicMock()
        msg.content = [MagicMock(text=payload)]
        mock_anthropic.return_value.messages.create.return_value = msg

        result = _generate_explanation_with_claude("MACD", context="for crypto")
        assert result["category"] == "technical"

    @patch.dict("os.environ", {}, clear=True)
    def test_claude_no_api_key(self):
        from src.api.routes.analysis import (
            _generate_explanation_with_claude,
        )

        with pytest.raises(ValueError, match="ANTHROPIC"):
            _generate_explanation_with_claude("P/E")

    @patch("anthropic.Anthropic")
    @patch.dict("os.environ", {"ANTHROPIC_API_KEY": "sk-test"})
    def test_claude_json_decode_error(self, mock_anthropic):
        from src.api.routes.analysis import (
            _generate_explanation_with_claude,
        )

        msg = MagicMock()
        msg.content = [MagicMock(text="{invalid json")]
        mock_anthropic.return_value.messages.create.return_value = msg

        result = _generate_explanation_with_claude("ROE")
        # Fallback to raw content
        assert "invalid json" in result["explanation"]
        assert result["category"] == "general"


# ────────────────────────────────────────────────────────────────────
# Grok explanation helper
# ────────────────────────────────────────────────────────────────────


class TestGenerateExplanationWithGrok:
    """_generate_explanation_with_grok helper."""

    @patch("src.core.http_client.get_http_client")
    @patch.dict("os.environ", {"XAI_API_KEY": "xai-test"})
    @pytest.mark.asyncio
    async def test_grok_json_response(self, mock_get_client):
        from src.api.routes.analysis import (
            _generate_explanation_with_grok,
        )

        payload = json.dumps(
            {
                "explanation": "Grok explains",
                "simple": "ELI5",
                "category": "market",
            }
        )
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "choices": [{"message": {"content": payload}}],
        }
        mock_resp.raise_for_status = MagicMock()

        client = AsyncMock()
        client.post = AsyncMock(return_value=mock_resp)
        mock_get_client.return_value = client

        result = await _generate_explanation_with_grok("RSI")
        assert result["explanation"] == "Grok explains"

    @patch("src.core.http_client.get_http_client")
    @patch.dict("os.environ", {"GROK_API_KEY": "grok-key"})
    @pytest.mark.asyncio
    async def test_grok_plain_text_response(self, mock_get_client):
        from src.api.routes.analysis import (
            _generate_explanation_with_grok,
        )

        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "choices": [{"message": {"content": "plain text"}}],
        }
        mock_resp.raise_for_status = MagicMock()

        client = AsyncMock()
        client.post = AsyncMock(return_value=mock_resp)
        mock_get_client.return_value = client

        result = await _generate_explanation_with_grok("DDM")
        assert result["explanation"] == "plain text"
        assert result["category"] == "general"

    @patch.dict("os.environ", {}, clear=True)
    @pytest.mark.asyncio
    async def test_grok_no_api_key(self):
        from src.api.routes.analysis import (
            _generate_explanation_with_grok,
        )

        with pytest.raises(ValueError, match="GROK|XAI"):
            await _generate_explanation_with_grok("P/B")

    @patch("src.core.http_client.get_http_client")
    @patch.dict("os.environ", {"XAI_API_KEY": "xai-test"})
    @pytest.mark.asyncio
    async def test_grok_with_context(self, mock_get_client):
        from src.api.routes.analysis import (
            _generate_explanation_with_grok,
        )

        payload = json.dumps(
            {
                "explanation": "With context",
                "simple": "S",
                "category": "strategy",
            }
        )
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "choices": [{"message": {"content": payload}}],
        }
        mock_resp.raise_for_status = MagicMock()

        client = AsyncMock()
        client.post = AsyncMock(return_value=mock_resp)
        mock_get_client.return_value = client

        result = await _generate_explanation_with_grok("Options", context="for hedging")
        assert result["category"] == "strategy"

    @patch("src.core.http_client.get_http_client")
    @patch.dict("os.environ", {"XAI_API_KEY": "xai-test"})
    @pytest.mark.asyncio
    async def test_grok_json_decode_error(self, mock_get_client):
        from src.api.routes.analysis import (
            _generate_explanation_with_grok,
        )

        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "choices": [{"message": {"content": "{bad json"}}],
        }
        mock_resp.raise_for_status = MagicMock()

        client = AsyncMock()
        client.post = AsyncMock(return_value=mock_resp)
        mock_get_client.return_value = client

        result = await _generate_explanation_with_grok("WACC")
        assert "bad json" in result["explanation"]
        assert result["category"] == "general"

    @patch("src.core.http_client.get_http_client")
    @patch.dict("os.environ", {"XAI_API_KEY": "xai-test"})
    @pytest.mark.asyncio
    async def test_grok_embedded_json(self, mock_get_client):
        from src.api.routes.analysis import (
            _generate_explanation_with_grok,
        )

        txt = 'Answer: {"explanation": "E", "simple": "S", "category": "accounting"}'
        mock_resp = MagicMock()
        mock_resp.json.return_value = {
            "choices": [{"message": {"content": txt}}],
        }
        mock_resp.raise_for_status = MagicMock()

        client = AsyncMock()
        client.post = AsyncMock(return_value=mock_resp)
        mock_get_client.return_value = client

        result = await _generate_explanation_with_grok("EBITDA")
        assert result["category"] == "accounting"


# ────────────────────────────────────────────────────────────────────
# Schema validation
# ────────────────────────────────────────────────────────────────────


class TestSchemaValidation:
    """Validate Pydantic request schemas."""

    def test_fundamental_request_valid(self):
        from src.api.routes.analysis import (
            FundamentalAnalysisRequest,
        )

        req = FundamentalAnalysisRequest(symbol="AAPL")
        assert req.symbol == "AAPL"
        assert not req.include_dcf

    def test_fundamental_request_with_dcf(self):
        from src.api.routes.analysis import (
            FundamentalAnalysisRequest,
        )

        req = FundamentalAnalysisRequest(symbol="MSFT", include_dcf=True)
        assert req.include_dcf

    def test_technical_request_defaults(self):
        from src.api.routes.analysis import (
            TechnicalAnalysisRequest,
        )

        req = TechnicalAnalysisRequest(symbol="GOOG")
        assert req.timeframe == "1D"
        assert "sma" in req.indicators

    def test_sentiment_request_defaults(self):
        from src.api.routes.analysis import (
            SentimentAnalysisRequest,
        )

        req = SentimentAnalysisRequest(symbol="NVDA")
        assert req.include_social
        assert req.include_news

    def test_deep_request_defaults(self):
        from src.api.routes.analysis import (
            DeepAnalysisRequest,
        )

        req = DeepAnalysisRequest(symbol="TSLA")
        assert not req.force_refresh

    def test_stream_request_defaults(self):
        from src.api.routes.analysis import (
            StreamAnalysisRequest,
        )

        req = StreamAnalysisRequest(prompt="test")
        assert req.max_tokens == 2000
        assert req.temperature == 0.7

    def test_concept_explanation_request(self):
        from src.api.routes.analysis import (
            ConceptExplanationRequest,
        )

        req = ConceptExplanationRequest(concept="P/E")
        assert not req.refresh
        assert req.context is None

    def test_compare_request(self):
        from src.api.routes.analysis import (
            CompareStocksRequest,
        )

        req = CompareStocksRequest(symbols=["AAPL", "MSFT"])
        assert "price" in req.metrics

    def test_committee_request_defaults(self):
        from src.api.routes.analysis import (
            CommitteeDebateRequest,
        )

        req = CommitteeDebateRequest(symbol="AAPL")
        assert req.action == "evaluate"
        assert req.context is None

    def test_screen_request_defaults(self):
        from src.api.routes.analysis import (
            StockScreenRequest,
        )

        req = StockScreenRequest()
        assert req.limit == 50
