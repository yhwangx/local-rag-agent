"""Document loader — structure-aware chunking for Markdown, PDF, Word, TXT."""
import os
import uuid
from typing import Optional
from langchain_core.documents import Document
from langchain_text_splitters import (
    RecursiveCharacterTextSplitter,
    MarkdownHeaderTextSplitter,
)
from app.config import Settings


# ── Public API ──────────────────────────────────────────────────────

def get_supported_extensions() -> list[str]:
    return [".pdf", ".txt", ".md", ".csv", ".docx", ".pptx", ".epub", ".html", ".htm"]


def load_and_chunk_file(
    file_path: str,
    filename: str,
    settings: Settings,
) -> list[Document]:
    """
    Load a document file and split it into chunks.
    Each format gets its own structure-aware loader.
    Returns a list of LangChain Document objects with enriched metadata.
    """
    ext = os.path.splitext(filename)[1].lower()

    loader_map = {
        ".md": _load_markdown,
        ".pdf": _load_pdf,
        ".docx": _load_docx,
        ".txt": _load_txt,
        ".csv": _load_csv,
        ".pptx": _load_pptx,
        ".epub": _load_epub,
        ".html": _load_html,
        ".htm": _load_html,
    }

    loader_fn = loader_map.get(ext)
    if loader_fn is None:
        raise ValueError(f"Unsupported file type: {ext}")

    documents = loader_fn(file_path, settings)

    # Enrich with uniform metadata
    documents = _enrich_chunks(documents, filename)

    return documents


# ── Markdown — header-aware splitting ───────────────────────────────

def _load_markdown(file_path: str, settings: Settings) -> list[Document]:
    """
    Load a Markdown file splitting by #/##/### headers.
    Sub-sections over 800 chars get a secondary recursive split.
    """
    with open(file_path, "r", encoding="utf-8") as f:
        text = f.read()

    # Primary split: by markdown headers
    headers_to_split_on = [
        ("#", "h1"),
        ("##", "h2"),
        ("###", "h3"),
    ]
    splitter = MarkdownHeaderTextSplitter(
        headers_to_split_on=headers_to_split_on,
        strip_headers=False,  # keep headers in content for context
    )
    chunks = splitter.split_text(text)

    # Secondary split: overly large chunks get RecursiveCharacterTextSplitter
    secondary_splitter = RecursiveCharacterTextSplitter(
        chunk_size=800,
        chunk_overlap=150,
        separators=["\n\n", "\n", "。", ". ", " "],
        length_function=len,
    )

    result = []
    for chunk in chunks:
        if len(chunk.page_content) > 800:
            sub_chunks = secondary_splitter.split_documents([chunk])
            # Carry forward header metadata
            for sc in sub_chunks:
                for key in ("h1", "h2", "h3"):
                    val = chunk.metadata.get(key)
                    if val:
                        sc.metadata[key] = val
                result.append(sc)
        else:
            result.append(chunk)

    return result


# ── PDF — page-based + paragraph splitting ──────────────────────────

def _load_pdf(file_path: str, settings: Settings) -> list[Document]:
    """Load PDF: one chunk per page. If a page is empty, attempt OCR."""
    from langchain_community.document_loaders import PyPDFLoader

    loader = PyPDFLoader(file_path)
    pages = loader.load()

    # If PyPDF returned empty text, try OCR
    if not pages or all(not p.page_content.strip() for p in pages):
        ocr_docs = _load_text_from_image_pdf(file_path)
        if ocr_docs:
            return ocr_docs
        return pages if pages else []

    # Split each page into paragraphs, keep page-level grouping
    paragraph_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1200,
        chunk_overlap=200,
        separators=["\n\n", "\n", "。", ". ", " "],
        length_function=len,
    )

    documents = []
    for page in pages:
        page_num = page.metadata.get("page", 0)
        para_chunks = paragraph_splitter.split_documents([page])
        for pc in para_chunks:
            pc.metadata["page"] = page_num
        documents.extend(para_chunks)

    return documents


# ── Word — heading-style-aware splitting ────────────────────────────

def _load_docx(file_path: str, settings: Settings) -> list[Document]:
    """Load Word .docx, grouping paragraphs by heading styles (Heading 1/2/3)."""
    from docx import Document as DocxDocument

    doc = DocxDocument(file_path)

    current_heading = {"heading_1": "", "heading_2": "", "heading_3": ""}
    current_body: list[str] = []
    chunks: list[Document] = []

    def _flush():
        """Save accumulated paragraphs as one chunk."""
        nonlocal current_body
        if current_body:
            body_text = "\n\n".join(current_body)
            full_text = "\n".join(
                v for v in current_heading.values() if v
            )
            if full_text:
                body_text = full_text + "\n\n" + body_text
            chunks.append(Document(
                page_content=body_text.strip(),
                metadata={
                    **{k: v for k, v in current_heading.items() if v},
                    "source": os.path.basename(file_path),
                },
            ))
            current_body = []

    for para in doc.paragraphs:
        style_name = (para.style.name if para.style else "").lower()
        text = para.text.strip()
        if not text:
            continue

        if "heading 1" in style_name:
            _flush()
            current_heading["heading_1"] = text
            current_heading["heading_2"] = ""
            current_heading["heading_3"] = ""
        elif "heading 2" in style_name:
            _flush()
            current_heading["heading_2"] = text
            current_heading["heading_3"] = ""
        elif "heading 3" in style_name:
            _flush()
            current_heading["heading_3"] = text
        else:
            current_body.append(text)

    _flush()  # last section

    # Secondary split: overly large body chunks
    secondary_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
        separators=["\n\n", "\n", "。", ". ", " "],
        length_function=len,
    )

    result = []
    for chunk in chunks:
        if len(chunk.page_content) > 1000:
            sub_chunks = secondary_splitter.split_documents([chunk])
            for sc in sub_chunks:
                for key in ("heading_1", "heading_2", "heading_3"):
                    val = chunk.metadata.get(key)
                    if val:
                        sc.metadata[key] = val
                result.append(sc)
        else:
            result.append(chunk)

    return result


