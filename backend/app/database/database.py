"""Database engine, session management, and table initialization.

Configures connection to PostgreSQL using the DATABASE_URL environment setting.
Provides declarative Base and helper functions to initialize tables without requiring
Alembic migrations at this stage.
"""

from typing import Generator, Optional
from sqlalchemy import create_engine
from sqlalchemy.engine import Engine
from sqlalchemy.orm import sessionmaker, Session

from app.core.config import settings
from app.core.logging import setup_logger
from app.db.base import Base

logger = setup_logger(__name__)


def get_engine(db_url: Optional[str] = None) -> Engine:
    """Creates a SQLAlchemy engine.

    Args:
        db_url: Database connection URI. Defaults to settings.DATABASE_URL.

    Returns:
        Engine: Configured SQLAlchemy engine.
    """
    url = db_url or settings.DATABASE_URL
    if url.startswith("sqlite"):
        # SQLite parameters for test compatibility
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
    )


# Default PostgreSQL engine and session factory
engine = get_engine()
SessionLocal = sessionmaker(autocommit=False, autoflush=False, bind=engine)


def get_db() -> Generator[Session, None, None]:
    """FastAPI dependency yielding a transactional database session.

    Yields:
        Session: Active SQLAlchemy database session.
    """
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


def create_tables(target_engine: Optional[Engine] = None) -> None:
    """Initializes all database tables registered on Base.metadata and applies safe migrations.

    Args:
        target_engine: Optional engine to use (defaults to global engine).
    """
    # Import all models to ensure they are registered on Base.metadata
    import app.models  # noqa: F401
    from app.database.migrations import run_phase2_migrations

    eng = target_engine or engine
    logger.info("Creating database tables on engine: %s", eng.url)
    Base.metadata.create_all(bind=eng)
    run_phase2_migrations(eng)
    logger.info("Database tables and safe migrations applied successfully.")


def drop_tables(target_engine: Optional[Engine] = None) -> None:
    """Drops all database tables registered on Base.metadata.

    Args:
        target_engine: Optional engine to use (defaults to global engine).
    """
    eng = target_engine or engine
    logger.warning("Dropping database tables on engine: %s", eng.url)
    Base.metadata.drop_all(bind=eng)
