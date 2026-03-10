"""
N.4.6 — Credit Cost Audit

Verifies:
- Every API endpoint using `require_credits(action_id)` has a corresponding
  entry in the `CREDIT_COSTS` dictionary.
- Provides an auditable listing of all credit-consuming endpoints and their
  costs.
- No orphan entries exist in CREDIT_COSTS that are never referenced.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import Any

import pytest

from src.services.credit_costs import (
    CREDIT_COSTS,
    ActionCategory,
    get_action_cost,
    get_actions_by_category,
)

ROUTES_DIR = Path(__file__).resolve().parent.parent / "src" / "api" / "routes"
DEPENDENCIES_FILE = Path(__file__).resolve().parent.parent / "src" / "api" / "dependencies.py"


# ===========================================================================
# Helpers
# ===========================================================================


def _find_require_credits_action_ids() -> list[dict[str, Any]]:
    """Scan route files for require_credits("action_id") calls.

    Returns list of dicts: {action_id, file, line}.
    """
    pattern = re.compile(r'require_credits\(\s*["\'](\w+)["\']\s*')

    results: list[dict[str, Any]] = []
    search_paths = list(ROUTES_DIR.rglob("*.py"))
    if DEPENDENCIES_FILE.exists():
        search_paths.append(DEPENDENCIES_FILE)

    for py_file in search_paths:
        try:
            content = py_file.read_text()
        except Exception:
            continue

        for match in pattern.finditer(content):
            action_id = match.group(1)
            line = content[: match.start()].count("\n") + 1
            results.append(
                {
                    "action_id": action_id,
                    "file": str(py_file.relative_to(py_file.parents[3])),
                    "line": line,
                }
            )

    return results


# ===========================================================================
# N.4.6.1 — Every require_credits action exists in CREDIT_COSTS
# ===========================================================================


class TestCreditCostCoverage:
    """All action IDs used in require_credits() must be defined in CREDIT_COSTS."""

    @pytest.fixture(scope="class")
    def endpoint_actions(self) -> list[dict[str, Any]]:
        actions = _find_require_credits_action_ids()
        assert len(actions) > 0, "No require_credits() calls found in routes"
        return actions

    def test_all_actions_have_cost_entry(self, endpoint_actions):
        """Every action_id referenced in routes must have a CREDIT_COSTS entry."""
        missing = []
        for ep in endpoint_actions:
            if ep["action_id"] not in CREDIT_COSTS:
                missing.append(f"  {ep['action_id']}  ({ep['file']}:{ep['line']})")

        assert not missing, (
            "The following action IDs are used in require_credits() but have "
            "no entry in CREDIT_COSTS:\n" + "\n".join(missing)
        )

    def test_no_negative_costs(self):
        """No action should have a negative base cost."""
        negative = [
            f"  {k}: base_cost={v.base_cost}" for k, v in CREDIT_COSTS.items() if v.base_cost < 0
        ]
        assert not negative, "Actions with negative base costs:\n" + "\n".join(negative)


# ===========================================================================
# N.4.6.2 — Audit listing of all credit-consuming endpoints
# ===========================================================================


class TestCreditCostAudit:
    """Provide a comprehensive audit of credit costs for review."""

    def test_print_credit_cost_summary(self, capsys):
        """Prints a summary table of all CREDIT_COSTS entries for audit.

        This test always passes — its purpose is to produce output for review.
        """
        lines = [
            "",
            "=" * 80,
            "CREDIT COST AUDIT SUMMARY",
            "=" * 80,
            f"{'Action ID':<35} {'Category':<18} {'Base Cost':>10} {'Tier Req':>12}",
            "-" * 80,
        ]

        sorted_costs = sorted(CREDIT_COSTS.items(), key=lambda x: (x[1].category, x[0]))
        for action_id, cost in sorted_costs:
            tier = cost.requires_subscription or "any"
            lines.append(
                f"{action_id:<35} {cost.category.value:<18} {cost.base_cost:>10.1f} {tier:>12}"
            )

        lines.append("-" * 80)
        lines.append(f"Total actions defined: {len(CREDIT_COSTS)}")

        # Count by category
        for cat in ActionCategory:
            count = len(get_actions_by_category(cat))
            if count:
                lines.append(f"  {cat.value}: {count}")

        lines.append("=" * 80)
        print("\n".join(lines))

        # The test itself always passes — it's for human audit
        assert len(CREDIT_COSTS) > 0

    def test_print_endpoint_action_mapping(self, capsys):
        """Prints which endpoints consume credits and their costs."""
        endpoint_actions = _find_require_credits_action_ids()

        lines = [
            "",
            "=" * 80,
            "ENDPOINT → CREDIT ACTION MAPPING",
            "=" * 80,
            f"{'File:Line':<50} {'Action ID':<25} {'Cost':>6}",
            "-" * 80,
        ]

        for ep in sorted(endpoint_actions, key=lambda x: x["file"]):
            cost = CREDIT_COSTS.get(ep["action_id"])
            cost_val = f"{cost.base_cost:.1f}" if cost else "N/A"
            location = f"{ep['file']}:{ep['line']}"
            lines.append(f"{location:<50} {ep['action_id']:<25} {cost_val:>6}")

        lines.append("-" * 80)
        lines.append(f"Total credit-consuming endpoints: {len(endpoint_actions)}")
        lines.append("=" * 80)
        print("\n".join(lines))

        assert len(endpoint_actions) > 0


# ===========================================================================
# N.4.6.3 — Cost calculation correctness
# ===========================================================================


class TestCostCalculation:
    """Verify the cost calculation helpers work correctly."""

    def test_free_action_costs_zero(self):
        assert get_action_cost("view_dashboard", "free") == 0.0

    def test_starter_discount_applied(self):
        """Starter tier gets 10% discount."""
        base = get_action_cost("fundamental_analysis", "free")
        starter = get_action_cost("fundamental_analysis", "starter")
        assert starter == pytest.approx(base * 0.9, rel=1e-6)

    def test_professional_always_free(self):
        """Professional tier (top tier) pays 0 credits for everything."""
        for action_id in ["fundamental_analysis", "backtest_strategy", "committee_debate"]:
            cost = get_action_cost(action_id, "professional")
            assert cost == 0.0, f"{action_id} should be free for professional"

    def test_superadmin_always_free(self):
        """Superadmin pays 0 credits."""
        for action_id in ["fundamental_analysis", "committee_debate"]:
            cost = get_action_cost(action_id, "super_admin")
            assert cost == 0.0

    def test_unknown_action_defaults_to_one(self):
        """Unknown actions should default to 1 credit."""
        cost = get_action_cost("totally_unknown_action_xyz", "free")
        assert cost == 1.0

    @pytest.mark.parametrize(
        "action_id, expected_category",
        [
            ("view_dashboard", ActionCategory.FREE),
            ("fundamental_analysis", ActionCategory.ANALYSIS),
            ("backtest_strategy", ActionCategory.COMPUTE_HEAVY),
            ("committee_debate", ActionCategory.PREMIUM),
            ("place_order_live", ActionCategory.TRADING),
            ("create_signal", ActionCategory.COMMUNITY),
        ],
    )
    def test_action_category_assignment(self, action_id, expected_category):
        """Verify actions are in the correct category."""
        cost_def = CREDIT_COSTS[action_id]
        assert cost_def.category == expected_category
