"""
Pytest Configuration and Fixtures

Provides shared fixtures for all test modules.
"""

import os
import sys
from datetime import UTC, datetime
from unittest.mock import MagicMock, patch

import numpy as np
import pandas as pd
import pytest

# Add src to path (see also pythonpath in pyproject.toml [tool.pytest.ini_options])
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))


@pytest.fixture(autouse=True)
def _mock_db_engine():
    """Prevent FastAPI lifespan from connecting to a real PostgreSQL.

    TestClient(app) triggers the lifespan context manager which calls
    init_db() and engine.connect().  Without a local database these fail
    with ``role "roboadvisor" does not exist``.  Patching at the *source*
    module ensures the deferred imports inside lifespan() pick up the mocks.

    Redis is NOT patched here because the lifespan already handles Redis
    failures gracefully (try/except → warning), and patching get_redis at
    the source module would break tests that specifically test redis_pool.
    """
    mock_engine = MagicMock()
    # engine.connect() returns a context-manager whose __enter__ yields a conn
    mock_conn = MagicMock()
    mock_engine.connect.return_value.__enter__ = MagicMock(return_value=mock_conn)
    mock_engine.connect.return_value.__exit__ = MagicMock(return_value=False)

    # Also mock SessionLocal so any code that creates its own session
    # (e.g. webhook helpers that bypass DI) won't hit the real DB.
    mock_session = MagicMock()
    mock_session_factory = MagicMock(return_value=mock_session)

    with (
        patch("src.database.connection.init_db"),
        patch("src.database.connection.engine", mock_engine),
        patch("src.database.connection.SessionLocal", mock_session_factory),
    ):
        yield


@pytest.fixture(autouse=True)
def cleanup_thread_pools():
    """Shut down thread pools between tests to prevent resource leaks."""
    yield

    # Shutdown default executor if it exists
    import asyncio

    try:
        loop = asyncio.get_event_loop()
        if hasattr(loop, "_default_executor") and loop._default_executor:
            loop._default_executor.shutdown(wait=False)
            loop._default_executor = None
    except RuntimeError:
        pass


@pytest.fixture(scope="session")
def sample_data():
    """Sample stock data for testing."""
    return {
        "ticker": "AAPL",
        "price": 150.00,
        "financials": {
            "revenue": 274515000000,
            "net_income": 57411000000,
            "free_cash_flow": 80000000000,
            "debt": 112000000000,
            "equity": 65000000000,
        },
        "valuation": {
            "intrinsic_value": 175.00,
            "current_price": 150.00,
            "undervalued": True,
        },
    }


@pytest.fixture(scope="session")
def sample_stock_info():
    """Sample yfinance info dict."""
    return {
        "shortName": "Apple Inc.",
        "longName": "Apple Inc.",
        "sector": "Technology",
        "industry": "Consumer Electronics",
        "currentPrice": 175.50,
        "marketCap": 2800000000000,
        "trailingPE": 28.5,
        "forwardPE": 25.0,
        "priceToBook": 45.0,
        "dividendYield": 0.005,
        "dividendRate": 0.92,
        "bookValue": 3.95,
        "trailingEps": 6.15,
        "returnOnEquity": 1.47,
        "returnOnAssets": 0.28,
        "profitMargins": 0.25,
        "operatingMargins": 0.30,
        "grossMargins": 0.43,
        "sharesOutstanding": 15900000000,
        "totalDebt": 112000000000,
        "totalCash": 48000000000,
        "freeCashflow": 90000000000,
        "earningsGrowth": 0.08,
        "revenueGrowth": 0.05,
        "fiftyTwoWeekHigh": 200.00,
        "fiftyTwoWeekLow": 125.00,
        "beta": 1.2,
    }


@pytest.fixture(scope="session")
def sample_historical_data():
    """Sample historical price data."""
    # Use a fixed anchor date for deterministic, reproducible test data
    _anchor = datetime(2026, 1, 15, tzinfo=UTC)
    dates = pd.date_range(end=_anchor, periods=252, freq="B")
    n = len(dates)
    np.random.seed(42)

    prices = 150 + np.cumsum(np.random.randn(n) * 2)

    return pd.DataFrame(
        {
            "Open": prices * 0.995,
            "High": prices * 1.01,
            "Low": prices * 0.99,
            "Close": prices,
            "Volume": np.random.randint(10000000, 50000000, n),
        },
        index=dates,
    )


@pytest.fixture(scope="session")
def sample_cash_flow():
    """Sample cash flow statement."""
    _anchor = datetime(2026, 1, 15, tzinfo=UTC)
    years = pd.date_range(end=_anchor, periods=5, freq="YE")[-4:]

    data = [
        [90000000000, 85000000000, -10000000000],
        [80000000000, 75000000000, -9000000000],
        [70000000000, 65000000000, -8000000000],
        [60000000000, 55000000000, -7000000000],
    ]
    return pd.DataFrame(
        dict(zip(years, data)),
        index=["Operating Cash Flow", "Free Cash Flow", "Capital Expenditures"],
    )


@pytest.fixture
def mock_yfinance(sample_stock_info, sample_historical_data, sample_cash_flow):
    """Mock yfinance Ticker for testing."""
    mock_ticker = MagicMock()
    mock_ticker.info = sample_stock_info
    mock_ticker.history.return_value = sample_historical_data
    mock_ticker.cashflow = sample_cash_flow
    _anchor = datetime(2026, 1, 15, tzinfo=UTC)
    mock_ticker.dividends = pd.Series(
        [0.23, 0.23, 0.23, 0.23], index=pd.date_range(end=_anchor, periods=5, freq="QE")[-4:]
    )

    with patch("yfinance.Ticker", return_value=mock_ticker):
        yield mock_ticker


@pytest.fixture
def test_tickers():
    """List of test ticker symbols."""
    return ["AAPL", "MSFT", "GOOGL", "AMZN", "NVDA"]


@pytest.fixture
def sample_portfolio():
    """Sample portfolio for testing."""
    return {"AAPL": 0.3, "MSFT": 0.25, "GOOGL": 0.2, "AMZN": 0.15, "NVDA": 0.1}


@pytest.fixture
def sample_news_items():
    """Sample news items for sentiment testing."""
    return [
        {
            "title": "Apple reports record quarterly earnings",
            "body": "Apple Inc. exceeded analyst expectations with strong iPhone sales.",
            "source": "Reuters",
            "date": "2024-01-15",
        },
        {
            "title": "Tech stocks rally on positive economic data",
            "body": "Major tech companies see gains as inflation concerns ease.",
            "source": "Bloomberg",
            "date": "2024-01-16",
        },
        {
            "title": "Investors cautious amid market uncertainty",
            "body": "Market volatility increases as traders assess risks.",
            "source": "CNBC",
            "date": "2024-01-17",
        },
    ]
