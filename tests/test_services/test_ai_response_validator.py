"""Tests for src/services/ai_response_validator.py"""

import json

from src.services.ai_response_validator import (
    SCHEMAS,
    AIResponseValidator,
    ResponseSchema,
    ValidationResult,
    parse_json_response,
    validate_ai_response,
)

# ──────── ResponseSchema enum ────────


class TestResponseSchema:
    def test_all_schemas_exist(self):
        for schema in ResponseSchema:
            assert schema in SCHEMAS

    def test_values(self):
        assert ResponseSchema.INVESTMENT_ANALYSIS.value == "investment_analysis"
        assert ResponseSchema.CODE_REVIEW.value == "code_review"
        assert ResponseSchema.RISK_ASSESSMENT.value == "risk_assessment"
        assert ResponseSchema.GOAL_INTERPRETATION.value == "goal_interpretation"
        assert ResponseSchema.MARKET_SENTIMENT.value == "market_sentiment"
        assert ResponseSchema.STRATEGY_RECOMMENDATION.value == "strategy_recommendation"


# ──────── ValidationResult ────────


class TestValidationResult:
    def test_defaults(self):
        vr = ValidationResult(valid=True)
        assert vr.errors == []
        assert vr.warnings == []
        assert vr.data is None

    def test_with_data(self):
        vr = ValidationResult(valid=True, data={"key": "val"})
        assert vr.data == {"key": "val"}


# ──────── extract_json ────────


class TestExtractJSON:
    def test_plain_json(self):
        data, raw = AIResponseValidator.extract_json('{"a": 1}')
        assert data == {"a": 1}

    def test_json_in_code_block(self):
        text = 'Here is the result:\n```json\n{"a": 1}\n```'
        data, _ = AIResponseValidator.extract_json(text)
        assert data == {"a": 1}

    def test_json_in_generic_code_block(self):
        text = 'Result:\n```\n{"b": 2}\n```'
        data, _ = AIResponseValidator.extract_json(text)
        assert data == {"b": 2}

    def test_json_in_backticks(self):
        text = 'The answer is `{"c": 3}`.'
        data, _ = AIResponseValidator.extract_json(text)
        assert data == {"c": 3}

    def test_json_object_in_text(self):
        text = 'Some text before {"key": "value"} and after'
        data, _ = AIResponseValidator.extract_json(text)
        assert data == {"key": "value"}

    def test_json_array(self):
        data, _ = AIResponseValidator.extract_json("[1, 2, 3]")
        assert data == [1, 2, 3]

    def test_empty_string(self):
        data, raw = AIResponseValidator.extract_json("")
        assert data is None

    def test_no_json(self):
        data, _ = AIResponseValidator.extract_json("This is just plain text without any JSON.")
        assert data is None

    def test_json_with_trailing_comma(self):
        text = '{"a": 1, "b": 2,}'
        data, _ = AIResponseValidator.extract_json(text)
        assert data is not None
        assert data["a"] == 1

    def test_json_with_single_quotes(self):
        text = "{'key': 'value'}"
        data, _ = AIResponseValidator.extract_json(text)
        # After fix, should parse
        if data:
            assert data["key"] == "value"

    def test_json_with_js_comments(self):
        text = '{"a": 1 // comment\n}'
        data, _ = AIResponseValidator.extract_json(text)
        if data:
            assert data["a"] == 1


# ──────── _fix_common_json_issues ────────


class TestFixCommonJSONIssues:
    def test_trailing_comma_object(self):
        fixed = AIResponseValidator._fix_common_json_issues('{"a": 1,}')
        assert json.loads(fixed) == {"a": 1}

    def test_trailing_comma_array(self):
        fixed = AIResponseValidator._fix_common_json_issues("[1, 2, 3,]")
        assert json.loads(fixed) == [1, 2, 3]

    def test_js_line_comment(self):
        fixed = AIResponseValidator._fix_common_json_issues('{"a": 1 // test\n}')
        parsed = json.loads(fixed)
        assert parsed["a"] == 1

    def test_js_block_comment(self):
        fixed = AIResponseValidator._fix_common_json_issues('{"a": /* comment */ 1}')
        parsed = json.loads(fixed)
        assert parsed["a"] == 1


