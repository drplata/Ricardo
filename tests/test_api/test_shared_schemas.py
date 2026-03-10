"""Tests for src/api/schemas – shared Pydantic enums and BaseSchema."""

from __future__ import annotations

from src.api.schemas import (
    AnalysisType,
    BaseSchema,
    OrderSide,
    OrderType,
    RiskLevel,
    SubscriptionTier,
    TimeInForce,
)

# ── Enums ────────────────────────────────────────────────────


class TestOrderSide:
    def test_values(self):
        assert OrderSide.BUY == "buy"
        assert OrderSide.SELL == "sell"

    def test_count(self):
        assert len(OrderSide) == 2


class TestOrderType:
    def test_values(self):
        assert OrderType.MARKET == "market"
        assert OrderType.LIMIT == "limit"
        assert OrderType.STOP == "stop"
        assert OrderType.STOP_LIMIT == "stop_limit"

    def test_count(self):
        assert len(OrderType) == 4


class TestTimeInForce:
    def test_values(self):
        assert TimeInForce.DAY == "day"
        assert TimeInForce.GTC == "gtc"
        assert TimeInForce.IOC == "ioc"
        assert TimeInForce.FOK == "fok"

    def test_count(self):
        assert len(TimeInForce) == 4


class TestAnalysisType:
    def test_values(self):
        assert AnalysisType.FUNDAMENTAL == "fundamental"
        assert AnalysisType.TECHNICAL == "technical"
        assert AnalysisType.SENTIMENT == "sentiment"
        assert AnalysisType.COMPREHENSIVE == "comprehensive"


class TestRiskLevel:
    def test_values(self):
        assert RiskLevel.CONSERVATIVE == "conservative"
        assert RiskLevel.MODERATE == "moderate"
        assert RiskLevel.AGGRESSIVE == "aggressive"


class TestSubscriptionTier:
    def test_values(self):
        assert SubscriptionTier.FREE == "free"
        assert SubscriptionTier.STARTER == "starter"
        assert SubscriptionTier.PROFESSIONAL == "professional"

    def test_count(self):
        assert len(SubscriptionTier) == 3


# ── BaseSchema ───────────────────────────────────────────────


class TestBaseSchema:
    def test_strips_whitespace(self):
        """BaseSchema should strip whitespace from strings."""

        class TestModel(BaseSchema):
            name: str

        m = TestModel(name="  hello  ")
        assert m.name == "hello"

    def test_extra_ignored(self):
        """BaseSchema silently drops unknown fields (safe for ORM responses)."""

        class TestModel(BaseSchema):
            name: str

        m = TestModel(name="ok", unknown_field="bad")
        assert m.name == "ok"
        assert not hasattr(m, "unknown_field")

    def test_from_attributes(self):
        """BaseSchema supports ORM-style creation."""

        class TestModel(BaseSchema):
            name: str

        class FakeORM:
            name = "from_orm"

        m = TestModel.model_validate(FakeORM())
        assert m.name == "from_orm"
