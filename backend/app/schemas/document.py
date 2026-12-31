"""Pydantic v2 schemas for documents, extracted pages, and uploads."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict


class DocumentResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    subject_id: uuid.UUID
    unit_id: uuid.UUID | None
    original_name: str
    mime_type: str
    file_type: str
    size_bytes: int
    sha256_hash: str
    status: str
    error_message: str | None
    page_count: int
    uploaded_at: datetime
    updated_at: datetime


class PaginatedDocumentsResponse(BaseModel):
    items: list[DocumentResponse]
    total: int
    page: int
    page_size: int


class DocumentPageResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    page_number: int
    text_content: str


class DocumentPagesListResponse(BaseModel):
    document_id: uuid.UUID
    original_name: str
    file_type: str
    status: str
    page_count: int
    pages: list[DocumentPageResponse]


class UploadFileErrorItem(BaseModel):
    filename: str
    code: str
    message: str


class MultiUploadResponse(BaseModel):
    uploaded: list[DocumentResponse]
    errors: list[UploadFileErrorItem]
