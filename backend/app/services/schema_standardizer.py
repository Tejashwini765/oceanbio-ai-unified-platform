"""Schema standardization and entity field detection for marine datasets.

Provides configuration-driven, non-destructive column standardizations for:
1. Oceanographic observations (physical/chemical parameters; no species, no longitude).
2. Fisheries and molecular biodiversity datasets (e.g., NBFGR Darwin Core profiles).
3. Generic marine datasets with standard naming variations.

Detects entity fields (such as 'species_name') to determine whether species-level
entity resolution is applicable or NOT_APPLICABLE.
"""

from dataclasses import dataclass, field
from typing import Dict, List, Optional, Tuple, Any
import pandas as pd

from app.core.logging import setup_logger

logger = setup_logger(__name__)

# Known schema mappings for Oceanographic datasets
# Note: Sta_ID, Date, Lat_Deg, Depthm, Zone, T_degC, PO4uM, SiO3uM, NO2uM, NO3uM, Salnty, O2ml_L.
# Also supports modern formats with station_code, observed_at, latitude_deg, longitude_deg, water_temp_c, etc.
OCEANOGRAPHIC_MAPPINGS: Dict[str, str] = {
    "Sta_ID": "station_id",
    "sta_id": "station_id",
    "station_code": "station_id",
    "station_id": "station_id",
    "Date": "event_date",
    "date": "event_date",
    "observed_at": "event_date",
    "event_date": "event_date",
    "Lat_Deg": "latitude",
    "lat_deg": "latitude",
    "latitude_deg": "latitude",
    "latitude": "latitude",
    "lat": "latitude",
    "Lon_Deg": "longitude",
    "lon_deg": "longitude",
    "longitude_deg": "longitude",
    "longitude": "longitude",
    "lon": "longitude",
    "Depthm": "depth_m",
    "depthm": "depth_m",
    "depth_m": "depth_m",
    "depth": "depth_m",
    "Zone": "marine_zone",
    "zone": "marine_zone",
    "T_degC": "temperature_c",
    "t_degc": "temperature_c",
    "water_temp_c": "temperature_c",
    "temperature_c": "temperature_c",
    "PO4uM": "phosphate_um",
    "po4um": "phosphate_um",
    "phosphate_um": "phosphate_um",
    "SiO3uM": "silicate_um",
    "sio3um": "silicate_um",
    "silicate_um": "silicate_um",
    "NO2uM": "nitrite_um",
    "no2um": "nitrite_um",
    "nitrite_um": "nitrite_um",
    "NO3uM": "nitrate_um",
    "no3um": "nitrate_um",
    "nitrate_um": "nitrate_um",
    "nitrate_umol_l": "nitrate_um",
    "Salnty": "salinity",
    "salnty": "salinity",
    "salinity_psu": "salinity",
    "salinity": "salinity",
    "O2ml_L": "oxygen_ml_l",
    "o2ml_l": "oxygen_ml_l",
    "dissolved_oxygen_mg_l": "oxygen_ml_l",
    "oxygen_ml_l": "oxygen_ml_l",
    "ph_total_scale": "ph",
    "ph": "ph",
    "measurement_id": "record_id",
}

# Known schema mappings for Fisheries datasets
FISHERIES_MAPPINGS: Dict[str, str] = {
    "landing_record": "record_id",
    "record_id": "record_id",
    "catch_date": "event_date",
    "date": "event_date",
    "eventDate": "event_date",
    "species_scientific": "species_name",
    "scientificName": "species_name",
    "scientific_name": "species_name",
    "species_name": "species_name",
    "species": "species_name",
    "species_common": "common_name",
    "common_name": "common_name",
    "vernacularName": "common_name",
    "catch_weight_kg": "catch_kg",
    "catch_kg": "catch_kg",
    "individual_count": "abundance",
    "abundance": "abundance",
    "count": "abundance",
    "fishing_zone": "locality",
    "locality": "locality",
    "location": "locality",
    "samplingStation": "locality",
    "lat": "latitude",
    "latitude": "latitude",
    "lon": "longitude",
    "longitude": "longitude",
    "gear_type": "basis_of_record",
    "vessel_code": "owner_institution_code",
    "vessel_name": "owner_institution_code",
    "aphiaID": "taxon_id",
    "aphia_id": "taxon_id",
    "taxon_id": "taxon_id",
}

