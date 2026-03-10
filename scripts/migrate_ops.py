"""
AI Operations Database Migration Script

Creates all tables required for the AI Operations & Learning system:
- Operation incidents tracking
- Performance metrics
- Code issues
- Feature recommendations
- Model optimizations
- AI analysis reports
- Recommendation impact tracking
- Analysis tasks
"""

import sys
from pathlib import Path

# Add project root to path
project_root = Path(__file__).parent.parent
sys.path.insert(0, str(project_root))

import logging

from sqlalchemy import inspect

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)


def migrate_ops_tables():
    """Create AI Operations tables."""
    from src.database.connection import Base, engine

    logger.info("Creating AI Operations tables...")

    # Create tables
    Base.metadata.create_all(bind=engine)

    # List tables
    inspector = inspect(engine)
    tables = inspector.get_table_names()

    ops_tables = [
        "operation_incidents",
        "performance_metrics",
        "code_issues",
        "feature_recommendations",
        "model_optimizations",
        "ai_analysis_reports",
        "recommendation_impacts",
        "analysis_tasks",
    ]

    created = [t for t in ops_tables if t in tables]
    logger.info(f"AI Operations tables ready: {created}")

    return len(created)


if __name__ == "__main__":
    migrate_ops_tables()
    logger.info("✅ AI Operations migration complete!")
