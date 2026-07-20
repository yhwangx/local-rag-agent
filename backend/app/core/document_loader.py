import os
import uuid
from typing import Optional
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


def _load_html(file_path: str) -> list:
    """Load an HTML file, extracting text with BeautifulSoup."""
    from langchain_community.document_loaders import BSHTMLLoader
    loader = BSHTMLLoader(file_path)
    return loader.load()


def _load_pptx(file_path: str) -> list:
    """Load a PowerPoint file, extracting text from each slide."""
    from pptx import Presentation
    from langchain_core.documents import Document

    prs = Presentation(file_path)
    documents = []
    for i, slide in enumerate(prs.slides):
        texts = []
        for shape in slide.shapes:
            if shape.has_text_frame:
                for paragraph in shape.text_frame.paragraphs:
                    t = paragraph.text.strip()
                    if t:
                        texts.append(t)

        if texts:
            doc = Document(
                page_content="\n".join(texts),
                metadata={"source": os.path.basename(file_path), "slide_index": i},
            )
            documents.append(doc)

    return documents


def _load_epub(file_path: str) -> list:
    """Load an EPUB ebook, extracting text from each chapter."""
    from ebooklib import epub
    from bs4 import BeautifulSoup
    from langchain_core.documents import Document

    book = epub.read_epub(file_path)
    documents = []

    for item in book.get_items():
        if item.get_type() == 9:  # ITEM_DOCUMENT
            soup = BeautifulSoup(item.get_content(), "html.parser")
            text = soup.get_text(separator="\n").strip()
            if text and len(text) > 50:  # Skip empty or very short sections
                doc = Document(
                    page_content=text,
                    metadata={
                        "source": os.path.basename(file_path),
                        "section": item.get_name(),
                    },
                )
                documents.append(doc)

    return documents


def _load_text_from_image_pdf(file_path: str) -> Optional[list]:
    """
    Attempt OCR on image-based PDF pages when PyPDFLoader returns no text.
    Returns None if OCR is not available or not needed.
    """
    try:
        import pytesseract
        from PIL import Image
        import fitz  # PyMuPDF

        documents = []
        pdf = fitz.open(file_path)
        has_ocr = False

        for i, page in enumerate(pdf):
            text = page.get_text()
            if text.strip():
                continue  # Page already has extractable text

            # Page has no text — attempt OCR
            has_ocr = True
            pix = page.get_pixmap(dpi=200)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            ocr_text = pytesseract.image_to_string(img, lang="chi_sim+eng")

            if ocr_text.strip():
                from langchain_core.documents import Document
                doc = Document(
                    page_content=ocr_text,
                    metadata={
                        "source": os.path.basename(file_path),
                        "page": i + 1,
                        "ocr": True,
                    },
                )
                documents.append(doc)

        pdf.close()

        if has_ocr:
            return documents
        return None

    except ImportError:
        return None
    except Exception:
        return None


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
        ".pptx": _load_pptx,
        ".epub": _load_epub,
        ".html": _load_html,
        ".htm": _load_html,
    }

    loader_fn = loader_map.get(ext)
    if loader_fn is None:
        raise ValueError(f"Unsupported file type: {ext}")

    result = loader_fn(file_path)
    documents = result if isinstance(result, list) else result.load()

    # If PDF returned empty documents, try OCR
    if ext == ".pdf" and (not documents or all(not d.page_content.strip() for d in documents)):
        ocr_docs = _load_text_from_image_pdf(file_path)
        if ocr_docs:
            documents = ocr_docs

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
    return [".pdf", ".txt", ".md", ".csv", ".docx", ".pptx", ".epub", ".html", ".htm"]
