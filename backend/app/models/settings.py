from pydantic import BaseModel
from typing import Optional
from app.config import Settings


class AppSettings(BaseModel):
    ollama_base_url: str
    llm_model: str
    embedding_model: str
    available_models: list[str] = []
    chunk_size: int
    chunk_overlap: int
    temperature: float
    max_tokens: int


class SettingsUpdateRequest(BaseModel):
    ollama_base_url: Optional[str] = None
    llm_model: Optional[str] = None
    embedding_model: Optional[str] = None
    chunk_size: Optional[int] = None
    chunk_overlap: Optional[int] = None
    temperature: Optional[float] = None
    max_tokens: Optional[int] = None
