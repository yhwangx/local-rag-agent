import os

from langchain_community.embeddings import HuggingFaceEmbeddings
from langchain_ollama import OllamaEmbeddings
from app.config import Settings


# Cache the embedding model so we don't re-load every time
_embeddings = None
_provider = None  # "huggingface" or "ollama"


def get_embeddings(settings: Settings):
    """
    Get the embedding model.

    Default: BAAI/bge-small-zh-v1.5 via HuggingFace — fast on CPU (24M params),
    specialized for Chinese retrieval, supports batch encoding.

    Set EMBEDDING_PROVIDER=ollama in .env to use Ollama instead.
    """
    global _embeddings, _provider

    if _embeddings is not None:
        return _embeddings

    provider = getattr(settings, 'embedding_provider', None) or os.environ.get('EMBEDDING_PROVIDER', 'huggingface')

    if provider == "huggingface":
        _embeddings = _load_huggingface_embeddings(settings)
        _provider = "huggingface"
    else:
        _embeddings = _load_ollama_embeddings(settings)
        _provider = "ollama"

    return _embeddings


def _load_huggingface_embeddings(settings: Settings):
    """Load a lightweight Chinese-optimized embedding model via HuggingFace."""
    model_name = getattr(settings, 'hf_embedding_model', None) or "BAAI/bge-small-zh-v1.5"

    return HuggingFaceEmbeddings(
        model_name=model_name,
        model_kwargs={"device": "cpu"},
        encode_kwargs={
            "normalize_embeddings": True,
            "batch_size": 32,
        },
    )


def _load_ollama_embeddings(settings: Settings):
    """Load embedding model via Ollama server (fallback option)."""
    embeddings = OllamaEmbeddings(
        base_url=settings.ollama_base_url,
        model=settings.embedding_model,
    )
    embeddings.embed_query("test")
    return embeddings


def reset_embeddings():
    """Reset cached embedding model (e.g., after settings change)."""
    global _embeddings, _provider
    _embeddings = None
    _provider = None
