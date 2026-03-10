#!/usr/bin/env python3
"""
Broker Encryption Key Rotation Script (E1-5)

Usage:
  1. Set BROKER_ENCRYPTION_KEY to the NEW key
  2. Set BROKER_ENCRYPTION_KEY_OLD to the PREVIOUS key
  3. Run: python scripts/rotate_broker_keys.py
  4. Once verified, remove BROKER_ENCRYPTION_KEY_OLD from .env

This re-encrypts all broker_connection.provider_user_secret values
under the new key. A dry-run mode is available with --dry-run.
"""

import argparse
import os
import sys

# Add project root to path
sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))


def main():
    parser = argparse.ArgumentParser(description="Rotate broker encryption keys")
    parser.add_argument(
        "--dry-run",
        action="store_true",
        help="Show what would be changed without modifying the database",
    )
    args = parser.parse_args()

    # Validate env
    if not os.getenv("BROKER_ENCRYPTION_KEY"):
        print("ERROR: BROKER_ENCRYPTION_KEY not set")
        sys.exit(1)
    if not os.getenv("BROKER_ENCRYPTION_KEY_OLD"):
        print("ERROR: BROKER_ENCRYPTION_KEY_OLD not set (needed for rotation)")
        sys.exit(1)

    from src.database.broker_models import BrokerConnection
    from src.database.session import SessionLocal
    from src.utils.crypto import rotate_broker_secret

    db = SessionLocal()
    try:
        connections = (
            db.query(BrokerConnection)
            .filter(
                BrokerConnection.provider_user_secret.isnot(None),
                BrokerConnection.provider_user_secret != "",
            )
            .all()
        )

        print(f"Found {len(connections)} broker connections with secrets")

        rotated = 0
        skipped = 0
        errors = 0

        for conn in connections:
            try:
                new_secret, changed = rotate_broker_secret(conn.provider_user_secret)
                if changed:
                    if args.dry_run:
                        print(
                            f"  [DRY-RUN] Would rotate connection {conn.id} (user {conn.user_id})"
                        )
                    else:
                        conn.provider_user_secret = new_secret
                        print(f"  Rotated connection {conn.id} (user {conn.user_id})")
                    rotated += 1
                else:
                    skipped += 1
            except Exception as e:
                print(f"  ERROR on connection {conn.id}: {e}")
                errors += 1

        if not args.dry_run and rotated > 0:
            db.commit()
            print(f"\nCommitted {rotated} rotations to database")
        elif args.dry_run:
            print(f"\n[DRY-RUN] Would rotate {rotated} secrets")

        print(f"\nSummary: rotated={rotated}, already_current={skipped}, errors={errors}")

        if errors > 0:
            sys.exit(1)

    finally:
        db.close()


if __name__ == "__main__":
    main()
