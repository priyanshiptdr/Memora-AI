"""Rule-based revision scheduler, exam manager, and automatic missed-session rescheduler."""

import uuid
from dataclasses import dataclass
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import delete, func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models.analytics import TopicPerformance
from app.models.flashcard_quiz import Flashcard
from app.models.planner import Exam, RevisionSchedule, StudyPreference
from app.models.subject import Subject
from app.models.unit import Unit
from app.schemas.planner import (
    ExamCreate,
    ExamResponse,
    PaginatedExamsResponse,
    PlannerScheduleResponse,
    RevisionSessionResponse,
    StudyPreferenceResponse,
)
from app.services import ml_service
from app.services.analytics_service import normalize_topic_name
from app.services.subject_service import get_owned_subject

PLANNER_METHODOLOGY_LABEL = (
    "Rule-based scheduler (prioritizes weak topics, SM-2 due flashcards, exam countdowns, and pending units within daily budget)"
)


@dataclass(frozen=True)
class CandidateRevisionTask:
    subject_id: uuid.UUID
    unit_id: uuid.UUID | None
    exam_id: uuid.UUID | None
    topic: str
    duration_minutes: int
    session_type: str
    priority_score: float
    reason: str
    max_date: date | None = None


@dataclass(frozen=True)
class PlannedSlot:
    subject_id: uuid.UUID
    unit_id: uuid.UUID | None
    exam_id: uuid.UUID | None
    topic: str
    scheduled_date: date
    duration_minutes: int
    session_type: str
    priority_score: float
    reason: str


def build_revision_plan(
    *,
    candidates: list[CandidateRevisionTask],
    start_date: date,
    horizon_days: int,
    daily_available_minutes: int,
) -> list[PlannedSlot]:
    """Pure deterministic rule-based allocator fitting prioritized tasks into daily budgets."""
    ordered = sorted(candidates, key=lambda c: c.priority_score, reverse=True)
    day_list = [start_date + timedelta(days=i) for i in range(horizon_days)]
    used_minutes: dict[date, int] = {d: 0 for d in day_list}
    planned: list[PlannedSlot] = []

    for task in ordered:
        for d in day_list:
            if task.max_date is not None and d > task.max_date:
                continue
            remaining = daily_available_minutes - used_minutes[d]
            if remaining < 15:
                continue
            alloc = min(task.duration_minutes, remaining) if used_minutes[d] == 0 and daily_available_minutes < task.duration_minutes else task.duration_minutes
            if alloc <= remaining:
                used_minutes[d] += alloc
                planned.append(
                    PlannedSlot(
                        subject_id=task.subject_id,
                        unit_id=task.unit_id,
                        exam_id=task.exam_id,
                        topic=task.topic,
                        scheduled_date=d,
                        duration_minutes=alloc,
                        session_type=task.session_type,
                        priority_score=round(task.priority_score, 2),
                        reason=task.reason,
                    )
                )
                break

    return planned


def get_or_create_preferences(db: Session, user_id: uuid.UUID) -> StudyPreference:
    pref = db.scalar(select(StudyPreference).where(StudyPreference.user_id == user_id))
    if pref is None:
        pref = StudyPreference(user_id=user_id, daily_available_minutes=90)
        db.add(pref)
        db.commit()
        db.refresh(pref)
    return pref


def update_preferences(
    db: Session, user_id: uuid.UUID, daily_available_minutes: int
) -> StudyPreferenceResponse:
    pref = get_or_create_preferences(db, user_id)
    pref.daily_available_minutes = daily_available_minutes
    db.commit()
    db.refresh(pref)
    return StudyPreferenceResponse.model_validate(pref)


