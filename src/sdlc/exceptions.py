"""
SDLC System Exceptions

Custom exception hierarchy for the SDLC agentic control plane.
All exceptions inherit from SDLCError to allow catch-all handling
at the orchestrator boundary without masking unrelated errors.
"""


class SDLCError(Exception):
    """Base exception for all SDLC system errors."""


class BudgetExceededError(SDLCError):
    """
    Raised when an agent run would exceed the per-run cost cap.

    Attributes:
        current_cost_usd: Accumulated cost so far
        limit_usd: Configured cap (SDLC_MAX_COST_PER_RUN_USD)
    """

    def __init__(self, current_cost_usd: float, limit_usd: float) -> None:
        self.current_cost_usd = current_cost_usd
        self.limit_usd = limit_usd
        super().__init__(
            f"Run cost ${current_cost_usd:.4f} exceeds cap ${limit_usd:.4f}. "
            "Aborting without deployment."
        )


class ContextBudgetError(SDLCError):
    """
    Raised when context pruning cannot bring a Sonnet agent's prompt
    below the 110K-token budget even after removing all memories.
    """

    def __init__(self, agent_name: str, token_count: int, budget: int) -> None:
        self.agent_name = agent_name
        self.token_count = token_count
        self.budget = budget
        super().__init__(
            f"{agent_name}: irreducible context {token_count} tokens exceeds "
            f"budget {budget} tokens even with zero memories injected."
        )


class AgentFailureError(SDLCError):
    """
    Raised when an agent fails after exhausting its retry budget
    (max 2 re-invocations per agent per pipeline run).
    """

    def __init__(self, agent_name: str, reason: str) -> None:
        self.agent_name = agent_name
        self.reason = reason
        super().__init__(f"{agent_name} failed after max retries: {reason}")


class ComplianceBlockError(SDLCError):
    """
    Raised when ComplianceAgent returns a critical-severity finding.
    Deployment is unconditionally aborted; finding is stored in memory.
    """

    def __init__(self, regulation: str, reason: str) -> None:
        self.regulation = regulation
        self.reason = reason
        super().__init__(
            f"COMPLIANCE BLOCK [{regulation}]: {reason}. "
            "Deployment aborted. Finding stored in sdlc_memories."
        )


class SecurityBlockError(SDLCError):
    """
    Raised when SecurityAgent returns a critical-severity finding
    (e.g. leaked credential, OWASP critical, vulnerable dependency).
    """

    def __init__(self, finding: str) -> None:
        self.finding = finding
        super().__init__(
            f"SECURITY BLOCK: {finding}. Deployment aborted. Finding stored in sdlc_memories."
        )


class DeploymentError(SDLCError):
    """
    Raised when DeploymentAgent encounters a fatal error during
    git push, alembic upgrade, systemctl restart, or healthcheck.
    Rollback is attempted automatically.
    """

    def __init__(self, phase: str, detail: str) -> None:
        self.phase = phase
        self.detail = detail
        super().__init__(f"Deployment failed at phase '{phase}': {detail}")


class RollbackError(SDLCError):
    """
    Raised when an attempted rollback itself fails.
    Requires immediate human intervention.
    """

    def __init__(self, original_error: str, rollback_error: str) -> None:
        self.original_error = original_error
        self.rollback_error = rollback_error
        super().__init__(
            f"ROLLBACK FAILED — original: {original_error} | "
            f"rollback error: {rollback_error}. Manual intervention required."
        )


class ToolExecutionError(SDLCError):
    """
    Raised when an agent tool call fails (subprocess error, HTTP error, etc.).
    Contains the tool name and underlying error for structured logging.
    """

    def __init__(self, tool_name: str, detail: str) -> None:
        self.tool_name = tool_name
        self.detail = detail
        super().__init__(f"Tool '{tool_name}' failed: {detail}")


class WebhookVerificationError(SDLCError):
    """
    Raised when an incoming webhook HMAC-SHA256 signature is invalid.
    The request is rejected with HTTP 403.
    """

    def __init__(self, source: str, detail: str = "") -> None:
        self.source = source
        self.detail = detail
        msg = f"Webhook from '{source}' failed HMAC-SHA256 verification"
        if detail:
            msg += f": {detail}"
        super().__init__(msg + ".")


class SDLCDisabledError(SDLCError):
    """
    Raised when an SDLC entry point is invoked but SDLC_ENABLED=false.
    """

    def __init__(self) -> None:
        super().__init__(
            "SDLC system is disabled (SDLC_ENABLED=false). Set SDLC_ENABLED=true to activate."
        )
