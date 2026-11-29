"""Pydantic schemas for unified marine database search."""

from typing import Optional, List, Any
from pydantic import BaseModel, Field


class SearchResultItem(BaseModel):
    """Unified search result item across canonical marine entities and observations."""
    entity_id: Optional[int] = None
    canonical_name: str
    taxon_id: Optional[str] = None
    entity_type: str = "species"
    source_name: Optional[str] = None
    species_name: Optional[str] = None
    locality: Optional[str] = None
    station_id: Optional[str] = None
    record_id: Optional[str] = None
    sequence_link: Optional[str] = None

    class Config:
        from_attributes = True


class SearchResponse(BaseModel):
    """Structured response container for unified database search."""
    query: str
    total: int
    page: int
    page_size: int
    total_pages: int
    results: List[SearchResultItem]
