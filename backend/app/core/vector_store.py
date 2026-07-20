import os
from langchain_chroma import Chroma
from app.config import Settings
from app.core.embeddings import get_embeddings


_vector_store: Chroma | None = None


def _get_collection_name() -> str:
    return "local_rag_documents"


def _get_persist_path(settings: Settings) -> str:
    persist = settings.chroma_persist_dir
    os.makedirs(persist, exist_ok=True)
    return persist


def get_vector_store(settings: Settings) -> Chroma:
    """
    Get or create the Chroma vector store singleton.
    """
    global _vector_store

    if _vector_store is not None:
        return _vector_store

    embeddings = get_embeddings(settings)
    persist_path = _get_persist_path(settings)

    _vector_store = Chroma(
        collection_name=_get_collection_name(),
        embedding_function=embeddings,
        persist_directory=persist_path,
    )

    return _vector_store


def reset_vector_store():
    """
    Reset the vector store singleton (e.g., after settings change).
    """
    global _vector_store
    _vector_store = None


def add_documents(settings: Settings, chunks: list) -> int:
    """
    Add document chunks to the vector store.
    Returns the number of chunks added.
    """
    vector_store = get_vector_store(settings)
    vector_store.add_documents(chunks)
    return len(chunks)


def search_documents(settings: Settings, query: str, k: int = 4) -> list:
    """
    Search for relevant document chunks.
    Uses MMR for diverse results.
    """
    vector_store = get_vector_store(settings)
    retriever = vector_store.as_retriever(
        search_type="mmr",
        search_kwargs={"k": k, "fetch_k": k * 5},
    )
    return retriever.invoke(query)


def delete_document_chunks(settings: Settings, filename: str) -> int:
    """
    Delete all chunks for a given document filename.
    Returns the number of chunks deleted.
    """
    vector_store = get_vector_store(settings)
    # Get all document IDs matching the source filename
    collection = vector_store._collection
    results = collection.get(
        where={"source": filename},
        include=["metadatas"],
    )
    ids_to_delete = results.get("ids", [])

    if ids_to_delete:
        collection.delete(ids=ids_to_delete)

    return len(ids_to_delete)


def get_document_list(settings: Settings) -> list[dict]:
    """
    Get a list of unique documents in the vector store with metadata.
    """
    vector_store = get_vector_store(settings)
    collection = vector_store._collection
    results = collection.get(include=["metadatas"])

    if not results["metadatas"]:
        return []

    # Deduplicate by source filename
    seen = {}
    for metadata in results["metadatas"]:
        source = metadata.get("source", "unknown")
        if source not in seen:
            seen[source] = metadata

    return [{"filename": src, "metadata": meta} for src, meta in seen.items()]
