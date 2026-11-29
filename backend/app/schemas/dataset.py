"""Pydantic schemas for dataset upload, inspection, and metadata."""

from typing import List, Dict, Any, Optional
from pydantic import BaseModel, Field


class DatasetColumnInfo(BaseModel):
    """Metadata describing a single attribute column."""
    name: str
    dtype: Optional[str] = None


class DatasetInfoResponse(BaseModel):
    """Schema returned after dataset ingestion.

    Contains foundational metadata without applying lossy alterations or mock AI predictions.
    """
    filename: str = Field(..., description="Original name of the uploaded file")
    num_rows: int = Field(..., description="Total row count")
    num_cols: int = Field(..., description="Total column count")
    column_names: List[str] = Field(..., description="List of detected column headers")
    preview_rows: List[Dict[str, Any]] = Field(
        ..., description="First 5 rows serialized as a list of key-value dictionaries"
    )
    file_size_bytes: int = Field(..., description="Size of uploaded file in bytes")


class DatasetSummary(BaseModel):
    """Overview schema for stored datasets."""
    id: int
    filename: str
    num_rows: int
    num_cols: int
    status: str

    class Config:
        from_attributes = True


class DatasetUploadResponse(BaseModel):
    """Structured response schema returned after dataset upload, processing, and persistence."""
    id: int = Field(..., description="Unique persistent ID of the dataset")
    dataset_id: Optional[int] = Field(None, description="Unique persistent ID of the dataset")
    dataset_name: Optional[str] = Field("Uploaded Dataset", description="Dataset name or title")
    filename: Optional[str] = Field(None, description="Original filename")
    original_filename: Optional[str] = Field(None, description="Original filename")
    file_type: Optional[str] = Field(None, description="Detected file extension or format")
    row_count: Optional[int] = Field(None, description="Total number of rows processed")
    column_count: Optional[int] = Field(None, description="Total number of columns processed")
    processing_status: Optional[str] = Field("COMPLETED", description="Processing status (e.g. COMPLETED, FAILED)")
    summary: Optional[Dict[str, Any]] = Field(default_factory=dict, description="Persistence summary counts")

    class Config:
        from_attributes = True


class DatasetItem(BaseModel):
    """Metadata item in dataset listings."""
    id: int
    dataset_id: int
    dataset_name: str
    source: Optional[str] = None
    data_type: Optional[str] = None
    file_name: Optional[str] = None
    file_type: Optional[str] = None
    row_count: int
    column_count: int
    processing_status: str
    uploaded_at: Optional[Any] = None
    user_id: Optional[int] = None

    class Config:
        from_attributes = True


class DatasetListResponse(BaseModel):
    """Paginated collection of datasets."""
    items: List[DatasetItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class DatasetDetailResponse(BaseModel):
    """Comprehensive dataset details with observation and resolution metrics."""
    id: int
    dataset_id: int
    dataset_name: str
    source: Optional[str] = None
    data_type: Optional[str] = None
    file_name: Optional[str] = None
    file_type: Optional[str] = None
    row_count: int
    column_count: int
    processing_status: str
    uploaded_at: Optional[Any] = None
    user_id: Optional[int] = None
    oceanographic_observation_count: int = 0
    biodiversity_observation_count: int = 0
    linked_entity_count: int = 0
    unresolved_observation_count: int = 0

    class Config:
        from_attributes = True


class OceanObservationItem(BaseModel):
    """Standardized oceanographic measurement item."""
    id: int
    dataset_id: int
    station_id: Optional[str] = None
    event_date: Optional[str] = None
    quarter: Optional[int] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    depth_m: Optional[float] = None
    marine_zone: Optional[str] = None
    temperature_c: Optional[float] = None
    phosphate_um: Optional[float] = None
    silicate_um: Optional[float] = None
    nitrite_um: Optional[float] = None
    nitrate_um: Optional[float] = None
    salinity: Optional[float] = None
    oxygen_ml_l: Optional[float] = None

    class Config:
        from_attributes = True


class BiodiversityObservationItem(BaseModel):
    """Standardized biological specimen occurrence item."""
    id: int
    dataset_id: int
    entity_id: Optional[int] = None
    canonical_name: Optional[str] = None
    record_id: Optional[str] = None
    owner_institution_code: Optional[str] = None
    basis_of_record: Optional[str] = None
    occurrence_id: Optional[str] = None
    recorded_by: Optional[str] = None
    occurrence_status: Optional[str] = None
    sequence_link: Optional[str] = None
    project_title: Optional[str] = None
    project_id: Optional[str] = None
    field_number: Optional[str] = None
    event_date: Optional[str] = None
    locality: Optional[str] = None
    verbatim_locality: Optional[str] = None
    min_depth_m: Optional[float] = None
    max_depth_m: Optional[float] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    coordinate_uncertainty_m: Optional[float] = None
    footprint_wkt: Optional[str] = None
    identified_by: Optional[str] = None
    taxon_id: Optional[str] = None
    species_name: Optional[str] = None

    class Config:
        from_attributes = True


class DatasetObservationsResponse(BaseModel):
    """Paginated collection of processed dataset observations."""
    dataset_id: int
    observation_type: str
    total: int
    page: int
    page_size: int
    total_pages: int
    items: List[Dict[str, Any]]


