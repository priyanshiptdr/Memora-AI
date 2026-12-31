"""Phase 8D Smart Syllabus Gap Detector: extraction, embedding similarity, borderline LLM check, and actions."""

import math
import tempfile
import uuid
from pathlib import Path

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.exceptions import NotFoundError, ValidationAppError
from app.models.document import Document
from app.models.rag import DocumentChunk, DocumentEmbedding
from app.models.study_material import Question
from app.models.syllabus import SyllabusDocument, SyllabusTopic, TopicCoverage
from app.schemas.study_material import GeneratedQuestionBatchResponse, QuestionResponse, build_strict_questions_schema
from app.schemas.syllabus import (
    BorderlineCoverageLLM,
    CoverageStatus,
    EvidenceChunkRef,
    PaginatedSyllabusResponse,
    SyllabusAnalysisResponse,
    SyllabusTopicItemResponse,
    SyllabusTopicsLLM,
    TopicExplainResponse,
)
from app.services import embedding_service, gemini_service
from app.services.analytics_service import normalize_topic_name
from app.services.docx_service import extract_text_from_docx
from app.services.ocr_service import ExtractionError, extract_text_from_image_path
from app.services.pdf_service import extract_text_from_pdf
from app.services.ppt_service import extract_text_from_ppt
from app.services.question_gen_service import _to_question_response
from app.services.subject_service import get_owned_subject
from app.services.txt_service import extract_text_from_txt
from app.utils.file_validation import validate_upload_bytes

COVERED_SIM_THRESHOLD = 0.72
BORDERLINE_SIM_THRESHOLD = 0.38


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    na = math.sqrt(sum(x * x for x in a))
    nb = math.sqrt(sum(y * y for y in b))
    if na <= 1e-12 or nb <= 1e-12:
        return 0.0
    return float(dot / (na * nb))


def _extract_raw_text_from_upload(
    *,
    filename: str | None,
    content_type: str | None,
    content: bytes,
) -> tuple[str, str, str]:
    max_bytes = get_settings().MAX_UPLOAD_SIZE_MB * 1024 * 1024
    validated = validate_upload_bytes(
        filename=filename,
        content_type=content_type,
        content=content,
        max_size_bytes=max_bytes,
    )
    with tempfile.TemporaryDirectory() as tmpdir:
        tmp_path = Path(tmpdir) / validated.safe_storage_name
        tmp_path.write_bytes(content)
        try:
            if validated.file_type == "pdf":
                pages = extract_text_from_pdf(tmp_path)
            elif validated.file_type in {"pptx", "ppt"}:
                pages = extract_text_from_ppt(tmp_path, validated.extension)
            elif validated.file_type == "docx":
                pages = extract_text_from_docx(tmp_path)
            elif validated.file_type == "txt":
                pages = extract_text_from_txt(tmp_path)
            elif validated.file_type == "image":
                pages = extract_text_from_image_path(tmp_path)
            else:
                raise ValidationAppError(f"Unsupported syllabus format '{validated.file_type}'.")
        except ExtractionError as exc:
            raise ValidationAppError(str(exc)) from exc

    combined = "\n\n".join(text for _, text in pages if text and text.strip()).strip()
    if not combined:
        raise ValidationAppError("Could not extract any readable text from the syllabus file.")
    return validated.original_name, validated.file_type, combined[:40000]


def _extract_topics_with_llm(user_id: uuid.UUID, raw_text: str) -> SyllabusTopicsLLM:
    prompt = f"""Extract an ordered list of distinct curriculum topics from the following syllabus text.
Keep topic names clean and concise. Include any unit label (e.g. "Unit 1") if present and 2-5 search keywords/synonyms per topic.

Syllabus Text:
{raw_text[:18000]}

Return JSON matching:
{{
  "topics": [
    {{
      "topic_name": "<topic title>",
      "unit_label": "<optional unit name or null>",
      "keywords": ["<keyword1>", "<keyword2>"]
    }}
  ]
}}"""
    return gemini_service.generate_json_validated(
        prompt,
        SyllabusTopicsLLM,
        user_id=user_id,
    )


