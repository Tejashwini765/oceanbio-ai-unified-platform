"""Marine query service for read, search, entity, match, and export operations.

Centralizes SQLAlchemy queries, pagination, aggregation, and streaming export,
ensuring thin route handlers and clean separation of concerns.
"""

import csv
import io
import math
from typing import Dict, List, Optional, Any, Tuple, Generator
from sqlalchemy import select, func, or_, and_, cast, String
from sqlalchemy.orm import Session

from app.core.logging import setup_logger
from app.models.dataset import Dataset
from app.models.ocean_observation import OceanObservation
from app.models.biodiversity_observation import BiodiversityObservation
from app.models.marine_entity import MarineEntity
from app.models.entity_match import EntityMatch
from app.models.taxonomy_reference import TaxonomyReference
from app.models.user import User
from app.models.verification_history import VerificationHistory

logger = setup_logger(__name__)


def _paginate_bounds(page: int, page_size: int) -> Tuple[int, int]:
    """Computes offset and limit from 1-indexed page and page_size."""
    safe_page = max(1, page)
    safe_page_size = max(1, min(page_size, 100))
    offset = (safe_page - 1) * safe_page_size
    return offset, safe_page_size


def _total_pages(total: int, page_size: int) -> int:
    """Computes total number of pages."""
    if total == 0:
        return 1
    return math.ceil(total / max(1, page_size))


