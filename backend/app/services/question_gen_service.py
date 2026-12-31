"""Grounded question generation and question bank management service."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.study_material import Question
from app.schemas.study_material import (
    GeneratedQuestionBatchResponse,
    MaterialSourceRef,
    PaginatedQuestionsResponse,
    QuestionGenerateRequest,
    QuestionResponse,
    QuestionType,
    build_strict_questions_schema,
)
from app.services import gemini_service
from app.services.scope_service import build_generation_context, load_scoped_chunks
from app.services.subject_service import get_owned_subject

_QUESTION_INSTRUCTIONS: dict[QuestionType, str] = {
    "mcq": "Generate Multiple Choice Questions with EXACTLY 4 distinct options and correct_answer matching EXACTLY one of those 4 options.",
    "true_false": "Generate True/False statements with options=['True', 'False'] and correct_answer set to 'True' or 'False'.",
    "fill_blank": "Generate fill-in-the-blank questions containing '____' where the missing term goes, with options=null and exact correct_answer.",
    "short": "Generate concise short-answer questions (2 marks) with clear model answers and explanations.",
    "long": "Generate analytical long-answer questions (5 marks) with comprehensive model answers.",
    "exam_3_marks": "Generate 3-mark university exam questions with concise model answers (3 marks).",
    "exam_5_marks": "Generate 5-mark university exam questions with structured model answers (5 marks).",
    "exam_7_marks": "Generate 7-mark university exam questions with detailed model answers (7 marks).",
}


def get_owned_question(db: Session, user_id: uuid.UUID, question_id: uuid.UUID) -> Question:
    """Return a Question owned by user_id or raise NotFoundError."""
    row = db.scalar(
        select(Question).where(Question.id == question_id, Question.user_id == user_id)
    )
    if row is None:
        raise NotFoundError("Question not found.")
    return row


def _to_question_response(row: Question) -> QuestionResponse:
    return QuestionResponse(
        id=row.id,
        user_id=row.user_id,
        subject_id=row.subject_id,
        unit_id=row.unit_id,
        document_id=row.document_id,
        question_type=row.question_type,  # type: ignore[arg-type]
        difficulty=row.difficulty,  # type: ignore[arg-type]
        marks=row.marks,
        topic=row.topic,
        question_text=row.question_text,
        options=row.options,
        correct_answer=row.correct_answer,
        explanation=row.explanation,
        source_chunk_ids=row.source_chunk_ids or [],
        sources=[MaterialSourceRef.model_validate(s) for s in (row.sources or [])],
        created_at=row.created_at,
        updated_at=row.updated_at,
    )


def generate_questions(
    db: Session,
    user_id: uuid.UUID,
    payload: QuestionGenerateRequest,
) -> GeneratedQuestionBatchResponse:
    """Generate, validate against strict type rules, and save questions grounded in scoped chunks."""
    gemini_service.check_user_ai_rate_limit(user_id)
    scoped = load_scoped_chunks(
        db,
        user_id=user_id,
        subject_id=payload.subject_id,
        unit_id=payload.unit_id,
        document_id=payload.document_id,
    )

    context_text, _ = build_generation_context(scoped.chunks, user_id=user_id)
    strict_schema = build_strict_questions_schema(payload.question_type)

    prompt = (
        f"Subject: {scoped.subject_name}\n"
        f"Question Type: {payload.question_type}\n"
        f"Difficulty: {payload.difficulty}\n"
        f"Count: Generate exactly {payload.count} questions.\n"
        + (f"Focus Topic: {payload.focus_topic.strip()}\n" if payload.focus_topic else "")
        + f"\nRules: {_QUESTION_INSTRUCTIONS[payload.question_type]}\n"
        + "Ground every question, answer, and explanation strictly in the study material below.\n\n"
        + f"Study Material:\n{context_text}"
    )

    generated = gemini_service.generate_json_validated(
        prompt,
        strict_schema,
        system_instruction="You are Memora AI Question Bank Generator. Return strict JSON matching the schema.",
        user_id=None,
    )

    saved_rows: list[Question] = []
    serialized_sources = [s.model_dump(mode="json") for s in scoped.sources]
    for item in generated.questions[: payload.count]:
        q_row = Question(
            user_id=user_id,
            subject_id=payload.subject_id,
            unit_id=payload.unit_id,
            document_id=payload.document_id,
            question_type=payload.question_type,
            difficulty=payload.difficulty,
            marks=item.marks,
            topic=item.topic,
            question_text=item.question_text,
            options=item.options,
            correct_answer=item.correct_answer,
            explanation=item.explanation,
            source_chunk_ids=scoped.source_chunk_ids,
            sources=serialized_sources,
        )
        db.add(q_row)
        saved_rows.append(q_row)

    db.commit()
    for row in saved_rows:
        db.refresh(row)

    return GeneratedQuestionBatchResponse(items=[_to_question_response(r) for r in saved_rows])


def list_questions(
    db: Session,
    user_id: uuid.UUID,
    *,
    subject_id: uuid.UUID | None = None,
    unit_id: uuid.UUID | None = None,
    document_id: uuid.UUID | None = None,
    question_type: str | None = None,
    difficulty: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedQuestionsResponse:
    """List paginated generated questions owned by user_id."""
    filters = [Question.user_id == user_id]
    if subject_id is not None:
        get_owned_subject(db, user_id, subject_id)
        filters.append(Question.subject_id == subject_id)
    if unit_id is not None:
        filters.append(Question.unit_id == unit_id)
    if document_id is not None:
        filters.append(Question.document_id == document_id)
    if question_type and question_type.strip():
        filters.append(Question.question_type == question_type.strip())
    if difficulty and difficulty.strip():
        filters.append(Question.difficulty == difficulty.strip())
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(Question.question_text.ilike(pattern) | Question.topic.ilike(pattern))

    total = db.scalar(select(func.count(Question.id)).where(*filters)) or 0
    rows = list(
        db.scalars(
            select(Question)
            .where(*filters)
            .order_by(Question.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return PaginatedQuestionsResponse(
        items=[_to_question_response(r) for r in rows],
        total=int(total),
        page=page,
        page_size=page_size,
    )


def regenerate_question(
    db: Session, user_id: uuid.UUID, question_id: uuid.UUID
) -> QuestionResponse:
    """Regenerate a single owned question from its original scope and settings."""
    existing = get_owned_question(db, user_id, question_id)
    gemini_service.check_user_ai_rate_limit(user_id)

    scoped = load_scoped_chunks(
        db,
        user_id=user_id,
        subject_id=existing.subject_id,
        unit_id=existing.unit_id,
        document_id=existing.document_id,
    )
    context_text, _ = build_generation_context(scoped.chunks, user_id=user_id)
    q_type: QuestionType = existing.question_type  # type: ignore[assignment]
    strict_schema = build_strict_questions_schema(q_type)

    prompt = (
        f"Subject: {scoped.subject_name}\n"
        f"Question Type: {q_type}\n"
        f"Difficulty: {existing.difficulty}\n"
        f"Topic Focus: {existing.topic}\n"
        "Generate 1 fresh, distinct question replacing the previous one.\n"
        f"Rules: {_QUESTION_INSTRUCTIONS[q_type]}\n\n"
        f"Study Material:\n{context_text}"
    )

    generated = gemini_service.generate_json_validated(
        prompt,
        strict_schema,
        system_instruction="You are Memora AI Question Bank Generator. Return strict JSON matching the schema.",
        user_id=None,
    )
    item = generated.questions[0]
    existing.topic = item.topic
    existing.question_text = item.question_text
    existing.options = item.options
    existing.correct_answer = item.correct_answer
    existing.explanation = item.explanation
    existing.marks = item.marks
    existing.source_chunk_ids = scoped.source_chunk_ids
    existing.sources = [s.model_dump(mode="json") for s in scoped.sources]
    db.commit()
    db.refresh(existing)
    return _to_question_response(existing)


def delete_question(db: Session, user_id: uuid.UUID, question_id: uuid.UUID) -> None:
    row = get_owned_question(db, user_id, question_id)
    db.delete(row)
    db.commit()
