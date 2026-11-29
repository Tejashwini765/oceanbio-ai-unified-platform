"""Vector cosine similarity matching module.

Provides reusable functions to calculate cosine similarity between individual
dense embeddings and multi-embedding matrices using scikit-learn.
Does not load or depend on Sentence-BERT directly, accepting precomputed arrays.
"""

from typing import List, Tuple, Union, Optional
import numpy as np
from sklearn.metrics.pairwise import cosine_similarity

from app.core.logging import setup_logger

logger = setup_logger(__name__)


def cosine_similarity_score(
    embedding1: Union[np.ndarray, List[float]],
    embedding2: Union[np.ndarray, List[float]],
) -> float:
    """Calculates cosine similarity between two embedding vectors.

    Args:
        embedding1: First 1D or 2D embedding array.
        embedding2: Second 1D or 2D embedding array.

    Returns:
        float: Cosine similarity score (typically between -1.0 and 1.0;
               for non-negative or normalized text embeddings, between 0.0 and 1.0).
    """
    arr1 = np.asarray(embedding1, dtype=np.float32)
    arr2 = np.asarray(embedding2, dtype=np.float32)

    if arr1.ndim == 1:
        arr1 = arr1.reshape(1, -1)
    if arr2.ndim == 1:
        arr2 = arr2.reshape(1, -1)

    sim = float(cosine_similarity(arr1, arr2)[0, 0])
    return sim


def cosine_similarity_matrix(
    embeddings1: Union[np.ndarray, List[List[float]]],
    embeddings2: Optional[Union[np.ndarray, List[List[float]]]] = None,
) -> np.ndarray:
    """Calculates pairwise cosine similarity matrix between two sets of embeddings.

    If embeddings2 is None, calculates the self-similarity square matrix for embeddings1.

    Args:
        embeddings1: Array of shape (N, D).
        embeddings2: Optional second array of shape (M, D).

    Returns:
        np.ndarray: Similarity matrix of shape (N, M) or (N, N).
    """
    arr1 = np.asarray(embeddings1, dtype=np.float32)
    if arr1.ndim == 1:
        arr1 = arr1.reshape(1, -1)

    if embeddings2 is None:
        return cosine_similarity(arr1)

    arr2 = np.asarray(embeddings2, dtype=np.float32)
    if arr2.ndim == 1:
        arr2 = arr2.reshape(1, -1)

    return cosine_similarity(arr1, arr2)


class VectorSimilarityMatcher:
    """Class wrapper for vector similarity operations."""

    def __init__(self, metric: str = "cosine") -> None:
        """Initializes the similarity matcher.

        Args:
            metric: Distance metric to apply ('cosine').
        """
        self.metric = metric

    def compute_pair_similarity(
        self, emb1: np.ndarray, emb2: np.ndarray
    ) -> float:
        """Calculates similarity score for a single pair of vectors."""
        return cosine_similarity_score(emb1, emb2)

    def compute_similarity(
        self, query_vectors: np.ndarray, index_vectors: np.ndarray
    ) -> np.ndarray:
        """Computes pairwise similarity matrix between query and index vectors."""
        return cosine_similarity_matrix(query_vectors, index_vectors)

    def find_top_k(
        self,
        query_vector: np.ndarray,
        index_vectors: np.ndarray,
        k: int = 5,
    ) -> List[Tuple[int, float]]:
        """Finds top-k most similar items for a single query vector.

        Args:
            query_vector: Single 1D embedding vector of shape (D,).
            index_vectors: Reference embeddings of shape (M, D).
            k: Number of nearest candidates to return.

        Returns:
            List[Tuple[int, float]]: List of (index, similarity_score) sorted descending.
        """
        sims = cosine_similarity_matrix(query_vector, index_vectors)[0]
        top_indices = np.argsort(sims)[::-1][:k]
        return [(int(idx), float(sims[idx])) for idx in top_indices]
