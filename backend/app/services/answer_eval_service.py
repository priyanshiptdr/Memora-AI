"""Grounded AI answer evaluator (typed & OCR handwritten) with strict rubric validation."""

import math
import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session, selectinload

from app.core.config import get_settings
from app.core.exceptions import NotFoundError, ValidationAppError
from app.models.answer_eval import AnswerEvaluation, AnswerSubmission
from app.models.document import Document
from app.models.study_material import Question
from app.schemas.answer_eval import (
    DEFAULT_SEVEN_MARK_RUBRIC,
    AnswerEvaluationResponse,
    AnswerSubmissionDetailResponse,
    CriterionScoreItem,
    EvaluateAnswerRequest,
    OCRPreviewResponse,
    PaginatedAnswerSubmissionsResponse,
    RubricCriterion,
    build_strict_evaluation_schema,
)
from app.schemas.study_material import MaterialSourceRef
from app.services import gemini_service, rag_service
from app.services.ocr_service import ExtractionError, extract_text_from_image_bytes
from app.services.subject_service import get_owned_subject
from app.services.unit_service import get_owned_unit
from app.utils.file_validation import validate_upload_bytes

ALLOWED_HANDWRITING_EXTS = {".png", ".jpg", ".jpeg", ".webp"}


def extract_handwritten_answer_ocr(
    *,
    filename: str | None,
    content_type: str | None,
    content: bytes,
) -> OCRPreviewResponse:
    """Validate uploaded image bytes and run Tesseract OCR for user review before grading."""
    max_bytes = get_settings().MAX_UPLOAD_SIZE_MB * 1024 * 1024
    validated = validate_upload_bytes(
        filename=filename,
        content_type=content_type,
        content=content,
        max_size_bytes=max_bytes,
    )
    if validated.extension not in ALLOWED_HANDWRITING_EXTS:
        raise ValidationAppError(
            "Handwritten answer upload must be an image (.png, .jpg, .jpeg, or .webp)."
        )
    try:
        text = extract_text_from_image_bytes(content)
    except ExtractionError as exc:
        raise ValidationAppError(str(exc)) from exc

    return OCRPreviewResponse(
        filename=validated.original_name,
        extracted_text=text,
    )


def _to_submission_detail(row: AnswerSubmission) -> AnswerSubmissionDetailResponse:
    eval_resp: AnswerEvaluationResponse | None = None
    if row.evaluation is not None:
        ev = row.evaluation
        eval_resp = AnswerEvaluationResponse(
            id=ev.id,
            submission_id=ev.submission_id,
            total_marks_awarded=float(ev.total_marks_awarded),
            max_marks=int(ev.max_marks),
            percentage=float(ev.percentage),
            ai_estimate_label=ev.ai_estimate_label,
            criterion_scores=[CriterionScoreItem.model_validate(c) for c in (ev.criterion_scores or [])],
            missing_points=list(ev.missing_points or []),
            factual_issues=list(ev.factual_issues or []),
            suggestions=list(ev.suggestions or []),
            model_answer=ev.model_answer,
            reasoning=ev.reasoning,
            sources=[MaterialSourceRef.model_validate(s) for s in (ev.sources or [])],
            created_at=ev.created_at,
        )
    return AnswerSubmissionDetailResponse(
        id=row.id,
        user_id=row.user_id,
        subject_id=row.subject_id,
        unit_id=row.unit_id,
        question_id=row.question_id,
        question_text=row.question_text,
        submission_type=row.submission_type,  # type: ignore[arg-type]
        original_image_name=row.original_image_name,
        extracted_ocr_text=row.extracted_ocr_text,
        final_answer_text=row.final_answer_text,
        max_marks=int(row.max_marks),
        rubric_criteria=[RubricCriterion.model_validate(c) for c in (row.rubric_criteria or [])],
        created_at=row.created_at,
        evaluation=eval_resp,
    )


