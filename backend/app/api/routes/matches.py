"""Entity match resolution evidence API routes and Human-in-the-Loop verification endpoints.

Provides endpoints to:
- List and filter persisted AI entity-resolution evidence (GET /matches)
- Retrieve workflow counts for verification interface (GET /matches/stats/verification)
- Inspect multi-criteria evidence for a single match (GET /matches/{id})
- Retrieve comprehensive dual-entity evidence for verification panel (GET /matches/{id}/evidence)
- Submit researcher verification decisions (POST /matches/{id}/verify)
- Retrieve historical audit trail for a match (GET /matches/{id}/history)
"""

from typing import Optional, List
from fastapi import APIRouter, Query, Depends, HTTPException, status
from sqlalchemy.orm import Session

from app.core.logging import setup_logger
from app.core.auth import get_current_user
from app.db.session import get_db
from app.models.user import User
from app.schemas.match import (
    EntityMatchListResponse,
    EntityMatchDetailResponse,
    CandidatePairEvidenceResponse,
    VerificationRequest,
    VerificationResponse,
    VerificationStatsResponse,
    VerificationHistoryItem,
)
from app.services.marine_query_service import MarineQueryService, _total_pages
from app.services.taxonomic_verification_service import TaxonomicVerificationService

logger = setup_logger(__name__)

router = APIRouter()


def get_query_service() -> MarineQueryService:
    """Dependency provider for MarineQueryService."""
    return MarineQueryService()


def get_verification_service() -> TaxonomicVerificationService:
    """Dependency provider for TaxonomicVerificationService."""
    return TaxonomicVerificationService()


@router.get(
    "",
    response_model=EntityMatchListResponse,
    summary="List entity resolution match evidence",
    description=(
        "Returns a paginated list of persisted pairwise AI entity resolution records, "
        "exposing Sentence-BERT similarity, RapidFuzz score, WoRMS taxonomy verification, "
        "decision classification, researcher verification status, and confidence evidence scores."
    ),
)
async def list_matches(
    page: int = Query(1, ge=1, description="Page number (1-indexed)"),
    page_size: int = Query(20, ge=1, le=100, description="Items per page (max 100)"),
    decision: Optional[str] = Query(None, description="Filter by automated decision ('MATCH', 'NEEDS_TAXONOMY_VERIFICATION', 'LIKELY_DIFFERENT')"),
    taxonomy_status: Optional[str] = Query(None, description="Filter by taxonomy status ('SAME', 'CONFLICTING', 'UNVERIFIED', 'UNAVAILABLE')"),
    min_score: Optional[float] = Query(None, ge=0.0, le=1.0, description="Minimum combined AI score threshold (0.0 to 1.0)"),
    search: Optional[str] = Query(None, description="Search term matching either entity_1_name or entity_2_name"),
    verification_status: Optional[str] = Query(None, description="Filter by verification workflow state ('PENDING', 'CONFIRMED_MATCH', 'LIKELY_SAME', 'DIFFERENT_SPECIES', 'NEEDS_FURTHER_VERIFICATION', 'AUTOMATED_MATCH')"),
    aphia_id: Optional[int] = Query(None, description="Filter by AphiaID taxonomic identifier"),
    dataset_id: Optional[int] = Query(None, description="Filter by source dataset ID"),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    query_service: MarineQueryService = Depends(get_query_service),
) -> EntityMatchListResponse:
    """Returns paginated AI entity resolution evidence records with multi-criteria filtering scoped to user."""
    items, total = query_service.list_matches(
        session=db,
        page=page,
        page_size=page_size,
        decision=decision,
        taxonomy_status=taxonomy_status,
        min_score=min_score,
        search=search,
        verification_status=verification_status,
        aphia_id=aphia_id,
        dataset_id=dataset_id,
        user_id=current_user.id,
    )
    return EntityMatchListResponse(
        items=items,
        total=total,
        page=page,
        page_size=page_size,
        total_pages=_total_pages(total, page_size),
    )


