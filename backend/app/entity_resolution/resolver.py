"""Entity resolution orchestration engine.

Combines Sentence-BERT semantic similarity, RapidFuzz string distance,
and taxonomic registry evidence to disambiguate and link biological entity pairs.

IMPORTANT EXPERIMENTAL CONTEXT:
- The 70% Sentence-BERT / 30% RapidFuzz weighting is an experimental prototype formula.
- The 0.85 similarity threshold is an empirical prototype cutoff, NOT a scientifically
  validated or hard-coded final threshold. It remains fully configurable.
- High semantic similarity alone NEVER triggers an automatic entity merge.
- Taxonomy service unavailability is gracefully handled and NEVER interpreted as a negative match.
"""

from typing import Any, Dict, Optional, Union
import numpy as np

from app.core.logging import setup_logger
from app.embeddings.sbert_embedder import SBERTEmbedder, get_sbert_embedder
from app.matching.similarity import cosine_similarity_score
from app.matching.fuzzy_match import fuzzy_similarity
from app.entity_resolution.confidence import calculate_evidence_score

logger = setup_logger(__name__)


# Decision state constants
DECISION_MATCH = "MATCH"
DECISION_NEEDS_VERIFICATION = "NEEDS_TAXONOMY_VERIFICATION"
DECISION_LIKELY_DIFFERENT = "LIKELY_DIFFERENT"
DECISION_TAXONOMY_UNAVAILABLE = "TAXONOMY_UNAVAILABLE"

# Taxonomy status constants
TAXONOMY_SAME = "SAME"
TAXONOMY_CONFLICTING = "CONFLICTING"
TAXONOMY_UNAVAILABLE = "UNAVAILABLE"
TAXONOMY_UNVERIFIED = "UNVERIFIED"


