"""Thin routes for Subjects and nested Units."""

import uuid

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.subject import (
    PaginatedSubjectsResponse,
    PaginatedUnitsResponse,
    SubjectCreate,
    SubjectResponse,
    SubjectUpdate,
    UnitCreate,
    UnitResponse,
    UnitUpdate,
)
from app.services import subject_service, unit_service

router = APIRouter(prefix="/subjects", tags=["Subjects & Units"])


@router.get("", response_model=PaginatedSubjectsResponse)
def list_subjects(
    search: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedSubjectsResponse:
    return subject_service.list_subjects(
        db,
        current_user.id,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.post("", response_model=SubjectResponse, status_code=status.HTTP_201_CREATED)
def create_subject(
    payload: SubjectCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SubjectResponse:
    return subject_service.create_subject(db, current_user.id, payload)


@router.get("/{subject_id}", response_model=SubjectResponse)
def get_subject(
    subject_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SubjectResponse:
    return subject_service.get_subject(db, current_user.id, subject_id)


@router.patch("/{subject_id}", response_model=SubjectResponse)
def update_subject(
    subject_id: uuid.UUID,
    payload: SubjectUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SubjectResponse:
    return subject_service.update_subject(db, current_user.id, subject_id, payload)


@router.delete("/{subject_id}", response_model=MessageResponse)
def delete_subject(
    subject_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    subject_service.delete_subject(db, current_user.id, subject_id)
    return MessageResponse(message="Subject deleted successfully.")


@router.get("/{subject_id}/units", response_model=PaginatedUnitsResponse)
def list_units(
    subject_id: uuid.UUID,
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=50, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedUnitsResponse:
    return unit_service.list_units(
        db,
        current_user.id,
        subject_id,
        page=page,
        page_size=page_size,
    )


@router.post("/{subject_id}/units", response_model=UnitResponse, status_code=status.HTTP_201_CREATED)
def create_unit(
    subject_id: uuid.UUID,
    payload: UnitCreate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UnitResponse:
    return unit_service.create_unit(db, current_user.id, subject_id, payload)


@router.patch("/{subject_id}/units/{unit_id}", response_model=UnitResponse)
def update_unit(
    subject_id: uuid.UUID,
    unit_id: uuid.UUID,
    payload: UnitUpdate,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> UnitResponse:
    return unit_service.update_unit(db, current_user.id, subject_id, unit_id, payload)


@router.delete("/{subject_id}/units/{unit_id}", response_model=MessageResponse)
def delete_unit(
    subject_id: uuid.UUID,
    unit_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    unit_service.delete_unit(db, current_user.id, subject_id, unit_id)
    return MessageResponse(message="Unit deleted successfully.")
