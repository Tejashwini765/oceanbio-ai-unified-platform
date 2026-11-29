"""Biodiversity and fisheries observation model.

Stores biological occurrence and specimen records (e.g., NBFGR, eDNA, commercial catches).
Includes Darwin Core geospatial and taxonomic fields.
"""

from sqlalchemy import Column, Integer, String, Float, Text, ForeignKey
from sqlalchemy.orm import relationship

from app.db.base import Base


class BiodiversityObservation(Base):
    """Represents a biological specimen observation, catch report, or molecular occurrence."""

    __tablename__ = "biodiversity_observations"

    id = Column(Integer, primary_key=True, index=True)
    dataset_id = Column(
        Integer,
        ForeignKey("datasets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    # Nullable foreign key: record may be unresolved before entity resolution pipeline runs
    entity_id = Column(
        Integer,
        ForeignKey("marine_entities.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    record_id = Column(String(128), nullable=True, index=True)
    owner_institution_code = Column(String(128), nullable=True)
    basis_of_record = Column(String(128), nullable=True)
    occurrence_id = Column(String(255), nullable=True)
    recorded_by = Column(String(255), nullable=True)
    occurrence_status = Column(String(64), nullable=True)
    sequence_link = Column(String(255), nullable=True)
    project_title = Column(Text, nullable=True)
    project_id = Column(String(128), nullable=True)
    field_number = Column(String(128), nullable=True)
    event_date = Column(String(64), nullable=True)
    locality = Column(Text, nullable=True)
    verbatim_locality = Column(Text, nullable=True)
    min_depth_m = Column(Float, nullable=True)
    max_depth_m = Column(Float, nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    coordinate_uncertainty_m = Column(Float, nullable=True)
    footprint_wkt = Column(Text, nullable=True)
    identified_by = Column(String(255), nullable=True)
    taxon_id = Column(String(255), nullable=True, index=True)
    species_name = Column(String(255), nullable=True, index=True)

    # Relationships
    dataset = relationship("Dataset", back_populates="biodiversity_observations")
    entity = relationship("MarineEntity", back_populates="biodiversity_observations")
