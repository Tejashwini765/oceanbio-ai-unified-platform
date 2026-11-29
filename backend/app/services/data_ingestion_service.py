"""End-to-end data ingestion, processing, and database persistence orchestration service.

Executes the unified workflow:
INPUT FILE / DATAFRAME
      ↓
DatasetIngestionService (File loading, structural metadata, baseline cleaning)
      ↓
DatabasePersistenceService (Create Dataset provenance record with status 'PROCESSING')
      ↓
DataProcessingPipeline (Schema standardization, entity detection, Sentence-BERT resolution)
      ↓
DatabasePersistenceService (Persist observations in batches, MarineEntity reuse, AI match evidence, entity linking)
      ↓
PostgreSQL / SQLite Database (Commit transaction, update status 'COMPLETED')

Transaction Safety:
If any failure occurs during ingestion, AI resolution, or batch insertion,
the database transaction is immediately rolled back to prevent orphan records.
"""

from typing import Dict, List, Optional, Union, Any, Tuple
from pathlib import Path
import io
import pandas as pd
from sqlalchemy.orm import Session

from app.core.logging import setup_logger
from app.models.dataset import Dataset
from app.services.dataset_ingestion import DatasetIngestionService, IngestionResult
from app.services.processing_pipeline import DataProcessingPipeline, ProcessingResult
from app.services.database_persistence import DatabasePersistenceService

logger = setup_logger(__name__)


class DataIngestionService:
    """Orchestrates end-to-end dataset loading, AI processing, and transactional persistence."""

    def __init__(
        self,
        ingestion_service: Optional[DatasetIngestionService] = None,
        processing_pipeline: Optional[DataProcessingPipeline] = None,
        persistence_service: Optional[DatabasePersistenceService] = None,
    ) -> None:
        """Initializes orchestrator with required subservices.

        Args:
            ingestion_service: Service for file loading and metadata inspection.
            processing_pipeline: Pipeline for schema standardization and entity resolution.
            persistence_service: Service for database batch insertions and entity linking.
        """
        self.ingestion_service = ingestion_service or DatasetIngestionService()
        self.processing_pipeline = processing_pipeline or DataProcessingPipeline()
        self.persistence_service = persistence_service or DatabasePersistenceService()

    def process_and_persist(
        self,
        session: Session,
        file_input: Union[str, Path, Any, io.BytesIO, pd.DataFrame],
        filename: Optional[str] = None,
        dataset_name: Optional[str] = None,
        source: Optional[str] = None,
        data_type: Optional[str] = None,
        user_id: Optional[int] = None,
        commit: bool = True,
    ) -> Tuple[Dataset, ProcessingResult, Dict[str, Any]]:
        """Processes an input dataset and transactionally persists all data to the database.

        Args:
            session: Active SQLAlchemy session.
            file_input: File path, binary stream, or pandas DataFrame.
            filename: Optional explicit file name.
            dataset_name: Optional human-readable dataset title.
            source: Source institution or survey provider.
            data_type: Optional dataset type override ('oceanographic', 'biodiversity').
            user_id: Optional owner user ID.
            commit: Whether to commit the transaction upon completion (default: True).

        Returns:
            Tuple[Dataset, ProcessingResult, Dict[str, Any]]:
                - Persistent Dataset record
                - ProcessingResult container
                - Persistence summary counts

        Raises:
            Exception: Re-raises after rolling back transaction on any failure.
        """
        try:
            # 1. Ingest dataset and extract baseline metadata
            ingestion_res = self.ingestion_service.ingest(file_input, filename=filename)
            actual_filename = ingestion_res.filename

            # 2. Create Dataset record in database with status 'PROCESSING'
            dataset = self.persistence_service.create_dataset_record(
                session=session,
                metadata=ingestion_res.to_metadata_dict(),
                dataset_name=dataset_name or actual_filename,
                source=source,
                data_type=data_type,
                processing_status="PROCESSING",
                user_id=user_id,
            )

            # 3. Execute AI Data Processing Pipeline (Schema standardization + unique entity resolution)
            processing_result = self.processing_pipeline.process(
                file_input=ingestion_res.df,
                filename=actual_filename,
            )

            # 4. Transactionally persist observations, entities, and AI evidence
            persistence_summary = self.persistence_service.persist_processing_result(
                session=session,
                dataset=dataset,
                result=processing_result,
                source_name=source or dataset.dataset_name,
            )

            if commit:
                session.commit()
                logger.info(
                    "Successfully committed Dataset ID=%d ('%s') with all observations and evidence.",
                    dataset.id,
                    dataset.dataset_name,
                )

            return dataset, processing_result, persistence_summary

        except Exception as err:
            logger.error("Dataset processing/persistence encountered error: %s. Rolling back transaction.", err)
            session.rollback()
            raise