class MarineQueryService:
    """Service handling read, search, entity, match, and data export operations."""

    # -------------------------------------------------------------------------
    # 1. Dataset Queries
    # -------------------------------------------------------------------------

    def list_datasets(
        self,
        session: Session,
        page: int = 1,
        page_size: int = 20,
        user_id: Optional[int] = None,
        is_admin: bool = False,
    ) -> Tuple[List[Dict[str, Any]], int]:
        """Lists uploaded datasets with pagination and user-scoping permissions."""
        offset, limit = _paginate_bounds(page, page_size)

        filters = []
        if user_id is not None:
            filters.append(Dataset.user_id == user_id)
        elif not is_admin:
            # Unauthenticated or unspecified user without admin role sees empty workspace
            return [], 0

        count_stmt = select(func.count(Dataset.id))
        if filters:
            count_stmt = count_stmt.where(and_(*filters))
        total = session.execute(count_stmt).scalar_one()

        stmt = select(Dataset).order_by(Dataset.id.desc())
        if filters:
            stmt = stmt.where(and_(*filters))
        stmt = stmt.offset(offset).limit(limit)
        datasets = session.execute(stmt).scalars().all()

        items = []
        for ds in datasets:
            items.append({
                "id": ds.id,
                "dataset_id": ds.id,
                "dataset_name": ds.dataset_name,
                "source": ds.source,
                "data_type": ds.data_type,
                "file_name": ds.file_name,
                "file_type": ds.file_type,
                "row_count": ds.row_count,
                "column_count": ds.column_count,
                "processing_status": ds.processing_status,
                "uploaded_at": ds.uploaded_at.isoformat() if ds.uploaded_at else None,
                "user_id": ds.user_id,
            })

        return items, total

    def get_dataset_detail(
        self,
        session: Session,
        dataset_id: int,
        user_id: Optional[int] = None,
    ) -> Optional[Dict[str, Any]]:
        """Retrieves detailed metadata and observation/resolution counts for a dataset with ownership check."""
        stmt = select(Dataset).where(Dataset.id == dataset_id)
        if user_id is not None:
            stmt = stmt.where(Dataset.user_id == user_id)
        dataset = session.execute(stmt).scalar_one_or_none()

        if dataset is None:
            return None

        # Oceanographic observations count
        ocean_count = session.execute(
            select(func.count(OceanObservation.id)).where(OceanObservation.dataset_id == dataset_id)
        ).scalar_one()

        # Biodiversity observations count
        bio_count = session.execute(
            select(func.count(BiodiversityObservation.id)).where(BiodiversityObservation.dataset_id == dataset_id)
        ).scalar_one()

        # Linked entities (resolved records)
        linked_count = session.execute(
            select(func.count(BiodiversityObservation.id)).where(
                BiodiversityObservation.dataset_id == dataset_id,
                BiodiversityObservation.entity_id.isnot(None),
            )
        ).scalar_one()

        # Unresolved observations
        unresolved_count = session.execute(
            select(func.count(BiodiversityObservation.id)).where(
                BiodiversityObservation.dataset_id == dataset_id,
                BiodiversityObservation.entity_id.is_(None),
            )
        ).scalar_one()

        return {
            "id": dataset.id,
            "dataset_id": dataset.id,
            "dataset_name": dataset.dataset_name,
            "source": dataset.source,
            "data_type": dataset.data_type,
            "file_name": dataset.file_name,
            "file_type": dataset.file_type,
            "row_count": dataset.row_count,
            "column_count": dataset.column_count,
            "processing_status": dataset.processing_status,
            "uploaded_at": dataset.uploaded_at.isoformat() if dataset.uploaded_at else None,
            "user_id": dataset.user_id,
            "oceanographic_observation_count": ocean_count,
            "biodiversity_observation_count": bio_count,
            "linked_entity_count": linked_count,
            "unresolved_observation_count": unresolved_count,
        }

    def get_dataset_observations(
        self,
        session: Session,
        dataset_id: int,
        page: int = 1,
        page_size: int = 20,
        observation_type: Optional[str] = None,
        user_id: Optional[int] = None,
    ) -> Optional[Tuple[str, List[Dict[str, Any]], int]]:
        """Retrieves paginated observations belonging to a dataset with ownership check."""
        stmt = select(Dataset).where(Dataset.id == dataset_id)
        if user_id is not None:
            stmt = stmt.where(Dataset.user_id == user_id)
        dataset = session.execute(stmt).scalar_one_or_none()

        if dataset is None:
            return None

        offset, limit = _paginate_bounds(page, page_size)

        # Determine effective observation profile
        if observation_type:
            effective_type = observation_type.lower()
        elif dataset.data_type == "oceanographic":
            effective_type = "oceanographic"
        else:
            # Check counts to detect presence of ocean vs bio observations
            ocean_has_rows = session.execute(
                select(func.count(OceanObservation.id)).where(OceanObservation.dataset_id == dataset_id)
            ).scalar_one() > 0
            effective_type = "oceanographic" if ocean_has_rows else "biodiversity"

        if effective_type == "oceanographic":
            total = session.execute(
                select(func.count(OceanObservation.id)).where(OceanObservation.dataset_id == dataset_id)
            ).scalar_one()

            stmt = (
                select(OceanObservation)
                .where(OceanObservation.dataset_id == dataset_id)
                .order_by(OceanObservation.id.asc())
                .offset(offset)
                .limit(limit)
            )
            rows = session.execute(stmt).scalars().all()

            items = []
            for r in rows:
                items.append({
                    "id": r.id,
                    "dataset_id": r.dataset_id,
                    "station_id": r.station_id,
                    "event_date": r.event_date,
                    "quarter": r.quarter,
                    "latitude": r.latitude,
                    "depth_m": r.depth_m,
                    "marine_zone": r.marine_zone,
                    "temperature_c": r.temperature_c,
                    "phosphate_um": r.phosphate_um,
                    "silicate_um": r.silicate_um,
                    "nitrite_um": r.nitrite_um,
                    "nitrate_um": r.nitrate_um,
                    "salinity": r.salinity,
                    "oxygen_ml_l": r.oxygen_ml_l,
                })

            return effective_type, items, total

        else:
            total = session.execute(
                select(func.count(BiodiversityObservation.id)).where(BiodiversityObservation.dataset_id == dataset_id)
            ).scalar_one()

            stmt = (
                select(BiodiversityObservation, MarineEntity.canonical_name)
                .outerjoin(MarineEntity, BiodiversityObservation.entity_id == MarineEntity.id)
                .where(BiodiversityObservation.dataset_id == dataset_id)
                .order_by(BiodiversityObservation.id.asc())
                .offset(offset)
                .limit(limit)
            )
            results = session.execute(stmt).all()

            items = []
            for obs, canonical_name in results:
                items.append({
                    "id": obs.id,
                    "dataset_id": obs.dataset_id,
                    "entity_id": obs.entity_id,
                    "canonical_name": canonical_name,
                    "record_id": obs.record_id,
                    "owner_institution_code": obs.owner_institution_code,
                    "basis_of_record": obs.basis_of_record,
                    "occurrence_id": obs.occurrence_id,
                    "recorded_by": obs.recorded_by,
                    "occurrence_status": obs.occurrence_status,
                    "sequence_link": obs.sequence_link,
                    "project_title": obs.project_title,
                    "project_id": obs.project_id,
                    "field_number": obs.field_number,
                    "event_date": obs.event_date,
                    "locality": obs.locality,
                    "verbatim_locality": obs.verbatim_locality,
                    "min_depth_m": obs.min_depth_m,
                    "max_depth_m": obs.max_depth_m,
                    "latitude": obs.latitude,
                    "longitude": obs.longitude,
                    "coordinate_uncertainty_m": obs.coordinate_uncertainty_m,
                    "footprint_wkt": obs.footprint_wkt,
                    "identified_by": obs.identified_by,
                    "taxon_id": obs.taxon_id,
                    "species_name": obs.species_name,
                })

            return effective_type, items, total

    # -------------------------------------------------------------------------
    # 2. Canonical Marine Entity Queries
    # -------------------------------------------------------------------------

    def list_entities(
        self,
        session: Session,
        page: int = 1,
        page_size: int = 20,
        search: Optional[str] = None,
        entity_type: Optional[str] = None,
        user_id: Optional[int] = None,
    ) -> Tuple[List[Dict[str, Any]], int]:
        """Lists canonical MarineEntity records with case-insensitive search and user-scoping."""
        offset, limit = _paginate_bounds(page, page_size)

        filters = []
        if search and search.strip():
            filters.append(MarineEntity.canonical_name.ilike(f"%{search.strip()}%"))
        if entity_type and entity_type.strip():
            filters.append(MarineEntity.entity_type == entity_type.strip())

        if user_id is not None:
            user_dataset_ids = list(session.execute(select(Dataset.id).where(Dataset.user_id == user_id)).scalars().all())
            if not user_dataset_ids:
                return [], 0

            stmt_count = (
                select(func.count(func.distinct(MarineEntity.id)))
                .join(BiodiversityObservation, MarineEntity.id == BiodiversityObservation.entity_id)
                .where(BiodiversityObservation.dataset_id.in_(user_dataset_ids))
            )
            if filters:
                stmt_count = stmt_count.where(*filters)
            total = session.execute(stmt_count).scalar_one()

            stmt = (
                select(MarineEntity)
                .distinct()
                .join(BiodiversityObservation, MarineEntity.id == BiodiversityObservation.entity_id)
                .where(BiodiversityObservation.dataset_id.in_(user_dataset_ids))
            )
            if filters:
                stmt = stmt.where(*filters)
            stmt = stmt.order_by(MarineEntity.id.asc()).offset(offset).limit(limit)
        else:
            stmt_count = select(func.count(MarineEntity.id))
            if filters:
                stmt_count = stmt_count.where(*filters)
            total = session.execute(stmt_count).scalar_one()

            stmt = select(MarineEntity)
            if filters:
                stmt = stmt.where(*filters)
            stmt = stmt.order_by(MarineEntity.id.asc()).offset(offset).limit(limit)

        entities = session.execute(stmt).scalars().all()

        items = []
        for e in entities:
            items.append({
                "id": e.id,
                "entity_id": e.id,
                "canonical_name": e.canonical_name,
                "entity_type": e.entity_type,
                "taxon_id": e.taxon_id,
                "source_name": e.source_name,
                "created_at": e.created_at.isoformat() if e.created_at else None,
                "updated_at": e.updated_at.isoformat() if e.updated_at else None,
            })

        return items, total

    def get_entity_detail(
        self,
        session: Session,
        entity_id: int,
        obs_page: int = 1,
        obs_page_size: int = 20,
        user_id: Optional[int] = None,
    ) -> Optional[Dict[str, Any]]:
        """Retrieves detailed information for a single canonical entity, including linked observations."""
        entity = session.execute(
            select(MarineEntity).where(MarineEntity.id == entity_id)
        ).scalar_one_or_none()

        if entity is None:
            return None

        user_dataset_ids = None
        if user_id is not None:
            user_dataset_ids = list(session.execute(select(Dataset.id).where(Dataset.user_id == user_id)).scalars().all())
            if not user_dataset_ids:
                return None

        # Linked observations count
        count_stmt = select(func.count(BiodiversityObservation.id)).where(BiodiversityObservation.entity_id == entity_id)
        if user_dataset_ids is not None:
            count_stmt = count_stmt.where(BiodiversityObservation.dataset_id.in_(user_dataset_ids))
        obs_total = session.execute(count_stmt).scalar_one()

        if user_id is not None and obs_total == 0:
            return None

        offset, limit = _paginate_bounds(obs_page, obs_page_size)

        stmt_obs = (
            select(BiodiversityObservation)
            .where(BiodiversityObservation.entity_id == entity_id)
        )
        if user_dataset_ids is not None:
            stmt_obs = stmt_obs.where(BiodiversityObservation.dataset_id.in_(user_dataset_ids))
        stmt_obs = stmt_obs.order_by(BiodiversityObservation.id.asc()).offset(offset).limit(limit)
        obs_records = session.execute(stmt_obs).scalars().all()

        obs_items = []
        for o in obs_records:
            obs_items.append({
                "id": o.id,
                "dataset_id": o.dataset_id,
                "record_id": o.record_id,
                "species_name": o.species_name,
                "taxon_id": o.taxon_id,
                "latitude": o.latitude,
                "longitude": o.longitude,
                "event_date": o.event_date,
                "locality": o.locality,
                "basis_of_record": o.basis_of_record,
            })

        return {
            "id": entity.id,
            "entity_id": entity.id,
            "canonical_name": entity.canonical_name,
            "entity_type": entity.entity_type,
            "taxon_id": entity.taxon_id,
            "source_name": entity.source_name,
            "created_at": entity.created_at.isoformat() if entity.created_at else None,
            "updated_at": entity.updated_at.isoformat() if entity.updated_at else None,
            "linked_observations_count": obs_total,
            "observations": {
                "total": obs_total,
                "page": obs_page,
                "page_size": limit,
                "total_pages": _total_pages(obs_total, limit),
                "items": obs_items,
            },
        }

    # -------------------------------------------------------------------------
    # 3. Entity Resolution Evidence Queries
    # -------------------------------------------------------------------------

    def list_matches(
        self,
        session: Session,
        page: int = 1,
        page_size: int = 20,
        decision: Optional[str] = None,
        taxonomy_status: Optional[str] = None,
        min_score: Optional[float] = None,
        search: Optional[str] = None,
        verification_status: Optional[str] = None,
        aphia_id: Optional[int] = None,
        dataset_id: Optional[int] = None,
        user_id: Optional[int] = None,
    ) -> Tuple[List[Dict[str, Any]], int]:
        """Lists persisted AI entity resolution evidence with multi-criteria filtering and user isolation."""
        offset, limit = _paginate_bounds(page, page_size)

        filters = []
        if user_id is not None:
            user_dataset_ids = list(session.execute(select(Dataset.id).where(Dataset.user_id == user_id)).scalars().all())
            match_scope = [EntityMatch.user_id == user_id]
            if user_dataset_ids:
                match_scope.append(EntityMatch.dataset_id.in_(user_dataset_ids))
            filters.append(or_(*match_scope))

        if decision and decision.strip():
            filters.append(EntityMatch.decision == decision.strip())
        if taxonomy_status and taxonomy_status.strip():
            filters.append(EntityMatch.taxonomy_status == taxonomy_status.strip())
        if min_score is not None:
            filters.append(EntityMatch.combined_score >= float(min_score))
        if search and search.strip():
            term = f"%{search.strip()}%"
            filters.append(or_(
                EntityMatch.entity_1_name.ilike(term),
                EntityMatch.entity_2_name.ilike(term),
            ))

        # Verification status filtering
        if verification_status and verification_status.strip():
            v_status = verification_status.strip().upper()
            if v_status in ("PENDING", "NEEDS_VERIFICATION", "PENDING_VERIFICATION"):
                filters.append(and_(
                    EntityMatch.decision == "NEEDS_TAXONOMY_VERIFICATION",
                    EntityMatch.researcher_decision.is_(None),
                ))
            elif v_status in ("CONFIRMED_MATCH", "CONFIRM_SAME_SPECIES"):
                filters.append(EntityMatch.researcher_decision == "CONFIRMED_MATCH")
            elif v_status in ("LIKELY_SAME", "LIKELY_SAME_CANDIDATE"):
                filters.append(EntityMatch.researcher_decision == "LIKELY_SAME")
            elif v_status in ("DIFFERENT_SPECIES", "CONFIRMED_DIFFERENT"):
                filters.append(EntityMatch.researcher_decision == "DIFFERENT_SPECIES")
            elif v_status in ("NEEDS_FURTHER_VERIFICATION", "UNRESOLVED"):
                filters.append(EntityMatch.researcher_decision == "NEEDS_FURTHER_VERIFICATION")
            elif v_status in ("AUTOMATED_MATCH", "AUTO_MATCH"):
                filters.append(and_(
                    EntityMatch.decision == "MATCH",
                    EntityMatch.researcher_decision.is_(None),
                ))

        # Filter by AphiaID
        if aphia_id is not None:
            target_aphia = int(aphia_id)
            matching_names = session.execute(
                select(TaxonomyReference.scientific_name).where(TaxonomyReference.aphia_id == target_aphia)
            ).scalars().all()
            if matching_names:
                name_filters = [
                    EntityMatch.entity_1_name.in_(matching_names),
                    EntityMatch.entity_2_name.in_(matching_names),
                ]
                filters.append(or_(*name_filters))
            else:
                # Also check if taxon_id contains string of target_aphia
                aphia_str = str(target_aphia)
                filters.append(or_(
                    EntityMatch.entity_1_name.ilike(f"%{aphia_str}%"),
                    EntityMatch.entity_2_name.ilike(f"%{aphia_str}%"),
                ))

        # Filter by Dataset ID
        if dataset_id is not None:
            dataset_species = session.execute(
                select(BiodiversityObservation.species_name)
                .where(BiodiversityObservation.dataset_id == int(dataset_id))
                .distinct()
            ).scalars().all()
            valid_species = [s for s in dataset_species if s]
            if valid_species:
                filters.append(or_(
                    EntityMatch.entity_1_name.in_(valid_species),
                    EntityMatch.entity_2_name.in_(valid_species),
                ))

        stmt_count = select(func.count(EntityMatch.id))
        if filters:
            stmt_count = stmt_count.where(*filters)
        total = session.execute(stmt_count).scalar_one()

        stmt = select(EntityMatch)
        if filters:
            stmt = stmt.where(*filters)
        stmt = stmt.order_by(EntityMatch.id.asc()).offset(offset).limit(limit)

        matches = session.execute(stmt).scalars().all()

        items = []
        for m in matches:
            items.append({
                "id": m.id,
                "match_id": m.id,
                "entity_1_name": m.entity_1_name,
                "entity_2_name": m.entity_2_name,
                "entity_1_id": m.entity_1_id,
                "entity_2_id": m.entity_2_id,
                "bert_score": m.bert_score,
                "fuzzy_score": m.fuzzy_score,
                "combined_score": m.combined_score,
                "taxonomy_status": m.taxonomy_status,
                "decision": m.decision,
                "confidence_score": m.confidence_score,
                "created_at": m.created_at.isoformat() if m.created_at else None,
                "researcher_decision": m.researcher_decision,
                "verified_by_user_id": m.verified_by_user_id,
                "verified_at": m.verified_at.isoformat() if m.verified_at else None,
                "researcher_notes": m.researcher_notes,
            })

        return items, total

    def get_match_detail(
        self,
        session: Session,
        match_id: int,
        user_id: Optional[int] = None,
    ) -> Optional[Dict[str, Any]]:
        """Retrieves all stored AI evidence for a single entity-resolution result with user isolation."""
        m = session.execute(
            select(EntityMatch).where(EntityMatch.id == match_id)
        ).scalar_one_or_none()

        if m is None:
            return None

        if user_id is not None:
            user_dataset_ids = list(session.execute(select(Dataset.id).where(Dataset.user_id == user_id)).scalars().all())
            if m.user_id != user_id and (m.dataset_id is None or m.dataset_id not in user_dataset_ids):
                return None

        return {
            "id": m.id,
            "match_id": m.id,
            "entity_1_name": m.entity_1_name,
            "entity_2_name": m.entity_2_name,
            "entity_1_id": m.entity_1_id,
            "entity_2_id": m.entity_2_id,
            "bert_score": m.bert_score,
            "fuzzy_score": m.fuzzy_score,
            "combined_score": m.combined_score,
            "taxonomy_status": m.taxonomy_status,
            "decision": m.decision,
            "confidence_score": m.confidence_score,
            "created_at": m.created_at.isoformat() if m.created_at else None,
            "researcher_decision": m.researcher_decision,
            "verified_by_user_id": m.verified_by_user_id,
            "verified_at": m.verified_at.isoformat() if m.verified_at else None,
            "researcher_notes": m.researcher_notes,
        }

    def _extract_aphia_id(
        self,
        session: Session,
        species_name: str,
        entity_id: Optional[int] = None,
    ) -> Optional[int]:
        """Looks up AphiaID for a species name from authoritative local references or entities."""
        clean = species_name.strip()
        ref = session.execute(
            select(TaxonomyReference).where(func.lower(TaxonomyReference.scientific_name) == clean.lower())
        ).scalars().first()
        if ref and ref.aphia_id:
            return int(ref.aphia_id)

        if entity_id:
            ent = session.execute(
                select(MarineEntity).where(MarineEntity.id == entity_id)
            ).scalar_one_or_none()
            if ent and ent.taxon_id:
                parts = str(ent.taxon_id).strip().split(":")
                candidate = parts[-1]
                if candidate.isdigit():
                    return int(candidate)

        obs = session.execute(
            select(BiodiversityObservation.taxon_id)
            .where(func.lower(BiodiversityObservation.species_name) == clean.lower())
            .where(BiodiversityObservation.taxon_id.isnot(None))
        ).scalars().first()
        if obs:
            parts = str(obs).strip().split(":")
            candidate = parts[-1]
            if candidate.isdigit():
                return int(candidate)

        return None

    def _extract_source_info(
        self,
        session: Session,
        species_name: str,
        entity_id: Optional[int] = None,
    ) -> Dict[str, Any]:
        """Extracts source dataset and occurrence metadata for an entity."""
        filters = [
            func.lower(BiodiversityObservation.species_name) == species_name.strip().lower()
        ]
        if entity_id:
            filters.append(BiodiversityObservation.entity_id == entity_id)

        obs = session.execute(
            select(BiodiversityObservation)
            .where(or_(*filters))
            .order_by(BiodiversityObservation.id.desc())
        ).scalars().first()

        if not obs:
            return {
                "dataset_name": "Unspecified Dataset",
                "dataset_id": None,
                "record_id": None,
                "source_scientific_name": species_name,
                "locality": None,
                "latitude": None,
                "longitude": None,
                "event_date": None,
                "basis_of_record": None,
                "recorded_by": None,
                "identified_by": None,
            }

        dataset = session.execute(
            select(Dataset).where(Dataset.id == obs.dataset_id)
        ).scalar_one_or_none()

        rec_id = obs.record_id or obs.occurrence_id or f"OBS-{obs.id}"
        locality = obs.locality or obs.verbatim_locality

        return {
            "dataset_name": dataset.dataset_name if dataset else f"Dataset #{obs.dataset_id}",
            "dataset_id": obs.dataset_id,
            "record_id": rec_id,
            "source_scientific_name": obs.species_name or species_name,
            "locality": locality,
            "latitude": obs.latitude,
            "longitude": obs.longitude,
            "event_date": obs.event_date,
            "basis_of_record": obs.basis_of_record,
            "recorded_by": obs.recorded_by,
            "identified_by": obs.identified_by,
        }

    def _extract_species_identity(
        self,
        session: Session,
        species_name: str,
        aphia_id: Optional[int],
    ) -> Dict[str, Any]:
        """Extracts species identity evidence according to authoritative records without fabrication."""
        normalized_name = " ".join(species_name.strip().split())
        ref = session.execute(
            select(TaxonomyReference).where(func.lower(TaxonomyReference.scientific_name) == species_name.strip().lower())
        ).scalars().first()

        accepted_name = ref.scientific_name if ref else None
        rank = "Species" if (ref or aphia_id) else "Unverified"
        authority = "World Register of Marine Species (WoRMS)" if (ref or aphia_id) else None

        return {
            "original_name": species_name,
            "normalized_name": normalized_name,
            "common_name": None,
            "aphia_id": aphia_id,
            "taxonomic_rank": rank,
            "accepted_name": accepted_name,
            "authority": authority,
            "identifier_status": "AVAILABLE" if aphia_id else "UNAVAILABLE",
        }

    def get_candidate_pair_evidence(
        self,
        session: Session,
        match_id: int,
        user_id: Optional[int] = None,
    ) -> Optional[Dict[str, Any]]:
        """Retrieves comprehensive dual-entity evidence for the researcher Inspect modal with user isolation."""
        m = session.execute(
            select(EntityMatch).where(EntityMatch.id == match_id)
        ).scalar_one_or_none()

        if m is None:
            return None

        if user_id is not None:
            user_dataset_ids = list(session.execute(select(Dataset.id).where(Dataset.user_id == user_id)).scalars().all())
            if m.user_id != user_id and (m.dataset_id is None or m.dataset_id not in user_dataset_ids):
                return None

        # Resolve AphiaIDs for both entities
        aphia_id_1 = self._extract_aphia_id(session, m.entity_1_name, m.entity_1_id)
        aphia_id_2 = self._extract_aphia_id(session, m.entity_2_name, m.entity_2_id)

        # Section A: Species Identity
        e1_identity = self._extract_species_identity(session, m.entity_1_name, aphia_id_1)
        e2_identity = self._extract_species_identity(session, m.entity_2_name, aphia_id_2)

        # Section B: Source Information
        e1_source = self._extract_source_info(session, m.entity_1_name, m.entity_1_id)
        e2_source = self._extract_source_info(session, m.entity_2_name, m.entity_2_id)

        # Section C: Matching Evidence
        b_score = m.bert_score or 0.0
        f_score = m.fuzzy_score or 0.0
        c_score = m.combined_score or 0.0
        matching_explanation = (
            f"Sentence-BERT semantic embedding cosine similarity of {b_score:.4f} (70% weight) combined with "
            f"RapidFuzz token distance of {f_score:.4f} (30% weight) yields a composite evidence score of {c_score:.4f}. "
            f"Automated resolution classified this candidate pair as {m.decision}."
        )

        matching_evidence = {
            "bert_score": m.bert_score,
            "fuzzy_score": m.fuzzy_score,
            "combined_score": m.combined_score,
            "bert_weight": 0.70,
            "fuzzy_weight": 0.30,
            "automated_decision": m.decision,
            "explanation": matching_explanation,
            "confidence_score": m.confidence_score,
            "score_disclaimer": (
                "Combined score is an empirical evidence metric combining Sentence-BERT semantic cosine similarity "
                "and RapidFuzz token distance. It is NOT a calibrated probability."
            ),
        }

        # Section D: Taxonomy Verification Evidence
        if aphia_id_1 and aphia_id_2:
            aphia_ids_identical = (aphia_id_1 == aphia_id_2)
            distinct_accepted_taxa = (aphia_id_1 != aphia_id_2)
            if aphia_ids_identical:
                synonym_relationship = "Identical registered taxon in WoRMS catalog"
                tax_explanation = (
                    f"Both candidate records resolve to identical AphiaID {aphia_id_1}. "
                    "Taxonomic concordance is confirmed by authoritative WoRMS reference data."
                )
            else:
                synonym_relationship = "Separate accepted taxa in WoRMS reference dataset"
                tax_explanation = (
                    f"Identifiers correspond to different registered taxa: AphiaID {aphia_id_1} vs AphiaID {aphia_id_2}. "
                    "While semantic similarity is elevated, distinct taxa are registered in the authoritative catalog. "
                    "Researcher verification is required before confirming whether this represents biological synonymy or distinct taxa."
                )
        else:
            aphia_ids_identical = None
            distinct_accepted_taxa = None
            synonym_relationship = "Authoritative relationship unverified (one or more taxonomic identifiers unavailable)"
            tax_explanation = (
                "Authoritative taxonomy identifier is unavailable for one or both records. "
                "The relationship could not be verified automatically against the registry. No synonymies have been fabricated."
            )

        taxonomy_evidence = {
            "aphia_id_1": aphia_id_1,
            "aphia_id_2": aphia_id_2,
            "aphia_ids_identical": aphia_ids_identical,
            "distinct_accepted_taxa": distinct_accepted_taxa,
            "synonym_relationship": synonym_relationship,
            "taxonomy_status": m.taxonomy_status or "UNVERIFIED",
            "explanation": tax_explanation,
            "reference_link_1": f"https://www.marinespecies.org/aphia.php?p=taxdetails&id={aphia_id_1}" if aphia_id_1 else None,
            "reference_link_2": f"https://www.marinespecies.org/aphia.php?p=taxdetails&id={aphia_id_2}" if aphia_id_2 else None,
            "verification_source": "World Register of Marine Species (WoRMS) & Reference Taxon Catalog",
        }

        # Reviewer User Info
        verified_by_name = None
        if m.verified_by_user_id:
            u = session.execute(
                select(User).where(User.id == m.verified_by_user_id)
            ).scalar_one_or_none()
            if u:
                verified_by_name = u.full_name or u.email

        # Section E: History
        history_stmt = (
            select(VerificationHistory)
            .where(VerificationHistory.match_id == match_id)
            .order_by(VerificationHistory.id.desc())
        )
        history_rows = session.execute(history_stmt).scalars().all()
        history_items = []
        for h in history_rows:
            history_items.append({
                "id": h.id,
                "match_id": h.match_id,
                "reviewer_id": h.reviewer_id,
                "reviewer_name": h.reviewer_name,
                "previous_decision": h.previous_decision,
                "decision": h.decision,
                "comments": h.comments,
                "created_at": h.created_at.isoformat() if h.created_at else None,
            })

        return {
            "match_id": m.id,
            "entity_1_name": m.entity_1_name,
            "entity_2_name": m.entity_2_name,
            "entity_1_id": m.entity_1_id,
            "entity_2_id": m.entity_2_id,
            "entity_1_identity": e1_identity,
            "entity_2_identity": e2_identity,
            "entity_1_source": e1_source,
            "entity_2_source": e2_source,
            "matching_evidence": matching_evidence,
            "taxonomy_evidence": taxonomy_evidence,
            "current_researcher_decision": m.researcher_decision,
            "researcher_notes": m.researcher_notes,
            "verified_at": m.verified_at.isoformat() if m.verified_at else None,
            "verified_by_user_id": m.verified_by_user_id,
            "verified_by_name": verified_by_name,
            "history": history_items,
        }

    def get_verification_stats(self, session: Session, user_id: Optional[int] = None) -> Dict[str, int]:
        """Computes summary metrics for the verification management interface scoped to user."""
        user_scope = []
        if user_id is not None:
            user_dataset_ids = list(session.execute(select(Dataset.id).where(Dataset.user_id == user_id)).scalars().all())
            match_scope = [EntityMatch.user_id == user_id]
            if user_dataset_ids:
                match_scope.append(EntityMatch.dataset_id.in_(user_dataset_ids))
            user_scope.append(or_(*match_scope))

        def _count(extra_cond=None):
            stmt = select(func.count(EntityMatch.id))
            conds = list(user_scope)
            if extra_cond is not None:
                conds.append(extra_cond)
            if conds:
                stmt = stmt.where(and_(*conds))
            return session.execute(stmt).scalar_one()

        total = _count()
        pending = _count(and_(EntityMatch.decision == "NEEDS_TAXONOMY_VERIFICATION", EntityMatch.researcher_decision.is_(None)))
        confirmed_matches = _count(EntityMatch.researcher_decision == "CONFIRMED_MATCH")
        confirmed_diff = _count(EntityMatch.researcher_decision == "DIFFERENT_SPECIES")
        likely_same = _count(EntityMatch.researcher_decision == "LIKELY_SAME")
        unresolved = _count(EntityMatch.researcher_decision == "NEEDS_FURTHER_VERIFICATION")
        auto_matches = _count(and_(EntityMatch.decision == "MATCH", EntityMatch.researcher_decision.is_(None)))

        return {
            "pending_verification": pending,
            "researcher_confirmed_matches": confirmed_matches,
            "researcher_confirmed_different": confirmed_diff,
            "likely_same_candidates": likely_same,
            "unresolved_cases": unresolved,
            "automated_matches": auto_matches,
            "total_candidates": total,
        }

    def get_match_history(self, session: Session, match_id: int, user_id: Optional[int] = None) -> List[Dict[str, Any]]:
        """Retrieves audit trail verification history for an entity match with ownership check."""
        if user_id is not None:
            m = session.execute(select(EntityMatch).where(EntityMatch.id == match_id)).scalar_one_or_none()
            if m is None:
                return []
            user_dataset_ids = list(session.execute(select(Dataset.id).where(Dataset.user_id == user_id)).scalars().all())
            if m.user_id != user_id and (m.dataset_id is None or m.dataset_id not in user_dataset_ids):
                return []

        stmt = (
            select(VerificationHistory)
            .where(VerificationHistory.match_id == match_id)
            .order_by(VerificationHistory.id.desc())
        )
        history_entries = session.execute(stmt).scalars().all()
        res = []
        for h in history_entries:
            res.append({
                "id": h.id,
                "match_id": h.match_id,
                "reviewer_id": h.reviewer_id,
                "reviewer_name": h.reviewer_name,
                "previous_decision": h.previous_decision,
                "decision": h.decision,
                "comments": h.comments,
                "created_at": h.created_at.isoformat() if h.created_at else None,
            })
        return res

    # -------------------------------------------------------------------------
    # 4. Unified Marine Database Search
    # -------------------------------------------------------------------------

    def unified_search(
        self,
        session: Session,
        query: str,
        page: int = 1,
        page_size: int = 20,
        user_id: Optional[int] = None,
    ) -> Tuple[List[Dict[str, Any]], int]:
        """Executes case-insensitive search across canonical entities, observations, and shared taxonomy references."""
        q = query.strip()
        if not q:
            return [], 0

        offset, limit = _paginate_bounds(page, page_size)
        term = f"%{q}%"
        results_dict: Dict[str, Dict[str, Any]] = {}

        user_dataset_ids = None
        if user_id is not None:
            user_dataset_ids = list(session.execute(select(Dataset.id).where(Dataset.user_id == user_id)).scalars().all())

        # Search MarineEntity records
        if user_id is None or user_dataset_ids:
            entity_stmt = select(MarineEntity)
            if user_dataset_ids:
                entity_stmt = (
                    entity_stmt.distinct()
                    .join(BiodiversityObservation, MarineEntity.id == BiodiversityObservation.entity_id)
                    .where(BiodiversityObservation.dataset_id.in_(user_dataset_ids))
                )
            entity_stmt = entity_stmt.where(or_(
                MarineEntity.canonical_name.ilike(term),
                MarineEntity.taxon_id.ilike(term),
            )).order_by(MarineEntity.id.asc())

            entity_matches = session.execute(entity_stmt).scalars().all()
            for e in entity_matches:
                key = f"entity_{e.id}"
                results_dict[key] = {
                    "entity_id": e.id,
                    "canonical_name": e.canonical_name,
                    "taxon_id": e.taxon_id,
                    "entity_type": e.entity_type,
                    "source_name": e.source_name,
                    "species_name": e.canonical_name,
                    "locality": None,
                }

        # Search BiodiversityObservations (species name, taxon_id, locality, record_id, occurrence_id, sequence accession)
        if user_id is None or user_dataset_ids:
            bio_stmt = (
                select(BiodiversityObservation, MarineEntity)
                .outerjoin(MarineEntity, BiodiversityObservation.entity_id == MarineEntity.id)
                .where(or_(
                    BiodiversityObservation.species_name.ilike(term),
                    BiodiversityObservation.taxon_id.ilike(term),
                    BiodiversityObservation.locality.ilike(term),
                    BiodiversityObservation.record_id.ilike(term),
                    BiodiversityObservation.occurrence_id.ilike(term),
                    BiodiversityObservation.sequence_link.ilike(term),
                ))
            )
            if user_dataset_ids:
                bio_stmt = bio_stmt.where(BiodiversityObservation.dataset_id.in_(user_dataset_ids))
            bio_stmt = bio_stmt.order_by(BiodiversityObservation.id.asc())
            bio_matches = session.execute(bio_stmt).all()

            for obs, entity in bio_matches:
                if entity:
                    key = f"entity_{entity.id}"
                    if key not in results_dict:
                        results_dict[key] = {
                            "entity_id": entity.id,
                            "canonical_name": entity.canonical_name,
                            "taxon_id": entity.taxon_id or obs.taxon_id,
                            "entity_type": entity.entity_type,
                            "source_name": entity.source_name,
                            "species_name": obs.species_name,
                            "locality": obs.locality,
                            "station_id": None,
                            "record_id": obs.record_id or obs.occurrence_id,
                            "sequence_link": obs.sequence_link,
                        }
                else:
                    key = f"obs_{obs.id}"
                    results_dict[key] = {
                        "entity_id": None,
                        "canonical_name": obs.species_name or "Unresolved Entity",
                        "taxon_id": obs.taxon_id,
                        "entity_type": "species",
                        "source_name": obs.owner_institution_code,
                        "species_name": obs.species_name,
                        "locality": obs.locality,
                        "station_id": None,
                        "record_id": obs.record_id or obs.occurrence_id,
                        "sequence_link": obs.sequence_link,
                    }

        # Search local TaxonomyReference records (by scientific_name or AphiaID) - shared reference dataset
        tax_stmt = (
            select(TaxonomyReference)
            .where(or_(
                TaxonomyReference.scientific_name.ilike(term),
                cast(TaxonomyReference.aphia_id, String).ilike(term),
            ))
            .order_by(TaxonomyReference.id.asc())
        )
        tax_matches = session.execute(tax_stmt).scalars().all()

        for ref in tax_matches:
            key = f"taxref_{ref.aphia_id}_{ref.scientific_name.lower()}"
            if key not in results_dict:
                results_dict[key] = {
                    "entity_id": None,
                    "canonical_name": ref.scientific_name,
                    "taxon_id": str(ref.aphia_id),
                    "entity_type": "taxonomy_reference",
                    "source_name": "WoRMS Taxonomy Reference",
                    "species_name": ref.scientific_name,
                    "locality": None,
                    "station_id": None,
                    "record_id": None,
                    "sequence_link": None,
                }

        # Search Oceanographic Stations (by station_id)
        if user_id is None or user_dataset_ids:
            ocean_stmt = (
                select(OceanObservation.station_id, func.avg(OceanObservation.latitude), func.avg(OceanObservation.temperature_c), func.count(OceanObservation.id))
                .where(OceanObservation.station_id.ilike(term))
            )
            if user_dataset_ids:
                ocean_stmt = ocean_stmt.where(OceanObservation.dataset_id.in_(user_dataset_ids))
            ocean_stmt = ocean_stmt.group_by(OceanObservation.station_id).limit(20)
            ocean_stations = session.execute(ocean_stmt).all()

            for st_id, avg_lat, avg_temp, obs_cnt in ocean_stations:
                if st_id:
                    key = f"station_{st_id}"
                    if key not in results_dict:
                        temp_str = f"{avg_temp:.1f}°C" if avg_temp is not None else "N/A"
                        lat_str = f"{avg_lat:.2f}°N" if avg_lat is not None else ""
                        results_dict[key] = {
                            "entity_id": None,
                            "canonical_name": f"Oceanographic Station {st_id}",
                            "taxon_id": None,
                            "entity_type": "oceanographic_station",
                            "source_name": f"Hydrographic Survey ({obs_cnt} readings, avg {temp_str})",
                            "species_name": None,
                            "locality": f"Station {st_id} {lat_str}".strip(),
                            "station_id": st_id,
                            "record_id": st_id,
                            "sequence_link": None,
                        }
                    results_dict[key] = {
                        "entity_id": None,
                        "canonical_name": f"Oceanographic Station {st_id}",
                        "taxon_id": None,
                        "entity_type": "oceanographic_station",
                        "source_name": f"Hydrographic Survey ({obs_cnt} readings, avg {temp_str})",
                        "species_name": None,
                        "locality": f"Station {st_id} {lat_str}".strip(),
                        "station_id": st_id,
                        "record_id": st_id,
                        "sequence_link": None,
                    }

        all_results = list(results_dict.values())
        total = len(all_results)
        paginated_results = all_results[offset : offset + limit]

        return paginated_results, total

    # -------------------------------------------------------------------------
    # 5. Data Export
    # -------------------------------------------------------------------------

    def export_dataset_csv(
        self,
        session: Session,
        dataset_id: int,
        user_id: Optional[int] = None,
    ) -> Optional[Tuple[str, Generator[str, None, None]]]:
        """Streams processed dataset records formatted as CSV without high RAM buffering."""
        stmt = select(Dataset).where(Dataset.id == dataset_id)
        if user_id is not None:
            stmt = stmt.where(Dataset.user_id == user_id)
        dataset = session.execute(stmt).scalar_one_or_none()

        if dataset is None:
            return None

        # Determine dataset observation type
        ocean_count = session.execute(
            select(func.count(OceanObservation.id)).where(OceanObservation.dataset_id == dataset_id)
        ).scalar_one()

        clean_slug = "".join(c if c.isalnum() or c in ("-", "_") else "_" for c in dataset.dataset_name)
        filename = f"{clean_slug}_export.csv"

        if ocean_count > 0 or dataset.data_type == "oceanographic":
            headers = [
                "station_id", "event_date", "quarter", "latitude", "depth_m",
                "marine_zone", "temperature_c", "phosphate_um", "silicate_um",
                "nitrite_um", "nitrate_um", "salinity", "oxygen_ml_l"
            ]

            def ocean_csv_generator() -> Generator[str, None, None]:
                out = io.StringIO()
                writer = csv.writer(out)
                writer.writerow(headers)
                yield out.getvalue()
                out.seek(0)
                out.truncate(0)

                chunk_size = 500
                offset = 0
                while True:
                    rows = session.execute(
                        select(OceanObservation)
                        .where(OceanObservation.dataset_id == dataset_id)
                        .order_by(OceanObservation.id.asc())
                        .offset(offset)
                        .limit(chunk_size)
                    ).scalars().all()

                    if not rows:
                        break

                    for r in rows:
                        writer.writerow([
                            r.station_id, r.event_date, r.quarter, r.latitude, r.depth_m,
                            r.marine_zone, r.temperature_c, r.phosphate_um, r.silicate_um,
                            r.nitrite_um, r.nitrate_um, r.salinity, r.oxygen_ml_l
                        ])

                    yield out.getvalue()
                    out.seek(0)
                    out.truncate(0)
                    offset += len(rows)

            return filename, ocean_csv_generator()

        else:
            headers = [
                "occurrence_id", "record_id", "species_name", "canonical_name",
                "entity_id", "taxon_id", "latitude", "longitude", "min_depth_m",
                "max_depth_m", "event_date", "locality", "basis_of_record",
                "owner_institution_code"
            ]

            def bio_csv_generator() -> Generator[str, None, None]:
                out = io.StringIO()
                writer = csv.writer(out)
                writer.writerow(headers)
                yield out.getvalue()
                out.seek(0)
                out.truncate(0)

                chunk_size = 500
                offset = 0
                while True:
                    results = session.execute(
                        select(BiodiversityObservation, MarineEntity.canonical_name)
                        .outerjoin(MarineEntity, BiodiversityObservation.entity_id == MarineEntity.id)
                        .where(BiodiversityObservation.dataset_id == dataset_id)
                        .order_by(BiodiversityObservation.id.asc())
                        .offset(offset)
                        .limit(chunk_size)
                    ).all()

                    if not results:
                        break

                    for obs, canonical_name in results:
                        writer.writerow([
                            obs.occurrence_id, obs.record_id, obs.species_name,
                            canonical_name, obs.entity_id, obs.taxon_id,
                            obs.latitude, obs.longitude, obs.min_depth_m,
                            obs.max_depth_m, obs.event_date, obs.locality,
                            obs.basis_of_record, obs.owner_institution_code
                        ])

                    yield out.getvalue()
                    out.seek(0)
                    out.truncate(0)
                    offset += len(results)

            return filename, bio_csv_generator()
