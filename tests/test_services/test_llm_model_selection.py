"""
Comprehensive tests for the LLM model selection feature.

Covers:
- AVAILABLE_MODELS dict structure validation
- GET /admin/ai/available-models endpoint
- AIProviderConfigUpdate schema with model fields
- _get_model_overrides defaults when no DB config
- _get_model_overrides reads from app-scope config
- _get_model_overrides reads from user-scope config (overrides app)
- _call_gemini with and without model override (saves/restores original)
- _call_claude with model override (uses MODEL class attribute)
- _call_grok with model override
- Model override survives exceptions (restored in finally)
- analyze() integrates model overrides through the full chain
- Migration file structure validation
- AIProviderConfig ORM model has model columns
"""

import importlib
import os
from contextlib import contextmanager
from unittest.mock import MagicMock, patch

import pytest

from src.database.ai_models import AIProvider, AIProviderConfig

# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

MODULE = "src.services.unified_ai_service"


def _make_settings(**overrides):
    """Return a mock Settings object with sensible defaults."""
    cfg = MagicMock()
    cfg.LLM_CIRCUIT_BREAKER_THRESHOLD = 3
    cfg.LLM_CIRCUIT_BREAKER_RESET_SECONDS = 60

    s = MagicMock()
    s._config = cfg
    s.llm_provider_priority = ["gemini", "claude", "grok"]
    s.llm_cache_enabled = False
    s.llm_cache_default_ttl = 86400
    s.ai_fallback_enabled = True
    s.ai_response_storage_enabled = False
    s.gemini_model = "gemini-2.0-flash"
    s.claude_model = "claude-sonnet-4-20250514"
    s.grok_model = "grok-2-latest"

    for k, v in overrides.items():
        setattr(s, k, v)
    return s


@contextmanager
def _mock_db_session(mock_db=None):
    """Yield a mock DB session matching get_db_session() context manager."""
    db = mock_db or MagicMock()
    yield db


def _build_service(**settings_overrides):
    """Construct a UnifiedAIService with mocked settings."""
    from src.services.unified_ai_service import UnifiedAIService

    with patch(f"{MODULE}.get_settings", return_value=_make_settings(**settings_overrides)):
        return UnifiedAIService()


# ===========================================================================
# 1. AVAILABLE_MODELS dict structure validation
# ===========================================================================


class TestAvailableModelsDict:
    """Validate the curated AVAILABLE_MODELS structure in admin.py."""

    def test_available_models_has_all_providers(self):
        from src.api.routes.admin import AVAILABLE_MODELS

        assert "gemini" in AVAILABLE_MODELS
        assert "claude" in AVAILABLE_MODELS
        assert "grok" in AVAILABLE_MODELS

    def test_available_models_only_three_providers(self):
        from src.api.routes.admin import AVAILABLE_MODELS

        assert set(AVAILABLE_MODELS.keys()) == {"gemini", "claude", "grok"}

    def test_each_provider_has_non_empty_list(self):
        from src.api.routes.admin import AVAILABLE_MODELS

        for provider, models in AVAILABLE_MODELS.items():
            assert isinstance(models, list), f"{provider} models should be a list"
            assert len(models) >= 1, f"{provider} should have at least one model"

    def test_each_model_has_id_and_label(self):
        from src.api.routes.admin import AVAILABLE_MODELS

        for provider, models in AVAILABLE_MODELS.items():
            for model in models:
                assert "id" in model, f"Model in {provider} missing 'id'"
                assert "label" in model, f"Model in {provider} missing 'label'"
                assert isinstance(model["id"], str)
                assert isinstance(model["label"], str)
                assert len(model["id"]) > 0
                assert len(model["label"]) > 0

    def test_model_ids_are_unique_per_provider(self):
        from src.api.routes.admin import AVAILABLE_MODELS

        for provider, models in AVAILABLE_MODELS.items():
            ids = [m["id"] for m in models]
            assert len(ids) == len(set(ids)), f"Duplicate model IDs in {provider}"

    def test_gemini_default_model_present(self):
        from src.api.routes.admin import AVAILABLE_MODELS

        ids = [m["id"] for m in AVAILABLE_MODELS["gemini"]]
        assert "gemini-2.0-flash" in ids

    def test_claude_default_model_present(self):
        from src.api.routes.admin import AVAILABLE_MODELS

        ids = [m["id"] for m in AVAILABLE_MODELS["claude"]]
        assert "claude-sonnet-4-20250514" in ids

    def test_grok_default_model_present(self):
        from src.api.routes.admin import AVAILABLE_MODELS

        ids = [m["id"] for m in AVAILABLE_MODELS["grok"]]
        assert "grok-2-latest" in ids


