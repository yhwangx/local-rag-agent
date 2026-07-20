from fastapi import APIRouter, Depends
from app.config import get_settings, Settings
from app.tools.registry import list_tool_names
from app.models.settings import AppSettings, SettingsUpdateRequest

router = APIRouter(tags=["tools & settings"])


@router.get("/api/tools")
async def list_tools():
    """List all available tools."""
    return {"tools": list_tool_names()}


@router.get("/api/settings", response_model=AppSettings)
async def get_settings(settings: Settings = Depends(get_settings)):
    """Get current application settings."""
    return AppSettings(
        ollama_base_url=settings.ollama_base_url,
        llm_model=settings.llm_model,
        embedding_model=settings.embedding_model,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        temperature=settings.temperature,
        max_tokens=settings.max_tokens,
    )


@router.put("/api/settings", response_model=AppSettings)
async def update_settings(
    req: SettingsUpdateRequest,
    settings: Settings = Depends(get_settings),
):
    """Update application settings."""
    from app.core.vector_store import reset_vector_store

    if req.ollama_base_url is not None:
        settings.ollama_base_url = req.ollama_base_url
    if req.llm_model is not None:
        settings.llm_model = req.llm_model
    if req.embedding_model is not None:
        settings.embedding_model = req.embedding_model
        reset_vector_store()  # Reset to pick up new embedding model
    if req.chunk_size is not None:
        settings.chunk_size = req.chunk_size
    if req.chunk_overlap is not None:
        settings.chunk_overlap = req.chunk_overlap
    if req.temperature is not None:
        settings.temperature = req.temperature
    if req.max_tokens is not None:
        settings.max_tokens = req.max_tokens

    return AppSettings(
        ollama_base_url=settings.ollama_base_url,
        llm_model=settings.llm_model,
        embedding_model=settings.embedding_model,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        temperature=settings.temperature,
        max_tokens=settings.max_tokens,
    )
