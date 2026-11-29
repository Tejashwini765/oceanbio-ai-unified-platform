"""Taxonomy reference database model for local biodiversity taxon verification.

Stores authoritative WoRMS taxonomy reference records: AphiaID and scientificName.
Used for:
- Exact taxonomic matching via AphiaID.
- Name-based matching and search via scientificName.
"""

from datetime import datetime, timezone
from typing import Dict, Any
from sqlalchemy import Column, Integer, String, DateTime

from app.db.base import Base


class TaxonomyReference(Base):
    """Authoritative local taxonomy reference record."""

    __tablename__ = "taxonomy_references"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)
    aphia_id = Column(Integer, nullable=False, index=True)
    scientific_name = Column(String(255), nullable=False, unique=True, index=True)
    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Standardized internal property aliases matching requirement: AphiaID and ScientificName
    @property
    def AphiaID(self) -> int:
        """Standardized AphiaID property."""
        return self.aphia_id

    @AphiaID.setter
    def AphiaID(self, value: int) -> None:
        self.aphia_id = int(value)

    @property
    def ScientificName(self) -> str:
        """Standardized ScientificName property."""
        return self.scientific_name

    @ScientificName.setter
    def ScientificName(self, value: str) -> None:
        self.scientific_name = value.strip() if isinstance(value, str) else str(value)

    def to_dict(self) -> Dict[str, Any]:
        """Serializes record to standardized dictionary format."""
        return {
            "id": self.id,
            "AphiaID": self.aphia_id,
            "ScientificName": self.scientific_name,
            "created_at": self.created_at.isoformat() if self.created_at else None,
        }
