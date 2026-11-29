"""Entity matching module encompassing vector cosine similarity and fuzzy string algorithms."""

from .similarity import (
    VectorSimilarityMatcher,
    cosine_similarity_score,
    cosine_similarity_matrix,
)
from .fuzzy_match import (
    FuzzyMatcher,
    fuzzy_similarity,
)

__all__ = [
    "VectorSimilarityMatcher",
    "cosine_similarity_score",
    "cosine_similarity_matrix",
    "FuzzyMatcher",
    "fuzzy_similarity",
]
