"""PowerPoint (.pptx and legacy .ppt) text extraction service."""

import shutil
import subprocess
import tempfile
from pathlib import Path

from pptx import Presentation

from app.core.config import get_settings
from app.services.ocr_service import ExtractionError
from app.services.text_cleaner import clean_extracted_text


def _extract_pptx(file_path: Path) -> list[tuple[int, str]]:
    try:
        prs = Presentation(str(file_path))
    except Exception as exc:
        raise ExtractionError(f"Unable to read PowerPoint presentation: {exc}") from exc

    slides: list[tuple[int, str]] = []
    for idx, slide in enumerate(prs.slides, start=1):
        parts: list[str] = []

        for shape in slide.shapes:
            if shape.has_text_frame:
                text = shape.text_frame.text.strip()
                if text:
                    parts.append(text)
            if shape.has_table:
                for row in shape.table.rows:
                    row_cells = [cell.text.strip() for cell in row.cells if cell.text.strip()]
                    if row_cells:
                        parts.append(" | ".join(row_cells))

        if slide.has_notes_slide and slide.notes_slide.notes_text_frame:
            notes = slide.notes_slide.notes_text_frame.text.strip()
            if notes:
                parts.append(f"Speaker notes: {notes}")

        slides.append((idx, clean_extracted_text("\n".join(parts))))

    if not slides:
        raise ExtractionError("Presentation contains zero slides.")

    return slides


def _find_soffice() -> str | None:
    settings = get_settings()
    if settings.SOFFICE_CMD.strip():
        return settings.SOFFICE_CMD.strip()
    return shutil.which("soffice") or shutil.which("libreoffice")


def extract_text_from_ppt(file_path: Path, extension: str) -> list[tuple[int, str]]:
    """Extract text slide-by-slide from .pptx, or convert legacy .ppt via LibreOffice."""
    ext = extension.lower()
    if ext == ".pptx":
        return _extract_pptx(file_path)

    soffice = _find_soffice()
    if not soffice:
        raise ExtractionError(
            "Legacy .ppt conversion requires LibreOffice (soffice) in the worker environment. Please convert to .pptx or run inside the Docker worker."
        )

    with tempfile.TemporaryDirectory() as tmpdir:
        result = subprocess.run(
            [
                soffice,
                "--headless",
                "--convert-to",
                "pptx",
                "--outdir",
                tmpdir,
                str(file_path),
            ],
            capture_output=True,
            text=True,
            timeout=60,
            check=False,
        )
        converted = Path(tmpdir) / f"{file_path.stem}.pptx"
        if result.returncode != 0 or not converted.exists():
            raise ExtractionError(
                f"Failed to convert legacy .ppt file via LibreOffice: {result.stderr.strip() or 'conversion error'}"
            )
        return _extract_pptx(converted)
