"""
Database Query Helpers

Provides optimized query patterns with eager loading to prevent N+1 queries.

Usage:
    from src.database.query_helpers import (
        get_user_with_portfolios,
        get_portfolio_with_investments,
        get_user_with_all_data
    )

    # Single optimized query instead of N+1
    user = get_user_with_portfolios(session, user_id=123)
    for portfolio in user.portfolios:  # No additional queries
        logger.debug(portfolio.name)

Note: Always prefer these helpers over raw session.query() calls when
fetching related data to avoid the N+1 query problem.
"""

from typing import Any

from sqlalchemy.orm import Session, joinedload, selectinload

from .models import AnalysisResult, Investment, User, UserPortfolio, Watchlist
from .strategy_models import InvestmentStrategy, UserStrategyPreference

# Lazy imports for broker models (only loaded when broker helpers are called)
_broker_models_loaded = False
_BrokerConnection = None
_PaperTradingAccount = None
_SyncedPosition = None
_RebalancePreferences = None
_RebalanceAction = None


def _load_broker_models():
    global _broker_models_loaded, _BrokerConnection, _PaperTradingAccount
    global _SyncedPosition, _RebalancePreferences, _RebalanceAction
    if not _broker_models_loaded:
        from .broker_models import (
            BrokerConnection,
            PaperTradingAccount,
            RebalanceAction,
            RebalancePreferences,
            SyncedPosition,
        )

        _BrokerConnection = BrokerConnection
        _PaperTradingAccount = PaperTradingAccount
        _SyncedPosition = SyncedPosition
        _RebalancePreferences = RebalancePreferences
        _RebalanceAction = RebalanceAction
        _broker_models_loaded = True


# =============================================================================
# USER QUERIES WITH EAGER LOADING
# =============================================================================


def get_user_by_id(session: Session, user_id: int) -> User | None:
    """
    Get user by ID (no eager loading, just the user).
    Use this when you only need user data without relationships.
    """
    return session.query(User).filter(User.id == user_id).first()


def get_user_with_portfolios(session: Session, user_id: int) -> User | None:
    """
    Get user with all portfolios eagerly loaded.

    Prevents N+1 when iterating over user.portfolios.
    """
    return (
        session.query(User).options(joinedload(User.portfolios)).filter(User.id == user_id).first()
    )


def get_user_with_watchlists(session: Session, user_id: int) -> User | None:
    """
    Get user with all watchlists and their stocks eagerly loaded.

    Prevents N+1 when iterating over watchlists and their items.
    """
    return (
        session.query(User)
        .options(selectinload(User.watchlists).selectinload(Watchlist.stocks))
        .filter(User.id == user_id)
        .first()
    )


def get_user_with_all_data(session: Session, user_id: int) -> User | None:
    """
    Get user with all related data eagerly loaded.

    Loads: portfolios, watchlists (with stocks), analysis history.
    Use sparingly - only when you need everything.
    """
    return (
        session.query(User)
        .options(
            selectinload(User.portfolios).selectinload(UserPortfolio.investments),
            selectinload(User.watchlists).selectinload(Watchlist.stocks),
            selectinload(User.analysis_history),
        )
        .filter(User.id == user_id)
        .first()
    )


# =============================================================================
# PORTFOLIO QUERIES WITH EAGER LOADING
# =============================================================================


def get_portfolio_by_id(session: Session, portfolio_id: int) -> UserPortfolio | None:
    """
    Get portfolio by ID with investments eagerly loaded.

    This is the most common portfolio query - always load investments.
    """
    return (
        session.query(UserPortfolio)
        .options(joinedload(UserPortfolio.investments))
        .filter(UserPortfolio.id == portfolio_id)
        .first()
    )


def get_portfolio_with_owner(session: Session, portfolio_id: int) -> UserPortfolio | None:
    """
    Get portfolio with owner and investments.

    Useful when you need to check ownership and display holdings.
    """
    return (
        session.query(UserPortfolio)
        .options(
            joinedload(UserPortfolio.user),
            joinedload(UserPortfolio.investments),
        )
        .filter(UserPortfolio.id == portfolio_id)
        .first()
    )


def get_user_portfolios(session: Session, user_id: int) -> list[UserPortfolio]:
    """
    Get all portfolios for a user with investments eagerly loaded.

    Returns list instead of single object.
    """
    return (
        session.query(UserPortfolio)
        .options(joinedload(UserPortfolio.investments))
        .filter(UserPortfolio.user_id == user_id)
        .all()
    )


