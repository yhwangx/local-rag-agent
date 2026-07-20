"""Knowledge base manager — multi-collection support for organizing documents."""

import os
import uuid
from datetime import datetime, timezone
from typing import Optional
from langchain_chroma import Chroma
from app.config import Settings
from app.core.embeddings import get_embeddings


# Registry: collection_name -> Chroma instance
_kb_registry: dict[str, Chroma] = {}
# Active collection name
_active_kb: str = "default"


def _get_kb_dir(settings: Settings) -> str:
    """Root directory for knowledge base collections."""
    kb_dir = os.path.join(settings.chroma_persist_dir, "collections")
    os.makedirs(kb_dir, exist_ok=True)
    return kb_dir


def list_knowledge_bases(settings: Settings) -> list[dict]:
    """List all knowledge base collections with metadata."""
    kb_dir = _get_kb_dir(settings)
    if not os.path.exists(kb_dir):
        return []

    collections = []
    for name in os.listdir(kb_dir):
        coll_path = os.path.join(kb_dir, name)
        if os.path.isdir(coll_path) and not name.startswith("."):
            # Count documents in this collection
            try:
                vs = _get_or_load_collection(settings, name)
                count = vs._collection.count()
            except Exception:
                count = 0

            collections.append({
                "name": name,
                "document_count": count,
                "created_at": datetime.fromtimestamp(
                    os.path.getctime(coll_path), tz=timezone.utc
                ).isoformat(),
            })

    # Sort by creation time, newest first
    collections.sort(key=lambda c: c["created_at"], reverse=True)
    return collections


def create_knowledge_base(settings: Settings, name: str) -> dict:
    """Create a new knowledge base collection."""
    # Sanitize name
    safe_name = name.strip().replace(" ", "_").lower()
    if not safe_name:
        raise ValueError("Knowledge base name cannot be empty")

    existing = list_knowledge_bases(settings)
    if any(c["name"] == safe_name for c in existing):
        raise ValueError(f"Knowledge base '{safe_name}' already exists")

    # Pre-warm the collection
    _get_or_load_collection(settings, safe_name)

    return {"name": safe_name, "message": f"Knowledge base '{safe_name}' created"}


def delete_knowledge_base(settings: Settings, name: str) -> bool:
    """Delete a knowledge base collection and all its data."""
    global _active_kb

    if name == "default":
        raise ValueError("Cannot delete the default knowledge base")

    # Remove from registry
    if name in _kb_registry:
        try:
            _kb_registry[name]._collection.delete()
        except Exception:
            pass
        del _kb_registry[name]

    # Remove persisted directory
    import shutil
    kb_dir = os.path.join(_get_kb_dir(settings), name)
    if os.path.exists(kb_dir):
        shutil.rmtree(kb_dir)

    # Reset active KB if it was just deleted
    if _active_kb == name:
        _active_kb = "default"

    return True


def set_active_kb(name: str):
    """Set the active knowledge base."""
    global _active_kb
    _active_kb = name


def get_active_kb() -> str:
    """Get the currently active knowledge base name."""
    return _active_kb


def _get_or_load_collection(settings: Settings, name: str) -> Chroma:
    """Get or create a Chroma collection for a given KB name."""
    if name in _kb_registry:
        return _kb_registry[name]

    embeddings = get_embeddings(settings)
    persist_path = os.path.join(_get_kb_dir(settings), name)
    os.makedirs(persist_path, exist_ok=True)

    vs = Chroma(
        collection_name=f"kb_{name}",
        embedding_function=embeddings,
        persist_directory=persist_path,
    )

    _kb_registry[name] = vs
    return vs


def get_collection_for_active_kb(settings: Settings) -> Chroma:
    """Get the Chroma collection for the currently active knowledge base."""
    return _get_or_load_collection(settings, _active_kb)


def reset_kb_registry():
    """Clear the KB registry (e.g., after settings change)."""
    global _kb_registry
    _kb_registry = {}
