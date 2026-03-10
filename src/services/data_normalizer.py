"""
Data Normalizer Service

Translates raw provider-specific data into our canonical field names
using the provider_field_mappings table. Adding a new provider is just
inserting new rows — zero code changes needed.

Usage:
    normalizer = get_data_normalizer()

    # Normalize a raw FMP profile response
    raw = {"companyName": "Apple Inc.", "marketCap": 3000000000000, ...}
    canonical = normalizer.normalize("fmp", "profile", raw)
    # → {"company_name": "Apple Inc.", "market_cap": 3000000000000, ...}

    # Normalize a raw yfinance info dict
    raw = {"longName": "Apple Inc.", "marketCap": 3000000000000, ...}
    canonical = normalizer.normalize("yfinance", "info", raw)
    # → {"company_name": "Apple Inc.", "market_cap": 3000000000000, ...}

    # Merge multiple endpoints into one canonical dict
    canonical = normalizer.normalize_multi("fmp", {
        "profile": profile_data,
        "ratios": ratios_data,
        "key-metrics": metrics_data,
    })
"""

import logging
from typing import Any

from src.database.connection import get_db_session
from src.database.data_provider_models import (
    CanonicalField,
    DataProvider,
    ProviderFieldMapping,
)

logger = logging.getLogger(__name__)


