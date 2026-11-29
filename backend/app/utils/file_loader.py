"""File ingestion utilities for tabular marine datasets.

Supports CSV and Excel (.xlsx, .xls) formats using pandas.
Strictly separates data loading from entity resolution and AI processing.
"""

from dataclasses import dataclass
from typing import BinaryIO, List, Dict, Any, Union, Optional
from pathlib import Path
import io
import os
import pandas as pd
import numpy as np

from app.core.logging import setup_logger

logger = setup_logger(__name__)

SUPPORTED_EXTENSIONS = {".csv", ".xlsx", ".xls", ".txt"}


def load_file_dataframe(
    file_input: Union[str, Path, BinaryIO, io.BytesIO],
    filename: Optional[str] = None,
) -> pd.DataFrame:
    """Loads a CSV, TXT, or Excel file into a pandas DataFrame.

    Validates extension and safely loads contents without modifying data.

    Args:
        file_input: File path string, pathlib.Path, or binary stream.
        filename: Optional explicit filename string (required if file_input is a stream).

    Returns:
        pd.DataFrame: Loaded tabular dataset.

    Raises:
        ValueError: If file format is unsupported or file cannot be parsed.
        FileNotFoundError: If a file path is given that does not exist.
    """
    # Determine filename and extension
    if isinstance(file_input, (str, Path)):
        resolved_path = Path(file_input)
        if not resolved_path.exists():
            raise FileNotFoundError(f"File not found: '{resolved_path}'")
        actual_name = resolved_path.name
        source = str(resolved_path)
    else:
        actual_name = filename or getattr(file_input, "name", "dataset")
        source = file_input

    ext = os.path.splitext(actual_name)[1].lower()

    if ext not in SUPPORTED_EXTENSIONS:
        raise ValueError(
            f"Unsupported file format '{ext}'. "
            f"Supported formats are: {', '.join(sorted(SUPPORTED_EXTENSIONS))}"
        )

    try:
        if ext in (".csv", ".txt"):
            sep = "\t" if ext == ".txt" else ","
            try:
                df = pd.read_csv(source, encoding="utf-8", sep=sep)
            except (UnicodeDecodeError, Exception):
                if hasattr(source, "seek"):
                    source.seek(0)
                try:
                    df = pd.read_csv(source, encoding="latin1", sep=sep)
                except Exception:
                    if hasattr(source, "seek"):
                        source.seek(0)
                    df = pd.read_csv(source, sep=None, engine="python")

        elif ext in (".xlsx", ".xls"):
            engine = "openpyxl" if ext == ".xlsx" else "xlrd"
            df = pd.read_excel(source, engine=engine)

        return df

    except Exception as err:
        logger.error("Failed to load file '%s': %s", actual_name, err)
        raise ValueError(f"Failed to read file '{actual_name}': {str(err)}") from err


@dataclass
class DatasetInfo:
    """Encapsulates basic metadata and preview information of an uploaded dataset."""
    filename: str
    num_rows: int
    num_cols: int
    column_names: List[str]
    preview_rows: List[Dict[str, Any]]
    file_size_bytes: int


def _clean_preview_rows(df_preview: pd.DataFrame) -> List[Dict[str, Any]]:
    """Converts a preview DataFrame into JSON-safe dictionaries handling NaNs and timestamps."""
    cleaned_df = df_preview.replace({np.nan: None, np.inf: None, -np.inf: None})
    records = cleaned_df.to_dict(orient="records")

    safe_records = []
    for row in records:
        safe_row = {}
        for k, v in row.items():
            if pd.isna(v):
                safe_row[str(k)] = None
            elif isinstance(v, (pd.Timestamp, pd.Timedelta)):
                safe_row[str(k)] = str(v)
            elif isinstance(v, (np.integer, np.floating)):
                safe_row[str(k)] = v.item()
            else:
                safe_row[str(k)] = v
        safe_records.append(safe_row)

    return safe_records


def load_dataset(
    file_obj: Union[str, Path, BinaryIO, io.BytesIO],
    filename: Optional[str] = None,
    file_size: int = 0,
) -> DatasetInfo:
    """Ingests an uploaded file and extracts foundational metadata and preview rows.

    Used by API endpoints to inspect uploaded datasets.

    Args:
        file_obj: File path or file-like binary stream.
        filename: Optional filename.
        file_size: Size in bytes.

    Returns:
        DatasetInfo: Parsed metadata and first 5 rows preview.
    """
    actual_name = filename or getattr(file_obj, "name", "dataset")
    df = load_file_dataframe(file_obj, filename=actual_name)

    num_rows, num_cols = df.shape
    column_names = [str(col) for col in df.columns.tolist()]
    preview_df = df.head(5)
    preview_rows = _clean_preview_rows(preview_df)

    return DatasetInfo(
        filename=actual_name,
        num_rows=num_rows,
        num_cols=num_cols,
        column_names=column_names,
        preview_rows=preview_rows,
        file_size_bytes=file_size,
    )