class EntityResolver:
    """Orchestrates entity resolution between marine species records.

    Integrates Sentence-BERT dense embeddings, RapidFuzz orthographic matching,
    and authoritative taxonomy evidence.
    """

    def __init__(
        self,
        embedder: Optional[SBERTEmbedder] = None,
        bert_weight: float = 0.70,
        fuzzy_weight: float = 0.30,
        similarity_threshold: float = 0.85,
    ) -> None:
        """Initializes the EntityResolver with configurable weights and thresholds.

        Args:
            embedder: Optional SBERTEmbedder instance (loads cached default if None).
            bert_weight: Prototype weighting for Sentence-BERT semantic score (default: 0.70).
            fuzzy_weight: Prototype weighting for RapidFuzz ratio score (default: 0.30).
            similarity_threshold: Configurable experimental candidate threshold (default: 0.85).
                                  NOTE: 0.85 is an experimental prototype default.
        """
        self.embedder = embedder
        total_weight = bert_weight + fuzzy_weight
        self.bert_weight = bert_weight / total_weight if total_weight > 0 else 0.70
        self.fuzzy_weight = fuzzy_weight / total_weight if total_weight > 0 else 0.30
        self.similarity_threshold = similarity_threshold

        logger.info(
            "EntityResolver initialized (BERT wt: %.2f, Fuzzy wt: %.2f, Prototype threshold: %.2f)",
            self.bert_weight,
            self.fuzzy_weight,
            self.similarity_threshold,
        )

    def _get_embedder(self) -> SBERTEmbedder:
        """Lazily obtains the SBERT embedder."""
        if self.embedder is None:
            self.embedder = get_sbert_embedder()
        return self.embedder

    def resolve_pair(
        self,
        species_1: str,
        species_2: str,
        taxonomy_evidence: Optional[Union[bool, str]] = None,
        bert_score: Optional[float] = None,
        fuzzy_score: Optional[float] = None,
        embedding_1: Optional[np.ndarray] = None,
        embedding_2: Optional[np.ndarray] = None,
    ) -> Dict[str, Any]:
        """Resolves whether two species strings represent the same biological entity.

        Args:
            species_1: First species name string.
            species_2: Second species name string.
            taxonomy_evidence: Explicit taxonomy evidence:
                * True / 'SAME': Identical taxon ID or verified same accepted name.
                * False / 'CONFLICTING': Conflicting/different taxon IDs or distinct accepted names.
                * 'UNAVAILABLE': External taxonomy service was unreachable/failed.
                * None / 'UNVERIFIED': No external taxonomy evidence checked yet.
            bert_score: Precomputed cosine similarity between S-BERT embeddings (optional).
            fuzzy_score: Precomputed RapidFuzz score normalized to [0.0, 1.0] (optional).
            embedding_1: Precomputed embedding vector for species_1 (optional).
            embedding_2: Precomputed embedding vector for species_2 (optional).

        Returns:
            Dict[str, Any]: Structured decision result:
                - species_1 (str)
                - species_2 (str)
                - bert_score (float)
                - fuzzy_score (float)
                - combined_score (float)
                - taxonomy_status (str)
                - decision (str): One of MATCH, NEEDS_TAXONOMY_VERIFICATION, LIKELY_DIFFERENT
                - evidence_score (float)
                - threshold_used (float)
        """
        # 1. Compute Fuzzy Similarity
        if fuzzy_score is None:
            f_score = fuzzy_similarity(species_1, species_2)
        else:
            f_score = float(fuzzy_score)

        # 2. Compute Sentence-BERT Cosine Similarity
        if bert_score is None:
            embedder = self._get_embedder()
            emb1 = embedding_1 if embedding_1 is not None else embedder.encode(species_1)
            emb2 = embedding_2 if embedding_2 is not None else embedder.encode(species_2)
            b_score = cosine_similarity_score(emb1, emb2)
        else:
            b_score = float(bert_score)

        # 3. Calculate Combined Score using experimental weighting (0.7 * bert + 0.3 * fuzzy)
        comb_score = (self.bert_weight * b_score) + (self.fuzzy_weight * f_score)

        # 4. Normalize taxonomy evidence status
        if taxonomy_evidence is True or str(taxonomy_evidence).upper() in ("SAME", "MATCH", "TRUE"):
            tax_status = TAXONOMY_SAME
        elif taxonomy_evidence is False or str(taxonomy_evidence).upper() in ("CONFLICT", "CONFLICTING", "DIFFERENT", "FALSE"):
            tax_status = TAXONOMY_CONFLICTING
        elif str(taxonomy_evidence).upper() in ("UNAVAILABLE", "SERVICE_UNAVAILABLE", "TIMEOUT"):
            tax_status = TAXONOMY_UNAVAILABLE
        else:
            tax_status = TAXONOMY_UNVERIFIED

        # 5. Core Decision Logic
        # - Matching taxonomy evidence can support MATCH
        # - High similarity + conflicting/unverified taxonomy requires verification
        # - Lower similarity with no positive taxonomy evidence is LIKELY_DIFFERENT
        # - Taxonomy service failure is NOT treated as a negative match
        if tax_status == TAXONOMY_SAME:
            decision = DECISION_MATCH
        elif comb_score >= self.similarity_threshold:
            # High similarity alone does NOT automatically merge without positive taxonomy evidence
            decision = DECISION_NEEDS_VERIFICATION
        else:
            decision = DECISION_LIKELY_DIFFERENT

        # 6. Calculate transparent evidence score (not a probability)
        evidence_info = calculate_evidence_score(
            combined_similarity=comb_score,
            taxonomy_status=tax_status,
        )

        return {
            "species_1": species_1,
            "species_2": species_2,
            "bert_score": round(b_score, 6),
            "fuzzy_score": round(f_score, 6),
            "combined_score": round(comb_score, 6),
            "taxonomy_status": tax_status,
            "decision": decision,
            "evidence_score": evidence_info["evidence_score"],
            "threshold_used": self.similarity_threshold,
        }
