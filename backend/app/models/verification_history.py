"""Verification history database model for Human-in-the-Loop taxonomic verification audit trail.

Stores an immutable historical record for every researcher review decision, preserving:
- Match ID and entity identifiers
- Reviewer identity (user ID, reviewer name/email)
- Previous automated and researcher decisions
- Final researcher decision
- Reviewer reasoning and supporting comments
- Snapshot of similarity scores and taxonomic evidence at time of review
- Audit timestamp
"""

from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship

from app.db.base import Base


class VerificationHistory(Base):
    """Immutable audit trail entry for researcher entity resolution decisions."""

    __tablename__ = "verification_history"

    id = Column(Integer, primary_key=True, index=True, autoincrement=True)

    match_id = Column(
        Integer,
        ForeignKey("entity_matches.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )

    entity_1_id = Column(
        Integer,
        ForeignKey("marine_entities.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    entity_2_id = Column(
        Integer,
        ForeignKey("marine_entities.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )

    reviewer_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    reviewer_name = Column(String(255), nullable=True)

    previous_decision = Column(String(64), nullable=True)
    decision = Column(String(64), nullable=False)  # 'CONFIRMED_MATCH', 'LIKELY_SAME', 'DIFFERENT_SPECIES', 'NEEDS_FURTHER_VERIFICATION'
    comments = Column(Text, nullable=True)
    evidence_snapshot = Column(Text, nullable=True)  # Serialized JSON snapshot of scores, weights, AphiaIDs

    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Relationships
    match = relationship("EntityMatch", back_populates="verification_history")
    reviewer = relationship("User", foreign_keys=[reviewer_id])
    entity_1 = relationship("MarineEntity", foreign_keys=[entity_1_id])
    entity_2 = relationship("MarineEntity", foreign_keys=[entity_2_id])

