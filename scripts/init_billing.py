"""
Billing System Initialization Script

Creates default subscription tiers and initializes the billing system.
Run this after setting up the database to configure billing.

Usage:
    python scripts/init_billing.py

Options:
    --reset    Remove existing tiers and recreate (careful!)
"""

import argparse
import os
import sys
from datetime import UTC, datetime, timedelta

# Add parent directory to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from src.database.billing_models import PromotionalDiscount, SubscriptionTier
from src.database.connection import get_db_session, init_db
from src.services.billing_service import get_billing_service

# Default subscription tiers
DEFAULT_TIERS = [
    {
        "name": "Free",
        "description": "Get started with basic features",
        "price_monthly": 0.0,
        "price_yearly": 0.0,
        "max_analyses_per_week": 3,
        "max_portfolios": 3,
        "paper_trading_enabled": True,
        "live_trading_enabled": False,
        "api_access_enabled": False,
        "feature_flags": {
            "basic_charts": True,
            "market_summary": True,
            "news_limited": True,
            "export_csv": False,
            "priority_support": False,
        },
        "sort_order": 0,
    },
    {
        "name": "Starter",
        "description": "For individual investors",
        "price_monthly": 15.00,
        "price_yearly": 144.00,
        "max_analyses_per_week": 50,
        "max_portfolios": 10,
        "paper_trading_enabled": True,
        "live_trading_enabled": False,
        "api_access_enabled": False,
        "feature_flags": {
            "basic_charts": True,
            "advanced_charts": True,
            "market_summary": True,
            "news_full": True,
            "export_csv": True,
            "export_pdf": False,
            "priority_support": False,
            "backtesting_basic": True,
        },
        "sort_order": 1,
    },
    {
        "name": "Professional",
        "description": "For serious investors and traders",
        "price_monthly": 49.00,
        "price_yearly": 470.00,
        "max_analyses_per_week": -1,  # Unlimited
        "max_portfolios": -1,  # Unlimited
        "paper_trading_enabled": True,
        "live_trading_enabled": True,
        "api_access_enabled": True,
        "feature_flags": {
            "basic_charts": True,
            "advanced_charts": True,
            "market_summary": True,
            "news_full": True,
            "export_csv": True,
            "export_pdf": True,
            "priority_support": True,
            "backtesting_basic": True,
            "backtesting_advanced": True,
            "alerts": True,
            "watchlists_unlimited": True,
            "api_requests_per_day": -1,  # Unlimited
        },
        "sort_order": 2,
    },
]

# Default launch promotion
DEFAULT_PROMOTION = {
    "code": "LAUNCH25",
    "description": "Launch special: 25% off first 3 months",
    "discount_type": "percentage",
    "discount_value": 25.0,
    "applies_to": "subscription",
    "duration": "repeating",
    "duration_months": 3,
    "valid_until": datetime.now(UTC) + timedelta(days=90),
    "max_redemptions": 1000,
    "min_tier_price": 0.0,
}


def create_default_tiers(db_session, reset: bool = False):
    """Create default subscription tiers."""
    print("\n📦 Setting up subscription tiers...")

    if reset:
        # Delete existing tiers
        deleted = db_session.query(SubscriptionTier).delete()
        db_session.commit()
        print(f"   Deleted {deleted} existing tiers")

    # Check for existing tiers
    existing = db_session.query(SubscriptionTier).count()
    if existing > 0 and not reset:
        print(f"   ⚠️ {existing} tiers already exist. Use --reset to recreate.")
        return

    billing_service = get_billing_service(db_session)

    for tier_config in DEFAULT_TIERS:
        tier = billing_service.create_tier(**tier_config)
        print(f"   ✅ Created tier: {tier.name} (${tier.price_monthly}/mo)")

    print(f"\n   Created {len(DEFAULT_TIERS)} subscription tiers")


def create_launch_promotion(db_session, reset: bool = False):
    """Create launch promotional discount."""
    print("\n🎉 Setting up launch promotion...")

    # Check if promotion exists
    existing = (
        db_session.query(PromotionalDiscount)
        .filter(PromotionalDiscount.code == DEFAULT_PROMOTION["code"])
        .first()
    )

    if existing and not reset:
        print(f"   ⚠️ Promotion '{DEFAULT_PROMOTION['code']}' already exists")
        return

    if existing and reset:
        db_session.delete(existing)
        db_session.commit()
        print("   Deleted existing promotion")

    billing_service = get_billing_service(db_session)

    promo = billing_service.create_promotion(**DEFAULT_PROMOTION)
    print(f"   ✅ Created promotion: {promo.code} ({promo.discount_value}% off)")
    print(f"   Valid until: {promo.valid_until.strftime('%Y-%m-%d')}")
    print(f"   Max redemptions: {promo.max_redemptions}")


