"""Entity match evidence model.

Stores multi-criteria AI resolution evidence (Sentence-BERT cosine similarity,
RapidFuzz string distance, taxonomy evidence status, and composite confidence score).

Important:
'confidence_score' is an empirical evidence score, NOT a calibrated probability.
"""

from datetime import datetime, timezone
from sqlalchemy import Column, Integer, String, Float, DateTime, ForeignKey, Text
from sqlalchemy.orm import relationship

from app.db.base import Base


class EntityMatch(Base):
    """Stores pairwise AI entity resolution decisions and evidence."""

    __tablename__ = "entity_matches"

    id = Column(Integer, primary_key=True, index=True)
    entity_1_name = Column(String(255), nullable=False, index=True)
    entity_2_name = Column(String(255), nullable=False, index=True)

    # Optional foreign keys linking to canonical entities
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

    # AI Evidence Metrics
    bert_score = Column(Float, nullable=True)
    fuzzy_score = Column(Float, nullable=True)
    combined_score = Column(Float, nullable=True)  # 0.7 * bert + 0.3 * fuzzy
    taxonomy_status = Column(String(64), nullable=True)  # 'SAME', 'CONFLICTING', 'UNAVAILABLE', 'UNVERIFIED'
    decision = Column(String(64), nullable=False)  # 'MATCH', 'NEEDS_TAXONOMY_VERIFICATION', 'LIKELY_DIFFERENT'
    confidence_score = Column(Float, nullable=True)  # Empirical evidence score (not a probability)

    # Human-in-the-Loop Researcher Verification Extensions
    researcher_decision = Column(String(64), nullable=True, index=True)  # 'CONFIRMED_MATCH', 'LIKELY_SAME', 'DIFFERENT_SPECIES', 'NEEDS_FURTHER_VERIFICATION'
    verified_by_user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="SET NULL"),
        nullable=True,
        index=True,
    )
    verified_at = Column(DateTime, nullable=True)
    researcher_notes = Column(Text, nullable=True)

    created_at = Column(
        DateTime,
        default=lambda: datetime.now(timezone.utc),
        nullable=False,
    )

    # Ownership and Dataset Provenance
    dataset_id = Column(
        Integer,
        ForeignKey("datasets.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )
    user_id = Column(
        Integer,
        ForeignKey("users.id", ondelete="CASCADE"),
        nullable=True,
        index=True,
    )

    # Relationships to canonical marine entities and ownership
    dataset = relationship("Dataset", foreign_keys=[dataset_id], backref="matches")
    user = relationship("User", foreign_keys=[user_id])
    entity_1 = relationship(
        "MarineEntity",
        foreign_keys=[entity_1_id],
        back_populates="matches_as_entity_1",
    )
    entity_2 = relationship(
        "MarineEntity",
        foreign_keys=[entity_2_id],
        back_populates="matches_as_entity_2",
    )

    # Relationship to reviewer user
    verified_by = relationship(
        "User",
        foreign_keys=[verified_by_user_id],
    )

    # Relationship to audit history
    verification_history = relationship(
        "VerificationHistory",
        back_populates="match",
        order_by="desc(VerificationHistory.created_at)",
        cascade="all, delete-orphan",
    )
