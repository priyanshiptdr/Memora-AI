"""Plain text (.txt) extraction service."""

from pathlib import Path

from app.services.ocr_service import ExtractionError
from app.services.text_cleaner import clean_extracted_text


def extract_text_from_txt(file_path: Path) -> list[tuple[int, str]]:
    """Read and clean UTF-8/Latin-1 text file content as page 1."""
    raw_bytes = file_path.read_bytes()
    decoded: str | None = None
    for encoding in ("utf-8-sig", "utf-8", "utf-16", "latin-1"):
        try:
            decoded = raw_bytes.decode(encoding)
            break
        except UnicodeDecodeError:
            continue

    if decoded is None:
        raise ExtractionError("Text file encoding could not be decoded.")

    return [(1, clean_extracted_text(decoded))]
