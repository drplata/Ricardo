"""
Database Setup Script

Initializes the database with all required tables including:
- User authentication tables
- Portfolio tables
- Investment strategy tables
"""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import logging

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def setup_database():
    """Create all database tables."""
    # Import Base and all models to register them
    # Import all model modules to ensure they're registered with Base
    from src.database.connection import Base, engine

    logger.info("Creating database tables...")

    # Create all tables
    Base.metadata.create_all(bind=engine)

    logger.info("Database tables created successfully!")

    # List created tables
    from sqlalchemy import inspect

    inspector = inspect(engine)
    tables = inspector.get_table_names()
    logger.info(f"Tables in database: {tables}")

    return engine


def seed_initial_data():
    """Seed initial data if needed."""
    from src.database.connection import get_db_session
    from src.database.strategy_models import InvestmentStrategy

    with get_db_session() as db:
        # Check if strategies exist
        strategy_count = db.query(InvestmentStrategy).count()
        if strategy_count == 0:
            logger.info("No strategies found. Run 'python scripts/seed_strategies.py' to populate.")
        else:
            logger.info(f"Found {strategy_count} strategies in database.")


# Main execution
if __name__ == "__main__":
    print("🚀 Setting up database...")
    engine = setup_database()
    seed_initial_data()
    print("✅ Database setup complete!")