@router.get(
    "/stats/verification",
    response_model=VerificationStatsResponse,
    summary="Get verification management metrics",
    description="Returns aggregate counts of pending, researcher-confirmed, likely-same, and unresolved candidate pairs.",
)
async def get_verification_stats(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    query_service: MarineQueryService = Depends(get_query_service),
) -> VerificationStatsResponse:
    """Returns aggregate workflow metrics for the verification management interface scoped to current user."""
    stats = query_service.get_verification_stats(session=db, user_id=current_user.id)
    return VerificationStatsResponse(**stats)


@router.get(
    "/{match_id}",
    response_model=EntityMatchDetailResponse,
    summary="Get entity resolution match evidence details",
    description="Returns stored similarity, taxonomy verification, decision, and confidence evidence for a single match pair.",
)
async def get_match(
    match_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    query_service: MarineQueryService = Depends(get_query_service),
) -> EntityMatchDetailResponse:
    """Returns detailed AI resolution evidence for a specific match ID owned by user."""
    detail = query_service.get_match_detail(session=db, match_id=match_id, user_id=current_user.id)
    if detail is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Entity match with ID {match_id} not found.",
        )
    return EntityMatchDetailResponse(**detail)


@router.get(
    "/{match_id}/evidence",
    response_model=CandidatePairEvidenceResponse,
    summary="Get comprehensive dual-entity candidate pair evidence",
    description=(
        "Returns complete evidence panel payload for BOTH entities: species identity, "
        "source dataset and observation metadata, S-BERT and RapidFuzz scores with weights, "
        "taxonomic concordance status with explanations, and verification audit history."
    ),
)
async def get_candidate_pair_evidence(
    match_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    query_service: MarineQueryService = Depends(get_query_service),
) -> CandidatePairEvidenceResponse:
    """Returns comprehensive evidence for both entities for the researcher Inspect modal."""
    evidence = query_service.get_candidate_pair_evidence(session=db, match_id=match_id, user_id=current_user.id)
    if evidence is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Candidate pair match with ID {match_id} not found.",
        )
    return CandidatePairEvidenceResponse(**evidence)


@router.post(
    "/{match_id}/verify",
    response_model=VerificationResponse,
    summary="Submit researcher taxonomic verification decision",
    description=(
        "Records a human-in-the-loop verification decision ('CONFIRM_SAME_SPECIES', "
        "'LIKELY_SAME', 'DIFFERENT_SPECIES', 'NEEDS_FURTHER_VERIFICATION'). "
        "Requires authenticated researcher or administrator. "
        "Links observations for confirmed matches, preserves audit trail, and prevents duplicate entities."
    ),
)
async def verify_match(
    match_id: int,
    payload: VerificationRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    verification_service: TaxonomicVerificationService = Depends(get_verification_service),
    query_service: MarineQueryService = Depends(get_query_service),
) -> VerificationResponse:
    """Processes and records a researcher verification decision."""
    # Ensure authorized role
    if current_user.role not in ("admin", "researcher", "scientist"):
        raise HTTPException(
            status_code=status.HTTP_403_FORBIDDEN,
            detail="Only authenticated researchers and administrators may submit verification decisions.",
        )

    # Ensure match belongs to current user
    match_check = query_service.get_match_detail(session=db, match_id=match_id, user_id=current_user.id)
    if match_check is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail=f"Entity match with ID {match_id} not found.",
        )

    try:
        result = verification_service.submit_verification(
            session=db,
            match_id=match_id,
            raw_decision=payload.decision,
            user=current_user,
            notes=payload.notes,
        )
        return VerificationResponse(**result)
    except ValueError as exc:
        raise HTTPException(
            status_code=status.HTTP_400_BAD_REQUEST,
            detail=str(exc),
        )


@router.get(
    "/{match_id}/history",
    response_model=List[VerificationHistoryItem],
    summary="Get verification audit trail history",
    description="Returns the immutable historical record of researcher verification decisions for a candidate pair.",
)
async def get_match_history(
    match_id: int,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
    query_service: MarineQueryService = Depends(get_query_service),
) -> List[VerificationHistoryItem]:
    """Returns immutable historical audit log for a match pair owned by user."""
    history = query_service.get_match_history(session=db, match_id=match_id, user_id=current_user.id)
    return [VerificationHistoryItem(**h) for h in history]
