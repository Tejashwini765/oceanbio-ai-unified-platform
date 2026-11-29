"""User database model for authentication, access control, and researcher provenance."""

from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Boolean, DateTime

from app.db.base import Base


class User(Base):
    """Represents an authenticated platform user (researcher or administrator)."""

    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    email = Column(String(255), unique=True, index=True, nullable=False)
    hashed_password = Column(String(255), nullable=False)
    full_name = Column(String(255), nullable=True)
    role = Column(String(64), default="researcher", nullable=False)  # 'admin', 'researcher', 'scientist'
    institution = Column(String(255), nullable=True)
    is_active = Column(Boolean, default=True, nullable=False)
    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    last_login_at = Column(DateTime, nullable=True)
