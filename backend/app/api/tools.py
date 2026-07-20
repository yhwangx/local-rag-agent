from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel
from app.config import get_settings, Settings
from app.tools.registry import list_tool_names
from app.models.settings import AppSettings, SettingsUpdateRequest
from app.core.kb_manager import (
    list_knowledge_bases,
    create_knowledge_base,
    delete_knowledge_base,
    set_active_kb,
    get_active_kb,
)

router = APIRouter(tags=["tools & settings"])


# ── KB management models ────────────────────────────────────────


class CreateKBRequest(BaseModel):
    name: str


class SwitchKBRequest(BaseModel):
    name: str


# ── Tools ────────────────────────────────────────────────────────


@router.get("/api/tools")
async def list_tools(settings: Settings = Depends(get_settings)):
    """List all available tools."""
    return {"tools": list_tool_names(settings)}


# ── Knowledge Bases ──────────────────────────────────────────────


@router.get("/api/kb")
async def get_knowledge_bases(settings: Settings = Depends(get_settings)):
    """List all knowledge bases and the active one."""
    kbs = list_knowledge_bases(settings)
    active = get_active_kb()
    return {
        "knowledge_bases": kbs,
        "active": active,
    }


@router.post("/api/kb")
async def create_kb(
    req: CreateKBRequest,
    settings: Settings = Depends(get_settings),
):
    """Create a new knowledge base."""
    try:
        result = create_knowledge_base(settings, req.name)
        return result
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.delete("/api/kb/{name}")
async def delete_kb(
    name: str,
    settings: Settings = Depends(get_settings),
):
    """Delete a knowledge base and all its documents."""
    try:
        delete_knowledge_base(settings, name)
        return {"success": True, "message": f"Deleted knowledge base '{name}'"}
    except ValueError as e:
        raise HTTPException(status_code=400, detail=str(e))


@router.post("/api/kb/switch")
async def switch_kb(
    req: SwitchKBRequest,
    settings: Settings = Depends(get_settings),
):
    """Switch the active knowledge base."""
    # Verify it exists
    kbs = [kb["name"] for kb in list_knowledge_bases(settings)]
    if req.name != "default" and req.name not in kbs:
        raise HTTPException(status_code=404, detail=f"Knowledge base '{req.name}' not found")

    set_active_kb(req.name)
    # Reset vector store to force reload with new collection
    from app.core.vector_store import reset_vector_store
    reset_vector_store()

    return {"active": req.name, "message": f"Switched to knowledge base '{req.name}'"}


# ── Settings ─────────────────────────────────────────────────────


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
        agent_search_mode=settings.agent_search_mode,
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
        reset_vector_store()
    if req.chunk_size is not None:
        settings.chunk_size = req.chunk_size
    if req.chunk_overlap is not None:
        settings.chunk_overlap = req.chunk_overlap
    if req.temperature is not None:
        settings.temperature = req.temperature
    if req.max_tokens is not None:
        settings.max_tokens = req.max_tokens
    if req.agent_search_mode is not None:
        settings.agent_search_mode = req.agent_search_mode

    return AppSettings(
        ollama_base_url=settings.ollama_base_url,
        llm_model=settings.llm_model,
        embedding_model=settings.embedding_model,
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        temperature=settings.temperature,
        max_tokens=settings.max_tokens,
        agent_search_mode=settings.agent_search_mode,
    )
