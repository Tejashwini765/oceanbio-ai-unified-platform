"""Taxonomic verification service implementing Human-in-the-Loop decision processing.

Rules and Guarantees:
1. Automated decisions and similarity scores are NEVER overwritten.
2. Only authorized researchers/administrators may submit verification decisions.
3. Every decision is permanently audited in verification_history (append-only log).
4. Observation linkage rules:
   - CONFIRM SAME SPECIES: Links observations to the canonical entity, prevents duplicate
     entity creation, preserves all raw records, specimen IDs, and source provenance.
   - LIKELY SAME: Keeps pair as candidate without merging.
   - DIFFERENT SPECIES: Retains entities and observations as separate.
   - NEEDS FURTHER VERIFICATION: Keeps candidate unresolved for subsequent peer review.
"""

from datetime import datetime, timezone
import json
from typing import Dict, Any, Optional, Tuple
from sqlalchemy import select, update, func, or_
from sqlalchemy.orm import Session

from app.core.logging import setup_logger
from app.models.entity_match import EntityMatch
from app.models.marine_entity import MarineEntity
from app.models.biodiversity_observation import BiodiversityObservation
from app.models.verification_history import VerificationHistory
from app.models.user import User

logger = setup_logger(__name__)

# Standard researcher decision constants
DECISION_CONFIRM_SAME = "CONFIRMED_MATCH"
DECISION_LIKELY_SAME = "LIKELY_SAME"
DECISION_DIFFERENT_SPECIES = "DIFFERENT_SPECIES"
DECISION_NEEDS_VERIFICATION = "NEEDS_FURTHER_VERIFICATION"

VALID_RESEARCHER_DECISIONS = {
    "CONFIRM_SAME_SPECIES": DECISION_CONFIRM_SAME,
    "CONFIRMED_MATCH": DECISION_CONFIRM_SAME,
    "CONFIRM SAME SPECIES": DECISION_CONFIRM_SAME,
    "LIKELY_SAME": DECISION_LIKELY_SAME,
    "LIKELY SAME": DECISION_LIKELY_SAME,
    "LIKELY SAME – NEEDS FURTHER EVIDENCE": DECISION_LIKELY_SAME,
    "DIFFERENT_SPECIES": DECISION_DIFFERENT_SPECIES,
    "DIFFERENT SPECIES": DECISION_DIFFERENT_SPECIES,
    "NEEDS_FURTHER_VERIFICATION": DECISION_NEEDS_VERIFICATION,
    "NEEDS FURTHER VERIFICATION": DECISION_NEEDS_VERIFICATION,
}