def get_portfolios_with_strategy(session: Session, strategy_id: int) -> list[UserPortfolio]:
    """
    Get all portfolios using a specific investment strategy.
    """
    return (
        session.query(UserPortfolio)
        .options(
            joinedload(UserPortfolio.investments),
            joinedload(UserPortfolio.user),
        )
        .filter(UserPortfolio.strategy_id == strategy_id)
        .all()
    )


# =============================================================================
# INVESTMENT/HOLDINGS QUERIES
# =============================================================================


def get_investments_by_portfolio(session: Session, portfolio_id: int) -> list[Investment]:
    """
    Get all investments for a portfolio with portfolio owner info.
    """
    return (
        session.query(Investment)
        .options(joinedload(Investment.portfolio).joinedload(UserPortfolio.user))
        .filter(Investment.portfolio_id == portfolio_id)
        .all()
    )


def get_investments_by_ticker(session: Session, ticker: str) -> list[Investment]:
    """
    Get all investments across portfolios for a specific ticker.

    Useful for finding all users holding a particular stock.
    """
    return (
        session.query(Investment)
        .options(joinedload(Investment.portfolio).joinedload(UserPortfolio.user))
        .filter(Investment.ticker == ticker)
        .all()
    )


# =============================================================================
# WATCHLIST QUERIES
# =============================================================================


def get_watchlist_by_id(session: Session, watchlist_id: int) -> Watchlist | None:
    """
    Get watchlist with all stocks eagerly loaded.
    """
    return (
        session.query(Watchlist)
        .options(joinedload(Watchlist.stocks))
        .filter(Watchlist.id == watchlist_id)
        .first()
    )


def get_user_watchlists(session: Session, user_id: int) -> list[Watchlist]:
    """
    Get all watchlists for a user with stocks eagerly loaded.
    """
    return (
        session.query(Watchlist)
        .options(joinedload(Watchlist.stocks))
        .filter(Watchlist.user_id == user_id)
        .all()
    )


# =============================================================================
# STRATEGY QUERIES
# =============================================================================


def get_strategy_with_preferences(session: Session, strategy_id: int) -> InvestmentStrategy | None:
    """
    Get strategy with factors and asset classes eagerly loaded.
    """
    return (
        session.query(InvestmentStrategy)
        .options(
            selectinload(InvestmentStrategy.factors),
            selectinload(InvestmentStrategy.asset_classes),
        )
        .filter(InvestmentStrategy.id == strategy_id)
        .first()
    )


def get_user_strategy_preferences(session: Session, user_id: int) -> list[UserStrategyPreference]:
    """
    Get all strategy preferences for a user.
    """
    return (
        session.query(UserStrategyPreference)
        .filter(UserStrategyPreference.user_id == user_id)
        .all()
    )


def get_strategies_by_risk_level(
    session: Session,
    risk_level: Any,  # RiskLevel enum
    include_inactive: bool = False,
) -> list[InvestmentStrategy]:
    """
    Get all strategies matching a risk level.
    """
    query = session.query(InvestmentStrategy).filter(InvestmentStrategy.risk_level == risk_level)

    if not include_inactive:
        query = query.filter(InvestmentStrategy.is_active.is_(True))

    return query.all()


# =============================================================================
# ANALYSIS QUERIES
# =============================================================================


def get_recent_analyses(session: Session, user_id: int, limit: int = 10) -> list[AnalysisResult]:
    """
    Get recent analysis results for a user.
    """
    return (
        session.query(AnalysisResult)
        .filter(AnalysisResult.user_id == user_id)
        .order_by(AnalysisResult.analyzed_at.desc())
        .limit(limit)
        .all()
    )


def get_analyses_by_ticker(session: Session, ticker: str, limit: int = 10) -> list[AnalysisResult]:
    """
    Get recent analyses for a specific ticker.
    """
    return (
        session.query(AnalysisResult)
        .filter(AnalysisResult.ticker == ticker)
        .order_by(AnalysisResult.analyzed_at.desc())
        .limit(limit)
        .all()
    )


# =============================================================================
# BULK/BATCH OPERATIONS
# =============================================================================


def get_users_batch(
    session: Session, user_ids: list[int], with_portfolios: bool = False
) -> list[User]:
    """
    Efficiently load multiple users in a single query.

    Use this instead of looping with get_user_by_id().
    """
    query = session.query(User).filter(User.id.in_(user_ids))

    if with_portfolios:
        query = query.options(selectinload(User.portfolios))

    return query.all()


