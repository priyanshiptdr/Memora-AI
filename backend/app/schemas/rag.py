"""Pydantic v2 schemas for RAG retrieval, grounded citations, and AI chat."""

import uuid
from datetime import datetime
from typing import Literal

from pydantic import BaseModel, ConfigDict, Field, field_validator

AnswerMode = Literal[
    "simple_english",
    "hinglish",
    "exam_3_marks",
    "exam_5_marks",
    "exam_7_marks",
]


class SourceReference(BaseModel):
    """Real chunk metadata returned as a source citation."""

    document_id: uuid.UUID
    document_name: str
    page_number: int
    chunk_id: uuid.UUID
    chunk_index: int
    similarity: float
    excerpt: str


class ChatRequest(BaseModel):
    """Payload for asking a grounded RAG question in a subject."""

    subject_id: uuid.UUID
    message: str = Field(..., min_length=1, max_length=4000)
    answer_mode: AnswerMode = "simple_english"
    conversation_id: uuid.UUID | None = None
    document_ids: list[uuid.UUID] = Field(default_factory=list, max_length=50)

    @field_validator("message")
    @classmethod
    def clean_message(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Question message cannot be empty.")
        return cleaned


class ChatMessageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    conversation_id: uuid.UUID
    role: str
    content: str
    answer_mode: str | None
    insufficient_info: bool
    sources: list[SourceReference] = Field(default_factory=list)
    created_at: datetime


class AIConversationResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    subject_id: uuid.UUID
    title: str
    answer_mode: AnswerMode
    selected_document_ids: list[uuid.UUID] = Field(default_factory=list)
    created_at: datetime
    updated_at: datetime


class AIConversationDetailResponse(BaseModel):
    conversation: AIConversationResponse
    messages: list[ChatMessageResponse]


class PaginatedConversationsResponse(BaseModel):
    items: list[AIConversationResponse]
    total: int
    page: int
    page_size: int


class ChatTurnResponse(BaseModel):
    conversation: AIConversationResponse
    user_message: ChatMessageResponse
    assistant_message: ChatMessageResponse
