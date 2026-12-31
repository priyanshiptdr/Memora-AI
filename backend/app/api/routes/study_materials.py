"""Thin routes for generating, listing, exporting, regenerating, and deleting study materials."""

import uuid

from fastapi import APIRouter, Depends, Query, Response, status
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.study_material import (
    PaginatedSummariesResponse,
    SummaryGenerateRequest,
    SummaryResponse,
)
from app.services import study_material_service

router = APIRouter(prefix="/study-materials", tags=["Study Materials"])


@router.post("/generate", response_model=SummaryResponse, status_code=status.HTTP_201_CREATED)
def generate_study_material(
    payload: SummaryGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SummaryResponse:
    return study_material_service.generate_study_material(db, current_user.id, payload)


@router.get("", response_model=PaginatedSummariesResponse)
def list_study_materials(
    subject_id: uuid.UUID | None = Query(default=None),
    unit_id: uuid.UUID | None = Query(default=None),
    document_id: uuid.UUID | None = Query(default=None),
    material_type: str | None = Query(default=None, max_length=40),
    search: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedSummariesResponse:
    return study_material_service.list_summaries(
        db,
        current_user.id,
        subject_id=subject_id,
        unit_id=unit_id,
        document_id=document_id,
        material_type=material_type,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get("/{summary_id}", response_model=SummaryResponse)
def get_study_material(
    summary_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SummaryResponse:
    return study_material_service.get_summary(db, current_user.id, summary_id)


@router.post("/{summary_id}/regenerate", response_model=SummaryResponse)
def regenerate_study_material(
    summary_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SummaryResponse:
    return study_material_service.regenerate_summary(db, current_user.id, summary_id)


@router.get("/{summary_id}/export/pdf")
def export_study_material_pdf(
    summary_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> Response:
    filename, pdf_bytes = study_material_service.export_summary_pdf(
        db, current_user.id, summary_id
    )
    return Response(
        content=pdf_bytes,
        media_type="application/pdf",
        headers={"Content-Disposition": f'attachment; filename="{filename}"'},
    )


@router.delete("/{summary_id}", response_model=MessageResponse)
def delete_study_material(
    summary_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    study_material_service.delete_summary(db, current_user.id, summary_id)
    return MessageResponse(message="Study material deleted successfully.")
