"""Pydantic v2 schemas for Phase 8B Adaptive Learning Path."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

LearningStepStatus = Literal["locked", "recommended", "in_progress", "mastered"]
DifficultyLevel = Literal["easy", "medium", "hard"]


class LearningPathGenerateRequest(BaseModel):
    subject_id: uuid.UUID
    unit_id: uuid.UUID | None = None
    mastery_threshold: float = Field(default=70.0, ge=40.0, le=95.0)
    use_ml_signals: bool = True


class LearningResourceRef(BaseModel):
    document_id: uuid.UUID
    document_name: str
    page_number: int
    chunk_id: uuid.UUID | None = None
    snippet: str = ""


class LearningPathStepResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    subject_id: uuid.UUID
    unit_id: uuid.UUID | None
    topic_key: str
    topic_name: str
    step_order: int
    status: LearningStepStatus
    mastery_score: float
    attempts: int
    prerequisite_topics: list[str] = Field(default_factory=list)
    is_unlocked: bool
    recommended_difficulty: DifficultyLevel
    why_explanation: str
    resources: list[LearningResourceRef] = Field(default_factory=list)
    updated_at: datetime
    ml_mastery_probability: float | None = None
    ml_forgetting_risk: float | None = None
    prediction_label: Literal["ML prediction", "Rule-based"] = "Rule-based"


class LearningPathResponse(BaseModel):
    subject_id: uuid.UUID
    subject_name: str
    unit_id: uuid.UUID | None
    mastery_threshold: float
    methodology_label: str = (
        "Rule-based adaptive engine (NetworkX prerequisite graph + TopicPerformance mastery)"
    )
    ml_signals_active: bool = False
    next_recommended_topic: str | None = None
    next_recommended_reason: str | None = None
    total_topics: int
    mastered_count: int
    unlocked_count: int
    locked_count: int
    steps: list[LearningPathStepResponse]
