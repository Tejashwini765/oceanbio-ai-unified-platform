"""Dataset ingestion, metadata inspection, and preview endpoints."""

import os
from fastapi import APIRouter, UploadFile, File, HTTPException, status
from app.core.config import settings
from app.core.logging import setup_logger
from app.schemas.dataset import DatasetInfoResponse
from app.utils.file_loader import load_dataset

logger = setup_logger(__name__)

router = APIRouter()


@router.post(
    "/upload",
    response_model=DatasetInfoResponse,
    summary="Upload dataset and inspect schema",
    description="Ingests a CSV, Excel (.xlsx, .xls), or TXT file and returns metadata and the first 5 rows.",
)
async def upload_dataset(
    file: UploadFile = File(..., description="Target dataset file (CSV, Excel, TXT)"),
) -> DatasetInfoResponse:
    """Accepts and parses raw dataset files to extract baseline structural metadata.

    Args:
        file: Uploaded file multipart stream.

    Returns:
        DatasetInfoResponse: Extracted filename, row/col counts, column headers, and 5-row preview.

    Raises:
        HTTPException: If file format is unsupported, size exceeds limit, or file is unreadable.
    """
    filename = file.filename or "unknown_dataset"
    ext = os.path.splitext(filename)[1].lower()

    if ext not in settings.ALLOWED_EXTENSIONS:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=(
                f"File format '{ext}' is unsupported. "
                f"Allowed formats: {', '.join(settings.ALLOWED_EXTENSIONS)}"
            ),
        )

    try:
        # Read file contents into memory stream for parsing
        contents = await file.read()
        file_size = len(contents)

        if file_size > settings.MAX_UPLOAD_SIZE_BYTES:
            raise HTTPException(
                status_code=status.HTTP_413_REQUEST_ENTITY_TOO_LARGE,
                detail=f"File exceeds maximum allowed size of {settings.MAX_UPLOAD_SIZE_BYTES // (1024 * 1024)} MB.",
            )

        if file_size == 0:
            raise HTTPException(
                status_code=status.HTTP_400_BAD_REQUEST,
                detail="Uploaded file is empty (0 bytes).",
            )

        import io
        stream = io.BytesIO(contents)
        info = load_dataset(file_obj=stream, filename=filename, file_size=file_size)

        logger.info(
            "Successfully parsed dataset '%s' with %d rows and %d columns",
            filename,
            info.num_rows,
            info.num_cols,
        )

        return DatasetInfoResponse(
            filename=info.filename,
            num_rows=info.num_rows,
            num_cols=info.num_cols,
            column_names=info.column_names,
            preview_rows=info.preview_rows,
            file_size_bytes=info.file_size_bytes,
        )

    except HTTPException:
        raise
    except Exception as err:
        logger.error("Failed to parse uploaded dataset '%s': %s", filename, err, exc_info=True)
        raise HTTPException(
            status_code=status.HTTP_422_UNPROCESSABLE_ENTITY,
            detail=f"Failed to process dataset file: {str(err)}",
        )
