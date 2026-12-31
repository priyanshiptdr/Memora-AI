"""Upload file validation, magic-byte inspection, hashing, and safe path helpers."""

import hashlib
import io
import uuid
import zipfile
from dataclasses import dataclass
from pathlib import Path

from app.core.exceptions import ValidationAppError

ALLOWED_MIME_BY_EXTENSION: dict[str, set[str]] = {
    ".pdf": {"application/pdf"},
    ".pptx": {
        "application/vnd.openxmlformats-officedocument.presentationml.presentation",
        "application/octet-stream",
    },
    ".ppt": {"application/vnd.ms-powerpoint", "application/octet-stream"},
    ".docx": {
        "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
        "application/octet-stream",
    },
    ".txt": {"text/plain"},
    ".png": {"image/png"},
    ".jpg": {"image/jpeg"},
    ".jpeg": {"image/jpeg"},
    ".webp": {"image/webp"},
}

FILE_TYPE_BY_EXTENSION: dict[str, str] = {
    ".pdf": "pdf",
    ".pptx": "pptx",
    ".ppt": "ppt",
    ".docx": "docx",
    ".txt": "txt",
    ".png": "image",
    ".jpg": "image",
    ".jpeg": "image",
    ".webp": "image",
}

CANONICAL_MIME_BY_EXTENSION: dict[str, str] = {
    ".pdf": "application/pdf",
    ".pptx": "application/vnd.openxmlformats-officedocument.presentationml.presentation",
    ".ppt": "application/vnd.ms-powerpoint",
    ".docx": "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
    ".txt": "text/plain",
    ".png": "image/png",
    ".jpg": "image/jpeg",
    ".jpeg": "image/jpeg",
    ".webp": "image/webp",
}

_EXECUTABLE_SIGNATURES = (
    b"MZ",              # Windows PE/EXE/DLL
    b"\x7fELF",         # Linux ELF
    b"\xfe\xed\xfa\xce",
    b"\xfe\xed\xfa\xcf",
    b"\xca\xfe\xba\xbe",
)


@dataclass(frozen=True)
class ValidatedUpload:
    """Metadata produced after validating an uploaded file."""

    original_name: str
    extension: str
    file_type: str
    mime_type: str
    size_bytes: int
    sha256_hash: str
    safe_storage_name: str


def sanitize_original_filename(filename: str | None) -> str:
    """Strip directory components and control characters from a user filename."""
    raw = (filename or "document").replace("\\", "/").split("/")[-1].strip()
    cleaned = "".join(ch for ch in raw if ch.isprintable() and ch not in '<>:"|?*')
    return (cleaned or "document")[:255]


def _has_executable_header(content: bytes) -> bool:
    return any(content.startswith(sig) for sig in _EXECUTABLE_SIGNATURES)


def _validate_magic_bytes(ext: str, content: bytes) -> None:
    if _has_executable_header(content):
        raise ValidationAppError(
            "Executable or binary program files are not allowed, even if renamed."
        )

    if ext == ".pdf":
        if not content.lstrip()[:5].startswith(b"%PDF-"):
            raise ValidationAppError("File content does not match a valid PDF signature.")
    elif ext == ".png":
        if not content.startswith(b"\x89PNG\r\n\x1a\n"):
            raise ValidationAppError("File content does not match a valid PNG image.")
    elif ext in {".jpg", ".jpeg"}:
        if not content.startswith(b"\xff\xd8\xff"):
            raise ValidationAppError("File content does not match a valid JPEG image.")
    elif ext == ".webp":
        if not (len(content) >= 12 and content[:4] == b"RIFF" and content[8:12] == b"WEBP"):
            raise ValidationAppError("File content does not match a valid WebP image.")
    elif ext == ".ppt":
        if not content.startswith(b"\xd0\xcf\x11\xe0\xa1\xb1\x1a\xe1"):
            raise ValidationAppError("File content does not match a valid legacy .ppt file.")
    elif ext in {".docx", ".pptx"}:
        if not content.startswith(b"PK\x03\x04"):
            raise ValidationAppError(f"File content does not match a valid {ext} archive.")
        try:
            with zipfile.ZipFile(io.BytesIO(content)) as zf:
                names = set(zf.namelist())
        except zipfile.BadZipFile as exc:
            raise ValidationAppError(f"Corrupt or invalid {ext} archive.") from exc
        required_entry = "word/document.xml" if ext == ".docx" else "ppt/presentation.xml"
        if required_entry not in names:
            raise ValidationAppError(f"File does not appear to be a valid {ext} document.")
    elif ext == ".txt":
        if b"\x00" in content[:4096]:
            raise ValidationAppError("Binary content is not allowed in .txt uploads.")
        try:
            content.decode("utf-8")
        except UnicodeDecodeError:
            try:
                content.decode("latin-1")
            except UnicodeDecodeError as exc:
                raise ValidationAppError("Text file encoding could not be decoded.") from exc


def validate_upload_bytes(
    *,
    filename: str | None,
    content_type: str | None,
    content: bytes,
    max_size_bytes: int,
) -> ValidatedUpload:
    """Validate extension, MIME type, size limit, and magic bytes for an uploaded file."""
    safe_orig = sanitize_original_filename(filename)
    ext = Path(safe_orig).suffix.lower()

    if ext not in ALLOWED_MIME_BY_EXTENSION:
        allowed = ", ".join(sorted(ALLOWED_MIME_BY_EXTENSION))
        raise ValidationAppError(f"Unsupported file extension '{ext or 'none'}'. Allowed: {allowed}.")

    size_bytes = len(content)
    if size_bytes == 0:
        raise ValidationAppError("Uploaded file is empty.")
    if size_bytes > max_size_bytes:
        max_mb = max_size_bytes // (1024 * 1024)
        raise ValidationAppError(f"File '{safe_orig}' exceeds the {max_mb} MB upload limit.")

    normalized_mime = (content_type or "").split(";")[0].strip().lower()
    if normalized_mime and normalized_mime not in ALLOWED_MIME_BY_EXTENSION[ext]:
        raise ValidationAppError(
            f"MIME type '{normalized_mime}' is not valid for '{ext}' files."
        )

    _validate_magic_bytes(ext, content)

    sha256_hash = hashlib.sha256(content).hexdigest()
    safe_storage_name = f"{uuid.uuid4().hex}{ext}"

    return ValidatedUpload(
        original_name=safe_orig,
        extension=ext,
        file_type=FILE_TYPE_BY_EXTENSION[ext],
        mime_type=CANONICAL_MIME_BY_EXTENSION[ext],
        size_bytes=size_bytes,
        sha256_hash=sha256_hash,
        safe_storage_name=safe_storage_name,
    )


def resolve_user_upload_path(
    upload_root: Path,
    user_id: uuid.UUID,
    safe_storage_name: str,
) -> Path:
    """Resolve an isolated per-user storage path while preventing path traversal."""
    clean_name = Path(safe_storage_name).name
    if clean_name != safe_storage_name or ".." in clean_name:
        raise ValidationAppError("Invalid storage filename.")

    user_dir = (upload_root / str(user_id)).resolve()
    root_resolved = upload_root.resolve()
    if not user_dir.is_relative_to(root_resolved):
        raise ValidationAppError("Invalid user upload directory.")

    target = (user_dir / clean_name).resolve()
    if not target.is_relative_to(user_dir):
        raise ValidationAppError("Path traversal detected.")

    return target
