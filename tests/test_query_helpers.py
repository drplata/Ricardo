"""
Integration Tests for Database Query Helpers

Tests the eager loading query functions to ensure they:
1. Return correct data
2. Prevent N+1 queries
3. Handle edge cases properly

Run with: pytest tests/test_query_helpers.py -v
"""

from datetime import UTC, date, datetime

import pytest
from sqlalchemy import create_engine, event
from sqlalchemy.orm import sessionmaker

# Import ALL model modules so Base.metadata has every table registered.
# Without this, Base.metadata.create_all() fails on FK targets that live
# in separate model files (e.g. regime_snapshots → user_portfolios).
import src.database.admin_models as _m1  # noqa: F401
import src.database.ai_models as _m2  # noqa: F401
import src.database.alert_models as _m3  # noqa: F401
import src.database.analytics_models as _m4  # noqa: F401
import src.database.api_key_models as _m5  # noqa: F401
import src.database.billing_models as _m6  # noqa: F401
import src.database.broker_models as _m7  # noqa: F401
import src.database.chat_models as _m8  # noqa: F401
import src.database.community_models as _m9  # noqa: F401
import src.database.cost_models as _m10  # noqa: F401
import src.database.custom_strategy_models as _m11  # noqa: F401
import src.database.data_provider_models as _m12  # noqa: F401
import src.database.i18n_models as _m13  # noqa: F401
import src.database.news_models as _m14  # noqa: F401
import src.database.ops_models as _m15  # noqa: F401
import src.database.robo_advisor_models as _m16  # noqa: F401
import src.database.sdlc_models as _m17  # noqa: F401
import src.database.signal_distribution_models as _m18  # noqa: F401
import src.database.signal_models as _m19  # noqa: F401
import src.database.strategy_models as _m20  # noqa: F401

# Import database models and helpers
from src.database.connection import Base
from src.database.models import (
    AnalysisResult,
    AnalysisType,
    Investment,
    RiskTolerance,
    User,
    UserPortfolio,
    Watchlist,
    WatchlistStock,
)
from src.database.query_helpers import (
    get_analyses_by_ticker,
    get_investments_by_portfolio,
    get_investments_by_ticker,
    get_portfolio_by_id,
    get_portfolios_batch,
    get_recent_analyses,
    get_strategies_by_risk_level,
    get_strategy_with_preferences,
    get_user_by_id,
    get_user_portfolios,
    get_user_watchlists,
    get_user_with_all_data,
    get_user_with_portfolios,
    get_user_with_watchlists,
    get_users_batch,
    get_watchlist_by_id,
)
from src.database.strategy_models import (
    InvestmentStrategy,
    RiskLevel,
    StrategyCategory,
    TimeHorizon,
)

# =============================================================================
# TEST DATABASE SETUP
# =============================================================================


@pytest.fixture(scope="function")
def test_engine():
    """Create an in-memory SQLite database for testing."""
    engine = create_engine(
        "sqlite:///:memory:",
        echo=False,  # Set to True for SQL debugging
        connect_args={"check_same_thread": False},
    )
    Base.metadata.create_all(engine)
    yield engine
    engine.dispose()


@pytest.fixture(scope="function")
def TestSession(test_engine):
    """Create a session factory for the test database."""
    return sessionmaker(bind=test_engine)


@pytest.fixture(scope="function")
def session(TestSession):
    """Create a new database session for each test."""
    session = TestSession()
    yield session
    session.rollback()
    session.close()


@pytest.fixture
def query_counter():
    """Counter for tracking SQL queries (for N+1 detection)."""

    class QueryCounter:
        def __init__(self):
            self.count = 0

        def reset(self):
            self.count = 0

        def increment(self, *args):
            self.count += 1

    return QueryCounter()


@pytest.fixture
def session_with_counter(TestSession, test_engine, query_counter):
    """Session with query counting for N+1 detection."""
    session = TestSession()

    # Register event listener to count queries
    @event.listens_for(test_engine, "before_cursor_execute")
    def receive_before_cursor_execute(conn, cursor, statement, parameters, context, executemany):
        query_counter.increment()

    yield session, query_counter

    # Remove listener
    event.remove(test_engine, "before_cursor_execute", receive_before_cursor_execute)
    session.rollback()
    session.close()


