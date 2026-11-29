"""Oceanographic observation model.

Stores physical and biogeochemical marine parameters (temperatures, depth profiles,
salinity, nutrients, dissolved oxygen).

Important:
This table does NOT contain a longitude column because the primary oceanographic dataset
does not record longitude. Do NOT invent longitude.
Preserves negative scientific sensor readings (e.g., sub-zero temperatures, nitrate sensor offsets).
"""

from sqlalchemy import Column, Integer, String, Float, ForeignKey
from sqlalchemy.orm import relationship

from app.db.base import Base


class OceanObservation(Base):
    """Represents a single physical or chemical oceanographic measurement."""

    __tablename__ = "ocean_observations"

    id = Column(Integer, primary_key=True, index=True)
    dataset_id = Column(
        Integer,
        ForeignKey("datasets.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    station_id = Column(String(128), nullable=True, index=True)
    event_date = Column(String(64), nullable=True)
    quarter = Column(Integer, nullable=True)
    latitude = Column(Float, nullable=True)
    longitude = Column(Float, nullable=True)
    depth_m = Column(Float, nullable=True)
    marine_zone = Column(String(128), nullable=True)
    temperature_c = Column(Float, nullable=True)
    phosphate_um = Column(Float, nullable=True)
    silicate_um = Column(Float, nullable=True)
    nitrite_um = Column(Float, nullable=True)
    nitrate_um = Column(Float, nullable=True)
    salinity = Column(Float, nullable=True)
    oxygen_ml_l = Column(Float, nullable=True)

    # Relationship back to dataset
    dataset = relationship("Dataset", back_populates="ocean_observations")
