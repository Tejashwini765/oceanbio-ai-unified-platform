"""Data preprocessing and normalization module for marine datasets.

Provides modular, reusable data cleaning functions for oceanographic,
fisheries catch, and molecular biodiversity datasets.

Design Rules:
- Preserves raw values unless a transformation is explicitly requested.
- Does NOT automatically replace negative measurements with NaN (e.g. valid
  negative coordinates, sub-zero water temperatures, or bathymetric depths).
- Does NOT silently alter scientific taxonomies or domain meaning.
- Separates individual cleaning tasks into reusable functions.
"""

from typing import List, Optional, Any, Union
import re
import pandas as pd
import numpy as np

from app.core.logging import setup_logger

logger = setup_logger(__name__)


def strip_string_whitespace(
    df: pd.DataFrame,
    columns: Optional[List[str]] = None,
) -> pd.DataFrame:
    """Strips leading, trailing, and redundant internal whitespace from string columns.

    Args:
        df: Input pandas DataFrame.
        columns: Optional list of columns to strip. If None, targets all string/object columns.

    Returns:
        pd.DataFrame: Cleaned DataFrame with whitespace normalized in targeted fields.
    """
    cleaned = df.copy()
    target_cols = columns if columns is not None else [
        c for c in cleaned.columns if cleaned[c].dtype == "object"
    ]

    for col in target_cols:
        if col in cleaned.columns:
            cleaned[col] = cleaned[col].apply(
                lambda val: " ".join(val.strip().split()) if isinstance(val, str) else val
            )
    return cleaned


def standardize_column_names(
    df: pd.DataFrame,
    lowercase: bool = True,
) -> pd.DataFrame:
    """Standardizes DataFrame column names by trimming, converting symbols to underscores.

    Example: 'Species Name' -> 'species_name', 'Taxon ID' -> 'taxon_id'.

    Args:
        df: Input pandas DataFrame.
        lowercase: Whether to convert column names to lowercase (default: True).

    Returns:
        pd.DataFrame: DataFrame with standardized column names.
    """
    cleaned = df.copy()
    new_cols = []
    for col in cleaned.columns:
        c_str = str(col).strip()
        # Replace non-alphanumeric chars (except underscore) with underscore
        c_str = re.sub(r"[^\w\s]", "_", c_str)
        # Collapse multiple spaces or underscores into a single underscore
        c_str = re.sub(r"[\s_]+", "_", c_str).strip("_")
        if lowercase:
            c_str = c_str.lower()
        new_cols.append(c_str)

    cleaned.columns = new_cols
    return cleaned


def handle_missing_values(
    df: pd.DataFrame,
    columns: Optional[List[str]] = None,
    fill_value: Any = None,
    drop_na: bool = False,
) -> pd.DataFrame:
    """Safely handles missing values without modifying valid numerical values.

    Crucially, does NOT treat negative measurements (e.g. -2.5 °C or negative depth)
    as missing or invalid.

    Args:
        df: Input pandas DataFrame.
        columns: Optional list of specific columns to handle.
        fill_value: Optional value to fill NaNs with (only applied if not None).
        drop_na: If True, drops rows containing missing values in the target columns.

    Returns:
        pd.DataFrame: Cleaned DataFrame.
    """
    cleaned = df.copy()
    target_cols = columns if columns is not None else list(cleaned.columns)

    if drop_na:
        return cleaned.dropna(subset=target_cols)

    if fill_value is not None:
        for col in target_cols:
            if col in cleaned.columns:
                cleaned[col] = cleaned[col].fillna(fill_value)

    return cleaned


def remove_exact_duplicates(
    df: pd.DataFrame,
    subset: Optional[List[str]] = None,
    keep: str = "first",
) -> pd.DataFrame:
    """Removes exact duplicate rows only when explicitly requested.

    Args:
        df: Input pandas DataFrame.
        subset: Optional list of columns to consider when identifying duplicates.
        keep: Determines which duplicates to keep ('first', 'last', False).

    Returns:
        pd.DataFrame: DataFrame with duplicates removed.
    """
    initial_count = len(df)
    cleaned = df.drop_duplicates(subset=subset, keep=keep)
    removed_count = initial_count - len(cleaned)
    if removed_count > 0:
        logger.info("Removed %d exact duplicate rows.", removed_count)
    return cleaned


class DataPreprocessor:
    """Configurable pipeline runner combining modular preprocessing helpers."""

    def __init__(
        self,
        strip_whitespace: bool = True,
        standardize_columns: bool = True,
        remove_duplicates: bool = False,
    ) -> None:
        """Initializes preprocessor settings.

        Args:
            strip_whitespace: Whether to strip whitespace from strings.
            standardize_columns: Whether to standardize column headers.
            remove_duplicates: Whether to drop exact duplicates (default: False).
        """
        self.do_strip = strip_whitespace
        self.do_standardize = standardize_columns
        self.do_dedup = remove_duplicates

    def process(self, df: pd.DataFrame) -> pd.DataFrame:
        """Executes the selected preprocessing steps in logical order.

        Args:
            df: Raw input DataFrame.

        Returns:
            pd.DataFrame: Processed DataFrame.
        """
        if df.empty:
            return df

        result = df.copy()
        if self.do_standardize:
            result = standardize_column_names(result)
        if self.do_strip:
            result = strip_string_whitespace(result)
        if self.do_dedup:
            result = remove_exact_duplicates(result)

        return result
