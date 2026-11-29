"""Matching endpoints (Cosine similarity and fuzzy matching).

Note: Implementation of AI algorithms is scheduled for Stage 2.
"""

from fastapi import APIRouter, HTTPException, status

router = APIRouter()


@router.post("/similarity", summary="Compute vector cosine similarity")
async def compute_similarity():
    """Endpoint stub for Sentence-BERT cosine similarity matching."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Vector cosine similarity matching will be activated in Stage 2.",
    )


@router.post("/fuzzy", summary="Compute fuzzy string matching")
async def compute_fuzzy():
    """Endpoint stub for RapidFuzz string matching."""
    raise HTTPException(
        status_code=status.HTTP_501_NOT_IMPLEMENTED,
        detail="Fuzzy string matching algorithm will be activated in Stage 2.",
    )
