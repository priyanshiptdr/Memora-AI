"""Pydantic v2 schemas for Phase 7 revision planner, exams, preferences, and notifications."""

import uuid
from datetime import date, datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

SessionType = Literal[
    "weak_topic_review",
    "flashcard_due",
    "exam_prep",
    "pending_chapter",
]
SessionStatus = Literal["pending", "completed", "missed", "rescheduled"]


class StudyPreferenceResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    daily_available_minutes: int
    updated_at: datetime


class StudyPreferenceUpdate(BaseModel):
    daily_available_minutes: int = Field(..., ge=15, le=720)


class ExamCreate(BaseModel):
    subject_id: uuid.UUID
    name: str = Field(..., min_length=1, max_length=160)
    exam_date: date
    notes: str | None = Field(default=None, max_length=1000)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Exam name is required.")
        return cleaned


class ExamResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    subject_id: uuid.UUID
    subject_name: str
    name: str
    exam_date: date
    days_remaining: int
    notes: str | None
    created_at: datetime


class PaginatedExamsResponse(BaseModel):
    items: list[ExamResponse]
    total: int
    page: int
    page_size: int


class PlanGenerateRequest(BaseModel):
    horizon_days: int = Field(default=7, ge=1, le=14)
    daily_available_minutes: int | None = Field(default=None, ge=15, le=720)
    use_ml_priorities: bool = True


class RevisionSessionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    subject_id: uuid.UUID
    subject_name: str
    unit_id: uuid.UUID | None
    exam_id: uuid.UUID | None
    topic: str
    scheduled_date: date
    duration_minutes: int
    session_type: SessionType
    priority_score: float
    reason: str
    status: SessionStatus
    completed_at: datetime | None
    prediction_label: Literal["ML prediction", "Rule-based"] = "Rule-based"


class PlannerScheduleResponse(BaseModel):
    methodology_label: str
    ml_enhanced: bool = False
    daily_available_minutes: int
    today_date: date
    today_sessions: list[RevisionSessionResponse]
    upcoming_sessions: list[RevisionSessionResponse]
    completed_sessions: list[RevisionSessionResponse]
    missed_sessions: list[RevisionSessionResponse]
    rescheduled_count: int = 0


class NotificationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    title: str
    message: str
    notification_type: str
    is_read: bool
    link_path: str | None
    created_at: datetime


class PaginatedNotificationsResponse(BaseModel):
    items: list[NotificationResponse]
    total: int
    unread_count: int
    page: int
    page_size: int
