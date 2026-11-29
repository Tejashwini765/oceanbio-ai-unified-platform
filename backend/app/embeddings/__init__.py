"""Sentence-BERT embedding generation module for marine biodiversity entities."""

from .sbert_embedder import SBERTEmbedder, SentenceBERTEmbedder, get_sbert_embedder

__all__ = ["SBERTEmbedder", "SentenceBERTEmbedder", "get_sbert_embedder"]
