"""Flashcard CRUD, document auto-generation, and simplified SM-2 spaced repetition."""

import uuid
from dataclasses import dataclass
from datetime import datetime, timedelta, timezone

from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.exceptions import NotFoundError
from app.models.flashcard_quiz import Flashcard
from app.schemas.flashcard_quiz import (
    FlashcardCreate,
    FlashcardGenerateRequest,
    FlashcardRating,
    FlashcardResponse,
    FlashcardStatus,
    FlashcardUpdate,
    GeneratedFlashcardsBatchLLM,
    PaginatedFlashcardsResponse,
)
from app.services import analytics_service, gemini_service
from app.services.scope_service import build_generation_context, load_scoped_chunks
from app.services.subject_service import get_owned_subject
from app.services.unit_service import get_owned_unit

SM2_QUALITY_MAP: dict[FlashcardRating, int] = {
    "Hard": 2,
    "Medium": 4,
    "Easy": 5,
}


@dataclass(frozen=True)
class SM2Result:
    ease_factor: float
    interval_days: int
    repetitions: int
    due_date: datetime
    status: FlashcardStatus


def _as_utc(dt: datetime) -> datetime:
    return dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)


def compute_sm2_next(
    *,
    ease_factor: float,
    interval_days: int,
    repetitions: int,
    rating: FlashcardRating,
    now: datetime | None = None,
) -> SM2Result:
    """Pure simplified SM-2 calculation mapping Hard=2, Medium=4, Easy=5."""
    ref_now = _as_utc(now or datetime.now(timezone.utc))
    quality = SM2_QUALITY_MAP[rating]

    new_ef = ease_factor + (0.1 - (5 - quality) * (0.08 + (5 - quality) * 0.02))
    new_ef = round(max(1.3, new_ef), 4)

    if quality < 3:
        new_reps = 0
        new_interval = 1
        new_status: FlashcardStatus = "learning"
    else:
        if repetitions == 0:
            new_interval = 1
        elif repetitions == 1:
            new_interval = 6
        else:
            new_interval = max(1, round(interval_days * new_ef))
        new_reps = repetitions + 1
        new_status = "mastered" if (rating == "Easy" and new_reps >= 3 and new_interval >= 14) else "learning"

    return SM2Result(
        ease_factor=new_ef,
        interval_days=new_interval,
        repetitions=new_reps,
        due_date=ref_now + timedelta(days=new_interval),
        status=new_status,
    )


def get_owned_flashcard(db: Session, user_id: uuid.UUID, card_id: uuid.UUID) -> Flashcard:
    row = db.scalar(
        select(Flashcard).where(Flashcard.id == card_id, Flashcard.user_id == user_id)
    )
    if row is None:
        raise NotFoundError("Flashcard not found.")
    return row


def list_flashcards(
    db: Session,
    user_id: uuid.UUID,
    *,
    subject_id: uuid.UUID | None = None,
    due_only: bool = False,
    favorites_only: bool = False,
    status: str | None = None,
    search: str | None = None,
    page: int = 1,
    page_size: int = 20,
) -> PaginatedFlashcardsResponse:
    now = datetime.now(timezone.utc)
    filters = [Flashcard.user_id == user_id]
    if subject_id is not None:
        get_owned_subject(db, user_id, subject_id)
        filters.append(Flashcard.subject_id == subject_id)

    due_filters = [*filters, Flashcard.due_date <= now]
    due_count = db.scalar(select(func.count(Flashcard.id)).where(*due_filters)) or 0

    if due_only:
        filters.append(Flashcard.due_date <= now)
    if favorites_only:
        filters.append(Flashcard.is_favorite.is_(True))
    if status and status.strip():
        filters.append(Flashcard.status == status.strip())
    if search and search.strip():
        pattern = f"%{search.strip()}%"
        filters.append(
            Flashcard.front.ilike(pattern)
            | Flashcard.back.ilike(pattern)
            | Flashcard.topic.ilike(pattern)
        )

    total = db.scalar(select(func.count(Flashcard.id)).where(*filters)) or 0
    rows = list(
        db.scalars(
            select(Flashcard)
            .where(*filters)
            .order_by(Flashcard.due_date.asc(), Flashcard.created_at.desc())
            .offset((page - 1) * page_size)
            .limit(page_size)
        )
    )

    return PaginatedFlashcardsResponse(
        items=[FlashcardResponse.model_validate(r) for r in rows],
        total=int(total),
        due_count=int(due_count),
        page=page,
        page_size=page_size,
    )