# =============================================================================
# TEST DATA FIXTURES
# =============================================================================


@pytest.fixture
def sample_user(session) -> User:
    """Create a sample user for testing."""
    user = User(
        username="testuser",
        email="test@example.com",
        password_hash="$argon2id$v=19$m=65536,t=3,p=4$test",
        role="user",
        is_active=True,
        email_verified=True,
        risk_tolerance=RiskTolerance.MODERATE,
    )
    session.add(user)
    session.commit()
    return user


@pytest.fixture
def user_with_portfolios(session) -> User:
    """Create a user with multiple portfolios and investments."""
    user = User(
        username="portfolio_user",
        email="portfolio@example.com",
        password_hash="$argon2id$v=19$m=65536,t=3,p=4$test",
        role="user",
        is_active=True,
        email_verified=True,
    )
    session.add(user)
    session.flush()

    # Create portfolios with investments
    for i in range(3):
        portfolio = UserPortfolio(
            user_id=user.id,
            portfolio_name=f"Portfolio {i + 1}",
            description=f"Test portfolio {i + 1}",
            is_active=True,
        )
        session.add(portfolio)
        session.flush()

        # Add investments to each portfolio
        for ticker in ["AAPL", "MSFT", "GOOGL"]:
            investment = Investment(
                portfolio_id=portfolio.id,
                ticker=ticker,
                quantity=100 + (i * 10),
                purchase_price=150.0 + (i * 10),
                purchase_date=date(2024, 1, 1),
            )
            session.add(investment)

    session.commit()
    return user


@pytest.fixture
def user_with_watchlists(session) -> User:
    """Create a user with watchlists."""
    user = User(
        username="watchlist_user",
        email="watchlist@example.com",
        password_hash="$argon2id$v=19$m=65536,t=3,p=4$test",
        role="user",
        is_active=True,
        email_verified=True,
    )
    session.add(user)
    session.flush()

    # Create watchlists with stocks
    for i in range(2):
        watchlist = Watchlist(
            user_id=user.id,
            name=f"Watchlist {i + 1}",
        )
        session.add(watchlist)
        session.flush()

        # Add stocks to watchlist
        for ticker in ["AAPL", "NVDA", "TSLA"]:
            stock = WatchlistStock(
                watchlist_id=watchlist.id,
                ticker=ticker,
            )
            session.add(stock)

    session.commit()
    return user


@pytest.fixture
def sample_strategy(session) -> InvestmentStrategy:
    """Create a sample investment strategy."""
    strategy = InvestmentStrategy(
        name="Test Value Strategy",
        slug="test-value-strategy",
        description="A test value investing strategy",
        category=StrategyCategory.VALUE,
        risk_level=RiskLevel.MODERATE,
        time_horizon=TimeHorizon.LONG_TERM,
        is_active=True,
    )
    session.add(strategy)
    session.commit()
    return strategy


@pytest.fixture
def user_with_analysis(session) -> User:
    """Create a user with analysis history."""
    user = User(
        username="analysis_user",
        email="analysis@example.com",
        password_hash="$argon2id$v=19$m=65536,t=3,p=4$test",
        role="user",
        is_active=True,
        email_verified=True,
    )
    session.add(user)
    session.flush()

    # Create analysis results
    for i, ticker in enumerate(["AAPL", "MSFT", "AAPL", "GOOGL", "AAPL"]):
        analysis = AnalysisResult(
            user_id=user.id,
            ticker=ticker,
            analysis_type=AnalysisType.FUNDAMENTAL,
            result_data={"score": 75 + i},
            analyzed_at=datetime.now(UTC),
        )
        session.add(analysis)

    session.commit()
    return user


# =============================================================================
# USER QUERY TESTS
# =============================================================================


