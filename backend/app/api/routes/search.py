"""Unified marine database search API routes.

Provides unified search endpoint (GET /search) across canonical marine entities
and biodiversity observations.
"""

from typing import Optional
from fastapi import APIRouter, Query, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.logging import setup_logger
from app.core.auth import get_current_user_optional
from app.db.session import get_db
from app.models.user import User
from app.schemas.search import SearchResponse
from app.services.marine_query_service import MarineQueryService, _total_pages

logger = setup_logger(__name__)

router = APIRouter()


def get_query_service() -> MarineQueryService:
    """Dependency provider for MarineQueryService."""
    return MarineQueryService()


@router.get(
    "",
    response_model=SearchResponse,
    summary="Unified search across marine entities and observations",
    description=(
        "Executes a case-insensitive database search across canonical marine entities, "
        "taxonomic identifiers, and biodiversity occurrence records."
    ),
)
async def search_marine_data(
    q: str = Query(..., min_length=1, description="Search query string (species, taxon ID, or locality)"),
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page (max 100)"),
    db: Session = Depends(get_db),
    current_user: Optional[User] = Depends(get_current_user_optional),
    query_service: MarineQueryService = Depends(get_query_service),
) -> SearchResponse:
    """Searches unified marine database for matching entities and observations."""
    clean_q = q.strip()
    if not clean_q:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail="Search query 'q' must not be empty.",
        )

    user_id = current_user.id if current_user else None

    results, total = query_service.unified_search(
        session=db,
        query=clean_q,
        page=page,
        page_size=page_size,
        user_id=user_id,
    )

    return SearchResponse(
        query=clean_q,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=_total_pages(total, page_size),
        results=results,
    )
