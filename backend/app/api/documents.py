import os
import uuid
import aiofiles
from datetime import datetime
from fastapi import APIRouter, UploadFile, File, HTTPException, Depends
from pydantic import BaseModel
from app.config import get_settings, Settings
from app.models.document import DocumentInfo, DocumentUploadResponse
from app.core.document_loader import load_and_chunk_file, get_supported_extensions
from app.core.vector_store import add_documents, get_document_list, delete_document_chunks

router = APIRouter(prefix="/api/documents", tags=["documents"])


class ImportDirRequest(BaseModel):
    path: str  # 本地目录的绝对路径


@router.post("/import-dir")
async def import_from_directory(
    req: ImportDirRequest,
    settings: Settings = Depends(get_settings),
):
    """
    Import all supported documents from a local directory into the knowledge base.
    Provide an absolute path like D:\\my_docs or /home/user/docs.
    """
    target_dir = req.path

    if not os.path.exists(target_dir):
        raise HTTPException(status_code=400, detail=f"Directory not found: {target_dir}")

    if not os.path.isdir(target_dir):
        raise HTTPException(status_code=400, detail=f"Path is not a directory: {target_dir}")

    supported_exts = tuple(get_supported_extensions())

    # Find all supported files recursively
    files_to_import = []
    for root, dirs, filenames in os.walk(target_dir):
        for fname in filenames:
            if fname.lower().endswith(supported_exts):
                files_to_import.append(os.path.join(root, fname))

    if not files_to_import:
        return {
            "success": True,
            "message": f"No supported files found in {target_dir}. Supported: {', '.join(supported_exts)}",
            "imported": [],
            "total_found": 0,
        }

    results = []
    errors = []
    total_chunks = 0

    for file_path in files_to_import:
        filename = os.path.basename(file_path)
        rel_path = os.path.relpath(file_path, target_dir)

        try:
            chunks = load_and_chunk_file(file_path, filename, settings)
            chunk_count = add_documents(settings, chunks)
            total_chunks += chunk_count

            # Copy file to managed docs dir
            doc_dir = settings.documents_dir
            os.makedirs(doc_dir, exist_ok=True)
            safe_filename = f"{uuid.uuid4().hex[:8]}_{filename}"
            dest_path = os.path.join(doc_dir, safe_filename)

            import shutil
            shutil.copy2(file_path, dest_path)

            results.append({
                "filename": filename,
                "relative_path": rel_path,
                "chunks": chunk_count,
                "status": "ok",
            })
        except Exception as e:
            errors.append({
                "filename": filename,
                "relative_path": rel_path,
                "error": str(e),
                "status": "error",
            })

    return {
        "success": True,
        "message": f"Imported {len(results)} files ({total_chunks} chunks total), {len(errors)} errors",
        "source_dir": target_dir,
        "total_found": len(files_to_import),
        "imported": results,
        "errors": errors,
    }


@router.post("/upload", response_model=DocumentUploadResponse)
async def upload_document(
    file: UploadFile = File(...),
    settings: Settings = Depends(get_settings),
):
    """Upload a document, chunk it, and store embeddings."""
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

    # Use unique filename to avoid conflicts
    safe_filename = f"{uuid.uuid4().hex[:8]}_{file.filename}"
    file_path = os.path.join(doc_dir, safe_filename)

    async with aiofiles.open(file_path, "wb") as f:
        content = await file.read()
        await f.write(content)

    file_size = len(content)

    try:
        # Load and chunk
        chunks = load_and_chunk_file(file_path, file.filename, settings)

        # Store in vector store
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
        )

    except Exception as e:
        # Clean up file on error
        if os.path.exists(file_path):
            os.remove(file_path)
        raise HTTPException(status_code=500, detail=f"Failed to process document: {str(e)}")


@router.get("")
async def list_documents(settings: Settings = Depends(get_settings)):
    """List all ingested documents."""
    docs = get_document_list(settings)

    doc_dir = settings.documents_dir
    result = []
    for doc in docs:
        filename = doc["filename"]
        # Find actual file
        file_path = None
        file_size = 0
        doc_id = None
        if os.path.exists(doc_dir):
            for f in os.listdir(doc_dir):
                if f.endswith(f"_{filename}"):
                    file_path = os.path.join(doc_dir, f)
                    file_size = os.path.getsize(file_path)
                    doc_id = f
                    break

        result.append(DocumentInfo(
            id=doc_id or filename,
            filename=filename,
            file_type=os.path.splitext(filename)[1].lower(),
            size_bytes=file_size,
            chunk_count=doc["metadata"].get("chunk_count", 0),
            uploaded_at=datetime.fromtimestamp(
                os.path.getmtime(file_path) if file_path else 0
            ),
        ))

    return {"documents": result}


@router.delete("/{doc_id}")
async def delete_document(
    doc_id: str,
    settings: Settings = Depends(get_settings),
):
    """Delete a document and its vector embeddings."""
    # Delete file
    file_path = os.path.join(settings.documents_dir, doc_id)
    if os.path.exists(file_path):
        # Extract original filename for vector deletion
        # doc_id format: uuid8_original_filename
        parts = doc_id.split("_", 1)
        original_filename = parts[1] if len(parts) > 1 else doc_id

        os.remove(file_path)

        # Delete from vector store
        chunks_deleted = delete_document_chunks(settings, original_filename)

        return {
            "success": True,
            "message": f"Deleted {original_filename} ({chunks_deleted} chunks removed)",
        }

    raise HTTPException(status_code=404, detail="Document not found")
