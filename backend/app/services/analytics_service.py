"""Rule-based analytics, topic performance tracking, repeated mistakes, and recommendations."""

import math
import re
import uuid
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import NotFoundError
from app.models.analytics import StudySession, TopicPerformance
from app.models.document import Document
from app.models.flashcard_quiz import Flashcard, Quiz, QuizAttempt, UserAnswer
from app.models.study_material import Question
from app.models.subject import Subject
from app.schemas.analytics import (
    AnalyticsOverviewResponse,
    DashboardTotals,
    PaginatedTopicPerformanceResponse,
    PracticeRecommendationResponse,
    ProgressPoint,
    RepeatedMistakeItem,
    SubjectPerformanceItem,
    TopicClassification,
    TopicPerformanceItem,
    TopicTrend,
    WeakTopicExplainResponse,
    WeeklyActivityPoint,
)
from app.schemas.study_material import QuestionGenerateRequest, QuestionResponse
from app.services import question_gen_service, rag_service
from app.services.subject_service import get_owned_subject

RULE_BASED_LABEL = (
    "Rule-based analytics (weak < 60% weighted accuracy with >= 3 attempts; strong >= 80%)"
)


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def normalize_topic_name(raw_topic: str | None) -> tuple[str, str]:
    """Return (normalized_topic_key, clean_display_topic) for consistent aggregation."""
    cleaned = re.sub(r"\s+", " ", (raw_topic or "General").strip(" \t\r\n.,;:-"))
    if not cleaned:
        cleaned = "General"
    topic_key = cleaned.lower()[:150]
    display = cleaned.title() if cleaned.islower() or cleaned.isupper() else cleaned
    return topic_key, display[:150]


def classify_topic_performance(
    *,
    attempts: int,
    weighted_score: float,
) -> TopicClassification:
    """Rule-based classification using configured thresholds."""
    settings = get_settings()
    if attempts < settings.WEAK_TOPIC_MIN_ATTEMPTS:
        return "insufficient_data"
    if weighted_score < settings.WEAK_TOPIC_ACCURACY_THRESHOLD:
        return "weak"
    if weighted_score >= settings.STRONG_TOPIC_ACCURACY_THRESHOLD:
        return "strong"
    return "moderate"


def compute_updated_topic_metrics(
    *,
    prev_attempts: int,
    prev_correct: int,
    prev_accuracy: float,
    prev_weighted_score: float,
    prev_initial_accuracy: float | None,
    last_attempted: datetime | None,
    attempts_delta: int,
    correct_delta: int,
    occurred_at: datetime,
) -> dict[str, object]:
    """Pure rule-based update for topic accuracy, recency-weighted score, trend, and class."""
    settings = get_settings()
    new_attempts = prev_attempts + attempts_delta
    new_correct = prev_correct + correct_delta
    new_accuracy = round((new_correct / new_attempts) * 100.0, 2) if new_attempts > 0 else 0.0
    batch_rate = (correct_delta / attempts_delta) * 100.0 if attempts_delta > 0 else 0.0

    if prev_attempts == 0 or last_attempted is None:
        new_weighted = round(batch_rate, 2)
        initial_acc = new_accuracy
        previous_acc = None
        trend: TopicTrend = "stable"
    else:
        days_since = max(0.0, (_as_utc(occurred_at) - _as_utc(last_attempted)).total_seconds() / 86400.0)
        decay = math.exp(-days_since / settings.TOPIC_RECENCY_DECAY_DAYS)
        prior_weight = 0.65 * decay
        new_weighted = round(prior_weight * prev_weighted_score + (1.0 - prior_weight) * batch_rate, 2)
        initial_acc = prev_initial_accuracy if prev_initial_accuracy is not None else prev_accuracy
        previous_acc = prev_accuracy
        if new_accuracy > prev_accuracy + 2.0:
            trend = "improving"
        elif new_accuracy < prev_accuracy - 2.0:
            trend = "declining"
        else:
            trend = "stable"

    classification = classify_topic_performance(
        attempts=new_attempts,
        weighted_score=new_weighted,
    )

    return {
        "attempts": new_attempts,
        "correct": new_correct,
        "accuracy": new_accuracy,
        "weighted_score": new_weighted,
        "initial_accuracy": initial_acc,
        "previous_accuracy": previous_acc,
        "trend": trend,
        "classification": classification,
    }


