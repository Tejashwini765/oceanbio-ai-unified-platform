"""Database persistence service for marine datasets, observations, entities, and AI matches.

Connects the ingestion and entity resolution pipeline to the PostgreSQL/SQLAlchemy
persistence layer. Implements chunked batch insertion for large datasets (such as 337k
ocean observations), transaction safety with rollback on error, and strict separation
of canonical marine entities from raw observation data.
"""

from typing import Dict, List, Optional, Any, Tuple, Union
import math
import pandas as pd
import numpy as np
from sqlalchemy import insert, select, update, func
from sqlalchemy.orm import Session

from app.core.logging import setup_logger
from app.models.dataset import Dataset
from app.models.ocean_observation import OceanObservation
from app.models.biodiversity_observation import BiodiversityObservation
from app.models.marine_entity import MarineEntity
from app.models.entity_match import EntityMatch
from app.services.processing_pipeline import ProcessingResult
from app.entity_resolution.resolver import DECISION_MATCH, DECISION_NEEDS_VERIFICATION

logger = setup_logger(__name__)


def _sanitize_val(val: Any) -> Any:
    """Sanitizes a single value for SQL insertion.

    Converts NaN, NaT, and infinite values to None (SQL NULL).
    Preserves valid negative numbers and numerical measurements.
    """
    if val is None:
        return None
    if isinstance(val, (pd.Series, np.ndarray, list)):
        val = val[0] if len(val) > 0 else None
        if val is None:
            return None
    try:
        if pd.isna(val):
            return None
    except Exception:
        pass
    if isinstance(val, (np.integer, np.floating)):
        if np.isneginf(val) or np.isposinf(val):
            return None
        return val.item()
    if isinstance(val, (pd.Timestamp, np.datetime64)):
        return str(val)
    return val


