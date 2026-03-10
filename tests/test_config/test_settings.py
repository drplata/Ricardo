"""Tests for src/config/settings – Config class attributes."""

from __future__ import annotations

from src.config.settings import Config


class TestConfigDefaults:
    def test_environment(self):
        assert isinstance(Config.ENVIRONMENT, str)

    def test_debug_is_bool(self):
        assert isinstance(Config.DEBUG, bool)

    def test_wacc(self):
        assert Config.DEFAULT_WACC == 0.10

    def test_growth_rate(self):
        assert Config.DEFAULT_GROWTH_RATE == 0.05

    def test_max_tickers(self):
        assert Config.MAX_TICKERS == 10

    def test_jwt_secret_exists(self):
        assert isinstance(Config.JWT_SECRET_KEY, str)
        # In CI/test env JWT_SECRET_KEY may be empty; just verify it's a string

    def test_database_url(self):
        assert isinstance(Config.DATABASE_URL, str)

    def test_log_level(self):
        assert Config.LOG_LEVEL in ("DEBUG", "INFO", "WARNING", "ERROR")

    def test_claude_model(self):
        assert isinstance(Config.CLAUDE_MODEL, str)

    def test_gemini_model(self):
        assert isinstance(Config.GEMINI_MODEL, str)

    def test_gemini_timeout(self):
        assert isinstance(Config.GEMINI_TIMEOUT, int)
        assert Config.GEMINI_TIMEOUT > 0

    def test_llm_provider_priority(self):
        assert isinstance(Config.LLM_PROVIDER_PRIORITY, str)
        # Should contain at least one provider
        assert len(Config.LLM_PROVIDER_PRIORITY) > 0

    def test_polygon_api_key_is_str(self):
        assert isinstance(Config.POLYGON_API_KEY, str)

    def test_tiingo_api_token_is_str(self):
        assert isinstance(Config.TIINGO_API_TOKEN, str)

    def test_live_trading_is_bool(self):
        assert isinstance(Config.LIVE_TRADING_ENABLED, bool)

    def test_compliance_mode(self):
        assert Config.COMPLIANCE_MODE in ("standard", "strict")

    def test_audit_retention(self):
        assert Config.AUDIT_LOG_RETENTION_DAYS >= 365  # at least 1 year

    def test_smtp_port(self):
        assert isinstance(Config.SMTP_PORT, int)
        assert Config.SMTP_PORT > 0

    def test_llm_cache_ttl(self):
        assert Config.LLM_CACHE_DEFAULT_TTL > 0

    def test_circuit_breaker_threshold(self):
        assert Config.LLM_CIRCUIT_BREAKER_THRESHOLD > 0
