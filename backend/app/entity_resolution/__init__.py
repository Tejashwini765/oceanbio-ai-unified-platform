"""Entity resolution and confidence scoring module for marine cross-domain record linkage."""

from .resolver import (
    EntityResolver,
    DECISION_MATCH,
    DECISION_NEEDS_VERIFICATION,
    DECISION_LIKELY_DIFFERENT,
    DECISION_TAXONOMY_UNAVAILABLE,
    TAXONOMY_SAME,
    TAXONOMY_CONFLICTING,
    TAXONOMY_UNAVAILABLE,
    TAXONOMY_UNVERIFIED,
)
from .confidence import ConfidenceScorer, calculate_evidence_score

__all__ = [
    "EntityResolver",
    "ConfidenceScorer",
    "calculate_evidence_score",
    "DECISION_MATCH",
    "DECISION_NEEDS_VERIFICATION",
    "DECISION_LIKELY_DIFFERENT",
    "DECISION_TAXONOMY_UNAVAILABLE",
    "TAXONOMY_SAME",
    "TAXONOMY_CONFLICTING",
    "TAXONOMY_UNAVAILABLE",
    "TAXONOMY_UNVERIFIED",
]
