"""Marine biological entity model.

Represents a canonical, disambiguated biological entity (such as a validated marine species)
resolved from vernacular names, synonymies, or raw observation records.
"""

from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, DateTime
from sqlalchemy.orm import relationship

from app.db.base import Base


class MarineEntity(Base):
    """Represents a canonical real-world biological entity."""

    __tablename__ = "marine_entities"

    id = Column(Integer, primary_key=True, index=True)
    canonical_name = Column(String(255), nullable=False, index=True)
    entity_type = Column(String(64), default="species", nullable=False)
    taxon_id = Column(String(255), nullable=True, index=True)
    source_name = Column(String(255), nullable=True)
    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )
    updated_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relationships
    biodiversity_observations = relationship(
        "BiodiversityObservation",
        back_populates="entity",
    )
    matches_as_entity_1 = relationship(
        "EntityMatch",
        foreign_keys="[EntityMatch.entity_1_id]",
        back_populates="entity_1",
    )
    matches_as_entity_2 = relationship(
        "EntityMatch",
        foreign_keys="[EntityMatch.entity_2_id]",
        back_populates="entity_2",
    )


# Backward-compatible alias for previous prototype references
BiologicalEntity = MarineEntity