def _compute_topic_coverages(
    db: Session,
    *,
    user_id: uuid.UUID,
    subject_id: uuid.UUID,
    syllabus: SyllabusDocument,
    topics: list[SyllabusTopic],
) -> None:
    """Compare extracted syllabus topics against processed subject embeddings scoped by user_id & subject_id."""
    db.execute(
        delete(TopicCoverage).where(
            TopicCoverage.syllabus_id == syllabus.id,
            TopicCoverage.user_id == user_id,
        )
    )
    db.flush()

    rows = db.execute(
        select(
            DocumentEmbedding.embedding,
            DocumentChunk.id,
            DocumentChunk.document_id,
            Document.original_name,
            DocumentChunk.page_number,
            DocumentChunk.content,
        )
        .join(DocumentChunk, DocumentChunk.id == DocumentEmbedding.chunk_id)
        .join(Document, Document.id == DocumentChunk.document_id)
        .where(
            DocumentEmbedding.user_id == user_id,
            DocumentEmbedding.subject_id == subject_id,
            DocumentChunk.user_id == user_id,
            DocumentChunk.subject_id == subject_id,
            Document.user_id == user_id,
            Document.subject_id == subject_id,
            Document.status == "Processed",
        )
    ).all()

    if not rows:
        for topic in topics:
            db.add(
                TopicCoverage(
                    topic_id=topic.id,
                    syllabus_id=syllabus.id,
                    user_id=user_id,
                    subject_id=subject_id,
                    status="Missing",
                    similarity_score=0.0,
                    verification_method="no_subject_materials",
                    verification_reason="No processed documents exist in this subject yet.",
                    evidence_chunks=[],
                )
            )
        return

    topic_queries = [
        f"{t.topic_name}. Keywords: {', '.join(t.keywords or [])}" for t in topics
    ]
    topic_vectors = embedding_service.embed_texts(topic_queries)

    for topic, t_vec in zip(topics, topic_vectors):
        scored: list[tuple[float, dict]] = []
        for emb_vec, chunk_id, doc_id, doc_name, page_no, content in rows:
            sim = _cosine_similarity(t_vec, list(emb_vec))
            scored.append(
                (
                    sim,
                    {
                        "document_id": str(doc_id),
                        "document_name": doc_name,
                        "page_number": int(page_no),
                        "chunk_id": str(chunk_id),
                        "similarity": round(sim, 4),
                        "snippet": (content or "")[:240],
                        "_full_content": content or "",
                    },
                )
            )

        scored.sort(key=lambda pair: pair[0], reverse=True)
        top_candidates = [pair[1] for pair in scored[:3]]
        max_sim = float(scored[0][0]) if scored else 0.0

        status: CoverageStatus
        method = "embedding_similarity"
        reason = ""

        # Check lexical keyword overlap too so synonym/short-chunk borderline cases still get verified
        top_text_lower = " ".join(c["_full_content"].lower() for c in top_candidates)
        kw_hits = sum(
            1
            for kw in (topic.keywords or [])
            if kw and kw.strip().lower() in top_text_lower
        )

        if max_sim >= COVERED_SIM_THRESHOLD:
            status = "Covered"
            reason = f"Strong semantic match (similarity {max_sim:.2f}) in your subject notes."
        elif max_sim >= BORDERLINE_SIM_THRESHOLD or (kw_hits >= 1 and max_sim >= 0.25):
            method = "embedding_plus_llm_verification"
            snippets_block = "\n\n".join(
                f"[{c['document_name']} p.{c['page_number']} | sim={c['similarity']:.2f}]\n{c['_full_content'][:700]}"
                for c in top_candidates
            )
            verify_prompt = f"""Check if the student's notes cover this syllabus topic (including synonyms or alternate phrasing).

Syllabus Topic: {topic.topic_name}
Keywords/Synonyms: {', '.join(topic.keywords or [])}

Top Retrieved Note Chunks:
{snippets_block}

Respond in JSON:
{{
  "status": "Covered" | "Partially covered" | "Missing",
  "reason": "<brief explanation naming how the notes cover or miss this topic>"
}}"""
            verdict = gemini_service.generate_json_validated(
                verify_prompt,
                BorderlineCoverageLLM,
                user_id=user_id,
            )
            status = verdict.status
            reason = verdict.reason
        else:
            status = "Missing"
            reason = f"No sufficiently close match found in processed notes (top similarity {max_sim:.2f})."

        clean_evidence = [
            {k: v for k, v in cand.items() if k != "_full_content"}
            for cand in top_candidates
            if cand["similarity"] >= 0.25 or status != "Missing"
        ]

        db.add(
            TopicCoverage(
                topic_id=topic.id,
                syllabus_id=syllabus.id,
                user_id=user_id,
                subject_id=subject_id,
                status=status,
                similarity_score=round(max_sim, 4),
                verification_method=method,
                verification_reason=reason,
                evidence_chunks=clean_evidence,
            )
        )


