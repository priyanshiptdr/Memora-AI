"""Thin routes for Phase 8C AI Answer Evaluator."""

import uuid

from fastapi import APIRouter, Depends, File, Query, UploadFile
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.answer_eval import (
    DEFAULT_SEVEN_MARK_RUBRIC,
    AnswerSubmissionDetailResponse,
    EvaluateAnswerRequest,
    OCRPreviewResponse,
    PaginatedAnswerSubmissionsResponse,
    RubricCriterion,
)
from app.schemas.auth import MessageResponse
from app.services import answer_eval_service

router = APIRouter(prefix="/evaluator", tags=["8C · AI Answer Evaluator"])


@router.get("/default-rubric", response_model=list[RubricCriterion])
def get_default_rubric(
    current_user: User = Depends(get_current_user),
) -> list[RubricCriterion]:
    return DEFAULT_SEVEN_MARK_RUBRIC


@router.post("/ocr", response_model=OCRPreviewResponse)
async def ocr_handwritten_answer(
    file: UploadFile = File(...),
    current_user: User = Depends(get_current_user),
) -> OCRPreviewResponse:
    content = await file.read()
    return answer_eval_service.extract_handwritten_answer_ocr(
        filename=file.filename,
        content_type=file.content_type,
        content=content,
    )


@router.post("/evaluate", response_model=AnswerSubmissionDetailResponse, status_code=201)
def evaluate_student_answer(
    payload: EvaluateAnswerRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnswerSubmissionDetailResponse:
    return answer_eval_service.evaluate_answer(db, current_user.id, payload)


@router.get("/submissions", response_model=PaginatedAnswerSubmissionsResponse)
def list_answer_submissions(
    subject_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=50),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedAnswerSubmissionsResponse:
    return answer_eval_service.list_submissions(
        db, current_user.id, subject_id=subject_id, page=page, page_size=page_size
    )


@router.get("/submissions/{submission_id}", response_model=AnswerSubmissionDetailResponse)
def get_answer_submission(
    submission_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AnswerSubmissionDetailResponse:
    return answer_eval_service.get_submission(db, current_user.id, submission_id)


@router.delete("/submissions/{submission_id}", response_model=MessageResponse)
def delete_answer_submission(
    submission_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    answer_eval_service.delete_submission(db, current_user.id, submission_id)
    return MessageResponse(message="Answer submission deleted.")
