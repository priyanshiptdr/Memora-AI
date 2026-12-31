"""ORM models for Phase 8D Smart Syllabus Gap Detector."""

import uuid
from datetime import datetime, timezone

from sqlalchemy import DateTime, Float, ForeignKey, Integer, JSON, String, Text, Uuid
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.core.database import Base


def _utcnow() -> datetime:
    return datetime.now(timezone.utc)


class SyllabusDocument(Base):
    """Uploaded or pasted syllabus source for a subject."""

    __tablename__ = "syllabus_documents"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    title: Mapped[str] = mapped_column(String(255), nullable=False)
    source_type: Mapped[str] = mapped_column(String(24), nullable=False, default="text")
    raw_text: Mapped[str] = mapped_column(Text, nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow
    )

    topics: Mapped[list["SyllabusTopic"]] = relationship(
        "SyllabusTopic",
        back_populates="syllabus",
        cascade="all, delete-orphan",
        order_by="SyllabusTopic.topic_order",
    )


class SyllabusTopic(Base):
    """Structured syllabus topic extracted from a SyllabusDocument."""

    __tablename__ = "syllabus_topics"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    syllabus_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("syllabus_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    topic_order: Mapped[int] = mapped_column(Integer, nullable=False, default=1)
    topic_name: Mapped[str] = mapped_column(String(200), nullable=False)
    normalized_topic: Mapped[str] = mapped_column(String(200), nullable=False)
    unit_label: Mapped[str | None] = mapped_column(String(120), nullable=True)
    keywords: Mapped[list[str]] = mapped_column(JSON, nullable=False, default=list)

    syllabus: Mapped[SyllabusDocument] = relationship("SyllabusDocument", back_populates="topics")
    coverage: Mapped["TopicCoverage | None"] = relationship(
        "TopicCoverage",
        back_populates="topic",
        uselist=False,
        cascade="all, delete-orphan",
    )


class TopicCoverage(Base):
    """Computed coverage classification and real evidence chunks for a SyllabusTopic."""

    __tablename__ = "topic_coverage"

    id: Mapped[uuid.UUID] = mapped_column(Uuid(as_uuid=True), primary_key=True, default=uuid.uuid4)
    topic_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("syllabus_topics.id", ondelete="CASCADE"),
        nullable=False,
        unique=True,
    )
    syllabus_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True),
        ForeignKey("syllabus_documents.id", ondelete="CASCADE"),
        nullable=False,
        index=True,
    )
    user_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("users.id", ondelete="CASCADE"), nullable=False, index=True
    )
    subject_id: Mapped[uuid.UUID] = mapped_column(
        Uuid(as_uuid=True), ForeignKey("subjects.id", ondelete="CASCADE"), nullable=False, index=True
    )
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="Missing"
    )  # Covered | Partially covered | Missing
    similarity_score: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    verification_method: Mapped[str] = mapped_column(
        String(48), nullable=False, default="embedding_similarity"
    )
    verification_reason: Mapped[str] = mapped_column(Text, nullable=False, default="")
    evidence_chunks: Mapped[list[dict]] = mapped_column(JSON, nullable=False, default=list)
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=_utcnow, onupdate=_utcnow
    )

    topic: Mapped[SyllabusTopic] = relationship("SyllabusTopic", back_populates="coverage")
