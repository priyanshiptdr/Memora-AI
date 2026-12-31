"""Thin routes for Phase 8A AI Knowledge Graph generation and retrieval."""

import uuid

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_current_user
from app.core.database import get_db
from app.models.user import User
from app.schemas.auth import MessageResponse
from app.schemas.knowledge_graph import GraphGenerateRequest, KnowledgeGraphResponse
from app.services import knowledge_graph_service

router = APIRouter(prefix="/knowledge-graph", tags=["8A · Knowledge Graph"])


@router.post("/generate", response_model=KnowledgeGraphResponse)
def generate_graph(
    payload: GraphGenerateRequest,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> KnowledgeGraphResponse:
    return knowledge_graph_service.generate_knowledge_graph(
        db,
        current_user.id,
        subject_id=payload.subject_id,
        unit_id=payload.unit_id,
    )


@router.get("", response_model=KnowledgeGraphResponse)
def get_graph(
    subject_id: uuid.UUID = Query(...),
    unit_id: uuid.UUID | None = Query(default=None),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> KnowledgeGraphResponse:
    return knowledge_graph_service.get_knowledge_graph(
        db,
        current_user.id,
        subject_id=subject_id,
        unit_id=unit_id,
    )


@router.delete("", response_model=MessageResponse)
def clear_graph(
    subject_id: uuid.UUID = Query(...),
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
) -> MessageResponse:
    knowledge_graph_service.delete_knowledge_graph(
        db, current_user.id, subject_id=subject_id
    )
    return MessageResponse(message="Knowledge graph cleared.")
