import os
import uuid
import asyncio
import logging
from typing import Optional
from datetime import datetime
from fastapi import APIRouter, UploadFile, File, HTTPException, Depends, BackgroundTasks
from pydantic import BaseModel
from app.config import get_settings, Settings
from app.models.document import DocumentInfo, DocumentUploadResponse
from app.core.document_loader import load_and_chunk_file, get_supported_extensions
from app.core.vector_store import add_documents, get_document_list, delete_document_chunks
from app.core.document_summarizer import generate_document_summary

logger = logging.getLogger(__name__)

router = APIRouter(prefix="/api/documents", tags=["documents"])

# ── Async processing state ──────────────────────────────────────
# In-memory task tracker. For production, use Redis or SQLite.
_task_store: dict[str, dict] = {}


async def _process_document(
    file_path: str,
    filename: str,
    settings: Settings,
    task_id: str,
):
    """Background task: chunk and embed a document, updating progress."""
    _task_store[task_id] = {"status": "processing", "progress": 0, "filename": filename}

    try:
        # Chunking (usually fast)
        _task_store[task_id]["progress"] = 30
        chunks = load_and_chunk_file(file_path, filename, settings)

        # Embedding + storing (slow: ~90% of work)
        _task_store[task_id]["progress"] = 50
        total = len(chunks)
        for i, chunk in enumerate(chunks):
            add_documents(settings, [chunk])
            progress = 50 + int((i + 1) / total * 45)
            _task_store[task_id]["progress"] = min(progress, 95)
            await asyncio.sleep(0)

        # Generate document summary
        _task_store[task_id]["progress"] = 95
        first_content = chunks[0].page_content if chunks else ""
        summary = await generate_document_summary(settings, first_content)

        _task_store[task_id] = {
            "status": "completed",
            "progress": 100,
            "filename": filename,
            "chunk_count": total,
            "summary": summary.get("summary", "") if summary else "",
            "keywords": summary.get("keywords", "") if summary else "",
        }
    except Exception as e:
        _task_store[task_id] = {
            "status": "error",
            "progress": 0,
            "filename": filename,
            "error": str(e),
        }
        # Keep file on disk so the frontend can still list it


class ImportDirRequest(BaseModel):
    path: str  # 本地目录的绝对路径


class ImportDirTaskResponse(BaseModel):
    task_id: str
    message: str
    files_found: int


@router.post("/import-dir", response_model=ImportDirTaskResponse)
async def import_from_directory(
    req: ImportDirRequest,
    background_tasks: BackgroundTasks,
    settings: Settings = Depends(get_settings),
):
    """
    Import all supported documents from a local directory into the knowledge base.
    Processing runs in the background. Check progress via GET /api/documents/status/{task_id}.
    """
    target_dir = req.path

    if not os.path.exists(target_dir):
        raise HTTPException(status_code=400, detail=f"Directory not found: {target_dir}")

    if not os.path.isdir(target_dir):
        raise HTTPException(status_code=400, detail=f"Path is not a directory: {target_dir}")

    supported_exts = tuple(get_supported_extensions())

    files_to_import = []
    for root, dirs, filenames in os.walk(target_dir):
        for fname in filenames:
            if fname.lower().endswith(supported_exts):
                files_to_import.append(os.path.join(root, fname))

    if not files_to_import:
        return ImportDirTaskResponse(
            task_id="",
            message=f"No supported files found. Supported: {', '.join(supported_exts)}",
            files_found=0,
        )

    task_id = uuid.uuid4().hex[:12]
    _task_store[task_id] = {"status": "pending", "progress": 0, "filename": f"{len(files_to_import)} files"}

    # Copy files and enqueue background processing
    doc_dir = settings.documents_dir
    os.makedirs(doc_dir, exist_ok=True)

    async def _process_all():
        total_chunks = 0
        for file_path in files_to_import:
            filename = os.path.basename(file_path)
            # Copy file to managed docs dir
            safe_filename = f"{uuid.uuid4().hex[:8]}_{filename}"
            dest_path = os.path.join(doc_dir, safe_filename)

            import shutil
            shutil.copy2(file_path, dest_path)

            try:
                chunks = load_and_chunk_file(dest_path, filename, settings)
                chunk_count = add_documents(settings, chunks)
                total_chunks += chunk_count
            except Exception as e:
                logger.exception("Failed to process imported file %s", dest_path)

        _task_store[task_id] = {
            "status": "completed",
            "progress": 100,
            "filename": f"{len(files_to_import)} files",
            "chunk_count": total_chunks,
        }

    background_tasks.add_task(_process_all)

    return ImportDirTaskResponse(
        task_id=task_id,
        message=f"Processing {len(files_to_import)} files in background",
        files_found=len(files_to_import),
    )


@router.get("/status/{task_id}")
async def get_task_status(task_id: str):
    """Get the status of an async document processing task."""
    task = _task_store.get(task_id)
    if task is None:
        raise HTTPException(status_code=404, detail="Task not found")
    return {"task_id": task_id, **task}