# ── TXT — paragraph-based splitting ─────────────────────────────────

def _load_txt(file_path: str, settings: Settings) -> list[Document]:
    """Load TXT: split by empty lines, then by sentence for very long paragraphs."""
    from langchain_community.document_loaders import TextLoader

    loader = TextLoader(file_path, encoding="utf-8")
    full_doc = loader.load()

    if not full_doc:
        return []

    text = full_doc[0].page_content

    # Primary split: empty lines
    paragraphs = [p.strip() for p in text.split("\n\n") if p.strip()]
    chunks = []
    for i, para in enumerate(paragraphs):
        chunks.append(Document(
            page_content=para,
            metadata={"paragraph_index": i},
        ))

    # Secondary split: long paragraphs by sentence
    secondary_splitter = RecursiveCharacterTextSplitter(
        chunk_size=1000,
        chunk_overlap=200,
        separators=["\n", "。", ". ", " "],
        length_function=len,
    )

    result = []
    para_idx_map: dict[int, int] = {}  # chunk_count_per_paragraph

    for chunk in chunks:
        if len(chunk.page_content) > 1000:
            sub_chunks = secondary_splitter.split_documents([chunk])
            for sc in sub_chunks:
                sc.metadata["paragraph_index"] = chunk.metadata["paragraph_index"]
                result.append(sc)
        else:
            result.append(chunk)

    return result


# ── CSV — unchanged from original ───────────────────────────────────

def _load_csv(file_path: str, settings: Settings) -> list[Document]:
    from langchain_community.document_loaders import CSVLoader
    loader = CSVLoader(file_path)
    return loader.load()


# ── PPTX — delegate ─────────────────────────────────────────────────

def _load_pptx(file_path: str, settings: Settings) -> list[Document]:
    return _load_pptx_impl(file_path)


def _load_pptx_impl(file_path: str) -> list[Document]:
    """Load a PowerPoint file, extracting text from each slide."""
    from pptx import Presentation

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
            documents.append(Document(
                page_content="\n".join(texts),
                metadata={"source": os.path.basename(file_path), "slide_index": i},
            ))
    return documents


# ── EPUB — delegate ─────────────────────────────────────────────────

def _load_epub(file_path: str, settings: Settings) -> list[Document]:
    return _load_epub_impl(file_path)


def _load_epub_impl(file_path: str) -> list[Document]:
    """Load an EPUB ebook, extracting text from each chapter."""
    from ebooklib import epub
    from bs4 import BeautifulSoup

    book = epub.read_epub(file_path)
    documents = []
    for item in book.get_items():
        if item.get_type() == 9:  # ITEM_DOCUMENT
            soup = BeautifulSoup(item.get_content(), "html.parser")
            text = soup.get_text(separator="\n").strip()
            if text and len(text) > 50:
                documents.append(Document(
                    page_content=text,
                    metadata={
                        "source": os.path.basename(file_path),
                        "section": item.get_name(),
                    },
                ))
    return documents


# ── HTML — delegate ─────────────────────────────────────────────────

def _load_html(file_path: str, settings: Settings) -> list[Document]:
    return _load_html_impl(file_path)


def _load_html_impl(file_path: str) -> list:
    """Load an HTML file, extracting text with BeautifulSoup."""
    from langchain_community.document_loaders import BSHTMLLoader
    loader = BSHTMLLoader(file_path)
    return loader.load()


# ── PDF OCR fallback ────────────────────────────────────────────────

def _load_text_from_image_pdf(file_path: str) -> Optional[list[Document]]:
    """Attempt OCR on image-based PDF pages when PyPDFLoader returns no text."""
    try:
        import pytesseract
        from PIL import Image
        import fitz

        documents = []
        pdf = fitz.open(file_path)

        for i, page in enumerate(pdf):
            text = page.get_text()
            if text.strip():
                continue
            pix = page.get_pixmap(dpi=200)
            img = Image.frombytes("RGB", [pix.width, pix.height], pix.samples)
            ocr_text = pytesseract.image_to_string(img, lang="chi_sim+eng")
            if ocr_text.strip():
                documents.append(Document(
                    page_content=ocr_text,
                    metadata={
                        "source": os.path.basename(file_path),
                        "page": i + 1,
                        "ocr": True,
                    },
                ))
        pdf.close()
        return documents if documents else None
    except ImportError:
        return None
    except Exception:
        return None


# ── Chunk enrichment — uniform metadata ─────────────────────────────

def _enrich_chunks(chunks: list[Document], filename: str) -> list[Document]:
    """Add uniform metadata to all chunks from a single document."""
    ext = os.path.splitext(filename)[1].lower()
    total = len(chunks)
    for i, chunk in enumerate(chunks):
        chunk.metadata["chunk_id"] = f"{filename}_{uuid.uuid4().hex[:8]}"
        chunk.metadata["chunk_index"] = i
        chunk.metadata["total_chunks"] = total
        chunk.metadata["source"] = filename
        chunk.metadata["file_type"] = ext
    return chunks