def record_topic_event(
    db: Session,
    *,
    user_id: uuid.UUID,
    subject_id: uuid.UUID,
    topic: str,
    attempts_delta: int,
    correct_delta: int,
    occurred_at: datetime | None = None,
) -> TopicPerformance:
    """Upsert TopicPerformance for (user_id, subject_id, topic_key)."""
    now = _as_utc(occurred_at or datetime.now(timezone.utc))
    topic_key, display_topic = normalize_topic_name(topic)

    row = db.scalar(
        select(TopicPerformance).where(
            TopicPerformance.user_id == user_id,
            TopicPerformance.subject_id == subject_id,
            TopicPerformance.topic_key == topic_key,
        )
    )

    if row is None:
        metrics = compute_updated_topic_metrics(
            prev_attempts=0,
            prev_correct=0,
            prev_accuracy=0.0,
            prev_weighted_score=0.0,
            prev_initial_accuracy=None,
            last_attempted=None,
            attempts_delta=attempts_delta,
            correct_delta=correct_delta,
            occurred_at=now,
        )
        row = TopicPerformance(
            user_id=user_id,
            subject_id=subject_id,
            topic_key=topic_key,
            topic=display_topic,
            attempts=int(metrics["attempts"]),  # type: ignore[arg-type]
            correct=int(metrics["correct"]),  # type: ignore[arg-type]
            accuracy=float(metrics["accuracy"]),  # type: ignore[arg-type]
            weighted_score=float(metrics["weighted_score"]),  # type: ignore[arg-type]
            initial_accuracy=metrics["initial_accuracy"],  # type: ignore[arg-type]
            previous_accuracy=metrics["previous_accuracy"],  # type: ignore[arg-type]
            trend=str(metrics["trend"]),
            classification=str(metrics["classification"]),
            last_attempted=now,
        )
        db.add(row)
    else:
        metrics = compute_updated_topic_metrics(
            prev_attempts=row.attempts,
            prev_correct=row.correct,
            prev_accuracy=row.accuracy,
            prev_weighted_score=row.weighted_score,
            prev_initial_accuracy=row.initial_accuracy,
            last_attempted=row.last_attempted,
            attempts_delta=attempts_delta,
            correct_delta=correct_delta,
            occurred_at=now,
        )
        row.attempts = int(metrics["attempts"])  # type: ignore[arg-type]
        row.correct = int(metrics["correct"])  # type: ignore[arg-type]
        row.accuracy = float(metrics["accuracy"])  # type: ignore[arg-type]
        row.weighted_score = float(metrics["weighted_score"])  # type: ignore[arg-type]
        row.initial_accuracy = metrics["initial_accuracy"]  # type: ignore[arg-type]
        row.previous_accuracy = metrics["previous_accuracy"]  # type: ignore[arg-type]
        row.trend = str(metrics["trend"])
        row.classification = str(metrics["classification"])
        row.last_attempted = now

    return row


def log_study_session(
    db: Session,
    *,
    user_id: uuid.UUID,
    subject_id: uuid.UUID | None,
    activity_type: str,
    topic: str | None = None,
    attempts_delta: int = 1,
    correct_delta: int = 0,
    duration_seconds: int = 0,
    metadata_json: dict | None = None,
    occurred_at: datetime | None = None,
) -> StudySession:
    """Record a StudySession activity entry for weekly activity charts."""
    topic_key = normalize_topic_name(topic)[0] if topic else None
    session = StudySession(
        user_id=user_id,
        subject_id=subject_id,
        activity_type=activity_type,
        topic_key=topic_key,
        attempts_delta=attempts_delta,
        correct_delta=correct_delta,
        duration_seconds=max(0, duration_seconds),
        metadata_json=metadata_json or {},
        occurred_at=_as_utc(occurred_at or datetime.now(timezone.utc)),
    )
    db.add(session)
    return session