# ===========================================================================
# 2. AIProviderConfigUpdate schema validation
# ===========================================================================


class TestAIProviderConfigUpdateSchema:
    """Validate that the Pydantic schema accepts model fields."""

    def test_schema_accepts_all_model_fields(self):
        from src.api.routes.admin import AIProviderConfigUpdate

        data = AIProviderConfigUpdate(
            primary_provider="gemini",
            fallback_provider="claude",
            gemini_model="gemini-2.5-pro-preview-05-06",
            claude_model="claude-haiku-4-20250514",
            grok_model="grok-3-fast-latest",
        )
        assert data.gemini_model == "gemini-2.5-pro-preview-05-06"
        assert data.claude_model == "claude-haiku-4-20250514"
        assert data.grok_model == "grok-3-fast-latest"

    def test_schema_defaults_model_fields_to_none(self):
        from src.api.routes.admin import AIProviderConfigUpdate

        data = AIProviderConfigUpdate(primary_provider="gemini")
        assert data.gemini_model is None
        assert data.claude_model is None
        assert data.grok_model is None

    def test_schema_allows_partial_model_fields(self):
        from src.api.routes.admin import AIProviderConfigUpdate

        data = AIProviderConfigUpdate(
            primary_provider="claude",
            claude_model="claude-3-5-haiku-20241022",
        )
        assert data.claude_model == "claude-3-5-haiku-20241022"
        assert data.gemini_model is None
        assert data.grok_model is None

    def test_schema_enforces_max_length(self):
        from pydantic import ValidationError

        from src.api.routes.admin import AIProviderConfigUpdate

        with pytest.raises(ValidationError):
            AIProviderConfigUpdate(
                primary_provider="gemini",
                gemini_model="x" * 101,  # exceeds max_length=100
            )


# ===========================================================================
# 3. _get_model_overrides
# ===========================================================================


