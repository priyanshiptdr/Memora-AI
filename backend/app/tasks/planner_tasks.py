"""Celery Beat daily reminder task for Phase 7 revision planner and notifications."""

from sqlalchemy import select

from app.core.celery_app import celery_app
from app.core.database import SessionLocal
from app.core.logging import get_logger
from app.models.user import User
from app.services import notification_service, recommendation_service

logger = get_logger("planner_tasks")


@celery_app.task(name="memora.generate_daily_revision_reminders")
def generate_daily_revision_reminders_task() -> dict[str, int]:
    """Reschedule missed sessions and emit idempotent daily reminders for all users."""
    db = SessionLocal()
    users_processed = 0
    notifications_created = 0
    try:
        user_ids = list(db.scalars(select(User.id)))
        for uid in user_ids:
            recommendation_service.reschedule_missed_sessions(db, uid)
            notifications_created += notification_service.generate_daily_reminders_for_user(db, uid)
            users_processed += 1
        logger.info(
            "Daily reminder run complete users=%d created=%d",
            users_processed,
            notifications_created,
        )
        return {"users": users_processed, "notifications_created": notifications_created}
    finally:
        db.close()