def setup_stripe_products(db_session):
    """Create Stripe products and prices for each tier."""
    from src.config.settings import get_settings

    settings = get_settings()

    if not settings.STRIPE_API_KEY or settings.STRIPE_API_KEY.startswith("sk_test_your"):
        print("\n⚠️ Stripe not configured. Skipping product creation.")
        print("   Set STRIPE_API_KEY in .env to create Stripe products.")
        return

    print("\n💳 Creating Stripe products...")

    tiers = (
        db_session.query(SubscriptionTier)
        .filter(SubscriptionTier.is_active.is_(True), SubscriptionTier.price_monthly > 0)
        .all()
    )

    for tier in tiers:
        if tier.stripe_product_id:
            print(f"   ⏭️ {tier.name} already has Stripe product")
            continue

        try:
            # Create product
            import stripe

            stripe.api_key = settings.STRIPE_API_KEY

            product = stripe.Product.create(
                name=f"Robo-Advisor {tier.name}",
                description=tier.description,
                metadata={"tier_id": str(tier.tier_id)},
            )

            # Create monthly price
            monthly_price = stripe.Price.create(
                product=product.id,
                unit_amount=int(tier.price_monthly * 100),  # cents
                currency="usd",
                recurring={"interval": "month"},
                metadata={"tier_id": str(tier.tier_id), "interval": "monthly"},
            )

            # Create yearly price if exists
            yearly_price_id = None
            if tier.price_yearly and tier.price_yearly > 0:
                yearly_price = stripe.Price.create(
                    product=product.id,
                    unit_amount=int(tier.price_yearly * 100),
                    currency="usd",
                    recurring={"interval": "year"},
                    metadata={"tier_id": str(tier.tier_id), "interval": "yearly"},
                )
                yearly_price_id = yearly_price.id

            # Update tier with Stripe IDs
            tier.stripe_product_id = product.id
            tier.stripe_price_id = monthly_price.id
            tier.stripe_yearly_price_id = yearly_price_id
            db_session.commit()

            print(f"   ✅ Created Stripe product for {tier.name}")

        except Exception as e:
            print(f"   ❌ Failed to create Stripe product for {tier.name}: {e}")


def verify_setup(db_session):
    """Verify the billing system setup."""
    print("\n🔍 Verifying setup...")

    # Check tiers
    tiers = db_session.query(SubscriptionTier).all()
    print(f"   Subscription tiers: {len(tiers)}")
    for tier in tiers:
        status = "✅" if tier.is_active else "❌"
        stripe = "🔗" if tier.stripe_product_id else "⚪"
        print(f"      {status} {stripe} {tier.name}: ${tier.price_monthly}/mo")

    # Check promotions
    promotions = (
        db_session.query(PromotionalDiscount).filter(PromotionalDiscount.is_active.is_(True)).all()
    )
    print(f"   Active promotions: {len(promotions)}")
    for promo in promotions:
        print(
            f"      🏷️ {promo.code}: {promo.discount_value}{'%' if promo.discount_type == 'percentage' else '$'} off"
        )

    print("\n✅ Billing system setup complete!")


def main():
    """Main initialization function."""
    parser = argparse.ArgumentParser(description="Initialize billing system")
    parser.add_argument("--reset", action="store_true", help="Reset existing data")
    parser.add_argument("--skip-stripe", action="store_true", help="Skip Stripe setup")
    args = parser.parse_args()

    print("=" * 60)
    print("🚀 Robo-Advisor Billing System Initialization")
    print("=" * 60)

    if args.reset:
        confirm = input("\n⚠️ This will DELETE existing billing data. Continue? (yes/no): ")
        if confirm.lower() != "yes":
            print("Aborted.")
            return

    # Initialize database (creates tables if not exist)
    print("\n📊 Initializing database...")
    init_db()
    print("   Database ready")

    with get_db_session() as db:
        # Create tiers
        create_default_tiers(db, reset=args.reset)

        # Create launch promotion
        create_launch_promotion(db, reset=args.reset)

        # Setup Stripe (optional)
        if not args.skip_stripe:
            setup_stripe_products(db)

        # Verify
        verify_setup(db)

    print("\n" + "=" * 60)
    print("🎉 Billing system initialization complete!")
    print("=" * 60)
    print("\nNext steps:")
    print("1. Configure Stripe keys in .env")
    print("2. Run: python scripts/init_billing.py (again to create Stripe products)")
    print("3. Test with Stripe test cards")
    print("4. Switch to live keys for production")


if __name__ == "__main__":
    main()
