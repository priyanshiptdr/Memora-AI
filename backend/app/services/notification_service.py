"""Idempotent in-app notification service for daily revision reminders and exam alerts."""

import uuid
from datetime import date, datetime, timedelta, timezone

from sqlalchemy import func, select, update
from sqlalchemy.exc import IntegrityError
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.flashcard_quiz import Flashcard
from app.models.planner import Exam, Notification, RevisionSchedule
from app.schemas.planner import NotificationResponse, PaginatedNotificationsResponse


def _create_notification_once(
    db: Session,
    *,
    user_id: uuid.UUID,
    title: str,
    message: str,
    notification_type: str,
    dedupe_key: str,
    link_path: str | None = None,
) -> bool:
    existing = db.scalar(
        select(Notification.id).where(
            Notification.user_id == user_id,
            Notification.dedupe_key == dedupe_key,
        )
    )
    if existing is not None:
        return False

    notif = Notification(
        user_id=user_id,
        title=title,
        message=message,
        notification_type=notification_type,
        dedupe_key=dedupe_key,
        link_path=link_path,
    )
    db.add(notif)
    try:
        db.commit()
        return True
    except IntegrityError:
        db.rollback()
        return False


def generate_daily_reminders_for_user(
    db: Session,
    user_id: uuid.UUID,
    *,
    today: date | None = None,
) -> int:
    """Create daily reminders once per user per day (idempotent via dedupe_key)."""
    ref_today = today or datetime.now(timezone.utc).date()
    created = 0

    # 1. Today's pending revision sessions
    due_sessions = list(
        db.scalars(
            select(RevisionSchedule).where(
                RevisionSchedule.user_id == user_id,
                RevisionSchedule.status == "pending",
                RevisionSchedule.scheduled_date == ref_today,
            )
        )
    )
    if due_sessions:
        total_mins = sum(s.duration_minutes for s in due_sessions)
        if _create_notification_once(
            db,
            user_id=user_id,
            title=f"{len(due_sessions)} Revision Session(s) Scheduled Today",
            message=f"You have {len(due_sessions)} planned session(s) totaling {total_mins} minutes today.",
            notification_type="revision_reminder",
            dedupe_key=f"revision_daily:{ref_today.isoformat()}",
            link_path="/study-planner",
        ):
            created += 1

    # 2. Upcoming exams within 3 days
    upcoming_exams = list(
        db.scalars(
            select(Exam).where(
                Exam.user_id == user_id,
                Exam.exam_date >= ref_today,
                Exam.exam_date <= ref_today + timedelta(days=3),
            )
        )
    )
    for exam in upcoming_exams:
        days_left = (exam.exam_date - ref_today).days
        when_label = "today" if days_left == 0 else f"in {days_left} day(s)"
        if _create_notification_once(
            db,
            user_id=user_id,
            title=f"Upcoming Exam: {exam.name}",
            message=f"Your exam '{exam.name}' is {when_label} ({exam.exam_date.isoformat()}).",
            notification_type="exam_countdown",
            dedupe_key=f"exam_alert:{exam.id}:{ref_today.isoformat()}",
            link_path="/study-planner",
        ):
            created += 1

    # 3. Due SM-2 flashcards
    end_of_today = datetime.combine(ref_today + timedelta(days=1), datetime.min.time(), tzinfo=timezone.utc)
    due_cards = int(
        db.scalar(
            select(func.count(Flashcard.id)).where(
                Flashcard.user_id == user_id,
                Flashcard.due_date <= end_of_today,
            )
        )
        or 0
    )
    if due_cards > 0:
        if _create_notification_once(
            db,
            user_id=user_id,
            title=f"{due_cards} Flashcard(s) Due for SM-2 Review",
            message="Review your due flashcards today to keep intervals on track.",
            notification_type="flashcard_due",
            dedupe_key=f"flashcards_due:{ref_today.isoformat()}",
            link_path="/flashcards",
        ):
            created += 1

    return created


def list_notifications(
    db: Session,
    user_id: uuid.UUID,
    *,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedNotificationsResponse:
    total = int(
        db.scalar(select(func.count(Notification.id)).where(Notification.user_id == user_id)) or 0
    )
    unread_count = int(
        db.scalar(
            select(func.count(Notification.id)).where(
                Notification.user_id == user_id,
                Notification.is_read.is_(False),
            )
        )
        or 0
    )
    rows = list(
        db.scalars(
            select(Notification)
            .where(Notification.user_id == user_id)
            .order_by(Notification.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )
    return PaginatedNotificationsResponse(
        items=[NotificationResponse.model_validate(r) for r in rows],
        total=total,
        unread_count=unread_count,
        page=page,
        page_size=page_size,
    )


def mark_notification_read(
    db: Session, user_id: uuid.UUID, notification_id: uuid.UUID
) -> NotificationResponse:
    notif = db.scalar(
        select(Notification).where(
            Notification.id == notification_id,
            Notification.user_id == user_id,
        )
    )
    if notif is None:
        raise NotFoundError("Notification not found.")
    notif.is_read = True
    db.commit()
    db.refresh(notif)
    return NotificationResponse.model_validate(notif)


def mark_all_notifications_read(db: Session, user_id: uuid.UUID) -> None:
    db.execute(
        update(Notification)
        .where(Notification.user_id == user_id, Notification.is_read.is_(False))
        .values(is_read=True)
    )
    db.commit()
