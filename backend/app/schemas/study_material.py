"""Pydantic v2 schemas for Phase 4 study material generation, question bank, and validation."""

import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field, model_validator

MaterialType = Literal[
    "short_summary",
    "detailed_summary",
    "chapter_notes",
    "important_topics",
    "definitions",
    "key_points",
    "formula_sheet",
    "revision_notes",
    "exam_3_marks",
    "exam_5_marks",
    "exam_7_marks",
]

DifficultyLevel = Literal["Easy", "Medium", "Hard"]
AnswerLength = Literal["short", "medium", "detailed"]

QuestionType = Literal[
    "mcq",
    "true_false",
    "fill_blank",
    "short",
    "long",
    "exam_3_marks",
    "exam_5_marks",
    "exam_7_marks",
]


class MaterialSourceRef(BaseModel):
    document_id: uuid.UUID
    document_name: str
    page_number: int
    chunk_id: uuid.UUID
    excerpt: str


class SummaryGenerateRequest(BaseModel):
    subject_id: uuid.UUID
    unit_id: uuid.UUID | None = None
    document_id: uuid.UUID | None = None
    material_type: MaterialType
    difficulty: DifficultyLevel = "Medium"
    answer_length: AnswerLength = "medium"
    focus_topic: str | None = Field(default=None, max_length=150)


class SummaryResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    subject_id: uuid.UUID
    unit_id: uuid.UUID | None
    document_id: uuid.UUID | None
    title: str
    material_type: MaterialType
    difficulty: DifficultyLevel
    answer_length: AnswerLength
    content_markdown: str
    structured_payload: dict[str, Any] = Field(default_factory=dict)
    source_chunk_ids: list[str] = Field(default_factory=list)
    sources: list[MaterialSourceRef] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class PaginatedSummariesResponse(BaseModel):
    items: list[SummaryResponse]
    total: int
    page: int
    page_size: int


class QuestionGenerateRequest(BaseModel):
    subject_id: uuid.UUID
    unit_id: uuid.UUID | None = None
    document_id: uuid.UUID | None = None
    question_type: QuestionType
    difficulty: DifficultyLevel = "Medium"
    count: int = Field(default=5, ge=1, le=15)
    focus_topic: str | None = Field(default=None, max_length=150)


class QuestionResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    subject_id: uuid.UUID
    unit_id: uuid.UUID | None
    document_id: uuid.UUID | None
    question_type: QuestionType
    difficulty: DifficultyLevel
    marks: int
    topic: str
    question_text: str
    options: list[str] | None = None
    correct_answer: str
    explanation: str
    source_chunk_ids: list[str] = Field(default_factory=list)
    sources: list[MaterialSourceRef] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class PaginatedQuestionsResponse(BaseModel):
    items: list[QuestionResponse]
    total: int
    page: int
    page_size: int


class GeneratedQuestionBatchResponse(BaseModel):
    items: list[QuestionResponse]


# === Strict LLM Structured Output Schemas ===

class MapChunkSummaryLLM(BaseModel):
    key_points: list[str] = Field(..., min_length=1)


class GeneratedStudyMaterialLLM(BaseModel):
    title: str = Field(..., min_length=3, max_length=200)
    content_markdown: str = Field(..., min_length=20)
    key_highlights: list[str] = Field(default_factory=list)


class GeneratedQuestionItemLLM(BaseModel):
    topic: str = Field(..., min_length=2, max_length=150)
    question_text: str = Field(..., min_length=5)
    options: list[str] | None = None
    correct_answer: str = Field(..., min_length=1)
    explanation: str = Field(..., min_length=5)
    marks: int = Field(default=1, ge=1, le=20)


def build_strict_questions_schema(expected_type: QuestionType) -> type[BaseModel]:
    """Build a Pydantic schema enforcing exact rules for the requested QuestionType."""

    class StrictQuestionsBatchLLM(BaseModel):
        questions: list[GeneratedQuestionItemLLM] = Field(..., min_length=1)

        @model_validator(mode="after")
        def validate_all_questions(self) -> "StrictQuestionsBatchLLM":
            for item in self.questions:
                item.topic = item.topic.strip()
                item.question_text = item.question_text.strip()
                item.correct_answer = item.correct_answer.strip()
                item.explanation = item.explanation.strip()

                if expected_type == "mcq":
                    if not item.options or len(item.options) != 4:
                        raise ValueError("MCQ must provide exactly 4 options.")
                    cleaned_opts = [opt.strip() for opt in item.options if opt.strip()]
                    if len(cleaned_opts) != 4 or len({o.lower() for o in cleaned_opts}) != 4:
                        raise ValueError("MCQ must provide 4 distinct non-empty options.")
                    matches = [
                        opt for opt in cleaned_opts if opt.lower() == item.correct_answer.lower()
                    ]
                    if len(matches) != 1:
                        raise ValueError(
                            "MCQ correct_answer must match exactly one of the 4 options."
                        )
                    item.options = cleaned_opts
                    item.correct_answer = matches[0]
                    item.marks = 1
                elif expected_type == "true_false":
                    norm = item.correct_answer.lower()
                    if norm not in {"true", "false"}:
                        raise ValueError("True/False correct_answer must be 'True' or 'False'.")
                    item.options = ["True", "False"]
                    item.correct_answer = "True" if norm == "true" else "False"
                    item.marks = 1
                else:
                    item.options = None
                    default_marks = {
                        "fill_blank": 1,
                        "short": 2,
                        "long": 5,
                        "exam_3_marks": 3,
                        "exam_5_marks": 5,
                        "exam_7_marks": 7,
                    }.get(expected_type, 1)
                    if expected_type in {"exam_3_marks", "exam_5_marks", "exam_7_marks"}:
                        item.marks = default_marks
                    elif item.marks < 1:
                        item.marks = default_marks
            return self

    return StrictQuestionsBatchLLM
