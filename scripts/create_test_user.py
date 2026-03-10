#!/usr/bin/env python3
"""
Create a non-admin test user for auth-gated flow validation.

Usage:
  TEST_USER_USERNAME=testuser \
  TEST_USER_EMAIL=testuser@strategy-investor.com \
  TEST_USER_PASSWORD='TestUser123!@#' \
  python scripts/create_test_user.py
"""

import os
import sys

# Add project root to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.auth.service import AuthService
from src.database.connection import get_db_session, init_db
from src.database.models import User


def _get_env(name: str, default: str | None = None) -> str | None:
    value = os.environ.get(name)
    return value if value is not None else default


def main() -> None:
    init_db()

    username = _get_env("TEST_USER_USERNAME", "testuser")
    email = _get_env("TEST_USER_EMAIL", "testuser@strategy-investor.com")
    password = _get_env("TEST_USER_PASSWORD")

    if not password:
        raise SystemExit(
            "TEST_USER_PASSWORD is required (minimum 12 chars, upper, lower, number, special)."
        )

    with get_db_session() as db:
        existing = db.query(User).filter(User.email == email).first()
        if existing:
            print(f"User already exists: {existing.email} (role={existing.role})")
            return

        auth_service = AuthService(db_session=db)
        result = auth_service.register_user(
            username=username,
            email=email,
            password=password,
            role="user",
            require_email_verification=False,
        )

        if result.success:
            print("✅ Test user created")
            print(f"   Username: {username}")
            print(f"   Email:    {email}")
        else:
            raise SystemExit(f"❌ Failed to create test user: {result.error_message}")


if __name__ == "__main__":
    main()
