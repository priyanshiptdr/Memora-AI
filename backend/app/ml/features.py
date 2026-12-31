"""Feature extraction utilities strictly scoped by user_id (with optional subject_id filter)."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

import numpy as np
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.analytics import StudySession, TopicPerformance
from app.models.flashcard_quiz import Flashcard, Quiz, QuizAttempt
from app.models.knowledge_graph import KnowledgeNode, KnowledgeRelationship
from app.services.analytics_service import normalize_topic_name


def _as_utc(dt: datetime | None) -> datetime | None:
    if dt is None:
        return None
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


@dataclass(frozen=True)
class TopicFeatureRow:
    topic_key: str
    topic_name: str
    subject_id: uuid.UUID
    accuracy: float
    weighted_score: float
    attempts: int
    trend: str
    days_since_attempt: float
    prerequisite_mastered_ratio: float
    vector: list[float]


@dataclass(frozen=True)
class ForgettingFeatureRow:
    item_id: str  # flashcard_id or topic_key
    item_type: str  # "flashcard" | "topic"
    label: str
    subject_id: uuid.UUID
    days_since_review: float
    interval_days: float
    ease_factor: float
    repetitions: int
    topic_accuracy: float
    lapse_ratio: float
    vector: list[float]


@dataclass(frozen=True)
class UserFeatureBundle:
    is_cold_start_performance: bool
    is_cold_start_mastery: bool
    is_cold_start_forgetting: bool
    recent_avg_score: float
    quiz_attempt_count: int
    days_since_last_quiz: float
    study_minutes_7d: float
    flashcards_due_ratio: float
    performance_vector: list[float]
    topic_rows: list[TopicFeatureRow]
    forgetting_rows: list[ForgettingFeatureRow]


def extract_user_features(
    db: Session,
    *,
    user_id: uuid.UUID,
    subject_id: uuid.UUID | None = None,
    difficulty_code: float = 1.0,
) -> UserFeatureBundle:
    """Build current user feature vectors strictly from records owned by user_id."""
    now = datetime.now(timezone.utc)

    # 1) Quiz attempts for performance prediction
    attempt_stmt = select(QuizAttempt, Quiz.subject_id).join(Quiz, Quiz.id == QuizAttempt.quiz_id).where(
        QuizAttempt.user_id == user_id,
        Quiz.user_id == user_id,
        QuizAttempt.status.in_(["submitted", "timed_out"]),
    )
    if subject_id is not None:
        attempt_stmt = attempt_stmt.where(Quiz.subject_id == subject_id)
    attempt_rows = list(db.execute(attempt_stmt.order_by(QuizAttempt.submitted_at.desc())).all())

    scores = [float(a.percentage or 0.0) for a, _ in attempt_rows]
    quiz_count = len(scores)
    recent_avg = float(np.mean(scores[:5])) if scores else 65.0
    if attempt_rows:
        last_ts = _as_utc(attempt_rows[0][0].submitted_at or attempt_rows[0][0].started_at) or now
        days_since_quiz = max(0.0, (now - last_ts).total_seconds() / 86400.0)
    else:
        days_since_quiz = 0.0

    # 2) Study sessions (last 7 days)
    week_ago = now - timedelta(days=7)
    sess_stmt = select(StudySession).where(
        StudySession.user_id == user_id,
        StudySession.occurred_at >= week_ago,
    )
    if subject_id is not None:
        sess_stmt = sess_stmt.where(StudySession.subject_id == subject_id)
    sessions = list(db.scalars(sess_stmt))
    study_minutes_7d = sum(float(s.duration_seconds or 0.0) / 60.0 for s in sessions)

    # 3) Flashcards + due ratio
    fc_stmt = select(Flashcard).where(Flashcard.user_id == user_id)
    if subject_id is not None:
        fc_stmt = fc_stmt.where(Flashcard.subject_id == subject_id)
    flashcards = list(db.scalars(fc_stmt))
    due_count = sum(
        1
        for f in flashcards
        if (_as_utc(f.due_date) or now) <= now and f.status != "mastered"
    )
    due_ratio = (due_count / len(flashcards)) if flashcards else 0.0

    # 4) TopicPerformance + prerequisite mastery ratio from 8A Knowledge Graph
    tp_stmt = select(TopicPerformance).where(TopicPerformance.user_id == user_id)
    if subject_id is not None:
        tp_stmt = tp_stmt.where(TopicPerformance.subject_id == subject_id)
    tp_rows = list(db.scalars(tp_stmt.order_by(TopicPerformance.accuracy.asc())))

    perf_by_sub_key: dict[tuple[uuid.UUID, str], TopicPerformance] = {
        (tp.subject_id, tp.topic_key): tp for tp in tp_rows
    }

    # Build prerequisite map from KnowledgeNode/KnowledgeRelationship owned by user_id
    node_stmt = select(KnowledgeNode).where(KnowledgeNode.user_id == user_id)
    rel_stmt = select(KnowledgeRelationship).where(
        KnowledgeRelationship.user_id == user_id,
        KnowledgeRelationship.relation_type == "prerequisite_of",
    )
    if subject_id is not None:
        node_stmt = node_stmt.where(KnowledgeNode.subject_id == subject_id)
        rel_stmt = rel_stmt.where(KnowledgeRelationship.subject_id == subject_id)

    nodes = list(db.scalars(node_stmt))
    node_by_id = {n.id: n for n in nodes}
    prereqs_of_key: dict[tuple[uuid.UUID, str], list[str]] = {}
    for rel in db.scalars(rel_stmt):
        src = node_by_id.get(rel.source_node_id)
        tgt = node_by_id.get(rel.target_node_id)
        if src and tgt:
            tgt_key, _ = normalize_topic_name(tgt.name)
            src_key, _ = normalize_topic_name(src.name)
            prereqs_of_key.setdefault((tgt.subject_id, tgt_key), []).append(src_key)

    trend_map = {"declining": -1.0, "stable": 0.0, "improving": 1.0}
    topic_features: list[TopicFeatureRow] = []
    for tp in tp_rows:
        last_att = _as_utc(tp.last_attempted) or now
        days_since = max(0.0, (now - last_att).total_seconds() / 86400.0)
        p_keys = prereqs_of_key.get((tp.subject_id, tp.topic_key), [])
        if p_keys:
            mastered_p = sum(
                1
                for pk in p_keys
                if (tp.subject_id, pk) in perf_by_sub_key
                and perf_by_sub_key[(tp.subject_id, pk)].accuracy >= 70.0
            )
            prereq_ratio = mastered_p / len(p_keys)
        else:
            prereq_ratio = 1.0

        w_score = float(tp.weighted_score) if tp.weighted_score > 0 else float(tp.accuracy)
        t_code = trend_map.get(tp.trend, 0.0)
        topic_features.append(
            TopicFeatureRow(
                topic_key=tp.topic_key,
                topic_name=tp.topic,
                subject_id=tp.subject_id,
                accuracy=float(tp.accuracy),
                weighted_score=w_score,
                attempts=int(tp.attempts),
                trend=tp.trend,
                days_since_attempt=round(days_since, 2),
                prerequisite_mastered_ratio=round(prereq_ratio, 3),
                vector=[
                    float(tp.accuracy),
                    w_score,
                    float(tp.attempts),
                    t_code,
                    days_since,
                    prereq_ratio,
                ],
            )
        )

    # 5) Forgetting risk features (flashcards, or topic fallback if user has topics without flashcards)
    forgetting_features: list[ForgettingFeatureRow] = []
    for fc in flashcards[:60]:
        fc_key, _ = normalize_topic_name(fc.topic)
        tp = perf_by_sub_key.get((fc.subject_id, fc_key))
        t_acc = float(tp.accuracy) if tp else (80.0 if fc.repetitions >= 2 else 55.0)
        last_rev = _as_utc(fc.updated_at) or _as_utc(fc.created_at) or now
        days_since = max(0.0, (now - last_rev).total_seconds() / 86400.0)
        interval_d = float(max(1, fc.interval_days))
        overdue_r = round(days_since / interval_d, 3)
        lapse_ratio = 0.45 if (fc.repetitions == 0 and fc.updated_at != fc.created_at) else 0.1
        forgetting_features.append(
            ForgettingFeatureRow(
                item_id=str(fc.id),
                item_type="flashcard",
                label=f"{fc.topic}: {fc.front[:70]}",
                subject_id=fc.subject_id,
                days_since_review=round(days_since, 2),
                interval_days=interval_d,
                ease_factor=float(fc.ease_factor),
                repetitions=int(fc.repetitions),
                topic_accuracy=t_acc,
                lapse_ratio=lapse_ratio,
                vector=[
                    days_since,
                    interval_d,
                    overdue_r,
                    float(fc.ease_factor),
                    float(fc.repetitions),
                    t_acc,
                    lapse_ratio,
                ],
            )
        )

    # Also add per-topic forgetting risk rows for topic-level planner integration
    for tf in topic_features:
        lapse_ratio = round(max(0.0, min(1.0, (100.0 - tf.accuracy) / 100.0)), 3)
        interval_est = 6.0 if tf.accuracy >= 75.0 else (3.0 if tf.accuracy >= 55.0 else 1.0)
        overdue_est = round(tf.days_since_attempt / interval_est, 3)
        forgetting_features.append(
            ForgettingFeatureRow(
                item_id=tf.topic_key,
                item_type="topic",
                label=tf.topic_name,
                subject_id=tf.subject_id,
                days_since_review=tf.days_since_attempt,
                interval_days=interval_est,
                ease_factor=round(1.5 + (tf.accuracy / 100.0) * 1.2, 2),
                repetitions=tf.attempts,
                topic_accuracy=tf.accuracy,
                lapse_ratio=lapse_ratio,
                vector=[
                    tf.days_since_attempt,
                    interval_est,
                    overdue_est,
                    round(1.5 + (tf.accuracy / 100.0) * 1.2, 2),
                    float(tf.attempts),
                    tf.accuracy,
                    lapse_ratio,
                ],
            )
        )

    perf_vector = [
        recent_avg,
        float(quiz_count),
        days_since_quiz,
        study_minutes_7d,
        due_ratio,
        difficulty_code,
    ]

    return UserFeatureBundle(
        is_cold_start_performance=(quiz_count == 0 and len(topic_features) == 0),
        is_cold_start_mastery=(len(topic_features) == 0),
        is_cold_start_forgetting=(len(forgetting_features) == 0),
        recent_avg_score=round(recent_avg, 2),
        quiz_attempt_count=quiz_count,
        days_since_last_quiz=round(days_since_quiz, 2),
        study_minutes_7d=round(study_minutes_7d, 1),
        flashcards_due_ratio=round(due_ratio, 3),
        performance_vector=perf_vector,
        topic_rows=topic_features,
        forgetting_rows=forgetting_features,
    )
