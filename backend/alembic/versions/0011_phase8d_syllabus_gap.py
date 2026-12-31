"""Phase 8D: Syllabus documents, topics, and topic coverage tables."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011_phase8d_syllabus_gap"
down_revision: str | None = "0010_phase8c_answer_evaluator"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "syllabus_documents",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "subject_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("subjects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("title", sa.String(length=255), nullable=False),
        sa.Column("source_type", sa.String(length=24), nullable=False, server_default="text"),
        sa.Column("raw_text", sa.Text(), nullable=False),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_syllabus_documents_user_id", "syllabus_documents", ["user_id"])
    op.create_index("ix_syllabus_documents_subject_id", "syllabus_documents", ["subject_id"])

    op.create_table(
        "syllabus_topics",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "syllabus_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("syllabus_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "subject_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("subjects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("topic_order", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("topic_name", sa.String(length=200), nullable=False),
        sa.Column("normalized_topic", sa.String(length=200), nullable=False),
        sa.Column("unit_label", sa.String(length=120), nullable=True),
        sa.Column("keywords", sa.JSON(), nullable=False, server_default="[]"),
    )
    op.create_index("ix_syllabus_topics_syllabus_id", "syllabus_topics", ["syllabus_id"])
    op.create_index("ix_syllabus_topics_user_id", "syllabus_topics", ["user_id"])
    op.create_index("ix_syllabus_topics_subject_id", "syllabus_topics", ["subject_id"])

    op.create_table(
        "topic_coverage",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "topic_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("syllabus_topics.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
        ),
        sa.Column(
            "syllabus_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("syllabus_documents.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "user_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("users.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column(
            "subject_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("subjects.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="Missing"),
        sa.Column("similarity_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column(
            "verification_method",
            sa.String(length=48),
            nullable=False,
            server_default="embedding_similarity",
        ),
        sa.Column("verification_reason", sa.Text(), nullable=False, server_default=""),
        sa.Column("evidence_chunks", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_topic_coverage_syllabus_id", "topic_coverage", ["syllabus_id"])
    op.create_index("ix_topic_coverage_user_id", "topic_coverage", ["user_id"])
    op.create_index("ix_topic_coverage_subject_id", "topic_coverage", ["subject_id"])


def downgrade() -> None:
    op.drop_index("ix_topic_coverage_subject_id", table_name="topic_coverage")
    op.drop_index("ix_topic_coverage_user_id", table_name="topic_coverage")
    op.drop_index("ix_topic_coverage_syllabus_id", table_name="topic_coverage")
    op.drop_table("topic_coverage")
    op.drop_index("ix_syllabus_topics_subject_id", table_name="syllabus_topics")
    op.drop_index("ix_syllabus_topics_user_id", table_name="syllabus_topics")
    op.drop_index("ix_syllabus_topics_syllabus_id", table_name="syllabus_topics")
    op.drop_table("syllabus_topics")
    op.drop_index("ix_syllabus_documents_subject_id", table_name="syllabus_documents")
    op.drop_index("ix_syllabus_documents_user_id", table_name="syllabus_documents")
    op.drop_table("syllabus_documents")
