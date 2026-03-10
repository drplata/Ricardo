#!/usr/bin/env python3
"""
Create a read-only PostgreSQL user for auditing.

Usage:
  READONLY_DB_USER=robo_readonly \
  READONLY_DB_PASSWORD='<your-secure-password-here>' \
  python scripts/create_readonly_db_user.py
"""

import os
import re
import sys

from sqlalchemy import text

# Add project root to path
sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from src.database.connection import get_db_session


def _get_required_env(name: str) -> str:
    value = os.environ.get(name)
    if not value:
        raise SystemExit(f"{name} is required")
    return value


def _validate_identifier(value: str, name: str) -> str:
    """Validate and return a safe SQL identifier (letters, digits, underscore only)."""
    if not re.match(r"^[a-zA-Z_][a-zA-Z0-9_]*$", value):
        raise SystemExit(f"{name} must be a valid identifier (letters, numbers, underscore)")
    return value


def _quote_ident(identifier: str) -> str:
    """Quote a SQL identifier safely (double-quote escaping)."""
    # identifier is already validated by _validate_identifier, but belt-and-suspenders
    return '"' + identifier.replace('"', '""') + '"'


def main() -> None:
    readonly_user = _validate_identifier(
        os.environ.get("READONLY_DB_USER", "robo_readonly"), "READONLY_DB_USER"
    )
    readonly_password = _get_required_env("READONLY_DB_PASSWORD")
    quoted_user = _quote_ident(readonly_user)

    with get_db_session() as db:
        if db.bind.dialect.name != "postgresql":
            raise SystemExit("Readonly user creation is supported only for PostgreSQL.")

        # Check if role already exists (parameterised query — no interpolation)
        result = db.execute(
            text("SELECT 1 FROM pg_roles WHERE rolname = :username"), {"username": readonly_user}
        )
        if not result.fetchone():
            # CREATE ROLE — identifier is quoted, password is a separate ALTER
            db.execute(text(f"CREATE ROLE {quoted_user} LOGIN"))

        # Set password via ALTER ROLE with bind-parameter
        # (ALTER ROLE ... PASSWORD works with a literal, so we use format())
        db.execute(
            text(f"ALTER ROLE {quoted_user} PASSWORD :password"), {"password": readonly_password}
        )

        # Grant minimal readonly permissions (all identifiers are quoted)
        db.execute(text(f"GRANT CONNECT ON DATABASE current_database() TO {quoted_user}"))
        db.execute(text(f"GRANT USAGE ON SCHEMA public TO {quoted_user}"))
        db.execute(text(f"GRANT SELECT ON ALL TABLES IN SCHEMA public TO {quoted_user}"))
        db.execute(
            text(
                f"ALTER DEFAULT PRIVILEGES IN SCHEMA public GRANT SELECT ON TABLES TO {quoted_user}"
            )
        )

        db.commit()
        print("✅ Read-only DB user ready")
        print(f"   User: {readonly_user}")


if __name__ == "__main__":
    main()
