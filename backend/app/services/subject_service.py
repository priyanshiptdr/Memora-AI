"""Subject service layer with strict user_id ownership scoping."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ConflictError, NotFoundError
from app.core.logging import get_logger
from app.models.document import Document
from app.models.subject import Subject
from app.models.unit import Unit
from app.schemas.subject import (
    PaginatedSubjectsResponse,
    SubjectCreate,
    SubjectResponse,
    SubjectUpdate,
)
from app.utils.file_validation import resolve_user_upload_path

logger = get_logger("subject_service")


def _to_subject_response(db: Session, subject: Subject) -> SubjectResponse:
    unit_count = db.scalar(
        select(func.count(Unit.id)).where(
            Unit.subject_id == subject.id,
            Unit.user_id == subject.user_id,
        )
    ) or 0
    document_count = db.scalar(
        select(func.count(Document.id)).where(
            Document.subject_id == subject.id,
            Document.user_id == subject.user_id,
        )
    ) or 0
    return SubjectResponse(
        id=subject.id,
        user_id=subject.user_id,
        name=subject.name,
        code=subject.code,
        description=subject.description,
        color=subject.color,
        unit_count=int(unit_count),
        document_count=int(document_count),
        created_at=subject.created_at,
        updated_at=subject.updated_at,
    )


def get_owned_subject(db: Session, user_id: uuid.UUID, subject_id: uuid.UUID) -> Subject:
    """Return a subject owned by user_id or raise NotFoundError."""
    subject = db.scalar(
        select(Subject).where(Subject.id == subject_id, Subject.user_id == user_id)
    )
    if subject is None:
        raise NotFoundError("Subject not found.")
    return subject


def list_subjects(
    db: Session,
    user_id: uuid.UUID,
    *,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedSubjectsResponse:
    """List paginated subjects owned by user_id."""
    filters = [Subject.user_id == user_id]
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(Subject.name.ilike(pattern) | Subject.code.ilike(pattern))

    total = db.scalar(select(func.count(Subject.id)).where(*filters)) or 0
    rows = list(
        db.scalars(
            select(Subject)
            .where(*filters)
            .order_by(Subject.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )

    items = [_to_subject_response(db, row) for row in rows]
    return PaginatedSubjectsResponse(
        items=items,
        total=int(total),
        page=page,
        page_size=page_size,
    )


def create_subject(db: Session, user_id: uuid.UUID, payload: SubjectCreate) -> SubjectResponse:
    """Create a new subject owned by user_id."""
    duplicate = db.scalar(
        select(Subject).where(
            Subject.user_id == user_id,
            func.lower(Subject.name) == payload.name.lower(),
        )
    )
    if duplicate is not None:
        raise ConflictError("You already have a subject with this name.", field="name")

    subject = Subject(
        user_id=user_id,
        name=payload.name,
        code=payload.code,
        description=payload.description,
        color=payload.color,
    )
    db.add(subject)
    db.commit()
    db.refresh(subject)
    return _to_subject_response(db, subject)


def get_subject(db: Session, user_id: uuid.UUID, subject_id: uuid.UUID) -> SubjectResponse:
    """Fetch a single subject owned by user_id."""
    subject = get_owned_subject(db, user_id, subject_id)
    return _to_subject_response(db, subject)


def update_subject(
    db: Session,
    user_id: uuid.UUID,
    subject_id: uuid.UUID,
    payload: SubjectUpdate,
) -> SubjectResponse:
    """Update fields on a subject owned by user_id."""
    subject = get_owned_subject(db, user_id, subject_id)

    if payload.name is not None and payload.name.lower() != subject.name.lower():
        duplicate = db.scalar(
            select(Subject).where(
                Subject.user_id == user_id,
                Subject.id != subject_id,
                func.lower(Subject.name) == payload.name.lower(),
            )
        )
        if duplicate is not None:
            raise ConflictError("You already have a subject with this name.", field="name")
        subject.name = payload.name

    if payload.code is not None:
        subject.code = payload.code.strip() or None
    if payload.description is not None:
        subject.description = payload.description.strip() or None
    if payload.color is not None:
        subject.color = payload.color

    db.commit()
    db.refresh(subject)
    return _to_subject_response(db, subject)


def delete_subject(db: Session, user_id: uuid.UUID, subject_id: uuid.UUID) -> None:
    """Delete a subject, its units, documents, and stored files on disk."""
    subject = get_owned_subject(db, user_id, subject_id)
    upload_root = get_settings().resolved_upload_dir

    documents = list(
        db.scalars(
            select(Document).where(
                Document.subject_id == subject_id,
                Document.user_id == user_id,
            )
        )
    )
    storage_names = [doc.safe_storage_name for doc in documents]

    db.delete(subject)
    db.commit()

    for safe_name in storage_names:
        try:
            target = resolve_user_upload_path(upload_root, user_id, safe_name)
            target.unlink(missing_ok=True)
        except Exception as exc:
            logger.warning("Failed to remove stored file %s during subject delete: %s", safe_name, exc)
