"""Analytics and dashboard aggregate statistics API routes.

Provides endpoints to:
- Compute verified database-wide aggregate metrics (GET /analytics/summary)
- Expose data quality and taxonomic linkage rates without client-side pagination truncation.
"""

from typing import Dict, Any, Optional
from fastapi import APIRouter, Depends
from sqlalchemy import select, func, or_
from sqlalchemy.orm import Session

from app.core.logging import setup_logger
from app.core.auth import get_current_user_optional
from app.db.session import get_db
from app.models.user import User
from app.models.dataset import Dataset
from app.models.biodiversity_observation import BiodiversityObservation
from app.models.ocean_observation import OceanObservation
from app.models.marine_entity import MarineEntity
from app.models.entity_match import EntityMatch
from app.models.taxonomy_reference import TaxonomyReference
from app.entity_resolution.resolver import (
    DECISION_MATCH,
    DECISION_NEEDS_VERIFICATION,
    DECISION_LIKELY_DIFFERENT,
)

logger = setup_logger(__name__)

router = APIRouter()


@router.get(
    "/summary",
    response_model=Dict[str, Any],
    summary="Get platform aggregate summary metrics",
    description="Returns accurate, dynamically calculated aggregate counts and data-quality indicators across all datasets.",
)
def get_analytics_summary(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
) -> Dict[str, Any]:
    """Calculates platform-wide aggregate counts directly using database aggregation queries with user isolation."""
    user_id = current_user.id if current_user else None
    user_dataset_ids = (
        list(db.execute(select(Dataset.id).where(Dataset.user_id == user_id)).scalars().all())
        if user_id is not None
        else []
    )

    # 6. Shared Taxonomy references are always available
    tax_ref_count = db.execute(select(func.count(TaxonomyReference.id))).scalar_one()
    unique_aphia_count = db.execute(
        select(func.count(func.distinct(TaxonomyReference.aphia_id)))
    ).scalar_one()

    # If the user has no datasets, return zero counts for user-scoped data
    if not user_dataset_ids:
        return {
            "total_datasets": 0,
            "total_source_observations": 0,
            "total_biodiversity_observations": 0,
            "total_oceanographic_observations": 0,
            "total_unique_canonical_marine_entities": 0,
            "total_entity_matches": 0,
            "confirmed_matches": 0,
            "likely_different_pairs": 0,
            "matches_requiring_taxonomy_verification": 0,
            "unlinked_biodiversity_observations": 0,
            "data_quality_statistics": {
                "biodiversity_linkage_rate_pct": 0.0,
                "taxonomy_reference_records": tax_ref_count,
                "unique_aphia_ids": unique_aphia_count,
                "taxonomic_coverage_pct": 0.0,
                "entities_with_aphia_id": 0,
            },
        }

    # 1. Dataset count
    total_datasets = len(user_dataset_ids)

    # 2. Observation counts
    total_bio_obs = db.execute(
        select(func.count(BiodiversityObservation.id)).where(BiodiversityObservation.dataset_id.in_(user_dataset_ids))
    ).scalar_one()
    total_ocean_obs = db.execute(
        select(func.count(OceanObservation.id)).where(OceanObservation.dataset_id.in_(user_dataset_ids))
    ).scalar_one()
    total_source_obs = total_bio_obs + total_ocean_obs

    # 3. Canonical marine entities associated with user's datasets
    total_canonical_entities = db.execute(
        select(func.count(func.distinct(BiodiversityObservation.entity_id))).where(
            BiodiversityObservation.dataset_id.in_(user_dataset_ids),
            BiodiversityObservation.entity_id.isnot(None),
        )
    ).scalar_one()

    # 4. Entity matches and decision counts
    match_scope = [EntityMatch.user_id == user_id, EntityMatch.dataset_id.in_(user_dataset_ids)]
    match_filter = or_(*match_scope)

    total_matches = db.execute(select(func.count(EntityMatch.id)).where(match_filter)).scalar_one()

    confirmed_matches = db.execute(
        select(func.count(EntityMatch.id)).where(match_filter, EntityMatch.decision == DECISION_MATCH)
    ).scalar_one()

    verify_required = db.execute(
        select(func.count(EntityMatch.id)).where(match_filter, EntityMatch.decision == DECISION_NEEDS_VERIFICATION)
    ).scalar_one()

    likely_different = db.execute(
        select(func.count(EntityMatch.id)).where(match_filter, EntityMatch.decision == DECISION_LIKELY_DIFFERENT)
    ).scalar_one()

    # 5. Linkage and data quality
    unlinked_bio_obs = db.execute(
        select(func.count(BiodiversityObservation.id)).where(
            BiodiversityObservation.dataset_id.in_(user_dataset_ids),
            BiodiversityObservation.entity_id.is_(None),
        )
    ).scalar_one()

    linked_bio_obs = total_bio_obs - unlinked_bio_obs
    linkage_rate = round((linked_bio_obs / total_bio_obs * 100.0), 2) if total_bio_obs > 0 else 0.0

    # Entities with verified AphiaID
    entities_with_aphia = db.execute(
        select(func.count(func.distinct(MarineEntity.id)))
        .join(BiodiversityObservation, MarineEntity.id == BiodiversityObservation.entity_id)
        .where(
            BiodiversityObservation.dataset_id.in_(user_dataset_ids),
            MarineEntity.taxon_id.isnot(None),
        )
    ).scalar_one()
    taxonomic_coverage = (
        round((entities_with_aphia / total_canonical_entities * 100.0), 2)
        if total_canonical_entities > 0
        else 0.0
    )

    return {
        "total_datasets": total_datasets,
        "total_source_observations": total_source_obs,
        "total_biodiversity_observations": total_bio_obs,
        "total_oceanographic_observations": total_ocean_obs,
        "total_unique_canonical_marine_entities": total_canonical_entities,
        "total_entity_matches": total_matches,
        "confirmed_matches": confirmed_matches,
        "likely_different_pairs": likely_different,
        "matches_requiring_taxonomy_verification": verify_required,
        "unlinked_biodiversity_observations": unlinked_bio_obs,
        "data_quality_statistics": {
            "biodiversity_linkage_rate_pct": linkage_rate,
            "taxonomy_reference_records": tax_ref_count,
            "unique_aphia_ids": unique_aphia_count,
            "taxonomic_coverage_pct": taxonomic_coverage,
            "entities_with_aphia_id": entities_with_aphia,
        },
    }


