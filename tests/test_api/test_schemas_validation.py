"""Tests for src/api/schemas/ — Pydantic schema validation.

Heavily parametrized to maximize test count from compact definitions.
Covers enums, constrained types, model validators, and field validators.
"""

import pytest
from pydantic import ValidationError

from src.api.schemas import (
    AnalysisRequest,
    AnalysisType,
    BaseSchema,
    OrderSide,
    OrderType,
    PortfolioAllocation,
    PortfolioCreateRequest,
    RiskLevel,
    StrategyCreateRequest,
    StrategyScreeningCriteria,
    StrictInputSchema,
    SubscriptionTier,
    TimeInForce,
    TradeOrderRequest,
    UserLoginRequest,
    UserRegistrationRequest,
)

# ============================================================================
# Enums
# ============================================================================


class TestOrderSide:
    @pytest.mark.parametrize("val", ["buy", "sell"])
    def test_valid_values(self, val):
        assert OrderSide(val) == val

    def test_invalid_value(self):
        with pytest.raises(ValueError):
            OrderSide("hold")


class TestOrderType:
    @pytest.mark.parametrize("val", ["market", "limit", "stop", "stop_limit"])
    def test_valid_values(self, val):
        assert OrderType(val) == val


class TestTimeInForce:
    @pytest.mark.parametrize("val", ["day", "gtc", "ioc", "fok"])
    def test_valid_values(self, val):
        assert TimeInForce(val) == val


class TestAnalysisType:
    @pytest.mark.parametrize("val", ["fundamental", "technical", "sentiment", "comprehensive"])
    def test_valid_values(self, val):
        assert AnalysisType(val) == val


class TestRiskLevel:
    @pytest.mark.parametrize("val", ["conservative", "moderate", "aggressive"])
    def test_valid_values(self, val):
        assert RiskLevel(val) == val


class TestSubscriptionTier:
    @pytest.mark.parametrize("val", ["free", "starter", "professional"])
    def test_valid_values(self, val):
        assert SubscriptionTier(val) == val

    def test_no_enterprise(self):
        with pytest.raises(ValueError):
            SubscriptionTier("enterprise")


# ============================================================================
# BaseSchema
# ============================================================================


class TestBaseSchema:
    def test_extra_ignored(self):
        """BaseSchema silently ignores unknown fields (safe for ORM responses)."""

        class Sub(BaseSchema):
            name: str

        s = Sub(name="test", unknown_field="oops")
        assert s.name == "test"
        assert not hasattr(s, "unknown_field")

    def test_strip_whitespace(self):
        class Sub(BaseSchema):
            name: str

        s = Sub(name="  hello  ")
        assert s.name == "hello"


class TestStrictInputSchema:
    def test_extra_forbid(self):
        """StrictInputSchema rejects unknown fields (protects request bodies)."""

        class Sub(StrictInputSchema):
            name: str

        with pytest.raises(ValidationError) as exc_info:
            Sub(name="test", unknown_field="oops")
        assert "extra" in str(exc_info.value).lower() or "Extra inputs" in str(exc_info.value)


# ============================================================================
# TradeOrderRequest
# ============================================================================


class TestTradeOrderRequest:
    def _valid(self, **overrides):
        defaults = dict(
            ticker="AAPL",
            side="buy",
            quantity=10.0,
            order_type="market",
            time_in_force="day",
        )
        defaults.update(overrides)
        return TradeOrderRequest(**defaults)

    def test_valid_market_order(self):
        order = self._valid()
        assert order.ticker == "AAPL"
        assert order.side == OrderSide.BUY

    def test_ticker_normalized_to_upper(self):
        order = self._valid(ticker="aapl")
        assert order.ticker == "AAPL"

    def test_ticker_stripped(self):
        order = self._valid(ticker="  MSFT  ")
        assert order.ticker == "MSFT"

    def test_limit_order_requires_limit_price(self):
        with pytest.raises(ValidationError, match="[Ll]imit price"):
            self._valid(order_type="limit", limit_price=None)

    def test_limit_order_with_price(self):
        order = self._valid(order_type="limit", limit_price=150.0)
        assert order.limit_price == 150.0

    def test_stop_order_requires_stop_price(self):
        with pytest.raises(ValidationError, match="[Ss]top price"):
            self._valid(order_type="stop", stop_price=None)

    def test_stop_limit_requires_both(self):
        with pytest.raises(ValidationError):
            self._valid(order_type="stop_limit", limit_price=None, stop_price=None)

    def test_stop_limit_valid(self):
        order = self._valid(order_type="stop_limit", limit_price=150.0, stop_price=145.0)
        assert order.limit_price == 150.0
        assert order.stop_price == 145.0

    @pytest.mark.parametrize("qty", [0, -1, -100])
    def test_invalid_quantity(self, qty):
        with pytest.raises(ValidationError):
            self._valid(quantity=qty)

    def test_quantity_too_large(self):
        with pytest.raises(ValidationError):
            self._valid(quantity=2_000_000)

    @pytest.mark.parametrize("side", ["buy", "sell"])
    def test_valid_sides(self, side):
        order = self._valid(side=side)
        assert order.side == side


