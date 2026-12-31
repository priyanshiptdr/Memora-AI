"""Thin routes for Phase 9 ML status, reproducible training, and personalized inference."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.ml import MLInsightsResponse, MLStatusResponse
from app.services import ml_service

router = APIRouter(prefix="/ml", tags=["Phase 9 · Machine Learning"])


@router.get("/status", response_model=MLStatusResponse)
def get_ml_model_status(
    current_user: User = Depends(get_current_user),
) -> MLStatusResponse:
    return ml_service.get_ml_status()


@router.post("/train", response_model=MLStatusResponse)
def train_ml_models(
    seed: int = Query(default=42, ge=0, le=99999),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MLStatusResponse:
    return ml_service.trigger_training(db, seed=seed)


@router.get("/insights", response_model=MLInsightsResponse)
def get_ml_insights(
    subject_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MLInsightsResponse:
    return ml_service.get_user_ml_insights(db, user_id=current_user.id, subject_id=subject_id)
