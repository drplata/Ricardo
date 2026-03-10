"""
Tests for Pydantic API Schemas

Validates input/output schemas for the API layer.
"""

from datetime import datetime

import pytest
from pydantic import ValidationError

from src.api.schemas import (
    # Analysis schemas
    AnalysisRequest,
    AnalysisType,
    # Error schemas
    ErrorResponse,
    # Health schemas
    HealthCheckResponse,
    IntegrationStatus,
    OrderSide,
    OrderType,
    # Pagination
    PaginationParams,
    # Portfolio schemas
    PortfolioAllocation,
    PortfolioCreateRequest,
    RiskLevel,
    StrategyCreateRequest,
    # Strategy schemas
    StrategyScreeningCriteria,
    TimeInForce,
    # Trade schemas
    TradeOrderRequest,
    UserLoginRequest,
    # User schemas
    UserRegistrationRequest,
    ValidationFieldError,
)


class TestTradeOrderSchemas:
    """Tests for trade order validation."""

    def test_valid_market_order(self):
        """Test valid market order."""
        order = TradeOrderRequest(
            ticker="AAPL", side=OrderSide.BUY, quantity=10.0, order_type=OrderType.MARKET
        )
        assert order.ticker == "AAPL"
        assert order.side == OrderSide.BUY
        assert order.quantity == 10.0
        assert order.order_type == OrderType.MARKET
        assert order.time_in_force == TimeInForce.DAY

    def test_ticker_normalized_to_uppercase(self):
        """Test ticker is normalized to uppercase."""
        order = TradeOrderRequest(ticker="  aapl  ", side=OrderSide.BUY, quantity=1.0)
        assert order.ticker == "AAPL"

    def test_invalid_ticker_rejected(self):
        """Test invalid ticker formats are rejected."""
        with pytest.raises(ValidationError):
            TradeOrderRequest(
                ticker="",  # Empty ticker
                side=OrderSide.BUY,
                quantity=1.0,
            )

    def test_limit_order_requires_limit_price(self):
        """Test limit order requires limit_price."""
        with pytest.raises(ValidationError) as exc:
            TradeOrderRequest(
                ticker="AAPL",
                side=OrderSide.BUY,
                quantity=10.0,
                order_type=OrderType.LIMIT,
                # Missing limit_price
            )
        assert "Limit price required" in str(exc.value)

    def test_stop_order_requires_stop_price(self):
        """Test stop order requires stop_price."""
        with pytest.raises(ValidationError) as exc:
            TradeOrderRequest(
                ticker="AAPL",
                side=OrderSide.SELL,
                quantity=10.0,
                order_type=OrderType.STOP,
                # Missing stop_price
            )
        assert "Stop price required" in str(exc.value)

    def test_stop_limit_order_requires_both_prices(self):
        """Test stop-limit order requires both prices."""
        with pytest.raises(ValidationError):
            TradeOrderRequest(
                ticker="AAPL",
                side=OrderSide.SELL,
                quantity=10.0,
                order_type=OrderType.STOP_LIMIT,
                limit_price=150.0,
                # Missing stop_price
            )

    def test_valid_stop_limit_order(self):
        """Test valid stop-limit order."""
        order = TradeOrderRequest(
            ticker="AAPL",
            side=OrderSide.SELL,
            quantity=10.0,
            order_type=OrderType.STOP_LIMIT,
            limit_price=145.0,
            stop_price=150.0,
        )
        assert order.limit_price == 145.0
        assert order.stop_price == 150.0

    def test_quantity_must_be_positive(self):
        """Test quantity must be positive."""
        with pytest.raises(ValidationError):
            TradeOrderRequest(
                ticker="AAPL",
                side=OrderSide.BUY,
                quantity=0,  # Must be > 0
            )

    def test_quantity_max_limit(self):
        """Test quantity cannot exceed 1M shares."""
        with pytest.raises(ValidationError):
            TradeOrderRequest(
                ticker="AAPL",
                side=OrderSide.BUY,
                quantity=2_000_000,  # Max is 1M
            )


