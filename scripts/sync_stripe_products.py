#!/usr/bin/env python3
"""
Sync Subscription Products to Stripe

Creates products and prices in Stripe for all subscription tiers,
then updates the database with the Stripe price IDs.

Usage:
    python scripts/sync_stripe_products.py
    python scripts/sync_stripe_products.py --dry-run  # Preview without creating
"""

import argparse
import os
import sys

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))

from dotenv import load_dotenv

load_dotenv()

import stripe

from src.database.billing_models import SubscriptionTier
from src.database.connection import get_db_session

# Initialize Stripe
stripe.api_key = os.getenv("STRIPE_API_KEY")

# Colors for output
GREEN = "\033[92m"
YELLOW = "\033[93m"
RED = "\033[91m"
BLUE = "\033[94m"
RESET = "\033[0m"


def get_or_create_product(tier: SubscriptionTier, dry_run: bool = False) -> str:
    """Get existing or create new Stripe product for a tier."""

    # Search for existing product by name
    products = stripe.Product.search(query=f"name:'{tier.name}'", limit=1)

    if products.data:
        product = products.data[0]
        print(f"  {BLUE}Found existing product:{RESET} {product.id}")
        return product.id

    if dry_run:
        print(f"  {YELLOW}[DRY RUN] Would create product:{RESET} {tier.name}")
        return "prod_dry_run"

    # Create new product
    product = stripe.Product.create(
        name=tier.name,
        description=tier.description or f"{tier.name} subscription plan",
        metadata={
            "tier_id": str(tier.tier_id),
            "tier_name": tier.name,
        },
    )

    print(f"  {GREEN}Created product:{RESET} {product.id}")
    return product.id


def get_or_create_price(
    product_id: str, amount: float, interval: str, tier: SubscriptionTier, dry_run: bool = False
) -> str:
    """Get existing or create new Stripe price."""

    amount_cents = int(amount * 100)

    if dry_run:
        print(f"    {YELLOW}[DRY RUN] Would create {interval}ly price:{RESET} ${amount}")
        return f"price_dry_run_{interval}"

    # Search for existing price
    prices = stripe.Price.list(product=product_id, active=True, type="recurring", limit=100)

    for price in prices.data:
        if price.unit_amount == amount_cents and price.recurring.interval == interval:
            print(f"    {BLUE}Found existing {interval}ly price:{RESET} {price.id}")
            return price.id

    # Create new price
    price = stripe.Price.create(
        product=product_id,
        unit_amount=amount_cents,
        currency="usd",
        recurring={"interval": interval},
        metadata={"tier_id": str(tier.tier_id), "tier_name": tier.name, "billing_period": interval},
    )

    print(f"    {GREEN}Created {interval}ly price:{RESET} {price.id}")
    return price.id


def sync_tier_to_stripe(tier: SubscriptionTier, dry_run: bool = False) -> dict:
    """Sync a single tier to Stripe and return price IDs."""

    result = {"product_id": None, "price_monthly": None, "price_yearly": None}

    # Skip free tier (no Stripe product needed)
    if tier.price_monthly == 0:
        print(f"\n{YELLOW}Skipping {tier.name} (free tier){RESET}")
        return result

    print(f"\n{GREEN}Processing: {tier.name}{RESET}")
    print(f"  Monthly: ${tier.price_monthly:.2f}")
    if tier.price_yearly:
        print(f"  Yearly: ${tier.price_yearly:.2f}")

    # Get or create product
    product_id = get_or_create_product(tier, dry_run)
    result["product_id"] = product_id

    # Get or create monthly price
    if tier.price_monthly > 0:
        result["price_monthly"] = get_or_create_price(
            product_id, tier.price_monthly, "month", tier, dry_run
        )

    # Get or create yearly price
    if tier.price_yearly and tier.price_yearly > 0:
        result["price_yearly"] = get_or_create_price(
            product_id, tier.price_yearly, "year", tier, dry_run
        )

    return result


def update_tier_stripe_ids(tier: SubscriptionTier, stripe_ids: dict, db, dry_run: bool = False):
    """Update tier with Stripe price IDs."""

    if dry_run:
        print(f"  {YELLOW}[DRY RUN] Would update database with price IDs{RESET}")
        return

    if stripe_ids["price_monthly"]:
        tier.stripe_price_id_monthly = stripe_ids["price_monthly"]

    if stripe_ids["price_yearly"]:
        tier.stripe_price_id_yearly = stripe_ids["price_yearly"]

    db.commit()
    print(f"  {GREEN}✓ Database updated{RESET}")


def main():
    parser = argparse.ArgumentParser(description="Sync subscription tiers to Stripe")
    parser.add_argument("--dry-run", action="store_true", help="Preview without creating")
    args = parser.parse_args()

    print("=" * 60)
    print(f"{GREEN}🔄 Stripe Product Sync{RESET}")
    print("=" * 60)

    if args.dry_run:
        print(f"\n{YELLOW}DRY RUN MODE - No changes will be made{RESET}\n")

    # Check Stripe API key
    if not stripe.api_key:
        print(f"{RED}Error: STRIPE_API_KEY not set{RESET}")
        sys.exit(1)

    # Check if using live keys
    is_live = stripe.api_key.startswith("sk_live_")
    print(f"Stripe Mode: {GREEN if is_live else YELLOW}{'LIVE' if is_live else 'TEST'}{RESET}")

    if is_live and not args.dry_run:
        confirm = input(f"\n{RED}⚠️  You are using LIVE Stripe keys. Continue? (yes/no): {RESET}")
        if confirm.lower() != "yes":
            print("Aborted.")
            sys.exit(0)

    # Get all tiers from database
    with get_db_session() as db:
        tiers = (
            db.query(SubscriptionTier)
            .filter(SubscriptionTier.is_active.is_(True))
            .order_by(SubscriptionTier.display_order)
            .all()
        )

        if not tiers:
            print(f"\n{YELLOW}No active subscription tiers found in database.{RESET}")
            print("Run: python scripts/init_billing.py first")
            sys.exit(1)

        print(f"\nFound {len(tiers)} active tiers:")
        for tier in tiers:
            print(f"  - {tier.name}: ${tier.price_monthly}/mo")

        # Sync each tier
        results = {}
        for tier in tiers:
            stripe_ids = sync_tier_to_stripe(tier, args.dry_run)
            results[tier.name] = stripe_ids

            # Update database
            if stripe_ids["price_monthly"] or stripe_ids["price_yearly"]:
                update_tier_stripe_ids(tier, stripe_ids, db, args.dry_run)

    # Summary
    print("\n" + "=" * 60)
    print(f"{GREEN}✅ Sync Complete!{RESET}")
    print("=" * 60)

    print("\nStripe Price IDs:")
    for tier_name, ids in results.items():
        if ids["price_monthly"] or ids["price_yearly"]:
            print(f"\n  {tier_name}:")
            if ids["price_monthly"]:
                print(f"    Monthly: {ids['price_monthly']}")
            if ids["price_yearly"]:
                print(f"    Yearly:  {ids['price_yearly']}")

    if not args.dry_run:
        print(f"\n{GREEN}Database has been updated with Stripe price IDs.{RESET}")
        print("\nNext steps:")
        print("1. Verify products in Stripe Dashboard → Products")
        print("2. Test checkout flow on your billing page")
    else:
        print(f"\n{YELLOW}Run without --dry-run to apply changes.{RESET}")


if __name__ == "__main__":
    main()
