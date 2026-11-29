"""Spatial and temporal cross-domain integration API routes.

Connects biological species observations, fisheries catch reports, and eDNA metadata
with physical/chemical oceanographic sensor measurements using geographic distance
and temporal proximity.
"""

import math
from datetime import datetime
from typing import Optional, List, Dict, Any
from fastapi import APIRouter, Query, Depends, HTTPException, status
from fastapi.responses import StreamingResponse, JSONResponse
import io
import csv
from sqlalchemy import select, func, or_, and_
from sqlalchemy.orm import Session

from app.core.logging import setup_logger
from app.core.auth import get_current_user_optional
from app.db.session import get_db
from app.models.user import User
from app.models.biodiversity_observation import BiodiversityObservation
from app.models.ocean_observation import OceanObservation
from app.models.marine_entity import MarineEntity
from app.models.dataset import Dataset

def _total_pages(total: int, page_size: int) -> int:
    if total == 0:
        return 1
    return math.ceil(total / max(1, page_size))

logger = setup_logger(__name__)

router = APIRouter()


def haversine_distance_km(lat1: float, lon1: Optional[float], lat2: float, lon2: Optional[float]) -> float:
    """Calculates approximate geographic distance in kilometers between two points.
    
    If one or both longitudes are unavailable (e.g. historical CalCOFI latitude-only profiles),
    computes meridional latitude distance (1 deg lat approx 111.12 km).
    """
    if lon1 is None or lon2 is None:
        return abs(lat1 - lat2) * 111.12

    R = 6371.0  # Earth's radius in km
    phi1, phi2 = math.radians(lat1), math.radians(lat2)
    dphi = math.radians(lat2 - lat1)
    dlambda = math.radians(lon2 - lon1)

    a = math.sin(dphi / 2.0) ** 2 + math.cos(phi1) * math.cos(phi2) * math.sin(dlambda / 2.0) ** 2
    c = 2.0 * math.atan2(math.sqrt(a), math.sqrt(1.0 - a))
    return R * c


def parse_date(date_str: Optional[str]) -> Optional[datetime]:
    """Safely attempts to parse ISO/common marine date strings."""
    if not date_str or not isinstance(date_str, str):
        return None
    for fmt in ("%Y-%m-%d", "%Y-%m-%dT%H:%M:%S", "%Y/%m/%d", "%d-%m-%Y"):
        try:
            return datetime.strptime(date_str.strip()[:10], fmt)
        except ValueError:
            pass
    return None


@router.get(
    "/observations",
    summary="Get integrated biological and environmental observations",
    description=(
        "Retrieves biological specimen observations (occurrences, fisheries catches, eDNA) "
        "and resolves nearest spatial/temporal physical-chemical oceanographic parameters."
    ),
)
async def get_integrated_observations(
    species: Optional[str] = Query(None, description="Filter by species scientific or common name"),
    dataset_id: Optional[int] = Query(None, description="Filter by source dataset ID"),
    latitude: Optional[float] = Query(None, description="Center latitude for proximity search"),
    longitude: Optional[float] = Query(None, description="Center longitude for proximity search"),
    max_distance_km: float = Query(250.0, ge=1.0, le=2000.0, description="Maximum search radius in kilometers"),
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page"),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
) -> Dict[str, Any]:
    """Retrieves biological observations linked to environmental oceanographic readings with user isolation."""
    user_id = current_user.id if current_user else None
    user_dataset_ids = (
        list(db.execute(select(Dataset.id).where(Dataset.user_id == user_id)).scalars().all())
        if user_id is not None
        else []
    )

    if not user_dataset_ids:
        return {
            "query": {
                "species": species,
                "dataset_id": dataset_id,
                "max_distance_km": max_distance_km,
            },
            "total": 0,
            "page": page,
            "page_size": page_size,
            "total_pages": 1,
            "results": [],
        }

    # Build query for biological observations
    stmt = (
        select(BiodiversityObservation, MarineEntity.canonical_name, Dataset.dataset_name, Dataset.data_type)
        .outerjoin(MarineEntity, BiodiversityObservation.entity_id == MarineEntity.id)
        .join(Dataset, BiodiversityObservation.dataset_id == Dataset.id)
    )

    filters = [BiodiversityObservation.dataset_id.in_(user_dataset_ids)]
    if species and species.strip():
        term = f"%{species.strip()}%"
        filters.append(or_(
            BiodiversityObservation.species_name.ilike(term),
            MarineEntity.canonical_name.ilike(term),
        ))
    if dataset_id is not None:
        if dataset_id not in user_dataset_ids:
            return {
                "query": {
                    "species": species,
                    "dataset_id": dataset_id,
                    "max_distance_km": max_distance_km,
                },
                "total": 0,
                "page": page,
                "page_size": page_size,
                "total_pages": 1,
                "results": [],
            }
        filters.append(BiodiversityObservation.dataset_id == dataset_id)

    if filters:
        stmt = stmt.where(and_(*filters))

    # Get total count
    count_stmt = select(func.count(BiodiversityObservation.id))
    if filters:
        count_stmt = count_stmt.where(and_(*filters))
    total = db.execute(count_stmt).scalar_one()

    # Pagination
    offset = (page - 1) * page_size
    stmt = stmt.order_by(BiodiversityObservation.id.asc()).offset(offset).limit(page_size)
    bio_rows = db.execute(stmt).all()

    # Pre-fetch candidate oceanographic observations for proximity matching scoped to user
    ocean_candidates = db.execute(
        select(OceanObservation)
        .where(
            OceanObservation.dataset_id.in_(user_dataset_ids),
            OceanObservation.latitude.isnot(None),
        )
        .order_by(OceanObservation.id.asc())
        .limit(2000)
    ).scalars().all()

    results = []
    for obs, canonical_name, ds_name, ds_type in bio_rows:
        env_match = None
        min_dist = float("inf")
        nearest_ocean = None

        if obs.latitude is not None and ocean_candidates:
            # Find nearest oceanographic station/reading
            for oc in ocean_candidates:
                dist = haversine_distance_km(obs.latitude, obs.longitude, oc.latitude, oc.longitude)
                if dist < min_dist and dist <= max_distance_km:
                    min_dist = dist
                    nearest_ocean = oc

        if nearest_ocean is not None:
            # Calculate temporal proximity if dates available
            obs_dt = parse_date(obs.event_date)
            ocean_dt = parse_date(nearest_ocean.event_date)
            days_diff = abs((obs_dt - ocean_dt).days) if (obs_dt and ocean_dt) else None

            method = "geospatial_coordinates" if (obs.longitude and nearest_ocean.longitude) else "latitude_corridor_proximity"

            env_match = {
                "matched": True,
                "ocean_observation_id": nearest_ocean.id,
                "station_id": nearest_ocean.station_id,
                "latitude": nearest_ocean.latitude,
                "longitude": nearest_ocean.longitude,
                "distance_km": round(min_dist, 2),
                "temporal_difference_days": days_diff,
                "matching_method": method,
                "temperature_c": nearest_ocean.temperature_c,
                "salinity": nearest_ocean.salinity,
                "oxygen_ml_l": nearest_ocean.oxygen_ml_l,
                "depth_m": nearest_ocean.depth_m,
                "event_date": nearest_ocean.event_date,
            }
        else:
            env_match = {
                "matched": False,
                "note": "No oceanographic station within specified spatial radius.",
            }

        results.append({
            "observation_id": obs.id,
            "record_id": obs.record_id or obs.occurrence_id,
            "dataset_id": obs.dataset_id,
            "dataset_name": ds_name,
            "domain": ds_type or "biodiversity",
            "species_name": obs.species_name,
            "canonical_name": canonical_name or obs.species_name,
            "taxon_id": obs.taxon_id,
            "latitude": obs.latitude,
            "longitude": obs.longitude,
            "event_date": obs.event_date,
            "locality": obs.locality,
            "basis_of_record": obs.basis_of_record,
            "environmental_measurements": env_match,
        })

    return {
        "query": {
            "species": species,
            "dataset_id": dataset_id,
            "max_distance_km": max_distance_km,
        },
        "total": total,
        "page": page,
        "page_size": page_size,
        "total_pages": _total_pages(total, page_size),
        "results": results,
    }


