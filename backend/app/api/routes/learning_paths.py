"""Thin routes for Phase 8B Adaptive Learning Path."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.learning_path import LearningPathGenerateRequest, LearningPathResponse
from app.services import learning_path_service

router = APIRouter(prefix="/learning-path", tags=["8B · Adaptive Learning Path"])


@router.post("/generate", response_model=LearningPathResponse)
def generate_path(
    payload: LearningPathGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LearningPathResponse:
    return learning_path_service.generate_learning_path(
        db,
        current_user.id,
        subject_id=payload.subject_id,
        unit_id=payload.unit_id,
        mastery_threshold=payload.mastery_threshold,
        use_ml_signals=payload.use_ml_signals,
    )


@router.get("", response_model=LearningPathResponse)
def get_path(
    subject_id: uuid.UUID = Query(...),
    unit_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> LearningPathResponse:
    return learning_path_service.get_learning_path(
        db,
        current_user.id,
        subject_id=subject_id,
        unit_id=unit_id,
    )
