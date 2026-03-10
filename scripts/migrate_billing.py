"""
Billing Database Migration Script

Adds all billing-related tables and columns to the database.
Run this script once to set up the billing infrastructure.

Usage:
    python scripts/migrate_billing.py
"""

import os
import sys

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from sqlalchemy import inspect, text

from src.database.billing_models import (
    SubscriptionTier,
)
from src.database.connection import Base, SessionLocal, engine

# Import all models to register them with Base


def get_existing_tables(conn):
    """Get list of existing table names."""
    inspector = inspect(conn)
    return inspector.get_table_names()


def get_existing_columns(conn, table_name):
    """Get list of existing column names for a table."""
    inspector = inspect(conn)
    columns = inspector.get_columns(table_name)
    return [col["name"] for col in columns]


def migrate():
    """Run database migrations for billing."""
    print("=" * 60)
    print("BILLING DATABASE MIGRATION")
    print("=" * 60)

    with engine.connect() as conn:
        existing_tables = get_existing_tables(conn)
        print(f"\nExisting tables: {len(existing_tables)}")

        # 1. Add stripe_customer_id to users table if missing
        if "users" in existing_tables:
            user_columns = get_existing_columns(conn, "users")
            if "stripe_customer_id" not in user_columns:
                print("\n[+] Adding stripe_customer_id to users table...")
                conn.execute(
                    text("""
                    ALTER TABLE users
                    ADD COLUMN stripe_customer_id VARCHAR(255)
                """)
                )
                conn.commit()
                # Create unique index
                try:
                    conn.execute(
                        text("""
                        CREATE UNIQUE INDEX ix_users_stripe_customer_id ON users(stripe_customer_id)
                    """)
                    )
                    conn.commit()
                except Exception:
                    pass  # Index may already exist
                print("    ✓ Added stripe_customer_id column")
            else:
                print("\n[✓] users.stripe_customer_id already exists")

        # 2. Create billing tables
        billing_tables = [
            "subscription_tiers",
            "subscriptions",
            "compute_credits",
            "credit_transactions",
            "credit_purchases",
            "payments",
            "promotional_discounts",
            "discount_applications",
            "billing_metrics",
        ]

        print("\n[+] Creating billing tables...")

        # Create all tables that don't exist
        tables_to_create = [t for t in billing_tables if t not in existing_tables]

        if tables_to_create:
            print(f"    Creating: {', '.join(tables_to_create)}")
            Base.metadata.create_all(engine, checkfirst=True)
            print("    ✓ Tables created")
        else:
            print("    ✓ All billing tables already exist")

        # 3. Seed default subscription tiers
        print("\n[+] Checking subscription tiers...")

        with SessionLocal() as session:
            existing_tiers = session.query(SubscriptionTier).count()

            if existing_tiers == 0:
                print("    Seeding default tiers...")

                default_tiers = [
                    SubscriptionTier(
                        name="Free",
                        description="Get started with basic features",
                        price_monthly=0.0,
                        price_yearly=0.0,
                        max_analyses_per_week=5,
                        max_portfolios=3,
                        max_watchlist_items=10,
                        paper_trading_enabled=False,
                        live_trading_enabled=False,
                        api_access_enabled=False,
                        advanced_analytics_enabled=False,
                        priority_support=False,
                        features={
                            "basic_analysis": True,
                            "market_news": True,
                        },
                        display_order=0,
                        is_active=True,
                        is_public=True,
                    ),
                    SubscriptionTier(
                        name="Starter",
                        description="For individual investors",
                        price_monthly=15.00,
                        price_yearly=144.00,
                        max_analyses_per_week=50,
                        max_portfolios=10,
                        max_watchlist_items=50,
                        paper_trading_enabled=True,
                        live_trading_enabled=False,
                        api_access_enabled=False,
                        advanced_analytics_enabled=False,
                        priority_support=False,
                        features={
                            "basic_analysis": True,
                            "market_news": True,
                            "paper_trading": True,
                            "email_alerts": True,
                        },
                        display_order=1,
                        is_active=True,
                        is_public=True,
                    ),
                    SubscriptionTier(
                        name="Professional",
                        description="For serious investors and traders",
                        price_monthly=49.00,
                        price_yearly=470.00,
                        max_analyses_per_week=-1,  # Unlimited
                        max_portfolios=-1,  # Unlimited
                        max_watchlist_items=-1,
                        paper_trading_enabled=True,
                        live_trading_enabled=True,
                        api_access_enabled=True,
                        advanced_analytics_enabled=True,
                        priority_support=True,
                        features={
                            "basic_analysis": True,
                            "advanced_analysis": True,
                            "market_news": True,
                            "paper_trading": True,
                            "live_trading": True,
                            "api_access": True,
                            "email_alerts": True,
                            "sms_alerts": True,
                        },
                        display_order=2,
                        badge_text="Most Popular",
                        is_highlighted=True,
                        is_active=True,
                        is_public=True,
                    ),
                ]

                for tier in default_tiers:
                    session.add(tier)

                session.commit()
                print(f"    ✓ Created {len(default_tiers)} subscription tiers")
            else:
                print(f"    ✓ {existing_tiers} tiers already exist")

    print("\n" + "=" * 60)
    print("MIGRATION COMPLETE")
    print("=" * 60)
    print("\nBilling infrastructure is ready!")
    print("\nNext steps:")
    print("1. Configure Stripe products/prices in Stripe Dashboard")
    print("2. Update subscription_tiers with Stripe price IDs")
    print("3. Start the webhook server: python -m uvicorn src.api.webhook_server:app --port 8000")
    print("4. Run Stripe CLI: stripe listen --forward-to localhost:8000/webhook/stripe")


if __name__ == "__main__":
    migrate()
