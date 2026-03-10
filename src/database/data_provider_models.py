"""
Data Provider Field Mapping Models

Provides a relational mapping between external data provider field names
and our canonical (standardized) field names. This allows adding new
data providers (Polygon, Tiingo, etc.) without changing application code —
just insert new mapping rows.

Tables:
- data_providers: Registry of supported data providers
- canonical_fields: Our standardized field definitions
- provider_field_mappings: Maps provider-specific field names to canonical fields
"""

import enum
from datetime import UTC, datetime

from sqlalchemy import (
    Boolean,
    Column,
    DateTime,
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

# =============================================================================
# Enums
# =============================================================================


class DataProviderName(enum.StrEnum):
    """Supported data providers."""

    FMP = "fmp"
    YFINANCE = "yfinance"
    ALPACA = "alpaca"  # deprecated — kept for DB row compatibility
    POLYGON = "polygon"
    TIINGO = "tiingo"


class FieldCategory(enum.StrEnum):
    """Categories for canonical fields."""

    PROFILE = "profile"
    QUOTE = "quote"
    VALUATION = "valuation"
    FUNDAMENTAL = "fundamental"
    FINANCIAL_HEALTH = "financial_health"
    DIVIDEND = "dividend"
    GROWTH = "growth"
    RISK = "risk"
    ANALYST = "analyst"
    META = "meta"


class FieldDataType(enum.StrEnum):
    """Python data types for field values."""

    FLOAT = "float"
    INT = "int"
    STR = "str"
    BOOL = "bool"
    DATETIME = "datetime"
    JSON = "json"


# =============================================================================
# Models
# =============================================================================


class DataProvider(Base):
    """
    Registry of data providers.

    Each provider has a name, priority (lower = tried first),
    and configuration for rate limits and API details.
    """

    __tablename__ = "data_providers"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(
        SQLEnum(
            DataProviderName,
            name="data_provider_name",
            values_callable=lambda obj: [e.value for e in obj],
        ),
        unique=True,
        nullable=False,
        index=True,
    )
    display_name = Column(String(50), nullable=False)
    is_enabled = Column(Boolean, default=True, server_default="true")
    priority = Column(Integer, default=100, nullable=False)  # Lower = higher priority
    requires_api_key = Column(Boolean, default=True)
    api_key_env_var = Column(String(50), nullable=True)  # e.g. "FMP_API_KEY"
    base_url = Column(String(200), nullable=True)
    rate_limit_rpm = Column(Integer, nullable=True)  # Requests per minute
    notes = Column(Text, nullable=True)

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))
    updated_at = Column(
        DateTime(timezone=True),
        default=lambda: datetime.now(UTC),
        onupdate=lambda: datetime.now(UTC),
    )

    # Relationships
    field_mappings = relationship(
        "ProviderFieldMapping", back_populates="provider", cascade="all, delete-orphan"
    )


class CanonicalField(Base):
    """
    Our standardized field definitions.

    These are the field names used internally throughout the app.
    Every data provider maps its own field names to these.
    """

    __tablename__ = "canonical_fields"

    id = Column(Integer, primary_key=True, autoincrement=True)
    name = Column(String(60), unique=True, nullable=False, index=True)
    category = Column(
        SQLEnum(
            FieldCategory,
            name="field_category",
            values_callable=lambda obj: [e.value for e in obj],
        ),
        nullable=False,
        index=True,
    )
    data_type = Column(
        SQLEnum(
            FieldDataType,
            name="field_data_type",
            values_callable=lambda obj: [e.value for e in obj],
        ),
        nullable=False,
        default=FieldDataType.FLOAT,
    )
    description = Column(String(200), nullable=True)
    unit = Column(String(20), nullable=True)  # e.g. "USD", "%", "ratio"
    is_computed = Column(Boolean, default=False)  # True if derived, not raw

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))

    # Relationships
    provider_mappings = relationship(
        "ProviderFieldMapping", back_populates="canonical_field", cascade="all, delete-orphan"
    )


class ProviderFieldMapping(Base):
    """
    Maps a provider-specific field name to a canonical field.

    Example rows:
        provider=fmp, endpoint="profile", provider_field="companyName"
            → canonical_field="company_name"
        provider=yfinance, endpoint="info", provider_field="longName"
            → canonical_field="company_name"

    The `transform` column holds an optional expression for value conversion,
    e.g. "value * 100" to convert a 0.15 ratio to 15%.
    """

    __tablename__ = "provider_field_mappings"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Provider FK
    provider_id = Column(
        Integer,
        ForeignKey("data_providers.id", ondelete="CASCADE"),
        nullable=False,
    )

    # Canonical field FK
    canonical_field_id = Column(
        Integer,
        ForeignKey("canonical_fields.id", ondelete="CASCADE"),
        nullable=False,
    )

    # Provider-specific details
    endpoint = Column(String(60), nullable=False)  # e.g. "profile", "ratios", "info", "quote"
    provider_field = Column(String(100), nullable=False)  # Field name in provider response
    priority = Column(Integer, default=0)  # If same field in multiple endpoints, lower = preferred
    transform = Column(String(200), nullable=True)  # Optional: "value * 100", "value / 100"
    fallback_field = Column(String(100), nullable=True)  # Alternate field name to try
    notes = Column(String(200), nullable=True)

    is_enabled = Column(Boolean, default=True, server_default="true")

    created_at = Column(DateTime(timezone=True), default=lambda: datetime.now(UTC))

    # Relationships
    provider = relationship("DataProvider", back_populates="field_mappings")
    canonical_field = relationship("CanonicalField", back_populates="provider_mappings")

    # Constraints
    __table_args__ = (
        UniqueConstraint(
            "provider_id",
            "endpoint",
            "provider_field",
            name="uq_provider_endpoint_field",
        ),
        Index(
            "ix_mapping_provider_endpoint",
            "provider_id",
            "endpoint",
        ),
    )