def _to_topic_item(row: TopicPerformance, subject_name: str) -> TopicPerformanceItem:
    init_acc = row.initial_accuracy if row.initial_accuracy is not None else row.accuracy
    return TopicPerformanceItem(
        id=row.id,
        subject_id=row.subject_id,
        subject_name=subject_name,
        topic_key=row.topic_key,
        topic=row.topic,
        attempts=row.attempts,
        correct=row.correct,
        accuracy=row.accuracy,
        weighted_score=row.weighted_score,
        initial_accuracy=row.initial_accuracy,
        previous_accuracy=row.previous_accuracy,
        improvement_delta=round(row.accuracy - init_acc, 2),
        trend=row.trend,  # type: ignore[arg-type]
        classification=row.classification,  # type: ignore[arg-type]
        last_attempted=row.last_attempted,
    )


def get_repeated_mistakes(
    db: Session,
    user_id: uuid.UUID,
    *,
    subject_id: uuid.UUID | None = None,
    limit: int = 15,
) -> list[RepeatedMistakeItem]:
    """Return questions answered incorrectly >= 2 times by user_id."""
    filters = [
        UserAnswer.user_id == user_id,
        UserAnswer.is_correct.is_(False),
        Question.user_id == user_id,
    ]
    if subject_id is not None:
        filters.append(Question.subject_id == subject_id)

    rows = db.execute(
        select(
            Question.id,
            Question.subject_id,
            Subject.name,
            Question.topic,
            Question.question_text,
            Question.question_type,
            func.count(UserAnswer.id).label("miss_count"),
            func.max(UserAnswer.updated_at).label("last_missed_at"),
        )
        .join(Question, UserAnswer.question_id == Question.id)
        .join(Subject, Question.subject_id == Subject.id)
        .where(*filters)
        .group_by(
            Question.id,
            Question.subject_id,
            Subject.name,
            Question.topic,
            Question.question_text,
            Question.question_type,
        )
        .having(func.count(UserAnswer.id) >= 2)
        .order_by(func.count(UserAnswer.id).desc(), func.max(UserAnswer.updated_at).desc())
        .limit(limit)
    ).all()

    return [
        RepeatedMistakeItem(
            question_id=r.id,
            subject_id=r.subject_id,
            subject_name=r.name,
            topic=r.topic,
            question_text=r.question_text,
            question_type=r.question_type,
            miss_count=int(r.miss_count),
            last_missed_at=_as_utc(r.last_missed_at),
        )
        for r in rows
    ]