class TestPortfolioSchemas:
    """Tests for portfolio schemas."""

    def test_valid_portfolio_creation(self):
        """Test valid portfolio creation."""
        portfolio = PortfolioCreateRequest(
            name="My Growth Portfolio",
            description="Long-term growth focus",
            initial_investment=50000.0,
            risk_tolerance=7,
        )
        assert portfolio.name == "My Growth Portfolio"
        assert portfolio.initial_investment == 50000.0
        assert portfolio.risk_tolerance == 7

    def test_risk_tolerance_bounds(self):
        """Test risk tolerance must be 1-10."""
        with pytest.raises(ValidationError):
            PortfolioCreateRequest(
                name="Test",
                initial_investment=10000.0,
                risk_tolerance=11,  # Max is 10
            )

        with pytest.raises(ValidationError):
            PortfolioCreateRequest(
                name="Test",
                initial_investment=10000.0,
                risk_tolerance=0,  # Min is 1
            )

    def test_allocations_must_sum_to_100(self):
        """Test allocations must sum to 100%."""
        with pytest.raises(ValidationError) as exc:
            PortfolioCreateRequest(
                name="Test",
                initial_investment=10000.0,
                risk_tolerance=5,
                target_allocations=[
                    PortfolioAllocation(ticker="AAPL", weight=30.0),
                    PortfolioAllocation(ticker="MSFT", weight=30.0),
                    # Total is 60%, not 100%
                ],
            )
        assert "sum to 100%" in str(exc.value)

    def test_valid_allocations(self):
        """Test valid allocations summing to 100%."""
        portfolio = PortfolioCreateRequest(
            name="Balanced",
            initial_investment=100000.0,
            risk_tolerance=5,
            target_allocations=[
                PortfolioAllocation(ticker="VTI", weight=60.0),
                PortfolioAllocation(ticker="BND", weight=40.0),
            ],
        )
        assert len(portfolio.target_allocations) == 2
        total_weight = sum(a.weight for a in portfolio.target_allocations)
        assert abs(total_weight - 100.0) < 0.01

    def test_investment_amount_limits(self):
        """Test investment amount limits."""
        # Too small (must be > 0)
        with pytest.raises(ValidationError):
            PortfolioCreateRequest(name="Test", initial_investment=0, risk_tolerance=5)

        # Too large (max $100M)
        with pytest.raises(ValidationError):
            PortfolioCreateRequest(name="Test", initial_investment=200_000_000, risk_tolerance=5)


class TestUserSchemas:
    """Tests for user registration/login schemas."""

    def test_valid_registration(self):
        """Test valid user registration."""
        user = UserRegistrationRequest(
            username="investor123",
            email="investor@example.com",
            password="SecurePass123!",
            confirm_password="SecurePass123!",
        )
        assert user.username == "investor123"
        assert user.email == "investor@example.com"

    def test_password_mismatch(self):
        """Test password confirmation must match."""
        with pytest.raises(ValidationError) as exc:
            UserRegistrationRequest(
                username="testuser",
                email="test@example.com",
                password="SecurePass123!",
                confirm_password="DifferentPass123!",
            )
        assert "do not match" in str(exc.value)

    def test_weak_password_rejected(self):
        """Test weak password is rejected."""
        with pytest.raises(ValidationError):
            UserRegistrationRequest(
                username="testuser",
                email="test@example.com",
                password="password",  # No uppercase, number, or special char
                confirm_password="password",
            )

    def test_reserved_username_rejected(self):
        """Test reserved usernames are rejected."""
        with pytest.raises(ValidationError) as exc:
            UserRegistrationRequest(
                username="admin",  # Reserved
                email="admin@example.com",
                password="SecurePass123!",
                confirm_password="SecurePass123!",
            )
        assert "reserved" in str(exc.value)

    def test_username_must_start_with_letter(self):
        """Test username must start with a letter."""
        with pytest.raises(ValidationError):
            UserRegistrationRequest(
                username="123user",  # Starts with number
                email="test@example.com",
                password="SecurePass123!",
                confirm_password="SecurePass123!",
            )

    def test_valid_login(self):
        """Test valid login request."""
        login = UserLoginRequest(
            username_or_email="investor@example.com", password="mypassword", remember_me=True
        )
        assert login.remember_me is True


