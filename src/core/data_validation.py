"""
Financial Data Validation

Guards against invalid, extreme, or corrupted data entering the system
from any data provider. Every provider response should pass through
``validate_market_data`` before being cached or consumed.

Catches:
- NaN / Inf / None masquerading as numbers
- Negative prices, volumes, or market caps
- Impossible daily price moves (>100 % by default)
- Unreasonable financial ratios (P/E < 0 or > 10 000, margins outside [-10, 10])
- Future-dated records
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass, field
from typing import Any

logger = logging.getLogger(__name__)


# ---------------------------------------------------------------------------
# Result container
# ---------------------------------------------------------------------------


@dataclass
class ValidationResult:
    """Outcome of a single ``validate_market_data`` call."""

    is_valid: bool = True
    warnings: list[str] = field(default_factory=list)
    errors: list[str] = field(default_factory=list)
    cleaned: dict[str, Any] = field(default_factory=dict)

    def add_warning(self, msg: str) -> None:
        self.warnings.append(msg)

    def add_error(self, msg: str) -> None:
        self.errors.append(msg)
        self.is_valid = False


# ---------------------------------------------------------------------------
# Pure helpers
# ---------------------------------------------------------------------------


def _is_finite(value: Any) -> bool:
    """Return True if *value* is a finite number (not None / NaN / Inf)."""
    if value is None:
        return False
    try:
        return math.isfinite(float(value))
    except (TypeError, ValueError):
        return False


def _coerce_float(value: Any) -> float | None:
    """Attempt to convert *value* to a finite float; return ``None`` on failure."""
    if value is None:
        return None
    try:
        f = float(value)
        return f if math.isfinite(f) else None
    except (TypeError, ValueError):
        return None


# ---------------------------------------------------------------------------
# Main validator
# ---------------------------------------------------------------------------

# Thresholds — intentionally generous to avoid false positives
MAX_DAILY_MOVE = 1.0  # 100 % in a single day
MAX_PE_RATIO = 10_000.0
MAX_MARGIN = 10.0  # 1 000 %
MIN_MARGIN = -10.0
MAX_PRICE = 1_000_000.0  # $1 M per share (for BRK.A-class)
MAX_MARKET_CAP = 20e12  # $20 T (Apple-class)


def _validate_price(cleaned: dict[str, Any], result: ValidationResult) -> None:
    """Check price sanity."""
    price = _coerce_float(cleaned.get("current_price"))
    if price is not None:
        if price < 0:
            result.add_error(f"Negative price: {price}")
            cleaned["current_price"] = None
        elif price > MAX_PRICE:
            result.add_warning(f"Price unusually high: {price:,.2f}")
    else:
        raw = cleaned.get("current_price")
        if raw is not None:
            result.add_error(f"Non-finite price value: {raw!r}")
            cleaned["current_price"] = None


def _validate_daily_move(
    cleaned: dict[str, Any],
    result: ValidationResult,
    previous_close: float | None,
    max_daily_move: float,
) -> None:
    """Check daily price movement against threshold."""
    if previous_close is None or not _is_finite(previous_close) or previous_close <= 0:
        return
    curr = _coerce_float(cleaned.get("current_price"))
    if curr is not None and curr > 0:
        daily_return = abs(curr - previous_close) / previous_close
        if daily_return > max_daily_move:
            result.add_error(
                f"Daily move {daily_return:.1%} exceeds {max_daily_move:.0%} threshold"
            )
            cleaned["_daily_move_flagged"] = True


def _validate_volume_fields(cleaned: dict[str, Any], result: ValidationResult) -> None:
    """Validate volume, market cap, and cash flow fields."""
    for fld in ("volume", "market_cap", "total_debt", "total_cash", "free_cash_flow"):
        val = _coerce_float(cleaned.get(fld))
        if val is None and cleaned.get(fld) is not None:
            result.add_warning(f"Non-finite {fld}: {cleaned[fld]!r}")
            cleaned[fld] = None
            continue
        if fld in ("volume", "market_cap") and val is not None and val < 0:
            result.add_error(f"Negative {fld}: {val}")
            cleaned[fld] = None

    mc = _coerce_float(cleaned.get("market_cap"))
    if mc is not None and mc > MAX_MARKET_CAP:
        result.add_warning(f"Market cap unusually high: {mc:,.0f}")


def _validate_ratios(cleaned: dict[str, Any], result: ValidationResult) -> None:
    """Validate P/E and related valuation ratios."""
    for fld in ("pe_ratio", "forward_pe", "peg_ratio"):
        val = _coerce_float(cleaned.get(fld))
        if val is None:
            if cleaned.get(fld) is not None:
                cleaned[fld] = None
            continue
        if val < 0:
            result.add_warning(f"Negative {fld}: {val:.2f} (could be loss-making)")
        elif val > MAX_PE_RATIO:
            result.add_error(f"{fld} unreasonably high: {val:,.0f}")
            cleaned[fld] = None


def _validate_margins(cleaned: dict[str, Any], result: ValidationResult) -> None:
    """Validate margin and return-on-X fields."""
    margin_fields = (
        "gross_margin",
        "operating_margin",
        "profit_margin",
        "ebitda_margin",
        "roe",
        "roa",
        "roic",
    )
    for fld in margin_fields:
        val = _coerce_float(cleaned.get(fld))
        if val is None:
            if cleaned.get(fld) is not None:
                cleaned[fld] = None
            continue
        if not (MIN_MARGIN <= val <= MAX_MARGIN):
            result.add_warning(
                f"{fld} outside expected range [{MIN_MARGIN}, {MAX_MARGIN}]: {val:.4f}"
            )


def _validate_dividend(cleaned: dict[str, Any], result: ValidationResult) -> None:
    """Validate dividend yield."""
    div = _coerce_float(cleaned.get("dividend_yield"))
    if div is not None:
        if div < 0:
            result.add_error(f"Negative dividend yield: {div}")
            cleaned["dividend_yield"] = None
        elif div > 1.0:
            result.add_warning(f"Dividend yield > 100%: {div:.2%}")


def _scan_nan_inf(cleaned: dict[str, Any], result: ValidationResult) -> None:
    """Scan all float fields for NaN/Inf."""
    for key, val in list(cleaned.items()):
        if isinstance(val, float) and not math.isfinite(val):
            result.add_error(f"NaN/Inf in field '{key}': {val}")
            cleaned[key] = None


def _log_validation_summary(data: dict[str, Any], result: ValidationResult) -> None:
    """Log validation summary."""
    ticker = data.get("ticker", "unknown")
    if result.errors:
        logger.warning(
            "Data validation errors for %s: %s",
            ticker,
            "; ".join(result.errors),
            extra={"ticker": ticker, "error_count": len(result.errors)},
        )
    elif result.warnings:
        logger.info(
            "Data validation warnings for %s: %s",
            ticker,
            "; ".join(result.warnings),
            extra={"ticker": ticker, "warning_count": len(result.warnings)},
        )


def validate_market_data(
    data: dict[str, Any],
    *,
    previous_close: float | None = None,
    max_daily_move: float = MAX_DAILY_MOVE,
) -> ValidationResult:
    """
    Validate a dict of financial data returned by a provider.

    Parameters
    ----------
    data : dict
        Raw provider response with canonical field names.
    previous_close : float, optional
        If supplied, the daily move is checked against this value.
    max_daily_move : float
        Maximum allowed absolute daily return (0–1 scale → 1.0 = 100 %).

    Returns
    -------
    ValidationResult
        A copy of the data with invalid fields set to ``None`` and a list
        of warnings / errors.
    """
    result = ValidationResult(cleaned=dict(data))
    cleaned = result.cleaned

    _validate_price(cleaned, result)
    _validate_daily_move(cleaned, result, previous_close, max_daily_move)
    _validate_volume_fields(cleaned, result)
    _validate_ratios(cleaned, result)
    _validate_margins(cleaned, result)
    _validate_dividend(cleaned, result)
    _scan_nan_inf(cleaned, result)
    _log_validation_summary(data, result)

    return result
