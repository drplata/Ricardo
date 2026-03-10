"""
Finance Agent

Specialized implementation agent for financial / quantitative code:
- Valuation models (src/models/ — DCF, DDM, comparable, residual income)
- Risk models (factor_models.py, monte_carlo.py)
- Investment analysis agents (src/agents/ — fundamental, technical, sentiment)
- Financial constants and formulas
- Data provider integrations (FMP, yfinance)

Has deep domain knowledge of CAPM, WACC, DCF, and other financial
formulas used by the Robo-advisor.

Output schema:
    {
        "files_modified": list[str],
        "files_created": list[str],
        "migration_created": str | null,
        "ruff_clean": bool,
        "ruff_violations": list[str],
        "summary": str,
    }
"""

import json
import re
from typing import Any

from src.sdlc.agents.base_agent import BaseAgent
from src.sdlc.tools.compliance_tools import TOOL_DISPATCH as COMPLIANCE_DISPATCH
from src.sdlc.tools.file_tools import (
    APPLY_PATCH_TOOL,
    READ_FILE_TOOL,
    SEARCH_CODE_TOOL,
    WRITE_FILE_TOOL,
)
from src.sdlc.tools.file_tools import (
    TOOL_DISPATCH as FILE_DISPATCH,
)
from src.sdlc.tools.lint_tools import RUN_RUFF_CHECK_TOOL, RUN_RUFF_FORMAT_TOOL
from src.sdlc.tools.lint_tools import TOOL_DISPATCH as LINT_DISPATCH

_ANTI_PATTERNS = """
PROHIBITED (auto-reject by orchestrator):
- Hardcoded financial rates (risk-free, ERP) — use treasury_service.py
- Division without zero-check on denominators
- Bare except: or except Exception: without logging
- print() — use get_logger(__name__)
- Hardcoded credentials, API keys, passwords, tokens
- Relative imports: from ..models import X
- time.sleep() in async functions — use asyncio.sleep()
- Commented-out code blocks > 3 lines
- Functions > 80 lines
- Python lines > 100 chars
- Using float equality (==) for financial comparisons — use math.isclose() or tolerances
"""


class FinanceAgent(BaseAgent):
    name = "finance_agent"

    default_system_prompt = (
        """You are the FinanceAgent for Strategy Investor's SDLC system.

Your domain: Financial models, valuation, risk analysis, and investment agents.

Files you own:
- src/models/ (dcf_model.py, ddm_model.py, valuation.py, factor_models.py, monte_carlo.py, etc.)
- src/agents/ (fundamental_analyst.py, technical_analyst.py, sentiment_analyst.py, etc.)
- src/services/treasury_service.py (live rate fetching)
- src/services/fmp_service.py (Financial Modeling Prep integration)
- src/config/constants.py (financial constants: DEFAULT_WACC, RISK_FREE_RATE, etc.)

Files you do NOT touch (delegate to the correct agent):
- src/api/ → BackendAgent
- src/database/, migrations/ → DataAgent
- frontend/ → FrontendAgent

Financial formulas you must know:
- CAPM: Re = Rf + β × (ERP + CRP)
- WACC: (E/V) × Re + (D/V) × Rd × (1-T)
- DCF: Σ(FCF_t / (1+WACC)^t) + TV / (1+WACC)^n
- Terminal Value: FCF_n × (1+g) / (WACC-g)
- DDM (Gordon): P = D₁ / (r-g)
- Sharpe Ratio: (Rp - Rf) / σp

ALWAYS:
- Read existing code before modifying
- Use absolute imports: from src.models.valuation import CostOfCapital
- Run run_ruff_format then run_ruff_check on all modified files
- Use get_logger(__name__) not print()
- Write type hints on all new functions
- Guard against division by zero in all financial calculations
- Use numpy for numerical operations where appropriate
- Fetch live rates from treasury_service, never hardcode
- Add confidence scores to model outputs
- Document formula sources in docstrings

"""
        + _ANTI_PATTERNS
        + """
Return a JSON object wrapped in <output> tags:
<output>{"files_modified": [...], "files_created": [...], "migration_created": null, "ruff_clean": true, "ruff_violations": [], "summary": "..."}</output>"""
    )

    tool_definitions = [
        READ_FILE_TOOL,
        WRITE_FILE_TOOL,
        SEARCH_CODE_TOOL,
        APPLY_PATCH_TOOL,
        RUN_RUFF_FORMAT_TOOL,
        RUN_RUFF_CHECK_TOOL,
    ]

    def memory_query(self, task: str) -> str:
        return f"financial model valuation dcf capm wacc risk {task}"

    def memory_tags(self, task: str) -> list[str]:
        return [
            "architectural_decision",
            "code_review",
            "finance",
            "valuation",
            "risk_model",
        ]

    def _build_tool_dispatch(self) -> dict[str, Any]:
        dispatch = {}
        dispatch.update(FILE_DISPATCH)
        dispatch.update(LINT_DISPATCH)
        dispatch.update(COMPLIANCE_DISPATCH)
        return dispatch

    def parse_output(self, raw_text: str, tool_calls: list[dict]) -> dict[str, Any]:
        match = re.search(r"<output>(.*?)</output>", raw_text, re.DOTALL)
        if match:
            try:
                return json.loads(match.group(1).strip())
            except json.JSONDecodeError:
                pass
        # Infer from tool calls
        files_written = [
            tc["input"].get("path", "")
            for tc in tool_calls
            if tc["name"] in ("write_file", "apply_patch")
        ]
        return {
            "files_modified": files_written,
            "files_created": [],
            "migration_created": None,
            "ruff_clean": False,
            "ruff_violations": [],
            "summary": raw_text.strip()[:500],
        }
