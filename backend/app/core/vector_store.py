import os
from typing import Optional
from langchain_chroma import Chroma
from langchain_core.documents import Document
from app.config import Settings
from app.core.embeddings import get_embeddings
from app.core.kb_manager import get_collection_for_active_kb, get_active_kb
from app.core.reranker import rerank_documents


_vector_store: Chroma | None = None
# In-memory corpus for BM25 keyword search
_doc_corpus: list[str] = []
_doc_list: list[Document] = []


def _get_collection_name() -> str:
    return f"kb_{get_active_kb()}"


def _get_persist_path(settings: Settings) -> str:
    persist = settings.chroma_persist_dir
    os.makedirs(persist, exist_ok=True)
    return persist


def get_vector_store(settings: Settings) -> Chroma:
    """
    Get the current knowledge base's vector store.
    Uses the active KB from kb_manager.
    """
    global _vector_store

    vs = get_collection_for_active_kb(settings)
    _vector_store = vs

    # Rebuild in-memory BM25 corpus on load
    _rebuild_corpus()

    return _vector_store


def _rebuild_corpus():
    """Rebuild the in-memory document corpus for BM25 keyword search."""
    global _doc_corpus, _doc_list
    _doc_corpus = []
    _doc_list = []

    if _vector_store is None:
        return

    try:
        collection = _vector_store._collection
        results = collection.get(include=["documents", "metadatas"])
        if results and results["documents"]:
            _doc_list = [
                Document(page_content=doc, metadata=meta)
                for doc, meta in zip(results["documents"], results["metadatas"])
            ]
            _doc_corpus = [doc.page_content for doc in _doc_list]
    except Exception:
        pass


def _bm25_search(query: str, k: int = 10) -> list[Document]:
    """
    Keyword-based search using BM25.
    Returns top-k documents matching the query keywords.
    """
    global _doc_corpus, _doc_list

    if not _doc_corpus:
        return []

    try:
        from rank_bm25 import BM25Okapi
        import jieba

        # Tokenize: use jieba for Chinese text, split for others
        def tokenize(text: str) -> list[str]:
            # Try jieba for Chinese-heavy content; always split by whitespace too
            tokens = list(jieba.cut(text))
            # Also include simple whitespace-split tokens for English/numeric
            for t in text.split():
                if t not in tokens:
                    tokens.append(t)
            return [t.strip() for t in tokens if t.strip()]

        tokenized_corpus = [tokenize(doc) for doc in _doc_corpus]
        tokenized_query = tokenize(query)

        bm25 = BM25Okapi(tokenized_corpus)
        scores = bm25.get_scores(tokenized_query)

        # Get top-k indices sorted by score
        top_indices = sorted(
            range(len(scores)),
            key=lambda i: scores[i],
            reverse=True,
        )[:k]

        return [_doc_list[i] for i in top_indices if scores[i] > 0]

    except ImportError:
        return []
    except Exception:
        return []


def hybrid_search(
    settings: Settings,
    query: str,
    k: int = 4,
    vector_weight: float = 0.5,
    keyword_weight: float = 0.5,
    use_reranker: bool = True,
    filter_sources: list[str] | None = None,
) -> list[Document]:
    """
    Hybrid search combining vector similarity (MMR) and BM25 keyword retrieval
    using Reciprocal Rank Fusion (RRF), with optional cross-encoder re-ranking.

    Args:
        settings: Application settings
        query: Search query
        k: Number of final results to return
        vector_weight: Weight for vector search in RRF (default 0.5)
        keyword_weight: Weight for keyword search in RRF (default 0.5)
        use_reranker: Whether to apply cross-encoder re-ranking (default True)
    """
    vector_store = get_vector_store(settings)

    # 1. Vector search (MMR for diversity)
    search_kwargs = {"k": k * 3, "fetch_k": k * 10}
    if filter_sources:
        search_kwargs["filter"] = {"source": {"$in": filter_sources}}

    vector_retriever = vector_store.as_retriever(
        search_type="mmr",
        search_kwargs=search_kwargs,
    )
    vector_docs = vector_retriever.invoke(query)

    # 2. BM25 keyword search
    keyword_docs = _bm25_search(query, k=k * 3)

    # 3. Reciprocal Rank Fusion
    merged = _rrf_fusion(
        vector_docs,
        keyword_docs,
        k=k * 2,  # Fetch more candidates for re-ranking
        vector_weight=vector_weight,
        keyword_weight=keyword_weight,
    )

    # 4. Cross-encoder re-ranking
    if use_reranker and len(merged) > k:
        merged = rerank_documents(query, merged, top_k=k)

    return merged


