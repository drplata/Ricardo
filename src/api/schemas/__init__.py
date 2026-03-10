"""
schemas package — re-exports every schema class so that
  ``from src.api.schemas import X``
works identically regardless of where X is defined.

Domain-specific sub-modules (e.g. ``from src.api.schemas.broker_schemas import Y``)
are also importable directly.
"""

# --- foundational types, enums, base models ---
# --- domain schemas (pre-existing sub-modules) ---
from src.api.schemas.alert_schemas import *  # noqa: F401,F403

# --- domain schemas (new, split from monolithic schemas.py) ---
from src.api.schemas.analysis_response_schemas import *  # noqa: F401,F403
from src.api.schemas.analytics_schemas import *  # noqa: F401,F403
from src.api.schemas.base_schemas import *  # noqa: F401,F403
from src.api.schemas.billing_schemas import *  # noqa: F401,F403
from src.api.schemas.broker_schemas import *  # noqa: F401,F403
from src.api.schemas.chat_schemas import *  # noqa: F401,F403
from src.api.schemas.compliance_schemas import *  # noqa: F401,F403
from src.api.schemas.market_schemas import *  # noqa: F401,F403
from src.api.schemas.misc_schemas import *  # noqa: F401,F403
from src.api.schemas.options_schemas import *  # noqa: F401,F403
from src.api.schemas.portfolio_schemas import *  # noqa: F401,F403
from src.api.schemas.strategy_schemas import *  # noqa: F401,F403
from src.api.schemas.trade_schemas import *  # noqa: F401,F403
from src.api.schemas.user_schemas import *  # noqa: F401,F403
