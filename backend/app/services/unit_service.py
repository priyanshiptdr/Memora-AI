"""Unit service layer with strict user_id and subject ownership scoping."""

import uuid

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import ConflictError, NotFoundError
from app.models.document import Document
from app.models.unit import Unit
from app.schemas.subject import PaginatedUnitsResponse, UnitCreate, UnitResponse, UnitUpdate
from app.services.subject_service import get_owned_subject


def _to_unit_response(db: Session, unit: Unit) -> UnitResponse:
    doc_count = db.scalar(
        select(func.count(Document.id)).where(
            Document.unit_id == unit.id,
            Document.user_id == unit.user_id,
        )
    ) or 0
    return UnitResponse(
        id=unit.id,
        user_id=unit.user_id,
        subject_id=unit.subject_id,
        name=unit.name,
        description=unit.description,
        order_index=unit.order_index,
        document_count=int(doc_count),
        created_at=unit.created_at,
        updated_at=unit.updated_at,
    )


def get_owned_unit(
    db: Session,
    user_id: uuid.UUID,
    subject_id: uuid.UUID,
    unit_id: uuid.UUID,
) -> Unit:
    """Return a unit belonging to the specified owned subject or raise NotFoundError."""
    unit = db.scalar(
        select(Unit).where(
            Unit.id == unit_id,
            Unit.subject_id == subject_id,
            Unit.user_id == user_id,
        )
    )
    if unit is None:
        raise NotFoundError("Unit not found.")
    return unit


def list_units(
    db: Session,
    user_id: uuid.UUID,
    subject_id: uuid.UUID,
    *,
    page: int = 1,
    page_size: int = 50,
) -> PaginatedUnitsResponse:
    """List paginated units under an owned subject."""
    get_owned_subject(db, user_id, subject_id)

    filters = [Unit.subject_id == subject_id, Unit.user_id == user_id]
    total = db.scalar(select(func.count(Unit.id)).where(*filters)) or 0
    rows = list(
        db.scalars(
            select(Unit)
            .where(*filters)
            .order_by(Unit.order_index.asc(), Unit.created_at.asc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )

    return PaginatedUnitsResponse(
        items=[_to_unit_response(db, row) for row in rows],
        total=int(total),
        page=page,
        page_size=page_size,
    )


def create_unit(
    db: Session,
    user_id: uuid.UUID,
    subject_id: uuid.UUID,
    payload: UnitCreate,
) -> UnitResponse:
    """Create a unit inside an owned subject."""
    get_owned_subject(db, user_id, subject_id)

    duplicate = db.scalar(
        select(Unit).where(
            Unit.user_id == user_id,
            Unit.subject_id == subject_id,
            func.lower(Unit.name) == payload.name.lower(),
        )
    )
    if duplicate is not None:
        raise ConflictError("A unit with this name already exists in this subject.", field="name")

    unit = Unit(
        user_id=user_id,
        subject_id=subject_id,
        name=payload.name,
        description=payload.description.strip() if payload.description else None,
        order_index=payload.order_index,
    )
    db.add(unit)
    db.commit()
    db.refresh(unit)
    return _to_unit_response(db, unit)


def update_unit(
    db: Session,
    user_id: uuid.UUID,
    subject_id: uuid.UUID,
    unit_id: uuid.UUID,
    payload: UnitUpdate,
) -> UnitResponse:
    """Update a unit inside an owned subject."""
    get_owned_subject(db, user_id, subject_id)
    unit = get_owned_unit(db, user_id, subject_id, unit_id)

    if payload.name is not None and payload.name.lower() != unit.name.lower():
        duplicate = db.scalar(
            select(Unit).where(
                Unit.user_id == user_id,
                Unit.subject_id == subject_id,
                Unit.id != unit_id,
                func.lower(Unit.name) == payload.name.lower(),
            )
        )
        if duplicate is not None:
            raise ConflictError("A unit with this name already exists in this subject.", field="name")
        unit.name = payload.name

    if payload.description is not None:
        unit.description = payload.description.strip() or None
    if payload.order_index is not None:
        unit.order_index = payload.order_index

    db.commit()
    db.refresh(unit)
    return _to_unit_response(db, unit)


def delete_unit(
    db: Session,
    user_id: uuid.UUID,
    subject_id: uuid.UUID,
    unit_id: uuid.UUID,
) -> None:
    """Delete a unit inside an owned subject (documents remain unassigned in the subject)."""
    get_owned_subject(db, user_id, subject_id)
    unit = get_owned_unit(db, user_id, subject_id, unit_id)
    db.delete(unit)
    db.commit()