def _rrf_fusion(
    vector_docs: list[Document],
    keyword_docs: list[Document],
    k: int = 4,
    vector_weight: float = 0.5,
    keyword_weight: float = 0.5,
    rrf_k: int = 60,
) -> list[Document]:
    """
    Reciprocal Rank Fusion — merges two ranked lists into one.
    Each document's score = sum of weighted 1/(rank + rrf_k) from each list.
    """
    scores: dict[str, float] = {}
    doc_map: dict[str, Document] = {}

    def _doc_key(doc: Document) -> str:
        """Use page_content hash as the document key for dedup."""
        return str(hash(doc.page_content[:200]))

    # Score vector results
    for rank, doc in enumerate(vector_docs, start=1):
        key = _doc_key(doc)
        scores[key] = scores.get(key, 0) + vector_weight / (rank + rrf_k)
        doc_map[key] = doc

    # Score keyword results
    for rank, doc in enumerate(keyword_docs, start=1):
        key = _doc_key(doc)
        scores[key] = scores.get(key, 0) + keyword_weight / (rank + rrf_k)
        doc_map[key] = doc

    # Sort by fused score and return top-k
    sorted_keys = sorted(scores.keys(), key=lambda x: scores[x], reverse=True)
    return [doc_map[key] for key in sorted_keys[:k]]


def reset_vector_store():
    """
    Reset the vector store singleton (e.g., after settings change).
    """
    global _vector_store, _doc_corpus, _doc_list
    _vector_store = None
    _doc_corpus = []
    _doc_list = []
    from app.core.kb_manager import reset_kb_registry
    reset_kb_registry()


def add_documents(settings: Settings, chunks: list) -> int:
    """
    Add document chunks to the vector store.
    Returns the number of chunks added.
    """
    global _doc_corpus, _doc_list

    vector_store = get_vector_store(settings)
    vector_store.add_documents(chunks)

    # Update BM25 corpus
    _doc_list.extend(chunks)
    _doc_corpus.extend([c.page_content for c in chunks])

    return len(chunks)


def search_documents(settings: Settings, query: str, k: int = 4) -> list:
    """
    Hybrid search for relevant document chunks.
    Uses RRF fusion of vector MMR + BM25 keyword search.
    """
    return hybrid_search(settings, query, k=k)


def delete_document_chunks(settings: Settings, filename: str) -> int:
    """
    Delete all chunks for a given document filename.
    Returns the number of chunks deleted.
    """
    global _doc_corpus, _doc_list

    vector_store = get_vector_store(settings)
    collection = vector_store._collection
    results = collection.get(
        where={"source": filename},
        include=["metadatas"],
    )
    ids_to_delete = results.get("ids", [])

    if ids_to_delete:
        collection.delete(ids=ids_to_delete)

    # Rebuild BM25 corpus
    _rebuild_corpus()

    return len(ids_to_delete)


def get_document_list(settings: Settings) -> list[dict]:
    """
    Get a list of unique documents in the vector store with metadata.
    Counts chunks per source to report accurate chunk_count.
    """
    vector_store = get_vector_store(settings)
    collection = vector_store._collection
    results = collection.get(include=["metadatas"])

    if not results["metadatas"]:
        return []

    # Count chunks per source and collect metadata
    source_stats: dict[str, dict] = {}
    for metadata in results["metadatas"]:
        source = metadata.get("source", "unknown")
        if source not in source_stats:
            source_stats[source] = {"count": 0, "metadata": metadata}
        source_stats[source]["count"] += 1

    return [
        {
            "filename": src,
            "metadata": stats["metadata"],
            "chunk_count": stats["count"],
        }
        for src, stats in source_stats.items()
    ]
