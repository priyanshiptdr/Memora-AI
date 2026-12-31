"""Thin routes for in-app notifications and daily reminder generation."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.planner import NotificationResponse, PaginatedNotificationsResponse
from app.services import notification_service

router = APIRouter(prefix="/notifications", tags=["Notifications"])


@router.get("", response_model=PaginatedNotificationsResponse)
def list_notifications(
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedNotificationsResponse:
    return notification_service.list_notifications(
        db, current_user.id, page=page, page_size=page_size
    )


@router.patch("/{notification_id}/read", response_model=NotificationResponse)
def mark_read(
    notification_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> NotificationResponse:
    return notification_service.mark_notification_read(db, current_user.id, notification_id)


@router.post("/read-all", response_model=MessageResponse)
def mark_all_read(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    notification_service.mark_all_notifications_read(db, current_user.id)
    return MessageResponse(message="All notifications marked as read.")


@router.post("/generate-reminders", response_model=MessageResponse)
def trigger_reminders(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    created = notification_service.generate_daily_reminders_for_user(db, current_user.id)
    return MessageResponse(message=f"Generated {created} new reminder(s).")
