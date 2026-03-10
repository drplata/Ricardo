"""
Custom Strategy & KPI Database Models (§1 Custom Strategy Creator)

Models for user-created strategies with KPI-based screening criteria.
Users can select up to 4 KPIs, set thresholds, and publish strategies
to the community.
"""

from datetime import UTC, datetime
from enum import StrEnum

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    Column,
    DateTime,
    Float,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy import Enum as SQLEnum
from sqlalchemy.orm import relationship

from src.database.connection import Base


def utc_now():
    return datetime.now(UTC)


# --------------------------------------------------------------------------- #
#  Enums                                                                       #
# --------------------------------------------------------------------------- #


class KPICategory(StrEnum):
    FUNDAMENTAL = "fundamental"
    TECHNICAL = "technical"
    RISK = "risk"
    SENTIMENT = "sentiment"
    GROWTH = "growth"
    VALUATION = "valuation"


class KPIOperator(StrEnum):
    GT = ">"
    LT = "<"
    GTE = ">="
    LTE = "<="
    BETWEEN = "between"
    EQ = "=="


# --------------------------------------------------------------------------- #
#  KPI Definition Registry                                                     #
# --------------------------------------------------------------------------- #


class KPIDefinition(Base):
    """All selectable KPI metrics for custom strategy creation."""

    __tablename__ = "kpi_definitions"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(100), nullable=False)
    key = Column(String(50), unique=True, nullable=False, index=True)
    category = Column(
        SQLEnum(KPICategory, values_callable=lambda x: [e.value for e in x]),
        nullable=False,
        index=True,
    )
    description = Column(Text)
    unit = Column(String(30))  # "ratio", "percentage", "dollars", "score"
    default_operator = Column(String(10), default="<")
    default_threshold = Column(Float)
    min_value = Column(Float, nullable=True)
    max_value = Column(Float, nullable=True)
    data_source = Column(String(30), default="fmp")  # "fmp", "calculated", "yfinance"
    is_active = Column(Boolean, default=True, index=True)
    created_at = Column(DateTime(timezone=True), default=utc_now)

    # Reverse relation
    selections = relationship(
        "StrategyKPISelection", back_populates="kpi", cascade="all, delete-orphan"
    )


# --------------------------------------------------------------------------- #
#  Custom Strategy                                                             #
# --------------------------------------------------------------------------- #


class CustomStrategy(Base):
    """User-created investment strategy."""

    __tablename__ = "custom_strategies"

    id = Column(Integer, primary_key=True, autoincrement=True)
    user_id = Column(
        Integer, ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    name = Column(String(100), nullable=False)
    slug = Column(String(120), nullable=False, index=True)
    description = Column(String(500))
    risk_level = Column(Integer, nullable=False)  # 1-10
    time_horizon = Column(String(20), nullable=False)  # short, medium, long
    investment_category = Column(String(30), nullable=False)  # growth, value, income, etc.
    is_published = Column(Boolean, default=False, index=True)
    is_approved = Column(Boolean, default=True)  # admin moderation
    used_count = Column(Integer, default=0)
    is_deleted = Column(Boolean, default=False)
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)

    # Phase L — Community extension columns
    published_at = Column(DateTime(timezone=True), nullable=True)  # when first published
    copied_from_id = Column(
        Integer, ForeignKey("custom_strategies.id", ondelete="SET NULL"), nullable=True
    )  # original strategy if this is a copy
    view_count = Column(Integer, default=0)
    copy_count = Column(Integer, default=0)
    avg_rating = Column(Float, nullable=True)
    rating_count = Column(Integer, default=0)

    # Relationships
    kpi_selections = relationship(
        "StrategyKPISelection",
        back_populates="strategy",
        cascade="all, delete-orphan",
        order_by="StrategyKPISelection.priority",
    )

    __table_args__ = (
        UniqueConstraint("user_id", "name", name="uq_custom_strategy_user_name"),
        CheckConstraint("risk_level >= 1 AND risk_level <= 10", name="ck_risk_level_range"),
        Index("idx_custom_strategy_published", "is_published", "is_approved", "is_deleted"),
    )


# --------------------------------------------------------------------------- #
#  Strategy KPI Selection  (pivot table)                                       #
# --------------------------------------------------------------------------- #


class StrategyKPISelection(Base):
    """Links a KPI to a custom strategy with operator + threshold."""

    __tablename__ = "strategy_kpi_selections"

    id = Column(Integer, primary_key=True, autoincrement=True)
    strategy_id = Column(
        Integer, ForeignKey("custom_strategies.id", ondelete="CASCADE"), nullable=False
    )
    kpi_id = Column(Integer, ForeignKey("kpi_definitions.id", ondelete="CASCADE"), nullable=False)
    operator = Column(String(10), nullable=False)  # ">", "<", ">=", "<=", "between", "=="
    threshold_value = Column(Float, nullable=False)
    threshold_value_upper = Column(Float, nullable=True)  # for "between"
    priority = Column(Integer, nullable=False)  # 1-4

    # Relationships
    strategy = relationship("CustomStrategy", back_populates="kpi_selections")
    kpi = relationship("KPIDefinition", back_populates="selections")

    __table_args__ = (
        UniqueConstraint("strategy_id", "kpi_id", name="uq_strategy_kpi"),
        CheckConstraint("priority >= 1 AND priority <= 4", name="ck_priority_range"),
    )


# --------------------------------------------------------------------------- #
#  Book Recommendations (§2 Affiliate Links)                                   #
# --------------------------------------------------------------------------- #


class StrategyBookRecommendation(Base):
    """Book recommendations with Amazon affiliate links per strategy."""

    __tablename__ = "strategy_book_recommendations"

    id = Column(Integer, primary_key=True, autoincrement=True)
    # Polymorphic FK: points to investment_strategies.id when strategy_type='system'
    # or custom_strategies.id when strategy_type='custom'. No single FK possible.
    strategy_id = Column(Integer, nullable=False, index=True)
    strategy_type = Column(String(10), nullable=False, default="system")  # "system" or "custom"
    title = Column(String(200), nullable=False)
    author = Column(String(100), nullable=False)
    description = Column(String(500))
    cover_image_url = Column(String(500), nullable=True)
    amazon_affiliate_url = Column(String(500), nullable=False)
    amazon_asin = Column(String(20), nullable=True)
    display_order = Column(Integer, default=1)
    is_active = Column(Boolean, default=True)
    click_count = Column(Integer, default=0)
    created_at = Column(DateTime(timezone=True), default=utc_now)
    updated_at = Column(DateTime(timezone=True), default=utc_now, onupdate=utc_now)
    created_by = Column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True)

    __table_args__ = (
        CheckConstraint("strategy_type IN ('system', 'custom')", name="ck_book_strategy_type"),
        UniqueConstraint(
            "strategy_id", "strategy_type", "display_order", name="uq_book_strategy_order"
        ),
    )
