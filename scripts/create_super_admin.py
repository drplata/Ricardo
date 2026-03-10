#!/usr/bin/env python3
"""
Super Admin Setup Script

Creates the initial super administrator account for the Robo-Advisor application.
Run this script once during initial setup.

Usage:
    python scripts/create_super_admin.py

You will be prompted to enter:
- Username
- Email
- Password (must meet security requirements)
"""

import getpass
import os
import sys

# Add project root to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.auth.password import PasswordHasher, check_password_strength, generate_temp_password
from src.database.connection import get_db_session, init_db
from src.database.models import User


def create_super_admin():  # noqa: C901
    """Interactive super admin creation."""
    print("=" * 60)
    print("🔐 Robo-Advisor Super Admin Setup")
    print("=" * 60)
    print()

    # Initialize database
    print("Initializing database...")
    try:
        init_db()
        print("✅ Database initialized")
    except Exception as e:
        print(f"⚠️  Database warning: {e}")

    print()

    # Check if super admin already exists
    with get_db_session() as db:
        existing = db.query(User).filter(User.role == "super_admin").first()

        if existing:
            print(f"⚠️  Super admin already exists: {existing.username}")
            response = input("Create another super admin? (yes/no): ").strip().lower()
            if response != "yes":
                print("Aborted.")
                return

    # Get credentials
    print()
    print("Enter credentials for the super admin account:")
    print("-" * 40)

    # Username
    while True:
        username = input("Username: ").strip()
        if len(username) < 3:
            print("  ❌ Username must be at least 3 characters")
            continue
        if len(username) > 50:
            print("  ❌ Username must be at most 50 characters")
            continue

        # Check if exists
        with get_db_session() as db:
            if db.query(User).filter(User.username == username).first():
                print("  ❌ Username already exists")
                continue

        break

    # Email
    while True:
        email = input("Email: ").strip().lower()
        if "@" not in email or "." not in email:
            print("  ❌ Please enter a valid email address")
            continue

        # Check if exists
        with get_db_session() as db:
            if db.query(User).filter(User.email == email).first():
                print("  ❌ Email already registered")
                continue

        break

    # Password
    print()
    print("Password requirements:")
    print("  • Minimum 12 characters")
    print("  • At least 1 uppercase letter")
    print("  • At least 1 lowercase letter")
    print("  • At least 1 digit")
    print("  • At least 1 special character (!@#$%^&*...)")
    print()

    use_generated = input("Generate a secure password? (yes/no): ").strip().lower()

    if use_generated == "yes":
        password = generate_temp_password(20)
        print()
        print(f"Generated password: {password}")
        print()
        print("⚠️  SAVE THIS PASSWORD - it will not be shown again!")
        input("Press Enter to continue...")
    else:
        while True:
            password = getpass.getpass("Password: ")

            # Check strength
            strength = check_password_strength(
                password, user_inputs=[username, email.split("@")[0]]
            )

            if not strength.meets_requirements:
                print("  ❌ Password is too weak:")
                for feedback in strength.feedback:
                    print(f"     • {feedback}")
                continue

            # Confirm
            confirm = getpass.getpass("Confirm password: ")
            if password != confirm:
                print("  ❌ Passwords do not match")
                continue

            print(f"  ✅ Password strength: {strength.strength.name}")
            break

    # Create the account
    print()
    print("Creating super admin account...")

    try:
        hasher = PasswordHasher()
        password_hash = hasher.hash(password)

        with get_db_session() as db:
            user = User(
                username=username,
                email=email,
                password_hash=password_hash,
                role="super_admin",
                is_active=True,
                is_verified=True,
                email_verified=True,
            )

            db.add(user)
            db.commit()
            db.refresh(user)

            print()
            print("=" * 60)
            print("✅ Super admin created successfully!")
            print("=" * 60)
            print()
            print(f"   Username: {username}")
            print(f"   Email:    {email}")
            print("   Role:     super_admin")
            print(f"   User ID:  {user.id}")
            print()
            print("You can now log in to the application with these credentials.")
            print()

    except Exception as e:
        print(f"❌ Error creating super admin: {e}")
        raise


def main():
    """Main entry point."""
    try:
        create_super_admin()
    except KeyboardInterrupt:
        print("\n\nAborted by user.")
        sys.exit(1)
    except Exception as e:
        print(f"\n❌ Fatal error: {e}")
        sys.exit(1)


if __name__ == "__main__":
    main()
