"""Text extraction per page for PDF and DOCX with Tesseract OCR fallback."""

import io
import shutil
from dataclasses import dataclass

import docx
import pymupdf
import pytesseract
from PIL import Image

DOCX_MIME = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"


@dataclass(frozen=True)
class PageText:
    """Extracted text content for a single logical page."""

    page_number: int
    text: str
    used_ocr: bool = False


def _ocr_pdf_page(page: pymupdf.Page, *, tesseract_cmd: str = "") -> str:
    """Render a PDF page to an image and run Tesseract OCR if available."""
    if tesseract_cmd:
        pytesseract.pytesseract.tesseract_cmd = tesseract_cmd
    elif shutil.which("tesseract") is None:
        return ""

    try:
        pixmap = page.get_pixmap(dpi=200)
        image = Image.open(io.BytesIO(pixmap.tobytes("png")))
        return pytesseract.image_to_string(image) or ""
    except (pytesseract.TesseractNotFoundError, OSError, RuntimeError):
        return ""


def _extract_pdf_pages(
    plaintext: bytes,
    *,
    ocr_min_chars: int,
    tesseract_cmd: str,
) -> list[PageText]:
    pages: list[PageText] = []
    with pymupdf.open(stream=plaintext, filetype="pdf") as pdf_doc:
        for index, page in enumerate(pdf_doc, start=1):
            raw_text = page.get_text("text") or ""
            used_ocr = False
            if len(raw_text.strip()) < ocr_min_chars:
                ocr_text = _ocr_pdf_page(page, tesseract_cmd=tesseract_cmd)
                if len(ocr_text.strip()) > len(raw_text.strip()):
                    raw_text = ocr_text
                    used_ocr = True
            pages.append(PageText(page_number=index, text=raw_text, used_ocr=used_ocr))
    return pages


def _extract_docx_pages(plaintext: bytes) -> list[PageText]:
    document = docx.Document(io.BytesIO(plaintext))
    pages_lines: list[list[str]] = [[]]

    for paragraph in document.paragraphs:
        has_page_break = any(
            "w:br" in run._element.xml and 'type="page"' in run._element.xml
            for run in paragraph.runs
        )
        text = paragraph.text.strip()
        if text:
            pages_lines[-1].append(text)
        if has_page_break and pages_lines[-1]:
            pages_lines.append([])

    for table in document.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                pages_lines[-1].append(" | ".join(cells))

    pages = [
        PageText(page_number=idx, text="\n\n".join(lines), used_ocr=False)
        for idx, lines in enumerate(pages_lines, start=1)
        if lines
    ]
    return pages or [PageText(page_number=1, text="", used_ocr=False)]


def extract_pages(
    plaintext: bytes,
    content_type: str,
    *,
    ocr_min_chars: int = 40,
    tesseract_cmd: str = "",
) -> list[PageText]:
    """Extract per-page text from PDF or DOCX bytes with OCR fallback for scanned PDFs."""
    if content_type == "application/pdf":
        return _extract_pdf_pages(
            plaintext,
            ocr_min_chars=ocr_min_chars,
            tesseract_cmd=tesseract_cmd,
        )
    if content_type == DOCX_MIME:
        return _extract_docx_pages(plaintext)
    raise ValueError(f"Unsupported content type for extraction: {content_type}")