@router.post("/upload", response_model=dict)
async def upload_document(
    file: UploadFile = File(...),
    background_tasks: BackgroundTasks = None,
    settings: Settings = Depends(get_settings),
    async_mode: bool = True,
):
    """
    Upload a document. Processing can be synchronous or async.

    - **async_mode=true** (default): Returns a task_id immediately. Check progress via
      GET /api/documents/status/{task_id}.
    - **async_mode=false**: Process synchronously and return the result directly.
    """
    if not file.filename:
        raise HTTPException(status_code=400, detail="No file provided")

    ext = os.path.splitext(file.filename)[1].lower()
    if ext not in get_supported_extensions():
        raise HTTPException(
            status_code=400,
            detail=f"Unsupported file type: {ext}. Supported: {', '.join(get_supported_extensions())}",
        )

    # Save file
    doc_dir = settings.documents_dir
    os.makedirs(doc_dir, exist_ok=True)

    safe_filename = f"{uuid.uuid4().hex[:8]}_{file.filename}"
    file_path = os.path.join(doc_dir, safe_filename)

    content = await file.read()
    with open(file_path, "wb") as f:
        f.write(content)

    file_size = len(content)

    if async_mode:
        task_id = uuid.uuid4().hex[:12]
        _task_store[task_id] = {"status": "pending", "progress": 0, "filename": file.filename}

        if background_tasks is not None:
            background_tasks.add_task(
                _process_document, file_path, file.filename, settings, task_id
            )
        else:
            # No background tasks available — run inline in a fire-and-forget manner
            asyncio.create_task(_process_document(file_path, file.filename, settings, task_id))

        return {
            "success": True,
            "task_id": task_id,
            "message": f"Processing '{file.filename}' in background",
            "filename": file.filename,
        }

    else:
        # Synchronous processing
        try:
            chunks = load_and_chunk_file(file_path, file.filename, settings)
            chunk_count = add_documents(settings, chunks)

            doc_info = DocumentInfo(
                id=safe_filename,
                filename=file.filename,
                file_type=ext,
                size_bytes=file_size,
                chunk_count=chunk_count,
                uploaded_at=datetime.now(),
            )

            return DocumentUploadResponse(
                success=True,
                message=f"Successfully ingested {file.filename} ({chunk_count} chunks)",
                document=doc_info,
            ).model_dump()

        except Exception as e:
            if os.path.exists(file_path):
                os.remove(file_path)
            raise HTTPException(status_code=500, detail=f"Failed to process document: {str(e)}")


@router.get("")
async def list_documents(settings: Settings = Depends(get_settings)):
    """List all ingested documents.

    Uses both Chroma vector store AND filesystem scan as data sources.
    This ensures documents are visible even if Chroma processing hasn't
    completed yet (or failed after saving the file).
    """
    docs = get_document_list(settings)

    doc_dir = settings.documents_dir
    result = []
    seen_filenames: set[str] = set()  # Track filenames already matched from Chroma

    # ── Pass 1: Match Chroma records with disk files ──
    orphan_sources: list[str] = []
    if os.path.exists(doc_dir):
        disk_files = os.listdir(doc_dir)
    else:
        disk_files = []

    for doc in docs:
        filename = doc["filename"]
        file_path = None
        file_size = 0
        doc_id = None

        # Try to find the disk file by matching suffix: {uuid8}_{filename}
        for f in disk_files:
            # filename convention: {uuid8}_{original_filename}
            # The original filename is the part after the first 9 chars (8 hex + '_')
            if len(f) > 9 and f[8] == '_' and f[9:] == filename:
                file_path = os.path.join(doc_dir, f)
                file_size = os.path.getsize(file_path)
                doc_id = f
                break
            # Fallback: legacy suffix matching
            elif f.endswith(f"_{filename}"):
                file_path = os.path.join(doc_dir, f)
                file_size = os.path.getsize(file_path)
                doc_id = f
                break

        if file_path is None:
            orphan_sources.append(filename)
            continue

        seen_filenames.add(filename)
        result.append(DocumentInfo(
            id=doc_id or filename,
            filename=filename,
            file_type=os.path.splitext(filename)[1].lower(),
            size_bytes=file_size,
            chunk_count=doc.get("chunk_count", 0),
            uploaded_at=datetime.fromtimestamp(os.path.getmtime(file_path)),
        ))

    # ── Pass 2: Add disk files not yet in Chroma ──
    for f in disk_files:
        # Parse filename: {uuid8}_{original_filename}
        if len(f) > 9 and f[8] == '_':
            original_name = f[9:]
        else:
            original_name = f  # Legacy file, use as-is

        if original_name in seen_filenames:
            continue

        file_path = os.path.join(doc_dir, f)
        try:
            file_size = os.path.getsize(file_path)
        except OSError:
            continue

        result.append(DocumentInfo(
            id=f,
            filename=original_name,
            file_type=os.path.splitext(original_name)[1].lower(),
            size_bytes=file_size,
            chunk_count=0,  # Not yet processed by Chroma
            uploaded_at=datetime.fromtimestamp(os.path.getmtime(file_path)),
        ))
        seen_filenames.add(original_name)

    # ── Clean up orphaned vector records (Chroma entry with no disk file) ──
    for source in orphan_sources:
        delete_document_chunks(settings, source)

    return {"documents": result}


@router.delete("/{doc_id}")
async def delete_document(
    doc_id: str,
    settings: Settings = Depends(get_settings),
):
    """Delete a document and its vector embeddings."""
    file_path = os.path.join(settings.documents_dir, doc_id)

    # Extract original filename from doc_id (format: {uuid}_{filename})
    parts = doc_id.split("_", 1)
    original_filename = parts[1] if len(parts) > 1 else doc_id

    # Delete file from disk if it exists
    file_deleted = False
    if os.path.exists(file_path):
        os.remove(file_path)
        file_deleted = True

    # Always clean up vector store chunks, even if file is missing
    chunks_deleted = delete_document_chunks(settings, original_filename)

    if not file_deleted and chunks_deleted == 0:
        raise HTTPException(status_code=404, detail="Document not found")

    return {
        "success": True,
        "message": f"Deleted {original_filename} ({chunks_deleted} chunks removed)"
        + (" (file was already missing from disk)" if not file_deleted else ""),
    }
