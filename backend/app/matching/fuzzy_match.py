"""Fuzzy string matching module using RapidFuzz.

Calculates normalized string similarity scores based on Levenshtein distance
and token ratios for marine species orthographic variants, synonyms, and typos.
"""

from typing import List, Tuple, Optional
from rapidfuzz import fuzz

from app.core.logging import setup_logger

logger = setup_logger(__name__)


def fuzzy_similarity(text1: str, text2: str) -> float:
    """Calculates normalized fuzzy string similarity using RapidFuzz ratio.

    Does not apply any decision threshold. Returns pure similarity score.

    Args:
        text1: First string (e.g. species query or variant).
        text2: Second string (e.g. candidate canonical species name).

    Returns:
        float: Normalized similarity score strictly between 0.0 and 1.0.
    """
    if not isinstance(text1, str) or not isinstance(text2, str):
        return 0.0

    s1 = text1.strip()
    s2 = text2.strip()

    if not s1 or not s2:
        return 0.0

    # fuzz.ratio returns score in [0.0, 100.0]
    score = fuzz.ratio(s1, s2)
    return float(score) / 100.0


class FuzzyMatcher:
    """Reusable fuzzy matcher for candidate filtering and string comparison."""

    def __init__(self, threshold: Optional[float] = None) -> None:
        """Initializes the fuzzy matcher.

        Args:
            threshold: Optional advisory score cutoff (0.0 to 1.0).
        """
        self.threshold = threshold

    def match_pair(self, str1: str, str2: str) -> float:
        """Calculates normalized fuzzy similarity between two strings."""
        return fuzzy_similarity(str1, str2)

    def find_best_matches(
        self,
        query: str,
        choices: List[str],
        limit: int = 5,
        min_score: float = 0.0,
    ) -> List[Tuple[str, float]]:
        """Extracts top scoring candidates from a list of choices.

        Args:
            query: Input species name or term.
            choices: List of candidate reference terms.
            limit: Maximum candidate matches to return.
            min_score: Minimum normalized score cutoff (0.0 to 1.0).

        Returns:
            List[Tuple[str, float]]: List of (candidate_string, normalized_score) tuples,
                                     sorted descending.
        """
        if not query or not choices:
            return []

        scored = [
            (choice, fuzzy_similarity(query, choice))
            for choice in choices
        ]
        filtered = [item for item in scored if item[1] >= min_score]
        filtered.sort(key=lambda x: x[1], reverse=True)
        return filtered[:limit]
