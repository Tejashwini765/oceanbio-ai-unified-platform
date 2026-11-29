"""Pydantic schemas for taxonomy records and future entity resolution."""

from typing import Optional, Dict, Any, List
from pydantic import BaseModel, Field


class TaxonomyVerificationRequest(BaseModel):
    """Request payload to verify a scientific or vernacular species name against WoRMS."""
    scientific_name: str = Field(..., description="Species query name to verify")


class TaxonomyVerificationResponse(BaseModel):
    """Validated WoRMS taxonomy output schema."""
    aphia_id: Optional[int] = None
    scientific_name: str
    valid_name: Optional[str] = None
    rank: Optional[str] = None
    status: Optional[str] = None
    verified: bool = False
    details: Optional[Dict[str, Any]] = None


class EntityResolutionRequest(BaseModel):
    """Schema for initiating cross-source entity resolution."""
    dataset_id: int
    target_column: str


class EntityResolutionResponse(BaseModel):
    """Schema for entity resolution output."""
    total_records: int
    resolved_count: int
    unresolved_count: int
    average_confidence: float


class MarineEntityItem(BaseModel):
    """Canonical marine entity summary."""
    id: int
    entity_id: int
    canonical_name: str
    entity_type: str
    taxon_id: Optional[str] = None
    source_name: Optional[str] = None
    created_at: Optional[Any] = None
    updated_at: Optional[Any] = None

    class Config:
        from_attributes = True


class MarineEntityListResponse(BaseModel):
    """Paginated collection of canonical marine entities."""
    items: List[MarineEntityItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class MarineEntityDetailResponse(BaseModel):
    """Detailed canonical marine entity with observation references."""
    id: int
    entity_id: int
    canonical_name: str
    entity_type: str
    taxon_id: Optional[str] = None
    source_name: Optional[str] = None
    created_at: Optional[Any] = None
    updated_at: Optional[Any] = None
    linked_observations_count: int = 0
    observations: Optional[Dict[str, Any]] = None

    class Config:
        from_attributes = True