def create_flashcard(
    db: Session, user_id: uuid.UUID, payload: FlashcardCreate
) -> FlashcardResponse:
    get_owned_subject(db, user_id, payload.subject_id)
    if payload.unit_id is not None:
        get_owned_unit(db, user_id, payload.subject_id, payload.unit_id)

    _, clean_topic = analytics_service.normalize_topic_name(payload.topic)
    card = Flashcard(
        user_id=user_id,
        subject_id=payload.subject_id,
        unit_id=payload.unit_id,
        document_id=payload.document_id,
        front=payload.front,
        back=payload.back,
        topic=clean_topic,
        due_date=datetime.now(timezone.utc),
    )
    db.add(card)
    db.commit()
    db.refresh(card)
    return FlashcardResponse.model_validate(card)


def generate_flashcards(
    db: Session, user_id: uuid.UUID, payload: FlashcardGenerateRequest
) -> list[FlashcardResponse]:
    """Auto-generate flashcards grounded in Phase 4 scoped document chunks."""
    gemini_service.check_user_ai_rate_limit(user_id)
    scoped = load_scoped_chunks(
        db,
        user_id=user_id,
        subject_id=payload.subject_id,
        unit_id=payload.unit_id,
        document_id=payload.document_id,
    )
    context_text, _ = build_generation_context(scoped.chunks, user_id=user_id)

    prompt = (
        f"Subject: {scoped.subject_name}\n"
        f"Count: Generate exactly {payload.count} concise, high-retention study flashcards.\n"
        + (f"Focus Topic: {payload.focus_topic.strip()}\n" if payload.focus_topic else "")
        + "\nRules: Each card must have a clear 'front' question/term, a concise accurate 'back' answer, and a 'topic'.\n"
        + f"Study Material:\n{context_text}"
    )

    generated = gemini_service.generate_json_validated(
        prompt,
        GeneratedFlashcardsBatchLLM,
        system_instruction="You are Memora AI Flashcard Generator. Return valid JSON matching the schema.",
        user_id=None,
    )

    now = datetime.now(timezone.utc)
    cards: list[Flashcard] = []
    for item in generated.flashcards[: payload.count]:
        card = Flashcard(
            user_id=user_id,
            subject_id=payload.subject_id,
            unit_id=payload.unit_id,
            document_id=payload.document_id,
            front=item.front.strip(),
            back=item.back.strip(),
            topic=item.topic.strip(),
            due_date=now,
            source_chunk_ids=scoped.source_chunk_ids,
        )
        db.add(card)
        cards.append(card)

    db.commit()
    for card in cards:
        db.refresh(card)
    return [FlashcardResponse.model_validate(c) for c in cards]


def update_flashcard(
    db: Session, user_id: uuid.UUID, card_id: uuid.UUID, payload: FlashcardUpdate
) -> FlashcardResponse:
    card = get_owned_flashcard(db, user_id, card_id)
    if payload.front is not None:
        card.front = payload.front.strip()
    if payload.back is not None:
        card.back = payload.back.strip()
    if payload.topic is not None:
        card.topic = payload.topic.strip()
    if payload.is_favorite is not None:
        card.is_favorite = payload.is_favorite
    if payload.status is not None:
        card.status = payload.status
    db.commit()
    db.refresh(card)
    return FlashcardResponse.model_validate(card)


def review_flashcard(
    db: Session, user_id: uuid.UUID, card_id: uuid.UUID, rating: FlashcardRating
) -> FlashcardResponse:
    """Apply simplified SM-2 spacing rules to an owned flashcard."""
    card = get_owned_flashcard(db, user_id, card_id)
    next_state = compute_sm2_next(
        ease_factor=card.ease_factor,
        interval_days=card.interval_days,
        repetitions=card.repetitions,
        rating=rating,
    )
    card.ease_factor = next_state.ease_factor
    card.interval_days = next_state.interval_days
    card.repetitions = next_state.repetitions
    card.due_date = next_state.due_date
    card.status = next_state.status

    correct_delta = 0 if rating == "Hard" else 1
    analytics_service.record_topic_event(
        db,
        user_id=user_id,
        subject_id=card.subject_id,
        topic=card.topic,
        attempts_delta=1,
        correct_delta=correct_delta,
    )
    analytics_service.log_study_session(
        db,
        user_id=user_id,
        subject_id=card.subject_id,
        activity_type="flashcard_review",
        topic=card.topic,
        attempts_delta=1,
        correct_delta=correct_delta,
        metadata_json={"card_id": str(card.id), "rating": rating},
    )

    db.commit()
    db.refresh(card)
    return FlashcardResponse.model_validate(card)


def delete_flashcard(db: Session, user_id: uuid.UUID, card_id: uuid.UUID) -> None:
    card = get_owned_flashcard(db, user_id, card_id)
    db.delete(card)
    db.commit()
