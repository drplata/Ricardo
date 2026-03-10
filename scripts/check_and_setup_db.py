#!/usr/bin/env python3
"""
Check database status and create super admin if needed.
"""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from datetime import UTC, datetime, timedelta

from src.auth.password import hash_password
from src.database.billing_models import PromotionalDiscount, SubscriptionTier
from src.database.connection import get_db_session
from src.database.models import User


def check_database():
    """Check all database tables."""
    print("=" * 60)
    print("DATABASE STATUS CHECK")
    print("=" * 60)

    with get_db_session() as db:
        # Check users
        print("\n=== USERS ===")
        users = db.query(User).all()
        if users:
            for u in users:
                print(f"  {u.email} | Role: {u.role} | Active: {u.is_active}")
        else:
            print("  (no users)")
        print(f"Total: {len(users)}")

        # Check for super admin
        super_admin = db.query(User).filter(User.role == "super_admin").first()
        has_super_admin = super_admin is not None

        # Check tiers
        print("\n=== SUBSCRIPTION TIERS ===")
        tiers = db.query(SubscriptionTier).filter(SubscriptionTier.is_active.is_(True)).all()
        if tiers:
            for t in tiers:
                stripe_id = t.stripe_price_id_monthly or "None"
                print(f"  {t.name}: ${t.price_monthly}/mo | Stripe: {stripe_id[:30]}...")
        else:
            print("  (no tiers)")
        print(f"Total: {len(tiers)}")

        # Check discounts
        print("\n=== PROMOTIONAL DISCOUNTS ===")
        discounts = db.query(PromotionalDiscount).all()
        if discounts:
            for d in discounts:
                print(f"  {d.code}: {d.discount_value}% off | Active: {d.is_active}")
        else:
            print("  (no discounts)")
        print(f"Total: {len(discounts)}")

        return has_super_admin, len(tiers), len(discounts)


def create_super_admin(email: str, password: str):
    """Create a super admin user."""
    with get_db_session() as db:
        # Check if exists
        existing = db.query(User).filter(User.email == email).first()
        if existing:
            print(f"\nUser {email} already exists. Updating to super_admin...")
            existing.role = "super_admin"
            existing.is_active = True
            existing.email_verified = True
            db.commit()
            print(f"Updated {email} to super_admin!")
            return

        # Create new super admin
        user = User(
            email=email,
            username=email.split("@")[0],
            password_hash=hash_password(password),
            role="super_admin",
            is_active=True,
            email_verified=True,
            created_at=datetime.now(UTC),
        )
        db.add(user)
        db.commit()
        print(f"\nCreated super admin: {email}")


def seed_tiers_if_needed():
    """Seed subscription tiers if missing."""
    with get_db_session() as db:
        existing = db.query(SubscriptionTier).count()
        if existing > 0:
            print("\nTiers already exist, skipping seed.")
            return

        print("\nSeeding subscription tiers...")
        tiers = [
            SubscriptionTier(
                name="Free",
                description="Get started with basic features",
                price_monthly=0,
                price_yearly=0,
                features={"analyses_per_month": 5, "portfolios": 3},
                max_analyses_per_week=5,
                max_portfolios=3,
                is_active=True,
                is_public=True,
                display_order=0,
            ),
            SubscriptionTier(
                name="Starter",
                description="For individual investors",
                price_monthly=15,
                price_yearly=144,
                features={"analyses_per_month": 50, "portfolios": 10},
                max_analyses_per_week=50,
                max_portfolios=10,
                paper_trading_enabled=True,
                is_active=True,
                is_public=True,
                display_order=1,
            ),
            SubscriptionTier(
                name="Professional",
                description="For serious investors and traders",
                price_monthly=49,
                price_yearly=470,
                features={"analyses_per_month": -1, "portfolios": -1},
                max_analyses_per_week=-1,
                max_portfolios=-1,
                paper_trading_enabled=True,
                live_trading_enabled=True,
                api_access_enabled=True,
                advanced_analytics_enabled=True,
                priority_support=True,
                is_active=True,
                is_public=True,
                is_highlighted=True,
                badge_text="Popular",
                display_order=2,
            ),
        ]
        for tier in tiers:
            db.add(tier)
        db.commit()
        print("Seeded 3 subscription tiers!")


def seed_beta_discount_if_needed():
    """Seed BETA80 discount if missing."""
    with get_db_session() as db:
        existing = (
            db.query(PromotionalDiscount).filter(PromotionalDiscount.code == "BETA80").first()
        )
        if existing:
            print("\nBETA80 discount already exists.")
            return

        print("\nCreating BETA80 discount...")
        discount = PromotionalDiscount(
            code="BETA80",
            description="Beta Launch - 80% off forever",
            discount_type="percentage",
            discount_value=80.0,
            duration="forever",
            max_redemptions=None,
            times_redeemed=0,
            valid_from=datetime.now(UTC),
            valid_until=datetime.now(UTC) + timedelta(days=365),
            is_active=True,
            stripe_coupon_id="BETA80",
        )
        db.add(discount)
        db.commit()
        print("Created BETA80 discount!")


if __name__ == "__main__":
    # Check current state
    has_super_admin, tier_count, discount_count = check_database()

    # Seed tiers if needed
    if tier_count == 0:
        seed_tiers_if_needed()

    # Seed beta discount if needed
    if discount_count == 0:
        seed_beta_discount_if_needed()

    # Create super admin if needed
    if not has_super_admin:
        print("\n" + "=" * 60)
        print("CREATING SUPER ADMIN")
        print("=" * 60)

        # Read from env vars, fall back to interactive prompt
        admin_email = os.getenv("ADMIN_EMAIL")
        admin_password = os.getenv("ADMIN_PASSWORD")

        if not admin_email:
            admin_email = input("Super admin email: ").strip()
        if not admin_password:
            import getpass

            admin_password = getpass.getpass("Super admin password: ")

        if not admin_email or not admin_password:
            print("ERROR: Email and password are required.")
            sys.exit(1)

        create_super_admin(admin_email, admin_password)
        print(f"\nSuper admin created: {admin_email}")

    # Final check
    print("\n" + "=" * 60)
    print("FINAL STATUS")
    print("=" * 60)
    check_database()