def get_analytics_overview(
    db: Session,
    user_id: uuid.UUID,
    *,
    subject_id: uuid.UUID | None = None,
) -> AnalyticsOverviewResponse:
    """Compute real, user-scoped dashboard totals, charts, weak/strong topics, and mistakes."""
    settings = get_settings()
    now = datetime.now(timezone.utc)

    if subject_id is not None:
        get_owned_subject(db, user_id, subject_id)

    subjects = list(db.scalars(select(Subject).where(Subject.user_id == user_id)))
    subject_map = {s.id: s for s in subjects}

    doc_filters = [Document.user_id == user_id]
    fc_filters = [Flashcard.user_id == user_id]
    att_filters = [
        QuizAttempt.user_id == user_id,
        Quiz.user_id == user_id,
        QuizAttempt.status.in_(["submitted", "timed_out"]),
    ]
    topic_filters = [TopicPerformance.user_id == user_id]
    session_filters = [StudySession.user_id == user_id]

    if subject_id is not None:
        doc_filters.append(Document.subject_id == subject_id)
        fc_filters.append(Flashcard.subject_id == subject_id)
        att_filters.append(Quiz.subject_id == subject_id)
        topic_filters.append(TopicPerformance.subject_id == subject_id)
        session_filters.append(StudySession.subject_id == subject_id)

    docs_total = int(db.scalar(select(func.count(Document.id)).where(*doc_filters)) or 0)
    docs_processed = int(
        db.scalar(
            select(func.count(Document.id)).where(*doc_filters, Document.status == "Processed")
        )
        or 0
    )

    fc_total = int(db.scalar(select(func.count(Flashcard.id)).where(*fc_filters)) or 0)
    fc_mastered = int(
        db.scalar(
            select(func.count(Flashcard.id)).where(*fc_filters, Flashcard.status == "mastered")
        )
        or 0
    )
    fc_due = int(
        db.scalar(
            select(func.count(Flashcard.id)).where(*fc_filters, Flashcard.due_date <= now)
        )
        or 0
    )

    attempt_rows = db.execute(
        select(QuizAttempt, Quiz.title, Quiz.subject_id)
        .join(Quiz, QuizAttempt.quiz_id == Quiz.id)
        .where(*att_filters)
        .order_by(QuizAttempt.submitted_at.asc(), QuizAttempt.started_at.asc())
    ).all()

    quizzes_taken = len(attempt_rows)
    avg_score = (
        round(sum(att.percentage for att, _, _ in attempt_rows) / quizzes_taken, 2)
        if quizzes_taken > 0
        else 0.0
    )

    progress_over_time = [
        ProgressPoint(
            date=_as_utc(att.submitted_at or att.started_at).strftime("%Y-%m-%d"),
            quiz_title=title,
            percentage=att.percentage,
        )
        for att, title, _ in attempt_rows[-15:]
    ]

    # Weekly activity over last 7 days
    start_day = (now - timedelta(days=6)).date()
    day_buckets: dict[str, dict[str, int | str]] = {}
    for offset in range(7):
        d = start_day + timedelta(days=offset)
        iso = d.isoformat()
        day_buckets[iso] = {
            "date": iso,
            "label": d.strftime("%a"),
            "sessions": 0,
            "attempts": 0,
            "correct": 0,
        }

    recent_sessions = list(
        db.scalars(
            select(StudySession).where(
                *session_filters,
                StudySession.occurred_at >= datetime.combine(start_day, datetime.min.time(), tzinfo=timezone.utc),
            )
        )
    )
    for sess in recent_sessions:
        iso = _as_utc(sess.occurred_at).date().isoformat()
        if iso in day_buckets:
            day_buckets[iso]["sessions"] = int(day_buckets[iso]["sessions"]) + 1
            day_buckets[iso]["attempts"] = int(day_buckets[iso]["attempts"]) + sess.attempts_delta
            day_buckets[iso]["correct"] = int(day_buckets[iso]["correct"]) + sess.correct_delta

    weekly_activity = [
        WeeklyActivityPoint(
            date=str(b["date"]),
            label=str(b["label"]),
            sessions=int(b["sessions"]),
            attempts=int(b["attempts"]),
            correct=int(b["correct"]),
        )
        for b in day_buckets.values()
    ]

    # Topic performance
    topic_rows = list(
        db.scalars(
            select(TopicPerformance)
            .where(*topic_filters)
            .order_by(TopicPerformance.weighted_score.asc(), TopicPerformance.attempts.desc())
        )
    )
    all_topics = [
        _to_topic_item(r, subject_map[r.subject_id].name if r.subject_id in subject_map else "Subject")
        for r in topic_rows
    ]
    weak_topics = [t for t in all_topics if t.classification == "weak"]
    strong_topics = sorted(
        [t for t in all_topics if t.classification == "strong"],
        key=lambda t: t.weighted_score,
        reverse=True,
    )

    # Subject-wise performance
    scoped_subjects = [subject_map[subject_id]] if subject_id and subject_id in subject_map else subjects
    subject_perf: list[SubjectPerformanceItem] = []
    for subj in scoped_subjects:
        subj_topics = [r for r in topic_rows if r.subject_id == subj.id]
        s_attempts = sum(r.attempts for r in subj_topics)
        s_correct = sum(r.correct for r in subj_topics)
        s_acc = round((s_correct / s_attempts) * 100.0, 2) if s_attempts > 0 else 0.0
        s_mastered = int(
            db.scalar(
                select(func.count(Flashcard.id)).where(
                    Flashcard.user_id == user_id,
                    Flashcard.subject_id == subj.id,
                    Flashcard.status == "mastered",
                )
            )
            or 0
        )
        subject_perf.append(
            SubjectPerformanceItem(
                subject_id=subj.id,
                subject_name=subj.name,
                color=subj.color,
                attempts=s_attempts,
                correct=s_correct,
                accuracy=s_acc,
                flashcards_mastered=s_mastered,
            )
        )

    repeated = get_repeated_mistakes(db, user_id, subject_id=subject_id)

    return AnalyticsOverviewResponse(
        methodology_label=RULE_BASED_LABEL,
        weak_threshold=settings.WEAK_TOPIC_ACCURACY_THRESHOLD,
        strong_threshold=settings.STRONG_TOPIC_ACCURACY_THRESHOLD,
        min_attempts_required=settings.WEAK_TOPIC_MIN_ATTEMPTS,
        totals=DashboardTotals(
            subjects_count=1 if subject_id else len(subjects),
            documents_count=docs_total,
            processed_documents_count=docs_processed,
            flashcards_total=fc_total,
            flashcards_mastered=fc_mastered,
            flashcards_due=fc_due,
            quizzes_taken=quizzes_taken,
            average_quiz_score=avg_score,
        ),
        weekly_activity=weekly_activity,
        progress_over_time=progress_over_time,
        subject_performance=subject_perf,
        weak_topics=weak_topics,
        strong_topics=strong_topics,
        all_topics=all_topics,
        repeated_mistakes=repeated,
    )


