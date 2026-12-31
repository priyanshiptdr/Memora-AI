"""Document management, validation, storage, and text extraction orchestration."""

import uuid
from pathlib import Path

from fastapi import UploadFile
from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import AppException, ConflictError, NotFoundError, ValidationAppError
from app.core.logging import get_logger
from app.models.document import Document, DocumentPage
from app.models.rag import DocumentChunk, DocumentEmbedding
from app.schemas.document import (
    DocumentPageResponse,
    DocumentPagesListResponse,
    DocumentResponse,
    MultiUploadResponse,
    PaginatedDocumentsResponse,
    UploadFileErrorItem,
)
from app.services import chunking_service, embedding_service, gemini_service
from app.services.docx_service import extract_text_from_docx
from app.services.ocr_service import ExtractionError, extract_text_from_image_path
from app.services.pdf_service import extract_text_from_pdf
from app.services.ppt_service import extract_text_from_ppt
from app.services.subject_service import get_owned_subject
from app.services.txt_service import extract_text_from_txt
from app.services.unit_service import get_owned_unit
from app.utils.file_validation import resolve_user_upload_path, validate_upload_bytes

logger = get_logger("document_service")


def get_owned_document(db: Session, user_id: uuid.UUID, document_id: uuid.UUID) -> Document:
    """Fetch a document owned by user_id or raise NotFoundError."""
    doc = db.scalar(
        select(Document).where(Document.id == document_id, Document.user_id == user_id)
    )
    if doc is None:
        raise NotFoundError("Document not found.")
    return doc


def _enqueue_processing(db: Session, doc: Document, *, reembed_only: bool = False) -> None:
    from app.tasks.document_tasks import process_document_task, reembed_document_task

    task = reembed_document_task if reembed_only else process_document_task
    try:
        task.delay(str(doc.id), str(doc.user_id))
    except Exception as exc:
        logger.warning("Celery broker unavailable while queueing doc id=%s: %s", doc.id, exc)
        doc.status = "Failed"
        doc.error_message = (
            "Background processing queue (Redis/Celery) is unavailable. Start Redis and the Celery worker, then reprocess."
        )
        db.commit()
        db.refresh(doc)


def _save_upload_file_to_disk(user_id: uuid.UUID, safe_storage_name: str, content: bytes) -> Path:
    upload_root = get_settings().resolved_upload_dir
    target = resolve_user_upload_path(upload_root, user_id, safe_storage_name)
    target.parent.mkdir(parents=True, exist_ok=True)
    target.write_bytes(content)
    return target


def _remove_file_from_disk(user_id: uuid.UUID, safe_storage_name: str) -> None:
    upload_root = get_settings().resolved_upload_dir
    try:
        target = resolve_user_upload_path(upload_root, user_id, safe_storage_name)
        target.unlink(missing_ok=True)
    except Exception as exc:
        logger.warning("Could not delete file %s from disk: %s", safe_storage_name, exc)


def upload_documents(
    db: Session,
    user_id: uuid.UUID,
    subject_id: uuid.UUID,
    files: list[UploadFile],
    *,
    unit_id: uuid.UUID | None = None,
) -> MultiUploadResponse:
    """Validate and store one or more uploaded documents for a user's subject."""
    get_owned_subject(db, user_id, subject_id)
    if unit_id is not None:
        get_owned_unit(db, user_id, subject_id, unit_id)

    settings = get_settings()
    uploaded_docs: list[DocumentResponse] = []
    errors: list[UploadFileErrorItem] = []

    for upload in files:
        filename = upload.filename or "document"
        try:
            content = upload.file.read(settings.max_upload_size_bytes + 1)
            if len(content) > settings.max_upload_size_bytes:
                raise AppException(
                    f"File '{filename}' exceeds the {settings.MAX_UPLOAD_SIZE_MB} MB upload limit.",
                    status_code=422,
                    code="FILE_TOO_LARGE",
                )

            validated = validate_upload_bytes(
                filename=filename,
                content_type=upload.content_type,
                content=content,
                max_size_bytes=settings.max_upload_size_bytes,
            )

            existing = db.scalar(
                select(Document).where(
                    Document.user_id == user_id,
                    Document.sha256_hash == validated.sha256_hash,
                )
            )
            if existing is not None:
                raise ConflictError(
                    f"Duplicate file detected: '{validated.original_name}' matches existing document '{existing.original_name}'.",
                    field="file",
                )

            _save_upload_file_to_disk(user_id, validated.safe_storage_name, content)

            doc = Document(
                user_id=user_id,
                subject_id=subject_id,
                unit_id=unit_id,
                original_name=validated.original_name,
                safe_storage_name=validated.safe_storage_name,
                mime_type=validated.mime_type,
                file_type=validated.file_type,
                size_bytes=validated.size_bytes,
                sha256_hash=validated.sha256_hash,
                status="Uploaded",
                page_count=0,
            )
            db.add(doc)
            db.commit()
            db.refresh(doc)

            _enqueue_processing(db, doc)
            db.refresh(doc)
            uploaded_docs.append(DocumentResponse.model_validate(doc))

        except AppException as exc:
            if len(files) == 1:
                raise
            errors.append(
                UploadFileErrorItem(
                    filename=filename,
                    code=exc.code,
                    message=exc.message,
                )
            )

    return MultiUploadResponse(uploaded=uploaded_docs, errors=errors)


