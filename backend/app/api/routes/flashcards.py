"""Thin routes for flashcards CRUD, document auto-generation, and SM-2 spaced repetition."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.flashcard_quiz import (
    FlashcardCreate,
    FlashcardGenerateRequest,
    FlashcardResponse,
    FlashcardReviewRequest,
    FlashcardUpdate,
    PaginatedFlashcardsResponse,
)
from app.services import flashcard_service

router = APIRouter(prefix="/flashcards", tags=["Flashcards & SM-2"])


@router.get("", response_model=PaginatedFlashcardsResponse)
def list_flashcards(
    subject_id: uuid.UUID | None = Query(default=None),
    due_only: bool = Query(default=False),
    favorites_only: bool = Query(default=False),
    card_status: str | None = Query(default=None, alias="status", max_length=20),
    search: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedFlashcardsResponse:
    return flashcard_service.list_flashcards(
        db,
        current_user.id,
        subject_id=subject_id,
        due_only=due_only,
        favorites_only=favorites_only,
        status=card_status,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=FlashcardResponse, status_code=status.HTTP_201_CREATED)
def create_flashcard(
    payload: FlashcardCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FlashcardResponse:
    return flashcard_service.create_flashcard(db, current_user.id, payload)


@router.post("/generate", response_model=list[FlashcardResponse], status_code=status.HTTP_201_CREATED)
def generate_flashcards(
    payload: FlashcardGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> list[FlashcardResponse]:
    return flashcard_service.generate_flashcards(db, current_user.id, payload)


@router.patch("/{card_id}", response_model=FlashcardResponse)
def update_flashcard(
    card_id: uuid.UUID,
    payload: FlashcardUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FlashcardResponse:
    return flashcard_service.update_flashcard(db, current_user.id, card_id, payload)


@router.post("/{card_id}/review", response_model=FlashcardResponse)
def review_flashcard(
    card_id: uuid.UUID,
    payload: FlashcardReviewRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FlashcardResponse:
    return flashcard_service.review_flashcard(db, current_user.id, card_id, payload.rating)


@router.delete("/{card_id}", response_model=MessageResponse)
def delete_flashcard(
    card_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    flashcard_service.delete_flashcard(db, current_user.id, card_id)
    return MessageResponse(message="Flashcard deleted successfully.")
