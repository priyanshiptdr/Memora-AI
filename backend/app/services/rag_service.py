"""RAG retrieval, conversation management, and grounded Gemini chat service."""

import math
import uuid
from collections.abc import Iterator
from dataclasses import dataclass
from typing import Any

from sqlalchemy import Float, func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import NotFoundError, ValidationAppError
from app.core.logging import get_logger
from app.models.document import Document
from app.models.rag import AIConversation, ChatMessage, DocumentChunk, DocumentEmbedding
from app.schemas.rag import (
    AIConversationDetailResponse,
    AIConversationResponse,
    AnswerMode,
    ChatMessageResponse,
    ChatTurnResponse,
    PaginatedConversationsResponse,
    SourceReference,
)
from app.services import embedding_service, gemini_service
from app.services.subject_service import get_owned_subject

logger = get_logger("rag_service")

INSUFFICIENT_INFO_ANSWER = (
    "Not enough information in your material to answer this question. "
    "Try uploading or selecting relevant documents for this subject."
)

_MODE_INSTRUCTIONS: dict[AnswerMode, str] = {
    "simple_english": (
        "Explain clearly in simple, easy-to-understand English using short paragraphs and bullet points."
    ),
    "hinglish": (
        "Answer in natural Hinglish (conversational Hindi and English mixed in Roman/Latin script), "
        "keeping technical terms accurate and easy to remember."
    ),
    "exam_3_marks": (
        "Write an exam-oriented 3-mark answer: start with a crisp 1-2 line definition, followed by 3 concise bullet points."
    ),
    "exam_5_marks": (
        "Write a structured exam-oriented 5-mark answer: include Definition, Core Explanation with 4-5 key points, and a brief Example."
    ),
    "exam_7_marks": (
        "Write a comprehensive exam-oriented 7-mark answer: include Introduction, Structured Headings, Detailed Explanation/Steps, Example, and Conclusion."
    ),
}


@dataclass(frozen=True)
class RetrievedChunk:
    chunk_id: uuid.UUID
    document_id: uuid.UUID
    document_name: str
    page_number: int
    chunk_index: int
    content: str
    similarity: float


def _cosine_similarity(a: list[float], b: list[float]) -> float:
    if not a or not b or len(a) != len(b):
        return 0.0
    dot = sum(x * y for x, y in zip(a, b))
    norm_a = math.sqrt(sum(x * x for x in a))
    norm_b = math.sqrt(sum(y * y for y in b))
    if norm_a <= 1e-12 or norm_b <= 1e-12:
        return 0.0
    return float(dot / (norm_a * norm_b))


def get_owned_conversation(
    db: Session, user_id: uuid.UUID, conversation_id: uuid.UUID
) -> AIConversation:
    """Return an AIConversation owned by user_id or raise NotFoundError."""
    conv = db.scalar(
        select(AIConversation).where(
            AIConversation.id == conversation_id,
            AIConversation.user_id == user_id,
        )
    )
    if conv is None:
        raise NotFoundError("Conversation not found.")
    return conv


