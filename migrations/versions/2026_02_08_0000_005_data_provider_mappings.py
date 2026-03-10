"""005 data provider field mappings

Create data_providers, canonical_fields, and provider_field_mappings tables
for the §4 Multi-Provider Data Architecture.

Revision ID: 005_data_provider_mappings
Revises: 8e6c939f9d3d
Create Date: 2026-02-08

"""

from alembic import op
import sqlalchemy as sa

# revision identifiers, used by Alembic.
revision = "005_data_provider_mappings"
down_revision = "8e6c939f9d3d"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Create enum types for PostgreSQL
    data_provider_name = sa.Enum(
        "fmp",
        "yfinance",
        "alpaca",
        "polygon",
        "tiingo",
        name="data_provider_name",
    )
    field_category = sa.Enum(
        "profile",
        "quote",
        "valuation",
        "fundamental",
        "financial_health",
        "dividend",
        "growth",
        "risk",
        "analyst",
        "meta",
        name="field_category",
    )
    field_data_type = sa.Enum(
        "float",
        "int",
        "str",
        "bool",
        "datetime",
        "json",
        name="field_data_type",
    )

    # ----- data_providers -----
    op.create_table(
        "data_providers",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", data_provider_name, nullable=False),
        sa.Column("display_name", sa.String(50), nullable=False),
        sa.Column("is_enabled", sa.Boolean(), server_default="true", nullable=True),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("requires_api_key", sa.Boolean(), nullable=True),
        sa.Column("api_key_env_var", sa.String(50), nullable=True),
        sa.Column("base_url", sa.String(200), nullable=True),
        sa.Column("rate_limit_rpm", sa.Integer(), nullable=True),
        sa.Column("notes", sa.Text(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_data_providers_name", "data_providers", ["name"])

    # ----- canonical_fields -----
    op.create_table(
        "canonical_fields",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column("name", sa.String(60), nullable=False),
        sa.Column("category", field_category, nullable=False),
        sa.Column("data_type", field_data_type, nullable=False),
        sa.Column("description", sa.String(200), nullable=True),
        sa.Column("unit", sa.String(20), nullable=True),
        sa.Column("is_computed", sa.Boolean(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("name"),
    )
    op.create_index("ix_canonical_fields_name", "canonical_fields", ["name"])
    op.create_index("ix_canonical_fields_category", "canonical_fields", ["category"])

    # ----- provider_field_mappings -----
    op.create_table(
        "provider_field_mappings",
        sa.Column("id", sa.Integer(), autoincrement=True, nullable=False),
        sa.Column(
            "provider_id",
            sa.Integer(),
            sa.ForeignKey("data_providers.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "canonical_field_id",
            sa.Integer(),
            sa.ForeignKey("canonical_fields.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("endpoint", sa.String(60), nullable=False),
        sa.Column("provider_field", sa.String(100), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=True),
        sa.Column("transform", sa.String(200), nullable=True),
        sa.Column("fallback_field", sa.String(100), nullable=True),
        sa.Column("notes", sa.String(200), nullable=True),
        sa.Column("is_enabled", sa.Boolean(), server_default="true", nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=True),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "provider_id",
            "endpoint",
            "provider_field",
            name="uq_provider_endpoint_field",
        ),
    )
    op.create_index(
        "ix_mapping_provider_endpoint",
        "provider_field_mappings",
        ["provider_id", "endpoint"],
    )


def downgrade() -> None:
    op.drop_table("provider_field_mappings")
    op.drop_table("canonical_fields")
    op.drop_table("data_providers")

    # Drop enum types (PostgreSQL)
    sa.Enum(name="data_provider_name").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="field_category").drop(op.get_bind(), checkfirst=True)
    sa.Enum(name="field_data_type").drop(op.get_bind(), checkfirst=True)