# ============================================================================
# PortfolioCreateRequest
# ============================================================================


class TestPortfolioCreateRequest:
    def _valid(self, **overrides):
        defaults = dict(
            name="My Portfolio",
            initial_investment=10000.0,
            risk_tolerance=5,
        )
        defaults.update(overrides)
        return PortfolioCreateRequest(**defaults)

    def test_valid_basic(self):
        p = self._valid()
        assert p.name == "My Portfolio"
        assert p.initial_investment == 10000.0
        assert p.risk_tolerance == 5

    def test_name_too_short(self):
        with pytest.raises(ValidationError):
            self._valid(name="")

    def test_name_too_long(self):
        with pytest.raises(ValidationError):
            self._valid(name="x" * 101)

    @pytest.mark.parametrize("risk", [0, -1, 11, 100])
    def test_invalid_risk_tolerance(self, risk):
        with pytest.raises(ValidationError):
            self._valid(risk_tolerance=risk)

    @pytest.mark.parametrize("risk", [1, 5, 10])
    def test_valid_risk_tolerance(self, risk):
        p = self._valid(risk_tolerance=risk)
        assert p.risk_tolerance == risk

    def test_investment_zero_invalid(self):
        with pytest.raises(ValidationError):
            self._valid(initial_investment=0)

    def test_investment_negative_invalid(self):
        with pytest.raises(ValidationError):
            self._valid(initial_investment=-1000)

    def test_allocations_must_sum_to_100(self):
        allocations = [
            PortfolioAllocation(ticker="AAPL", weight=60),
            PortfolioAllocation(ticker="MSFT", weight=30),
        ]
        with pytest.raises(ValidationError, match="100%"):
            self._valid(target_allocations=allocations)

    def test_allocations_sum_to_100(self):
        allocations = [
            PortfolioAllocation(ticker="AAPL", weight=60),
            PortfolioAllocation(ticker="MSFT", weight=40),
        ]
        p = self._valid(target_allocations=allocations)
        assert len(p.target_allocations) == 2

    def test_empty_allocations_ok(self):
        p = self._valid(target_allocations=[])
        assert p.target_allocations == []


# ============================================================================
# PortfolioAllocation
# ============================================================================


class TestPortfolioAllocation:
    def test_valid(self):
        a = PortfolioAllocation(ticker="AAPL", weight=50.0)
        assert a.ticker == "AAPL"
        assert a.weight == 50.0

    def test_ticker_normalized(self):
        a = PortfolioAllocation(ticker="  aapl  ", weight=50.0)
        assert a.ticker == "AAPL"

    @pytest.mark.parametrize("weight", [-1, 101, 200])
    def test_invalid_weight(self, weight):
        with pytest.raises(ValidationError):
            PortfolioAllocation(ticker="AAPL", weight=weight)

    @pytest.mark.parametrize("weight", [0, 50, 100])
    def test_valid_weights(self, weight):
        a = PortfolioAllocation(ticker="AAPL", weight=weight)
        assert a.weight == weight


# ============================================================================
# AnalysisRequest
# ============================================================================


class TestAnalysisRequest:
    def test_valid(self):
        r = AnalysisRequest(ticker="AAPL")
        assert r.ticker == "AAPL"
        assert r.analysis_type == AnalysisType.COMPREHENSIVE

    def test_ticker_normalized(self):
        r = AnalysisRequest(ticker="  msft  ")
        assert r.ticker == "MSFT"

    @pytest.mark.parametrize("atype", ["fundamental", "technical", "sentiment", "comprehensive"])
    def test_valid_types(self, atype):
        r = AnalysisRequest(ticker="AAPL", analysis_type=atype)
        assert r.analysis_type == atype

    @pytest.mark.parametrize("days", [29, 3651])
    def test_invalid_lookback(self, days):
        with pytest.raises(ValidationError):
            AnalysisRequest(ticker="AAPL", lookback_days=days)

    @pytest.mark.parametrize("days", [30, 365, 3650])
    def test_valid_lookback(self, days):
        r = AnalysisRequest(ticker="AAPL", lookback_days=days)
        assert r.lookback_days == days


# ============================================================================
# UserRegistrationRequest
# ============================================================================


VALID_PASSWORD = "StrongP@ss123!"


