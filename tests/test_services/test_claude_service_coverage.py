"""
Batch 4e – claude_service.py coverage tests.

Targets the 158 missed statements (47% → ~85%+).
Missing lines: 38-39, 108, 197, 212-213, 222-252, 256-259, 271-320, 324-329,
345-351, 534-539, 543, 551, 560-562, 587-689, 705, 726-737, 753-759, 778-799,
820-839, 858-867, 886-895, 919-931, 950-970, 987-996, 1014-1024, 1047-1062,
1085-1088, 1102-1103.
"""

import time
from datetime import UTC, datetime, timedelta
from unittest.mock import MagicMock, patch

# ---------------------------------------------------------------------------
# ClaudeResponseCache
# ---------------------------------------------------------------------------


class TestClaudeResponseCache:
    """Test the LRU cache with TTL."""

    def _make_cache(self, **kw):
        from src.services.claude_service import ClaudeResponseCache

        return ClaudeResponseCache(**kw)

    def test_set_and_get(self):
        c = self._make_cache(max_size=10, default_ttl=60)
        c.set("type1", "prompt1", {"answer": "hello"})
        assert c.get("type1", "prompt1") == {"answer": "hello"}

    def test_get_miss(self):
        c = self._make_cache()
        assert c.get("x", "y") is None

    def test_expired_entry_returns_none(self):
        c = self._make_cache(default_ttl=0)
        c.set("t", "p", "value", ttl=0)
        # Force expiry
        time.sleep(0.01)
        assert c.get("t", "p") is None

    def test_eviction_on_max_size(self):
        c = self._make_cache(max_size=2, default_ttl=300)
        c.set("t", "p1", "v1")
        c.set("t", "p2", "v2")
        c.set("t", "p3", "v3")
        assert c.stats["size"] == 2

    def test_overwrite_existing_key(self):
        c = self._make_cache()
        c.set("t", "p", "old")
        c.set("t", "p", "new")
        assert c.get("t", "p") == "new"

    def test_clear(self):
        c = self._make_cache()
        c.set("t", "p", "v")
        c.clear()
        assert c.get("t", "p") is None

    def test_stats(self):
        c = self._make_cache()
        c.set("t", "p", "v")
        c.get("t", "p")  # hit
        c.get("t", "miss")  # miss
        s = c.stats
        assert s["hits"] == 1
        assert s["misses"] == 1
        assert s["size"] == 1
        assert "hit_rate" in s

    def test_stats_empty(self):
        c = self._make_cache()
        s = c.stats
        assert s["hits"] == 0
        assert s["hit_rate"] == "0.0%"

    def test_make_key_deterministic(self):
        c = self._make_cache()
        k1 = c._make_key("type", "prompt")
        k2 = c._make_key("type", "prompt")
        assert k1 == k2


# ---------------------------------------------------------------------------
# RateLimiter
# ---------------------------------------------------------------------------


