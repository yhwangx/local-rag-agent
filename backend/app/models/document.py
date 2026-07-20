from pydantic import BaseModel, Field
from typing import Optional
from datetime import datetime


class DocumentInfo(BaseModel):
    id: str
    filename: str
    file_type: str
    size_bytes: int
    chunk_count: int
    uploaded_at: datetime


class DocumentUploadResponse(BaseModel):
    success: bool
    message: str
    document: Optional[DocumentInfo] = None
