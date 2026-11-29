"""Dataset management, observation inspection, upload, and export API routes.

Provides endpoints to:
- List all uploaded datasets with pagination (GET /datasets)
- Retrieve detailed metadata and observation/resolution counts (GET /datasets/{id})
- Retrieve processed observations belonging to a dataset (GET /datasets/{id}/observations)
- Upload and ingest CSV/Excel datasets (POST /datasets/upload)
- Export processed standardized dataset as CSV (GET /datasets/{id}/export)
"""

import os
import re
import uuid
from pathlib import Path
from typing import Optional, Union, Any, Dict
from fastapi import APIRouter, UploadFile, File, Form, Query, Depends, HTTPException, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.core.config import settings
from app.core.logging import setup_logger
from app.core.auth import get_current_user
from app.db.session import get_db
from app.models.dataset import Dataset
from app.models.user import User
from app.schemas.dataset import (
    DatasetUploadResponse,
    DatasetListResponse,
    DatasetDetailResponse,
    DatasetObservationsResponse,
)
from app.services.data_ingestion_service import DataIngestionService
from app.services.marine_query_service import MarineQueryService, _total_pages

logger = setup_logger(__name__)

router = APIRouter()

# Supported file extensions for ingestion
SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xls", ".txt"}

# Configurable upload directory hook (used by tests)
UPLOAD_DIR: Optional[str] = None


def get_upload_dir() -> Path:
    """Returns absolute path to a safe directory for saving uploaded files."""
    if UPLOAD_DIR is not None:
        p = Path(UPLOAD_DIR)
        p.mkdir(parents=True, exist_ok=True)
        return p.resolve()

    cwd = Path.cwd()
    candidates = [
        cwd / "data" / "raw",
        cwd.parent / "data" / "raw",
        Path(__file__).resolve().parents[4] / "data" / "raw",
    ]
    for c in candidates:
        if c.parent.exists():
            c.mkdir(parents=True, exist_ok=True)
            return c.resolve()

    fallback = cwd / "uploads"
    fallback.mkdir(parents=True, exist_ok=True)
    return fallback.resolve()


def get_data_ingestion_service() -> DataIngestionService:
    """Dependency provider for DataIngestionService orchestrator."""
    return DataIngestionService()


def get_query_service() -> MarineQueryService:
    """Dependency provider for MarineQueryService."""
    return MarineQueryService()


@router.get(
    "",
    response_model=DatasetListResponse,
    summary="List all uploaded datasets",
    description="Returns a paginated list of all datasets owned by the authenticated user.",
)
async def list_datasets(
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page (max 100)"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    query_service: MarineQueryService = Depends(get_query_service),
) -> DatasetListResponse:
    """Returns paginated collection of datasets owned by current user."""
    items, total = query_service.list_datasets(
        session=db,
        page=page,
        page_size=page_size,
        user_id=current_user.id,
    )
    return DatasetListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=_total_pages(total, page_size),
    )


@router.get(
    "/{dataset_id}",
    response_model=DatasetDetailResponse,
    summary="Get dataset details",
    description="Returns detailed metadata, observation counts, and entity resolution metrics for one dataset.",
)
async def get_dataset(
    dataset_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    query_service: MarineQueryService = Depends(get_query_service),
) -> DatasetDetailResponse:
    """Returns comprehensive metadata for a specific dataset ID owned by current user."""
    detail = query_service.get_dataset_detail(session=db, dataset_id=dataset_id, user_id=current_user.id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dataset with ID {dataset_id} not found.",
        )
    return DatasetDetailResponse(**detail)


@router.get(
    "/{dataset_id}/observations",
    response_model=DatasetObservationsResponse,
    summary="Get processed dataset observations",
    description="Returns paginated observations belonging to a dataset (oceanographic or biodiversity).",
)
async def get_dataset_observations(
    dataset_id: int,
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page (max 100)"),
    observation_type: Optional[str] = Query(None, description="Optional profile override ('oceanographic' or 'biodiversity')"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    query_service: MarineQueryService = Depends(get_query_service),
) -> DatasetObservationsResponse:
    """Returns paginated observation records for a specific dataset ID owned by current user."""
    result = query_service.get_dataset_observations(
        session=db,
        dataset_id=dataset_id,
        page=page,
        page_size=page_size,
        observation_type=observation_type,
        user_id=current_user.id,
    )
    if result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dataset with ID {dataset_id} not found.",
        )

    effective_type, items, total = result
    return DatasetObservationsResponse(
        dataset_id=dataset_id,
        observation_type=effective_type,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=_total_pages(total, page_size),
        items=items,
    )