class TestRateLimiter:
    """Test rate limiter with exponential backoff."""

    def _make_limiter(self, **kw):
        from src.services.claude_service import RateLimiter

        rl = RateLimiter(**kw)
        # Force in-memory mode for unit tests (no Redis dependency)
        rl._get_redis = lambda: None
        return rl

    def test_initial_request_allowed(self):
        rl = self._make_limiter()
        ok, msg = rl.can_make_request()
        assert ok is True

    def test_record_request_and_tokens(self):
        rl = self._make_limiter(tokens_per_day=100)
        rl.record_request(50, 0.01)
        assert rl._daily_tokens == 50

    def test_daily_cost_limit(self):
        rl = self._make_limiter(max_daily_cost=0.01)
        rl._daily_cost = 0.02
        ok, msg = rl.can_make_request()
        assert ok is False
        assert "cost limit" in msg.lower()

    def test_daily_token_limit(self):
        rl = self._make_limiter(tokens_per_day=10)
        rl._daily_tokens = 20
        ok, msg = rl.can_make_request()
        assert ok is False
        assert "token limit" in msg.lower()

    def test_requests_per_minute_limit(self):
        rl = self._make_limiter(requests_per_minute=2)
        rl._request_times = [time.time(), time.time()]
        ok, msg = rl.can_make_request()
        assert ok is False
        assert "rate limit" in msg.lower()

    def test_daily_reset(self):
        rl = self._make_limiter()
        rl._day_start = (datetime.now(UTC) - timedelta(days=2)).date()
        rl._daily_tokens = 999999
        rl._daily_cost = 999.0
        ok, _ = rl.can_make_request()
        assert ok is True
        assert rl._daily_tokens == 0

    def test_backoff_trigger_and_check(self):
        rl = self._make_limiter()
        rl._trigger_backoff("test")
        assert rl._consecutive_limit_hits == 1
        in_backoff, msg = rl._check_backoff()
        assert in_backoff is True

    def test_backoff_expires(self):
        rl = self._make_limiter()
        rl._backoff_until = datetime.now(UTC) - timedelta(seconds=1)
        in_backoff, _ = rl._check_backoff()
        assert in_backoff is False

    def test_calculate_backoff_capped(self):
        rl = self._make_limiter()
        rl._consecutive_limit_hits = 100
        val = rl._calculate_backoff()
        assert val <= rl._max_backoff_seconds

    def test_record_success_decrements(self):
        rl = self._make_limiter()
        rl._consecutive_limit_hits = 3
        rl.record_success()
        assert rl._consecutive_limit_hits == 2

    def test_record_success_floor_zero(self):
        rl = self._make_limiter()
        rl._consecutive_limit_hits = 0
        rl.record_success()
        assert rl._consecutive_limit_hits == 0

    def test_get_time_until_reset(self):
        rl = self._make_limiter()
        info = rl.get_time_until_reset()
        assert "seconds_to_daily_reset" in info
        assert "daily_tokens_remaining" in info
        assert "backoff_active" in info

    def test_get_time_until_reset_with_active_backoff(self):
        rl = self._make_limiter()
        rl._backoff_until = datetime.now(UTC) + timedelta(seconds=30)
        info = rl.get_time_until_reset()
        assert info["backoff_active"] is True
        assert info["backoff_seconds_remaining"] > 0

    def test_stats_property(self):
        rl = self._make_limiter()
        rl.record_request(100, 0.05)
        s = rl.stats
        assert s["daily_tokens_used"] == 100
        assert "daily_cost" in s

    def test_stats_with_backoff(self):
        rl = self._make_limiter()
        rl._backoff_until = datetime.now(UTC) + timedelta(seconds=10)
        s = rl.stats
        assert s["backoff_active"] is True

    def test_wait_if_needed_immediate_allow(self):
        rl = self._make_limiter()
        ok, msg = rl.wait_if_needed(max_wait_seconds=1)
        assert ok is True

    def test_wait_if_needed_daily_limit_returns_immediately(self):
        rl = self._make_limiter(max_daily_cost=0.01)
        rl._daily_cost = 1.0
        ok, msg = rl.wait_if_needed(max_wait_seconds=1)
        assert ok is False
        assert "resets in" in msg.lower()

    def test_wait_if_needed_max_time_exceeded(self):
        rl = self._make_limiter(requests_per_minute=0)
        # With 0 requests per minute, every request is denied
        # This should timeout quickly
        ok, msg = rl.wait_if_needed(max_wait_seconds=0)
        assert ok is False

    def test_can_make_request_checks_backoff_first(self):
        rl = self._make_limiter()
        rl._backoff_until = datetime.now(UTC) + timedelta(seconds=60)
        ok, msg = rl.can_make_request()
        assert ok is False
        assert "backoff" in msg.lower()


# ---------------------------------------------------------------------------
# ClaudeService
# ---------------------------------------------------------------------------


