"""Sentence-BERT embedding generation module.

Encodes marine species names and biological descriptions into dense 384-dimensional
semantic vector representations using the pretrained 'all-MiniLM-L6-v2' model.
Model weights are loaded once during initialization and reused across requests.
"""

import os
os.environ["HF_HUB_OFFLINE"] = "1"
os.environ["TRANSFORMERS_OFFLINE"] = "1"
from typing import List, Union, Optional
import numpy as np
from sentence_transformers import SentenceTransformer

from app.core.logging import setup_logger

logger = setup_logger(__name__)


class SBERTEmbedder:
    """Reusable Sentence-BERT embedder.

    Loads the pretrained 'all-MiniLM-L6-v2' model once upon initialization and provides
    fast batch or single-text vector encoding.
    """

    def __init__(self, model_name: str = "all-MiniLM-L6-v2") -> None:
        """Initializes and loads the SentenceTransformer model once.

        Args:
            model_name: Pretrained Sentence-BERT model identifier (default: 'all-MiniLM-L6-v2').
        """
        self.model_name = model_name
        logger.info("Initializing SentenceTransformer model '%s'...", self.model_name)
        try:
            self.model = SentenceTransformer(model_name, local_files_only=True)
        except Exception:
            self.model = SentenceTransformer(model_name)
        if hasattr(self.model, "get_embedding_dimension"):
            self.embedding_dim = self.model.get_embedding_dimension()
        else:
            self.embedding_dim = self.model.get_sentence_embedding_dimension()

        logger.info(
            "SentenceTransformer model '%s' ready (embedding dimension: %d).",
            self.model_name,
            self.embedding_dim,
        )

    def encode(
        self,
        texts: Union[str, List[str]],
        batch_size: int = 32,
        normalize_embeddings: bool = False,
    ) -> np.ndarray:
        """Encodes an individual string or a list of strings into dense feature embeddings.

        Args:
            texts: Single string or list of strings to encode.
            batch_size: Number of records processed per batch.
            normalize_embeddings: Whether to return L2-normalized embeddings.

        Returns:
            np.ndarray: Embedding vector of shape (384,) for a single string,
                        or embedding matrix of shape (N, 384) for a list of strings.
        """
        if isinstance(texts, str):
            # Return single 1D embedding vector of shape (384,)
            return self.model.encode(
                texts,
                batch_size=batch_size,
                show_progress_bar=False,
                convert_to_numpy=True,
                normalize_embeddings=normalize_embeddings,
            )

        if not texts:
            return np.empty((0, self.embedding_dim), dtype=np.float32)

        return self.model.encode(
            texts,
            batch_size=batch_size,
            show_progress_bar=False,
            convert_to_numpy=True,
            normalize_embeddings=normalize_embeddings,
        )


# Backward-compatible alias
SentenceBERTEmbedder = SBERTEmbedder

# Module-level singleton to avoid redundant model reloading
_default_embedder: Optional[SBERTEmbedder] = None


def get_sbert_embedder(model_name: str = "all-MiniLM-L6-v2") -> SBERTEmbedder:
    """Returns a shared, cached SBERTEmbedder instance to avoid reloading weights.

    Args:
        model_name: Sentence-BERT model name.

    Returns:
        SBERTEmbedder: Cached embedder instance.
    """
    global _default_embedder
    if _default_embedder is None or _default_embedder.model_name != model_name:
        _default_embedder = SBERTEmbedder(model_name=model_name)
    return _default_embedder