def list_documents(
    db: Session,
    user_id: uuid.UUID,
    *,
    subject_id: uuid.UUID | None = None,
    unit_id: str | None = None,
    file_type: str | None = None,
    status: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedDocumentsResponse:
    """List paginated documents owned by user_id with search and filters."""
    filters = [Document.user_id == user_id]

    if subject_id is not None:
        get_owned_subject(db, user_id, subject_id)
        filters.append(Document.subject_id == subject_id)

    if unit_id is not None and unit_id.strip():
        if unit_id.strip().lower() == "unassigned":
            filters.append(Document.unit_id.is_(None))
        else:
            try:
                parsed_unit = uuid.UUID(unit_id.strip())
            except ValueError as exc:
                raise ValidationAppError("Invalid unit_id filter format.") from exc
            filters.append(Document.unit_id == parsed_unit)

    if file_type and file_type.strip():
        filters.append(Document.file_type == file_type.strip().lower())

    if status and status.strip():
        filters.append(Document.status == status.strip())

    if search and search.strip():
        filters.append(Document.original_name.ilike(f"%{search.strip()}%"))

    total = db.scalar(select(func.count(Document.id)).where(*filters)) or 0
    rows = list(
        db.scalars(
            select(Document)
            .where(*filters)
            .order_by(Document.uploaded_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )

    return PaginatedDocumentsResponse(
        items=[DocumentResponse.model_validate(row) for row in rows],
        total=int(total),
        page=page,
        page_size=page_size,
    )


def get_document(db: Session, user_id: uuid.UUID, document_id: uuid.UUID) -> DocumentResponse:
    """Get metadata for a single owned document."""
    doc = get_owned_document(db, user_id, document_id)
    return DocumentResponse.model_validate(doc)


def get_document_pages(
    db: Session,
    user_id: uuid.UUID,
    document_id: uuid.UUID,
) -> DocumentPagesListResponse:
    """Return extracted cleaned text per page for an owned document."""
    doc = get_owned_document(db, user_id, document_id)
    pages = list(
        db.scalars(
            select(DocumentPage)
            .where(
                DocumentPage.document_id == document_id,
                DocumentPage.user_id == user_id,
            )
            .order_by(DocumentPage.page_number.asc())
        )
    )
    return DocumentPagesListResponse(
        document_id=doc.id,
        original_name=doc.original_name,
        file_type=doc.file_type,
        status=doc.status,
        page_count=doc.page_count,
        pages=[DocumentPageResponse.model_validate(p) for p in pages],
    )


def get_document_file_path(
    db: Session,
    user_id: uuid.UUID,
    document_id: uuid.UUID,
) -> tuple[Document, Path]:
    """Return (Document, resolved file Path) after verifying ownership and existence."""
    doc = get_owned_document(db, user_id, document_id)
    upload_root = get_settings().resolved_upload_dir
    file_path = resolve_user_upload_path(upload_root, user_id, doc.safe_storage_name)
    if not file_path.exists():
        raise NotFoundError("Stored document file could not be found on disk.")
    return doc, file_path


def replace_document(
    db: Session,
    user_id: uuid.UUID,
    document_id: uuid.UUID,
    file: UploadFile,
) -> DocumentResponse:
    """Replace an owned document's file, reset extracted pages, and re-queue extraction."""
    doc = get_owned_document(db, user_id, document_id)
    settings = get_settings()
    filename = file.filename or doc.original_name

    content = file.file.read(settings.max_upload_size_bytes + 1)
    if len(content) > settings.max_upload_size_bytes:
        raise AppException(
            f"File '{filename}' exceeds the {settings.MAX_UPLOAD_SIZE_MB} MB upload limit.",
            status_code=422,
            code="FILE_TOO_LARGE",
        )

    validated = validate_upload_bytes(
        filename=filename,
        content_type=file.content_type,
        content=content,
        max_size_bytes=settings.max_upload_size_bytes,
    )

    duplicate = db.scalar(
        select(Document).where(
            Document.user_id == user_id,
            Document.id != document_id,
            Document.sha256_hash == validated.sha256_hash,
        )
    )
    if duplicate is not None:
        raise ConflictError(
            f"Duplicate file detected: matches existing document '{duplicate.original_name}'.",
            field="file",
        )

    old_storage_name = doc.safe_storage_name
    _save_upload_file_to_disk(user_id, validated.safe_storage_name, content)

    db.execute(
        delete(DocumentPage).where(
            DocumentPage.document_id == doc.id,
            DocumentPage.user_id == user_id,
        )
    )

    doc.original_name = validated.original_name
    doc.safe_storage_name = validated.safe_storage_name
    doc.mime_type = validated.mime_type
    doc.file_type = validated.file_type
    doc.size_bytes = validated.size_bytes
    doc.sha256_hash = validated.sha256_hash
    doc.status = "Uploaded"
    doc.error_message = None
    doc.page_count = 0

    db.commit()
    db.refresh(doc)
    _remove_file_from_disk(user_id, old_storage_name)

    _enqueue_processing(db, doc)
    db.refresh(doc)
    return DocumentResponse.model_validate(doc)


def reprocess_document(db: Session, user_id: uuid.UUID, document_id: uuid.UUID) -> DocumentResponse:
    """Reset status to Uploaded and re-queue extraction for an owned document."""
    doc = get_owned_document(db, user_id, document_id)
    doc.status = "Uploaded"
    doc.error_message = None
    db.commit()
    db.refresh(doc)

    _enqueue_processing(db, doc)
    db.refresh(doc)
    return DocumentResponse.model_validate(doc)


def _index_document_pages(
    db: Session,
    doc: Document,
    pages: list[tuple[int, str]],
) -> int:
    """Chunk extracted document pages, generate Gemini embeddings, and persist both."""
    db.execute(
        delete(DocumentChunk).where(
            DocumentChunk.document_id == doc.id,
            DocumentChunk.user_id == doc.user_id,
        )
    )
    db.flush()

    chunks = chunking_service.chunk_document_pages(pages)
    if not chunks:
        raise ExtractionError("Document contains no readable text to index.")

    vectors = embedding_service.embed_texts([c.content for c in chunks])
    model_name = embedding_service.current_embedding_model_name()

    for piece, vec in zip(chunks, vectors):
        chunk_row = DocumentChunk(
            document_id=doc.id,
            subject_id=doc.subject_id,
            user_id=doc.user_id,
            page_number=piece.page_number,
            chunk_index=piece.chunk_index,
            content=piece.content,
            token_estimate=piece.token_estimate,
        )
        db.add(chunk_row)
        db.flush()
        db.add(
            DocumentEmbedding(
                chunk_id=chunk_row.id,
                document_id=doc.id,
                subject_id=doc.subject_id,
                user_id=doc.user_id,
                model_name=model_name,
                embedding=vec,
            )
        )

    return len(chunks)


def reembed_document(db: Session, user_id: uuid.UUID, document_id: uuid.UUID) -> DocumentResponse:
    """Rate-limit and queue chunking + re-embedding for an owned document."""
    gemini_service.check_user_ai_rate_limit(user_id)
    doc = get_owned_document(db, user_id, document_id)
    doc.status = "Uploaded"
    doc.error_message = None
    db.commit()
    db.refresh(doc)

    _enqueue_processing(db, doc, reembed_only=True)
    db.refresh(doc)
    return DocumentResponse.model_validate(doc)


def embed_existing_document(db: Session, document_id: uuid.UUID, user_id: uuid.UUID) -> Document:
    """Re-chunk and embed already-extracted DocumentPage rows (or run full extraction if absent)."""
    doc = get_owned_document(db, user_id, document_id)
    pages_rows = list(
        db.scalars(
            select(DocumentPage)
            .where(
                DocumentPage.document_id == doc.id,
                DocumentPage.user_id == user_id,
            )
            .order_by(DocumentPage.page_number.asc())
        )
    )
    if not pages_rows:
        return process_document(db, document_id, user_id)

    doc.status = "Processing"
    doc.error_message = None
    db.commit()

    try:
        pages = [(row.page_number, row.text_content) for row in pages_rows]
        chunk_count = _index_document_pages(db, doc, pages)
        doc.status = "Processed"
        doc.error_message = None
        db.commit()
        db.refresh(doc)
        logger.info("Re-embedded document id=%s chunks=%s", doc.id, chunk_count)
        return doc
    except Exception as exc:
        db.rollback()
        doc = get_owned_document(db, user_id, document_id)
        doc.status = "Failed"
        doc.error_message = str(exc)[:1000]
        db.commit()
        db.refresh(doc)
        logger.warning("Document re-embedding failed id=%s reason=%s", doc.id, exc)
        return doc


def delete_document(db: Session, user_id: uuid.UUID, document_id: uuid.UUID) -> None:
    """Delete an owned document record, its pages, and its stored file on disk."""
    doc = get_owned_document(db, user_id, document_id)
    safe_name = doc.safe_storage_name
    db.delete(doc)
    db.commit()
    _remove_file_from_disk(user_id, safe_name)


def process_document(db: Session, document_id: uuid.UUID, user_id: uuid.UUID) -> Document:
    """Extract, clean, chunk, and embed a document. Marks Processed only after embeddings exist."""
    doc = get_owned_document(db, user_id, document_id)
    doc.status = "Processing"
    doc.error_message = None
    db.commit()

    upload_root = get_settings().resolved_upload_dir
    try:
        file_path = resolve_user_upload_path(upload_root, user_id, doc.safe_storage_name)
        if not file_path.exists():
            raise ExtractionError("Uploaded file could not be found on disk.")

        ext = Path(doc.safe_storage_name).suffix.lower()
        if doc.file_type == "pdf":
            extracted_pages = extract_text_from_pdf(file_path)
        elif doc.file_type in {"pptx", "ppt"}:
            extracted_pages = extract_text_from_ppt(file_path, ext)
        elif doc.file_type == "docx":
            extracted_pages = extract_text_from_docx(file_path)
        elif doc.file_type == "txt":
            extracted_pages = extract_text_from_txt(file_path)
        elif doc.file_type == "image":
            extracted_pages = extract_text_from_image_path(file_path)
        else:
            raise ExtractionError(f"Unsupported document type '{doc.file_type}'.")

        db.execute(
            delete(DocumentPage).where(
                DocumentPage.document_id == doc.id,
                DocumentPage.user_id == user_id,
            )
        )
        for page_num, text_content in extracted_pages:
            db.add(
                DocumentPage(
                    document_id=doc.id,
                    user_id=user_id,
                    page_number=page_num,
                    text_content=text_content,
                )
            )
        doc.page_count = len(extracted_pages)
        db.commit()

        chunk_count = _index_document_pages(db, doc, extracted_pages)

        doc.status = "Processed"
        doc.error_message = None
        db.commit()
        db.refresh(doc)
        logger.info("Processed document id=%s pages=%s chunks=%s", doc.id, doc.page_count, chunk_count)
        return doc

    except Exception as exc:
        db.rollback()
        doc = get_owned_document(db, user_id, document_id)
        doc.status = "Failed"
        doc.error_message = str(exc)[:1000]
        db.commit()
        db.refresh(doc)
        logger.warning("Document processing failed id=%s reason=%s", doc.id, exc)
        return doc