def list_topic_performance(
    db: Session,
    user_id: uuid.UUID,
    *,
    subject_id: uuid.UUID | None = None,
    classification: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedTopicPerformanceResponse:
    filters = [TopicPerformance.user_id == user_id]
    if subject_id is not None:
        get_owned_subject(db, user_id, subject_id)
        filters.append(TopicPerformance.subject_id == subject_id)
    if classification and classification.strip():
        filters.append(TopicPerformance.classification == classification.strip())
    if search and search.strip():
        filters.append(TopicPerformance.topic.ilike(f"%{search.strip()}%"))

    total = db.scalar(select(func.count(TopicPerformance.id)).where(*filters)) or 0
    rows = list(
        db.scalars(
            select(TopicPerformance)
            .where(*filters)
            .order_by(TopicPerformance.weighted_score.asc(), TopicPerformance.attempts.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    subjects = {s.id: s.name for s in db.scalars(select(Subject).where(Subject.user_id == user_id))}
    return PaginatedTopicPerformanceResponse(
        items=[_to_topic_item(r, subjects.get(r.subject_id, "Subject")) for r in rows],
        total=int(total),
        page=page,
        page_size=page_size,
    )


def recommend_practice_for_weak_topic(
    db: Session,
    user_id: uuid.UUID,
    topic_perf_id: uuid.UUID,
    *,
    count: int = 3,
    generate_if_needed: bool = True,
) -> PracticeRecommendationResponse:
    """Pick existing questions for a weak topic, or generate fresh ones if unavailable."""
    tp = db.scalar(
        select(TopicPerformance).where(
            TopicPerformance.id == topic_perf_id,
            TopicPerformance.user_id == user_id,
        )
    )
    if tp is None:
        raise NotFoundError("Topic performance record not found.")

    existing = list(
        db.scalars(
            select(Question)
            .where(
                Question.user_id == user_id,
                Question.subject_id == tp.subject_id,
                func.lower(Question.topic).contains(tp.topic_key),
            )
            .order_by(Question.created_at.desc())
            .limit(count)
        )
    )
    if existing or not generate_if_needed:
        return PracticeRecommendationResponse(
            topic=tp.topic,
            source="question_bank",
            questions=[QuestionResponse.model_validate(q) for q in existing],
        )

    generated = question_gen_service.generate_questions(
        db,
        user_id,
        QuestionGenerateRequest(
            subject_id=tp.subject_id,
            question_type="mcq",
            difficulty="Medium",
            count=count,
            focus_topic=tp.topic,
        ),
    )
    return PracticeRecommendationResponse(
        topic=tp.topic,
        source="generated",
        questions=generated.items,
    )


def explain_weak_topic_via_rag(
    db: Session,
    user_id: uuid.UUID,
    topic_perf_id: uuid.UUID,
) -> WeakTopicExplainResponse:
    """Generate a grounded RAG explanation for a weak topic from the user's subject materials."""
    tp = db.scalar(
        select(TopicPerformance).where(
            TopicPerformance.id == topic_perf_id,
            TopicPerformance.user_id == user_id,
        )
    )
    if tp is None:
        raise NotFoundError("Topic performance record not found.")

    turn = rag_service.chat_with_materials(
        db,
        user_id=user_id,
        subject_id=tp.subject_id,
        message=f"Explain '{tp.topic}' clearly with key concepts and common mistakes to avoid.",
        answer_mode="simple_english",
    )
    return WeakTopicExplainResponse(
        topic=tp.topic,
        subject_id=tp.subject_id,
        explanation=turn.assistant_message.content,
        insufficient_info=turn.assistant_message.insufficient_info,
        sources=turn.assistant_message.sources,
    )
