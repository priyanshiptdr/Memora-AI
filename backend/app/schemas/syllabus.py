"""Pydantic v2 schemas for Phase 8D Smart Syllabus Gap Detector."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field

CoverageStatus = Literal["Covered", "Partially covered", "Missing"]


class SyllabusTextAnalyzeRequest(BaseModel):
    subject_id: uuid.UUID
    title: str = Field(..., min_length=2, max_length=255)
    syllabus_text: str = Field(..., min_length=10, max_length=40000)


class EvidenceChunkRef(BaseModel):
    document_id: uuid.UUID
    document_name: str
    page_number: int
    chunk_id: uuid.UUID
    similarity: float
    snippet: str


class SyllabusTopicItemResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    topic_order: int
    topic_name: str
    unit_label: str | None
    keywords: list[str]
    status: CoverageStatus
    similarity_score: float
    verification_method: str
    verification_reason: str
    evidence_chunks: list[EvidenceChunkRef] = Field(default_factory=list)


class SyllabusAnalysisResponse(BaseModel):
    id: uuid.UUID
    subject_id: uuid.UUID
    subject_name: str
    title: str
    source_type: str
    methodology_label: str = (
        "Embedding cosine similarity + LLM verification for borderline/synonym matches"
    )
    total_topics: int
    covered_count: int
    partially_covered_count: int
    missing_count: int
    coverage_percentage: float
    topics: list[SyllabusTopicItemResponse]
    created_at: datetime


class PaginatedSyllabusResponse(BaseModel):
    items: list[SyllabusAnalysisResponse]
    total: int
    page: int
    page_size: int


class TopicExplainResponse(BaseModel):
    topic_id: uuid.UUID
    topic_name: str
    explanation: str
    methodology_label: str = "LLM-based explanation grounded in subject chunks when available"
    sources: list[EvidenceChunkRef] = Field(default_factory=list)


# === Strict LLM Schemas ===

class ExtractedSyllabusTopicLLM(BaseModel):
    topic_name: str = Field(..., min_length=2, max_length=200)
    unit_label: str | None = Field(default=None, max_length=120)
    keywords: list[str] = Field(default_factory=list, max_length=8)


class SyllabusTopicsLLM(BaseModel):
    topics: list[ExtractedSyllabusTopicLLM] = Field(..., min_length=1, max_length=60)


class BorderlineCoverageLLM(BaseModel):
    status: CoverageStatus
    reason: str = Field(..., min_length=5, max_length=500)