class TestGetModelOverrides:
    """Tests for UnifiedAIService._get_model_overrides."""

    def test_returns_all_none_when_no_db_config(self):
        """With no AIProviderConfig rows in DB, all overrides should be None."""
        svc = _build_service()
        mock_db = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = None

        with patch(f"{MODULE}.get_db_session", return_value=_mock_db_session(mock_db)):
            overrides = svc._get_model_overrides(user_id=None)

        assert overrides[AIProvider.GEMINI] is None
        assert overrides[AIProvider.CLAUDE] is None
        assert overrides[AIProvider.GROK] is None

    def test_returns_all_none_on_db_exception(self):
        """If DB query fails, return defaults (all None) gracefully."""
        svc = _build_service()

        with patch(f"{MODULE}.get_db_session", side_effect=Exception("DB unavailable")):
            overrides = svc._get_model_overrides(user_id=42)

        assert overrides == {
            AIProvider.GEMINI: None,
            AIProvider.CLAUDE: None,
            AIProvider.GROK: None,
        }

    def test_reads_app_scope_config(self):
        """When app-scope config has model overrides, they are returned."""
        svc = _build_service()
        mock_db = MagicMock()

        # No user config
        user_query = MagicMock()
        user_query.first.return_value = None

        # App config with overrides
        app_config = MagicMock()
        app_config.gemini_model = "gemini-2.5-pro-preview-05-06"
        app_config.claude_model = "claude-haiku-4-20250514"
        app_config.grok_model = None

        app_query = MagicMock()
        app_query.first.return_value = app_config

        def filter_side_effect(*args, **kwargs):
            # Detect whether we're filtering by user_id or scope
            # The first call with user_id returns user_query,
            # the second call with scope returns app_query
            filter_mock = MagicMock()
            filter_mock.first = MagicMock(return_value=None)
            return filter_mock

        # Wire up: first .filter() for user -> None, second .filter() for app -> app_config
        call_count = {"n": 0}

        def smart_filter(*args, **kwargs):
            call_count["n"] += 1
            if call_count["n"] == 1:
                return user_query
            return app_query

        mock_db.query.return_value.filter = smart_filter

        with patch(f"{MODULE}.get_db_session", return_value=_mock_db_session(mock_db)):
            overrides = svc._get_model_overrides(user_id=99)

        assert overrides[AIProvider.GEMINI] == "gemini-2.5-pro-preview-05-06"
        assert overrides[AIProvider.CLAUDE] == "claude-haiku-4-20250514"
        assert overrides[AIProvider.GROK] is None

    def test_user_scope_overrides_app_scope(self):
        """When user-specific config exists, it is returned instead of app config."""
        svc = _build_service()
        mock_db = MagicMock()

        user_config = MagicMock()
        user_config.gemini_model = "gemini-2.0-flash-lite"
        user_config.claude_model = None
        user_config.grok_model = "grok-3-mini-latest"

        # The first filter call (user_id match) returns the user config
        mock_db.query.return_value.filter.return_value.first.return_value = user_config

        with patch(f"{MODULE}.get_db_session", return_value=_mock_db_session(mock_db)):
            overrides = svc._get_model_overrides(user_id=42)

        assert overrides[AIProvider.GEMINI] == "gemini-2.0-flash-lite"
        assert overrides[AIProvider.CLAUDE] is None
        assert overrides[AIProvider.GROK] == "grok-3-mini-latest"

    def test_no_user_id_skips_user_query(self):
        """When user_id is None, it should only query app-scope config."""
        svc = _build_service()
        mock_db = MagicMock()

        app_config = MagicMock()
        app_config.gemini_model = "gemini-2.5-flash-preview-05-20"
        app_config.claude_model = None
        app_config.grok_model = None

        mock_db.query.return_value.filter.return_value.first.return_value = app_config

        with patch(f"{MODULE}.get_db_session", return_value=_mock_db_session(mock_db)):
            overrides = svc._get_model_overrides(user_id=None)

        # Should have the app config values
        assert overrides[AIProvider.GEMINI] == "gemini-2.5-flash-preview-05-20"


# ===========================================================================
# 4. _call_gemini model override
# ===========================================================================


class TestCallGeminiModelOverride:
    """Tests for _call_gemini with and without model override."""

    def test_no_override_uses_default_model(self):
        svc = _build_service()

        fake_service = MagicMock()
        fake_service.enabled = True
        fake_service.model = "gemini-2.0-flash"
        fake_response = MagicMock(success=True, content="test result", usage={"input_tokens": 10})
        fake_service._make_request.return_value = fake_response

        svc._gemini_service = fake_service

        success, content, usage = svc._call_gemini(
            "prompt", "system", 2000, 0.7, model_override=None
        )

        assert success is True
        assert content == "test result"
        # Model should not have been changed
        assert fake_service.model == "gemini-2.0-flash"

    def test_override_swaps_and_restores_model(self):
        svc = _build_service()

        fake_service = MagicMock()
        fake_service.enabled = True
        fake_service.model = "gemini-2.0-flash"

        captured_model = {}

        def capture_request(**kwargs):
            captured_model["during_call"] = fake_service.model
            return MagicMock(success=True, content="ok", usage={})

        fake_service._make_request.side_effect = capture_request
        svc._gemini_service = fake_service

        success, content, usage = svc._call_gemini(
            "prompt", None, 2000, 0.7, model_override="gemini-2.5-pro-preview-05-06"
        )

        assert success is True
        # During the call, model should have been overridden
        assert captured_model["during_call"] == "gemini-2.5-pro-preview-05-06"
        # After the call, model should be restored
        assert fake_service.model == "gemini-2.0-flash"

    def test_gemini_not_available(self):
        svc = _build_service()

        # Patch the @property to return None (setting _gemini_service = None
        # would trigger the lazy-loading property to instantiate a real service).
        with patch.object(
            type(svc), "gemini_service", new_callable=lambda: property(lambda self: None)
        ):
            success, content, usage = svc._call_gemini("prompt", None, 2000, 0.7, None)

        assert success is False
        assert "not available" in content.lower()

    def test_gemini_disabled(self):
        svc = _build_service()
        fake_service = MagicMock()
        fake_service.enabled = False
        svc._gemini_service = fake_service

        success, content, usage = svc._call_gemini("prompt", None, 2000, 0.7, None)

        assert success is False

    def test_override_restored_on_exception(self):
        """Model is restored even when the API call raises an exception."""
        svc = _build_service()

        fake_service = MagicMock()
        fake_service.enabled = True
        fake_service.model = "gemini-2.0-flash"
        fake_service._make_request.side_effect = RuntimeError("API down")
        svc._gemini_service = fake_service

        success, content, usage = svc._call_gemini(
            "prompt", None, 2000, 0.7, model_override="gemini-2.5-flash-preview-05-20"
        )

        assert success is False
        assert "API down" in content
        # Model must be restored
        assert fake_service.model == "gemini-2.0-flash"