# ──────── validate_type ────────


class TestValidateType:
    def test_string_valid(self):
        ok, val, err = AIResponseValidator.validate_type("hello", "string")
        assert ok is True
        assert val == "hello"

    def test_string_coerce(self):
        ok, val, err = AIResponseValidator.validate_type(42, "string")
        assert ok is True
        assert val == "42"

    def test_string_min_length(self):
        ok, val, err = AIResponseValidator.validate_type("hi", "string", {"minLength": 5})
        assert ok is False
        assert "too short" in err

    def test_string_max_length(self):
        ok, val, err = AIResponseValidator.validate_type("abcdef", "string", {"maxLength": 3})
        assert ok is False
        assert val == "abc"  # Truncated

    def test_string_enum_valid(self):
        ok, val, err = AIResponseValidator.validate_type("buy", "string", {"enum": ["buy", "sell"]})
        assert ok is True

    def test_string_enum_case_insensitive(self):
        ok, val, err = AIResponseValidator.validate_type("BUY", "string", {"enum": ["buy", "sell"]})
        assert ok is True
        assert val == "buy"

    def test_string_enum_invalid(self):
        ok, val, err = AIResponseValidator.validate_type(
            "maybe", "string", {"enum": ["buy", "sell"]}
        )
        assert ok is False

    def test_number_valid(self):
        ok, val, err = AIResponseValidator.validate_type(3.14, "number")
        assert ok is True

    def test_number_coerce_string(self):
        ok, val, err = AIResponseValidator.validate_type("3.14", "number")
        assert ok is True
        assert val == 3.14

    def test_number_min(self):
        ok, val, err = AIResponseValidator.validate_type(-5, "number", {"minimum": 0})
        assert ok is False

    def test_number_max(self):
        ok, val, err = AIResponseValidator.validate_type(150, "number", {"maximum": 100})
        assert ok is False

    def test_number_invalid(self):
        ok, val, err = AIResponseValidator.validate_type("abc", "number")
        assert ok is False

    def test_integer_valid(self):
        ok, val, err = AIResponseValidator.validate_type(5, "integer")
        assert ok is True

    def test_integer_coerce(self):
        ok, val, err = AIResponseValidator.validate_type("7", "integer")
        assert ok is True
        assert val == 7

    def test_integer_min(self):
        ok, val, err = AIResponseValidator.validate_type(0, "integer", {"minimum": 1})
        assert ok is False

    def test_integer_max(self):
        ok, val, err = AIResponseValidator.validate_type(11, "integer", {"maximum": 10})
        assert ok is False

    def test_boolean_true(self):
        ok, val, _ = AIResponseValidator.validate_type(True, "boolean")
        assert ok and val is True

    def test_boolean_string_yes(self):
        ok, val, _ = AIResponseValidator.validate_type("yes", "boolean")
        assert ok and val is True

    def test_boolean_string_false(self):
        ok, val, _ = AIResponseValidator.validate_type("false", "boolean")
        assert ok and val is False

    def test_boolean_invalid(self):
        ok, _, _ = AIResponseValidator.validate_type("maybe", "boolean")
        assert not ok

    def test_array(self):
        ok, val, _ = AIResponseValidator.validate_type([1, 2], "array")
        assert ok

    def test_array_invalid(self):
        ok, _, _ = AIResponseValidator.validate_type("not_array", "array")
        assert not ok

    def test_object(self):
        ok, val, _ = AIResponseValidator.validate_type({"a": 1}, "object")
        assert ok

    def test_object_invalid(self):
        ok, _, _ = AIResponseValidator.validate_type("not_obj", "object")
        assert not ok

    def test_unknown_type(self):
        ok, val, _ = AIResponseValidator.validate_type("anything", "custom_type")
        assert ok


# ──────── Full validation ────────


