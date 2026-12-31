"""Thin routes for Document upload, listing, preview, download, replace, reprocess, and delete."""

import uuid

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile, status
from fastapi.responses import FileResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.document import (
    DocumentPagesListResponse,
    DocumentResponse,
    MultiUploadResponse,
    PaginatedDocumentsResponse,
)
from app.services import document_service

router = APIRouter(tags=["Documents"])


@router.post(
    "/subjects/{subject_id}/documents/upload",
    response_model=MultiUploadResponse,
    status_code=status.HTTP_201_CREATED,
)
def upload_subject_documents(
    subject_id: uuid.UUID,
    files: list[UploadFile] = File(...),
    unit_id: uuid.UUID | None = Form(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MultiUploadResponse:
    return document_service.upload_documents(
        db,
        current_user.id,
        subject_id,
        files,
        unit_id=unit_id,
    )


@router.get("/documents", response_model=PaginatedDocumentsResponse)
def list_documents(
    subject_id: uuid.UUID | None = Query(default=None),
    unit_id: str | None = Query(default=None),
    file_type: str | None = Query(default=None, max_length=20),
    doc_status: str | None = Query(default=None, alias="status", max_length=20),
    search: str | None = Query(default=None, max_length=120),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedDocumentsResponse:
    return document_service.list_documents(
        db,
        current_user.id,
        subject_id=subject_id,
        unit_id=unit_id,
        file_type=file_type,
        status=doc_status,
        search=search,
        page=page,
        page_size=page_size,
    )


@router.get("/documents/{document_id}", response_model=DocumentResponse)
def get_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    return document_service.get_document(db, current_user.id, document_id)


@router.get("/documents/{document_id}/pages", response_model=DocumentPagesListResponse)
def get_document_pages(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentPagesListResponse:
    return document_service.get_document_pages(db, current_user.id, document_id)


@router.get("/documents/{document_id}/preview")
def preview_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    doc, file_path = document_service.get_document_file_path(
        db, current_user.id, document_id
    )
    safe_header_name = doc.original_name.replace('"', "").replace("\r", "").replace("\n", "")
    return FileResponse(
        path=file_path,
        media_type=doc.mime_type,
        headers={"Content-Disposition": f'inline; filename="{safe_header_name}"'},
    )


@router.get("/documents/{document_id}/download")
def download_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> FileResponse:
    doc, file_path = document_service.get_document_file_path(
        db, current_user.id, document_id
    )
    return FileResponse(
        path=file_path,
        media_type=doc.mime_type,
        filename=doc.original_name,
    )


@router.put("/documents/{document_id}/replace", response_model=DocumentResponse)
def replace_document(
    document_id: uuid.UUID,
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    return document_service.replace_document(db, current_user.id, document_id, file)


@router.post("/documents/{document_id}/reprocess", response_model=DocumentResponse)
def reprocess_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    return document_service.reprocess_document(db, current_user.id, document_id)


@router.post("/documents/{document_id}/re-embed", response_model=DocumentResponse)
def reembed_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> DocumentResponse:
    return document_service.reembed_document(db, current_user.id, document_id)


@router.delete("/documents/{document_id}", response_model=MessageResponse)
def delete_document(
    document_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    document_service.delete_document(db, current_user.id, document_id)
    return MessageResponse(message="Document deleted successfully.")