# ===========================================================================
# 5. _call_claude model override
# ===========================================================================


class TestCallClaudeModelOverride:
    """Tests for _call_claude with and without model override."""

    def test_no_override_uses_default_model(self):
        svc = _build_service()

        fake_service = MagicMock()
        fake_service.is_configured.return_value = True
        fake_service.MODEL = "claude-sonnet-4-20250514"

        fake_usage = MagicMock(input_tokens=50, output_tokens=100)
        fake_content_block = MagicMock(text="analysis result")
        fake_response = MagicMock(content=[fake_content_block], usage=fake_usage)
        fake_service._make_api_call_with_timeout.return_value = fake_response

        svc._claude_service = fake_service

        success, content, usage = svc._call_claude("prompt", "system", 2000, model_override=None)

        assert success is True
        assert content == "analysis result"
        assert fake_service.MODEL == "claude-sonnet-4-20250514"

    def test_override_swaps_and_restores_model(self):
        svc = _build_service()

        fake_service = MagicMock()
        fake_service.is_configured.return_value = True
        fake_service.MODEL = "claude-sonnet-4-20250514"

        captured_model = {}

        def capture_call(**kwargs):
            captured_model["during_call"] = fake_service.MODEL
            usage = MagicMock(input_tokens=10, output_tokens=20)
            content_block = MagicMock(text="ok")
            return MagicMock(content=[content_block], usage=usage)

        fake_service._make_api_call_with_timeout.side_effect = capture_call
        svc._claude_service = fake_service

        success, content, usage = svc._call_claude(
            "prompt", "system", 2000, model_override="claude-haiku-4-20250514"
        )

        assert success is True
        assert captured_model["during_call"] == "claude-haiku-4-20250514"
        assert fake_service.MODEL == "claude-sonnet-4-20250514"

    def test_claude_not_configured(self):
        svc = _build_service()
        fake_service = MagicMock()
        fake_service.is_configured.return_value = False
        svc._claude_service = fake_service

        success, content, usage = svc._call_claude("prompt", None, 2000, None)

        assert success is False
        assert "not available" in content.lower()

    def test_override_restored_on_exception(self):
        svc = _build_service()

        fake_service = MagicMock()
        fake_service.is_configured.return_value = True
        fake_service.MODEL = "claude-sonnet-4-20250514"
        fake_service._make_api_call_with_timeout.side_effect = RuntimeError("timeout")
        svc._claude_service = fake_service

        success, content, usage = svc._call_claude(
            "prompt", None, 2000, model_override="claude-3-5-haiku-20241022"
        )

        assert success is False
        assert "timeout" in content
        assert fake_service.MODEL == "claude-sonnet-4-20250514"

    def test_claude_service_none(self):
        svc = _build_service()
        svc._claude_service = None

        success, content, usage = svc._call_claude("prompt", None, 2000, None)

        assert success is False


# ===========================================================================
# 6. _call_grok model override
# ===========================================================================


