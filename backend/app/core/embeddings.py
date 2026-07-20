from langchain_ollama import OllamaEmbeddings
from langchain_community.embeddings import HuggingFaceEmbeddings
from app.config import Settings


def get_embeddings(settings: Settings):
    """
    Get the embedding model. Tries Ollama first, falls back to HuggingFace.
    """
    try:
        embeddings = OllamaEmbeddings(
            base_url=settings.ollama_base_url,
            model=settings.embedding_model,
        )
        # Quick validation
        embeddings.embed_query("test")
        return embeddings
    except Exception:
        # Fallback to local HuggingFace embeddings
        return HuggingFaceEmbeddings(
            model_name="sentence-transformers/all-MiniLM-L6-v2",
            model_kwargs={"device": "cpu"},
            encode_kwargs={"normalize_embeddings": True},
        )
