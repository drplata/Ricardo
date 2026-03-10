"""Tests for scripts/translate_i18n.py — LLM translation pipeline."""

import json
import sys
from pathlib import Path

import pytest

# Add scripts/ to path since translate_i18n is not a regular package
_ROOT = Path(__file__).resolve().parent.parent.parent
sys.path.insert(0, str(_ROOT / "scripts"))

from translate_i18n import (  # noqa: E402
    APP_CONTEXT,
    LANGUAGE_NAMES,
    SECTION_CONTEXT,
    build_translation_prompt,
    flatten,
    merge_translations,
)

# ============================================================================
# flatten
# ============================================================================


class TestFlatten:
    def test_flat_dict(self):
        assert flatten({"a": "1", "b": "2"}) == {"a": "1", "b": "2"}

    def test_nested(self):
        assert flatten({"nav": {"home": "Home"}}) == {"nav.home": "Home"}

    def test_deep_nested(self):
        assert flatten({"a": {"b": {"c": "v"}}}) == {"a.b.c": "v"}

    def test_empty(self):
        assert flatten({}) == {}


# ============================================================================
# build_translation_prompt
# ============================================================================


class TestBuildTranslationPrompt:
    def test_full_section_prompt(self):
        prompt = build_translation_prompt(
            section="billing",
            en_strings={"current_plan": "Current Plan", "credits": "Credits"},
            target_lang="es",
            existing=None,
        )
        assert "Spanish (Latin American)" in prompt
        assert "billing" in prompt
        assert "Current Plan" in prompt
        assert "Strategy Investor" in prompt
        assert "full section" in prompt

    def test_missing_only_prompt(self):
        prompt = build_translation_prompt(
            section="nav",
            en_strings={"home": "Home", "settings": "Settings"},
            target_lang="fr",
            existing={"home": "Accueil"},
        )
        assert "missing keys only" in prompt
        assert "Settings" in prompt
        # "Home" should not be in the source strings since it already exists
        assert '"home"' not in prompt.split("Source strings")[1]

    def test_all_keys_present_returns_empty(self):
        prompt = build_translation_prompt(
            section="common",
            en_strings={"save": "Save"},
            target_lang="de",
            existing={"save": "Speichern"},
        )
        assert prompt == ""

    def test_preserves_placeholder_instructions(self):
        prompt = build_translation_prompt(
            section="community",
            en_strings={"used_by": "used by {count} investors"},
            target_lang="pt",
        )
        assert "{count}" in prompt
        assert "placeholder" in prompt.lower() or "unchanged" in prompt.lower()

    def test_section_context_included(self):
        prompt = build_translation_prompt(
            section="trading",
            en_strings={"buy": "Buy"},
            target_lang="de",
        )
        assert "Trading page" in prompt or "order" in prompt.lower()

    def test_unknown_section_has_fallback(self):
        prompt = build_translation_prompt(
            section="unknown_section",
            en_strings={"key": "value"},
            target_lang="es",
        )
        assert "unknown_section" in prompt


# ============================================================================
# merge_translations
# ============================================================================


class TestMergeTranslations:
    def test_merge_new_section(self):
        en = {"common": {"save": "Save"}, "new": {"key": "Value"}}
        existing = {"common": {"save": "Guardar"}}
        translations = {"new": {"key": "Valor"}}

        result = merge_translations(en, existing, translations)
        assert result["common"]["save"] == "Guardar"
        assert result["new"]["key"] == "Valor"

    def test_merge_overwrites_section_keys(self):
        en = {"billing": {"plan": "Plan", "credits": "Credits"}}
        existing = {"billing": {"plan": "Abonnement", "credits": "Crédits"}}
        translations = {"billing": {"plan": "Forfait"}}

        result = merge_translations(en, existing, translations)
        assert result["billing"]["plan"] == "Forfait"
        assert result["billing"]["credits"] == "Crédits"

    def test_preserves_en_key_order(self):
        en = {"nav": {"a": "A", "b": "B", "c": "C"}}
        existing = {"nav": {"c": "C_tr", "a": "A_tr"}}
        translations = {"nav": {"b": "B_tr"}}

        result = merge_translations(en, existing, translations)
        keys = list(result["nav"].keys())
        assert keys == ["a", "b", "c"]

    def test_fallback_to_en_for_missing_keys(self):
        en = {"common": {"save": "Save", "cancel": "Cancel"}}
        existing = {"common": {"save": "Guardar"}}
        translations = {}

        result = merge_translations(en, existing, translations)
        assert result["common"]["cancel"] == "Cancel"  # fallback

    def test_empty_translations(self):
        en = {"a": {"x": "1"}}
        existing = {"a": {"x": "uno"}}
        result = merge_translations(en, existing, {})
        assert result["a"]["x"] == "uno"


# ============================================================================
# Constants
# ============================================================================


class TestConstants:
    def test_all_sections_have_context(self):
        """All sections in en.json should have context descriptions."""
        en_path = _ROOT / "frontend" / "src" / "lib" / "i18n" / "en.json"
        if not en_path.exists():
            pytest.skip("en.json not found")

        with open(en_path) as f:
            en = json.load(f)

        missing = [s for s in en if s not in SECTION_CONTEXT]
        assert missing == [], f"Sections missing context: {missing}"

    def test_language_names_cover_all_locales(self):
        assert "es" in LANGUAGE_NAMES
        assert "fr" in LANGUAGE_NAMES
        assert "de" in LANGUAGE_NAMES
        assert "pt" in LANGUAGE_NAMES

    def test_app_context_mentions_investment(self):
        assert "investment" in APP_CONTEXT.lower()

    def test_app_context_mentions_ai(self):
        assert "AI" in APP_CONTEXT or "ai" in APP_CONTEXT.lower()