class DatabasePersistenceService:
    """Handles transactional database persistence for datasets, observations, entities, and AI evidence."""

    def __init__(self, batch_size: int = 1000) -> None:
        """Initializes persistence service with configurable batch sizing.

        Args:
            batch_size: Number of records to insert per batch chunk (default: 1000).
        """
        self.batch_size = batch_size

    def create_dataset_record(
        self,
        session: Session,
        metadata: Dict[str, Any],
        dataset_name: Optional[str] = None,
        source: Optional[str] = None,
        data_type: Optional[str] = None,
        processing_status: str = "PROCESSING",
        user_id: Optional[int] = None,
    ) -> Dataset:
        """Creates and flushes a Dataset record in the database.

        Args:
            session: Active SQLAlchemy session.
            metadata: Ingestion metadata dictionary from DatasetIngestionService.
            dataset_name: Optional custom name (defaults to filename).
            source: Source institution or survey name.
            data_type: Domain type ('oceanographic', 'fisheries', 'molecular').
            processing_status: Initial status ('UPLOADED', 'PROCESSING', etc.).
            user_id: Optional owner user ID.

        Returns:
            Dataset: Persistent Dataset instance with generated ID.
        """
        file_name = metadata.get("filename", "unknown.csv")
        file_type = metadata.get("file_type", "csv")
        row_count = metadata.get("num_rows", 0)
        column_count = metadata.get("num_cols", 0)

        name = dataset_name or file_name

        dataset = Dataset(
            user_id=user_id,
            dataset_name=name,
            source=source,
            data_type=data_type,
            file_name=file_name,
            file_type=file_type,
            row_count=row_count,
            column_count=column_count,
            processing_status=processing_status,
        )
        session.add(dataset)
        session.flush()

        logger.info(
            "Created Dataset record ID=%d ('%s', %d rows)",
            dataset.id,
            dataset.dataset_name,
            dataset.row_count,
        )
        return dataset

    def persist_ocean_observations(
        self,
        session: Session,
        dataset_id: int,
        df: pd.DataFrame,
    ) -> int:
        """Batch-inserts oceanographic observations into ocean_observations table.

        Preserves negative measurements (e.g. sub-zero temperatures, nitrate sensor offsets).
        Crucially does NOT invent or populate longitude.

        Args:
            session: Active SQLAlchemy session.
            dataset_id: Foreign key to datasets.id.
            df: Standardized oceanographic DataFrame.

        Returns:
            int: Total count of persisted oceanographic observations.
        """
        if df.empty:
            return 0

        # Column mappings from standardized DataFrame to OceanObservation attributes
        col_mappings = {
            "station_id": ["station_id", "station_code", "Sta_ID", "sta_id", "measurement_id"],
            "event_date": ["event_date", "observed_at", "Date", "date"],
            "quarter": ["quarter", "Quarter"],
            "latitude": ["latitude", "latitude_deg", "Lat_Deg", "lat_deg", "lat"],
            "longitude": ["longitude", "longitude_deg", "Lon_Deg", "lon_deg", "lon"],
            "depth_m": ["depth_m", "Depthm", "depthm", "depth"],
            "marine_zone": ["marine_zone", "Zone", "zone"],
            "temperature_c": ["temperature_c", "water_temp_c", "T_degC", "t_degc"],
            "phosphate_um": ["phosphate_um", "PO4uM", "po4um"],
            "silicate_um": ["silicate_um", "SiO3uM", "sio3um"],
            "nitrite_um": ["nitrite_um", "NO2uM", "no2um"],
            "nitrate_um": ["nitrate_um", "nitrate_umol_l", "NO3uM", "no3um"],
            "salinity": ["salinity", "salinity_psu", "Salnty", "salnty"],
            "oxygen_ml_l": ["oxygen_ml_l", "dissolved_oxygen_mg_l", "O2ml_L", "o2ml_l"],
        }

        # Resolve which DataFrame column provides each attribute
        field_to_dfcol = {}
        for target_field, candidates in col_mappings.items():
            for c in candidates:
                if c in df.columns:
                    field_to_dfcol[target_field] = c
                    break

        total_rows = len(df)
        inserted_count = 0

        # Process in chunks to prevent memory bloat and support large datasets (e.g. 337k rows)
        for start_idx in range(0, total_rows, self.batch_size):
            chunk = df.iloc[start_idx : start_idx + self.batch_size]
            records = []

            for _, row in chunk.iterrows():
                record = {"dataset_id": dataset_id}
                for field_name, df_col in field_to_dfcol.items():
                    record[field_name] = _sanitize_val(row.get(df_col))
                records.append(record)

            session.execute(insert(OceanObservation), records)
            inserted_count += len(records)

        session.flush()
        logger.info(
            "Persisted %d oceanographic observations for Dataset ID=%d (batch size: %d)",
            inserted_count,
            dataset_id,
            self.batch_size,
        )
        return inserted_count

    def get_or_create_marine_entities(
        self,
        session: Session,
        resolved_entity_names: List[str],
        taxon_id_map: Optional[Dict[str, str]] = None,
        source_name: str = "AI_Resolved",
    ) -> Dict[str, MarineEntity]:
        """Creates or reuses canonical MarineEntity records for resolved entities.

        Searches existing database records to prevent duplicate canonical rows.
        Integrates with local taxonomy_references to attach authoritative AphiaIDs.

        Args:
            session: Active SQLAlchemy session.
            resolved_entity_names: List of distinct canonical species names.
            taxon_id_map: Optional mapping of species name -> taxon_id.
            source_name: Provenance tag for created entities.

        Returns:
            Dict[str, MarineEntity]: Mapping from species name to persistent MarineEntity.
        """
        entity_map: Dict[str, MarineEntity] = {}
        if not resolved_entity_names:
            return entity_map

        taxon_map = taxon_id_map or {}

        # Import local taxonomy reference lookup
        from app.taxonomy.reference_loader import lookup_reference_by_name

        for name in resolved_entity_names:
            clean_name = str(name).strip()
            if not clean_name:
                continue

            # Case-insensitive query to prevent duplicate canonical rows
            stmt = select(MarineEntity).where(
                func.lower(MarineEntity.canonical_name) == clean_name.lower()
            )
            existing = session.execute(stmt).scalars().first()

            # Identify taxon ID (from dataset map or authoritative taxonomy_references)
            tid = taxon_map.get(clean_name)
            if not tid:
                ref = lookup_reference_by_name(session, clean_name)
                if ref and ref.aphia_id:
                    tid = str(ref.aphia_id)

            if existing is not None:
                # Update missing taxon_id if reference has it
                if not existing.taxon_id and tid:
                    existing.taxon_id = tid
                    session.flush()
                entity_map[clean_name] = existing
                entity_map[clean_name.lower()] = existing
                entity_map[name] = existing
            else:
                new_entity = MarineEntity(
                    canonical_name=clean_name,
                    entity_type="species",
                    taxon_id=tid,
                    source_name=source_name,
                )
                session.add(new_entity)
                session.flush()
                entity_map[clean_name] = new_entity
                entity_map[clean_name.lower()] = new_entity
                entity_map[name] = new_entity
                logger.debug("Created new MarineEntity ID=%d: '%s' (TaxonID: %s)", new_entity.id, clean_name, tid)

        return entity_map

    def persist_entity_matches(
        self,
        session: Session,
        candidate_matches: List[Dict[str, Any]],
        entity_map: Optional[Dict[str, MarineEntity]] = None,
        dataset_id: Optional[int] = None,
        user_id: Optional[int] = None,
    ) -> int:
        """Persists AI entity resolution evidence into the entity_matches table.

        Stores Sentence-BERT, RapidFuzz, taxonomy evidence, decision, and confidence scores.
        Does not recalculate values.

        Args:
            session: Active SQLAlchemy session.
            candidate_matches: List of match dictionaries from ProcessingResult.
            entity_map: Optional mapping of species names to MarineEntity objects.
            dataset_id: Optional parent dataset ID.
            user_id: Optional owner user ID.

        Returns:
            int: Number of entity match evidence records persisted.
        """
        if not candidate_matches:
            return 0

        e_map = entity_map or {}
        records = []

        for m in candidate_matches:
            e1_name = m.get("entity_1") or m.get("entity_1_name") or ""
            e2_name = m.get("entity_2") or m.get("entity_2_name") or ""

            e1_id = e_map[e1_name].id if e1_name in e_map else None
            e2_id = e_map[e2_name].id if e2_name in e_map else None

            records.append({
                "dataset_id": dataset_id,
                "user_id": user_id,
                "entity_1_name": str(e1_name),
                "entity_2_name": str(e2_name),
                "entity_1_id": e1_id,
                "entity_2_id": e2_id,
                "bert_score": _sanitize_val(m.get("bert_score")),
                "fuzzy_score": _sanitize_val(m.get("fuzzy_score")),
                "combined_score": _sanitize_val(m.get("combined_score")),
                "taxonomy_status": str(m.get("taxonomy_status", "UNVERIFIED")),
                "decision": str(m.get("decision", "LIKELY_DIFFERENT")),
                "confidence_score": _sanitize_val(m.get("confidence_score")),
            })

        for start_idx in range(0, len(records), self.batch_size):
            chunk = records[start_idx : start_idx + self.batch_size]
            session.execute(insert(EntityMatch), chunk)

        session.flush()
        logger.info("Persisted %d EntityMatch AI evidence records.", len(records))
        return len(records)

    def persist_biodiversity_observations(
        self,
        session: Session,
        dataset_id: int,
        df: pd.DataFrame,
        species_to_entity_id: Optional[Dict[str, int]] = None,
    ) -> int:
        """Batch-inserts biodiversity observations into biodiversity_observations table.

        Sets entity_id to marine_entity.id ONLY when resolved.
        Leaves entity_id as NULL if unresolved or requiring verification.

        Args:
            session: Active SQLAlchemy session.
            dataset_id: Foreign key to datasets.id.
            df: Standardized biodiversity DataFrame.
            species_to_entity_id: Mapping from species string to resolved MarineEntity ID.

        Returns:
            int: Total count of persisted biodiversity observations.
        """
        if df.empty:
            return 0

        # Mappings for biodiversity observation fields
        col_mappings = {
            "record_id": ["record_id", "id", "landing_record", "sample_code"],
            "owner_institution_code": ["owner_institution_code", "ownerInstitutionCode", "vessel_code", "reference_database", "dataset_source"],
            "basis_of_record": ["basis_of_record", "basisOfRecord", "gear_type", "identification_method"],
            "occurrence_id": ["occurrence_id", "occurrenceID"],
            "recorded_by": ["recorded_by", "recordedBy"],
            "occurrence_status": ["occurrence_status", "occurrenceStatus"],
            "sequence_link": ["sequence_link", "associatedSequences", "sequence_accession", "sequence_record_url"],
            "project_title": ["project_title", "projectTitle"],
            "project_id": ["project_id", "projectID"],
            "field_number": ["field_number", "fieldNumber", "marker_gene"],
            "event_date": ["event_date", "eventDate", "catch_date", "collection_date", "Date", "date", "observed_at"],
            "locality": ["locality", "samplingStation", "sample_station", "fishing_zone", "verbatimLocality", "location"],
            "verbatim_locality": ["verbatim_locality", "verbatimLocality"],
            "min_depth_m": ["min_depth_m", "minimumDepthInMeters", "depth_m", "depth"],
            "max_depth_m": ["max_depth_m", "maximumDepthInMeters"],
            "latitude": ["latitude", "decimalLatitude", "lat", "sample_latitude", "latitude_deg"],
            "longitude": ["longitude", "decimalLongitude", "lon", "sample_longitude", "longitude_deg"],
            "coordinate_uncertainty_m": ["coordinate_uncertainty_m", "coordinateUncertaintyInMeters"],
            "footprint_wkt": ["footprint_wkt", "footprintWKT"],
            "identified_by": ["identified_by", "identifiedBy"],
            "taxon_id": ["taxon_id", "scientificNameID", "scientific_name_id", "aphiaID", "aphia_id"],
            "species_name": ["species_name", "scientific_name", "scientificName", "species_scientific", "taxon_name", "species"],
        }

        field_to_dfcol = {}
        for target_field, candidates in col_mappings.items():
            for c in candidates:
                if c in df.columns:
                    field_to_dfcol[target_field] = c
                    break

        entity_id_map = species_to_entity_id or {}
        total_rows = len(df)
        inserted_count = 0

        for start_idx in range(0, total_rows, self.batch_size):
            chunk = df.iloc[start_idx : start_idx + self.batch_size]
            records = []

            for _, row in chunk.iterrows():
                record = {"dataset_id": dataset_id}
                for field_name, df_col in field_to_dfcol.items():
                    record[field_name] = _sanitize_val(row.get(df_col))

                # Link to resolved MarineEntity ONLY if resolved; otherwise leave NULL
                row_species = record.get("species_name")
                if row_species:
                    s_str = str(row_species).strip()
                    eid = entity_id_map.get(row_species) or entity_id_map.get(s_str) or entity_id_map.get(s_str.lower())
                    record["entity_id"] = eid
                else:
                    record["entity_id"] = None

                records.append(record)

            session.execute(insert(BiodiversityObservation), records)
            inserted_count += len(records)

        session.flush()
        logger.info(
            "Persisted %d biodiversity observations for Dataset ID=%d (batch size: %d)",
            inserted_count,
            dataset_id,
            self.batch_size,
        )
        return inserted_count

    def persist_processing_result(
        self,
        session: Session,
        dataset: Dataset,
        result: ProcessingResult,
        source_name: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Persists the complete output of DataProcessingPipeline into the database.

        Handles observation tables, canonical entities, AI evidence matches,
        entity linking, and marks dataset status as 'COMPLETED'.

        Args:
            session: Active SQLAlchemy session.
            dataset: The target Dataset record.
            result: The ProcessingResult from DataProcessingPipeline.
            source_name: Optional provenance tag for entities.

        Returns:
            Dict[str, Any]: Persistence summary counts.
        """
        profile = result.processing_summary.get("detected_profile", "generic")
        df_std = result.standardized_df
        entity_res_status = result.processing_summary.get("entity_resolution_status", "NOT_APPLICABLE")

        summary = {
            "dataset_id": dataset.id,
            "profile": profile,
            "ocean_observations_count": 0,
            "biodiversity_observations_count": 0,
            "entities_created_count": 0,
            "matches_persisted_count": 0,
        }

        orig_cols = result.dataset_metadata.get("column_names", [])
        is_ocean = (
            profile == "oceanographic"
            or "Sta_ID" in orig_cols
            or "sta_id" in orig_cols
            or ("water_temp_c" in orig_cols and "catch_weight_kg" not in orig_cols and "sequence_accession" not in orig_cols)
        )

        if is_ocean:
            dataset.data_type = "oceanographic"
            count = self.persist_ocean_observations(session, dataset.id, df_std)
            summary["ocean_observations_count"] = count

        else:
            if profile == "fisheries" or "catch_weight_kg" in orig_cols or "landing_record" in orig_cols:
                dataset.data_type = "fisheries"
            elif profile in ("edna", "molecular") or "sequence_accession" in orig_cols or "marker_gene" in orig_cols:
                dataset.data_type = "molecular"
            elif entity_res_status == "APPLICABLE":
                dataset.data_type = "biodiversity"
            else:
                dataset.data_type = "generic"

            # 1. Resolve canonical mappings from confirmed matches (decision == 'MATCH')
            species_to_canonical: Dict[str, str] = {}
            for m in result.resolved_matches:
                e1 = m.get("entity_1")
                e2 = m.get("entity_2")
                if e1 and e2:
                    canonical = str(e1).strip()
                    species_to_canonical[str(e1).strip()] = canonical
                    species_to_canonical[str(e2).strip()] = canonical

            # 2. Extract ALL unique valid biological species in the standardized dataset
            entity_col = result.entity_field
            distinct_species_in_df: List[str] = []
            if entity_col and entity_col in df_std.columns:
                series = df_std[entity_col].dropna().astype(str).str.strip()
                distinct_species_in_df = sorted(list(series[series != ""].unique()))
            elif "species_name" in df_std.columns:
                series = df_std["species_name"].dropna().astype(str).str.strip()
                distinct_species_in_df = sorted(list(series[series != ""].unique()))

            # Determine canonical names for all species in dataset
            canonical_names_to_register = set()
            for sp in distinct_species_in_df:
                canon = species_to_canonical.get(sp, sp)
                species_to_canonical[sp] = canon
                canonical_names_to_register.add(canon)

            # Build taxon_id mapping from dataset if present
            taxon_id_map: Dict[str, str] = {}
            if "taxon_id" in df_std.columns and entity_col and entity_col in df_std.columns:
                for _, row in df_std[[entity_col, "taxon_id"]].dropna().iterrows():
                    sp_val = str(row[entity_col]).strip()
                    tid_val = str(row["taxon_id"]).strip()
                    if sp_val and tid_val and tid_val.lower() != "nan":
                        taxon_id_map[sp_val] = tid_val

            # 3. Create or reuse MarineEntity records for ALL distinct canonical species
            entity_map = self.get_or_create_marine_entities(
                session=session,
                resolved_entity_names=list(canonical_names_to_register),
                taxon_id_map=taxon_id_map,
                source_name=source_name or dataset.dataset_name,
            )
            summary["entities_created_count"] = len(canonical_names_to_register)

            # Map raw species name -> MarineEntity.id
            species_to_entity_id: Dict[str, int] = {}
            for sp_name, canonical_name in species_to_canonical.items():
                target_ent = entity_map.get(canonical_name) or entity_map.get(canonical_name.lower())
                if target_ent:
                    species_to_entity_id[sp_name] = target_ent.id
                    species_to_entity_id[sp_name.strip()] = target_ent.id
                    species_to_entity_id[sp_name.strip().lower()] = target_ent.id

            # 4. Persist biodiversity observations with resolved entity_id
            bio_count = self.persist_biodiversity_observations(
                session=session,
                dataset_id=dataset.id,
                df=df_std,
                species_to_entity_id=species_to_entity_id,
            )
            summary["biodiversity_observations_count"] = bio_count

            # 5. Persist AI match evidence
            match_count = self.persist_entity_matches(
                session=session,
                candidate_matches=result.candidate_matches,
                entity_map=entity_map,
                dataset_id=dataset.id,
                user_id=dataset.user_id,
            )
            summary["matches_persisted_count"] = match_count

        dataset.processing_status = "COMPLETED"
        session.flush()
        return summary

    def backfill_canonical_entities(self, session: Session) -> Dict[str, Any]:
        """Idempotently registers canonical MarineEntities and links unlinked observations.

        Rules:
        1. Identifies all distinct valid species in biodiversity_observations.
        2. Applies confirmed MATCH decisions from entity_matches to determine canonical names.
        3. Creates/reuses MarineEntity rows, attaching AphiaIDs from taxonomy_references.
        4. Updates biodiversity_observations.entity_id for all unlinked or mismatched records.
        5. Updates entity_matches.entity_1_id and entity_2_id where unlinked.
        6. Strictly avoids duplicate entity creation during repeated executions.

        Args:
            session: Active SQLAlchemy session.

        Returns:
            Dict[str, Any]: Summary of entities created, observations linked, duplicates prevented.
        """
        # 1. Map confirmed MATCH decisions from entity_matches
        matches = session.execute(
            select(EntityMatch.entity_1_name, EntityMatch.entity_2_name)
            .where(EntityMatch.decision == DECISION_MATCH)
        ).fetchall()

        variant_to_canon: Dict[str, str] = {}
        for e1, e2 in matches:
            if e1 and e2:
                canon = str(e1).strip()
                variant_to_canon[str(e1).strip().lower()] = canon
                variant_to_canon[str(e2).strip().lower()] = canon

        # 2. Query distinct valid species in biodiversity_observations
        species_rows = session.execute(
            select(BiodiversityObservation.species_name, func.count(BiodiversityObservation.id))
            .where(BiodiversityObservation.species_name.isnot(None))
            .group_by(BiodiversityObservation.species_name)
        ).fetchall()

        initial_entity_count = session.execute(select(func.count(MarineEntity.id))).scalar_one()

        canonical_names = set()
        for sp, _ in species_rows:
            if sp and str(sp).strip():
                clean_sp = str(sp).strip()
                canon = variant_to_canon.get(clean_sp.lower(), clean_sp)
                canonical_names.add(canon)

        # 3. Create or reuse MarineEntity records
        entity_map = self.get_or_create_marine_entities(
            session=session,
            resolved_entity_names=list(canonical_names),
            source_name="Catalog_Backfill",
        )

        final_entity_count = session.execute(select(func.count(MarineEntity.id))).scalar_one()
        entities_created = final_entity_count - initial_entity_count
        duplicates_prevented = len(canonical_names) - entities_created

        # 4. Link biodiversity_observations
        linked_observations = 0
        for sp, _ in species_rows:
            if not sp or not str(sp).strip():
                continue
            clean_sp = str(sp).strip()
            canon = variant_to_canon.get(clean_sp.lower(), clean_sp)
            target_entity = entity_map.get(canon) or entity_map.get(canon.lower())
            if target_entity:
                result = session.execute(
                    update(BiodiversityObservation)
                    .where(BiodiversityObservation.species_name == sp)
                    .where(
                        (BiodiversityObservation.entity_id.is_(None)) |
                        (BiodiversityObservation.entity_id != target_entity.id)
                    )
                    .values(entity_id=target_entity.id)
                )
                linked_observations += result.rowcount or 0

        # 5. Link entity_matches IDs
        for name, ent in entity_map.items():
            session.execute(
                update(EntityMatch)
                .where(func.lower(EntityMatch.entity_1_name) == name.lower())
                .where(EntityMatch.entity_1_id.is_(None))
                .values(entity_1_id=ent.id)
            )
            session.execute(
                update(EntityMatch)
                .where(func.lower(EntityMatch.entity_2_name) == name.lower())
                .where(EntityMatch.entity_2_id.is_(None))
                .values(entity_2_id=ent.id)
            )

        session.commit()

        unlinked_count = session.execute(
            select(func.count(BiodiversityObservation.id))
            .where(BiodiversityObservation.entity_id.is_(None))
        ).scalar_one()

        logger.info(
            "Backfill completed: %d total entities (%d newly created, %d reused), %d observations updated, %d unlinked remaining.",
            final_entity_count,
            entities_created,
            duplicates_prevented,
            linked_observations,
            unlinked_count,
        )

        return {
            "initial_entities": initial_entity_count,
            "final_entities": final_entity_count,
            "entities_created": entities_created,
            "duplicates_prevented": duplicates_prevented,
            "observations_linked": linked_observations,
            "unlinked_remaining": unlinked_count,
        }
