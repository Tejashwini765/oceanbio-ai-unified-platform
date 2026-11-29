"""Pydantic schemas for entity match AI resolution evidence and Human-in-the-Loop verification."""

from typing import Optional, List, Any, Dict
from pydantic import BaseModel, Field


class EntityMatchItem(BaseModel):
    """Entity match pair with multi-criteria AI resolution evidence and researcher verification status."""
    id: int
    match_id: int
    entity_1_name: str
    entity_2_name: str
    entity_1_id: Optional[int] = None
    entity_2_id: Optional[int] = None
    bert_score: Optional[float] = None
    fuzzy_score: Optional[float] = None
    combined_score: Optional[float] = None
    taxonomy_status: Optional[str] = None
    decision: str
    confidence_score: Optional[float] = None
    created_at: Optional[Any] = None

    # Human-in-the-Loop researcher verification fields
    researcher_decision: Optional[str] = None
    verified_by_user_id: Optional[int] = None
    verified_at: Optional[Any] = None
    researcher_notes: Optional[str] = None

    class Config:
        from_attributes = True


class EntityMatchListResponse(BaseModel):
    """Paginated collection of entity match evidence records."""
    items: List[EntityMatchItem]
    total: int
    page: int
    page_size: int
    total_pages: int


class EntityMatchDetailResponse(BaseModel):
    """Detailed entity match record exposing full AI resolution evidence."""
    id: int
    match_id: int
    entity_1_name: str
    entity_2_name: str
    entity_1_id: Optional[int] = None
    entity_2_id: Optional[int] = None
    bert_score: Optional[float] = None
    fuzzy_score: Optional[float] = None
    combined_score: Optional[float] = None
    taxonomy_status: Optional[str] = None
    decision: str
    confidence_score: Optional[float] = None
    created_at: Optional[Any] = None

    researcher_decision: Optional[str] = None
    verified_by_user_id: Optional[int] = None
    verified_at: Optional[Any] = None
    researcher_notes: Optional[str] = None

    class Config:
        from_attributes = True


# =============================================================================
# Human-in-the-Loop Candidate Pair Evidence Schemas
# =============================================================================

class SpeciesIdentityEvidence(BaseModel):
    """Taxonomic identity evidence for an evaluated species record."""
    original_name: str
    normalized_name: str
    common_name: Optional[str] = None
    aphia_id: Optional[int] = None
    taxonomic_rank: Optional[str] = None
    accepted_name: Optional[str] = None
    authority: Optional[str] = None
    identifier_status: str = "AVAILABLE"  # 'AVAILABLE' or 'UNAVAILABLE'


class SourceInfoEvidence(BaseModel):
    """Provenance and occurrence metadata for an evaluated entity."""
    dataset_name: Optional[str] = None
    dataset_id: Optional[int] = None
    record_id: Optional[str] = None
    source_scientific_name: Optional[str] = None
    locality: Optional[str] = None
    latitude: Optional[float] = None
    longitude: Optional[float] = None
    event_date: Optional[str] = None
    basis_of_record: Optional[str] = None
    recorded_by: Optional[str] = None
    identified_by: Optional[str] = None


class MatchingEvidence(BaseModel):
    """AI multi-criteria matching evidence and model weights."""
    bert_score: Optional[float] = None
    fuzzy_score: Optional[float] = None
    combined_score: Optional[float] = None
    bert_weight: float = 0.70
    fuzzy_weight: float = 0.30
    automated_decision: str
    explanation: str
    confidence_score: Optional[float] = None
    score_disclaimer: str = (
        "Combined score is an empirical evidence metric combining Sentence-BERT semantic cosine similarity "
        "and RapidFuzz token distance. It is NOT a calibrated probability."
    )


class TaxonomyVerificationEvidence(BaseModel):
    """Taxonomic registry concord and relationship evidence."""
    aphia_id_1: Optional[int] = None
    aphia_id_2: Optional[int] = None
    aphia_ids_identical: Optional[bool] = None
    distinct_accepted_taxa: Optional[bool] = None
    synonym_relationship: Optional[str] = None
    taxonomy_status: str
    explanation: str
    reference_link_1: Optional[str] = None
    reference_link_2: Optional[str] = None
    verification_source: str


class VerificationHistoryItem(BaseModel):
    """Historical audit trail record of a researcher verification decision."""
    id: int
    match_id: int
    reviewer_id: Optional[int] = None
    reviewer_name: Optional[str] = None
    previous_decision: Optional[str] = None
    decision: str
    comments: Optional[str] = None
    created_at: Optional[Any] = None

    class Config:
        from_attributes = True


class CandidatePairEvidenceResponse(BaseModel):
    """Comprehensive dual-entity evidence for the researcher Inspect modal."""
    match_id: int
    entity_1_name: str
    entity_2_name: str
    entity_1_id: Optional[int] = None
    entity_2_id: Optional[int] = None

    # Section A: Species Identity
    entity_1_identity: SpeciesIdentityEvidence
    entity_2_identity: SpeciesIdentityEvidence

    # Section B: Source Information
    entity_1_source: SourceInfoEvidence
    entity_2_source: SourceInfoEvidence

    # Section C: Matching Evidence
    matching_evidence: MatchingEvidence

    # Section D: Taxonomy Verification Evidence
    taxonomy_evidence: TaxonomyVerificationEvidence

    # Current Researcher Verification Status
    current_researcher_decision: Optional[str] = None
    researcher_notes: Optional[str] = None
    verified_at: Optional[Any] = None
    verified_by_user_id: Optional[int] = None
    verified_by_name: Optional[str] = None

    # Section E: Audit History
    history: List[VerificationHistoryItem] = []


class VerificationRequest(BaseModel):
    """Researcher verification action submission payload."""
    decision: str = Field(
        ...,
        description="One of: 'CONFIRM_SAME_SPECIES', 'LIKELY_SAME', 'DIFFERENT_SPECIES', 'NEEDS_FURTHER_VERIFICATION'",
    )
    notes: Optional[str] = Field(
        None,
        description="Supporting rationale, evidence references, or observational justification.",
    )


class VerificationResponse(BaseModel):
    """Response confirming researcher verification action execution."""
    success: bool
    message: str
    match_id: int
    researcher_decision: str
    previous_decision: Optional[str] = None
    verified_by: Optional[str] = None
    verified_at: Optional[Any] = None
    observations_linked: int = 0


class VerificationStatsResponse(BaseModel):
    """Workflow metrics for the verification management interface."""
    pending_verification: int
    researcher_confirmed_matches: int
    researcher_confirmed_different: int
    likely_same_candidates: int
    unresolved_cases: int
    automated_matches: int
    total_candidates: int