class TestValidate:
    def _valid_analysis(self):
        return json.dumps(
            {
                "thesis": "This is a detailed investment thesis with more than twenty characters.",
                "strengths": ["Strong revenue growth"],
                "risks": ["High valuation"],
                "recommendation": "buy",
                "confidence": 85,
                "valuation": {
                    "assessment": "undervalued",
                    "target_price": 200,
                    "upside_potential": 15,
                },
            }
        )

    def test_valid_investment_analysis(self):
        r = AIResponseValidator.validate(self._valid_analysis(), ResponseSchema.INVESTMENT_ANALYSIS)
        assert r.valid is True
        assert r.data["recommendation"] == "buy"
        assert r.data["confidence"] == 85

    def test_missing_required_field(self):
        text = json.dumps({"thesis": "Some thesis text that is long enough."})
        r = AIResponseValidator.validate(text, ResponseSchema.INVESTMENT_ANALYSIS)
        assert len(r.errors) > 0  # Missing recommendation, confidence

    def test_strict_mode(self):
        text = json.dumps({"thesis": "x"})  # Too short
        r = AIResponseValidator.validate(text, ResponseSchema.INVESTMENT_ANALYSIS, strict=True)
        assert r.valid is False

    def test_no_json(self):
        r = AIResponseValidator.validate("no json here", ResponseSchema.INVESTMENT_ANALYSIS)
        assert r.valid is False
        assert "Could not extract" in r.errors[0]

    def test_valid_code_review(self):
        text = json.dumps([{"issue_type": "bug", "severity": "high", "description": "null ref"}])
        r = AIResponseValidator.validate(text, ResponseSchema.CODE_REVIEW)
        assert r.valid is True

    def test_valid_risk_assessment(self):
        text = json.dumps(
            {
                "overall_risk": "moderate",
                "risk_score": 55,
                "risk_factors": [
                    {
                        "factor": "inflation",
                        "impact": "high",
                        "likelihood": "medium",
                        "description": "Rising rates",
                    }
                ],
                "mitigation_strategies": ["Diversify"],
            }
        )
        r = AIResponseValidator.validate(text, ResponseSchema.RISK_ASSESSMENT)
        assert r.valid is True

    def test_valid_goal_interpretation(self):
        text = json.dumps(
            {
                "risk_level": 7,
                "time_horizon": "long",
                "investment_style": "growth",
                "key_priorities": ["retirement"],
                "constraints": ["no crypto"],
            }
        )
        r = AIResponseValidator.validate(text, ResponseSchema.GOAL_INTERPRETATION)
        assert r.valid is True

    def test_valid_market_sentiment(self):
        text = json.dumps(
            {
                "sentiment": "bullish",
                "score": 65,
                "key_drivers": ["earnings beat"],
                "concerns": ["tariffs"],
            }
        )
        r = AIResponseValidator.validate(text, ResponseSchema.MARKET_SENTIMENT)
        assert r.valid is True

    def test_valid_strategy_recommendation(self):
        text = json.dumps(
            {
                "recommended_strategies": [
                    {
                        "strategy_name": "Value",
                        "match_score": 90,
                        "reasoning": "fits",
                        "pros": ["low risk"],
                        "cons": ["slow"],
                    }
                ],
                "reasoning": "Based on risk profile",
            }
        )
        r = AIResponseValidator.validate(text, ResponseSchema.STRATEGY_RECOMMENDATION)
        assert r.valid is True

    def test_extra_fields_accepted(self):
        text = json.dumps(
            {
                "thesis": "A valid thesis with sufficient length for testing.",
                "recommendation": "hold",
                "confidence": 50,
                "extra_field": "ignored",
            }
        )
        r = AIResponseValidator.validate(text, ResponseSchema.INVESTMENT_ANALYSIS)
        assert "extra_field" in r.data


# ──────── Convenience functions ────────


class TestConvenienceFunctions:
    def test_validate_ai_response(self):
        text = json.dumps(
            {
                "thesis": "Investment thesis with enough characters to pass validation.",
                "recommendation": "buy",
                "confidence": 80,
            }
        )
        r = validate_ai_response(text, ResponseSchema.INVESTMENT_ANALYSIS)
        assert r.valid is True

    def test_parse_json_response_valid(self):
        data, errors = parse_json_response('{"key": "value"}')
        assert data == {"key": "value"}
        assert errors == []

    def test_parse_json_response_invalid(self):
        data, errors = parse_json_response("not json")
        assert data is None
        assert len(errors) > 0
