"""ORM models for Phase 8C AI Answer Evaluator."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class AnswerSubmission(Base):
    """Typed or OCR-extracted handwritten student answer submitted for AI evaluation."""

    __tablename__ = "answer_submissions"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    unit_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("units.id", ondelete="SET NULL"), nullable=True
    )
    question_id: Mapped[uuid.UUID | None] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("questions.id", ondelete="SET NULL"), nullable=True
    )
    question_text: Mapped[str] = mapped_column(Text, nullable=False)
    submission_type: Mapped[str] = mapped_column(
        String(24), nullable=False, default="typed"
    )  # typed | handwritten
    original_image_name: Mapped[str | None] = mapped_column(String(255), nullable=True)
    extracted_ocr_text: Mapped[str | None] = mapped_column(Text, nullable=True)
    final_answer_text: Mapped[str] = mapped_column(Text, nullable=False)
    max_marks: Mapped[int] = mapped_column(Integer, nullable=False, default=7)
    rubric_criteria: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    evaluation: Mapped["AnswerEvaluation | None"] = relationship(
        "AnswerEvaluation",
        back_populates="submission",
        uselist=False,
        cascade="all, delete-orphan",
    )


class AnswerEvaluation(Base):
    """Grounded rubric evaluation result produced for an AnswerSubmission."""

    __tablename__ = "answer_evaluations"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    submission_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("answer_submissions.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    total_marks_awarded: Mapped[float] = mapped_column(Float, nullable=False)
    max_marks: Mapped[int] = mapped_column(Integer, nullable=False)
    percentage: Mapped[float] = mapped_column(Float, nullable=False)
    ai_estimate_label: Mapped[str] = mapped_column(
        String(120), nullable=False, default="AI estimate (not an official grade)"
    )
    criterion_scores: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    missing_points: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    factual_issues: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    suggestions: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)
    model_answer: Mapped[str] = mapped_column(Text, nullable=False)
    reasoning: Mapped[str] = mapped_column(Text, nullable=False)
    sources: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    submission: Mapped[AnswerSubmission] = relationship(
        "AnswerSubmission", back_populates="evaluation"
    )
