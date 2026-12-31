"""Pydantic v2 schemas for Phase 8C AI Answer Evaluator."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

from app.schemas.study_material import MaterialSourceRef

SubmissionType = Literal["typed", "handwritten"]


class RubricCriterion(BaseModel):
    name: str = Field(..., min_length=2, max_length=120)
    max_marks: float = Field(..., gt=0, le=20)
    description: str = Field(default="", max_length=300)


DEFAULT_SEVEN_MARK_RUBRIC: list[RubricCriterion] = [
    RubricCriterion(
        name="Definition & Introduction",
        max_marks=1.0,
        description="Accurate opening definition or framing of the core concept.",
    ),
    RubricCriterion(
        name="Core Concept & Accuracy",
        max_marks=3.0,
        description="Correct technical explanation grounded in course material.",
    ),
    RubricCriterion(
        name="Examples, Steps or Diagram/Formula",
        max_marks=2.0,
        description="Supporting examples, equations, or structured steps.",
    ),
    RubricCriterion(
        name="Structure & Conclusion",
        max_marks=1.0,
        description="Logical clarity, completeness, and crisp concluding takeaway.",
    ),
]


class OCRPreviewResponse(BaseModel):
    filename: str
    extracted_text: str


class EvaluateAnswerRequest(BaseModel):
    subject_id: uuid.UUID
    unit_id: uuid.UUID | None = None
    question_id: uuid.UUID | None = None
    question_text: str = Field(..., min_length=5, max_length=2000)
    submission_type: SubmissionType = "typed"
    original_image_name: str | None = Field(default=None, max_length=255)
    extracted_ocr_text: str | None = Field(default=None, max_length=20000)
    final_answer_text: str = Field(..., min_length=3, max_length=20000)
    rubric_criteria: list[RubricCriterion] | None = None

    @model_validator(mode="after")
    def validate_rubric(self) -> "EvaluateAnswerRequest":
        criteria = self.rubric_criteria or DEFAULT_SEVEN_MARK_RUBRIC
        if not criteria:
            raise ValueError("Rubric must contain at least one criterion.")
        total = sum(c.max_marks for c in criteria)
        if total <= 0 or total > 50:
            raise ValueError("Total rubric marks must be between 1 and 50.")
        return self


class CriterionScoreItem(BaseModel):
    criterion: str
    marks_awarded: float = Field(..., ge=0)
    max_marks: float = Field(..., gt=0)
    feedback: str


class AnswerEvaluationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    submission_id: uuid.UUID
    total_marks_awarded: float
    max_marks: int
    percentage: float
    ai_estimate_label: str
    methodology_label: str = "LLM-based rubric evaluation grounded in retrieved chunks"
    criterion_scores: list[CriterionScoreItem]
    missing_points: list[str]
    factual_issues: list[str]
    suggestions: list[str]
    model_answer: str
    reasoning: str
    sources: list[MaterialSourceRef]
    created_at: datetime


class AnswerSubmissionDetailResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    subject_id: uuid.UUID
    unit_id: uuid.UUID | None
    question_id: uuid.UUID | None
    question_text: str
    submission_type: SubmissionType
    original_image_name: str | None
    extracted_ocr_text: str | None
    final_answer_text: str
    max_marks: int
    rubric_criteria: list[RubricCriterion]
    created_at: datetime
    evaluation: AnswerEvaluationResponse | None = None


class PaginatedAnswerSubmissionsResponse(BaseModel):
    items: list[AnswerSubmissionDetailResponse]
    total: int
    page: int
    page_size: int


def build_strict_evaluation_schema(criteria: list[RubricCriterion]) -> type[BaseModel]:
    """Build a strict Pydantic LLM output schema enforcing exact rubric criterion totals."""
    expected_by_name = {c.name.strip().lower(): float(c.max_marks) for c in criteria}

    class CriterionScoreLLM(BaseModel):
        criterion: str = Field(..., min_length=1, max_length=160)
        marks_awarded: float = Field(..., ge=0)
        max_marks: float = Field(..., gt=0)
        feedback: str = Field(..., min_length=3, max_length=1000)

    class AnswerEvaluationLLM(BaseModel):
        criterion_scores: list[CriterionScoreLLM] = Field(..., min_length=len(criteria), max_length=len(criteria))
        missing_points: list[str] = Field(default_factory=list, max_length=15)
        factual_issues: list[str] = Field(default_factory=list, max_length=15)
        suggestions: list[str] = Field(default_factory=list, max_length=15)
        model_answer: str = Field(..., min_length=10, max_length=6000)
        reasoning: str = Field(..., min_length=10, max_length=3000)

        @model_validator(mode="after")
        def enforce_rubric_bounds(self) -> "AnswerEvaluationLLM":
            seen: set[str] = set()
            for item in self.criterion_scores:
                key = item.criterion.strip().lower()
                if key not in expected_by_name:
                    raise ValueError(f"Unexpected rubric criterion '{item.criterion}'.")
                cap = expected_by_name[key]
                if item.marks_awarded < 0 or item.marks_awarded > cap + 1e-6:
                    raise ValueError(
                        f"Criterion '{item.criterion}' awarded {item.marks_awarded} exceeds max {cap}."
                    )
                item.max_marks = cap
                seen.add(key)
            if len(seen) != len(expected_by_name):
                raise ValueError("Evaluation output did not cover every rubric criterion.")
            return self

    return AnswerEvaluationLLM