def evaluate_answer(
    db: Session,
    user_id: uuid.UUID,
    payload: EvaluateAnswerRequest,
) -> AnswerSubmissionDetailResponse:
    """Evaluate a student's typed or OCR-edited answer against a rubric using RAG-grounded chunks."""
    gemini_service.check_user_ai_rate_limit(user_id)
    subject = get_owned_subject(db, user_id, payload.subject_id)
    if payload.unit_id is not None:
        get_owned_unit(db, user_id, payload.subject_id, payload.unit_id)
    if payload.question_id is not None:
        q = db.scalar(
            select(Question).where(
                Question.id == payload.question_id,
                Question.user_id == user_id,
                Question.subject_id == payload.subject_id,
            )
        )
        if q is None:
            raise NotFoundError("Referenced question not found in this subject.")

    processed_count = db.scalar(
        select(func.count(Document.id)).where(
            Document.user_id == user_id,
            Document.subject_id == payload.subject_id,
            Document.status == "Processed",
        )
    ) or 0
    if processed_count == 0:
        raise ValidationAppError(
            "Please upload and process at least one document in this subject so Memora AI can ground the evaluation."
        )

    criteria = payload.rubric_criteria or DEFAULT_SEVEN_MARK_RUBRIC
    total_max_marks = int(math.ceil(sum(c.max_marks for c in criteria)))

    chunks = rag_service.retrieve_relevant_chunks(
        db,
        user_id=user_id,
        subject_id=payload.subject_id,
        query_text=f"{payload.question_text}\n{payload.final_answer_text[:500]}",
        top_k=6,
    )

    context_blocks = "\n\n".join(
        f"[SOURCE: {c.document_name} | Page {c.page_number}]\n{c.content}"
        for c in chunks
    ) or "No matching chunks exceeded retrieval threshold; evaluate carefully."

    rubric_lines = "\n".join(
        f"- {c.name} (max_marks={c.max_marks}): {c.description}"
        for c in criteria
    )

    prompt = f"""You are a university academic evaluator for subject "{subject.name}".
Grade the student's answer strictly according to the rubric below and ONLY using facts supported by the reference course chunks.
Be fair, transparent, and constructive. NEVER award marks exceeding each criterion's max_marks, and never award negative marks.

Question (Total Max Marks: {total_max_marks}):
{payload.question_text.strip()}

Rubric Criteria:
{rubric_lines}

Reference Course Material (Student's Subject Notes):
{context_blocks}

Student's Submitted Answer:
{payload.final_answer_text.strip()}

Return JSON matching this exact structure:
{{
  "criterion_scores": [
    {{
      "criterion": "<exact criterion name from rubric>",
      "marks_awarded": <number between 0 and criterion max_marks>,
      "max_marks": <criterion max_marks>,
      "feedback": "<specific feedback for this criterion>"
    }}
  ],
  "missing_points": ["..."],
  "factual_issues": ["..."],
  "suggestions": ["..."],
  "model_answer": "<complete ideal answer worthy of full marks>",
  "reasoning": "<overall justification explaining the AI estimate mark breakdown>"
}}"""

    schema_cls = build_strict_evaluation_schema(criteria)
    validated = gemini_service.generate_json_validated(
        prompt,
        schema_cls,
        user_id=user_id,
    )

    awarded = round(
        min(
            float(total_max_marks),
            max(0.0, sum(float(item.marks_awarded) for item in validated.criterion_scores)),
        ),
        2,
    )
    pct = round((awarded / float(total_max_marks)) * 100.0, 2) if total_max_marks > 0 else 0.0

    # Real metadata-backed source list
    seen_refs: set[tuple[str, int]] = set()
    real_sources: list[dict] = []
    for chunk in chunks:
        key = (str(chunk.document_id), int(chunk.page_number))
        if key in seen_refs:
            continue
        seen_refs.add(key)
        real_sources.append(
            {
                "document_id": str(chunk.document_id),
                "document_name": chunk.document_name,
                "page_number": int(chunk.page_number),
                "chunk_id": str(chunk.chunk_id),
                "excerpt": (chunk.content or "")[:220],
            }
        )

    submission = AnswerSubmission(
        user_id=user_id,
        subject_id=payload.subject_id,
        unit_id=payload.unit_id,
        question_id=payload.question_id,
        question_text=payload.question_text.strip(),
        submission_type=payload.submission_type,
        original_image_name=payload.original_image_name,
        extracted_ocr_text=payload.extracted_ocr_text,
        final_answer_text=payload.final_answer_text.strip(),
        max_marks=total_max_marks,
        rubric_criteria=[c.model_dump() for c in criteria],
    )
    db.add(submission)
    db.flush()

    evaluation = AnswerEvaluation(
        submission_id=submission.id,
        user_id=user_id,
        subject_id=payload.subject_id,
        total_marks_awarded=awarded,
        max_marks=total_max_marks,
        percentage=pct,
        ai_estimate_label="AI estimate (not an official grade)",
        criterion_scores=[
            {
                "criterion": item.criterion,
                "marks_awarded": round(float(item.marks_awarded), 2),
                "max_marks": float(item.max_marks),
                "feedback": item.feedback,
            }
            for item in validated.criterion_scores
        ],
        missing_points=list(validated.missing_points),
        factual_issues=list(validated.factual_issues),
        suggestions=list(validated.suggestions),
        model_answer=validated.model_answer,
        reasoning=validated.reasoning,
        sources=real_sources,
    )
    db.add(evaluation)
    db.commit()
    db.refresh(submission)
    return _to_submission_detail(submission)


def list_submissions(
    db: Session,
    user_id: uuid.UUID,
    *,
    subject_id: uuid.UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedAnswerSubmissionsResponse:
    """List past evaluated submissions owned by user_id."""
    filters = [AnswerSubmission.user_id == user_id]
    if subject_id is not None:
        get_owned_subject(db, user_id, subject_id)
        filters.append(AnswerSubmission.subject_id == subject_id)

    total = db.scalar(select(func.count(AnswerSubmission.id)).where(*filters)) or 0
    rows = list(
        db.scalars(
            select(AnswerSubmission)
            .options(selectinload(AnswerSubmission.evaluation))
            .where(*filters)
            .order_by(AnswerSubmission.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return PaginatedAnswerSubmissionsResponse(
        items=[_to_submission_detail(r) for r in rows],
        total=int(total),
        page=page,
        page_size=page_size,
    )


def get_submission(
    db: Session, user_id: uuid.UUID, submission_id: uuid.UUID
) -> AnswerSubmissionDetailResponse:
    """Fetch a single owned answer submission and evaluation."""
    row = db.scalar(
        select(AnswerSubmission).where(
            AnswerSubmission.id == submission_id,
            AnswerSubmission.user_id == user_id,
        )
    )
    if row is None:
        raise NotFoundError("Answer submission not found.")
    return _to_submission_detail(row)


def delete_submission(
    db: Session, user_id: uuid.UUID, submission_id: uuid.UUID
) -> None:
    """Delete an owned answer submission and its evaluation."""
    row = db.scalar(
        select(AnswerSubmission).where(
            AnswerSubmission.id == submission_id,
            AnswerSubmission.user_id == user_id,
        )
    )
    if row is None:
        raise NotFoundError("Answer submission not found.")
    db.delete(row)
    db.commit()