class TestUserRegistrationRequest:
    def _valid(self, **overrides):
        defaults = dict(
            username="testuser",
            email="test@example.com",
            password=VALID_PASSWORD,
            confirm_password=VALID_PASSWORD,
        )
        defaults.update(overrides)
        return UserRegistrationRequest(**defaults)

    def test_valid_registration(self):
        r = self._valid()
        assert r.username == "testuser"
        assert r.email == "test@example.com"

    @pytest.mark.parametrize(
        "username",
        [
            "ab",  # too short
            "",  # empty
        ],
    )
    def test_username_too_short(self, username):
        with pytest.raises(ValidationError):
            self._valid(username=username)

    def test_username_too_long(self):
        with pytest.raises(ValidationError):
            self._valid(username="x" * 51)

    @pytest.mark.parametrize(
        "username",
        [
            "123abc",  # starts with number
            "user name",  # space
            "user@name",  # special char
        ],
    )
    def test_username_invalid_format(self, username):
        with pytest.raises(ValidationError):
            self._valid(username=username)

    @pytest.mark.parametrize(
        "username",
        [
            "admin",
            "root",
            "system",
            "null",
            "undefined",
            "api",
            "www",
        ],
    )
    def test_reserved_usernames(self, username):
        with pytest.raises(ValidationError, match="reserved"):
            self._valid(username=username)

    @pytest.mark.parametrize(
        "username",
        [
            "alice",
            "bob_smith",
            "user123",
            "John-Doe",
            "A1b2c3",
        ],
    )
    def test_valid_usernames(self, username):
        r = self._valid(username=username)
        assert r.username == username

    def test_password_mismatch(self):
        with pytest.raises(ValidationError, match="[Pp]assword"):
            self._valid(confirm_password="DifferentP@ss123!")

    @pytest.mark.parametrize(
        "password,missing",
        [
            ("UPPERCASE123!@#", "lowercase"),
            ("lowercase123!@#", "uppercase"),
            ("NoNumbersHere!@", "number"),
            ("NoSpecial123abc", "special"),
        ],
    )
    def test_password_missing_requirements(self, password, missing):
        with pytest.raises(ValidationError, match=missing):
            self._valid(password=password, confirm_password=password)

    def test_password_too_short(self):
        with pytest.raises(ValidationError):
            self._valid(password="Ab1!", confirm_password="Ab1!")

    def test_valid_password(self):
        r = self._valid()
        assert r.password == VALID_PASSWORD


# ============================================================================
# UserLoginRequest
# ============================================================================


class TestUserLoginRequest:
    def test_valid(self):
        r = UserLoginRequest(username_or_email="user@test.com", password="secret")
        assert r.remember_me is False

    def test_remember_me(self):
        r = UserLoginRequest(username_or_email="user", password="pass", remember_me=True)
        assert r.remember_me is True


# ============================================================================
# StrategyScreeningCriteria
# ============================================================================


class TestStrategyScreeningCriteria:
    @pytest.mark.parametrize("op", [">", ">=", "<", "<=", "==", "!=", "between"])
    def test_valid_operators(self, op):
        kwargs = dict(metric="pe_ratio", operator=op, value=20.0)
        if op == "between":
            kwargs["value_max"] = 30.0
        c = StrategyScreeningCriteria(**kwargs)
        assert c.operator == op

    def test_between_requires_value_max(self):
        with pytest.raises(ValidationError, match="value_max"):
            StrategyScreeningCriteria(metric="pe", operator="between", value=10.0)

    def test_between_with_value_max(self):
        c = StrategyScreeningCriteria(metric="pe", operator="between", value=10.0, value_max=30.0)
        assert c.value_max == 30.0

    def test_invalid_operator(self):
        with pytest.raises(ValidationError):
            StrategyScreeningCriteria(metric="pe", operator="like", value=10)


# ============================================================================
# StrategyCreateRequest
# ============================================================================


class TestStrategyCreateRequest:
    def _valid(self, **overrides):
        defaults = dict(
            name="Growth Strategy",
            category="growth",
            risk_level="moderate",
        )
        defaults.update(overrides)
        return StrategyCreateRequest(**defaults)

    def test_valid(self):
        s = self._valid()
        assert s.name == "Growth Strategy"
        assert s.risk_level == RiskLevel.MODERATE

    def test_name_too_short(self):
        with pytest.raises(ValidationError):
            self._valid(name="ab")

    def test_name_too_long(self):
        with pytest.raises(ValidationError):
            self._valid(name="x" * 101)

    @pytest.mark.parametrize(
        "risk_level",
        ["conservative", "moderate", "aggressive"],
    )
    def test_valid_risk_levels(self, risk_level):
        s = self._valid(risk_level=risk_level)
        assert s.risk_level.value == risk_level

    def test_invalid_risk_level(self):
        with pytest.raises(ValidationError):
            self._valid(risk_level="yolo")

    def test_min_investment_negative(self):
        with pytest.raises(ValidationError):
            self._valid(min_investment=-1)

    def test_min_investment_too_large(self):
        with pytest.raises(ValidationError):
            self._valid(min_investment=200_000_000)

    def test_min_investment_default(self):
        s = self._valid()
        assert s.min_investment == 1000

    def test_description_optional(self):
        s = self._valid()
        assert s.description is None

    def test_description_too_long(self):
        with pytest.raises(ValidationError):
            self._valid(description="x" * 1001)