class TestAnalysisSchemas:
    """Tests for analysis request schemas."""

    def test_valid_analysis_request(self):
        """Test valid analysis request."""
        request = AnalysisRequest(ticker="NVDA", analysis_type=AnalysisType.COMPREHENSIVE)
        assert request.ticker == "NVDA"
        assert request.include_news is True
        assert request.lookback_days == 365

    def test_ticker_normalized(self):
        """Test ticker is normalized."""
        request = AnalysisRequest(ticker="  msft  ")
        assert request.ticker == "MSFT"

    def test_lookback_days_bounds(self):
        """Test lookback days limits."""
        # Too short
        with pytest.raises(ValidationError):
            AnalysisRequest(ticker="AAPL", lookback_days=10)  # Min is 30

        # Too long
        with pytest.raises(ValidationError):
            AnalysisRequest(ticker="AAPL", lookback_days=5000)  # Max is 3650


class TestStrategySchemas:
    """Tests for strategy schemas."""

    def test_valid_screening_criteria(self):
        """Test valid screening criteria."""
        criteria = StrategyScreeningCriteria(metric="pe_ratio", operator="<", value=20.0)
        assert criteria.metric == "pe_ratio"
        assert criteria.operator == "<"

    def test_between_operator_requires_max_value(self):
        """Test 'between' operator requires value_max."""
        with pytest.raises(ValidationError):
            StrategyScreeningCriteria(
                metric="pe_ratio",
                operator="between",
                value=10.0,
                # Missing value_max
            )

    def test_valid_between_criteria(self):
        """Test valid 'between' criteria."""
        criteria = StrategyScreeningCriteria(
            metric="pe_ratio", operator="between", value=10.0, value_max=25.0
        )
        assert criteria.value_max == 25.0

    def test_valid_strategy_creation(self):
        """Test valid strategy creation."""
        strategy = StrategyCreateRequest(
            name="Value Investing",
            description="Focus on undervalued stocks",
            category="value",
            risk_level=RiskLevel.MODERATE,
            min_investment=5000.0,
        )
        assert strategy.name == "Value Investing"
        assert strategy.risk_level == RiskLevel.MODERATE


class TestHealthSchemas:
    """Tests for health check schemas."""

    def test_health_check_response(self):
        """Test health check response."""
        health = HealthCheckResponse(
            status="healthy",
            version="4.1.0",
            timestamp=datetime.now(),
            database="connected",
            cache="connected",
        )
        assert health.status == "healthy"

    def test_integration_status(self):
        """Test integration status."""
        status = IntegrationStatus(
            name="Anthropic Claude",
            status="healthy",
            version="0.43.0",
            latest_version="0.43.0",
            update_available=False,
            last_checked=datetime.now(),
        )
        assert status.update_available is False


class TestPaginationSchemas:
    """Tests for pagination schemas."""

    def test_default_pagination(self):
        """Test default pagination values."""
        params = PaginationParams()
        assert params.page == 1
        assert params.page_size == 20
        assert params.sort_desc is False

    def test_pagination_limits(self):
        """Test pagination limits."""
        # Page must be >= 1
        with pytest.raises(ValidationError):
            PaginationParams(page=0)

        # Page size max is 100
        with pytest.raises(ValidationError):
            PaginationParams(page_size=200)


class TestErrorSchemas:
    """Tests for error response schemas."""

    def test_error_response(self):
        """Test error response structure."""
        error = ErrorResponse(
            error="validation_error",
            message="Invalid input data",
            component="validation",
            details={
                "fields": [
                    ValidationFieldError(
                        field="ticker", message="Invalid ticker format", type="value_error"
                    ).model_dump()
                ]
            },
        )
        assert error.error == "validation_error"
        assert error.component == "validation"
        assert len(error.details["fields"]) == 1
        assert error.details["fields"][0]["field"] == "ticker"
