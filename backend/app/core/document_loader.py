import os
import uuid
from langchain_community.document_loaders import (
    PyPDFLoader,
    TextLoader,
    CSVLoader,
    Docx2txtLoader,
)
from langchain_text_splitters import RecursiveCharacterTextSplitter
from app.config import Settings


def _load_markdown(file_path: str) -> list:
    """Load a markdown file using the built-in TextLoader."""
    loader = TextLoader(file_path, encoding="utf-8")
    return loader.load()


def _get_file_extension(filename: str) -> str:
    return os.path.splitext(filename)[1].lower()


def load_and_chunk_file(
    file_path: str,
    filename: str,
    settings: Settings,
) -> list:
    """
    Load a document file and split it into chunks.
    Returns a list of LangChain Document objects.
    """
    ext = _get_file_extension(filename)

    loader_map = {
        ".pdf": PyPDFLoader,
        ".txt": TextLoader,
        ".md": _load_markdown,
        ".csv": CSVLoader,
        ".docx": Docx2txtLoader,
    }

    loader_fn = loader_map.get(ext)
    if loader_fn is None:
        raise ValueError(f"Unsupported file type: {ext}")

    result = loader_fn(file_path)
    documents = result if isinstance(result, list) else result.load()

    # Add filename metadata to each document
    for i, doc in enumerate(documents):
        doc.metadata["source"] = filename
        doc.metadata["chunk_index"] = i

    text_splitter = RecursiveCharacterTextSplitter(
        chunk_size=settings.chunk_size,
        chunk_overlap=settings.chunk_overlap,
        separators=["\n\n", "\n", "。", ".", " ", ""],
        length_function=len,
    )

    chunks = text_splitter.split_documents(documents)

    # Assign unique IDs to chunks
    for i, chunk in enumerate(chunks):
        chunk_id = f"{filename}_{uuid.uuid4().hex[:8]}"
        chunk.metadata["chunk_id"] = chunk_id
        chunk.metadata["chunk_index"] = i

    return chunks


def get_supported_extensions() -> list[str]:
    return [".pdf", ".txt", ".md", ".csv", ".docx"]