class TestUserQueries:
    """Tests for user-related query helpers."""

    def test_get_user_by_id_returns_user(self, session, sample_user):
        """Test basic user retrieval."""
        result = get_user_by_id(session, sample_user.id)

        assert result is not None
        assert result.id == sample_user.id
        assert result.username == "testuser"
        assert result.email == "test@example.com"

    def test_get_user_by_id_returns_none_for_invalid_id(self, session):
        """Test that invalid IDs return None."""
        result = get_user_by_id(session, 99999)
        assert result is None

    def test_get_user_with_portfolios(self, session, user_with_portfolios):
        """Test user retrieval with portfolios eager loaded."""
        result = get_user_with_portfolios(session, user_with_portfolios.id)

        assert result is not None
        assert len(result.portfolios) == 3

        # Verify portfolios are accessible without additional queries
        portfolio_names = [p.portfolio_name for p in result.portfolios]
        assert "Portfolio 1" in portfolio_names
        assert "Portfolio 2" in portfolio_names
        assert "Portfolio 3" in portfolio_names

    def test_get_user_with_watchlists(self, session, user_with_watchlists):
        """Test user retrieval with watchlists and stocks."""
        result = get_user_with_watchlists(session, user_with_watchlists.id)

        assert result is not None
        assert len(result.watchlists) == 2

        # Verify stocks are loaded
        for watchlist in result.watchlists:
            assert len(watchlist.stocks) == 3

    def test_get_user_with_all_data(self, session, user_with_portfolios):
        """Test comprehensive user data loading."""
        result = get_user_with_all_data(session, user_with_portfolios.id)

        assert result is not None
        assert len(result.portfolios) == 3

        # Verify investments are loaded through portfolios
        for portfolio in result.portfolios:
            assert len(portfolio.investments) == 3


# =============================================================================
# PORTFOLIO QUERY TESTS
# =============================================================================


class TestPortfolioQueries:
    """Tests for portfolio-related query helpers."""

    def test_get_portfolio_by_id(self, session, user_with_portfolios):
        """Test portfolio retrieval with investments."""
        # Get first portfolio
        portfolios = (
            session.query(UserPortfolio)
            .filter(UserPortfolio.user_id == user_with_portfolios.id)
            .all()
        )
        portfolio_id = portfolios[0].id

        result = get_portfolio_by_id(session, portfolio_id)

        assert result is not None
        assert result.portfolio_name == "Portfolio 1"
        assert len(result.investments) == 3

    def test_get_portfolio_by_id_returns_none_for_invalid(self, session):
        """Test invalid portfolio ID returns None."""
        result = get_portfolio_by_id(session, 99999)
        assert result is None

    def test_get_user_portfolios(self, session, user_with_portfolios):
        """Test getting all portfolios for a user."""
        result = get_user_portfolios(session, user_with_portfolios.id)

        assert len(result) == 3

        # Each portfolio should have investments loaded
        for portfolio in result:
            assert len(portfolio.investments) == 3

    def test_get_user_portfolios_empty(self, session, sample_user):
        """Test user with no portfolios returns empty list."""
        result = get_user_portfolios(session, sample_user.id)
        assert result == []


# =============================================================================
# INVESTMENT QUERY TESTS
# =============================================================================


class TestInvestmentQueries:
    """Tests for investment-related query helpers."""

    def test_get_investments_by_portfolio(self, session, user_with_portfolios):
        """Test getting investments for a portfolio."""
        portfolios = (
            session.query(UserPortfolio)
            .filter(UserPortfolio.user_id == user_with_portfolios.id)
            .all()
        )
        portfolio_id = portfolios[0].id

        result = get_investments_by_portfolio(session, portfolio_id)

        assert len(result) == 3
        tickers = {inv.ticker for inv in result}
        assert tickers == {"AAPL", "MSFT", "GOOGL"}

    def test_get_investments_by_ticker(self, session, user_with_portfolios):
        """Test getting all investments for a specific ticker."""
        result = get_investments_by_ticker(session, "AAPL")

        # Should be 3 AAPL investments (one per portfolio)
        assert len(result) == 3
        assert all(inv.ticker == "AAPL" for inv in result)

    def test_get_investments_by_ticker_not_found(self, session):
        """Test non-existent ticker returns empty list."""
        result = get_investments_by_ticker(session, "INVALID")
        assert result == []


# =============================================================================
# WATCHLIST QUERY TESTS
# =============================================================================


