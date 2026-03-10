"""Tests for Phase 4b — macro-regime strategy templates in StrategyCreatorEngine."""

import pytest

from src.agents.strategy_creator import (
    StrategyCreatorEngine,
    StrategyGenerationMethod,
    StrategyHypothesis,
)
from src.database.strategy_models import RiskLevel, StrategyCategory


@pytest.fixture
def engine():
    return StrategyCreatorEngine()


# ── MACRO_TEMPLATES catalogue ────────────────────────────────────────


class TestMacroTemplatesCatalogue:
    def test_six_templates_exist(self, engine):
        assert len(engine.MACRO_TEMPLATES) == 6

    def test_expected_keys(self, engine):
        expected = {
            "rising_rates",
            "recession_hedge",
            "inflation_protection",
            "rate_cut_beneficiary",
            "global_diversification",
            "yield_curve_steepener",
        }
        assert set(engine.MACRO_TEMPLATES.keys()) == expected

    def test_each_template_has_required_fields(self, engine):
        required = {
            "name",
            "description",
            "macro_trigger",
            "entry_rules",
            "exit_rules",
            "screening_criteria",
            "position_sizing",
            "risk_level",
            "expected_edge",
        }
        for key, tpl in engine.MACRO_TEMPLATES.items():
            missing = required - set(tpl.keys())
            assert not missing, f"Template {key!r} missing fields: {missing}"

    def test_macro_trigger_has_indicator_and_condition(self, engine):
        for key, tpl in engine.MACRO_TEMPLATES.items():
            trigger = tpl["macro_trigger"]
            assert "indicator" in trigger, f"{key}: missing indicator"
            assert "condition" in trigger, f"{key}: missing condition"

    def test_risk_levels_are_valid_enums(self, engine):
        for key, tpl in engine.MACRO_TEMPLATES.items():
            assert isinstance(tpl["risk_level"], RiskLevel), (
                f"{key}: risk_level should be RiskLevel enum"
            )


# ── generate_macro_strategy() ────────────────────────────────────────


class TestGenerateMacroStrategy:
    def test_generates_valid_hypothesis(self, engine):
        h = engine.generate_macro_strategy("rising_rates")
        assert isinstance(h, StrategyHypothesis)
        assert h.name == "Rising Rates Beneficiary"

    def test_category_is_macro(self, engine):
        h = engine.generate_macro_strategy("recession_hedge")
        assert h.category == StrategyCategory.MACRO

    def test_generation_method_is_regime_based(self, engine):
        h = engine.generate_macro_strategy("inflation_protection")
        assert h.generation_method == StrategyGenerationMethod.REGIME_BASED

    def test_entry_rules_include_macro_trigger(self, engine):
        h = engine.generate_macro_strategy("rate_cut_beneficiary")
        assert "macro_trigger" in h.entry_rules
        assert "indicator" in h.entry_rules["macro_trigger"]

    def test_all_templates_generate_successfully(self, engine):
        for key in engine.MACRO_TEMPLATES:
            h = engine.generate_macro_strategy(key)
            assert h.name
            assert h.description
            assert h.entry_rules
            assert h.exit_rules

    def test_invalid_template_raises_value_error(self, engine):
        with pytest.raises(ValueError, match="Unknown macro template"):
            engine.generate_macro_strategy("nonexistent")

    def test_strategy_appended_to_generated_list(self, engine):
        assert len(engine.generated_strategies) == 0
        engine.generate_macro_strategy("rising_rates")
        assert len(engine.generated_strategies) == 1

    def test_multiple_generates_accumulate(self, engine):
        engine.generate_macro_strategy("rising_rates")
        engine.generate_macro_strategy("recession_hedge")
        engine.generate_macro_strategy("inflation_protection")
        assert len(engine.generated_strategies) == 3

    def test_global_diversification_has_instruments(self, engine):
        h = engine.generate_macro_strategy("global_diversification")
        instruments = h.entry_rules.get("instruments", [])
        assert len(instruments) >= 3
        assert any("SPY" in str(i) for i in instruments)

    def test_yield_curve_steepener_targets_financials(self, engine):
        h = engine.generate_macro_strategy("yield_curve_steepener")
        overweight = h.entry_rules.get("sector_overweight", [])
        assert any("Bank" in s or "Financial" in s for s in overweight)

    def test_recession_hedge_has_cash_allocation(self, engine):
        h = engine.generate_macro_strategy("recession_hedge")
        assert "cash_allocation" in h.entry_rules

    def test_academic_support_set_for_most(self, engine):
        for key in engine.MACRO_TEMPLATES:
            h = engine.generate_macro_strategy(key)
            assert h.academic_support is not None, f"{key}: should have academic support"


# ── list_macro_templates() ───────────────────────────────────────────


class TestListMacroTemplates:
    def test_returns_list_of_dicts(self, engine):
        result = engine.list_macro_templates()
        assert isinstance(result, list)
        assert len(result) == 6

    def test_each_entry_has_required_keys(self, engine):
        for entry in engine.list_macro_templates():
            assert "key" in entry
            assert "name" in entry
            assert "description" in entry
            assert "trigger" in entry
            assert "risk_level" in entry

    def test_keys_match_templates(self, engine):
        keys = {e["key"] for e in engine.list_macro_templates()}
        assert keys == set(engine.MACRO_TEMPLATES.keys())


# ── to_strategy_dict() with macro templates ──────────────────────────


class TestToStrategyDictMacro:
    def test_converts_macro_hypothesis_to_dict(self, engine):
        h = engine.generate_macro_strategy("rising_rates")
        d = engine.to_strategy_dict(h)
        assert d["name"] == "Rising Rates Beneficiary"
        assert d["category"] == StrategyCategory.MACRO
        assert d["risk_level"] == RiskLevel.MODERATE
        assert d["source"] == "Generated via regime_based"
        assert d["author"] == "Strategy Creator Agent"

    def test_slug_is_lowercase_no_colons(self, engine):
        h = engine.generate_macro_strategy("inflation_protection")
        d = engine.to_strategy_dict(h)
        assert ":" not in d["slug"]
        assert d["slug"] == d["slug"].lower()


# ── Smolagents tools ─────────────────────────────────────────────────


class TestMacroStrategyTools:
    def test_list_macro_strategy_templates_tool(self):
        from src.agents.strategy_creator import list_macro_strategy_templates

        result = list_macro_strategy_templates.forward()
        assert "Macro-Regime Strategy Templates" in result
        assert "rising_rates" in result
        assert "recession_hedge" in result

    def test_create_macro_strategy_tool_success(self):
        from src.agents.strategy_creator import create_macro_strategy

        result = create_macro_strategy.forward("recession_hedge")
        assert result["status"] == "success"
        assert result["strategy"]["category"] == "macro"
        assert "next_steps" in result

    def test_create_macro_strategy_tool_error(self):
        from src.agents.strategy_creator import create_macro_strategy

        result = create_macro_strategy.forward("bad_template")
        assert result["status"] == "error"
        assert "Unknown macro template" in result["message"]