def _to_analysis_response(db: Session, row: SyllabusDocument) -> SyllabusAnalysisResponse:
    subject = get_owned_subject(db, row.user_id, row.subject_id)
    topics = list(
        db.scalars(
            select(SyllabusTopic)
            .options(selectinload(SyllabusTopic.coverage))
            .where(SyllabusTopic.syllabus_id == row.id, SyllabusTopic.user_id == row.user_id)
            .order_by(SyllabusTopic.topic_order.asc())
        )
    )
    items: list[SyllabusTopicItemResponse] = []
    covered = 0
    partial = 0
    missing = 0
    for topic in topics:
        cov = topic.coverage
        status: CoverageStatus = (cov.status if cov else "Missing")  # type: ignore[assignment]
        if status == "Covered":
            covered += 1
        elif status == "Partially covered":
            partial += 1
        else:
            missing += 1
        items.append(
            SyllabusTopicItemResponse(
                id=topic.id,
                topic_order=topic.topic_order,
                topic_name=topic.topic_name,
                unit_label=topic.unit_label,
                keywords=list(topic.keywords or []),
                status=status,
                similarity_score=float(cov.similarity_score if cov else 0.0),
                verification_method=cov.verification_method if cov else "embedding_similarity",
                verification_reason=cov.verification_reason if cov else "",
                evidence_chunks=[
                    EvidenceChunkRef.model_validate(e) for e in (cov.evidence_chunks if cov else [])
                ],
            )
        )

    total = len(items)
    pct = round(((covered + 0.5 * partial) / total) * 100.0, 2) if total > 0 else 0.0
    return SyllabusAnalysisResponse(
        id=row.id,
        subject_id=row.subject_id,
        subject_name=subject.name,
        title=row.title,
        source_type=row.source_type,
        total_topics=total,
        covered_count=covered,
        partially_covered_count=partial,
        missing_count=missing,
        coverage_percentage=pct,
        topics=items,
        created_at=row.created_at,
    )


def analyze_syllabus_text(
    db: Session,
    user_id: uuid.UUID,
    *,
    subject_id: uuid.UUID,
    title: str,
    syllabus_text: str,
    source_type: str = "text",
) -> SyllabusAnalysisResponse:
    """Extract topics from syllabus text and compute subject-scoped coverage."""
    gemini_service.check_user_ai_rate_limit(user_id)
    get_owned_subject(db, user_id, subject_id)

    extracted = _extract_topics_with_llm(user_id, syllabus_text)
    syllabus = SyllabusDocument(
        user_id=user_id,
        subject_id=subject_id,
        title=title.strip()[:255],
        source_type=source_type,
        raw_text=syllabus_text.strip(),
    )
    db.add(syllabus)
    db.flush()

    topic_rows: list[SyllabusTopic] = []
    seen_norm: set[str] = set()
    order_idx = 0
    for item in extracted.topics:
        norm, display = normalize_topic_name(item.topic_name)
        if norm in seen_norm:
            continue
        seen_norm.add(norm)
        order_idx += 1
        t_row = SyllabusTopic(
            syllabus_id=syllabus.id,
            user_id=user_id,
            subject_id=subject_id,
            topic_order=order_idx,
            topic_name=item.topic_name.strip()[:200] or display,
            normalized_topic=norm[:200],
            unit_label=item.unit_label.strip()[:120] if item.unit_label else None,
            keywords=[k.strip()[:60] for k in (item.keywords or []) if k.strip()],
        )
        db.add(t_row)
        topic_rows.append(t_row)

    db.flush()
    _compute_topic_coverages(
        db, user_id=user_id, subject_id=subject_id, syllabus=syllabus, topics=topic_rows
    )
    db.commit()
    db.refresh(syllabus)
    return _to_analysis_response(db, syllabus)


