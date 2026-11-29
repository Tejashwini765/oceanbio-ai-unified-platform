"""Taxonomy verification endpoints integrating World Register of Marine Species (WoRMS).

Note: Implementation of WoRMS API integration is scheduled for Stage 2.
"""

from fastapi import APIRouter, HTTPException, status
from app.schemas.entity import TaxonomyVerificationRequest

router = APIRouter()


@router.post("/verify", summary="Verify species name against WoRMS registry")
async def verify_species(payload: TaxonomyVerificationRequest):
    """Endpoint stub for WoRMS species verification."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="WoRMS taxonomy registry verification will be activated in Stage 2.",
    )
