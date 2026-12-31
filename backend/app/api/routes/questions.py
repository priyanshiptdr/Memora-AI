"""Thin routes for generating, listing, regenerating, and deleting question bank items."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.study_material import (
    GeneratedQuestionBatchResponse,
    PaginatedQuestionsResponse,
    QuestionGenerateRequest,
    QuestionResponse,
)
from app.services import question_gen_service

router = APIRouter(prefix="/questions", tags=["Question Bank"])


@router.post(
    "/generate",
    response_model=GeneratedQuestionBatchResponse,
    status_code=status.HTTP_201_CREATED,
)
def generate_questions(
    payload: QuestionGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GeneratedQuestionBatchResponse:
    return question_gen_service.generate_questions(db, current_user.id, payload)


@router.get("", response_model=PaginatedQuestionsResponse)
def list_questions(
    subject_id: uuid.UUID | None = Query(default=None),
    unit_id: uuid.UUID | None = Query(default=None),
    document_id: uuid.UUID | None = Query(default=None),
    question_type: str | None = Query(default=None, max_length=30),
    difficulty: str | None = Query(default=None, max_length=20),
    search: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedQuestionsResponse:
    return question_gen_service.list_questions(
        db,
        current_user.id,
        subject_id=subject_id,
        unit_id=unit_id,
        document_id=document_id,
        question_type=question_type,
        difficulty=difficulty,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.post("/{question_id}/regenerate", response_model=QuestionResponse)
def regenerate_question(
    question_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> QuestionResponse:
    return question_gen_service.regenerate_question(db, current_user.id, question_id)


@router.delete("/{question_id}", response_model=MessageResponse)
def delete_question(
    question_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    question_gen_service.delete_question(db, current_user.id, question_id)
    return MessageResponse(message="Question deleted successfully.")