class TestClaudeService:
    """Test the main ClaudeService class."""

    def _make_service(self, api_key="test-key", configured=True, **kw):
        with patch.dict("os.environ", {"ANTHROPIC_API_KEY": api_key}):
            with patch("src.services.claude_service.ANTHROPIC_AVAILABLE", configured):
                if configured:
                    with patch("src.services.claude_service.anthropic") as mock_anth:
                        mock_anth.Anthropic.return_value = MagicMock()
                        from src.services.claude_service import ClaudeService

                        svc = ClaudeService(api_key=api_key, **kw)
                        # Force in-memory mode for unit tests
                        svc._rate_limiter._get_redis = lambda: None
                        return svc
                else:
                    from src.services.claude_service import ClaudeService

                    svc = ClaudeService(api_key=api_key, **kw)
                    svc._rate_limiter._get_redis = lambda: None
                    return svc

    def test_not_configured_without_anthropic(self):
        with patch("src.services.claude_service.ANTHROPIC_AVAILABLE", False):
            from src.services.claude_service import ClaudeService

            svc = ClaudeService(api_key=None)
            assert svc.is_available() is False

    def test_not_configured_without_key(self):
        with patch("src.services.claude_service.ANTHROPIC_AVAILABLE", True):
            with patch("src.services.claude_service.anthropic") as mock_anth:
                mock_anth.Anthropic.side_effect = Exception("bad key")
                from src.services.claude_service import ClaudeService

                svc = ClaudeService(api_key="bad")
                assert svc.is_configured() is False

    def test_is_available_true(self):
        svc = self._make_service(configured=True)
        # is_available checks ANTHROPIC_AVAILABLE module-level var
        with patch("src.services.claude_service.ANTHROPIC_AVAILABLE", True):
            assert svc.is_available() is True

    def test_get_usage_stats(self):
        svc = self._make_service()
        stats = svc.get_usage_stats()
        assert "total_tokens_used" in stats
        assert "cache_stats" in stats

    def test_estimate_cost(self):
        svc = self._make_service()
        cost = svc._estimate_cost(1000, 500)
        assert cost > 0

    def test_get_default_ttl(self):
        from src.services.claude_service import AnalysisType

        svc = self._make_service()
        ttl = svc._get_default_ttl(AnalysisType.NEWS_SUMMARY)
        assert ttl == 1800
        ttl2 = svc._get_default_ttl(AnalysisType.STRATEGY_DESCRIPTION)
        assert ttl2 == 86400

    def test_call_claude_not_configured(self):
        svc = self._make_service(configured=False)
        from src.services.claude_service import AnalysisType

        resp = svc._call_claude("sys", "usr", AnalysisType.NEWS_SUMMARY)
        assert resp.success is False
        assert "not configured" in resp.error.lower()

    def test_call_claude_cache_hit(self):
        from src.services.claude_service import AnalysisType

        svc = self._make_service()
        # Pre-populate cache
        svc._cache.set(
            AnalysisType.NEWS_SUMMARY.value,
            "sys:usr",
            {"content": "cached answer", "metadata": {}},
        )
        resp = svc._call_claude("sys", "usr", AnalysisType.NEWS_SUMMARY)
        assert resp.success is True
        assert resp.cached is True
        assert resp.content == "cached answer"

    def test_call_claude_rate_limited(self):
        from src.services.claude_service import AnalysisType

        svc = self._make_service()
        svc._cache.clear()
        svc._rate_limiter._daily_cost = 999
        svc._rate_limiter.max_daily_cost = 0.01
        resp = svc._call_claude("sys", "usr", AnalysisType.NEWS_SUMMARY, use_cache=False)
        assert resp.success is False
        assert "rate limit" in resp.error.lower() or "resets in" in resp.error.lower()

    def test_call_claude_success(self):
        from src.services.claude_service import AnalysisType

        svc = self._make_service()
        svc._cache.clear()

        mock_resp = MagicMock()
        mock_resp.content = [MagicMock(text="AI response")]
        mock_resp.usage.input_tokens = 100
        mock_resp.usage.output_tokens = 50

        with patch.object(svc, "_make_api_call_with_timeout", return_value=mock_resp):
            with patch.object(svc._rate_limiter, "wait_if_needed", return_value=(True, "Ready")):
                resp = svc._call_claude("sys", "usr", AnalysisType.STOCK_RESEARCH, use_cache=False)
                assert resp.success is True
                assert resp.content == "AI response"
                assert resp.tokens_used == 150

    def test_call_claude_api_error(self):
        from src.services.claude_service import AnalysisType

        svc = self._make_service()
        svc._cache.clear()

        # Mock anthropic.APIError
        api_error_cls = type("APIError", (Exception,), {})
        with patch("src.services.claude_service.anthropic") as mock_anth:
            mock_anth.APIError = api_error_cls
            with patch.object(
                svc, "_make_api_call_with_timeout", side_effect=api_error_cls("fail")
            ):
                with patch.object(
                    svc._rate_limiter, "wait_if_needed", return_value=(True, "Ready")
                ):
                    resp = svc._call_claude(
                        "sys", "usr", AnalysisType.NEWS_SUMMARY, use_cache=False
                    )
                    assert resp.success is False

    def test_call_claude_timeout(self):
        from src.services.claude_service import AnalysisType

        svc = self._make_service()
        svc._cache.clear()

        with patch.object(svc, "_make_api_call_with_timeout", side_effect=TimeoutError("timeout")):
            with patch.object(svc._rate_limiter, "wait_if_needed", return_value=(True, "Ready")):
                resp = svc._call_claude("sys", "usr", AnalysisType.NEWS_SUMMARY, use_cache=False)
                assert resp.success is False
                assert "timed out" in resp.error.lower()

    def test_call_claude_generic_exception(self):
        from src.services.claude_service import AnalysisType

        svc = self._make_service()
        svc._cache.clear()

        with patch.object(svc, "_make_api_call_with_timeout", side_effect=RuntimeError("boom")):
            with patch.object(svc._rate_limiter, "wait_if_needed", return_value=(True, "Ready")):
                resp = svc._call_claude("sys", "usr", AnalysisType.NEWS_SUMMARY, use_cache=False)
                assert resp.success is False

    # --- Public API methods ---

    def test_interpret_investment_goal(self):
        from src.services.claude_service import AnalysisType

        svc = self._make_service()
        with patch.object(svc, "_call_claude", return_value=MagicMock(success=True)) as m:
            svc.interpret_investment_goal("I want to retire in 20 years")
            m.assert_called_once()
            assert m.call_args[0][2] == AnalysisType.GOAL_INTERPRETATION

    def test_summarize_news(self):
        svc = self._make_service()
        articles = [{"title": "Test", "body": "Content", "source": "Reuters", "date": "2024-01-01"}]
        with patch.object(svc, "_call_claude", return_value=MagicMock(success=True)) as m:
            svc.summarize_news(articles, focus="portfolio")
            m.assert_called_once()

    def test_explain_portfolio(self):
        svc = self._make_service()
        with patch.object(svc, "_call_claude", return_value=MagicMock(success=True)) as m:
            svc.explain_portfolio(
                {"AAPL": 30.0, "MSFT": 20.0},
                {"AAPL": {"name": "Apple"}},
                {"risk_tolerance": 7},
            )
            m.assert_called_once()

    def test_describe_strategy(self):
        svc = self._make_service()
        with patch.object(svc, "_call_claude", return_value=MagicMock(success=True)) as m:
            svc.describe_strategy("Momentum", {"lookback": 20})
            m.assert_called_once()

    def test_generate_market_commentary(self):
        svc = self._make_service()
        with patch.object(svc, "_call_claude", return_value=MagicMock(success=True)) as m:
            svc.generate_market_commentary({"SPY": 520}, date="Jan 1, 2024")
            m.assert_called_once()

    def test_explain_risks(self):
        svc = self._make_service()
        with patch.object(svc, "_call_claude", return_value=MagicMock(success=True)) as m:
            svc.explain_risks({"AAPL": 50}, {"sharpe": 1.2}, "volatile")
            m.assert_called_once()

    def test_analyze_social_trends(self):
        svc = self._make_service()
        posts = [{"content": "AAPL to the moon", "score": 100}]
        with patch.object(svc, "_call_claude", return_value=MagicMock(success=True)) as m:
            svc.analyze_social_trends(posts, source="twitter")
            m.assert_called_once()

    def test_analyze_sentiment(self):
        svc = self._make_service()
        with patch.object(svc, "_call_claude", return_value=MagicMock(success=True)) as m:
            svc.analyze_sentiment("Market is crashing!", context="news")
            m.assert_called_once()

    def test_research_stock(self):
        svc = self._make_service()
        with patch.object(svc, "_call_claude", return_value=MagicMock(success=True)) as m:
            svc.research_stock("AAPL", context={"pe_ratio": 25})
            m.assert_called_once()

    def test_research_stock_no_context(self):
        svc = self._make_service()
        with patch.object(svc, "_call_claude", return_value=MagicMock(success=True)) as m:
            svc.research_stock("MSFT")
            m.assert_called_once()

    def test_chat(self):
        svc = self._make_service()
        with patch.object(svc, "_call_claude", return_value=MagicMock(success=True)) as m:
            svc.chat("What is a good ETF?", context="user is conservative")
            m.assert_called_once()

    def test_chat_no_context(self):
        svc = self._make_service()
        with patch.object(svc, "_call_claude", return_value=MagicMock(success=True)) as m:
            svc.chat("What is an ETF?")
            m.assert_called_once()