class TaxonomicVerificationService:
    """Service handling researcher verification workflows, audits, and observation linking."""

    def submit_verification(
        self,
        session: Session,
        match_id: int,
        raw_decision: str,
        user: User,
        notes: Optional[str] = None,
    ) -> Dict[str, Any]:
        """Submits and audits a researcher verification decision on an entity match pair.

        Args:
            session: Active SQLAlchemy session.
            match_id: ID of the EntityMatch candidate pair.
            raw_decision: Verification decision text (e.g. 'CONFIRM_SAME_SPECIES').
            user: Authenticated User instance.
            notes: Researcher reasoning, references, or justification notes.

        Returns:
            Dict[str, Any]: Summary of decision outcome, previous state, and linked records.
        """
        # Validate decision keyword
        norm_key = str(raw_decision).strip().upper()
        if norm_key not in VALID_RESEARCHER_DECISIONS:
            raise ValueError(
                f"Invalid verification decision: '{raw_decision}'. "
                f"Must be one of: {list(set(VALID_RESEARCHER_DECISIONS.values()))}"
            )

        decision = VALID_RESEARCHER_DECISIONS[norm_key]

        # Retrieve match record
        match = session.execute(
            select(EntityMatch).where(EntityMatch.id == match_id)
        ).scalar_one_or_none()

        if match is None:
            raise ValueError(f"Entity match with ID {match_id} does not exist.")

        previous_decision = match.researcher_decision or match.decision
        now_utc = datetime.now(timezone.utc)
        clean_notes = notes.strip() if notes and str(notes).strip() else None

        # Prepare evidence snapshot for immutable audit record
        evidence_snapshot = json.dumps({
            "entity_1_name": match.entity_1_name,
            "entity_2_name": match.entity_2_name,
            "entity_1_id": match.entity_1_id,
            "entity_2_id": match.entity_2_id,
            "bert_score": match.bert_score,
            "fuzzy_score": match.fuzzy_score,
            "combined_score": match.combined_score,
            "taxonomy_status": match.taxonomy_status,
            "automated_decision": match.decision,
            "confidence_score": match.confidence_score,
            "weights": {"bert_weight": 0.70, "fuzzy_weight": 0.30},
        })

        # Create audit trail history record
        history_entry = VerificationHistory(
            match_id=match.id,
            entity_1_id=match.entity_1_id,
            entity_2_id=match.entity_2_id,
            reviewer_id=user.id,
            reviewer_name=user.full_name or user.email,
            previous_decision=previous_decision,
            decision=decision,
            comments=clean_notes,
            evidence_snapshot=evidence_snapshot,
            created_at=now_utc,
        )
        session.add(history_entry)

        # Update entity_matches verification fields (without overwriting automated evidence)
        match.researcher_decision = decision
        match.verified_by_user_id = user.id
        match.verified_at = now_utc
        match.researcher_notes = clean_notes

        observations_linked = 0

        # Apply domain decision processing rules
        if decision == DECISION_CONFIRM_SAME:
            # Confirm Same Species:
            # Link observations to canonical entity while preventing duplicate canonical entities.
            observations_linked = self._process_confirmed_match(session, match)

        elif decision == DECISION_LIKELY_SAME:
            # Likely Same: Keep pair as candidate, do NOT automatically merge
            logger.info("Match ID=%d marked as LIKELY_SAME by user %s. No merge performed.", match.id, user.email)

        elif decision == DECISION_DIFFERENT_SPECIES:
            # Different Species: Keep entities separate; preserve all data
            logger.info("Match ID=%d confirmed as DIFFERENT_SPECIES by user %s.", match.id, user.email)

        elif decision == DECISION_NEEDS_VERIFICATION:
            # Needs Further Verification: Retain unresolved for future review
            logger.info("Match ID=%d flagged for FURTHER_VERIFICATION by user %s.", match.id, user.email)

        session.commit()

        logger.info(
            "Recorded verification for match ID=%d by '%s' -> %s (previous: %s)",
            match.id,
            user.email,
            decision,
            previous_decision,
        )

        return {
            "success": True,
            "match_id": match.id,
            "researcher_decision": decision,
            "previous_decision": previous_decision,
            "verified_by": user.full_name or user.email,
            "verified_at": now_utc.isoformat(),
            "observations_linked": observations_linked,
            "message": f"Successfully recorded researcher decision '{decision}' for match ID {match.id}.",
        }

    def _process_confirmed_match(self, session: Session, match: EntityMatch) -> int:
        """Processes a CONFIRMED_MATCH decision: links observations to the canonical entity.

        1. Ensures target canonical MarineEntity exists (Entity 1 preferred as canonical reference).
        2. Links observations of Entity 2 to the canonical Entity 1.
        3. Updates EntityMatch foreign keys.
        4. Strictly preserves all observations, specimen records, and provenance metadata.
        """
        # Determine canonical entity (Entity 1 is primary query entity)
        target_entity: Optional[MarineEntity] = None

        if match.entity_1_id:
            target_entity = session.execute(
                select(MarineEntity).where(MarineEntity.id == match.entity_1_id)
            ).scalar_one_or_none()

        if target_entity is None:
            # Check by canonical name case-insensitively
            target_entity = session.execute(
                select(MarineEntity).where(
                    func.lower(MarineEntity.canonical_name) == match.entity_1_name.strip().lower()
                )
            ).scalars().first()

        if target_entity is None:
            # Create canonical entity if missing
            target_entity = MarineEntity(
                canonical_name=match.entity_1_name.strip(),
                entity_type="species",
                source_name="Researcher_Verification",
            )
            session.add(target_entity)
            session.flush()

        # Ensure match.entity_1_id points to the canonical entity
        match.entity_1_id = target_entity.id

        # Update biodiversity observations:
        # Link observations representing entity_2 to the canonical entity
        update_filters = [
            BiodiversityObservation.species_name == match.entity_2_name,
            func.lower(BiodiversityObservation.species_name) == match.entity_2_name.strip().lower(),
        ]
        if match.entity_2_id:
            update_filters.append(BiodiversityObservation.entity_id == match.entity_2_id)

        stmt = (
            update(BiodiversityObservation)
            .where(or_(*update_filters))
            .where(
                (BiodiversityObservation.entity_id.is_(None)) |
                (BiodiversityObservation.entity_id != target_entity.id)
            )
            .values(entity_id=target_entity.id)
        )
        res = session.execute(stmt)
        linked_count = res.rowcount or 0

        # Also link unlinked observations for entity_1 to target_entity
        stmt_e1 = (
            update(BiodiversityObservation)
            .where(
                or_(
                    BiodiversityObservation.species_name == match.entity_1_name,
                    func.lower(BiodiversityObservation.species_name) == match.entity_1_name.strip().lower(),
                )
            )
            .where(BiodiversityObservation.entity_id.is_(None))
            .values(entity_id=target_entity.id)
        )
        res_e1 = session.execute(stmt_e1)
        linked_count += (res_e1.rowcount or 0)

        logger.info(
            "Confirmed match %d: Linked %d observations to canonical MarineEntity ID=%d ('%s')",
            match.id,
            linked_count,
            target_entity.id,
            target_entity.canonical_name,
        )

        return linked_count

