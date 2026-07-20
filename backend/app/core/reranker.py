"""Cross-Encoder Re-ranker — improve retrieval precision by re-ranking search results."""

from typing import Optional
from langchain_core.documents import Document


# Lazy-loaded cross-encoder model
_cross_encoder = None


def _get_cross_encoder():
    """Lazy-load the cross-encoder model."""
    global _cross_encoder
    if _cross_encoder is None:
        from sentence_transformers import CrossEncoder
        # Use a small multilingual model that works for both Chinese and English
        _cross_encoder = CrossEncoder(
            "cross-encoder/ms-marco-MiniLM-L-6-v2",
            # Note: this model is primarily English. For better Chinese support,
            # switch to "BAAI/bge-reranker-base" or "BAAI/bge-reranker-v2-m3"
        )
    return _cross_encoder


def rerank_documents(
    query: str,
    documents: list[Document],
    top_k: int = 4,
    threshold: Optional[float] = None,
) -> list[Document]:
    """
    Re-rank documents using a cross-encoder model.

    The cross-encoder evaluates the full query-document pair together,
    which is more accurate than embedding-based similarity but slower.

    Args:
        query: The search query
        documents: List of documents to re-rank
        top_k: Number of top documents to return
        threshold: Minimum relevance score (0-1) to include. If None, no filtering.

    Returns:
        Re-ranked list of documents, best first
    """
    if not documents:
        return []

    try:
        model = _get_cross_encoder()

        # Create query-document pairs
        pairs = [[query, doc.page_content[:1000]] for doc in documents]

        # Get relevance scores
        scores = model.predict(pairs)

        # Pair documents with scores
        scored_docs = list(zip(documents, scores))

        # Filter by threshold if set
        if threshold is not None:
            scored_docs = [(d, s) for d, s in scored_docs if s >= threshold]

        # Sort by score descending
        scored_docs.sort(key=lambda x: x[1], reverse=True)

        # Return top-k
        return [doc for doc, score in scored_docs[:top_k]]

    except Exception:
        # Fallback: return original documents in order
        return documents[:top_k]