# ---------------------------------------------------------------------------
# Module-level helpers
# ---------------------------------------------------------------------------


class TestModuleFunctions:
    def test_get_claude_service_singleton(self):
        import src.services.claude_service as mod

        old = mod._claude_service
        try:
            mod._claude_service = None
            with patch("src.services.claude_service.ANTHROPIC_AVAILABLE", False):
                svc1 = mod.get_claude_service()
                svc2 = mod.get_claude_service()
                assert svc1 is svc2
        finally:
            mod._claude_service = old

    def test_configure_claude_api(self):
        import src.services.claude_service as mod

        old = mod._claude_service
        try:
            with patch("src.services.claude_service.ANTHROPIC_AVAILABLE", False):
                result = mod.configure_claude_api("test-key")
                assert result is False  # ANTHROPIC_AVAILABLE is False
        finally:
            mod._claude_service = old


# ---------------------------------------------------------------------------
# AnalysisType & ClaudeResponse dataclass
# ---------------------------------------------------------------------------


class TestDataclasses:
    def test_analysis_type_values(self):
        from src.services.claude_service import AnalysisType

        assert AnalysisType.NEWS_SUMMARY.value == "news_summary"
        assert AnalysisType.STOCK_RESEARCH.value == "stock_research"

    def test_claude_response_fields(self):
        from src.services.claude_service import AnalysisType, ClaudeResponse

        r = ClaudeResponse(
            success=True,
            content="test",
            analysis_type=AnalysisType.NEWS_SUMMARY,
            tokens_used=100,
            model="claude-3",
            cached=True,
        )
        assert r.success is True
        assert r.cached is True
        assert r.error is None
