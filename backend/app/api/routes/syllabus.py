"""Thin routes for Phase 8D Smart Syllabus Gap Detector."""

import uuid

from fastapi import APIRouter, Depends, File, Form, Query, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.study_material import GeneratedQuestionBatchResponse
from app.schemas.syllabus import (
    PaginatedSyllabusResponse,
    SyllabusAnalysisResponse,
    SyllabusTextAnalyzeRequest,
    TopicExplainResponse,
)
from app.services import syllabus_service

router = APIRouter(prefix="/syllabus", tags=["8D · Syllabus Gap Detector"])


@router.post("/analyze-text", response_model=SyllabusAnalysisResponse, status_code=201)
def analyze_text_syllabus(
    payload: SyllabusTextAnalyzeRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SyllabusAnalysisResponse:
    return syllabus_service.analyze_syllabus_text(
        db,
        current_user.id,
        subject_id=payload.subject_id,
        title=payload.title,
        syllabus_text=payload.syllabus_text,
    )


@router.post("/analyze-upload", response_model=SyllabusAnalysisResponse, status_code=201)
async def analyze_uploaded_syllabus(
    subject_id: uuid.UUID = Form(...),
    title: str | None = Form(default=None),
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SyllabusAnalysisResponse:
    content = await file.read()
    return syllabus_service.analyze_syllabus_upload(
        db,
        current_user.id,
        subject_id=subject_id,
        title=title,
        filename=file.filename,
        content_type=file.content_type,
        content=content,
    )


@router.get("", response_model=PaginatedSyllabusResponse)
def list_syllabus_analyses(
    subject_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedSyllabusResponse:
    return syllabus_service.list_syllabi(
        db, current_user.id, subject_id=subject_id, page=page, page_size=page_size
    )


@router.get("/{syllabus_id}", response_model=SyllabusAnalysisResponse)
def get_syllabus_analysis(
    syllabus_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SyllabusAnalysisResponse:
    return syllabus_service.get_syllabus(db, current_user.id, syllabus_id)


@router.post("/{syllabus_id}/reanalyze", response_model=SyllabusAnalysisResponse)
def rescan_syllabus_coverage(
    syllabus_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> SyllabusAnalysisResponse:
    return syllabus_service.reanalyze_syllabus(db, current_user.id, syllabus_id)


@router.delete("/{syllabus_id}", response_model=MessageResponse)
def delete_syllabus_analysis(
    syllabus_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    syllabus_service.delete_syllabus(db, current_user.id, syllabus_id)
    return MessageResponse(message="Syllabus analysis deleted.")


@router.post("/topics/{topic_id}/explain", response_model=TopicExplainResponse)
def explain_topic(
    topic_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> TopicExplainResponse:
    return syllabus_service.explain_syllabus_topic(db, current_user.id, topic_id)


@router.post("/topics/{topic_id}/generate-questions", response_model=GeneratedQuestionBatchResponse)
def generate_topic_questions(
    topic_id: uuid.UUID,
    count: int = Query(default=3, ge=1, le=10),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> GeneratedQuestionBatchResponse:
    return syllabus_service.generate_questions_for_syllabus_topic(
        db, current_user.id, topic_id, count=count
    )
