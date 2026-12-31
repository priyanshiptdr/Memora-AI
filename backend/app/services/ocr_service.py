"""Tesseract OCR service using Pillow and pytesseract."""

import io
from pathlib import Path

import pytesseract
from PIL import Image, ImageOps, UnidentifiedImageError
from pytesseract import TesseractNotFoundError

from app.core.config import get_settings
from app.services.text_cleaner import clean_extracted_text


class ExtractionError(Exception):
    """Raised when document text extraction or OCR fails."""


def _configure_tesseract() -> None:
    settings = get_settings()
    if settings.TESSERACT_CMD.strip():
        pytesseract.pytesseract.tesseract_cmd = settings.TESSERACT_CMD.strip()


def extract_text_from_image_bytes(image_bytes: bytes) -> str:
    """Run OCR on raw image bytes and return cleaned text."""
    _configure_tesseract()
    try:
        with Image.open(io.BytesIO(image_bytes)) as img:
            normalized = ImageOps.exif_transpose(img).convert("L")
            raw_text = pytesseract.image_to_string(normalized)
    except TesseractNotFoundError as exc:
        raise ExtractionError(
            "Tesseract OCR is not installed in the worker environment. Run inside the Docker worker or install Tesseract."
        ) from exc
    except (UnidentifiedImageError, OSError, ValueError) as exc:
        raise ExtractionError(f"Could not decode image for OCR: {exc}") from exc

    return clean_extracted_text(raw_text)


def extract_text_from_image_path(file_path: Path) -> list[tuple[int, str]]:
    """Extract cleaned OCR text from an image file as page 1."""
    data = file_path.read_bytes()
    cleaned = extract_text_from_image_bytes(data)
    return [(1, cleaned)]