def get_portfolios_batch(
    session: Session, portfolio_ids: list[int], with_investments: bool = True
) -> list[UserPortfolio]:
    """
    Efficiently load multiple portfolios in a single query.
    """
    query = session.query(UserPortfolio).filter(UserPortfolio.id.in_(portfolio_ids))

    if with_investments:
        query = query.options(selectinload(UserPortfolio.investments))

    return query.all()


# =============================================================================
# OWNERSHIP-AWARE HELPERS
# =============================================================================


def get_owned_portfolio(
    session: Session,
    portfolio_id: int | str,
    user_id: int | str,
) -> UserPortfolio | None:
    """
    Get a portfolio by ID, enforcing ownership.

    This is the most common portfolio access pattern in route handlers:
    fetch-by-id + verify user_id in a single query.  No eager-loading of
    the ``investments`` relationship because the JSON ``positions`` column
    is used instead by the majority of callers.
    """
    return (
        session.query(UserPortfolio)
        .filter(
            UserPortfolio.id == portfolio_id,
            UserPortfolio.user_id == user_id,
        )
        .first()
    )


def get_owned_watchlist(
    session: Session,
    watchlist_id: int | str,
    user_id: int | str,
) -> Watchlist | None:
    """
    Get a watchlist by ID, enforcing ownership, with stocks eagerly loaded.
    """
    return (
        session.query(Watchlist)
        .options(joinedload(Watchlist.stocks))
        .filter(
            Watchlist.id == watchlist_id,
            Watchlist.user_id == user_id,
        )
        .first()
    )


# =============================================================================
# STRATEGY HELPERS
# =============================================================================


def get_strategy_by_id_or_slug(
    session: Session,
    id_or_slug: str,
) -> InvestmentStrategy | None:
    """
    Resolve a strategy by UUID *or* slug in a single query.

    Tries UUID parsing first; falls back to slug lookup.  Eagerly loads
    ``factors`` and ``asset_classes`` when available.
    """
    import uuid as _uuid

    try:
        _uuid.UUID(id_or_slug)
        filt = InvestmentStrategy.id == id_or_slug
    except ValueError:
        filt = InvestmentStrategy.slug == id_or_slug

    return (
        session.query(InvestmentStrategy)
        .options(
            selectinload(InvestmentStrategy.factors),
            selectinload(InvestmentStrategy.asset_classes),
        )
        .filter(filt)
        .first()
    )


# =============================================================================
# BROKER-MODEL HELPERS
# =============================================================================


def get_broker_connection(
    session: Session,
    user_id: int | str,
    provider: str | None = None,
) -> "Any | None":
    """
    Get a user's broker connection, optionally filtered by provider.

    Returns the first matching ``BrokerConnection`` row.
    """
    _load_broker_models()
    query = session.query(_BrokerConnection).filter(
        _BrokerConnection.user_id == user_id,
    )
    if provider is not None:
        query = query.filter(_BrokerConnection.provider == provider)
    return query.first()


def get_broker_connections(
    session: Session,
    user_id: int | str,
) -> list:
    """
    Get all broker connections for a user.
    """
    _load_broker_models()
    return session.query(_BrokerConnection).filter(_BrokerConnection.user_id == user_id).all()


def get_paper_trading_account(
    session: Session,
    user_id: int | str,
) -> "Any | None":
    """
    Get a user's paper-trading account.
    """
    _load_broker_models()
    return (
        session.query(_PaperTradingAccount).filter(_PaperTradingAccount.user_id == user_id).first()
    )


def get_rebalance_preferences(
    session: Session,
    user_id: int | str,
) -> "Any | None":
    """
    Get rebalance preferences for a user.
    """
    _load_broker_models()
    return (
        session.query(_RebalancePreferences)
        .filter(_RebalancePreferences.user_id == user_id)
        .first()
    )


def get_synced_positions(
    session: Session,
    user_id: int | str,
) -> list:
    """
    Get all synced positions for a user.
    """
    _load_broker_models()
    return session.query(_SyncedPosition).filter(_SyncedPosition.user_id == user_id).all()


def get_rebalance_action(
    session: Session,
    action_id: int | str,
    user_id: int | str | None = None,
) -> "Any | None":
    """
    Get a rebalance action by ID, optionally scoped to a user.
    """
    _load_broker_models()
    query = session.query(_RebalanceAction).filter(_RebalanceAction.id == action_id)
    if user_id is not None:
        query = query.filter(_RebalanceAction.user_id == user_id)
    return query.first()
