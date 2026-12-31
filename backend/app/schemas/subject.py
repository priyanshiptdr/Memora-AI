"""Pydantic v2 schemas for subjects, units, and paginated responses."""

import uuid
from datetime import datetime

from pydantic import BaseModel, ConfigDict, Field, field_validator


class SubjectCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    code: str | None = Field(default=None, max_length=32)
    description: str | None = Field(default=None, max_length=2000)
    color: str = Field(default="#6366F1", max_length=20)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Subject name is required.")
        return cleaned

    @field_validator("code", "description")
    @classmethod
    def clean_optional(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        return cleaned or None


class SubjectUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    code: str | None = Field(default=None, max_length=32)
    description: str | None = Field(default=None, max_length=2000)
    color: str | None = Field(default=None, max_length=20)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Subject name cannot be empty.")
        return cleaned


class SubjectResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    name: str
    code: str | None
    description: str | None
    color: str
    unit_count: int = 0
    document_count: int = 0
    created_at: datetime
    updated_at: datetime


class PaginatedSubjectsResponse(BaseModel):
    items: list[SubjectResponse]
    total: int
    page: int
    page_size: int


class UnitCreate(BaseModel):
    name: str = Field(..., min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    order_index: int = Field(default=0, ge=0, le=10000)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str) -> str:
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Unit name is required.")
        return cleaned


class UnitUpdate(BaseModel):
    name: str | None = Field(default=None, min_length=1, max_length=120)
    description: str | None = Field(default=None, max_length=1000)
    order_index: int | None = Field(default=None, ge=0, le=10000)

    @field_validator("name")
    @classmethod
    def clean_name(cls, value: str | None) -> str | None:
        if value is None:
            return None
        cleaned = value.strip()
        if not cleaned:
            raise ValueError("Unit name cannot be empty.")
        return cleaned


class UnitResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID
    subject_id: uuid.UUID
    name: str
    description: str | None
    order_index: int
    document_count: int = 0
    created_at: datetime
    updated_at: datetime


class PaginatedUnitsResponse(BaseModel):
    items: list[UnitResponse]
    total: int
    page: int
    page_size: int
