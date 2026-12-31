"""Thin routes for subject-scoped RAG document chat and conversation history."""

import json
import uuid

from fastapi import APIRouter, Depends, Query, status
from fastapi.responses import StreamingResponse
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.core.exceptions import AppException
from app.core.logging import get_logger
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.rag import (
    AIConversationDetailResponse,
    ChatRequest,
    ChatTurnResponse,
    PaginatedConversationsResponse,
)
from app.services import rag_service

router = APIRouter(prefix="/rag", tags=["RAG & AI Tutor"])
logger = get_logger("rag_routes")


@router.get("/conversations", response_model=PaginatedConversationsResponse)
def list_conversations(
    subject_id: uuid.UUID | None = Query(default=None),
    page: int = Query(default=1, ge=1),
    page_size: int = Query(default=20, ge=1, le=100),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> PaginatedConversationsResponse:
    return rag_service.list_conversations(
        db,
        current_user.id,
        subject_id=subject_id,
        page=page,
        page_size=page_size,
    )


@router.get("/conversations/{conversation_id}", response_model=AIConversationDetailResponse)
def get_conversation(
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> AIConversationDetailResponse:
    return rag_service.get_conversation_detail(db, current_user.id, conversation_id)


@router.delete("/conversations/{conversation_id}", response_model=MessageResponse)
def delete_conversation(
    conversation_id: uuid.UUID,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    rag_service.delete_conversation(db, current_user.id, conversation_id)
    return MessageResponse(message="Conversation deleted successfully.")


@router.post("/chat", response_model=ChatTurnResponse, status_code=status.HTTP_200_OK)
def rag_chat(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> ChatTurnResponse:
    return rag_service.chat_with_materials(
        db,
        user_id=current_user.id,
        subject_id=payload.subject_id,
        message=payload.message,
        answer_mode=payload.answer_mode,
        conversation_id=payload.conversation_id,
        document_ids=payload.document_ids,
    )


@router.post("/chat/stream")
def rag_chat_stream(
    payload: ChatRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> StreamingResponse:
    def event_stream():
        try:
            for item in rag_service.stream_chat_with_materials(
                db,
                user_id=current_user.id,
                subject_id=payload.subject_id,
                message=payload.message,
                answer_mode=payload.answer_mode,
                conversation_id=payload.conversation_id,
                document_ids=payload.document_ids,
            ):
                event_name = item["event"]
                data_json = json.dumps(item["data"])
                yield f"event: {event_name}\ndata: {data_json}\n\n"
        except AppException as exc:
            err_json = json.dumps({"code": exc.code, "message": exc.message})
            yield f"event: error\ndata: {err_json}\n\n"
        except Exception:
            logger.exception("Unexpected error during RAG stream")
            err_json = json.dumps(
                {"code": "STREAM_ERROR", "message": "An unexpected streaming error occurred."}
            )
            yield f"event: error\ndata: {err_json}\n\n"

    return StreamingResponse(event_stream(), media_type="text/event-stream")
