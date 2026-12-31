"""Thin routes for rule-based analytics, topic performance, repeated mistakes, and weak-topic actions."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.analytics import (
    AnalyticsOverviewResponse,
    PaginatedTopicPerformanceResponse,
    PracticeRecommendationRequest,
    PracticeRecommendationResponse,
    WeakTopicExplainResponse,
)
from app.services import analytics_service

router = APIRouter(prefix="/analytics", tags=["Analytics & Weak Topics"])


@router.get("/overview", response_model=AnalyticsOverviewResponse)
def get_overview(
    subject_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnalyticsOverviewResponse:
    return analytics_service.get_analytics_overview(
        db, current_user.id, subject_id=subject_id
    )


@router.get("/topics", response_model=PaginatedTopicPerformanceResponse)
def list_topics(
    subject_id: uuid.UUID | None = Query(default=None),
    classification: str | None = Query(default=None, max_length=24),
    search: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedTopicPerformanceResponse:
    return analytics_service.list_topic_performance(
        db,
        current_user.id,
        subject_id=subject_id,
        classification=classification,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.post(
    "/weak-topics/{topic_performance_id}/practice",
    response_model=PracticeRecommendationResponse,
)
def recommend_weak_topic_practice(
    topic_performance_id: uuid.UUID,
    payload: PracticeRecommendationRequest | None = None,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PracticeRecommendationResponse:
    req = payload or PracticeRecommendationRequest()
    return analytics_service.recommend_practice_for_weak_topic(
        db,
        current_user.id,
        topic_performance_id,
        count=req.count,
        generate_if_needed=req.generate_if_needed,
    )


@router.post(
    "/weak-topics/{topic_performance_id}/explain",
    response_model=WeakTopicExplainResponse,
)
def explain_weak_topic(
    topic_performance_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> WeakTopicExplainResponse:
    return analytics_service.explain_weak_topic_via_rag(
        db, current_user.id, topic_performance_id
    )
