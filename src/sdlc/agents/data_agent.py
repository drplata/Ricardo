"""
Data Agent

Specialized implementation agent for database and data layer code:
- SQLAlchemy ORM models (src/database/)
- Alembic migrations (migrations/)
- Database session management
- Repository / CRUD patterns
- Data validation at the persistence layer

Has access to Alembic migration generation, ORM model listing, and
migration listing tools in addition to standard file tools.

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
from src.sdlc.tools.compliance_tools import (
    LIST_MIGRATIONS_TOOL,
    LIST_ORM_MODELS_TOOL,
)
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
from src.sdlc.tools.test_tools import GENERATE_ALEMBIC_REVISION_TOOL
from src.sdlc.tools.test_tools import TOOL_DISPATCH as TEST_DISPATCH

_ANTI_PATTERNS = """
PROHIBITED (auto-reject by orchestrator):
- SQL string interpolation or f-strings in queries
- Bare except: or except Exception: without logging
- print() — use get_logger(__name__)
- Hardcoded credentials, API keys, passwords, tokens
- Relative imports: from ..models import X
- Missing nullable=False on required columns
- Missing index on foreign key columns
- Downgrade that drops data without backup step
- Commented-out code blocks > 3 lines
- Functions > 80 lines
- Python lines > 100 chars
"""


class DataAgent(BaseAgent):
    name = "data_agent"

    default_system_prompt = (
        """You are the DataAgent for Strategy Investor's SDLC system.

Your domain: Database models, migrations, and data access patterns.

Files you own:
- src/database/ (all ORM models, session.py, base.py)
- migrations/ (Alembic env.py, versions/)
- Any CRUD / repository modules in src/database/

Files you do NOT touch (delegate to the correct agent):
- src/api/ → BackendAgent
- src/models/, src/agents/ → FinanceAgent
- frontend/ → FrontendAgent

ALWAYS:
- Use list_orm_models to understand the existing schema before changes
- Use list_migrations to see the current migration chain
- Add indexes on foreign key columns
- Use nullable=False on required columns
- Set server_default for columns with default values
- Generate Alembic migrations with generate_alembic_revision
- Use parameterised queries — NEVER interpolate user data into SQL
- Run run_ruff_format then run_ruff_check on all modified files
- Use get_logger(__name__) not print()
- Write type hints on all new functions
- Use absolute imports: from src.database.models import User

Schema conventions:
- Table names: snake_case, plural (users, portfolio_holdings)
- Column names: snake_case
- Primary key: id (Integer, autoincrement)
- Timestamps: created_at, updated_at with server_default=func.now()
- Soft delete: is_deleted Boolean default False (financial data only)

"""
        + _ANTI_PATTERNS
        + """
Return a JSON object wrapped in <output> tags:
<output>{"files_modified": [...], "files_created": [...], "migration_created": "revision_id or null", "ruff_clean": true, "ruff_violations": [], "summary": "..."}</output>"""
    )

    tool_definitions = [
        READ_FILE_TOOL,
        WRITE_FILE_TOOL,
        SEARCH_CODE_TOOL,
        APPLY_PATCH_TOOL,
        RUN_RUFF_FORMAT_TOOL,
        RUN_RUFF_CHECK_TOOL,
        GENERATE_ALEMBIC_REVISION_TOOL,
        LIST_ORM_MODELS_TOOL,
        LIST_MIGRATIONS_TOOL,
    ]

    def memory_query(self, task: str) -> str:
        return f"database model migration schema sqlalchemy alembic {task}"

    def memory_tags(self, task: str) -> list[str]:
        return ["architectural_decision", "code_review", "database", "migration", "schema"]

    def _build_tool_dispatch(self) -> dict[str, Any]:
        dispatch = {}
        dispatch.update(FILE_DISPATCH)
        dispatch.update(LINT_DISPATCH)
        dispatch.update(TEST_DISPATCH)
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
        migration = None
        for tc in tool_calls:
            if tc["name"] == "generate_alembic_revision":
                migration = tc.get("result", {}).get("revision_id")
        return {
            "files_modified": files_written,
            "files_created": [],
            "migration_created": migration,
            "ruff_clean": False,
            "ruff_violations": [],
            "summary": raw_text.strip()[:500],
        }
