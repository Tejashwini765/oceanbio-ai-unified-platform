"""Safe database schema migrations for OceanBio Phase 2.

Ensures that new columns and tables required for Human-in-the-Loop Taxonomic Verification
are added non-destructively without altering, resetting, or deleting existing data.
"""

from sqlalchemy import inspect, text
from sqlalchemy.engine import Engine
from app.core.logging import setup_logger

logger = setup_logger(__name__)


def run_phase2_migrations(engine: Engine) -> None:
    """Safely applies non-destructive schema migrations for Phase 2.

    Adds:
    - verification_history table (handled via Base.metadata.create_all)
    - researcher_decision, verified_by_user_id, verified_at, researcher_notes columns
      to entity_matches table if they do not already exist.
    """
    logger.info("Checking and applying Phase 2 schema migrations...")
    inspector = inspect(engine)

    # 1. Ensure verification_history exists (via create_all)
    from app.db.base import Base
    import app.models  # noqa: F401
    Base.metadata.create_all(bind=engine)

    # 2. Check and add columns to entity_matches
    if "entity_matches" in inspector.get_table_names():
        existing_cols = {col["name"] for col in inspector.get_columns("entity_matches")}

        new_columns = [
            ("researcher_decision", "VARCHAR(64)"),
            ("verified_by_user_id", "INTEGER REFERENCES users(id) ON DELETE SET NULL"),
            ("verified_at", "DATETIME"),
            ("researcher_notes", "TEXT"),
            ("dataset_id", "INTEGER REFERENCES datasets(id) ON DELETE CASCADE"),
            ("user_id", "INTEGER REFERENCES users(id) ON DELETE CASCADE"),
        ]

        with engine.begin() as conn:
            for col_name, col_type in new_columns:
                if col_name not in existing_cols:
                    logger.info("Adding column '%s' (%s) to entity_matches...", col_name, col_type)
                    conn.execute(text(f"ALTER TABLE entity_matches ADD COLUMN {col_name} {col_type}"))
                else:
                    logger.debug("Column '%s' already exists in entity_matches.", col_name)

    # 3. Check and add longitude to ocean_observations
    if "ocean_observations" in inspector.get_table_names():
        existing_cols = {col["name"] for col in inspector.get_columns("ocean_observations")}
        if "longitude" not in existing_cols:
            logger.info("Adding column 'longitude' to ocean_observations...")
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE ocean_observations ADD COLUMN longitude FLOAT"))

    # 4. Check and add user_id to datasets
    if "datasets" in inspector.get_table_names():
        existing_cols = {col["name"] for col in inspector.get_columns("datasets")}
        if "user_id" not in existing_cols:
            logger.info("Adding column 'user_id' to datasets...")
            with engine.begin() as conn:
                conn.execute(text("ALTER TABLE datasets ADD COLUMN user_id INTEGER REFERENCES users(id) ON DELETE SET NULL"))

    logger.info("Phase 2 schema migrations completed safely.")