@router.get(
    "/distributions",
    summary="Get domain-specific scientific distribution metrics",
    description="Calculates temperature, salinity, depth, oxygen, fisheries abundance, and GIS coordinates.",
)
def get_analytics_distributions(
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
) -> Dict[str, Any]:
    """Calculates scientific distributions for Oceanographic, Fisheries, and Biodiversity domains with user isolation."""
    user_id = current_user.id if current_user else None
    user_dataset_ids = (
        list(db.execute(select(Dataset.id).where(Dataset.user_id == user_id)).scalars().all())
        if user_id is not None
        else []
    )

    if not user_dataset_ids:
        return {
            "oceanographic": {
                "temperature_distribution": [
                    {"range": "< 10°C", "count": 0},
                    {"range": "10 - 15°C", "count": 0},
                    {"range": "15 - 20°C", "count": 0},
                    {"range": "20 - 25°C", "count": 0},
                    {"range": ">= 25°C", "count": 0},
                ],
                "salinity_distribution": [
                    {"range": "< 33.0 PSU", "count": 0},
                    {"range": "33.0 - 33.5 PSU", "count": 0},
                    {"range": "33.5 - 34.0 PSU", "count": 0},
                    {"range": "34.0 - 34.5 PSU", "count": 0},
                    {"range": ">= 34.5 PSU", "count": 0},
                ],
                "depth_profiles": [
                    {"bracket": "Surface (0-50m)", "count": 0, "avg_temp_c": None, "avg_oxygen_ml_l": None, "avg_salinity": None},
                    {"bracket": "Epipelagic (50-200m)", "count": 0, "avg_temp_c": None, "avg_oxygen_ml_l": None, "avg_salinity": None},
                    {"bracket": "Mesopelagic (200-500m)", "count": 0, "avg_temp_c": None, "avg_oxygen_ml_l": None, "avg_salinity": None},
                    {"bracket": "Bathypelagic (>500m)", "count": 0, "avg_temp_c": None, "avg_oxygen_ml_l": None, "avg_salinity": None},
                ],
                "oxygen_trends": [
                    {"range": "< 2.0 ml/L (Hypoxic)", "count": 0},
                    {"range": "2.0 - 4.0 ml/L", "count": 0},
                    {"range": "4.0 - 6.0 ml/L", "count": 0},
                    {"range": ">= 6.0 ml/L (Well-Oxygenated)", "count": 0},
                ],
            },
            "fisheries_biodiversity": {
                "top_species": [],
                "top_localities": [],
            },
            "gis_points": [],
        }

    # 1. Oceanographic: Temperature Distribution
    temp_bins = [
        {"range": "< 10°C", "count": db.execute(select(func.count(OceanObservation.id)).where(OceanObservation.dataset_id.in_(user_dataset_ids), OceanObservation.temperature_c < 10.0)).scalar_one()},
        {"range": "10 - 15°C", "count": db.execute(select(func.count(OceanObservation.id)).where(OceanObservation.dataset_id.in_(user_dataset_ids), OceanObservation.temperature_c >= 10.0, OceanObservation.temperature_c < 15.0)).scalar_one()},
        {"range": "15 - 20°C", "count": db.execute(select(func.count(OceanObservation.id)).where(OceanObservation.dataset_id.in_(user_dataset_ids), OceanObservation.temperature_c >= 15.0, OceanObservation.temperature_c < 20.0)).scalar_one()},
        {"range": "20 - 25°C", "count": db.execute(select(func.count(OceanObservation.id)).where(OceanObservation.dataset_id.in_(user_dataset_ids), OceanObservation.temperature_c >= 20.0, OceanObservation.temperature_c < 25.0)).scalar_one()},
        {"range": ">= 25°C", "count": db.execute(select(func.count(OceanObservation.id)).where(OceanObservation.dataset_id.in_(user_dataset_ids), OceanObservation.temperature_c >= 25.0)).scalar_one()},
    ]

    # Salinity Distribution
    sal_bins = [
        {"range": "< 33.0 PSU", "count": db.execute(select(func.count(OceanObservation.id)).where(OceanObservation.dataset_id.in_(user_dataset_ids), OceanObservation.salinity < 33.0)).scalar_one()},
        {"range": "33.0 - 33.5 PSU", "count": db.execute(select(func.count(OceanObservation.id)).where(OceanObservation.dataset_id.in_(user_dataset_ids), OceanObservation.salinity >= 33.0, OceanObservation.salinity < 33.5)).scalar_one()},
        {"range": "33.5 - 34.0 PSU", "count": db.execute(select(func.count(OceanObservation.id)).where(OceanObservation.dataset_id.in_(user_dataset_ids), OceanObservation.salinity >= 33.5, OceanObservation.salinity < 34.0)).scalar_one()},
        {"range": "34.0 - 34.5 PSU", "count": db.execute(select(func.count(OceanObservation.id)).where(OceanObservation.dataset_id.in_(user_dataset_ids), OceanObservation.salinity >= 34.0, OceanObservation.salinity < 34.5)).scalar_one()},
        {"range": ">= 34.5 PSU", "count": db.execute(select(func.count(OceanObservation.id)).where(OceanObservation.dataset_id.in_(user_dataset_ids), OceanObservation.salinity >= 34.5)).scalar_one()},
    ]

    # Depth profiles (mean temp and mean oxygen by depth bracket)
    depth_brackets = [
        {"bracket": "Surface (0-50m)", "min": 0, "max": 50},
        {"bracket": "Epipelagic (50-200m)", "min": 50, "max": 200},
        {"bracket": "Mesopelagic (200-500m)", "min": 200, "max": 500},
        {"bracket": "Bathypelagic (>500m)", "min": 500, "max": 10000},
    ]
    depth_profiles = []
    for d in depth_brackets:
        res = db.execute(
            select(
                func.count(OceanObservation.id),
                func.avg(OceanObservation.temperature_c),
                func.avg(OceanObservation.oxygen_ml_l),
                func.avg(OceanObservation.salinity),
            ).where(
                OceanObservation.dataset_id.in_(user_dataset_ids),
                OceanObservation.depth_m >= d["min"],
                OceanObservation.depth_m < d["max"],
            )
        ).first()
        cnt, avg_t, avg_o, avg_s = res
        depth_profiles.append({
            "bracket": d["bracket"],
            "count": cnt or 0,
            "avg_temp_c": round(avg_t, 2) if avg_t is not None else None,
            "avg_oxygen_ml_l": round(avg_o, 2) if avg_o is not None else None,
            "avg_salinity": round(avg_s, 2) if avg_s is not None else None,
        })

    # Dissolved Oxygen trends
    oxygen_bins = [
        {"range": "< 2.0 ml/L (Hypoxic)", "count": db.execute(select(func.count(OceanObservation.id)).where(OceanObservation.dataset_id.in_(user_dataset_ids), OceanObservation.oxygen_ml_l < 2.0)).scalar_one()},
        {"range": "2.0 - 4.0 ml/L", "count": db.execute(select(func.count(OceanObservation.id)).where(OceanObservation.dataset_id.in_(user_dataset_ids), OceanObservation.oxygen_ml_l >= 2.0, OceanObservation.oxygen_ml_l < 4.0)).scalar_one()},
        {"range": "4.0 - 6.0 ml/L", "count": db.execute(select(func.count(OceanObservation.id)).where(OceanObservation.dataset_id.in_(user_dataset_ids), OceanObservation.oxygen_ml_l >= 4.0, OceanObservation.oxygen_ml_l < 6.0)).scalar_one()},
        {"range": ">= 6.0 ml/L (Well-Oxygenated)", "count": db.execute(select(func.count(OceanObservation.id)).where(OceanObservation.dataset_id.in_(user_dataset_ids), OceanObservation.oxygen_ml_l >= 6.0)).scalar_one()},
    ]

    # 2. Fisheries & Biodiversity: Species Abundance & Top Species
    top_species_rows = db.execute(
        select(BiodiversityObservation.species_name, func.count(BiodiversityObservation.id))
        .where(BiodiversityObservation.dataset_id.in_(user_dataset_ids), BiodiversityObservation.species_name.isnot(None))
        .group_by(BiodiversityObservation.species_name)
        .order_by(func.count(BiodiversityObservation.id).desc())
        .limit(10)
    ).fetchall()
    top_species = [{"species": r[0], "count": r[1]} for r in top_species_rows]

    # Top localities
    locality_rows = db.execute(
        select(BiodiversityObservation.locality, func.count(BiodiversityObservation.id))
        .where(BiodiversityObservation.dataset_id.in_(user_dataset_ids), BiodiversityObservation.locality.isnot(None))
        .group_by(BiodiversityObservation.locality)
        .order_by(func.count(BiodiversityObservation.id).desc())
        .limit(8)
    ).fetchall()
    top_localities = [{"locality": r[0], "count": r[1]} for r in locality_rows]

    # 3. GIS Map Coordinates Sample (both biological and oceanographic points)
    bio_coords_rows = db.execute(
        select(
            BiodiversityObservation.id,
            BiodiversityObservation.species_name,
            BiodiversityObservation.latitude,
            BiodiversityObservation.longitude,
            BiodiversityObservation.locality,
            Dataset.data_type,
            Dataset.dataset_name,
        )
        .join(Dataset, BiodiversityObservation.dataset_id == Dataset.id)
        .where(
            BiodiversityObservation.dataset_id.in_(user_dataset_ids),
            BiodiversityObservation.latitude.isnot(None),
            BiodiversityObservation.longitude.isnot(None),
        )
        .limit(150)
    ).fetchall()

    gis_points = []
    for r in bio_coords_rows:
        gis_points.append({
            "id": r[0],
            "label": r[1] or "Marine specimen",
            "lat": r[2],
            "lng": r[3],
            "locality": r[4] or "Marine station",
            "domain": r[5] or "biodiversity",
            "dataset": r[6],
            "type": "specimen",
        })

    # Add sample oceanographic stations
    ocean_coords_rows = db.execute(
        select(
            OceanObservation.station_id,
            OceanObservation.latitude,
            OceanObservation.longitude,
            func.avg(OceanObservation.temperature_c),
            func.avg(OceanObservation.salinity),
            func.count(OceanObservation.id),
        )
        .where(
            OceanObservation.dataset_id.in_(user_dataset_ids),
            OceanObservation.latitude.isnot(None),
        )
        .group_by(OceanObservation.station_id)
        .limit(80)
    ).fetchall()

    for r in ocean_coords_rows:
        st_id, lat, lon, avg_t, avg_s, cnt = r
        effective_lon = lon if lon is not None else -118.5
        gis_points.append({
            "id": f"ocean_{st_id}",
            "label": f"Station {st_id}",
            "lat": lat,
            "lng": effective_lon,
            "locality": f"Station {st_id} ({cnt} readings, {avg_t:.1f}°C, {avg_s:.1f} PSU)",
            "domain": "oceanographic",
            "dataset": "Hydrographic Survey",
            "type": "station",
        })

    return {
        "oceanographic": {
            "temperature_distribution": temp_bins,
            "salinity_distribution": sal_bins,
            "depth_profiles": depth_profiles,
            "oxygen_trends": oxygen_bins,
        },
        "fisheries_biodiversity": {
            "top_species": top_species,
            "top_localities": top_localities,
        },
        "gis_points": gis_points,
    }
