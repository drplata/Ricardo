"""
API Cost Tracking Model

Stores per-call cost records for all external API providers:
- Data providers: FMP, Polygon, Tiingo, yfinance
- AI providers: Gemini, Claude, Grok
- SDLC agent runs

Used by the Admin Cost Dashboard (BF-4) to display spending by provider
and trigger alerts when daily spend exceeds the configured threshold.
"""

from datetime import UTC, datetime

from sqlalchemy import Column, DateTime, Index, Integer, Numeric, String

from src.database.connection import Base


def utc_now() -> datetime:
    """Return current UTC time (timezone-aware). Use instead of datetime.utcnow()."""
    return datetime.now(UTC)


class ApiCostTracking(Base):
    """
    Records a single API call (or batch of calls) with cost estimation.

    One row is written per call (or per aggregation window for high-frequency
    providers). Estimated costs are based on published pricing at time of
    implementation and should be reviewed quarterly.
    """

    __tablename__ = "api_cost_tracking"

    id = Column(Integer, primary_key=True, autoincrement=True)

    # Provider identity
    provider = Column(
        String(50),
        nullable=False,
        index=True,
        comment="fmp | polygon | tiingo | yfinance | gemini | claude | grok | sdlc",
    )
    call_type = Column(
        String(100),
        nullable=False,
        comment="Endpoint path or model name (e.g. /stable/historical-price-full, gemini-2.0-flash)",
    )

    # Token usage (AI providers only)
    tokens_in = Column(Integer, nullable=True, comment="Input / prompt tokens consumed")
    tokens_out = Column(Integer, nullable=True, comment="Output / completion tokens consumed")

    # Call volume
    calls = Column(Integer, nullable=False, default=1, comment="Number of API calls in this record")

    # Cost
    estimated_cost_usd = Column(
        Numeric(10, 6),
        nullable=True,
        comment="Estimated USD cost based on published provider pricing",
    )

    # Timestamp
    recorded_at = Column(
        DateTime(timezone=True),
        nullable=False,
        default=utc_now,
        index=True,
    )

    __table_args__ = (
        # Composite index for dashboard queries that filter by provider + date range
        Index("ix_api_cost_tracking_provider_recorded", "provider", "recorded_at"),
        # Single-column indexes created via index=True on provider and recorded_at columns
        {"extend_existing": True},
    )

    def __repr__(self) -> str:
        return (
            f"<ApiCostTracking(provider='{self.provider}', "
            f"call_type='{self.call_type}', "
            f"cost=${self.estimated_cost_usd})>"
        )
