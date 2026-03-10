"""
Compliance Audit Bridge — writes to ComplianceAuditLog from trade flows.

The existing ``ComplianceService`` has generic ``log_*`` helpers, but
nothing actually calls them from the broker routes.  This thin bridge
provides *trade-specific* one-liner functions that broker routes can
call after every order execution, suitability check, or disclosure event.

These writes satisfy:
  • FINRA Rule 4511 — 7-year record retention for trade records
  • SEC Rule 17a-4 — electronic records preservation
  • SEC Reg BI §2 — documentation of recommendation basis
  • MiFID II Art. 25(6) — suitability records
"""

from __future__ import annotations

import logging
from datetime import UTC, datetime
from typing import Any

from src.database.ai_models import (
    ComplianceCategory,
    ComplianceEventType,
)
from src.services.compliance_service import ComplianceService

logger = logging.getLogger(__name__)

# Module-level singleton (lazy)
_bridge: ComplianceService | None = None


def _svc() -> ComplianceService:
    global _bridge
    if _bridge is None:
        _bridge = ComplianceService()
    return _bridge


# ── Trade Events ─────────────────────────────────────────────────────────────


def log_order_placed(
    user_id: int,
    order_id: str,
    symbol: str,
    side: str,
    quantity: float,
    order_type: str,
    execution_mode: str,
    *,
    estimated_total: float = 0.0,
    adapter_name: str = "unknown",
) -> None:
    """Log an order placement to the immutable compliance audit log."""
    try:
        _svc().log_event(
            event_type=ComplianceEventType.ORDER_PLACED,
            category=ComplianceCategory.TRADING,
            actor_type="user",
            actor_id=str(user_id),
            details={
                "order_id": order_id,
                "symbol": symbol,
                "side": side,
                "quantity": quantity,
                "order_type": order_type,
                "execution_mode": execution_mode,
                "estimated_total": estimated_total,
                "adapter": adapter_name,
                "timestamp": datetime.now(UTC).isoformat(),
            },
            resource_type="order",
            resource_id=order_id,
            requires_reporting=execution_mode == "live",
        )
    except Exception:
        logger.exception("Failed to write compliance audit log for order_placed")


def log_order_filled(
    user_id: int,
    order_id: str,
    symbol: str,
    filled_qty: float,
    filled_price: float,
    execution_mode: str,
) -> None:
    """Log an order fill to the compliance audit log."""
    try:
        _svc().log_event(
            event_type=ComplianceEventType.ORDER_FILLED,
            category=ComplianceCategory.TRADING,
            actor_type="system",
            actor_id="broker_adapter",
            details={
                "order_id": order_id,
                "symbol": symbol,
                "filled_qty": filled_qty,
                "filled_price": filled_price,
                "execution_mode": execution_mode,
                "timestamp": datetime.now(UTC).isoformat(),
            },
            resource_type="order",
            resource_id=order_id,
            requires_reporting=execution_mode == "live",
        )
    except Exception:
        logger.exception("Failed to write compliance audit log for order_filled")


# ── Suitability ──────────────────────────────────────────────────────────────


def log_suitability_gate(
    user_id: int,
    *,
    passed: bool,
    risk_profile: str | None,
    failures: list[dict] | None = None,
) -> None:
    """Log a pre-trade suitability gate check."""
    try:
        _svc().log_event(
            event_type=ComplianceEventType.SUITABILITY_ASSESSMENT,
            category=ComplianceCategory.SUITABILITY,
            actor_type="system",
            actor_id="compliance_gates",
            details={
                "passed": passed,
                "risk_profile": risk_profile,
                "failures": failures or [],
                "timestamp": datetime.now(UTC).isoformat(),
            },
            resource_type="user",
            resource_id=str(user_id),
        )
    except Exception:
        logger.exception("Failed to write compliance audit log for suitability gate")


# ── Disclosures ──────────────────────────────────────────────────────────────


def log_disclosure_acknowledged(
    user_id: int,
    disclosure_type: str,
    disclosure_version: str,
) -> None:
    """Log user acknowledgment of a risk/regulatory disclosure."""
    try:
        _svc().log_event(
            event_type=ComplianceEventType.DISCLOSURE_ACKNOWLEDGED,
            category=ComplianceCategory.DISCLOSURE,
            actor_type="user",
            actor_id=str(user_id),
            details={
                "disclosure_type": disclosure_type,
                "version": disclosure_version,
                "acknowledged_at": datetime.now(UTC).isoformat(),
            },
            resource_type="user",
            resource_id=str(user_id),
        )
    except Exception:
        logger.exception("Failed to write compliance audit log for disclosure_ack")


def log_disclosure_presented(
    user_id: int,
    disclosure_type: str,
    disclosure_version: str,
) -> None:
    """Log that a disclosure/document was presented to the user."""
    try:
        _svc().log_event(
            event_type=ComplianceEventType.DISCLOSURE_PRESENTED,
            category=ComplianceCategory.DISCLOSURE,
            actor_type="system",
            actor_id="compliance_service",
            details={
                "disclosure_type": disclosure_type,
                "version": disclosure_version,
                "presented_at": datetime.now(UTC).isoformat(),
            },
            resource_type="user",
            resource_id=str(user_id),
        )
    except Exception:
        logger.exception("Failed to write compliance audit log for disclosure_presented")


# ── Regulatory Document Delivery ─────────────────────────────────────────────


def log_document_delivery(
    user_id: int,
    document_type: str,
    document_version: str,
    delivery_method: str = "electronic",
) -> None:
    """
    Log delivery of a regulatory document (Form CRS, ADV Part 2A, etc.).

    SEC requires documentation that these forms were delivered to clients.
    """
    try:
        _svc().log_event(
            event_type=ComplianceEventType.DISCLOSURE_PRESENTED,
            category=ComplianceCategory.DISCLOSURE,
            actor_type="system",
            actor_id="document_delivery",
            details={
                "document_type": document_type,
                "document_version": document_version,
                "delivery_method": delivery_method,
                "delivered_at": datetime.now(UTC).isoformat(),
            },
            resource_type="user",
            resource_id=str(user_id),
            requires_reporting=True,
        )
    except Exception:
        logger.exception("Failed to write compliance audit log for document delivery")


# ── Settings Change ──────────────────────────────────────────────────────────


def log_settings_change(
    user_id: int,
    setting_name: str,
    old_value: Any,
    new_value: Any,
) -> None:
    """Log a user settings change (risk profile, jurisdiction, etc.)."""
    try:
        _svc().log_event(
            event_type=ComplianceEventType.SETTINGS_CHANGE,
            category=ComplianceCategory.SETTINGS,
            actor_type="user",
            actor_id=str(user_id),
            details={
                "setting": setting_name,
                "old_value": str(old_value) if old_value else None,
                "new_value": str(new_value) if new_value else None,
                "changed_at": datetime.now(UTC).isoformat(),
            },
            resource_type="user",
            resource_id=str(user_id),
        )
    except Exception:
        logger.exception("Failed to write compliance audit log for settings change")
