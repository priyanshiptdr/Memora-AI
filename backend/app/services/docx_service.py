"""DOCX document text extraction service using python-docx."""

from pathlib import Path

from docx import Document as DocxDocument
from docx.oxml.ns import qn

from app.services.ocr_service import ExtractionError
from app.services.text_cleaner import clean_extracted_text


def _paragraph_has_page_break(paragraph) -> bool:
    for br in paragraph._element.findall(f".//{qn('w:br')}"):
        if br.get(qn("w:type")) == "page":
            return True
    return False


def extract_text_from_docx(file_path: Path) -> list[tuple[int, str]]:
    """Extract cleaned text from a DOCX file, splitting on explicit page breaks."""
    try:
        doc = DocxDocument(str(file_path))
    except Exception as exc:
        raise ExtractionError(f"Unable to read DOCX file: {exc}") from exc

    pages: list[list[str]] = [[]]

    for paragraph in doc.paragraphs:
        text = paragraph.text.strip()
        if text:
            pages[-1].append(text)
        if _paragraph_has_page_break(paragraph):
            pages.append([])

    for table in doc.tables:
        for row in table.rows:
            cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
            if cells:
                pages[-1].append(" | ".join(cells))

    cleaned_pages: list[tuple[int, str]] = []
    for page_chunks in pages:
        cleaned = clean_extracted_text("\n".join(page_chunks))
        if cleaned:
            cleaned_pages.append((len(cleaned_pages) + 1, cleaned))

    if not cleaned_pages:
        cleaned_pages.append((1, ""))

    return cleaned_pages
