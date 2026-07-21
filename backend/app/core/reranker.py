"""Cross-Encoder Re-ranker — improve retrieval precision by re-ranking search results."""
import logging
from typing import Optional
from langchain_core.documents import Document

logger = logging.getLogger(__name__)

# Lazy-loaded cross-encoder model
_cross_encoder = None


def _get_cross_encoder(model_name: str = "BAAI/bge-reranker-v2-m3"):
    """
    Lazy-load the cross-encoder model.
    Default: BAAI/bge-reranker-v2-m3 (multilingual, excellent Chinese + English).
    Falls back to ms-marco-MiniLM-L-6-v2 if download fails.
    """
    global _cross_encoder
    if _cross_encoder is None:
        try:
            from sentence_transformers import CrossEncoder
            _cross_encoder = CrossEncoder(model_name)
        except Exception as e:
            logger.warning(
                "Failed to load %s: %s. Falling back to ms-marco-MiniLM-L-6-v2",
                model_name, e,
            )
            from sentence_transformers import CrossEncoder
            _cross_encoder = CrossEncoder("cross-encoder/ms-marco-MiniLM-L-6-v2")
    return _cross_encoder


def rerank_documents(
    query: str,
    documents: list[Document],
    top_k: int = 4,
    threshold: Optional[float] = None,
    model_name: str = "BAAI/bge-reranker-v2-m3",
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
        model_name: Cross-encoder model name

    Returns:
        Re-ranked list of documents, best first
    """
    if not documents:
        return []

    try:
        model = _get_cross_encoder(model_name)

        # Create query-document pairs (truncate to first 1000 chars)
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

    except Exception as e:
        logger.warning("Re-ranking failed: %s. Returning original order.", e)
        return documents[:top_k]
