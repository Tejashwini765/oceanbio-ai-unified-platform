"""Confidence and evidence scoring utility for marine entity resolution.

IMPORTANT:
The score produced by this module is an empirical EVIDENCE SCORE reflecting the
strength of multi-criteria alignment (semantic vector similarity, fuzzy string
distance, and taxonomic registry evidence).
It is NOT a mathematically calibrated Bayesian probability.
"""

from typing import Dict, Any, Optional

from app.core.logging import setup_logger

logger = setup_logger(__name__)


def calculate_evidence_score(
    combined_similarity: float,
    taxonomy_status: str,
    base_weight_similarity: float = 0.60,
    base_weight_taxonomy: float = 0.40,
) -> Dict[str, Any]:
    """Calculates a transparent composite evidence score for candidate entity pairs.

    Evidence interpretation:
    - SAME / MATCH: Taxonomy confirmed identical (full taxonomy evidence weight).
    - CONFLICT / DIFFERENT: Taxonomy indicates different biological taxa (penalizes match score).
    - UNAVAILABLE / UNVERIFIED: Taxonomy evidence missing or unreachable;
      score relies on similarity evidence without pretending taxonomy is confirmed or rejected.

    Args:
        combined_similarity: Weighted S-BERT and fuzzy similarity in [0.0, 1.0].
        taxonomy_status: One of 'SAME', 'DIFFERENT', 'CONFLICT', 'UNAVAILABLE', 'UNVERIFIED'.
        base_weight_similarity: Weight assigned to textual/semantic similarity.
        base_weight_taxonomy: Weight assigned to taxonomic authority evidence.

    Returns:
        Dict[str, Any]: Dictionary containing:
            - evidence_score (float): Composite score in [0.0, 1.0].
            - similarity_component (float): Contribution from text similarity.
            - taxonomy_component (float): Contribution from taxonomic evidence.
            - taxonomy_status (str): Normalized taxonomy status.
            - is_calibrated_probability (bool): False (explicitly documents evidence nature).
    """
    sim_score = max(0.0, min(1.0, float(combined_similarity)))
    norm_tax = str(taxonomy_status).upper().strip()

    if norm_tax in ("SAME", "MATCH", "CONFIRMED"):
        tax_multiplier = 1.0
    elif norm_tax in ("DIFFERENT", "CONFLICT", "CONFLICTING"):
        tax_multiplier = 0.0
    elif norm_tax in ("UNAVAILABLE", "SERVICE_UNAVAILABLE", "TIMEOUT"):
        # Neutral: does not penalize as conflict, nor reward as match
        tax_multiplier = 0.5
    else:  # 'UNVERIFIED', 'NOT_FOUND', 'UNKNOWN'
        tax_multiplier = 0.4

    # Calculate weighted composite evidence
    sim_contrib = base_weight_similarity * sim_score
    tax_contrib = base_weight_taxonomy * tax_multiplier
    composite = sim_contrib + tax_contrib

    return {
        "evidence_score": round(composite, 6),
        "similarity_component": round(sim_contrib, 6),
        "taxonomy_component": round(tax_contrib, 6),
        "taxonomy_status": norm_tax,
        "is_calibrated_probability": False,
    }


class ConfidenceScorer:
    """Configurable wrapper for entity resolution evidence scoring."""

    def __init__(
        self,
        weight_similarity: float = 0.60,
        weight_taxonomy: float = 0.40,
    ) -> None:
        """Initializes the confidence scorer with configurable component weights.

        Args:
            weight_similarity: Relative weight for combined text similarity (0-1).
            weight_taxonomy: Relative weight for taxonomic registry evidence (0-1).
        """
        total = weight_similarity + weight_taxonomy
        self.w_sim = weight_similarity / total if total > 0 else 0.60
        self.w_tax = weight_taxonomy / total if total > 0 else 0.40

    def compute_score(
        self,
        combined_similarity: float,
        taxonomy_status: str,
    ) -> Dict[str, Any]:
        """Computes evidence score using the instance's weighting configuration."""
        return calculate_evidence_score(
            combined_similarity=combined_similarity,
            taxonomy_status=taxonomy_status,
            base_weight_similarity=self.w_sim,
            base_weight_taxonomy=self.w_tax,
        )