def list_conversations(
    db: Session,
    user_id: uuid.UUID,
    *,
    subject_id: uuid.UUID | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedConversationsResponse:
    """List paginated RAG conversations belonging to user_id."""
    filters = [AIConversation.user_id == user_id]
    if subject_id is not None:
        get_owned_subject(db, user_id, subject_id)
        filters.append(AIConversation.subject_id == subject_id)

    total = db.scalar(select(func.count(AIConversation.id)).where(*filters)) or 0
    rows = list(
        db.scalars(
            select(AIConversation)
            .where(*filters)
            .order_by(AIConversation.updated_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )

    items = [
        AIConversationResponse(
            id=row.id,
            user_id=row.user_id,
            subject_id=row.subject_id,
            title=row.title,
            answer_mode=row.answer_mode,  # type: ignore[arg-type]
            selected_document_ids=[uuid.UUID(d) for d in (row.selected_document_ids or [])],
            created_at=row.created_at,
            updated_at=row.updated_at,
        )
        for row in rows
    ]
    return PaginatedConversationsResponse(
        items=items, total=int(total), page=page, page_size=page_size
    )


def get_conversation_detail(
    db: Session, user_id: uuid.UUID, conversation_id: uuid.UUID
) -> AIConversationDetailResponse:
    """Return an owned conversation and its ordered message history."""
    conv = get_owned_conversation(db, user_id, conversation_id)
    messages = list(
        db.scalars(
            select(ChatMessage)
            .where(
                ChatMessage.conversation_id == conv.id,
                ChatMessage.user_id == user_id,
            )
            .order_by(ChatMessage.created_at.asc())
        )
    )
    return AIConversationDetailResponse(
        conversation=AIConversationResponse(
            id=conv.id,
            user_id=conv.user_id,
            subject_id=conv.subject_id,
            title=conv.title,
            answer_mode=conv.answer_mode,  # type: ignore[arg-type]
            selected_document_ids=[uuid.UUID(d) for d in (conv.selected_document_ids or [])],
            created_at=conv.created_at,
            updated_at=conv.updated_at,
        ),
        messages=[ChatMessageResponse.model_validate(m) for m in messages],
    )


def delete_conversation(
    db: Session, user_id: uuid.UUID, conversation_id: uuid.UUID
) -> None:
    """Delete an owned conversation and its messages."""
    conv = get_owned_conversation(db, user_id, conversation_id)
    db.delete(conv)
    db.commit()


def _validate_selected_documents(
    db: Session,
    user_id: uuid.UUID,
    subject_id: uuid.UUID,
    document_ids: list[uuid.UUID],
) -> list[uuid.UUID]:
    if not document_ids:
        return []
    unique_ids = list(dict.fromkeys(document_ids))
    rows = list(
        db.scalars(
            select(Document.id).where(
                Document.id.in_(unique_ids),
                Document.user_id == user_id,
                Document.subject_id == subject_id,
            )
        )
    )
    if len(rows) != len(unique_ids):
        raise ValidationAppError(
            "One or more selected documents do not belong to this subject."
        )
    return unique_ids


def _condense_followup_query(
    history: list[ChatMessage],
    question: str,
    user_id: uuid.UUID,
) -> str:
    """Condense a follow-up question into a standalone search query using recent turns."""
    if not history:
        return question.strip()

    recent = history[-6:]
    transcript = "\n".join(
        f"{msg.role.upper()}: {msg.content[:500]}" for msg in recent
    )
    prompt = (
        "Given the conversation history below and the user's follow-up question, "
        "rewrite the follow-up into a single self-contained search query suitable for vector retrieval. "
        "Return ONLY the rewritten query text, with no quotes or preamble.\n\n"
        f"Conversation:\n{transcript}\n\n"
        f"Follow-up question: {question.strip()}"
    )
    try:
        condensed = gemini_service.generate_text(
            prompt,
            user_id=user_id,
            temperature=0.0,
        )
        return condensed.strip() or question.strip()
    except gemini_service.GeminiNotConfiguredError:
        raise
    except Exception as exc:
        logger.warning("Follow-up condensation fallback (%s)", type(exc).__name__)
        return question.strip()


def retrieve_relevant_chunks(
    db: Session,
    *,
    user_id: uuid.UUID,
    subject_id: uuid.UUID,
    query_text: str,
    document_ids: list[uuid.UUID] | None = None,
    top_k: int | None = None,
) -> list[RetrievedChunk]:
    """Embed query_text and return top-k chunks strictly filtered by user_id and subject_id."""
    settings = get_settings()
    k = top_k or settings.RAG_TOP_K
    query_vec = embedding_service.embed_query(query_text)

    filters: list[Any] = [
        DocumentEmbedding.user_id == user_id,
        DocumentEmbedding.subject_id == subject_id,
        DocumentChunk.user_id == user_id,
        DocumentChunk.subject_id == subject_id,
        Document.user_id == user_id,
        Document.subject_id == subject_id,
        Document.status == "Processed",
    ]
    if document_ids:
        filters.append(DocumentEmbedding.document_id.in_(document_ids))

    dialect_name = db.bind.dialect.name if db.bind is not None else "sqlite"

    if dialect_name == "postgresql":
        distance_expr = DocumentEmbedding.embedding.op("<=>", return_type=Float)(query_vec)
        stmt = (
            select(
                DocumentChunk.id,
                DocumentChunk.document_id,
                Document.original_name,
                DocumentChunk.page_number,
                DocumentChunk.chunk_index,
                DocumentChunk.content,
                (1.0 - distance_expr).label("similarity"),
            )
            .join(DocumentChunk, DocumentEmbedding.chunk_id == DocumentChunk.id)
            .join(Document, DocumentChunk.document_id == Document.id)
            .where(*filters)
            .order_by(distance_expr.asc())
            .limit(k)
        )
        rows = db.execute(stmt).all()
        return [
            RetrievedChunk(
                chunk_id=r.id,
                document_id=r.document_id,
                document_name=r.original_name,
                page_number=int(r.page_number),
                chunk_index=int(r.chunk_index),
                content=r.content,
                similarity=max(0.0, min(1.0, float(r.similarity))),
            )
            for r in rows
        ]

    # Dialect fallback (e.g. SQLite in-memory test runs)
    stmt = (
        select(
            DocumentChunk.id,
            DocumentChunk.document_id,
            Document.original_name,
            DocumentChunk.page_number,
            DocumentChunk.chunk_index,
            DocumentChunk.content,
            DocumentEmbedding.embedding,
        )
        .join(DocumentChunk, DocumentEmbedding.chunk_id == DocumentChunk.id)
        .join(Document, DocumentChunk.document_id == Document.id)
        .where(*filters)
    )
    rows = db.execute(stmt).all()
    scored = [
        RetrievedChunk(
            chunk_id=r.id,
            document_id=r.document_id,
            document_name=r.original_name,
            page_number=int(r.page_number),
            chunk_index=int(r.chunk_index),
            content=r.content,
            similarity=_cosine_similarity(query_vec, list(r.embedding)),
        )
        for r in rows
    ]
    scored.sort(key=lambda item: item.similarity, reverse=True)
    return scored[:k]


def _build_sources(chunks: list[RetrievedChunk]) -> list[SourceReference]:
    return [
        SourceReference(
            document_id=c.document_id,
            document_name=c.document_name,
            page_number=c.page_number,
            chunk_id=c.chunk_id,
            chunk_index=c.chunk_index,
            similarity=round(c.similarity, 4),
            excerpt=c.content[:220].strip() + ("..." if len(c.content) > 220 else ""),
        )
        for c in chunks
    ]


def _build_grounded_prompt(
    *,
    subject_name: str,
    question: str,
    answer_mode: AnswerMode,
    history: list[ChatMessage],
    chunks: list[RetrievedChunk],
) -> tuple[str, str]:
    system_instruction = (
        "You are Memora AI Tutor. Answer the student's question strictly using ONLY the provided "
        "study material excerpts. Never use outside knowledge to fill missing facts. "
        "If the excerpts do not contain enough information, state clearly that the material is insufficient. "
        f"{_MODE_INSTRUCTIONS[answer_mode]}"
    )

    context_blocks = "\n\n".join(
        f"[Source {idx + 1} | Document: {c.document_name} | Page: {c.page_number}]\n{c.content}"
        for idx, c in enumerate(chunks)
    )
    recent_history = "\n".join(
        f"{m.role.capitalize()}: {m.content[:400]}" for m in history[-4:]
    )

    prompt = (
        f"Subject: {subject_name}\n"
        f"Answer Mode: {answer_mode}\n\n"
        + (f"Recent Conversation:\n{recent_history}\n\n" if recent_history else "")
        + f"Retrieved Study Material:\n{context_blocks}\n\n"
        + f"Student Question: {question.strip()}\n\n"
        + "Provide a clear, well-structured answer grounded strictly in the retrieved study material above."
    )
    return system_instruction, prompt


def _prepare_rag_context(
    db: Session,
    *,
    user_id: uuid.UUID,
    subject_id: uuid.UUID,
    question: str,
    answer_mode: AnswerMode,
    conversation_id: uuid.UUID | None,
    document_ids: list[uuid.UUID],
):
    subject = get_owned_subject(db, user_id, subject_id)
    valid_doc_ids = _validate_selected_documents(db, user_id, subject_id, document_ids)

    if conversation_id is not None:
        conv = get_owned_conversation(db, user_id, conversation_id)
        if conv.subject_id != subject_id:
            raise ValidationAppError("Conversation belongs to a different subject.")
        history = list(
            db.scalars(
                select(ChatMessage)
                .where(
                    ChatMessage.conversation_id == conv.id,
                    ChatMessage.user_id == user_id,
                )
                .order_by(ChatMessage.created_at.asc())
            )
        )
        conv.answer_mode = answer_mode
        if document_ids:
            conv.selected_document_ids = [str(d) for d in valid_doc_ids]
    else:
        title = question.strip()[:80] + ("..." if len(question.strip()) > 80 else "")
        conv = AIConversation(
            user_id=user_id,
            subject_id=subject_id,
            title=title or "New Study Chat",
            answer_mode=answer_mode,
            selected_document_ids=[str(d) for d in valid_doc_ids] if valid_doc_ids else None,
        )
        db.add(conv)
        db.flush()
        history = []

    standalone_query = _condense_followup_query(history, question, user_id)
    retrieved = retrieve_relevant_chunks(
        db,
        user_id=user_id,
        subject_id=subject_id,
        query_text=standalone_query,
        document_ids=valid_doc_ids or None,
    )

    threshold = get_settings().RAG_SIMILARITY_THRESHOLD
    insufficient = len(retrieved) == 0 or retrieved[0].similarity < threshold

    return subject, conv, history, retrieved, insufficient


def chat_with_materials(
    db: Session,
    *,
    user_id: uuid.UUID,
    subject_id: uuid.UUID,
    message: str,
    answer_mode: AnswerMode = "simple_english",
    conversation_id: uuid.UUID | None = None,
    document_ids: list[uuid.UUID] | None = None,
) -> ChatTurnResponse:
    """Execute a synchronous grounded RAG chat turn and persist history + real sources."""
    subject, conv, history, retrieved, insufficient = _prepare_rag_context(
        db,
        user_id=user_id,
        subject_id=subject_id,
        question=message,
        answer_mode=answer_mode,
        conversation_id=conversation_id,
        document_ids=document_ids or [],
    )

    user_msg = ChatMessage(
        conversation_id=conv.id,
        user_id=user_id,
        role="user",
        content=message.strip(),
        answer_mode=answer_mode,
        insufficient_info=False,
        sources=[],
    )
    db.add(user_msg)

    if insufficient:
        answer_text = INSUFFICIENT_INFO_ANSWER
        sources_list: list[SourceReference] = []
    else:
        system_instruction, prompt = _build_grounded_prompt(
            subject_name=subject.name,
            question=message,
            answer_mode=answer_mode,
            history=history,
            chunks=retrieved,
        )
        answer_text = gemini_service.generate_text(
            prompt,
            system_instruction=system_instruction,
            user_id=user_id,
            temperature=0.2,
        )
        sources_list = _build_sources(retrieved)

    assistant_msg = ChatMessage(
        conversation_id=conv.id,
        user_id=user_id,
        role="assistant",
        content=answer_text,
        answer_mode=answer_mode,
        insufficient_info=insufficient,
        sources=[s.model_dump(mode="json") for s in sources_list],
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(conv)
    db.refresh(user_msg)
    db.refresh(assistant_msg)

    return ChatTurnResponse(
        conversation=AIConversationResponse(
            id=conv.id,
            user_id=conv.user_id,
            subject_id=conv.subject_id,
            title=conv.title,
            answer_mode=conv.answer_mode,  # type: ignore[arg-type]
            selected_document_ids=[uuid.UUID(d) for d in (conv.selected_document_ids or [])],
            created_at=conv.created_at,
            updated_at=conv.updated_at,
        ),
        user_message=ChatMessageResponse.model_validate(user_msg),
        assistant_message=ChatMessageResponse.model_validate(assistant_msg),
    )


def stream_chat_with_materials(
    db: Session,
    *,
    user_id: uuid.UUID,
    subject_id: uuid.UUID,
    message: str,
    answer_mode: AnswerMode = "simple_english",
    conversation_id: uuid.UUID | None = None,
    document_ids: list[uuid.UUID] | None = None,
) -> Iterator[dict[str, Any]]:
    """Stream grounded RAG answer deltas via SSE events and persist messages at completion."""
    subject, conv, history, retrieved, insufficient = _prepare_rag_context(
        db,
        user_id=user_id,
        subject_id=subject_id,
        question=message,
        answer_mode=answer_mode,
        conversation_id=conversation_id,
        document_ids=document_ids or [],
    )

    user_msg = ChatMessage(
        conversation_id=conv.id,
        user_id=user_id,
        role="user",
        content=message.strip(),
        answer_mode=answer_mode,
        insufficient_info=False,
        sources=[],
    )
    db.add(user_msg)
    db.flush()

    sources_list = [] if insufficient else _build_sources(retrieved)
    serialized_sources = [s.model_dump(mode="json") for s in sources_list]

    yield {
        "event": "metadata",
        "data": {
            "conversation_id": str(conv.id),
            "insufficient_info": insufficient,
            "sources": serialized_sources,
        },
    }

    if insufficient:
        full_answer = INSUFFICIENT_INFO_ANSWER
        yield {"event": "delta", "data": {"text": full_answer}}
    else:
        system_instruction, prompt = _build_grounded_prompt(
            subject_name=subject.name,
            question=message,
            answer_mode=answer_mode,
            history=history,
            chunks=retrieved,
        )
        chunks_collected: list[str] = []
        for delta in gemini_service.stream_text(
            prompt,
            system_instruction=system_instruction,
            user_id=user_id,
            temperature=0.2,
        ):
            chunks_collected.append(delta)
            yield {"event": "delta", "data": {"text": delta}}
        full_answer = "".join(chunks_collected).strip() or INSUFFICIENT_INFO_ANSWER

    assistant_msg = ChatMessage(
        conversation_id=conv.id,
        user_id=user_id,
        role="assistant",
        content=full_answer,
        answer_mode=answer_mode,
        insufficient_info=insufficient,
        sources=serialized_sources,
    )
    db.add(assistant_msg)
    db.commit()
    db.refresh(conv)
    db.refresh(user_msg)
    db.refresh(assistant_msg)

    yield {
        "event": "done",
        "data": ChatTurnResponse(
            conversation=AIConversationResponse(
                id=conv.id,
                user_id=conv.user_id,
                subject_id=conv.subject_id,
                title=conv.title,
                answer_mode=conv.answer_mode,  # type: ignore[arg-type]
                selected_document_ids=[uuid.UUID(d) for d in (conv.selected_document_ids or [])],
                created_at=conv.created_at,
                updated_at=conv.updated_at,
            ),
            user_message=ChatMessageResponse.model_validate(user_msg),
            assistant_message=ChatMessageResponse.model_validate(assistant_msg),
        ).model_dump(mode="json"),
    }
