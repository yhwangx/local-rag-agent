from pydantic_settings import BaseSettings
from functools import lru_cache
import os


class Settings(BaseSettings):
    # Ollama
    ollama_base_url: str = "http://localhost:11434"
    llm_model: str = "qwen2.5:3b"
    embedding_model: str = "qwen3-embedding:0.6b"

    # Chunking
    chunk_size: int = 1000
    chunk_overlap: int = 200

    # Generation
    temperature: float = 0.7
    max_tokens: int = 4096

    # Storage
    chroma_persist_dir: str = "./data/chroma"
    documents_dir: str = "./data/documents"

    # Server
    host: str = "0.0.0.0"
    port: int = 8000

    class Config:
        env_file = ".env"
        env_file_encoding = "utf-8"


@lru_cache()
def get_settings() -> Settings:
    return Settings()
