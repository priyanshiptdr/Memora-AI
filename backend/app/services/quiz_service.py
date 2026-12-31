"""Quiz creation, server-enforced attempt timer, anti-tamper state, and rule-based scoring."""

import random
import re
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError, ValidationAppError
from app.models.flashcard_quiz import Quiz, QuizAttempt, UserAnswer
from app.models.study_material import Question
from app.schemas.flashcard_quiz import (
    ObjectiveQuestionTypes,
    PaginatedAttemptHistoryResponse,
    PaginatedQuizzesResponse,
    QuizAttemptResultResponse,
    QuizAttemptStateResponse,
    QuizAttemptSummaryItem,
    QuizCreateRequest,
    QuizQuestionPrompt,
    QuizQuestionReviewItem,
    QuizResponse,
    SaveAnswerRequest,
    TopicBreakdownItem,
)
from app.schemas.study_material import QuestionGenerateRequest
from app.services import analytics_service, question_gen_service
from app.services.subject_service import get_owned_subject
from app.services.unit_service import get_owned_unit


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def _normalize_objective_text(value: str | None) -> str:
    if not value:
        return ""
    return re.sub(r"\s+", " ", value.strip().lower())


def get_owned_quiz(db: Session, user_id: uuid.UUID, quiz_id: uuid.UUID) -> Quiz:
    quiz = db.scalar(select(Quiz).where(Quiz.id == quiz_id, Quiz.user_id == user_id))
    if quiz is None:
        raise NotFoundError("Quiz not found.")
    return quiz


def get_owned_attempt(db: Session, user_id: uuid.UUID, attempt_id: uuid.UUID) -> QuizAttempt:
    attempt = db.scalar(
        select(QuizAttempt).where(
            QuizAttempt.id == attempt_id,
            QuizAttempt.user_id == user_id,
        )
    )
    if attempt is None:
        raise NotFoundError("Quiz attempt not found.")
    return attempt


def _to_quiz_response(quiz: Quiz) -> QuizResponse:
    return QuizResponse(
        id=quiz.id,
        user_id=quiz.user_id,
        subject_id=quiz.subject_id,
        unit_id=quiz.unit_id,
        title=quiz.title,
        topic_filter=quiz.topic_filter,
        difficulty=quiz.difficulty,
        question_type=quiz.question_type,
        time_limit_seconds=quiz.time_limit_seconds,
        question_count=len(quiz.question_ids or []),
        total_marks=quiz.total_marks,
        created_at=quiz.created_at,
    )


def create_quiz(db: Session, user_id: uuid.UUID, payload: QuizCreateRequest) -> QuizResponse:
    """Create a quiz from the user's question bank or by generating fresh questions."""
    subject = get_owned_subject(db, user_id, payload.subject_id)
    if payload.unit_id is not None:
        get_owned_unit(db, user_id, payload.subject_id, payload.unit_id)

    selected_questions: list[Question] = []
    if payload.source_mode == "generate_fresh":
        q_type = payload.question_type or "mcq"
        generated = question_gen_service.generate_questions(
            db,
            user_id,
            QuestionGenerateRequest(
                subject_id=payload.subject_id,
                unit_id=payload.unit_id,
                question_type=q_type,  # type: ignore[arg-type]
                difficulty=payload.difficulty or "Medium",
                count=min(15, payload.count),
                focus_topic=payload.topic_filter,
            ),
        )
        gen_ids = [item.id for item in generated.items]
        selected_questions = list(
            db.scalars(
                select(Question).where(
                    Question.id.in_(gen_ids),
                    Question.user_id == user_id,
                )
            )
        )
    else:
        filters = [Question.user_id == user_id, Question.subject_id == payload.subject_id]
        if payload.unit_id is not None:
            filters.append(Question.unit_id == payload.unit_id)
        if payload.difficulty is not None:
            filters.append(Question.difficulty == payload.difficulty)
        if payload.question_type is not None:
            filters.append(Question.question_type == payload.question_type)
        if payload.topic_filter and payload.topic_filter.strip():
            filters.append(Question.topic.ilike(f"%{payload.topic_filter.strip()}%"))

        pool = list(db.scalars(select(Question).where(*filters)))
        if not pool:
            raise ValidationAppError(
                "No matching questions found in your question bank. Generate questions first or switch to 'Generate fresh'."
            )
        if len(pool) > payload.count:
            selected_questions = random.sample(pool, payload.count)
        else:
            selected_questions = pool

    title = (payload.title or "").strip() or f"{subject.name} Practice Quiz"
    time_limit_seconds = (
        payload.time_limit_minutes * 60 if payload.time_limit_minutes is not None else None
    )
    total_marks = sum(q.marks for q in selected_questions)

    quiz = Quiz(
        user_id=user_id,
        subject_id=payload.subject_id,
        unit_id=payload.unit_id,
        title=title,
        topic_filter=payload.topic_filter.strip() if payload.topic_filter else None,
        difficulty=payload.difficulty,
        question_type=payload.question_type,
        time_limit_seconds=time_limit_seconds,
        question_ids=[str(q.id) for q in selected_questions],
        total_marks=total_marks,
    )
    db.add(quiz)
    db.commit()
    db.refresh(quiz)
    return _to_quiz_response(quiz)


