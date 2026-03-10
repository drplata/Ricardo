"""
AI Response Validation

Provides JSON schema validation for AI responses to ensure
structured outputs meet expected formats.

Used by:
- UnifiedAIService
- ClaudeService
- Investment analysis endpoints
"""

import json
import logging
import re
from dataclasses import dataclass
from enum import Enum
from typing import Any

logger = logging.getLogger(__name__)


# =============================================================================
# JSON SCHEMAS FOR AI RESPONSES
# =============================================================================


class ResponseSchema(Enum):
    """Available response schemas for validation."""

    INVESTMENT_ANALYSIS = "investment_analysis"
    CODE_REVIEW = "code_review"
    RISK_ASSESSMENT = "risk_assessment"
    GOAL_INTERPRETATION = "goal_interpretation"
    MARKET_SENTIMENT = "market_sentiment"
    STRATEGY_RECOMMENDATION = "strategy_recommendation"


# Schema definitions
SCHEMAS: dict[ResponseSchema, dict[str, Any]] = {
    ResponseSchema.INVESTMENT_ANALYSIS: {
        "type": "object",
        "required": ["thesis", "recommendation", "confidence"],
        "properties": {
            "thesis": {"type": "string", "minLength": 20, "maxLength": 1000},
            "strengths": {"type": "array", "items": {"type": "string"}},
            "risks": {"type": "array", "items": {"type": "string"}},
            "valuation": {
                "type": "object",
                "properties": {
                    "assessment": {
                        "type": "string",
                        "enum": ["undervalued", "fairly_valued", "overvalued"],
                    },
                    "target_price": {"type": "number", "minimum": 0},
                    "upside_potential": {"type": "number"},
                },
            },
            "recommendation": {
                "type": "string",
                "enum": ["strong_buy", "buy", "hold", "sell", "strong_sell"],
            },
            "confidence": {"type": "number", "minimum": 0, "maximum": 100},
        },
    },
    ResponseSchema.CODE_REVIEW: {
        "type": "array",
        "items": {
            "type": "object",
            "required": ["issue_type", "severity", "description"],
            "properties": {
                "issue_type": {"type": "string"},
                "severity": {
                    "type": "string",
                    "enum": ["critical", "high", "medium", "low", "info"],
                },
                "description": {"type": "string"},
                "line_number": {"type": "integer", "minimum": 1},
                "suggested_fix": {"type": "string"},
            },
        },
    },
    ResponseSchema.RISK_ASSESSMENT: {
        "type": "object",
        "required": ["overall_risk", "risk_factors"],
        "properties": {
            "overall_risk": {
                "type": "string",
                "enum": ["very_low", "low", "moderate", "high", "very_high"],
            },
            "risk_score": {"type": "number", "minimum": 0, "maximum": 100},
            "risk_factors": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "factor": {"type": "string"},
                        "impact": {"type": "string", "enum": ["low", "medium", "high"]},
                        "likelihood": {"type": "string", "enum": ["low", "medium", "high"]},
                        "description": {"type": "string"},
                    },
                },
            },
            "mitigation_strategies": {"type": "array", "items": {"type": "string"}},
        },
    },
    ResponseSchema.GOAL_INTERPRETATION: {
        "type": "object",
        "required": ["risk_level", "time_horizon", "investment_style"],
        "properties": {
            "risk_level": {"type": "integer", "minimum": 1, "maximum": 10},
            "time_horizon": {"type": "string", "enum": ["short", "medium", "long"]},
            "investment_style": {
                "type": "string",
                "enum": ["growth", "value", "income", "balanced", "aggressive"],
            },
            "key_priorities": {"type": "array", "items": {"type": "string"}},
            "constraints": {"type": "array", "items": {"type": "string"}},
            "suggested_allocation": {
                "type": "object",
                "properties": {
                    "stocks": {"type": "number", "minimum": 0, "maximum": 100},
                    "bonds": {"type": "number", "minimum": 0, "maximum": 100},
                    "cash": {"type": "number", "minimum": 0, "maximum": 100},
                    "alternatives": {"type": "number", "minimum": 0, "maximum": 100},
                },
            },
        },
    },
    ResponseSchema.MARKET_SENTIMENT: {
        "type": "object",
        "required": ["sentiment", "score"],
        "properties": {
            "sentiment": {
                "type": "string",
                "enum": ["very_bearish", "bearish", "neutral", "bullish", "very_bullish"],
            },
            "score": {"type": "number", "minimum": -100, "maximum": 100},
            "key_drivers": {"type": "array", "items": {"type": "string"}},
            "concerns": {"type": "array", "items": {"type": "string"}},
            "opportunities": {"type": "array", "items": {"type": "string"}},
            "outlook_period": {"type": "string"},
        },
    },
    ResponseSchema.STRATEGY_RECOMMENDATION: {
        "type": "object",
        "required": ["recommended_strategies", "reasoning"],
        "properties": {
            "recommended_strategies": {
                "type": "array",
                "items": {
                    "type": "object",
                    "properties": {
                        "strategy_name": {"type": "string"},
                        "match_score": {"type": "number", "minimum": 0, "maximum": 100},
                        "reasoning": {"type": "string"},
                        "pros": {"type": "array", "items": {"type": "string"}},
                        "cons": {"type": "array", "items": {"type": "string"}},
                    },
                },
            },
            "reasoning": {"type": "string"},
            "allocation_suggestion": {"type": "object"},
        },
    },
}


