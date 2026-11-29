"""Canonical marine entity API routes.

Provides endpoints to:
- List canonical marine entities with case-insensitive search and type filters (GET /entities)
- Retrieve detailed information and linked observations for one entity (GET /entities/{id})
"""

from typing import Optional
from fastapi import APIRouter, Query, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.logging import setup_logger
from app.core.auth import get_current_user_optional
from app.models.user import User
from app.db.session import get_db
from app.schemas.entity import (
    MarineEntityListResponse,
    MarineEntityDetailResponse,
)
from app.services.marine_query_service import MarineQueryService, _total_pages

logger = setup_logger(__name__)

router = APIRouter()


def get_query_service() -> MarineQueryService:
    """Dependency provider for MarineQueryService."""
    return MarineQueryService()


@router.get(
    "",
    response_model=MarineEntityListResponse,
    summary="List canonical marine entities",
    description="Returns a paginated list of canonical marine entities with optional case-insensitive name search and entity type filtering.",
)
async def list_entities(
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page (max 100)"),
    search: Optional[str] = Query(None, description="Case-insensitive search on canonical species/entity name"),
    entity_type: Optional[str] = Query(None, description="Optional entity_type filter (e.g. 'species')"),
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
    query_service: MarineQueryService = Depends(get_query_service),
) -> MarineEntityListResponse:
    """Returns paginated collection of canonical marine entities scoped to user's datasets."""
    user_id = current_user.id if current_user else None
    items, total = query_service.list_entities(
        session=db,
        page=page,
        page_size=page_size,
        search=search,
        entity_type=entity_type,
        user_id=user_id,
    )
    return MarineEntityListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=_total_pages(total, page_size),
    )


@router.get(
    "/{entity_id}",
    response_model=MarineEntityDetailResponse,
    summary="Get canonical marine entity details",
    description="Returns detailed information for a specific canonical marine entity, including linked biodiversity observations.",
)
async def get_entity(
    entity_id: int,
    page: int = Query(1, ge=1, description="Page number for linked observations"),
    page_size: int = Query(20, ge=1, le=100, description="Observations per page"),
    current_user: Optional[User] = Depends(get_current_user_optional),
    db: Session = Depends(get_db),
    query_service: MarineQueryService = Depends(get_query_service),
) -> MarineEntityDetailResponse:
    """Returns detailed information for a specific canonical entity ID."""
    user_id = current_user.id if current_user else None
    detail = query_service.get_entity_detail(
        session=db,
        entity_id=entity_id,
        obs_page=page,
        obs_page_size=page_size,
        user_id=user_id,
    )
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Marine entity with ID {entity_id} not found.",
        )
    return MarineEntityDetailResponse(**detail)
