"""
Centralized data sanitization helpers.

Provides safe type-coercion functions used across API routes and services
to handle None, NaN, Inf, and unexpected types from external data sources
(FMP, Polygon, Tiingo, etc.).

Previously these were duplicated in 7+ modules. This module is the single
source of truth — all callers should import from here.
"""

import math
from typing import Any

__all__ = ["safe_float", "safe_str", "safe_int", "safe_pct"]


def safe_float(
    val: Any,
    default: float = 0.0,
    decimals: int = 2,
) -> float:
    """Convert any value to a finite float.

    Handles:
        - None → default
        - NaN / Inf → default
        - Strings like ``"2.34%"`` → 2.34
        - Strings like ``"N/A"`` → default
        - Already-numeric values → rounded to *decimals*

    Parameters
    ----------
    val : Any
        The raw value from an external data source.
    default : float
        Fallback when conversion fails (default ``0.0``).
    decimals : int
        Decimal places to round to (default ``2``).

    Returns
    -------
    float
        A safe, finite, rounded float.
    """
    if val is None:
        return default
    try:
        # Handle percentage strings like "2.34%"
        if isinstance(val, str):
            val = val.strip()
            if val.endswith("%"):
                val = val[:-1]
            if not val:
                return default
        f = float(val)
    except (TypeError, ValueError):
        return default
    if math.isnan(f) or math.isinf(f):
        return default
    return round(f, decimals)


def safe_str(val: Any, default: str = "") -> str:
    """Coerce a value to a non-None stripped string.

    Parameters
    ----------
    val : Any
        The raw value.
    default : str
        Fallback when val is None (default ``""``).

    Returns
    -------
    str
    """
    if val is None:
        return default
    return str(val).strip()


def safe_int(val: Any, default: int = 0) -> int:
    """Convert a value to an integer, returning *default* on failure.

    Handles None, NaN, Inf, float strings, and non-numeric strings.
    """
    if val is None:
        return default
    try:
        f = float(val)
    except (TypeError, ValueError):
        return default
    if math.isnan(f) or math.isinf(f):
        return default
    return int(f)


def safe_pct(val: Any, default: float = 0.0, decimals: int = 2) -> float:
    """Like :func:`safe_float` but also strips trailing ``%`` characters.

    Alias kept for readability in code that deals with percentage fields.
    """
    return safe_float(val, default=default, decimals=decimals)
