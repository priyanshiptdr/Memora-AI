"""Shared chunk scope loader and map-reduce context builder for Phase 4 generation."""

import uuid
from dataclasses import dataclass

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import NotFoundError, ValidationAppError
from app.models.document import Document
from app.models.rag import DocumentChunk
from app.schemas.study_material import MapChunkSummaryLLM, MaterialSourceRef
from app.services import gemini_service
from app.services.subject_service import get_owned_subject
from app.services.unit_service import get_owned_unit


@dataclass(frozen=True)
class ScopedChunkItem:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_name: str
    page_number: int
    content: str


@dataclass(frozen=True)
class ScopedMaterialContext:
    subject_name: str
    unit_name: str | None
    document_name: str | None
    chunks: list[ScopedChunkItem]
    source_chunk_ids: list[str]
    sources: list[MaterialSourceRef]


def load_scoped_chunks(
    db: Session,
    *,
    user_id: uuid.UUID,
    subject_id: uuid.UUID,
    unit_id: uuid.UUID | None = None,
    document_id: uuid.UUID | None = None,
) -> ScopedMaterialContext:
    """Load processed chunks strictly scoped to user_id and the requested subject/unit/document."""
    subject = get_owned_subject(db, user_id, subject_id)

    unit_name: str | None = None
    doc_name: str | None = None

    filters = [
        DocumentChunk.user_id == user_id,
        DocumentChunk.subject_id == subject_id,
        Document.user_id == user_id,
        Document.subject_id == subject_id,
        Document.status == "Processed",
    ]

    if document_id is not None:
        doc = db.scalar(
            select(Document).where(
                Document.id == document_id,
                Document.subject_id == subject_id,
                Document.user_id == user_id,
            )
        )
        if doc is None:
            raise NotFoundError("Document not found in this subject.")
        if doc.status != "Processed":
            raise ValidationAppError(
                f"Document '{doc.original_name}' is not Processed yet (current status: {doc.status})."
            )
        doc_name = doc.original_name
        filters.append(DocumentChunk.document_id == document_id)
        if doc.unit_id is not None and unit_id is None:
            unit_id = doc.unit_id

    if unit_id is not None:
        unit = get_owned_unit(db, user_id, subject_id, unit_id)
        unit_name = unit.name
        if document_id is None:
            filters.append(Document.unit_id == unit_id)

    rows = db.execute(
        select(
            DocumentChunk.id,
            DocumentChunk.document_id,
            Document.original_name,
            DocumentChunk.page_number,
            DocumentChunk.content,
        )
        .join(Document, DocumentChunk.document_id == Document.id)
        .where(*filters)
        .order_by(Document.uploaded_at.asc(), DocumentChunk.page_number.asc(), DocumentChunk.chunk_index.asc())
    ).all()

    if not rows:
        raise ValidationAppError(
            "No processed study material found for this selection. Upload and process at least one document first."
        )

    chunks = [
        ScopedChunkItem(
            chunk_id=r.id,
            document_id=r.document_id,
            document_name=r.original_name,
            page_number=int(r.page_number),
            content=r.content,
        )
        for r in rows
    ]

    source_chunk_ids = [str(c.chunk_id) for c in chunks]
    seen_doc_pages: set[tuple[uuid.UUID, int]] = set()
    sources: list[MaterialSourceRef] = []
    for c in chunks:
        key = (c.document_id, c.page_number)
        if key in seen_doc_pages:
            continue
        seen_doc_pages.add(key)
        sources.append(
            MaterialSourceRef(
                document_id=c.document_id,
                document_name=c.document_name,
                page_number=c.page_number,
                chunk_id=c.chunk_id,
                excerpt=c.content[:180].strip() + ("..." if len(c.content) > 180 else ""),
            )
        )
        if len(sources) >= 20:
            break

    return ScopedMaterialContext(
        subject_name=subject.name,
        unit_name=unit_name,
        document_name=doc_name,
        chunks=chunks,
        source_chunk_ids=source_chunk_ids,
        sources=sources,
    )


def build_generation_context(
    chunks: list[ScopedChunkItem],
    *,
    user_id: uuid.UUID,
) -> tuple[str, bool]:
    """Format scoped chunks directly or compress via map-reduce when text exceeds context threshold."""
    settings = get_settings()
    formatted_blocks = [
        f"[Doc: {c.document_name} | Page: {c.page_number}]\n{c.content}" for c in chunks
    ]
    combined = "\n\n".join(formatted_blocks)

    if len(combined) <= settings.MAP_REDUCE_CHAR_THRESHOLD:
        return combined, False

    # Map stage: partition into bounded batches and extract key grounded points
    batches: list[list[str]] = []
    current_batch: list[str] = []
    current_len = 0
    for block in formatted_blocks:
        if current_batch and current_len + len(block) > settings.MAP_REDUCE_BATCH_CHARS:
            batches.append(current_batch)
            current_batch = [block]
            current_len = len(block)
        else:
            current_batch.append(block)
            current_len += len(block)
    if current_batch:
        batches.append(current_batch)

    mapped_notes: list[str] = []
    for idx, batch in enumerate(batches, start=1):
        batch_text = "\n\n".join(batch)
        map_prompt = (
            "Extract all essential facts, definitions, formulas, and concepts from the study excerpts below. "
            "Preserve exact technical accuracy and page references.\n\n"
            f"Excerpts (Batch {idx}/{len(batches)}):\n{batch_text}"
        )
        mapped = gemini_service.generate_json_validated(
            map_prompt,
            MapChunkSummaryLLM,
            system_instruction="Return concise, accurate study key points strictly grounded in the excerpts.",
            user_id=user_id,
        )
        mapped_notes.append(
            f"=== Section {idx} ===\n" + "\n".join(f"- {pt}" for pt in mapped.key_points)
        )

    return "\n\n".join(mapped_notes), True