# Known schema mappings for eDNA and Molecular datasets
EDNA_MAPPINGS: Dict[str, str] = {
    "sample_code": "record_id",
    "record_id": "record_id",
    "collection_date": "event_date",
    "event_date": "event_date",
    "taxon_name": "species_name",
    "species_name": "species_name",
    "scientificName": "species_name",
    "common_label": "common_name",
    "common_name": "common_name",
    "sequence_accession": "sequence_link",
    "sequence_record_url": "sequence_link",
    "associatedSequences": "sequence_link",
    "marker_gene": "field_number",
    "field_number": "field_number",
    "sample_station": "locality",
    "locality": "locality",
    "sample_latitude": "latitude",
    "latitude": "latitude",
    "decimalLatitude": "latitude",
    "sample_longitude": "longitude",
    "longitude": "longitude",
    "decimalLongitude": "longitude",
    "reference_database": "owner_institution_code",
    "identification_method": "basis_of_record",
    "aphiaID": "taxon_id",
    "taxon_id": "taxon_id",
}

# Known schema mappings for NBFGR (National Bureau of Fish Genetic Resources) datasets
NBFGR_MAPPINGS: Dict[str, str] = {
    "id": "record_id",
    "eventDate": "event_date",
    "verbatimLocality": "verbatim_locality",
    "locality": "locality",
    "minimumDepthInMeters": "min_depth_m",
    "maximumDepthInMeters": "max_depth_m",
    "decimalLatitude": "latitude",
    "decimalLongitude": "longitude",
    "coordinateUncertaintyInMeters": "coordinate_uncertainty_m",
    "scientificNameID": "taxon_id",
    "aphiaID": "taxon_id",
    "scientificName": "species_name",
    "vernacularName": "common_name",
    "associatedSequences": "sequence_link",
    "basisOfRecord": "basis_of_record",
    "samplingStation": "locality",
    "dataset_source": "owner_institution_code",
}

# Common equivalent variations for biological entity fields
ENTITY_FIELD_CANDIDATES: List[str] = [
    "species_name",
    "species_scientific",
    "scientificName",
    "scientific_name",
    "taxon_name",
    "species",
    "taxon_name",
    "organism",
    "accepted_name",
]


@dataclass
class EntityDetectionResult:
    """Result of entity field detection on a dataset.

    Attributes:
        has_entity_field: True if a recognized species/entity column is present.
        detected_entity_column: The exact column name identified.
        entity_type: Type of biological entity (e.g., 'species') or None.
        unique_entity_count: Count of unique non-null entity values.
        entity_resolution_status: 'APPLICABLE' if entity resolution can run,
                                  'NOT_APPLICABLE' otherwise.
    """
    has_entity_field: bool
    detected_entity_column: Optional[str]
    entity_type: Optional[str]
    unique_entity_count: int
    entity_resolution_status: str


@dataclass
class StandardizationResult:
    """Container holding the standardized DataFrame and schema mapping details."""
    standardized_df: pd.DataFrame
    mapped_columns: Dict[str, str]
    unmapped_columns: List[str]
    detected_profile: str
    entity_detection: EntityDetectionResult