class TestCallGrokModelOverride:
    """Tests for _call_grok with and without model override."""

    def test_no_override_uses_default_model(self):
        svc = _build_service()

        fake_service = MagicMock()
        fake_service.enabled = True
        fake_service.model = "grok-2-latest"
        fake_response = MagicMock(success=True, content="grok result", usage={"total_tokens": 50})
        fake_service._make_request.return_value = fake_response
        svc._grok_service = fake_service

        success, content, usage = svc._call_grok("prompt", None, 2000, 0.7, model_override=None)

        assert success is True
        assert content == "grok result"
        assert fake_service.model == "grok-2-latest"

    def test_override_swaps_and_restores_model(self):
        svc = _build_service()

        fake_service = MagicMock()
        fake_service.enabled = True
        fake_service.model = "grok-2-latest"

        captured_model = {}

        def capture_request(**kwargs):
            captured_model["during_call"] = fake_service.model
            return MagicMock(success=True, content="ok", usage={})

        fake_service._make_request.side_effect = capture_request
        svc._grok_service = fake_service

        success, content, usage = svc._call_grok(
            "prompt", "system", 2000, 0.7, model_override="grok-3-fast-latest"
        )

        assert success is True
        assert captured_model["during_call"] == "grok-3-fast-latest"
        assert fake_service.model == "grok-2-latest"

    def test_override_restored_on_exception(self):
        svc = _build_service()

        fake_service = MagicMock()
        fake_service.enabled = True
        fake_service.model = "grok-2-latest"
        fake_service._make_request.side_effect = ConnectionError("network error")
        svc._grok_service = fake_service

        success, content, usage = svc._call_grok(
            "prompt", None, 2000, 0.7, model_override="grok-3-mini-fast-latest"
        )

        assert success is False
        assert "network error" in content
        assert fake_service.model == "grok-2-latest"

    def test_grok_not_available(self):
        svc = _build_service()
        svc._grok_service = None

        success, content, usage = svc._call_grok("prompt", None, 2000, 0.7, None)

        assert success is False

    def test_grok_disabled(self):
        svc = _build_service()
        fake_service = MagicMock()
        fake_service.enabled = False
        svc._grok_service = fake_service

        success, content, usage = svc._call_grok("prompt", None, 2000, 0.7, None)

        assert success is False


# ===========================================================================
# 7. _call_provider dispatch with model_override
# ===========================================================================


class TestCallProviderDispatch:
    """Tests for _call_provider routing model_override to the correct sub-method."""

    def test_dispatches_to_gemini(self):
        svc = _build_service()

        fake_service = MagicMock()
        fake_service.enabled = True
        fake_service.model = "gemini-2.0-flash"
        fake_service._make_request.return_value = MagicMock(
            success=True, content="gemini response", usage={}
        )
        svc._gemini_service = fake_service

        success, content, _ = svc._call_provider(
            AIProvider.GEMINI, "test", model_override="gemini-2.5-pro-preview-05-06"
        )
        assert success is True

    def test_dispatches_to_claude(self):
        svc = _build_service()

        fake_service = MagicMock()
        fake_service.is_configured.return_value = True
        fake_service.MODEL = "claude-sonnet-4-20250514"
        usage = MagicMock(input_tokens=5, output_tokens=10)
        content_block = MagicMock(text="claude response")
        fake_service._make_api_call_with_timeout.return_value = MagicMock(
            content=[content_block], usage=usage
        )
        svc._claude_service = fake_service

        success, content, _ = svc._call_provider(
            AIProvider.CLAUDE, "test", model_override="claude-haiku-4-20250514"
        )
        assert success is True

    def test_dispatches_to_grok(self):
        svc = _build_service()

        fake_service = MagicMock()
        fake_service.enabled = True
        fake_service.model = "grok-2-latest"
        fake_service._make_request.return_value = MagicMock(
            success=True, content="grok response", usage={}
        )
        svc._grok_service = fake_service

        success, content, _ = svc._call_provider(
            AIProvider.GROK, "test", model_override="grok-3-mini-latest"
        )
        assert success is True

    def test_unknown_provider_returns_error(self):
        svc = _build_service()
        # Create a mock provider that isn't gemini/claude/grok
        success, content, _ = svc._call_provider("unknown_provider", "test", model_override=None)
        assert success is False
        assert "Unknown" in content or "unknown" in content.lower()


# ===========================================================================
# 8. analyze() integration with model overrides
# ===========================================================================


