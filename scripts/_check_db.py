"""Quick DB connectivity check."""

import os
import sys

sys.path.insert(0, os.path.join(os.path.dirname(__file__), ".."))

from sqlalchemy import create_engine, text

db_url = os.getenv(
    "DATABASE_URL", "postgresql://roboadvisor:Str4t3gy1nv3st0r2026!@localhost:5432/roboadvisor"
)
try:
    engine = create_engine(db_url, connect_args={"connect_timeout": 5})
    with engine.connect() as conn:
        result = conn.execute(text("SELECT count(*) FROM users"))
        print(f"OK — Users: {result.scalar()}")
        result = conn.execute(text("SELECT version()"))
        print(f"PG: {result.scalar()}")
except Exception as e:
    print(f"FAIL: {e}")
