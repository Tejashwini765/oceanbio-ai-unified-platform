"""Services package for dataset ingestion, schema standardization, and pipeline execution."""

from .dataset_ingestion import DatasetIngestionService, IngestionResult
from .schema_standardizer import (
    SchemaStandardizer,
    StandardizationResult,
    detect_entity_field,
    EntityDetectionResult,
)
from .processing_pipeline import DataProcessingPipeline, ProcessingResult

__all__ = [
    "DatasetIngestionService",
    "IngestionResult",
    "SchemaStandardizer",
    "StandardizationResult",
    "detect_entity_field",
    "EntityDetectionResult",
    "DataProcessingPipeline",
    "ProcessingResult",
]
