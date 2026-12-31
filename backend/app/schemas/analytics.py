"""Pydantic v2 schemas for Phase 6 analytics, weak topics, repeated mistakes, and recommendations."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

from app.schemas.rag import SourceReference
from app.schemas.study_material import QuestionResponse

TopicClassification = Literal["weak", "moderate", "strong", "insufficient_data"]
TopicTrend = Literal["improving", "declining", "stable"]


class DashboardTotals(BaseModel):
    subjects_count: int
    documents_count: int
    processed_documents_count: int
    flashcards_total: int
    flashcards_mastered: int
    flashcards_due: int
    quizzes_taken: int
    average_quiz_score: float


class WeeklyActivityPoint(BaseModel):
    date: str
    label: str
    sessions: int
    attempts: int
    correct: int


class ProgressPoint(BaseModel):
    date: str
    quiz_title: str
    percentage: float


class SubjectPerformanceItem(BaseModel):
    subject_id: uuid.UUID
    subject_name: str
    color: str
    attempts: int
    correct: int
    accuracy: float
    flashcards_mastered: int


class TopicPerformanceItem(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    subject_id: uuid.UUID
    subject_name: str
    topic_key: str
    topic: str
    attempts: int
    correct: int
    accuracy: float
    weighted_score: float
    initial_accuracy: float | None
    previous_accuracy: float | None
    improvement_delta: float
    trend: TopicTrend
    classification: TopicClassification
    last_attempted: datetime | None


class RepeatedMistakeItem(BaseModel):
    question_id: uuid.UUID
    subject_id: uuid.UUID
    subject_name: str
    topic: str
    question_text: str
    question_type: str
    miss_count: int
    last_missed_at: datetime


class AnalyticsOverviewResponse(BaseModel):
    methodology_label: str
    weak_threshold: float
    strong_threshold: float
    min_attempts_required: int
    totals: DashboardTotals
    weekly_activity: list[WeeklyActivityPoint]
    progress_over_time: list[ProgressPoint]
    subject_performance: list[SubjectPerformanceItem]
    weak_topics: list[TopicPerformanceItem]
    strong_topics: list[TopicPerformanceItem]
    all_topics: list[TopicPerformanceItem]
    repeated_mistakes: list[RepeatedMistakeItem]


class PaginatedTopicPerformanceResponse(BaseModel):
    items: list[TopicPerformanceItem]
    total: int
    page: int
    page_size: int


class PracticeRecommendationRequest(BaseModel):
    count: int = Field(default=3, ge=1, le=10)
    generate_if_needed: bool = True


class PracticeRecommendationResponse(BaseModel):
    topic: str
    source: Literal["question_bank", "generated"]
    questions: list[QuestionResponse]


class WeakTopicExplainResponse(BaseModel):
    topic: str
    subject_id: uuid.UUID
    explanation: str
    insufficient_info: bool
    sources: list[SourceReference] = Field(default_factory=list)
    methodology_label: str = "LLM-based (RAG grounded in your subject materials)"
