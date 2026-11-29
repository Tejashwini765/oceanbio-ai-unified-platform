"""Dataset provenance model representing uploaded oceanographic and biodiversity data files."""

from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey
from sqlalchemy.orm import relationship

from app.db.base import Base


class Dataset(Base):
    """Represents the provenance and metadata of an ingested dataset."""

    __tablename__ = "datasets"

    id = Column(Integer, primary_key=True, index=True)
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    dataset_name = Column(String(255), nullable=False, index=True)
    source = Column(String(255), nullable=True)
    data_type = Column(String(64), nullable=True)  # 'oceanographic', 'fisheries', 'molecular'
    file_name = Column(String(255), nullable=True)
    file_type = Column(String(32), nullable=True)  # 'csv', 'xlsx', 'xls', 'txt'
    row_count = Column(Integer, default=0, nullable=False)
    column_count = Column(Integer, default=0, nullable=False)
    uploaded_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    processing_status = Column(String(50), default="uploaded", nullable=False)

    # Relationships to specific observation tables
    user = relationship("User", foreign_keys=[user_id])
    ocean_observations = relationship(
        "OceanObservation",
        back_populates="dataset",
        cascade="all, delete-orphan",
    )
    biodiversity_observations = relationship(
        "BiodiversityObservation",
        back_populates="dataset",
        cascade="all, delete-orphan",
    )


# Backward-compatible alias for previous prototype references
DatasetUpload = Dataset