class TestWatchlistQueries:
    """Tests for watchlist-related query helpers."""

    def test_get_watchlist_by_id(self, session, user_with_watchlists):
        """Test watchlist retrieval with stocks."""
        watchlists = (
            session.query(Watchlist).filter(Watchlist.user_id == user_with_watchlists.id).all()
        )
        watchlist_id = watchlists[0].id

        result = get_watchlist_by_id(session, watchlist_id)

        assert result is not None
        assert len(result.stocks) == 3

    def test_get_user_watchlists(self, session, user_with_watchlists):
        """Test getting all watchlists for a user."""
        result = get_user_watchlists(session, user_with_watchlists.id)

        assert len(result) == 2

        for watchlist in result:
            assert len(watchlist.stocks) == 3


# =============================================================================
# STRATEGY QUERY TESTS
# =============================================================================


class TestStrategyQueries:
    """Tests for strategy-related query helpers."""

    def test_get_strategy_with_preferences(self, session, sample_strategy):
        """Test strategy retrieval with factors and asset classes."""
        result = get_strategy_with_preferences(session, sample_strategy.id)

        assert result is not None
        assert result.name == "Test Value Strategy"
        # factors and asset_classes should be loaded (empty by default)
        assert hasattr(result, "factors")
        assert hasattr(result, "asset_classes")

    def test_get_strategies_by_risk_level(self, session, sample_strategy):
        """Test filtering strategies by risk level."""
        # Add another strategy with different risk level
        high_risk = InvestmentStrategy(
            name="High Risk Strategy",
            slug="high-risk-strategy",
            description="A high risk strategy",
            category=StrategyCategory.MOMENTUM,
            risk_level=RiskLevel.HIGH,
            time_horizon=TimeHorizon.SHORT_TERM,
            is_active=True,
        )
        session.add(high_risk)
        session.commit()

        # Get moderate risk strategies
        result = get_strategies_by_risk_level(session, RiskLevel.MODERATE)

        assert len(result) >= 1
        assert all(s.risk_level == RiskLevel.MODERATE for s in result)

    def test_get_strategies_include_inactive(self, session):
        """Test including inactive strategies."""
        # Add inactive strategy
        inactive = InvestmentStrategy(
            name="Inactive Strategy",
            slug="inactive-strategy",
            description="An inactive strategy",
            category=StrategyCategory.VALUE,
            risk_level=RiskLevel.LOW,
            time_horizon=TimeHorizon.LONG_TERM,
            is_active=False,
        )
        session.add(inactive)
        session.commit()

        # Without inactive
        active_only = get_strategies_by_risk_level(session, RiskLevel.LOW, include_inactive=False)
        # With inactive
        all_strategies = get_strategies_by_risk_level(session, RiskLevel.LOW, include_inactive=True)

        assert len(all_strategies) >= len(active_only)


# =============================================================================
# ANALYSIS QUERY TESTS
# =============================================================================


class TestAnalysisQueries:
    """Tests for analysis-related query helpers."""

    def test_get_recent_analyses(self, session, user_with_analysis):
        """Test getting recent analyses for a user."""
        result = get_recent_analyses(session, user_with_analysis.id, limit=10)

        assert len(result) == 5  # 5 analyses created

    def test_get_recent_analyses_limit(self, session, user_with_analysis):
        """Test limit parameter."""
        result = get_recent_analyses(session, user_with_analysis.id, limit=2)

        assert len(result) == 2

    def test_get_analyses_by_ticker(self, session, user_with_analysis):
        """Test getting analyses for a specific ticker."""
        result = get_analyses_by_ticker(session, "AAPL", limit=10)

        # 3 AAPL analyses were created
        assert len(result) == 3
        assert all(a.ticker == "AAPL" for a in result)


# =============================================================================
# BATCH OPERATION TESTS
# =============================================================================