@router.get(
    "/{dataset_id}/export",
    summary="Export processed dataset records",
    description="Streams processed and standardized dataset observations formatted as CSV.",
)
async def export_dataset(
    dataset_id: int,
    format: str = Query("csv", description="Export format (currently 'csv')"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    query_service: MarineQueryService = Depends(get_query_service),
):
    """Exports processed standardized dataset as a streaming CSV file."""
    if format.lower() != "csv":
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Unsupported export format '{format}'. Only 'csv' is currently supported.",
        )

    export_result = query_service.export_dataset_csv(session=db, dataset_id=dataset_id, user_id=current_user.id)
    if export_result is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dataset with ID {dataset_id} not found.",
        )

    filename, generator = export_result
    return StreamingResponse(
        generator,
        media_type="text/csv",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.post(
    "/upload",
    response_model=DatasetUploadResponse,
    status_code=status.HTTP_200_OK,
    summary="Upload dataset and trigger ingestion pipeline",
    description=(
        "Uploads a CSV or Excel dataset (.csv, .xlsx, .xls), safely persists it to the upload "
        "directory, triggers schema standardization and AI entity resolution, and saves all "
        "records into the database with full transaction safety."
    ),
)
def upload_dataset(
    file: UploadFile = File(..., description="Uploaded CSV or Excel tabular file"),
    dataset_name: Optional[str] = Form(None, description="Optional custom dataset display name"),
    source: Optional[str] = Form(None, description="Optional source institution or survey"),
    data_type: Optional[str] = Form(None, description="Optional domain type (oceanographic, biodiversity)"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    ingestion_service: DataIngestionService = Depends(get_data_ingestion_service),
) -> DatasetUploadResponse:
    """Uploads and ingests dataset file through DataIngestionService."""
    raw_filename = file.filename or ""
    if not raw_filename:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Filename is missing or invalid.",
        )

    clean_base = os.path.basename(raw_filename)
    _, ext = os.path.splitext(clean_base)
    ext_lower = ext.lower()

    if ext_lower not in SUPPORTED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"Unsupported file format '{ext}'. "
                f"Supported formats are: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
            ),
        )

    upload_dir = get_upload_dir()
    safe_slug = re.sub(r"[^\w\-_\.]", "_", clean_base)
    stored_filename = f"{uuid.uuid4().hex[:8]}_{safe_slug}"
    dest_path = upload_dir / stored_filename

    try:
        contents = file.file.read()
    except Exception as err:
        logger.error("Failed to read uploaded file '%s': %s", raw_filename, err)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Failed to read uploaded file: {str(err)}",
        )

    if len(contents) == 0:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Uploaded file is empty (0 bytes).",
        )

    if len(contents) > settings.MAX_UPLOAD_SIZE_BYTES:
        max_mb = settings.MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)
        raise HTTPException(
            status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
            detail=f"File exceeds maximum allowed size of {max_mb} MB.",
        )

    try:
        with open(dest_path, "wb") as f_out:
            f_out.write(contents)
    except Exception as err:
        logger.error("Failed to save uploaded file to '%s': %s", dest_path, err)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail="Failed to save uploaded file to storage.",
        )

    try:
        user_id = current_user.id if current_user else None
        dataset, processing_res, summary = ingestion_service.process_and_persist(
            session=db,
            file_input=str(dest_path),
            filename=clean_base,
            dataset_name=dataset_name or clean_base,
            source=source,
            data_type=data_type,
            user_id=user_id,
            commit=True,
        )

        return DatasetUploadResponse(
            id=dataset.id,
            dataset_id=dataset.id,
            dataset_name=dataset.dataset_name or clean_base,
            filename=dataset.file_name or clean_base,
            original_filename=clean_base,
            file_type=dataset.file_type or ext.lstrip("."),
            row_count=dataset.row_count or 0,
            column_count=dataset.column_count or 0,
            processing_status=dataset.processing_status or "COMPLETED",
            summary=summary or {},
        )

    except HTTPException:
        raise
    except ValueError as err:
        logger.warning("Validation or parsing error processing '%s': %s", clean_base, err)
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=f"Dataset processing error: {str(err)}",
        )
    except Exception as err:
        logger.error("Unexpected failure processing dataset '%s': %s", clean_base, err, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_500_INTERNAL_SERVER_ERROR,
            detail=f"Failed to process and persist dataset: {str(err)}",
        )


@router.delete(
    "/{dataset_id}",
    status_code=status.HTTP_200_OK,
    summary="Delete a dataset",
    description="Deletes a dataset and cascades to its observations. Allowed for admins or the owning researcher.",
)
async def delete_dataset(
    dataset_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    """Deletes dataset record and related observations."""
    dataset = db.query(Dataset).filter(Dataset.id == dataset_id).first()
    if not dataset:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dataset with ID {dataset_id} not found.",
        )
    if dataset.user_id is not None and dataset.user_id != current_user.id:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Dataset with ID {dataset_id} not found.",
        )
    db.delete(dataset)
    db.commit()
    return {"message": f"Dataset {dataset_id} ('{dataset.dataset_name}') successfully deleted."}