def list_quizzes(
    db: Session,
    user_id: uuid.UUID,
    *,
    subject_id: uuid.UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedQuizzesResponse:
    filters = [Quiz.user_id == user_id]
    if subject_id is not None:
        get_owned_subject(db, user_id, subject_id)
        filters.append(Quiz.subject_id == subject_id)

    total = db.scalar(select(func.count(Quiz.id)).where(*filters)) or 0
    rows = list(
        db.scalars(
            select(Quiz)
            .where(*filters)
            .order_by(Quiz.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return PaginatedQuizzesResponse(
        items=[_to_quiz_response(r) for r in rows],
        total=int(total),
        page=page,
        page_size=page_size,
    )


def _load_ordered_quiz_questions(db: Session, user_id: uuid.UUID, quiz: Quiz) -> list[Question]:
    q_ids = [uuid.UUID(qid) for qid in (quiz.question_ids or [])]
    if not q_ids:
        return []
    rows = list(
        db.scalars(
            select(Question).where(
                Question.id.in_(q_ids),
                Question.user_id == user_id,
            )
        )
    )
    by_id = {q.id: q for q in rows}
    return [by_id[qid] for qid in q_ids if qid in by_id]


def _finalize_attempt(
    db: Session,
    attempt: QuizAttempt,
    quiz: Quiz,
    *,
    timed_out: bool,
) -> QuizAttempt:
    """Server-side scoring of an attempt (objective=rule_based, subjective=self_assessed)."""
    if attempt.status in {"submitted", "timed_out"}:
        return attempt

    now = datetime.now(timezone.utc)
    questions = _load_ordered_quiz_questions(db, attempt.user_id, quiz)
    answers = list(
        db.scalars(
            select(UserAnswer).where(
                UserAnswer.attempt_id == attempt.id,
                UserAnswer.user_id == attempt.user_id,
            )
        )
    )
    ans_by_qid = {ans.question_id: ans for ans in answers}

    score = 0.0
    objective_max = 0.0
    objective_count = 0
    objective_correct = 0
    topic_rollups: dict[str, dict[str, object]] = {}

    for q in questions:
        ans = ans_by_qid.get(q.id)
        if ans is None:
            ans = UserAnswer(
                attempt_id=attempt.id,
                question_id=q.id,
                user_id=attempt.user_id,
                selected_answer=None,
            )
            db.add(ans)

        if q.question_type in ObjectiveQuestionTypes:
            objective_count += 1
            objective_max += float(q.marks)
            ans.scoring_mode = "rule_based"
            is_right = _normalize_objective_text(ans.selected_answer) == _normalize_objective_text(
                q.correct_answer
            )
            ans.is_correct = is_right
            ans.marks_awarded = float(q.marks) if is_right else 0.0
            score += ans.marks_awarded
            if is_right:
                objective_correct += 1

            t_key, t_display = analytics_service.normalize_topic_name(q.topic)
            bucket = topic_rollups.setdefault(
                t_key, {"topic": t_display, "attempts": 0, "correct": 0}
            )
            bucket["attempts"] = int(bucket["attempts"]) + 1
            if is_right:
                bucket["correct"] = int(bucket["correct"]) + 1
        else:
            ans.scoring_mode = "self_assessed"
            ans.is_correct = None
            ans.marks_awarded = 0.0

    for rollup in topic_rollups.values():
        analytics_service.record_topic_event(
            db,
            user_id=attempt.user_id,
            subject_id=quiz.subject_id,
            topic=str(rollup["topic"]),
            attempts_delta=int(rollup["attempts"]),
            correct_delta=int(rollup["correct"]),
            occurred_at=now,
        )

    duration_sec = max(0, int((now - _as_utc(attempt.started_at)).total_seconds()))
    analytics_service.log_study_session(
        db,
        user_id=attempt.user_id,
        subject_id=quiz.subject_id,
        activity_type="quiz_completed",
        attempts_delta=max(1, objective_count),
        correct_delta=objective_correct,
        duration_seconds=duration_sec,
        metadata_json={"quiz_id": str(quiz.id), "attempt_id": str(attempt.id)},
        occurred_at=now,
    )

    attempt.status = "timed_out" if timed_out else "submitted"
    attempt.submitted_at = now
    attempt.score = round(score, 2)
    attempt.max_score = round(objective_max, 2)
    attempt.percentage = round((score / objective_max) * 100.0, 2) if objective_max > 0 else 0.0
    db.commit()
    db.refresh(attempt)
    return attempt


def _check_and_expire_attempt(db: Session, attempt: QuizAttempt, quiz: Quiz) -> bool:
    if attempt.status != "in_progress" or attempt.expires_at is None:
        return False
    now = datetime.now(timezone.utc)
    if _as_utc(attempt.expires_at) <= now:
        _finalize_attempt(db, attempt, quiz, timed_out=True)
        return True
    return False


def start_quiz_attempt(
    db: Session, user_id: uuid.UUID, quiz_id: uuid.UUID
) -> QuizAttemptStateResponse:
    """Start a new attempt (or resume an active in-progress attempt) for an owned quiz."""
    quiz = get_owned_quiz(db, user_id, quiz_id)

    # Check if user already has an in-progress attempt for this quiz
    existing = db.scalar(
        select(QuizAttempt).where(
            QuizAttempt.quiz_id == quiz.id,
            QuizAttempt.user_id == user_id,
            QuizAttempt.status == "in_progress",
        )
    )
    if existing is not None:
        expired = _check_and_expire_attempt(db, existing, quiz)
        if not expired:
            return get_attempt_state(db, user_id, existing.id)

    now = datetime.now(timezone.utc)
    expires_at = (
        now + timedelta(seconds=quiz.time_limit_seconds)
        if quiz.time_limit_seconds is not None
        else None
    )
    attempt = QuizAttempt(
        quiz_id=quiz.id,
        user_id=user_id,
        status="in_progress",
        started_at=now,
        expires_at=expires_at,
        current_question_index=0,
    )
    db.add(attempt)
    db.commit()
    db.refresh(attempt)
    return get_attempt_state(db, user_id, attempt.id)


def get_attempt_state(
    db: Session, user_id: uuid.UUID, attempt_id: uuid.UUID
) -> QuizAttemptStateResponse:
    """Return current attempt questions (sanitized, without answers) and saved progress."""
    attempt = get_owned_attempt(db, user_id, attempt_id)
    quiz = get_owned_quiz(db, user_id, attempt.quiz_id)
    _check_and_expire_attempt(db, attempt, quiz)

    questions = _load_ordered_quiz_questions(db, user_id, quiz)
    saved_rows = list(
        db.scalars(
            select(UserAnswer).where(
                UserAnswer.attempt_id == attempt.id,
                UserAnswer.user_id == user_id,
            )
        )
    )
    saved_map = {
        str(row.question_id): row.selected_answer
        for row in saved_rows
        if row.selected_answer is not None
    }

    now = datetime.now(timezone.utc)
    remaining: int | None = None
    if attempt.expires_at is not None:
        remaining = max(0, int((_as_utc(attempt.expires_at) - now).total_seconds()))

    return QuizAttemptStateResponse(
        attempt_id=attempt.id,
        quiz_id=quiz.id,
        quiz_title=quiz.title,
        status=attempt.status,  # type: ignore[arg-type]
        started_at=_as_utc(attempt.started_at),
        expires_at=_as_utc(attempt.expires_at) if attempt.expires_at else None,
        remaining_seconds=remaining,
        current_question_index=attempt.current_question_index,
        questions=[
            QuizQuestionPrompt(
                id=q.id,
                question_type=q.question_type,
                difficulty=q.difficulty,
                marks=q.marks,
                topic=q.topic,
                question_text=q.question_text,
                options=q.options,
            )
            for q in questions
        ],
        saved_answers=saved_map,
    )


def save_attempt_answer(
    db: Session,
    user_id: uuid.UUID,
    attempt_id: uuid.UUID,
    payload: SaveAnswerRequest,
) -> QuizAttemptStateResponse:
    """Save an answer mid-quiz; auto-submits if the server timer has already expired."""
    attempt = get_owned_attempt(db, user_id, attempt_id)
    quiz = get_owned_quiz(db, user_id, attempt.quiz_id)

    if _check_and_expire_attempt(db, attempt, quiz):
        raise ConflictError("Quiz timer expired; your attempt has been automatically submitted.")

    if attempt.status != "in_progress":
        raise ConflictError("This quiz attempt has already been submitted.")

    if str(payload.question_id) not in set(quiz.question_ids or []):
        raise ValidationAppError("Question does not belong to this quiz.")

    existing = db.scalar(
        select(UserAnswer).where(
            UserAnswer.attempt_id == attempt.id,
            UserAnswer.question_id == payload.question_id,
            UserAnswer.user_id == user_id,
        )
    )
    if existing is None:
        existing = UserAnswer(
            attempt_id=attempt.id,
            question_id=payload.question_id,
            user_id=user_id,
            selected_answer=payload.selected_answer,
        )
        db.add(existing)
    else:
        existing.selected_answer = payload.selected_answer

    if payload.current_question_index is not None:
        attempt.current_question_index = min(
            max(0, payload.current_question_index),
            max(0, len(quiz.question_ids or []) - 1),
        )

    db.commit()
    return get_attempt_state(db, user_id, attempt.id)


def submit_quiz_attempt(
    db: Session, user_id: uuid.UUID, attempt_id: uuid.UUID
) -> QuizAttemptResultResponse:
    """Finalize and score an attempt on the server, returning review + breakdown."""
    attempt = get_owned_attempt(db, user_id, attempt_id)
    quiz = get_owned_quiz(db, user_id, attempt.quiz_id)

    timed_out = False
    if attempt.expires_at is not None and _as_utc(attempt.expires_at) <= datetime.now(timezone.utc):
        timed_out = True

    if attempt.status == "in_progress":
        _finalize_attempt(db, attempt, quiz, timed_out=timed_out)

    return get_attempt_result(db, user_id, attempt.id)


def get_attempt_result(
    db: Session, user_id: uuid.UUID, attempt_id: uuid.UUID
) -> QuizAttemptResultResponse:
    """Return full scored review ONLY after an attempt is submitted or timed_out."""
    attempt = get_owned_attempt(db, user_id, attempt_id)
    quiz = get_owned_quiz(db, user_id, attempt.quiz_id)

    _check_and_expire_attempt(db, attempt, quiz)
    if attempt.status == "in_progress":
        raise ConflictError("Submit the quiz attempt before viewing correct answers and explanations.")

    questions = _load_ordered_quiz_questions(db, user_id, quiz)
    answers = list(
        db.scalars(
            select(UserAnswer).where(
                UserAnswer.attempt_id == attempt.id,
                UserAnswer.user_id == user_id,
            )
        )
    )
    ans_by_qid = {a.question_id: a for a in answers}

    review_items: list[QuizQuestionReviewItem] = []
    incorrect_items: list[QuizQuestionReviewItem] = []
    topic_stats: dict[str, dict[str, int]] = {}
    objective_count = 0
    objective_correct = 0
    subjective_count = 0

    for q in questions:
        ans = ans_by_qid.get(q.id)
        is_obj = q.question_type in ObjectiveQuestionTypes
        is_correct = ans.is_correct if ans else (False if is_obj else None)
        scoring_mode = ans.scoring_mode if ans else ("rule_based" if is_obj else "self_assessed")
        marks_awarded = ans.marks_awarded if ans else 0.0
        selected_answer = ans.selected_answer if ans else None

        if is_obj:
            objective_count += 1
            if is_correct:
                objective_correct += 1
        else:
            subjective_count += 1

        bucket = topic_stats.setdefault(q.topic, {"total": 0, "objective_total": 0, "correct": 0})
        bucket["total"] += 1
        if is_obj:
            bucket["objective_total"] += 1
            if is_correct:
                bucket["correct"] += 1

        item = QuizQuestionReviewItem(
            question_id=q.id,
            question_type=q.question_type,
            difficulty=q.difficulty,
            marks=q.marks,
            topic=q.topic,
            question_text=q.question_text,
            options=q.options,
            selected_answer=selected_answer,
            correct_answer=q.correct_answer,
            explanation=q.explanation,
            is_correct=is_correct,
            scoring_mode=scoring_mode,  # type: ignore[arg-type]
            marks_awarded=marks_awarded,
        )
        review_items.append(item)
        if is_obj and not is_correct:
            incorrect_items.append(item)

    topic_breakdown = [
        TopicBreakdownItem(
            topic=topic,
            total=vals["total"],
            objective_total=vals["objective_total"],
            correct=vals["correct"],
            accuracy=round((vals["correct"] / vals["objective_total"]) * 100.0, 2)
            if vals["objective_total"] > 0
            else 0.0,
        )
        for topic, vals in topic_stats.items()
    ]

    return QuizAttemptResultResponse(
        attempt_id=attempt.id,
        quiz_id=quiz.id,
        quiz_title=quiz.title,
        status=attempt.status,  # type: ignore[arg-type]
        started_at=_as_utc(attempt.started_at),
        submitted_at=_as_utc(attempt.submitted_at or attempt.started_at),
        score=attempt.score,
        max_score=attempt.max_score,
        percentage=attempt.percentage,
        objective_count=objective_count,
        objective_correct=objective_correct,
        subjective_count=subjective_count,
        items=review_items,
        incorrect_items=incorrect_items,
        topic_breakdown=topic_breakdown,
    )


def list_attempt_history(
    db: Session,
    user_id: uuid.UUID,
    *,
    subject_id: uuid.UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedAttemptHistoryResponse:
    filters = [QuizAttempt.user_id == user_id, Quiz.user_id == user_id]
    if subject_id is not None:
        get_owned_subject(db, user_id, subject_id)
        filters.append(Quiz.subject_id == subject_id)

    total = (
        db.scalar(
            select(func.count(QuizAttempt.id))
            .join(Quiz, QuizAttempt.quiz_id == Quiz.id)
            .where(*filters)
        )
        or 0
    )

    rows = db.execute(
        select(QuizAttempt, Quiz.title, Quiz.subject_id)
        .join(Quiz, QuizAttempt.quiz_id == Quiz.id)
        .where(*filters)
        .order_by(QuizAttempt.started_at.desc())
        .offset((page - 1) * page_size)
        .limit(page_size)
    ).all()

    items = [
        QuizAttemptSummaryItem(
            attempt_id=attempt.id,
            quiz_id=attempt.quiz_id,
            quiz_title=title,
            subject_id=subj_id,
            status=attempt.status,  # type: ignore[arg-type]
            started_at=_as_utc(attempt.started_at),
            submitted_at=_as_utc(attempt.submitted_at) if attempt.submitted_at else None,
            score=attempt.score,
            max_score=attempt.max_score,
            percentage=attempt.percentage,
        )
        for attempt, title, subj_id in rows
    ]

    return PaginatedAttemptHistoryResponse(
        items=items,
        total=int(total),
        page=page,
        page_size=page_size,
    )