def detect_entity_field(df: pd.DataFrame) -> EntityDetectionResult:
    """Detects whether a DataFrame contains a biological species or taxon entity column.

    Prioritizes canonical candidates like 'species_name' and 'scientific_name'.

    Args:
        df: Input pandas DataFrame.

    Returns:
        EntityDetectionResult: Findings including column name and uniqueness count.
    """
    if df.empty:
        return EntityDetectionResult(
            has_entity_field=False,
            detected_entity_column=None,
            entity_type=None,
            unique_entity_count=0,
            entity_resolution_status="NOT_APPLICABLE",
        )

    col_map = {col.lower().strip(): col for col in df.columns}

    detected_col = None
    for candidate in ENTITY_FIELD_CANDIDATES:
        cand_lower = candidate.lower()
        if cand_lower in col_map:
            detected_col = col_map[cand_lower]
            break

    if detected_col is not None:
        # Calculate unique non-null values
        unique_count = int(df[detected_col].dropna().nunique())
        logger.info(
            "Detected biological entity field '%s' with %d unique entities.",
            detected_col,
            unique_count,
        )
        return EntityDetectionResult(
            has_entity_field=True,
            detected_entity_column=detected_col,
            entity_type="species",
            unique_entity_count=unique_count,
            entity_resolution_status="APPLICABLE",
        )

    logger.info("No biological entity column detected; entity resolution is NOT_APPLICABLE.")
    return EntityDetectionResult(
        has_entity_field=False,
        detected_entity_column=None,
        entity_type=None,
        unique_entity_count=0,
        entity_resolution_status="NOT_APPLICABLE",
    )