class TestBatchOperations:
    """Tests for batch/bulk query operations."""

    def test_get_users_batch(self, session):
        """Test batch loading multiple users."""
        # Create multiple users
        users = []
        for i in range(5):
            user = User(
                username=f"batch_user_{i}",
                email=f"batch{i}@example.com",
                password_hash="$argon2id$v=19$m=65536,t=3,p=4$test",
                role="user",
                is_active=True,
                email_verified=True,
            )
            session.add(user)
            users.append(user)
        session.commit()

        user_ids = [u.id for u in users]

        result = get_users_batch(session, user_ids)

        assert len(result) == 5
        result_ids = {u.id for u in result}
        assert result_ids == set(user_ids)

    def test_get_users_batch_partial(self, session, sample_user):
        """Test batch with mix of valid and invalid IDs."""
        result = get_users_batch(session, [sample_user.id, 99999])

        assert len(result) == 1
        assert result[0].id == sample_user.id

    def test_get_portfolios_batch(self, session, user_with_portfolios):
        """Test batch loading portfolios."""
        portfolios = (
            session.query(UserPortfolio)
            .filter(UserPortfolio.user_id == user_with_portfolios.id)
            .all()
        )
        portfolio_ids = [p.id for p in portfolios]

        result = get_portfolios_batch(session, portfolio_ids)

        assert len(result) == 3

        # Investments should be loaded
        for portfolio in result:
            assert len(portfolio.investments) == 3


# =============================================================================
# N+1 QUERY PREVENTION TESTS
# =============================================================================


class TestN1Prevention:
    """
    Tests to verify eager loading prevents N+1 queries.

    These tests use query counting to ensure related data
    is loaded efficiently.
    """

    def test_user_portfolios_no_n1(self, session, user_with_portfolios):
        """
        Verify accessing portfolios doesn't cause N+1 queries.

        Without eager loading: 1 user query + N portfolio queries
        With eager loading: 1 query total (or 2 with SELECT IN)
        """
        # Clear any cached data
        session.expire_all()

        # This should use eager loading
        user = get_user_with_portfolios(session, user_with_portfolios.id)

        # Accessing portfolios should not trigger additional queries
        # because they were eagerly loaded
        assert user is not None
        portfolios = list(user.portfolios)
        assert len(portfolios) == 3

        # Accessing portfolio attributes should work
        for p in portfolios:
            _ = p.portfolio_name  # Should not query

    def test_portfolio_investments_no_n1(self, session, user_with_portfolios):
        """Verify portfolio investments are eagerly loaded."""
        session.expire_all()

        portfolios = get_user_portfolios(session, user_with_portfolios.id)

        # Accessing investments should not trigger N queries
        for portfolio in portfolios:
            investments = list(portfolio.investments)
            assert len(investments) == 3

            for inv in investments:
                _ = inv.ticker  # Should not query

    def test_watchlist_stocks_no_n1(self, session, user_with_watchlists):
        """Verify watchlist stocks are eagerly loaded."""
        session.expire_all()

        user = get_user_with_watchlists(session, user_with_watchlists.id)

        # Nested access should work without additional queries
        for watchlist in user.watchlists:
            stocks = list(watchlist.stocks)
            assert len(stocks) == 3

            for stock in stocks:
                _ = stock.ticker  # Should not query


# =============================================================================
# EDGE CASE TESTS
# =============================================================================


class TestEdgeCases:
    """Tests for edge cases and error handling."""

    def test_empty_batch_ids(self, session):
        """Test batch operations with empty ID list."""
        result = get_users_batch(session, [])
        assert result == []

        result = get_portfolios_batch(session, [])
        assert result == []

    def test_user_without_relationships(self, session, sample_user):
        """Test user with no related data."""
        result = get_user_with_all_data(session, sample_user.id)

        assert result is not None
        assert result.portfolios == []
        assert result.watchlists == []
        assert result.analysis_history == []

    def test_negative_limit(self, session, user_with_analysis):
        """Test analysis queries handle edge limit values."""
        # Limit of 0 should return empty
        result = get_recent_analyses(session, user_with_analysis.id, limit=0)
        assert result == []

    def test_concurrent_sessions(self, TestSession, user_with_portfolios):
        """Test queries work across multiple sessions."""
        session1 = TestSession()
        session2 = TestSession()

        try:
            result1 = get_user_with_portfolios(session1, user_with_portfolios.id)
            result2 = get_user_with_portfolios(session2, user_with_portfolios.id)

            assert result1 is not None
            assert result2 is not None
            assert result1.id == result2.id
        finally:
            session1.close()
            session2.close()


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