class TestAnalyzeModelOverrideIntegration:
    """Tests that analyze() reads and passes model overrides through the chain."""

    @pytest.mark.timeout(10)
    def test_analyze_passes_model_overrides_to_try_provider(self):
        """analyze() should call _get_model_overrides and pass results to _try_provider."""
        svc = _build_service(llm_cache_enabled=False)

        # Mock _get_provider_chain
        with (
            patch.object(svc, "_get_provider_chain", return_value=[AIProvider.GEMINI]),
            patch.object(
                svc,
                "_get_model_overrides",
                return_value={
                    AIProvider.GEMINI: "gemini-2.5-pro-preview-05-06",
                    AIProvider.CLAUDE: None,
                    AIProvider.GROK: None,
                },
            ) as mock_overrides,
            patch.object(
                svc,
                "_try_provider",
                return_value=MagicMock(
                    success=True,
                    content="result",
                    provider=AIProvider.GEMINI,
                    model="gemini-2.5-pro-preview-05-06",
                    error=None,
                    was_fallback=False,
                    latency_ms=100,
                    input_tokens=10,
                    output_tokens=20,
                    total_tokens=30,
                    estimated_cost_usd=0.001,
                    parsed=None,
                ),
            ) as mock_try,
        ):
            from src.database.ai_models import AIRequestType

            svc.analyze(
                prompt="Analyze AAPL",
                request_type=AIRequestType.ANALYSIS,
                user_id=42,
                store_response=False,
            )

            mock_overrides.assert_called_once_with(42)
            # Verify _try_provider was called with model_override
            mock_try.assert_called_once()
            call_kwargs = mock_try.call_args
            assert call_kwargs.kwargs.get("model_override") == "gemini-2.5-pro-preview-05-06"

    @pytest.mark.timeout(10)
    def test_analyze_passes_none_override_when_no_config(self):
        """When no model override is configured, None should be passed."""
        svc = _build_service(llm_cache_enabled=False)

        with (
            patch.object(svc, "_get_provider_chain", return_value=[AIProvider.CLAUDE]),
            patch.object(
                svc,
                "_get_model_overrides",
                return_value={
                    AIProvider.GEMINI: None,
                    AIProvider.CLAUDE: None,
                    AIProvider.GROK: None,
                },
            ),
            patch.object(
                svc,
                "_try_provider",
                return_value=MagicMock(
                    success=True,
                    content="ok",
                    provider=AIProvider.CLAUDE,
                    model="claude-sonnet-4-20250514",
                    error=None,
                    was_fallback=False,
                    latency_ms=50,
                    input_tokens=5,
                    output_tokens=10,
                    total_tokens=15,
                    estimated_cost_usd=0.0001,
                    parsed=None,
                ),
            ) as mock_try,
        ):
            from src.database.ai_models import AIRequestType

            svc.analyze(
                prompt="test",
                request_type=AIRequestType.ANALYSIS,
                store_response=False,
            )

            call_kwargs = mock_try.call_args
            assert call_kwargs.kwargs.get("model_override") is None


# ===========================================================================
# 9. Migration file structure validation
# ===========================================================================


