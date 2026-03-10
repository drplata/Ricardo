"""
Constants for Robo-Advisor Application

Centralized configuration values used across the application.
Import from here instead of hardcoding values.
"""

import re

# ==============================================================================
# FINANCIAL CONSTANTS
# ==============================================================================

# Risk Metrics
RISK_FREE_RATE = 0.043  # US 10-Year Treasury (updated Feb 2026)
TRADING_DAYS_PER_YEAR = 252
DEFAULT_CONFIDENCE_LEVEL = 0.95

# Default Investment Parameters
DEFAULT_RISK_TOLERANCE = 5  # Scale of 1-10
DEFAULT_INVESTMENT_HORIZON = 5  # Years
DEFAULT_WACC = 0.10  # Weighted Average Cost of Capital
DEFAULT_GROWTH_RATE = 0.05  # Long-term growth rate

# Valuation Model Defaults
DCF_DISCOUNT_RATE = 0.10
DDM_GROWTH_RATE = 0.03
COMPARABLE_PE_RATIO = 15

# ==============================================================================
# SCREENING THRESHOLDS
# ==============================================================================

PE_RATIO_THRESHOLD = 20
DEBT_EQUITY_RATIO_THRESHOLD = 1.0
ROE_THRESHOLD = 0.15
CURRENT_RATIO_MIN = 1.0
DIVIDEND_YIELD_MIN = 0.02

# ==============================================================================
# ASSET FINDER
# ==============================================================================

ASSET_FINDER_UNIVERSE_SIZE = 100
ASSET_FINDER_REVENUE_GROWTH_THRESHOLD = 0.10
MAX_TICKERS_TO_ANALYZE = 10
DEFAULT_STOCK_UNIVERSE = "sp500"

# ==============================================================================
# SENTIMENT ANALYSIS
# ==============================================================================

SENTIMENT_SCORE_THRESHOLD = 0.1
PANIC_MODE_KEYWORDS: list[str] = [
    "Investigation",
    "Fraud",
    "Lawsuit",
    "SEC",
    "Scandal",
    "Bankruptcy",
    "Default",
    "Crash",
    "Plunge",
    "Crisis",
]

# ==============================================================================
# CACHING
# ==============================================================================

CACHE_TTL_SHORT = 300  # 5 minutes (market data)
CACHE_TTL_MEDIUM = 3600  # 1 hour (fundamentals)
CACHE_TTL_LONG = 86400  # 24 hours (static data)

# ==============================================================================
# RATE LIMITING
# ==============================================================================

YFINANCE_RATE_LIMIT = 2000  # Requests per hour
API_RATE_LIMIT_PER_MINUTE = 60
LOGIN_RATE_LIMIT_PER_MINUTE = 5

# ==============================================================================
# LOGGING
# ==============================================================================

LOGGING_LEVEL = "INFO"
LOG_FORMAT = "%(asctime)s - %(name)s - %(levelname)s - %(message)s"

# ==============================================================================
# INPUT VALIDATION
# ==============================================================================

# Valid ticker pattern: 1-5 uppercase letters, optionally followed by . and more letters
TICKER_PATTERN = re.compile(r"^[A-Z]{1,5}(\.[A-Z]{1,2})?$")

# Known exchanges/suffixes
VALID_TICKER_SUFFIXES: set[str] = {"", ".L", ".TO", ".AX", ".HK", ".T"}

# Maximum input lengths
MAX_TICKER_LENGTH = 10
MAX_GOAL_TEXT_LENGTH = 500
MAX_POSITIONS = 50

# Capital limits
MIN_CAPITAL = 100
MAX_CAPITAL = 100_000_000

# ==============================================================================
# VALIDATION FUNCTIONS
# ==============================================================================


def validate_ticker(ticker: str) -> tuple[bool, str]:
    """
    Validate a stock ticker symbol.

    Args:
        ticker: Ticker symbol to validate

    Returns:
        Tuple of (is_valid, error_message)
    """
    if not ticker:
        return False, "Ticker cannot be empty"

    # Normalize
    ticker = ticker.strip().upper()

    if len(ticker) > MAX_TICKER_LENGTH:
        return False, f"Ticker too long (max {MAX_TICKER_LENGTH} characters)"

    # Check for invalid characters
    if not TICKER_PATTERN.match(ticker):
        return False, "Invalid ticker format. Use 1-5 uppercase letters (e.g., AAPL, BRK.B)"

    # Check for obvious injection attempts
    dangerous_chars = ["'", '"', ";", "--", "/*", "*/", "\\", "<", ">"]
    for char in dangerous_chars:
        if char in ticker:
            return False, "Invalid characters in ticker"

    return True, ""


def validate_capital(amount: float) -> tuple[bool, str]:
    """
    Validate investment capital amount.

    Args:
        amount: Capital amount in dollars

    Returns:
        Tuple of (is_valid, error_message)
    """
    if amount < MIN_CAPITAL:
        return False, f"Minimum investment is ${MIN_CAPITAL:,}"

    if amount > MAX_CAPITAL:
        return False, f"Maximum investment is ${MAX_CAPITAL:,}"

    return True, ""


def validate_risk_tolerance(risk: int) -> tuple[bool, str]:
    """
    Validate risk tolerance value.

    Args:
        risk: Risk tolerance (1-10)

    Returns:
        Tuple of (is_valid, error_message)
    """
    if not isinstance(risk, (int, float)):
        return False, "Risk tolerance must be a number"

    if risk < 1 or risk > 10:
        return False, "Risk tolerance must be between 1 and 10"

    return True, ""


def sanitize_ticker(ticker: str) -> str:
    """
    Sanitize and normalize a ticker symbol.

    Args:
        ticker: Raw ticker input

    Returns:
        Sanitized ticker or empty string if invalid
    """
    if not ticker:
        return ""

    # Basic sanitization
    ticker = ticker.strip().upper()

    # Remove any non-alphanumeric except period
    ticker = re.sub(r"[^A-Z0-9.]", "", ticker)

    # Validate
    is_valid, _ = validate_ticker(ticker)
    return ticker if is_valid else ""


def sanitize_tickers(tickers: list[str]) -> list[str]:
    """
    Sanitize a list of tickers.

    Args:
        tickers: List of raw ticker inputs

    Returns:
        List of valid, sanitized tickers
    """
    return [t for t in (sanitize_ticker(ticker) for ticker in tickers) if t]
