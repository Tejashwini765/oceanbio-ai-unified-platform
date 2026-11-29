"""Local biodiversity taxonomy reference loader and lookup service.

Integrates the two-column WoRMS taxonomy reference dataset:
Source columns: AphiaID_from_occurrence, scientificName
Internal standardized column names: AphiaID, ScientificName

Responsibilities:
1. Load, parse, and standardize taxonomy reference CSV files.
2. Idempotently persist taxonomy records in the `taxonomy_references` table (no duplicate insertions).
3. Provide fast exact AphiaID and name-based lookups for Entity Resolution and Unified Search.
4. Strictly refrain from inventing accepted names, synonyms, or vernacular names.
"""

from pathlib import Path
from typing import Dict, List, Optional, Union, Any, Tuple
import csv
import io
import pandas as pd
from sqlalchemy import select, func
from sqlalchemy.orm import Session

from app.core.logging import setup_logger
from app.models.taxonomy_reference import TaxonomyReference

logger = setup_logger(__name__)

# Default search paths for local taxonomy reference CSV
DEFAULT_REFERENCE_PATHS = [
    Path(__file__).parent / "taxonomy_reference.csv",
    Path(__file__).resolve().parents[2] / "data" / "taxonomy_reference.csv",
    Path("data/taxonomy_reference.csv"),
]


def resolve_taxonomy_reference_path(custom_path: Optional[Union[str, Path]] = None) -> Path:
    """Locates the taxonomy reference CSV file."""
    if custom_path:
        p = Path(custom_path)
        if p.exists() and p.is_file():
            return p

    for default_p in DEFAULT_REFERENCE_PATHS:
        if default_p.exists() and default_p.is_file():
            return default_p

    raise FileNotFoundError(
        "Taxonomy reference CSV file not found in configured locations: "
        f"{[str(p) for p in DEFAULT_REFERENCE_PATHS]}"
    )


def load_and_standardize_reference_data(
    file_input: Optional[Union[str, Path, io.StringIO, io.BytesIO]] = None,
) -> List[Dict[str, Any]]:
    """Loads and standardizes the taxonomy reference dataset.

    Standardizes column names internally to:
        - 'AphiaID' (int)
        - 'ScientificName' (str)

    Args:
        file_input: File path or stream. If None, resolves from default locations.

    Returns:
        List[Dict[str, Any]]: Standardized records with keys 'AphiaID' and 'ScientificName'.
    """
    if file_input is None:
        target_path = resolve_taxonomy_reference_path()
        df = pd.read_csv(target_path)
    elif isinstance(file_input, (str, Path)):
        df = pd.read_csv(file_input)
    else:
        df = pd.read_csv(file_input)

    # Standardize column headers
    col_mapping: Dict[str, str] = {}
    for col in df.columns:
        norm = str(col).strip().lower().replace("_", "")
        if "aphiaid" in norm:
            col_mapping[col] = "AphiaID"
        elif "scientificname" in norm or "species" in norm:
            col_mapping[col] = "ScientificName"

    if "AphiaID" not in col_mapping.values() or "ScientificName" not in col_mapping.values():
        raise ValueError(
            f"Unable to identify required taxonomy columns in {list(df.columns)}. "
            "Expected AphiaID_from_occurrence and scientificName."
        )

    renamed_df = df.rename(columns=col_mapping)
    standardized_records: List[Dict[str, Any]] = []

    for _, row in renamed_df[["AphiaID", "ScientificName"]].iterrows():
        raw_aphia = row["AphiaID"]
        raw_name = row["ScientificName"]

        if pd.isna(raw_aphia) or pd.isna(raw_name):
            continue

        try:
            aphia_id = int(float(raw_aphia))
        except (ValueError, TypeError):
            continue

        clean_name = str(raw_name).strip()
        if not clean_name:
            continue

        standardized_records.append({
            "AphiaID": aphia_id,
            "ScientificName": clean_name,
        })

    logger.info(
        "Standardized %d taxonomy reference records from CSV (Columns: AphiaID, ScientificName).",
        len(standardized_records),
    )
    return standardized_records


def import_taxonomy_reference(
    session: Session,
    file_input: Optional[Union[str, Path, io.StringIO, io.BytesIO]] = None,
) -> Dict[str, Any]:
    """Imports taxonomy reference records into the database idempotently.

    Rules:
    - Avoids duplicate records when importing more than once.
    - Preserves all existing database records without overwriting or resetting observations.
    - Uses AphiaID as exact identifier and ScientificName for name lookup.

    Args:
        session: Active SQLAlchemy database session.
        file_input: Optional file path or stream.

    Returns:
        Dict[str, Any]: Summary containing imported counts, unique AphiaIDs, and table name.
    """
    records = load_and_standardize_reference_data(file_input)

    # Query all existing reference records to avoid duplicate inserts
    existing_records = session.execute(
        select(TaxonomyReference.scientific_name, TaxonomyReference.aphia_id)
    ).all()
    existing_map = {name.lower(): aphia for name, aphia in existing_records}

    imported_count = 0
    skipped_count = 0

    for rec in records:
        key = rec["ScientificName"].lower()
        if key in existing_map:
            skipped_count += 1
            continue

        db_ref = TaxonomyReference(
            aphia_id=rec["AphiaID"],
            scientific_name=rec["ScientificName"],
        )
        session.add(db_ref)
        existing_map[key] = rec["AphiaID"]
        imported_count += 1

    session.commit()

    total_records = session.execute(
        select(func.count(TaxonomyReference.id))
    ).scalar_one()

    unique_aphia_ids = session.execute(
        select(func.count(func.distinct(TaxonomyReference.aphia_id)))
    ).scalar_one()

    logger.info(
        "Taxonomy reference import complete: %d newly imported, %d skipped duplicates, %d total in database, %d unique AphiaIDs.",
        imported_count,
        skipped_count,
        total_records,
        unique_aphia_ids,
    )

    return {
        "records_imported": imported_count,
        "duplicates_skipped": skipped_count,
        "total_records": total_records,
        "unique_aphia_ids": unique_aphia_ids,
        "table_name": TaxonomyReference.__tablename__,
    }


def lookup_reference_by_name(
    session: Session,
    scientific_name: str,
) -> Optional[TaxonomyReference]:
    """Performs name-based lookup in local taxonomy reference table (case-insensitive)."""
    if not scientific_name or not isinstance(scientific_name, str):
        return None
    clean = scientific_name.strip().lower()
    return session.execute(
        select(TaxonomyReference).where(
            func.lower(TaxonomyReference.scientific_name) == clean
        )
    ).scalars().first()


def lookup_reference_by_aphia_id(
    session: Session,
    aphia_id: int,
) -> List[TaxonomyReference]:
    """Finds all taxonomy reference records sharing the exact AphiaID."""
    try:
        aid = int(aphia_id)
    except (ValueError, TypeError):
        return []
    return session.execute(
        select(TaxonomyReference).where(TaxonomyReference.aphia_id == aid)
    ).scalars().all()


def get_taxonomy_reference_cache(session: Session) -> Dict[str, int]:
    """Retrieves an in-memory dictionary mapping lowercase scientificName to AphiaID."""
    records = session.execute(
        select(TaxonomyReference.scientific_name, TaxonomyReference.aphia_id)
    ).all()
    return {name.lower(): aphia for name, aphia in records}