def create_exam(db: Session, user_id: uuid.UUID, payload: ExamCreate) -> ExamResponse:
    subject = get_owned_subject(db, user_id, payload.subject_id)
    exam = Exam(
        user_id=user_id,
        subject_id=payload.subject_id,
        name=payload.name,
        exam_date=payload.exam_date,
        notes=payload.notes.strip() if payload.notes else None,
    )
    db.add(exam)
    db.commit()
    db.refresh(exam)
    today = datetime.now(timezone.utc).date()
    return ExamResponse(
        id=exam.id,
        user_id=exam.user_id,
        subject_id=exam.subject_id,
        subject_name=subject.name,
        name=exam.name,
        exam_date=exam.exam_date,
        days_remaining=(exam.exam_date - today).days,
        notes=exam.notes,
        created_at=exam.created_at,
    )


def list_exams(
    db: Session,
    user_id: uuid.UUID,
    *,
    subject_id: uuid.UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedExamsResponse:
    filters = [Exam.user_id == user_id]
    if subject_id is not None:
        get_owned_subject(db, user_id, subject_id)
        filters.append(Exam.subject_id == subject_id)

    total = db.scalar(select(func.count(Exam.id)).where(*filters)) or 0
    rows = list(
        db.scalars(
            select(Exam)
            .where(*filters)
            .order_by(Exam.exam_date.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    subject_map = {
        s.id: s.name for s in db.scalars(select(Subject).where(Subject.user_id == user_id))
    }
    today = datetime.now(timezone.utc).date()

    return PaginatedExamsResponse(
        items=[
            ExamResponse(
                id=e.id,
                user_id=e.user_id,
                subject_id=e.subject_id,
                subject_name=subject_map.get(e.subject_id, "Subject"),
                name=e.name,
                exam_date=e.exam_date,
                days_remaining=(e.exam_date - today).days,
                notes=e.notes,
                created_at=e.created_at,
            )
            for e in rows
        ],
        total=int(total),
        page=page,
        page_size=page_size,
    )


def delete_exam(db: Session, user_id: uuid.UUID, exam_id: uuid.UUID) -> None:
    exam = db.scalar(select(Exam).where(Exam.id == exam_id, Exam.user_id == user_id))
    if exam is None:
        raise NotFoundError("Exam not found.")
    db.delete(exam)
    db.commit()


def _find_next_available_slot(
    db: Session,
    *,
    user_id: uuid.UUID,
    earliest_date: date,
    duration_minutes: int,
    daily_budget: int,
) -> date:
    """Find the earliest date >= earliest_date that has room under daily_budget."""
    rows = list(
        db.scalars(
            select(RevisionSchedule).where(
                RevisionSchedule.user_id == user_id,
                RevisionSchedule.status == "pending",
                RevisionSchedule.scheduled_date >= earliest_date,
            )
        )
    )
    used_by_day: dict[date, int] = {}
    for row in rows:
        used_by_day[row.scheduled_date] = used_by_day.get(row.scheduled_date, 0) + row.duration_minutes

    for offset in range(30):
        candidate = earliest_date + timedelta(days=offset)
        if used_by_day.get(candidate, 0) + duration_minutes <= daily_budget:
            return candidate
    return earliest_date + timedelta(days=30)


def reschedule_missed_sessions(
    db: Session,
    user_id: uuid.UUID,
    *,
    today: date | None = None,
) -> int:
    """Move any past-due pending sessions to the next available daily slot."""
    ref_today = today or datetime.now(timezone.utc).date()
    pref = get_or_create_preferences(db, user_id)

    past_pending = list(
        db.scalars(
            select(RevisionSchedule)
            .where(
                RevisionSchedule.user_id == user_id,
                RevisionSchedule.status == "pending",
                RevisionSchedule.scheduled_date < ref_today,
            )
            .order_by(RevisionSchedule.priority_score.desc(), RevisionSchedule.scheduled_date.asc())
        )
    )
    if not past_pending:
        return 0

    count = 0
    for old_sess in past_pending:
        old_date = old_sess.scheduled_date
        old_sess.status = "missed"
        next_date = _find_next_available_slot(
            db,
            user_id=user_id,
            earliest_date=ref_today,
            duration_minutes=old_sess.duration_minutes,
            daily_budget=pref.daily_available_minutes,
        )
        db.add(
            RevisionSchedule(
                user_id=user_id,
                subject_id=old_sess.subject_id,
                unit_id=old_sess.unit_id,
                exam_id=old_sess.exam_id,
                topic=old_sess.topic,
                scheduled_date=next_date,
                duration_minutes=old_sess.duration_minutes,
                session_type=old_sess.session_type,
                priority_score=old_sess.priority_score + 5.0,
                reason=f"Automatically rescheduled from missed {old_date.isoformat()} slot",
                status="pending",
            )
        )
        db.flush()
        count += 1

    db.commit()
    return count


def generate_revision_plan(
    db: Session,
    user_id: uuid.UUID,
    *,
    horizon_days: int = 7,
    daily_available_minutes: int | None = None,
    use_ml_priorities: bool = True,
    today: date | None = None,
) -> PlannerScheduleResponse:
    """Build and persist a rule-based daily/weekly revision plan, optionally enriched by Phase 9 ML signals."""
    ref_today = today or datetime.now(timezone.utc).date()
    pref = get_or_create_preferences(db, user_id)
    if daily_available_minutes is not None:
        pref.daily_available_minutes = daily_available_minutes
        db.commit()
    budget = pref.daily_available_minutes

    ml_active = False
    mastery_map: dict[tuple[uuid.UUID, str], float] = {}
    forget_map: dict[tuple[uuid.UUID, str], float] = {}
    if use_ml_priorities:
        ml_active, mastery_map, forget_map = ml_service.get_topic_signal_maps(db, user_id=user_id)

    subjects = {s.id: s for s in db.scalars(select(Subject).where(Subject.user_id == user_id))}
    exams = list(
        db.scalars(
            select(Exam)
            .where(Exam.user_id == user_id, Exam.exam_date >= ref_today)
            .order_by(Exam.exam_date.asc())
        )
    )
    nearest_exam_by_subject: dict[uuid.UUID, Exam] = {}
    for ex in exams:
        nearest_exam_by_subject.setdefault(ex.subject_id, ex)

    candidates: list[CandidateRevisionTask] = []

    # 1. Weak & Moderate topics from Phase 6 topic_performance
    topic_rows = list(
        db.scalars(
            select(TopicPerformance)
            .where(TopicPerformance.user_id == user_id)
            .order_by(TopicPerformance.weighted_score.asc())
        )
    )
    for tp in topic_rows:
        if tp.classification not in {"weak", "moderate"} and tp.accuracy >= 70.0:
            continue
        exam = nearest_exam_by_subject.get(tp.subject_id)
        exam_boost = 0.0
        if exam is not None:
            days_left = max(0, (exam.exam_date - ref_today).days)
            if days_left <= 3:
                exam_boost = 25.0
            elif days_left <= 14:
                exam_boost = 12.0
        priority = 90.0 + ((100.0 - tp.weighted_score) * 0.4) + exam_boost
        reason = f"Weak topic ({tp.weighted_score}% weighted accuracy across {tp.attempts} attempts)"
        sig_key = (tp.subject_id, tp.topic_key)
        if ml_active and (sig_key in forget_map or sig_key in mastery_map):
            f_risk = forget_map.get(sig_key, 0.5)
            m_prob = mastery_map.get(sig_key, 0.5)
            priority += f_risk * 18.0 + (1.0 - m_prob) * 12.0
            reason = (
                f"[ML prediction] Forgetting risk {f_risk * 100:.0f}% · Mastery prob {m_prob * 100:.0f}% · {reason}"
            )
        candidates.append(
            CandidateRevisionTask(
                subject_id=tp.subject_id,
                unit_id=None,
                exam_id=exam.id if exam else None,
                topic=tp.topic,
                duration_minutes=min(35, budget),
                session_type="weak_topic_review",
                priority_score=priority,
                reason=reason,
            )
        )

    # 2. Overdue / Due SM-2 flashcards from Phase 5 grouped by subject & topic
    now_dt = datetime.combine(ref_today + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
    due_cards = list(
        db.scalars(
            select(Flashcard).where(
                Flashcard.user_id == user_id,
                Flashcard.due_date <= now_dt,
            )
        )
    )
    due_groups: dict[tuple[uuid.UUID, str], int] = {}
    for card in due_cards:
        key = (card.subject_id, card.topic)
        due_groups[key] = due_groups.get(key, 0) + 1

    for (subj_id, topic_name), count in due_groups.items():
        t_key, _ = normalize_topic_name(topic_name)
        sig_key = (subj_id, t_key)
        fc_priority = 80.0 + min(15.0, float(count) * 2.0)
        fc_reason = f"SM-2 spaced repetition due ({count} flashcard{'s' if count > 1 else ''})"
        if ml_active and sig_key in forget_map:
            f_risk = forget_map[sig_key]
            fc_priority += f_risk * 15.0
            fc_reason = f"[ML prediction] Forgetting risk {f_risk * 100:.0f}% · {fc_reason}"
        candidates.append(
            CandidateRevisionTask(
                subject_id=subj_id,
                unit_id=None,
                exam_id=nearest_exam_by_subject[subj_id].id if subj_id in nearest_exam_by_subject else None,
                topic=f"{topic_name} ({count} due card{'s' if count > 1 else ''})",
                duration_minutes=min(25, budget),
                session_type="flashcard_due",
                priority_score=fc_priority,
                reason=fc_reason,
            )
        )

    # 3. Upcoming Exam prep density scaling (3-day exam -> dense blocks; 30-day exam -> light prep)
    for exam in exams:
        days_left = max(0, (exam.exam_date - ref_today).days)
        subj_name = subjects[exam.subject_id].name if exam.subject_id in subjects else "Subject"
        if days_left <= 3:
            blocks = max(1, min(horizon_days, days_left + 1))
            for idx in range(blocks):
                candidates.append(
                    CandidateRevisionTask(
                        subject_id=exam.subject_id,
                        unit_id=None,
                        exam_id=exam.id,
                        topic=f"{exam.name} ({subj_name} · Sprint {idx + 1})",
                        duration_minutes=min(40, budget),
                        session_type="exam_prep",
                        priority_score=95.0 - idx * 2.0,
                        reason=f"Urgent exam in {days_left} day(s)",
                        max_date=exam.exam_date,
                    )
                )
        elif days_left <= 14:
            for idx in range(2):
                candidates.append(
                    CandidateRevisionTask(
                        subject_id=exam.subject_id,
                        unit_id=None,
                        exam_id=exam.id,
                        topic=f"{exam.name} ({subj_name} · Prep {idx + 1})",
                        duration_minutes=min(30, budget),
                        session_type="exam_prep",
                        priority_score=65.0 - days_left,
                        reason=f"Upcoming exam in {days_left} days",
                        max_date=exam.exam_date,
                    )
                )
        else:
            candidates.append(
                CandidateRevisionTask(
                    subject_id=exam.subject_id,
                    unit_id=None,
                    exam_id=exam.id,
                    topic=f"{exam.name} ({subj_name} · Early Review)",
                    duration_minutes=min(20, budget),
                    session_type="exam_prep",
                    priority_score=30.0,
                    reason=f"Long-term exam prep ({days_left} days away)",
                )
            )

    # 4. Pending units / chapters not yet completed in revision_schedule
    completed_unit_ids = set(
        db.scalars(
            select(RevisionSchedule.unit_id).where(
                RevisionSchedule.user_id == user_id,
                RevisionSchedule.status == "completed",
                RevisionSchedule.unit_id.is_not(None),
            )
        )
    )
    units = list(
        db.scalars(
            select(Unit)
            .where(Unit.user_id == user_id)
            .order_by(Unit.order_index.asc(), Unit.created_at.asc())
        )
    )
    for unit in units:
        if unit.id in completed_unit_ids:
            continue
        candidates.append(
            CandidateRevisionTask(
                subject_id=unit.subject_id,
                unit_id=unit.id,
                exam_id=nearest_exam_by_subject[unit.subject_id].id
                if unit.subject_id in nearest_exam_by_subject
                else None,
                topic=unit.name,
                duration_minutes=min(30, budget),
                session_type="pending_chapter",
                priority_score=40.0,
                reason="Pending chapter/unit review",
            )
        )

    # Replace existing pending future slots cleanly while preserving completed/missed history
    db.execute(
        delete(RevisionSchedule).where(
            RevisionSchedule.user_id == user_id,
            RevisionSchedule.status == "pending",
            RevisionSchedule.scheduled_date >= ref_today,
        )
    )
    db.flush()

    slots = build_revision_plan(
        candidates=candidates,
        start_date=ref_today,
        horizon_days=horizon_days,
        daily_available_minutes=budget,
    )
    for slot in slots:
        db.add(
            RevisionSchedule(
                user_id=user_id,
                subject_id=slot.subject_id,
                unit_id=slot.unit_id,
                exam_id=slot.exam_id,
                topic=slot.topic,
                scheduled_date=slot.scheduled_date,
                duration_minutes=slot.duration_minutes,
                session_type=slot.session_type,
                priority_score=slot.priority_score,
                reason=slot.reason,
                status="pending",
            )
        )
    db.commit()
    return get_planner_schedule(db, user_id, today=ref_today)


def get_planner_schedule(
    db: Session,
    user_id: uuid.UUID,
    *,
    today: date | None = None,
) -> PlannerScheduleResponse:
    """Return today's, upcoming, completed, and missed revision sessions (auto-rescheduling missed)."""
    ref_today = today or datetime.now(timezone.utc).date()
    rescheduled = reschedule_missed_sessions(db, user_id, today=ref_today)
    pref = get_or_create_preferences(db, user_id)

    subjects = {
        s.id: s.name for s in db.scalars(select(Subject).where(Subject.user_id == user_id))
    }
    rows = list(
        db.scalars(
            select(RevisionSchedule)
            .where(RevisionSchedule.user_id == user_id)
            .order_by(RevisionSchedule.scheduled_date.asc(), RevisionSchedule.priority_score.desc())
        )
    )

    def _to_resp(r: RevisionSchedule) -> RevisionSessionResponse:
        is_ml = (r.reason or "").startswith("[ML prediction]")
        return RevisionSessionResponse(
            id=r.id,
            user_id=r.user_id,
            subject_id=r.subject_id,
            subject_name=subjects.get(r.subject_id, "Subject"),
            unit_id=r.unit_id,
            exam_id=r.exam_id,
            topic=r.topic,
            scheduled_date=r.scheduled_date,
            duration_minutes=r.duration_minutes,
            session_type=r.session_type,  # type: ignore[arg-type]
            priority_score=r.priority_score,
            reason=r.reason,
            status=r.status,  # type: ignore[arg-type]
            completed_at=r.completed_at,
            prediction_label="ML prediction" if is_ml else "Rule-based",
        )

    today_sessions = [
        _to_resp(r) for r in rows if r.status == "pending" and r.scheduled_date == ref_today
    ]
    upcoming_sessions = [
        _to_resp(r) for r in rows if r.status == "pending" and r.scheduled_date > ref_today
    ]
    completed_sessions = [_to_resp(r) for r in rows if r.status == "completed"]
    missed_sessions = [_to_resp(r) for r in rows if r.status == "missed"]
    ml_enhanced = any(
        s.prediction_label == "ML prediction"
        for s in [*today_sessions, *upcoming_sessions, *completed_sessions]
    )

    return PlannerScheduleResponse(
        methodology_label=(
            PLANNER_METHODOLOGY_LABEL + " + Phase 9 ML forgetting-risk signal"
            if ml_enhanced
            else PLANNER_METHODOLOGY_LABEL
        ),
        ml_enhanced=ml_enhanced,
        daily_available_minutes=pref.daily_available_minutes,
        today_date=ref_today,
        today_sessions=today_sessions,
        upcoming_sessions=upcoming_sessions,
        completed_sessions=completed_sessions,
        missed_sessions=missed_sessions,
        rescheduled_count=rescheduled,
    )


def mark_session_complete(
    db: Session, user_id: uuid.UUID, session_id: uuid.UUID
) -> RevisionSessionResponse:
    sess = db.scalar(
        select(RevisionSchedule).where(
            RevisionSchedule.id == session_id,
            RevisionSchedule.user_id == user_id,
        )
    )
    if sess is None:
        raise NotFoundError("Revision session not found.")
    sess.status = "completed"
    sess.completed_at = datetime.now(timezone.utc)
    db.commit()
    db.refresh(sess)
    subj = db.scalar(select(Subject).where(Subject.id == sess.subject_id, Subject.user_id == user_id))
    return RevisionSessionResponse(
        id=sess.id,
        user_id=sess.user_id,
        subject_id=sess.subject_id,
        subject_name=subj.name if subj else "Subject",
        unit_id=sess.unit_id,
        exam_id=sess.exam_id,
        topic=sess.topic,
        scheduled_date=sess.scheduled_date,
        duration_minutes=sess.duration_minutes,
        session_type=sess.session_type,  # type: ignore[arg-type]
        priority_score=sess.priority_score,
        reason=sess.reason,
        status=sess.status,  # type: ignore[arg-type]
        completed_at=sess.completed_at,
    )


def mark_session_missed_and_reschedule(
    db: Session, user_id: uuid.UUID, session_id: uuid.UUID
) -> RevisionSessionResponse:
    """Mark a pending session as missed and schedule its replacement on the next available slot."""
    sess = db.scalar(
        select(RevisionSchedule).where(
            RevisionSchedule.id == session_id,
            RevisionSchedule.user_id == user_id,
        )
    )
    if sess is None:
        raise NotFoundError("Revision session not found.")
    if sess.status != "pending":
        raise ConflictError("Only pending sessions can be marked as missed.")

    pref = get_or_create_preferences(db, user_id)
    old_date = sess.scheduled_date
    sess.status = "missed"

    earliest = max(datetime.now(timezone.utc).date(), old_date) + timedelta(days=1)
    next_date = _find_next_available_slot(
        db,
        user_id=user_id,
        earliest_date=earliest,
        duration_minutes=sess.duration_minutes,
        daily_budget=pref.daily_available_minutes,
    )
    rescheduled = RevisionSchedule(
        user_id=user_id,
        subject_id=sess.subject_id,
        unit_id=sess.unit_id,
        exam_id=sess.exam_id,
        topic=sess.topic,
        scheduled_date=next_date,
        duration_minutes=sess.duration_minutes,
        session_type=sess.session_type,
        priority_score=sess.priority_score + 5.0,
        reason=f"Rescheduled to next available slot after missing {old_date.isoformat()}",
        status="pending",
    )
    db.add(rescheduled)
    db.commit()
    db.refresh(rescheduled)
    subj = db.scalar(
        select(Subject).where(Subject.id == rescheduled.subject_id, Subject.user_id == user_id)
    )
    return RevisionSessionResponse(
        id=rescheduled.id,
        user_id=rescheduled.user_id,
        subject_id=rescheduled.subject_id,
        subject_name=subj.name if subj else "Subject",
        unit_id=rescheduled.unit_id,
        exam_id=rescheduled.exam_id,
        topic=rescheduled.topic,
        scheduled_date=rescheduled.scheduled_date,
        duration_minutes=rescheduled.duration_minutes,
        session_type=rescheduled.session_type,  # type: ignore[arg-type]
        priority_score=rescheduled.priority_score,
        reason=rescheduled.reason,
        status=rescheduled.status,  # type: ignore[arg-type]
        completed_at=rescheduled.completed_at,
    )
