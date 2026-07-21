from pydantic_settings import BaseSettings
from functools import lru_cache
import os


class Settings(BaseSettings):
    # Ollama
    ollama_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen2.5:3b"
    embedding_model: str = "qllama/bge-small-zh-v1.5:latest"
    embedding_provider: str = "ollama"
    hf_embedding_model: str = "BAAI/bge-small-zh-v1.5"

    # Chunking
    chunk_size: int = 1000
    chunk_overlap: int = 200

    # Generation
    temperature: float = 0.7
    max_tokens: int = 4096

    # Storage
    chroma_persist_dir: str = "./data/chroma"
    documents_dir: str = "./data/documents"

    # Agent
    agent_search_mode: str = "local_only"  # "local_only" | "local_first"

    # Reranker
    reranker_model: str = "BAAI/bge-reranker-v2-m3"

    # Server
    host: str = "0.0.0.0"
    port: int = 8000

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
