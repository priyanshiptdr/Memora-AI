"""PDF extraction service using PyMuPDF with scanned-page OCR fallback."""

from pathlib import Path

import fitz

from app.services.ocr_service import ExtractionError, extract_text_from_image_bytes
from app.services.text_cleaner import clean_extracted_text

_MIN_SELECTABLE_CHARS = 20


def extract_text_from_pdf(file_path: Path) -> list[tuple[int, str]]:
    """Extract cleaned text page-by-page from a PDF, falling back to OCR on scanned pages."""
    pages: list[tuple[int, str]] = []

    try:
        doc = fitz.open(str(file_path))
    except Exception as exc:
        raise ExtractionError(f"Unable to open PDF file (it may be corrupt): {exc}") from exc

    try:
        if doc.is_encrypted and not doc.authenticate(""):
            raise ExtractionError("Password-protected PDFs are not supported.")

        if doc.page_count == 0:
            raise ExtractionError("PDF contains zero pages.")

        for idx in range(doc.page_count):
            page = doc.load_page(idx)
            cleaned = clean_extracted_text(page.get_text("text") or "")

            if len(cleaned) < _MIN_SELECTABLE_CHARS:
                # Render scanned/image-only page at 200 DPI and run Tesseract OCR
                pix = page.get_pixmap(dpi=200)
                ocr_text = extract_text_from_image_bytes(pix.tobytes("png"))
                if len(ocr_text) > len(cleaned):
                    cleaned = ocr_text

            pages.append((idx + 1, cleaned))
    except ExtractionError:
        raise
    except Exception as exc:
        raise ExtractionError(f"Failed while reading PDF pages: {exc}") from exc
    finally:
        doc.close()

    return pages
