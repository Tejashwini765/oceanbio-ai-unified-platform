"""SQLAlchemy PostgreSQL database session management."""

from typing import Generator
from sqlalchemy import create_engine
from sqlalchemy.orm import sessionmaker, Session

from app.core.config import settings
from app.core.logging import setup_logger

logger = setup_logger(__name__)

def _create_engine():
    url = settings.DATABASE_URL
    if url.startswith("sqlite"):
        return create_engine(url, connect_args={"check_same_thread": False})
    return create_engine(
        url,
        pool_pre_ping=True,
        pool_size=10,
        max_overflow=20,
    )

engine = _create_engine()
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


def create_tables(target_engine=None):
    """Convenience wrapper for table creation."""
    from app.database import create_tables as _create_tables
    return _create_tables(target_engine)


def drop_tables(target_engine=None):
    """Convenience wrapper for table deletion."""
    from app.database import drop_tables as _drop_tables
    return _drop_tables(target_engine)