# =============================================================================
# VALIDATION RESULT
# =============================================================================


@dataclass
class ValidationResult:
    """Result of schema validation."""

    valid: bool
    data: dict[str, Any] | None = None
    errors: list[str] = None
    warnings: list[str] = None

    def __post_init__(self):
        if self.errors is None:
            self.errors = []
        if self.warnings is None:
            self.warnings = []


# =============================================================================
# VALIDATOR CLASS
# =============================================================================


class AIResponseValidator:
    """
    Validates AI responses against JSON schemas.

    Features:
    - JSON extraction from mixed text
    - Schema validation
    - Type coercion for common issues
    - Detailed error reporting
    """

    @staticmethod
    def extract_json(text: str) -> tuple[dict | None, str]:
        """
        Extract JSON from AI response text.

        Handles:
        - Pure JSON responses
        - JSON in code blocks
        - JSON with surrounding text

        Returns: (parsed_json, raw_json_string)
        """
        if not text:
            return None, ""

        # Try direct JSON parse first
        try:
            return json.loads(text.strip()), text.strip()
        except json.JSONDecodeError as e:
            logger.debug("Direct JSON parse failed, trying code block extraction: %s", e)

        # Try to find JSON in code blocks
        code_block_patterns = [
            r"```json\s*([\s\S]*?)\s*```",
            r"```\s*([\s\S]*?)\s*```",
            r"`([\s\S]*?)`",
        ]

        for pattern in code_block_patterns:
            matches = re.findall(pattern, text, re.IGNORECASE)
            for match in matches:
                try:
                    return json.loads(match.strip()), match.strip()
                except json.JSONDecodeError:
                    continue

        # Try to find JSON object or array pattern
        json_patterns = [
            r"(\{[\s\S]*\})",  # Object
            r"(\[[\s\S]*\])",  # Array
        ]

        for pattern in json_patterns:
            matches = re.findall(pattern, text)
            for match in matches:
                try:
                    # Find the largest valid JSON
                    return json.loads(match), match
                except json.JSONDecodeError:
                    # Try to fix common issues
                    fixed = AIResponseValidator._fix_common_json_issues(match)
                    try:
                        return json.loads(fixed), fixed
                    except json.JSONDecodeError:
                        continue

        return None, ""

    @staticmethod
    def _fix_common_json_issues(text: str) -> str:
        """Fix common JSON formatting issues from AI responses."""
        # Replace single quotes with double quotes
        text = re.sub(r"'([^']*)':", r'"\1":', text)
        text = re.sub(r":\s*'([^']*)'", r': "\1"', text)

        # Fix trailing commas
        text = re.sub(r",\s*}", "}", text)
        text = re.sub(r",\s*]", "]", text)

        # Fix unquoted keys
        text = re.sub(r"(\{|\,)\s*([a-zA-Z_][a-zA-Z0-9_]*)\s*:", r'\1 "\2":', text)

        # Fix JavaScript-style comments
        text = re.sub(r"//[^\n]*\n", "\n", text)
        text = re.sub(r"/\*[\s\S]*?\*/", "", text)

        return text

    @staticmethod
    def _validate_string(value: Any, constraints: dict) -> tuple[bool, Any, str]:
        """Validate and coerce string values."""
        if isinstance(value, str):
            min_len = constraints.get("minLength", 0)
            max_len = constraints.get("maxLength", float("inf"))
            if len(value) < min_len:
                return False, value, f"String too short (min: {min_len})"
            if len(value) > max_len:
                return False, value[:max_len], f"String truncated to max length {max_len}"

            # Check enum
            if "enum" in constraints and value not in constraints["enum"]:
                lower_value = value.lower().replace(" ", "_")
                for enum_val in constraints["enum"]:
                    if lower_value == enum_val.lower():
                        return True, enum_val, ""
                return False, value, f"Value not in enum: {constraints['enum']}"
            return True, value, ""
        return True, str(value), ""

    @staticmethod
    def _validate_number(value: Any, constraints: dict) -> tuple[bool, Any, str]:
        """Validate and coerce number values."""
        try:
            num_value = float(value) if not isinstance(value, (int, float)) else value
            if "minimum" in constraints and num_value < constraints["minimum"]:
                return False, num_value, f"Value below minimum: {constraints['minimum']}"
            if "maximum" in constraints and num_value > constraints["maximum"]:
                return False, num_value, f"Value above maximum: {constraints['maximum']}"
            return True, num_value, ""
        except (ValueError, TypeError):
            return False, value, f"Cannot convert to number: {value}"

    @staticmethod
    def _validate_integer(value: Any, constraints: dict) -> tuple[bool, Any, str]:
        """Validate and coerce integer values."""
        try:
            int_value = int(float(value)) if not isinstance(value, int) else value
            if "minimum" in constraints and int_value < constraints["minimum"]:
                return False, int_value, f"Value below minimum: {constraints['minimum']}"
            if "maximum" in constraints and int_value > constraints["maximum"]:
                return False, int_value, f"Value above maximum: {constraints['maximum']}"
            return True, int_value, ""
        except (ValueError, TypeError):
            return False, value, f"Cannot convert to integer: {value}"

    @staticmethod
    def _validate_boolean(value: Any, constraints: dict) -> tuple[bool, Any, str]:
        """Validate and coerce boolean values."""
        if isinstance(value, bool):
            return True, value, ""
        if isinstance(value, str):
            if value.lower() in ("true", "yes", "1"):
                return True, True, ""
            if value.lower() in ("false", "no", "0"):
                return True, False, ""
        return False, value, f"Cannot convert to boolean: {value}"

    @staticmethod
    def _validate_array(value: Any, constraints: dict) -> tuple[bool, Any, str]:
        """Validate array values."""
        if isinstance(value, list):
            return True, value, ""
        return False, value, "Expected array"

    @staticmethod
    def _validate_object(value: Any, constraints: dict) -> tuple[bool, Any, str]:
        """Validate object values."""
        if isinstance(value, dict):
            return True, value, ""
        return False, value, "Expected object"

    _TYPE_VALIDATORS: dict[str, Any] = {
        "string": _validate_string.__func__,
        "number": _validate_number.__func__,
        "integer": _validate_integer.__func__,
        "boolean": _validate_boolean.__func__,
        "array": _validate_array.__func__,
        "object": _validate_object.__func__,
    }

    @staticmethod
    def validate_type(
        value: Any, expected_type: str, constraints: dict = None
    ) -> tuple[bool, Any, str]:
        """
        Validate and optionally coerce a value to expected type.

        Returns: (valid, coerced_value, error_message)
        """
        constraints = constraints or {}

        validator = AIResponseValidator._TYPE_VALIDATORS.get(expected_type)
        if validator is not None:
            return validator(value, constraints)

        return True, value, ""  # Unknown type, accept

    @classmethod
    def validate(
        cls, response_text: str, schema: ResponseSchema, strict: bool = False
    ) -> ValidationResult:
        """
        Validate AI response against a schema.

        Args:
            response_text: Raw AI response text
            schema: Schema to validate against
            strict: If True, fail on any schema violation

        Returns:
            ValidationResult with parsed data or errors
        """
        errors = []
        warnings = []

        # Extract JSON
        data, raw_json = cls.extract_json(response_text)

        if data is None:
            return ValidationResult(
                valid=False, errors=["Could not extract valid JSON from response"]
            )

        # Get schema definition
        schema_def = SCHEMAS.get(schema)
        if not schema_def:
            return ValidationResult(
                valid=True, data=data, warnings=["No schema defined for validation"]
            )

        # Validate against schema
        validated_data, validation_errors, validation_warnings = cls._validate_object(
            data, schema_def, path="root", strict=strict
        )

        errors.extend(validation_errors)
        warnings.extend(validation_warnings)

        if errors and strict:
            return ValidationResult(valid=False, data=data, errors=errors, warnings=warnings)

        return ValidationResult(
            valid=len(errors) == 0, data=validated_data, errors=errors, warnings=warnings
        )

    @classmethod
    def _validate_object(
        cls, data: Any, schema: dict, path: str = "root", strict: bool = False
    ) -> tuple[Any, list[str], list[str]]:
        """Recursively validate object against schema."""
        errors = []
        warnings = []

        expected_type = schema.get("type", "object")

        # Validate type
        valid, coerced, error = cls.validate_type(data, expected_type, schema)
        if not valid:
            if strict:
                errors.append(f"{path}: {error}")
            else:
                warnings.append(f"{path}: {error}")
            return data, errors, warnings

        data = coerced

        # Handle arrays
        if expected_type == "array" and isinstance(data, list):
            item_schema = schema.get("items", {})
            validated_items = []
            for i, item in enumerate(data):
                validated_item, item_errors, item_warnings = cls._validate_object(
                    item, item_schema, f"{path}[{i}]", strict
                )
                validated_items.append(validated_item)
                errors.extend(item_errors)
                warnings.extend(item_warnings)
            return validated_items, errors, warnings

        # Handle objects
        if expected_type == "object" and isinstance(data, dict):
            # Check required fields
            required = schema.get("required", [])
            for field in required:
                if field not in data:
                    errors.append(f"{path}: Missing required field '{field}'")

            # Validate properties
            properties = schema.get("properties", {})
            validated_data = {}

            for key, value in data.items():
                if key in properties:
                    prop_schema = properties[key]
                    validated_value, prop_errors, prop_warnings = cls._validate_object(
                        value, prop_schema, f"{path}.{key}", strict
                    )
                    validated_data[key] = validated_value
                    errors.extend(prop_errors)
                    warnings.extend(prop_warnings)
                else:
                    # Extra field not in schema
                    validated_data[key] = value

            return validated_data, errors, warnings

        return data, errors, warnings


# =============================================================================
# CONVENIENCE FUNCTIONS
# =============================================================================


def validate_ai_response(
    response_text: str, schema: ResponseSchema, strict: bool = False
) -> ValidationResult:
    """
    Validate an AI response against a schema.

    Args:
        response_text: Raw AI response
        schema: Schema type to validate against
        strict: Fail on any validation error

    Returns:
        ValidationResult with parsed data
    """
    return AIResponseValidator.validate(response_text, schema, strict)


def parse_json_response(response_text: str) -> tuple[dict | None, list[str]]:
    """
    Parse JSON from AI response without schema validation.

    Returns: (parsed_data, errors)
    """
    data, _ = AIResponseValidator.extract_json(response_text)
    if data is None:
        return None, ["Could not extract valid JSON from response"]
    return data, []
