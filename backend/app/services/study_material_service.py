"""Study material generation, retrieval, regeneration, and PDF export service."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.study_material import Summary
from app.schemas.study_material import (
    GeneratedStudyMaterialLLM,
    MaterialSourceRef,
    MaterialType,
    PaginatedSummariesResponse,
    SummaryGenerateRequest,
    SummaryResponse,
)
from app.services import gemini_service
from app.services.pdf_export_service import export_summary_to_pdf
from app.services.scope_service import build_generation_context, load_scoped_chunks
from app.services.subject_service import get_owned_subject

_MATERIAL_INSTRUCTIONS: dict[MaterialType, str] = {
    "short_summary": "Write a crisp high-level summary covering the core ideas in 2-4 concise paragraphs or bullets.",
    "detailed_summary": "Write a thorough, well-structured summary covering all major concepts, mechanisms, and examples.",
    "chapter_notes": "Create organized chapter study notes with clear Markdown headings, subpoints, and clear explanations.",
    "important_topics": "List and explain the most exam-important topics, why each matters, and key subconcepts.",
    "definitions": "Extract and define all key technical terms clearly with brief examples where helpful.",
    "key_points": "Produce scannable, high-yield bulleted key points ideal for rapid review.",
    "formula_sheet": "Extract all formulas, equations, notations, and rules with variable meanings and usage notes.",
    "revision_notes": "Create last-minute revision notes highlighting key takeaways, common pitfalls, and quick mnemonics.",
    "exam_3_marks": "Format as exam-ready 3-mark answers (concise definition + 3 crisp scoring points per core topic).",
    "exam_5_marks": "Format as exam-ready 5-mark answers (definition, structured explanation, and concrete example).",
    "exam_7_marks": "Format as comprehensive exam-ready 7-mark answers (introduction, detailed headings, steps/derivation, example, conclusion).",
}


def get_owned_summary(db: Session, user_id: uuid.UUID, summary_id: uuid.UUID) -> Summary:
    """Return a Summary owned by user_id or raise NotFoundError."""
    row = db.scalar(
        select(Summary).where(Summary.id == summary_id, Summary.user_id == user_id)
    )
    if row is None:
        raise NotFoundError("Study material not found.")
    return row


def _to_summary_response(row: Summary) -> SummaryResponse:
    return SummaryResponse(
        id=row.id,
        user_id=row.user_id,
        subject_id=row.subject_id,
        unit_id=row.unit_id,
        document_id=row.document_id,
        title=row.title,
        material_type=row.material_type,  # type: ignore[arg-type]
        difficulty=row.difficulty,  # type: ignore[arg-type]
        answer_length=row.answer_length,  # type: ignore[arg-type]
        content_markdown=row.content_markdown,
        structured_payload=row.structured_payload or {},
        source_chunk_ids=row.source_chunk_ids or [],
        sources=[MaterialSourceRef.model_validate(s) for s in (row.sources or [])],
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def generate_study_material(
    db: Session,
    user_id: uuid.UUID,
    payload: SummaryGenerateRequest,
) -> SummaryResponse:
    """Generate, validate, and persist grounded study material from scoped chunks."""
    gemini_service.check_user_ai_rate_limit(user_id)
    scoped = load_scoped_chunks(
        db,
        user_id=user_id,
        subject_id=payload.subject_id,
        unit_id=payload.unit_id,
        document_id=payload.document_id,
    )

    context_text, used_map_reduce = build_generation_context(scoped.chunks, user_id=user_id)
    scope_desc = (
        f"Document: {scoped.document_name}"
        if scoped.document_name
        else f"Unit: {scoped.unit_name}" if scoped.unit_name else f"Whole Subject: {scoped.subject_name}"
    )

    prompt = (
        f"Subject: {scoped.subject_name}\n"
        f"Scope: {scope_desc}\n"
        f"Material Type: {payload.material_type}\n"
        f"Difficulty Level: {payload.difficulty}\n"
        f"Target Length: {payload.answer_length}\n"
        + (f"Focus Topic: {payload.focus_topic.strip()}\n" if payload.focus_topic else "")
        + f"\nTask: {_MATERIAL_INSTRUCTIONS[payload.material_type]}\n"
        + "Ground every statement strictly in the provided study material below.\n\n"
        + f"Study Material:\n{context_text}"
    )

    generated = gemini_service.generate_json_validated(
        prompt,
        GeneratedStudyMaterialLLM,
        system_instruction="You are Memora AI Study Material Generator. Return valid JSON matching the schema.",
        user_id=None,
    )

    summary = Summary(
        user_id=user_id,
        subject_id=payload.subject_id,
        unit_id=payload.unit_id,
        document_id=payload.document_id,
        title=generated.title.strip(),
        material_type=payload.material_type,
        difficulty=payload.difficulty,
        answer_length=payload.answer_length,
        content_markdown=generated.content_markdown.strip(),
        structured_payload={
            "key_highlights": generated.key_highlights,
            "map_reduce_used": used_map_reduce,
        },
        source_chunk_ids=scoped.source_chunk_ids,
        sources=[s.model_dump(mode="json") for s in scoped.sources],
    )
    db.add(summary)
    db.commit()
    db.refresh(summary)
    return _to_summary_response(summary)


def list_summaries(
    db: Session,
    user_id: uuid.UUID,
    *,
    subject_id: uuid.UUID | None = None,
    unit_id: uuid.UUID | None = None,
    document_id: uuid.UUID | None = None,
    material_type: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedSummariesResponse:
    """List paginated generated study materials owned by user_id."""
    filters = [Summary.user_id == user_id]
    if subject_id is not None:
        get_owned_subject(db, user_id, subject_id)
        filters.append(Summary.subject_id == subject_id)
    if unit_id is not None:
        filters.append(Summary.unit_id == unit_id)
    if document_id is not None:
        filters.append(Summary.document_id == document_id)
    if material_type and material_type.strip():
        filters.append(Summary.material_type == material_type.strip())
    if search and search.strip():
        filters.append(Summary.title.ilike(f"%{search.strip()}%"))

    total = db.scalar(select(func.count(Summary.id)).where(*filters)) or 0
    rows = list(
        db.scalars(
            select(Summary)
            .where(*filters)
            .order_by(Summary.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return PaginatedSummariesResponse(
        items=[_to_summary_response(r) for r in rows],
        total=int(total),
        page=page,
        page_size=page_size,
    )


def get_summary(db: Session, user_id: uuid.UUID, summary_id: uuid.UUID) -> SummaryResponse:
    row = get_owned_summary(db, user_id, summary_id)
    return _to_summary_response(row)


def regenerate_summary(
    db: Session, user_id: uuid.UUID, summary_id: uuid.UUID
) -> SummaryResponse:
    """Regenerate an existing owned study material from its saved scope and options."""
    existing = get_owned_summary(db, user_id, summary_id)
    gemini_service.check_user_ai_rate_limit(user_id)

    scoped = load_scoped_chunks(
        db,
        user_id=user_id,
        subject_id=existing.subject_id,
        unit_id=existing.unit_id,
        document_id=existing.document_id,
    )
    context_text, used_map_reduce = build_generation_context(scoped.chunks, user_id=user_id)
    material_type: MaterialType = existing.material_type  # type: ignore[assignment]

    prompt = (
        f"Subject: {scoped.subject_name}\n"
        f"Material Type: {material_type}\n"
        f"Difficulty Level: {existing.difficulty}\n"
        f"Target Length: {existing.answer_length}\n\n"
        f"Task: {_MATERIAL_INSTRUCTIONS[material_type]}\n"
        "Regenerate fresh, clearly structured study notes grounded strictly in the material below.\n\n"
        f"Study Material:\n{context_text}"
    )

    generated = gemini_service.generate_json_validated(
        prompt,
        GeneratedStudyMaterialLLM,
        system_instruction="You are Memora AI Study Material Generator. Return valid JSON matching the schema.",
        user_id=None,
    )

    existing.title = generated.title.strip()
    existing.content_markdown = generated.content_markdown.strip()
    existing.structured_payload = {
        "key_highlights": generated.key_highlights,
        "map_reduce_used": used_map_reduce,
    }
    existing.source_chunk_ids = scoped.source_chunk_ids
    existing.sources = [s.model_dump(mode="json") for s in scoped.sources]
    db.commit()
    db.refresh(existing)
    return _to_summary_response(existing)


def export_summary_pdf(
    db: Session, user_id: uuid.UUID, summary_id: uuid.UUID
) -> tuple[str, bytes]:
    """Export an owned Summary to PDF bytes and return (safe_filename, pdf_bytes)."""
    summary = get_owned_summary(db, user_id, summary_id)
    subject = get_owned_subject(db, user_id, summary.subject_id)
    pdf_bytes = export_summary_to_pdf(summary, subject_name=subject.name)
    safe_base = "".join(ch if ch.isalnum() or ch in ("-", "_") else "_" for ch in summary.title[:60]).strip("_")
    filename = f"{safe_base or 'study_notes'}.pdf"
    return filename, pdf_bytes


def delete_summary(db: Session, user_id: uuid.UUID, summary_id: uuid.UUID) -> None:
    row = get_owned_summary(db, user_id, summary_id)
    db.delete(row)
    db.commit()