class DataNormalizer:
    """
    Translates provider-specific field names to canonical names.

    Loads mappings from DB once, then serves from an in-memory cache.
    Call refresh() to reload after adding new mappings.
    """

    def __init__(self):
        self._mappings: dict[str, dict[str, list[dict]]] = {}
        # Structure: {provider_name: {endpoint: [mapping_dicts]}}
        self._canonical_types: dict[str, str] = {}
        # Structure: {canonical_name: data_type}
        self._providers: dict[str, dict] = {}
        # Structure: {provider_name: {id, priority, enabled, ...}}
        self._loaded = False

    def _ensure_loaded(self):
        """Load mappings from DB if not already loaded."""
        if not self._loaded:
            self.refresh()

    def refresh(self):
        """Reload all mappings from the database."""
        try:
            with get_db_session() as db:
                # Load providers
                providers = db.query(DataProvider).all()
                self._providers = {}
                for p in providers:
                    self._providers[p.name.value] = {
                        "id": p.id,
                        "display_name": p.display_name,
                        "priority": p.priority,
                        "enabled": p.is_enabled,
                        "rate_limit_rpm": p.rate_limit_rpm,
                    }

                # Load canonical fields
                fields = db.query(CanonicalField).all()
                self._canonical_types = {}
                for f in fields:
                    self._canonical_types[f.name] = f.data_type.value

                # Load mappings
                mappings = (
                    db.query(ProviderFieldMapping)
                    .join(DataProvider)
                    .join(CanonicalField)
                    .filter(ProviderFieldMapping.is_enabled.is_(True))
                    .order_by(ProviderFieldMapping.priority)
                    .all()
                )

                self._mappings = {}
                for m in mappings:
                    pname = m.provider.name.value
                    endpoint = m.endpoint
                    if pname not in self._mappings:
                        self._mappings[pname] = {}
                    if endpoint not in self._mappings[pname]:
                        self._mappings[pname][endpoint] = []

                    self._mappings[pname][endpoint].append(
                        {
                            "provider_field": m.provider_field,
                            "fallback_field": m.fallback_field,
                            "canonical_name": m.canonical_field.name,
                            "data_type": m.canonical_field.data_type.value,
                            "transform": m.transform,
                            "priority": m.priority,
                        }
                    )

                self._loaded = True
                total = sum(len(eps) for prov in self._mappings.values() for eps in prov.values())
                logger.info(
                    f"DataNormalizer loaded: {len(self._providers)} providers, "
                    f"{len(self._canonical_types)} canonical fields, "
                    f"{total} mappings"
                )

        except Exception as e:
            logger.error(f"Failed to load data normalizer mappings: {e}")
            self._loaded = False

    def normalize(
        self,
        provider: str,
        endpoint: str,
        raw_data: dict[str, Any],
    ) -> dict[str, Any]:
        """
        Translate a single provider endpoint response to canonical field names.

        Args:
            provider: Provider name (e.g., "fmp", "yfinance")
            endpoint: Endpoint name (e.g., "profile", "ratios", "info")
            raw_data: Raw response dict from the provider

        Returns:
            Dict with canonical field names and coerced values
        """
        self._ensure_loaded()

        if not raw_data:
            return {}

        provider_mappings = self._mappings.get(provider, {})
        endpoint_mappings = provider_mappings.get(endpoint, [])

        if not endpoint_mappings:
            logger.debug(
                f"No mappings for provider={provider}, endpoint={endpoint}. "
                f"Available: {list(provider_mappings.keys())}"
            )
            return {}

        result = {}
        for mapping in endpoint_mappings:
            field = mapping["provider_field"]
            fallback = mapping["fallback_field"]
            canonical = mapping["canonical_name"]
            transform = mapping["transform"]
            data_type = mapping["data_type"]

            # Try primary field, then fallback
            value = raw_data.get(field)
            if value is None and fallback:
                value = raw_data.get(fallback)

            if value is None:
                continue

            # Apply transform if present
            if transform:
                try:
                    value = self._apply_transform(value, transform)
                except Exception as e:
                    logger.debug(f"Transform failed for {canonical}: {e}")
                    continue

            # Coerce type
            value = self._coerce_type(value, data_type)
            if value is not None:
                result[canonical] = value

        return result

    def normalize_multi(
        self,
        provider: str,
        endpoints_data: dict[str, dict[str, Any]],
    ) -> dict[str, Any]:
        """
        Normalize data from multiple endpoints of the same provider.

        Lower-priority (later) endpoints don't overwrite existing values,
        so higher-priority endpoints take precedence.

        Args:
            provider: Provider name
            endpoints_data: {endpoint_name: raw_response_dict}

        Returns:
            Merged canonical dict
        """
        result = {}
        for endpoint, raw_data in endpoints_data.items():
            normalized = self.normalize(provider, endpoint, raw_data)
            for key, value in normalized.items():
                # Don't overwrite existing values (first endpoint wins)
                if key not in result:
                    result[key] = value
        return result

    def get_provider_priority(self) -> list[str]:
        """
        Get providers sorted by priority (lower number = higher priority).

        Only returns enabled providers.
        """
        self._ensure_loaded()
        enabled = [(name, info) for name, info in self._providers.items() if info["enabled"]]
        enabled.sort(key=lambda x: x[1]["priority"])
        return [name for name, _ in enabled]

    def get_canonical_fields(self, category: str = None) -> list[str]:
        """Get list of all canonical field names, optionally filtered by category."""
        self._ensure_loaded()
        # This returns just the names; for category filtering we'd need to
        # store category in the cache too — for now return all
        return list(self._canonical_types.keys())

    def get_provider_endpoints(self, provider: str) -> list[str]:
        """Get list of mapped endpoints for a provider."""
        self._ensure_loaded()
        return list(self._mappings.get(provider, {}).keys())

    # =========================================================================
    # Private helpers
    # =========================================================================

    @staticmethod
    def _apply_transform(value: Any, transform: str) -> Any:
        """
        Apply a simple math transform to a value.

        Supported transforms:
          "value * 100"   — ratio to percentage
          "value / 100"   — percentage to ratio
          "value * N"     — multiply by constant
          "value / N"     — divide by constant
        """
        if not transform or "value" not in transform:
            return value

        try:
            # Safe arithmetic: only support "value OP number" patterns
            # instead of eval() which can be exploited even with empty __builtins__
            import re

            match = re.fullmatch(r"value\s*([+\-*/])\s*([0-9]+(?:\.[0-9]+)?)", transform.strip())
            if match:
                op, operand = match.group(1), float(match.group(2))
                if op == "*":
                    return value * operand
                elif op == "/":
                    return value / operand if operand != 0 else value
                elif op == "+":
                    return value + operand
                elif op == "-":
                    return value - operand

            # Also support "number OP value" (e.g., "100 * value")
            match = re.fullmatch(r"([0-9]+(?:\.[0-9]+)?)\s*([+\-*/])\s*value", transform.strip())
            if match:
                operand, op = float(match.group(1)), match.group(2)
                if op == "*":
                    return operand * value
                elif op == "/":
                    return operand / value if value != 0 else value
                elif op == "+":
                    return operand + value
                elif op == "-":
                    return operand - value

            logger.debug(f"Unsupported transform expression: {transform}")
            return value
        except Exception:
            return value

    @staticmethod
    def _coerce_type(value: Any, data_type: str) -> Any:
        """Coerce a value to the expected type."""
        if value is None:
            return None

        try:
            if data_type == "float":
                return float(value)
            elif data_type == "int":
                return int(value)
            elif data_type == "str":
                return str(value)
            elif data_type == "bool":
                return bool(value)
            else:
                return value
        except (ValueError, TypeError):
            return None


# =============================================================================
# Singleton
# =============================================================================

_normalizer: DataNormalizer | None = None


def get_data_normalizer() -> DataNormalizer:
    """Get or create the global DataNormalizer instance."""
    global _normalizer
    if _normalizer is None:
        _normalizer = DataNormalizer()
    return _normalizer
