"""Pydantic v2 schemas for Phase 5 flashcards (SM-2) and quiz engine."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

FlashcardRating = Literal["Hard", "Medium", "Easy"]
FlashcardStatus = Literal["learning", "mastered"]
QuizSourceMode = Literal["bank", "generate_fresh"]
ObjectiveQuestionTypes = {"mcq", "true_false", "fill_blank"}


class FlashcardCreate(BaseModel):
    subject_id: uuid.UUID
    unit_id: uuid.UUID | None = None
    document_id: uuid.UUID | None = None
    front: str = Field(..., min_length=1, max_length=2000)
    back: str = Field(..., min_length=1, max_length=4000)
    topic: str = Field(default="General", min_length=1, max_length=150)

    @field_validator("front", "back", "topic")
    @classmethod
    def clean_text(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Field cannot be empty.")
        return cleaned


class FlashcardUpdate(BaseModel):
    front: str | None = Field(default=None, min_length=1, max_length=2000)
    back: str | None = Field(default=None, min_length=1, max_length=4000)
    topic: str | None = Field(default=None, min_length=1, max_length=150)
    is_favorite: bool | None = None
    status: FlashcardStatus | None = None


class FlashcardReviewRequest(BaseModel):
    rating: FlashcardRating


class FlashcardGenerateRequest(BaseModel):
    subject_id: uuid.UUID
    unit_id: uuid.UUID | None = None
    document_id: uuid.UUID | None = None
    count: int = Field(default=8, ge=1, le=20)
    focus_topic: str | None = Field(default=None, max_length=150)


class FlashcardResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    subject_id: uuid.UUID
    unit_id: uuid.UUID | None
    document_id: uuid.UUID | None
    front: str
    back: str
    topic: str
    ease_factor: float
    interval_days: int
    repetitions: int
    due_date: datetime
    is_favorite: bool
    status: FlashcardStatus
    created_at: datetime
    updated_at: datetime


class PaginatedFlashcardsResponse(BaseModel):
    items: list[FlashcardResponse]
    total: int
    due_count: int
    page: int
    page_size: int


class GeneratedFlashcardItemLLM(BaseModel):
    front: str = Field(..., min_length=3, max_length=2000)
    back: str = Field(..., min_length=2, max_length=4000)
    topic: str = Field(..., min_length=2, max_length=150)


class GeneratedFlashcardsBatchLLM(BaseModel):
    flashcards: list[GeneratedFlashcardItemLLM] = Field(..., min_length=1)


# === Quiz Schemas ===

class QuizCreateRequest(BaseModel):
    subject_id: uuid.UUID
    unit_id: uuid.UUID | None = None
    title: str | None = Field(default=None, max_length=200)
    topic_filter: str | None = Field(default=None, max_length=150)
    difficulty: Literal["Easy", "Medium", "Hard"] | None = None
    question_type: str | None = Field(default=None, max_length=30)
    count: int = Field(default=5, ge=1, le=30)
    time_limit_minutes: int | None = Field(default=10, ge=1, le=180)
    source_mode: QuizSourceMode = "bank"


class QuizResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    subject_id: uuid.UUID
    unit_id: uuid.UUID | None
    title: str
    topic_filter: str | None
    difficulty: str | None
    question_type: str | None
    time_limit_seconds: int | None
    question_count: int
    total_marks: int
    created_at: datetime


class PaginatedQuizzesResponse(BaseModel):
    items: list[QuizResponse]
    total: int
    page: int
    page_size: int


class QuizQuestionPrompt(BaseModel):
    """Sanitized question sent to the client BEFORE submission (never exposes answer/explanation)."""

    id: uuid.UUID
    question_type: str
    difficulty: str
    marks: int
    topic: str
    question_text: str
    options: list[str] | None = None


class QuizAttemptStateResponse(BaseModel):
    attempt_id: uuid.UUID
    quiz_id: uuid.UUID
    quiz_title: str
    status: Literal["in_progress", "submitted", "timed_out"]
    started_at: datetime
    expires_at: datetime | None
    remaining_seconds: int | None
    current_question_index: int
    questions: list[QuizQuestionPrompt]
    saved_answers: dict[str, str]


class SaveAnswerRequest(BaseModel):
    question_id: uuid.UUID
    selected_answer: str | None = Field(default=None, max_length=8000)
    current_question_index: int | None = Field(default=None, ge=0)


class TopicBreakdownItem(BaseModel):
    topic: str
    total: int
    objective_total: int
    correct: int
    accuracy: float


class QuizQuestionReviewItem(BaseModel):
    question_id: uuid.UUID
    question_type: str
    difficulty: str
    marks: int
    topic: str
    question_text: str
    options: list[str] | None = None
    selected_answer: str | None
    correct_answer: str
    explanation: str
    is_correct: bool | None
    scoring_mode: Literal["rule_based", "self_assessed"]
    marks_awarded: float


class QuizAttemptResultResponse(BaseModel):
    attempt_id: uuid.UUID
    quiz_id: uuid.UUID
    quiz_title: str
    status: Literal["submitted", "timed_out"]
    started_at: datetime
    submitted_at: datetime
    score: float
    max_score: float
    percentage: float
    objective_count: int
    objective_correct: int
    subjective_count: int
    items: list[QuizQuestionReviewItem]
    incorrect_items: list[QuizQuestionReviewItem]
    topic_breakdown: list[TopicBreakdownItem]


class QuizAttemptSummaryItem(BaseModel):
    attempt_id: uuid.UUID
    quiz_id: uuid.UUID
    quiz_title: str
    subject_id: uuid.UUID
    status: Literal["in_progress", "submitted", "timed_out"]
    started_at: datetime
    submitted_at: datetime | None
    score: float
    max_score: float
    percentage: float


class PaginatedAttemptHistoryResponse(BaseModel):
    items: list[QuizAttemptSummaryItem]
    total: int
    page: int
    page_size: int
