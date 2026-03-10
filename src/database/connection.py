"""
Database Connection Module

Provides SQLAlchemy engine, session management, and base model class.
"""

import logging
import os
from collections.abc import Generator
from contextlib import contextmanager
from pathlib import Path

# Load .env file before reading environment variables
from dotenv import load_dotenv
from sqlalchemy import JSON, create_engine, event
from sqlalchemy.orm import Session, declarative_base, sessionmaker
from sqlalchemy.pool import StaticPool

# Portable JSONB: uses JSONB on PostgreSQL (GIN-indexable, binary storage),
# falls back to generic JSON on SQLite / other dialects for test compatibility.
try:
    from sqlalchemy.dialects.postgresql import JSONB as _PG_JSONB  # noqa: N811

    # Create a type that renders as JSONB on pg, JSON elsewhere
    JSONB = JSON().with_variant(_PG_JSONB(), "postgresql")
except ImportError:  # pragma: no cover
    JSONB = JSON()

_current_file = Path(__file__).resolve()
_project_root = _current_file.parent.parent.parent  # src/database/connection.py -> project root
_env_file = _project_root / ".env"
if _env_file.exists():
    load_dotenv(_env_file, override=True)

logger = logging.getLogger(__name__)

# Base class for all models
Base = declarative_base()

# Get database URL from environment or use default SQLite
DATABASE_URL = os.environ.get("DATABASE_URL", "sqlite:///./robo_advisor.db")

# Production database settings (for PostgreSQL)
# PERF-009: Raised defaults from 5/10 → 10/20 for production workload
DB_POOL_SIZE = int(os.environ.get("DB_POOL_SIZE", "10"))
DB_MAX_OVERFLOW = int(os.environ.get("DB_MAX_OVERFLOW", "20"))
DB_POOL_TIMEOUT = int(os.environ.get("DB_POOL_TIMEOUT", "30"))
DB_POOL_RECYCLE = int(os.environ.get("DB_POOL_RECYCLE", "1800"))  # 30 minutes
DB_ECHO = os.environ.get("DB_ECHO", "false").lower() == "true"

# Validate pool configuration — clamp to safe defaults rather than crashing on startup
if DB_POOL_SIZE < 1:
    logger.warning("DB_POOL_SIZE=%d is invalid, clamping to 1", DB_POOL_SIZE)
    DB_POOL_SIZE = 1
if DB_MAX_OVERFLOW < 0:
    logger.warning("DB_MAX_OVERFLOW=%d is invalid, clamping to 0", DB_MAX_OVERFLOW)
    DB_MAX_OVERFLOW = 0
if DB_POOL_TIMEOUT < 1:
    logger.warning("DB_POOL_TIMEOUT=%d is invalid, clamping to 1", DB_POOL_TIMEOUT)
    DB_POOL_TIMEOUT = 1
if DB_POOL_RECYCLE < 60:
    logger.warning("DB_POOL_RECYCLE=%d is invalid, clamping to 60", DB_POOL_RECYCLE)
    DB_POOL_RECYCLE = 60


def create_database_engine(url: str):
    """
    Create SQLAlchemy engine with appropriate settings for the database type.

    Args:
        url: Database connection URL

    Returns:
        SQLAlchemy Engine instance
    """
    if url.startswith("sqlite"):
        # SQLite-specific settings (development)
        _engine = create_engine(
            url, connect_args={"check_same_thread": False}, poolclass=StaticPool, echo=DB_ECHO
        )

        # Enable foreign keys for SQLite
        @event.listens_for(_engine, "connect")
        def set_sqlite_pragma(dbapi_connection, connection_record):
            cursor = dbapi_connection.cursor()
            cursor.execute("PRAGMA foreign_keys=ON")
            cursor.close()

        return _engine

    elif url.startswith("postgresql"):
        # PostgreSQL settings (production)
        _engine = create_engine(
            url,
            pool_pre_ping=True,  # Verify connections are alive
            pool_size=DB_POOL_SIZE,
            max_overflow=DB_MAX_OVERFLOW,
            pool_timeout=DB_POOL_TIMEOUT,
            pool_recycle=DB_POOL_RECYCLE,
            echo=DB_ECHO,
            # PostgreSQL-specific options
            connect_args={
                "options": "-c timezone=utc",  # Force UTC timezone
                "application_name": "robo_advisor",
            },
        )

        logger.info(f"PostgreSQL engine created with pool_size={DB_POOL_SIZE}")
        return _engine

    else:
        # Generic settings for other databases
        _engine = create_engine(
            url,
            pool_pre_ping=True,
            pool_size=DB_POOL_SIZE,
            max_overflow=DB_MAX_OVERFLOW,
            echo=DB_ECHO,
        )
        return _engine


# Create the engine
engine = create_database_engine(DATABASE_URL)

# Create sessionmaker
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_session() -> Generator[Session]:
    """
    Create a new database session.

    Yields:
        SQLAlchemy Session object

    Usage:
        for session in get_session():
            # Use session
            pass
    """
    session = SessionLocal()
    try:
        yield session
    finally:
        session.close()


@contextmanager
def get_db_session() -> Generator[Session]:
    """
    Context manager for database sessions.

    Usage:
        with get_db_session() as session:
            # Use session
            pass
    """
    session = SessionLocal()
    try:
        yield session
        session.commit()
    except Exception as e:
        session.rollback()
        logger.error(f"Database error: {e}")
        raise
    finally:
        session.close()


def init_db():
    """
    Initialize the database by creating all tables.

    Should be called at application startup.
    """
    try:
        Base.metadata.create_all(bind=engine)
    except Exception as exc:
        # With multiple uvicorn workers, concurrent create_all() calls can race
        # on PostgreSQL enum type creation (e.g. "aiprovider") causing a
        # UniqueViolation on pg_type_typname_nsp_index.  This is harmless — the
        # types/tables already exist from the other worker.
        if "pg_type_typname_nsp_index" in str(exc) or "already exists" in str(exc):
            logger.warning("init_db race condition (harmless): %s", exc)
        else:
            raise
    logger.info("Database tables created successfully")


def drop_db():
    """
    Drop all tables from the database.

    WARNING: This will delete all data!
    """
    Base.metadata.drop_all(bind=engine)
    logger.warning("All database tables dropped")


# Legacy Session for backward compatibility
Session = SessionLocal
