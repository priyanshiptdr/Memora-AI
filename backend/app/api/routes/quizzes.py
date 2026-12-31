"""Thin routes for quiz creation, timed attempts, answer saving, server scoring, and review."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.flashcard_quiz import (
    PaginatedAttemptHistoryResponse,
    PaginatedQuizzesResponse,
    QuizAttemptResultResponse,
    QuizAttemptStateResponse,
    QuizCreateRequest,
    QuizResponse,
    SaveAnswerRequest,
)
from app.services import quiz_service

router = APIRouter(prefix="/quizzes", tags=["Quizzes"])


@router.get("", response_model=PaginatedQuizzesResponse)
def list_quizzes(
    subject_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedQuizzesResponse:
    return quiz_service.list_quizzes(
        db,
        current_user.id,
        subject_id=subject_id,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=QuizResponse, status_code=status.HTTP_201_CREATED)
def create_quiz(
    payload: QuizCreateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> QuizResponse:
    return quiz_service.create_quiz(db, current_user.id, payload)


@router.get("/attempts/history", response_model=PaginatedAttemptHistoryResponse)
def list_attempt_history(
    subject_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedAttemptHistoryResponse:
    return quiz_service.list_attempt_history(
        db,
        current_user.id,
        subject_id=subject_id,
        page=page,
        page_size=page_size,
    )


@router.get("/attempts/{attempt_id}", response_model=QuizAttemptStateResponse)
def get_attempt_state(
    attempt_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> QuizAttemptStateResponse:
    return quiz_service.get_attempt_state(db, current_user.id, attempt_id)


@router.put("/attempts/{attempt_id}/answer", response_model=QuizAttemptStateResponse)
def save_attempt_answer(
    attempt_id: uuid.UUID,
    payload: SaveAnswerRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> QuizAttemptStateResponse:
    return quiz_service.save_attempt_answer(db, current_user.id, attempt_id, payload)


@router.post("/attempts/{attempt_id}/submit", response_model=QuizAttemptResultResponse)
def submit_attempt(
    attempt_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> QuizAttemptResultResponse:
    return quiz_service.submit_quiz_attempt(db, current_user.id, attempt_id)


@router.get("/attempts/{attempt_id}/result", response_model=QuizAttemptResultResponse)
def get_attempt_result(
    attempt_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> QuizAttemptResultResponse:
    return quiz_service.get_attempt_result(db, current_user.id, attempt_id)


@router.post("/{quiz_id}/start", response_model=QuizAttemptStateResponse)
def start_quiz(
    quiz_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> QuizAttemptStateResponse:
    return quiz_service.start_quiz_attempt(db, current_user.id, quiz_id)
