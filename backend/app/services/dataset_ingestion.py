"""Dataset ingestion service for marine datasets.

Integrates file loading (CSV and Excel) with baseline preprocessing (whitespace normalization),
extracts comprehensive tabular metadata, and computes missing/duplicate metrics while
strictly preserving original scientific values (such as negative ocean measurements).
"""

from dataclasses import dataclass, field
from pathlib import Path
from typing import BinaryIO, Dict, List, Optional, Union, Any
import io
import os
import pandas as pd
import numpy as np

from app.core.logging import setup_logger
from app.utils.file_loader import load_file_dataframe
from app.preprocessing.cleaner import strip_string_whitespace

logger = setup_logger(__name__)


@dataclass
class IngestionResult:
    """Structured container holding the ingested DataFrame and extracted metadata.

    Attributes:
        df: Ingested and cleaned pandas DataFrame (scientific values preserved).
        filename: Source file name or label.
        file_type: Inferred file extension (e.g., 'csv', 'xlsx', 'dataframe').
        num_rows: Total count of rows.
        num_cols: Total count of columns.
        column_names: List of original column names.
        missing_value_counts: Count of missing/null values per column.
        duplicate_row_count: Count of exact duplicate rows.
        quality_observations: Non-destructive data quality observations.
    """
    df: pd.DataFrame
    filename: str
    file_type: str
    num_rows: int
    num_cols: int
    column_names: List[str]
    missing_value_counts: Dict[str, int]
    duplicate_row_count: int
    quality_observations: List[str] = field(default_factory=list)

    def to_metadata_dict(self) -> Dict[str, Any]:
        """Returns metadata as a serializable dictionary."""
        return {
            "filename": self.filename,
            "file_type": self.file_type,
            "num_rows": self.num_rows,
            "num_cols": self.num_cols,
            "column_names": self.column_names,
            "missing_value_counts": self.missing_value_counts,
            "duplicate_row_count": self.duplicate_row_count,
            "quality_observations": self.quality_observations,
        }


class DatasetIngestionService:
    """Service handling file loading, metadata inspection, and baseline preprocessing."""

    def __init__(self, strip_whitespace: bool = True) -> None:
        """Initializes the ingestion service.

        Args:
            strip_whitespace: Whether to strip leading/trailing whitespace from string columns.
        """
        self.strip_whitespace = strip_whitespace

    def ingest(
        self,
        file_input: Union[str, Path, BinaryIO, io.BytesIO, pd.DataFrame],
        filename: Optional[str] = None,
    ) -> IngestionResult:
        """Ingests a CSV, Excel file, or DataFrame and extracts structural metadata.

        Does not drop duplicate rows or modify scientific numerical values.

        Args:
            file_input: File path, file-like binary stream, or existing pandas DataFrame.
            filename: Optional filename or label (required if file_input is an unnamed stream).

        Returns:
            IngestionResult: Container with DataFrame and structural metadata.

        Raises:
            ValueError: If file format is unsupported or file cannot be parsed.
        """
        if isinstance(file_input, pd.DataFrame):
            df = file_input.copy()
            actual_filename = filename or "in_memory_dataset.csv"
            file_type = "dataframe"
        else:
            if isinstance(file_input, (str, Path)):
                actual_filename = Path(file_input).name
                ext = Path(file_input).suffix.lower().lstrip(".")
            else:
                actual_filename = filename or getattr(file_input, "name", "dataset.csv")
                ext = os.path.splitext(actual_filename)[1].lower().lstrip(".")

            file_type = ext if ext else "unknown"
            df = load_file_dataframe(file_input, filename=actual_filename)

        num_rows, num_cols = df.shape
        orig_columns = [str(c) for c in df.columns.tolist()]

        # Compute missing value counts
        missing_counts = {col: int(df[col].isna().sum()) for col in df.columns}

        # Compute exact duplicate row count (without dropping)
        duplicate_count = int(df.duplicated().sum())

        # Baseline non-destructive string whitespace stripping
        if self.strip_whitespace:
            df = strip_string_whitespace(df)

        # Inspect data quality observations (e.g. negative measurements)
        observations: List[str] = []
        for col in df.columns:
            if pd.api.types.is_numeric_dtype(df[col]):
                neg_count = int((df[col] < 0).sum())
                if neg_count > 0:
                    observations.append(
                        f"Column '{col}' contains {neg_count} negative measurements (preserved as valid scientific data)."
                    )

        if duplicate_count > 0:
            observations.append(
                f"Dataset contains {duplicate_count} exact duplicate rows (retained in raw state)."
            )

        logger.info(
            "Ingested '%s' (%s): %d rows, %d columns, %d duplicates",
            actual_filename,
            file_type,
            num_rows,
            num_cols,
            duplicate_count,
        )

        return IngestionResult(
            df=df,
            filename=actual_filename,
            file_type=file_type,
            num_rows=num_rows,
            num_cols=num_cols,
            column_names=orig_columns,
            missing_value_counts=missing_counts,
            duplicate_row_count=duplicate_count,
            quality_observations=observations,
        )
