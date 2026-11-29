"""Cross-domain entity resolution and confidence scoring endpoints.

Note: Implementation of entity resolution is scheduled for subsequent stages.
"""

from fastapi import APIRouter, HTTPException, status
from app.schemas.entity import EntityResolutionRequest

router = APIRouter()


@router.post("/resolve", summary="Execute cross-domain entity resolution")
async def resolve_entities(payload: EntityResolutionRequest):
    """Endpoint stub for full entity resolution pipeline."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Entity resolution pipeline will be activated in subsequent stages.",
    )