def analyze_syllabus_upload(
    db: Session,
    user_id: uuid.UUID,
    *,
    subject_id: uuid.UUID,
    title: str | None,
    filename: str | None,
    content_type: str | None,
    content: bytes,
) -> SyllabusAnalysisResponse:
    """Extract text from uploaded syllabus PDF/PPT/DOCX/TXT/Image and analyze coverage."""
    gemini_service.check_user_ai_rate_limit(user_id)
    get_owned_subject(db, user_id, subject_id)

    orig_name, file_type, raw_text = _extract_raw_text_from_upload(
        filename=filename, content_type=content_type, content=content
    )
    return analyze_syllabus_text(
        db,
        user_id,
        subject_id=subject_id,
        title=(title.strip() if title and title.strip() else orig_name),
        syllabus_text=raw_text,
        source_type=file_type,
    )


def reanalyze_syllabus(
    db: Session, user_id: uuid.UUID, syllabus_id: uuid.UUID
) -> SyllabusAnalysisResponse:
    """Re-evaluate syllabus topic coverage against latest processed documents in the subject."""
    gemini_service.check_user_ai_rate_limit(user_id)
    syllabus = db.scalar(
        select(SyllabusDocument).where(
            SyllabusDocument.id == syllabus_id,
            SyllabusDocument.user_id == user_id,
        )
    )
    if syllabus is None:
        raise NotFoundError("Syllabus analysis not found.")

    topics = list(
        db.scalars(
            select(SyllabusTopic)
            .where(SyllabusTopic.syllabus_id == syllabus.id, SyllabusTopic.user_id == user_id)
            .order_by(SyllabusTopic.topic_order.asc())
        )
    )
    _compute_topic_coverages(
        db, user_id=user_id, subject_id=syllabus.subject_id, syllabus=syllabus, topics=topics
    )
    db.commit()
    db.refresh(syllabus)
    return _to_analysis_response(db, syllabus)