@router.get(
    "/export",
    summary="Export integrated marine observations (CSV or JSON)",
    description="Streams integrated biological and physical oceanographic data in CSV or JSON format.",
)
async def export_integrated_data(
    species: Optional[str] = Query(None, description="Filter species name"),
    dataset_id: Optional[int] = Query(None, description="Filter dataset ID"),
    format: str = Query("csv", description="Export format: 'csv' or 'json'"),
    max_distance_km: float = Query(250.0, description="Proximity radius"),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
):
    """Exports integrated biological and oceanographic measurements with user isolation."""
    # Fetch first 1000 integrated observations
    data = await get_integrated_observations(
        species=species,
        dataset_id=dataset_id,
        max_distance_km=max_distance_km,
        page=1,
        page_size=1000,
        db=db,
        current_user=current_user,
    )

    items = data.get("results", [])

    if format.lower() == "json":
        return JSONResponse(
            content={
                "metadata": {
                    "exported_at": datetime.utcnow().isoformat(),
                    "total_records": len(items),
                    "query": data.get("query"),
                },
                "records": items,
            },
            headers={"Content-Disposition": 'attachment; filename="integrated_marine_data.json"'},
        )

    # Default: CSV streaming
    output = io.StringIO()
    writer = csv.writer(output)

    # Headers
    writer.writerow([
        "observation_id",
        "dataset_name",
        "domain",
        "species_name",
        "canonical_name",
        "taxon_id",
        "latitude",
        "longitude",
        "event_date",
        "locality",
        "env_matched",
        "env_station_id",
        "env_temperature_c",
        "env_salinity_psu",
        "env_oxygen_ml_l",
        "env_depth_m",
        "env_distance_km",
        "env_temporal_delta_days",
        "env_matching_method",
    ])

    for it in items:
        env = it.get("environmental_measurements", {})
        writer.writerow([
            it.get("observation_id"),
            it.get("dataset_name"),
            it.get("domain"),
            it.get("species_name"),
            it.get("canonical_name"),
            it.get("taxon_id"),
            it.get("latitude"),
            it.get("longitude"),
            it.get("event_date"),
            it.get("locality"),
            env.get("matched", False),
            env.get("station_id", ""),
            env.get("temperature_c", ""),
            env.get("salinity", ""),
            env.get("oxygen_ml_l", ""),
            env.get("depth_m", ""),
            env.get("distance_km", ""),
            env.get("temporal_difference_days", ""),
            env.get("matching_method", ""),
        ])

    csv_content = output.getvalue()
    return StreamingResponse(
        iter([csv_content]),
        media_type="text/csv",
        headers={"Content-Disposition": 'attachment; filename="integrated_marine_data.csv"'},
    )