class SchemaStandardizer:
    """Standardizes dataset column headers while preserving unmapped columns."""

    def __init__(
        self,
        custom_mappings: Optional[Dict[str, str]] = None,
    ) -> None:
        """Initializes standardizer with optional custom column aliases."""
        self.custom_mappings = custom_mappings or {}

    def _infer_profile(self, columns: List[str]) -> Tuple[str, Dict[str, str]]:
        """Infers whether the dataset matches Oceanographic, Fisheries, eDNA, NBFGR, or Generic profiles."""
        col_set = set(columns)
        col_lower_set = {c.lower().strip() for c in columns}

        # 1. Check Oceanographic signature columns
        ocean_markers = {"sta_id", "depthm", "t_degc", "salnty", "o2ml_l", "water_temp_c", "salinity_psu", "dissolved_oxygen_mg_l", "station_code", "latitude_deg"}
        ocean_matches = len(col_lower_set.intersection(ocean_markers))
        if ocean_matches >= 2:
            return "oceanographic", OCEANOGRAPHIC_MAPPINGS

        # 2. Check Fisheries signature columns
        fisheries_markers = {"catch_weight_kg", "landing_record", "individual_count", "fishing_zone", "vessel_code", "gear_type", "species_scientific", "catchkg", "cpue"}
        fisheries_matches = len(col_lower_set.intersection(fisheries_markers))
        if fisheries_matches >= 2:
            return "fisheries", FISHERIES_MAPPINGS

        # 3. Check eDNA / Molecular signature columns
        edna_markers = {"sequence_accession", "marker_gene", "sample_code", "reference_database", "taxon_name", "accession_id", "gene_region"}
        edna_matches = len(col_lower_set.intersection(edna_markers))
        if edna_matches >= 2:
            return "edna", EDNA_MAPPINGS

        # 4. Check NBFGR / Darwin Core Biodiversity signature columns
        nbfgr_markers = {"scientificname", "scientificnameid", "verbatimlocality", "eventdate", "occurrenceid", "decimallatitude"}
        nbfgr_matches = len(col_lower_set.intersection(nbfgr_markers))
        if nbfgr_matches >= 2:
            return "nbfgr", NBFGR_MAPPINGS

        # 5. Species fallback if any species column exists
        for c in ("species", "species_name", "scientific_name", "scientificname", "species_scientific", "taxon_name"):
            if c in col_lower_set:
                merged = dict(FISHERIES_MAPPINGS)
                merged.update(EDNA_MAPPINGS)
                merged.update(NBFGR_MAPPINGS)
                return "biodiversity", merged

        return "generic", {}

    def standardize(self, df: pd.DataFrame) -> StandardizationResult:
        """Applies non-destructive schema standardization to the DataFrame.

        Preserves all columns, mapping recognized fields to canonical names.
        Does not invent missing fields (e.g. no artificial longitude in oceanographic data).

        Args:
            df: Input pandas DataFrame.

        Returns:
            StandardizationResult: Result containing the standardized DataFrame,
                                   column mapping dictionary, and entity detection status.
        """
        if df.empty:
            return StandardizationResult(
                standardized_df=df.copy(),
                mapped_columns={},
                unmapped_columns=[],
                detected_profile="empty",
                entity_detection=detect_entity_field(df),
            )

        orig_cols = list(df.columns)
        profile_name, profile_map = self._infer_profile(orig_cols)

        # Build comprehensive mapping dictionary
        active_map: Dict[str, str] = {}

        # 1. Profile-specific mappings
        active_map.update(profile_map)

        # 2. Generic mappings for standard entity names if not already mapped
        for col in orig_cols:
            if col not in active_map:
                col_lower = col.lower().strip()
                if col_lower in ("scientificname", "scientific_name", "species", "taxon_name"):
                    active_map[col] = "species_name"
                elif col_lower in ("scientificnameid", "taxonid", "taxon_id", "aphiaid", "aphia_id"):
                    active_map[col] = "taxon_id"

        # 3. User-supplied custom mappings override default rules
        active_map.update(self.custom_mappings)

        # Apply mapping non-destructively
        standardized_df = df.copy()
        new_column_names: List[str] = []
        applied_mappings: Dict[str, str] = {}
        unmapped: List[str] = []

        for col in orig_cols:
            if col in active_map and active_map[col] != col:
                target_col = active_map[col]
                if target_col in new_column_names:
                    # Avoid creating duplicate column names in DataFrame
                    target_col = f"{target_col}_{col}"
                new_column_names.append(target_col)
                applied_mappings[col] = target_col
            else:
                new_column_names.append(col)
                unmapped.append(col)

        standardized_df.columns = new_column_names

        # 4. Standardized scientific unit conversions
        # Temperature: Fahrenheit to Celsius if only Fahrenheit was provided
        for f_col in ["temperature_f", "water_temp_f", "temp_f"]:
            if f_col in standardized_df.columns and "temperature_c" not in standardized_df.columns:
                try:
                    f_vals = pd.to_numeric(standardized_df[f_col], errors="coerce")
                    standardized_df["temperature_c"] = (f_vals - 32.0) * (5.0 / 9.0)
                    logger.info("Converted Fahrenheit column '%s' to 'temperature_c'", f_col)
                except Exception as conv_err:
                    logger.warning("Fahrenheit conversion skipped: %s", conv_err)

        # Depth: Feet to Meters if only Feet was provided
        for ft_col in ["depth_ft", "depth_feet", "depth_foot"]:
            if ft_col in standardized_df.columns and "depth_m" not in standardized_df.columns:
                try:
                    ft_vals = pd.to_numeric(standardized_df[ft_col], errors="coerce")
                    standardized_df["depth_m"] = ft_vals * 0.3048
                    logger.info("Converted Feet column '%s' to 'depth_m'", ft_col)
                except Exception as conv_err:
                    logger.warning("Depth feet conversion skipped: %s", conv_err)

        # Salinity: strip unit suffixes (e.g. '35.2 PSU', '35.2 ppt') to standardized numeric PSU
        if "salinity" in standardized_df.columns:
            try:
                if standardized_df["salinity"].dtype == object:
                    standardized_df["salinity"] = (
                        standardized_df["salinity"]
                        .astype(str)
                        .str.replace(r"(?i)\s*(psu|ppt|‰|g/kg)", "", regex=True)
                        .str.strip()
                    )
                    standardized_df["salinity"] = pd.to_numeric(standardized_df["salinity"], errors="coerce")
            except Exception as sal_err:
                logger.warning("Salinity standardization skipped: %s", sal_err)

        # Run entity detection on the standardized DataFrame
        entity_detection = detect_entity_field(standardized_df)

        logger.info(
            "Standardized schema using profile '%s': %d columns mapped, %d unmapped.",
            profile_name,
            len(applied_mappings),
            len(unmapped),
        )

        return StandardizationResult(
            standardized_df=standardized_df,
            mapped_columns=applied_mappings,
            unmapped_columns=unmapped,
            detected_profile=profile_name,
            entity_detection=entity_detection,
        )
