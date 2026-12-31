"""Thin routes for revision planner preferences, exams, rule-based plan generation, and session updates."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.planner import (
    ExamCreate,
    ExamResponse,
    PaginatedExamsResponse,
    PlanGenerateRequest,
    PlannerScheduleResponse,
    RevisionSessionResponse,
    StudyPreferenceResponse,
    StudyPreferenceUpdate,
)
from app.services import recommendation_service

router = APIRouter(prefix="/planner", tags=["Revision Planner & Exams"])


@router.get("/preferences", response_model=StudyPreferenceResponse)
def get_preferences(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StudyPreferenceResponse:
    pref = recommendation_service.get_or_create_preferences(db, current_user.id)
    return StudyPreferenceResponse.model_validate(pref)


@router.put("/preferences", response_model=StudyPreferenceResponse)
def update_preferences(
    payload: StudyPreferenceUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StudyPreferenceResponse:
    return recommendation_service.update_preferences(
        db, current_user.id, payload.daily_available_minutes
    )


@router.get("/exams", response_model=PaginatedExamsResponse)
def list_exams(
    subject_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedExamsResponse:
    return recommendation_service.list_exams(
        db, current_user.id, subject_id=subject_id, page=page, page_size=page_size
    )


@router.post("/exams", response_model=ExamResponse, status_code=status.HTTP_201_CREATED)
def create_exam(
    payload: ExamCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ExamResponse:
    return recommendation_service.create_exam(db, current_user.id, payload)


@router.delete("/exams/{exam_id}", response_model=MessageResponse)
def delete_exam(
    exam_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    recommendation_service.delete_exam(db, current_user.id, exam_id)
    return MessageResponse(message="Exam deleted successfully.")


@router.post("/generate", response_model=PlannerScheduleResponse)
def generate_plan(
    payload: PlanGenerateRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PlannerScheduleResponse:
    req = payload or PlanGenerateRequest()
    return recommendation_service.generate_revision_plan(
        db,
        current_user.id,
        horizon_days=req.horizon_days,
        daily_available_minutes=req.daily_available_minutes,
        use_ml_priorities=req.use_ml_priorities,
    )


@router.get("/schedule", response_model=PlannerScheduleResponse)
def get_schedule(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PlannerScheduleResponse:
    return recommendation_service.get_planner_schedule(db, current_user.id)


@router.post("/sessions/{session_id}/complete", response_model=RevisionSessionResponse)
def complete_session(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RevisionSessionResponse:
    return recommendation_service.mark_session_complete(db, current_user.id, session_id)


@router.post("/sessions/{session_id}/miss", response_model=RevisionSessionResponse)
def miss_session(
    session_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> RevisionSessionResponse:
    return recommendation_service.mark_session_missed_and_reschedule(
        db, current_user.id, session_id
    )
