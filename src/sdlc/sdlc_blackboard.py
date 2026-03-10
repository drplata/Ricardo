"""
SDLC Blackboard

SDLC-namespaced wrapper over src/core/blackboard.py.

All keys are prefixed with "sdlc:<agent_name>:" to avoid collisions
with the existing multi-agent investment analysis blackboard.

The underlying Blackboard instance is shared; this wrapper simply
enforces the namespace and provides typed helpers for common keys.

Key scheme:
    sdlc:task_run_id            — UUID of the current pipeline run
    sdlc:trigger_source         — github | sentry | cli | scheduled
    sdlc:trigger_payload        — raw webhook/CLI payload dict
    sdlc:requirements_agent:output
    sdlc:design_agent:output
    sdlc:implementation_agent:output
    sdlc:test_agent:output
    sdlc:e2e_agent:output
    sdlc:review_agent:output
    sdlc:security_agent:output
    sdlc:compliance_agent:output
    sdlc:documentation_agent:output
    sdlc:deployment_agent:output
    sdlc:monitoring_agent:output
    sdlc:opus_plan              — Opus TaskPlan dict
    sdlc:deploy_decision        — approved | hold | aborted | rolled_back
    sdlc:run_cost_usd           — running total cost (float)
"""

from typing import Any

from src.core.blackboard import Blackboard
from src.utils.logger import get_logger

logger = get_logger(__name__)

_NAMESPACE = "sdlc"


class SDLCBlackboard:
    """
    SDLC-namespaced wrapper over the shared Blackboard.

    Uses the existing thread-safe Blackboard without modification.
    All keys are automatically namespaced to prevent collisions.
    """

    def __init__(self, blackboard: Blackboard) -> None:
        self._bb = blackboard

    # ------------------------------------------------------------------
    # Core operations
    # ------------------------------------------------------------------

    def set(self, key: str, value: Any) -> None:
        """Write a value under the SDLC namespace."""
        namespaced = f"{_NAMESPACE}:{key}"
        self._bb.set(namespaced, value)
        logger.debug("SDLCBlackboard.set: %s", namespaced)

    def get(self, key: str, default: Any = None) -> Any:
        """Read a value from the SDLC namespace."""
        return self._bb.get(f"{_NAMESPACE}:{key}", default)

    def delete(self, key: str) -> bool:
        """Delete a key from the SDLC namespace."""
        return self._bb.delete(f"{_NAMESPACE}:{key}")

    def has(self, key: str) -> bool:
        """Check if a key exists in the SDLC namespace."""
        return self._bb.has(f"{_NAMESPACE}:{key}")

    def get_all_sdlc(self) -> dict[str, Any]:
        """
        Return a copy of all SDLC-namespaced keys with the prefix stripped.
        Non-SDLC keys from the shared blackboard are excluded.
        """
        prefix = f"{_NAMESPACE}:"
        all_state = self._bb.get_all()
        return {k[len(prefix) :]: v for k, v in all_state.items() if k.startswith(prefix)}

    def clear_run(self) -> None:
        """
        Remove all SDLC keys from the blackboard.
        Call at the start of a new pipeline run to avoid stale data.
        """
        prefix = f"{_NAMESPACE}:"
        all_keys = self._bb.keys()
        for key in all_keys:
            if key.startswith(prefix):
                self._bb.delete(key)
        logger.info("SDLCBlackboard cleared for new run")

    # ------------------------------------------------------------------
    # Typed agent output helpers
    # ------------------------------------------------------------------

    def set_agent_output(self, agent_name: str, output: dict[str, Any]) -> None:
        """Store an agent's structured output dict."""
        self.set(f"{agent_name}:output", output)

    def get_agent_output(self, agent_name: str) -> dict[str, Any] | None:
        """Retrieve an agent's structured output dict."""
        return self.get(f"{agent_name}:output")

    # ------------------------------------------------------------------
    # Run-level helpers
    # ------------------------------------------------------------------

    def set_run_id(self, run_id: str) -> None:
        self.set("task_run_id", run_id)

    def get_run_id(self) -> str | None:
        return self.get("task_run_id")

    def set_trigger(self, source: str, payload: dict[str, Any]) -> None:
        self.set("trigger_source", source)
        self.set("trigger_payload", payload)

    def get_trigger_source(self) -> str | None:
        return self.get("trigger_source")

    def get_trigger_payload(self) -> dict[str, Any]:
        return self.get("trigger_payload", {})

    def set_opus_plan(self, plan: dict[str, Any]) -> None:
        self.set("opus_plan", plan)

    def get_opus_plan(self) -> dict[str, Any] | None:
        return self.get("opus_plan")

    def set_deploy_decision(self, decision: str) -> None:
        """decision: approved | hold | aborted | rolled_back"""
        self.set("deploy_decision", decision)

    def get_deploy_decision(self) -> str | None:
        return self.get("deploy_decision")

    def add_run_cost(self, cost_usd: float) -> float:
        """Increment the running cost total and return the new total."""
        current = self.get("run_cost_usd", 0.0)
        new_total = current + cost_usd
        self.set("run_cost_usd", new_total)
        return new_total

    def get_run_cost(self) -> float:
        return self.get("run_cost_usd", 0.0)