class TestMigrationFile:
    """Validate migration 037 adds the correct columns."""

    def test_migration_file_exists(self):
        migration_path = os.path.join(
            os.path.dirname(__file__),
            "..",
            "..",
            "migrations",
            "versions",
            "2026_03_28_0003_037_llm_model_selection.py",
        )
        assert os.path.exists(migration_path), "Migration file 037 should exist"

    def test_migration_revision_id(self):
        spec = importlib.util.spec_from_file_location(
            "migration_037",
            os.path.join(
                os.path.dirname(__file__),
                "..",
                "..",
                "migrations",
                "versions",
                "2026_03_28_0003_037_llm_model_selection.py",
            ),
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        assert mod.revision == "037_llm_model_selection"
        assert mod.down_revision == "036_index_constituents_cache"

    def test_migration_has_upgrade_and_downgrade(self):
        spec = importlib.util.spec_from_file_location(
            "migration_037",
            os.path.join(
                os.path.dirname(__file__),
                "..",
                "..",
                "migrations",
                "versions",
                "2026_03_28_0003_037_llm_model_selection.py",
            ),
        )
        mod = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(mod)

        assert callable(mod.upgrade)
        assert callable(mod.downgrade)


# ===========================================================================
# 10. AIProviderConfig ORM model validation
# ===========================================================================


class TestAIProviderConfigModel:
    """Validate the ORM model has the new model columns."""

    def test_model_has_gemini_model_column(self):
        assert hasattr(AIProviderConfig, "gemini_model")

    def test_model_has_claude_model_column(self):
        assert hasattr(AIProviderConfig, "claude_model")

    def test_model_has_grok_model_column(self):
        assert hasattr(AIProviderConfig, "grok_model")

    def test_model_columns_are_nullable(self):
        """Model columns should be nullable (None means use default)."""
        col = AIProviderConfig.__table__.columns["gemini_model"]
        assert col.nullable is True

        col = AIProviderConfig.__table__.columns["claude_model"]
        assert col.nullable is True

        col = AIProviderConfig.__table__.columns["grok_model"]
        assert col.nullable is True

    def test_model_columns_are_string_100(self):
        col = AIProviderConfig.__table__.columns["gemini_model"]
        assert col.type.length == 100

        col = AIProviderConfig.__table__.columns["claude_model"]
        assert col.type.length == 100

        col = AIProviderConfig.__table__.columns["grok_model"]
        assert col.type.length == 100

    def test_table_name(self):
        assert AIProviderConfig.__tablename__ == "ai_provider_config"


# ===========================================================================
# 11. GET /admin/ai/available-models endpoint
# ===========================================================================


class TestAvailableModelsEndpoint:
    """Test the admin endpoint that returns available models."""

    def test_endpoint_returns_models_dict(self):
        """The endpoint should return a JSON body with 'models' key."""
        from src.api.rate_limit import limiter
        from src.api.routes.admin import AVAILABLE_MODELS, get_available_models

        mock_request = MagicMock()
        mock_user = MagicMock()
        mock_user.role = "admin"

        # Disable slowapi so it doesn't check isinstance(request, Request)
        original_enabled = limiter.enabled
        limiter.enabled = False
        try:
            result = get_available_models(request=mock_request, current_user=mock_user)
        finally:
            limiter.enabled = original_enabled

        assert "models" in result
        assert result["models"] is AVAILABLE_MODELS

    def test_endpoint_includes_all_three_providers(self):
        from src.api.rate_limit import limiter
        from src.api.routes.admin import get_available_models

        mock_request = MagicMock()
        mock_user = MagicMock()

        original_enabled = limiter.enabled
        limiter.enabled = False
        try:
            result = get_available_models(request=mock_request, current_user=mock_user)
        finally:
            limiter.enabled = original_enabled

        assert "gemini" in result["models"]
        assert "claude" in result["models"]
        assert "grok" in result["models"]


# ===========================================================================
# 12. PATCH /admin/ai/provider-config saves model fields
# ===========================================================================


class TestUpdateProviderConfigSavesModels:
    """Test that PATCH endpoint persists model fields to DB."""

    def test_update_existing_config_sets_model_fields(self):
        from src.api.rate_limit import limiter
        from src.api.routes.admin import AIProviderConfigUpdate, update_ai_provider_config

        mock_request = MagicMock()
        mock_request.client.host = "127.0.0.1"
        mock_user = MagicMock()
        mock_user.id = 1
        mock_user.username = "admin"
        mock_user.role = "super_admin"

        mock_db = MagicMock()
        existing_config = MagicMock()
        mock_db.query.return_value.filter.return_value.first.return_value = existing_config

        update_data = AIProviderConfigUpdate(
            primary_provider="gemini",
            fallback_provider="claude",
            gemini_model="gemini-2.5-pro-preview-05-06",
            claude_model="claude-haiku-4-20250514",
            grok_model="grok-3-fast-latest",
        )

        original_enabled = limiter.enabled
        limiter.enabled = False
        try:
            with patch("src.api.routes.admin.audit_log"):
                result = update_ai_provider_config(
                    request=mock_request,
                    config=update_data,
                    current_user=mock_user,
                    db=mock_db,
                )
        finally:
            limiter.enabled = original_enabled

        # Verify model fields were set on existing config
        assert existing_config.gemini_model == "gemini-2.5-pro-preview-05-06"
        assert existing_config.claude_model == "claude-haiku-4-20250514"
        assert existing_config.grok_model == "grok-3-fast-latest"
        assert result["message"] == "AI provider configuration updated"

    def test_create_new_config_with_model_fields(self):
        from src.api.rate_limit import limiter
        from src.api.routes.admin import AIProviderConfigUpdate, update_ai_provider_config

        mock_request = MagicMock()
        mock_request.client.host = "127.0.0.1"
        mock_user = MagicMock()
        mock_user.id = 1
        mock_user.username = "admin"

        mock_db = MagicMock()
        # No existing config
        mock_db.query.return_value.filter.return_value.first.return_value = None

        update_data = AIProviderConfigUpdate(
            primary_provider="claude",
            claude_model="claude-3-5-sonnet-20241022",
        )

        original_enabled = limiter.enabled
        limiter.enabled = False
        try:
            with patch("src.api.routes.admin.audit_log"):
                update_ai_provider_config(
                    request=mock_request,
                    config=update_data,
                    current_user=mock_user,
                    db=mock_db,
                )
        finally:
            limiter.enabled = original_enabled

        # Verify db.add was called with a new config object
        mock_db.add.assert_called_once()
        added_config = mock_db.add.call_args[0][0]
        assert added_config.claude_model == "claude-3-5-sonnet-20241022"
        assert added_config.gemini_model is None
        assert added_config.grok_model is None

    def test_update_config_with_null_model_fields(self):
        """Setting model fields to None should clear them (revert to default)."""
        from src.api.rate_limit import limiter
        from src.api.routes.admin import AIProviderConfigUpdate, update_ai_provider_config

        mock_request = MagicMock()
        mock_request.client.host = "127.0.0.1"
        mock_user = MagicMock()
        mock_user.id = 1
        mock_user.username = "admin"

        mock_db = MagicMock()
        existing_config = MagicMock()
        existing_config.gemini_model = "gemini-2.5-pro-preview-05-06"
        mock_db.query.return_value.filter.return_value.first.return_value = existing_config

        update_data = AIProviderConfigUpdate(
            primary_provider="gemini",
            gemini_model=None,
            claude_model=None,
            grok_model=None,
        )

        original_enabled = limiter.enabled
        limiter.enabled = False
        try:
            with patch("src.api.routes.admin.audit_log"):
                update_ai_provider_config(
                    request=mock_request,
                    config=update_data,
                    current_user=mock_user,
                    db=mock_db,
                )
        finally:
            limiter.enabled = original_enabled

        assert existing_config.gemini_model is None
        assert existing_config.claude_model is None
        assert existing_config.grok_model is None


# ===========================================================================
# 13. GET /admin/ai/provider-config includes model fields
# ===========================================================================


class TestGetProviderConfigIncludesModels:
    """Test that GET endpoint includes model fields in response."""

    def test_response_includes_model_fields(self):
        from src.api.rate_limit import limiter
        from src.api.routes.admin import get_ai_provider_config

        mock_request = MagicMock()
        mock_user = MagicMock()

        mock_config = MagicMock()
        mock_config.config_id = 1
        mock_config.scope = "app"
        mock_config.user_id = None
        mock_config.primary_provider = AIProvider.GEMINI
        mock_config.fallback_provider = AIProvider.CLAUDE
        mock_config.fallback_enabled = True
        mock_config.max_tokens = 4000
        mock_config.temperature = 0.7
        mock_config.gemini_model = "gemini-2.5-pro-preview-05-06"
        mock_config.claude_model = "claude-haiku-4-20250514"
        mock_config.grok_model = None
        mock_config.updated_at = None

        mock_db = MagicMock()
        mock_db.query.return_value.all.return_value = [mock_config]

        original_enabled = limiter.enabled
        limiter.enabled = False
        try:
            result = get_ai_provider_config(
                request=mock_request,
                current_user=mock_user,
                db=mock_db,
            )
        finally:
            limiter.enabled = original_enabled

        assert "configs" in result
        cfg = result["configs"][0]
        assert cfg["gemini_model"] == "gemini-2.5-pro-preview-05-06"
        assert cfg["claude_model"] == "claude-haiku-4-20250514"
        assert cfg["grok_model"] is None