def list_syllabi(
    db: Session,
    user_id: uuid.UUID,
    *,
    subject_id: uuid.UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedSyllabusResponse:
    filters = [SyllabusDocument.user_id == user_id]
    if subject_id is not None:
        get_owned_subject(db, user_id, subject_id)
        filters.append(SyllabusDocument.subject_id == subject_id)

    total = db.scalar(select(func.count(SyllabusDocument.id)).where(*filters)) or 0
    rows = list(
        db.scalars(
            select(SyllabusDocument)
            .where(*filters)
            .order_by(SyllabusDocument.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return PaginatedSyllabusResponse(
        items=[_to_analysis_response(db, r) for r in rows],
        total=int(total),
        page=page,
        page_size=page_size,
    )


def get_syllabus(
    db: Session, user_id: uuid.UUID, syllabus_id: uuid.UUID
) -> SyllabusAnalysisResponse:
    row = db.scalar(
        select(SyllabusDocument).where(
            SyllabusDocument.id == syllabus_id,
            SyllabusDocument.user_id == user_id,
        )
    )
    if row is None:
        raise NotFoundError("Syllabus analysis not found.")
    return _to_analysis_response(db, row)


def delete_syllabus(
    db: Session, user_id: uuid.UUID, syllabus_id: uuid.UUID
) -> None:
    row = db.scalar(
        select(SyllabusDocument).where(
            SyllabusDocument.id == syllabus_id,
            SyllabusDocument.user_id == user_id,
        )
    )
    if row is None:
        raise NotFoundError("Syllabus analysis not found.")
    db.delete(row)
    db.commit()


def explain_syllabus_topic(
    db: Session, user_id: uuid.UUID, topic_id: uuid.UUID
) -> TopicExplainResponse:
    """Generate a clear explanation for a syllabus topic, citing subject chunks if available."""
    gemini_service.check_user_ai_rate_limit(user_id)
    topic = db.scalar(
        select(SyllabusTopic).where(
            SyllabusTopic.id == topic_id,
            SyllabusTopic.user_id == user_id,
        )
    )
    if topic is None:
        raise NotFoundError("Syllabus topic not found.")

    subject = get_owned_subject(db, user_id, topic.subject_id)
    cov = topic.coverage
    evidence = [EvidenceChunkRef.model_validate(e) for e in (cov.evidence_chunks if cov else [])]

    if evidence:
        notes_ctx = "\n\n".join(
            f"[{e.document_name} p.{e.page_number}]\n{e.snippet}" for e in evidence
        )
        prompt = (
            f"Explain the syllabus topic '{topic.topic_name}' for subject '{subject.name}'.\n"
            f"Ground your explanation in these retrieved note excerpts and note any remaining sub-parts to study further:\n{notes_ctx}"
        )
    else:
        prompt = (
            f"The topic '{topic.topic_name}' (subject: '{subject.name}') is missing from the student's uploaded notes.\n"
            "Begin with a note stating it was not found in uploaded notes, then provide a clear foundational study guide "
            "(definition, core concepts, and key exam takeaways)."
        )

    explanation = gemini_service.generate_text(prompt, user_id=user_id, temperature=0.25)
    return TopicExplainResponse(
        topic_id=topic.id,
        topic_name=topic.topic_name,
        explanation=explanation.strip(),
        sources=evidence,
    )


def generate_questions_for_syllabus_topic(
    db: Session, user_id: uuid.UUID, topic_id: uuid.UUID, *, count: int = 3
) -> GeneratedQuestionBatchResponse:
    """Generate and save MCQ practice questions for a missing or partially covered syllabus topic."""
    gemini_service.check_user_ai_rate_limit(user_id)
    topic = db.scalar(
        select(SyllabusTopic).where(
            SyllabusTopic.id == topic_id,
            SyllabusTopic.user_id == user_id,
        )
    )
    if topic is None:
        raise NotFoundError("Syllabus topic not found.")

    subject = get_owned_subject(db, user_id, topic.subject_id)
    cov = topic.coverage
    evidence = cov.evidence_chunks if cov else []
    context_str = "\n".join(
        f"[{e['document_name']} p.{e['page_number']}]: {e['snippet']}" for e in evidence
    )

    prompt = (
        f"Generate exactly {count} Multiple Choice Questions (4 distinct options each, exact correct_answer matching one option) "
        f"covering the syllabus topic '{topic.topic_name}' in subject '{subject.name}'.\n"
    )
    if context_str:
        prompt += f"Use this context from the student's notes:\n{context_str}\n"
    else:
        prompt += "Note: this syllabus topic is not yet in the student's uploaded notes, so focus on foundational exam concepts.\n"

    prompt += 'Return JSON: {"questions": [{"question_text": "...", "options": ["A", "B", "C", "D"], "correct_answer": "A", "explanation": "...", "topic": "...", "marks": 1}]}'

    schema_cls = build_strict_questions_schema("mcq")
    validated = gemini_service.generate_json_validated(
        prompt, schema_cls, user_id=user_id
    )

    saved: list[QuestionResponse] = []
    chunk_ids = [str(e["chunk_id"]) for e in evidence if e.get("chunk_id")]
    refs = [
        {
            "document_id": e["document_id"],
            "document_name": e["document_name"],
            "page_number": e["page_number"],
            "chunk_id": e["chunk_id"],
            "excerpt": (e.get("snippet") or "")[:220],
        }
        for e in evidence
    ]

    for item in validated.questions[:count]:
        row = Question(
            user_id=user_id,
            subject_id=topic.subject_id,
            unit_id=None,
            document_id=None,
            question_type="mcq",
            difficulty="Medium",
            marks=1,
            topic=topic.topic_name[:150],
            question_text=item.question_text,
            options=item.options,
            correct_answer=item.correct_answer,
            explanation=item.explanation,
            source_chunk_ids=chunk_ids,
            sources=refs,
        )
        db.add(row)
        db.flush()
        saved.append(_to_question_response(row))

    db.commit()
    return GeneratedQuestionBatchResponse(items=saved)
