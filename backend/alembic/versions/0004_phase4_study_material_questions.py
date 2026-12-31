"""Create Phase 4 summaries and questions tables.

Revision ID: 0004_phase4_study_material
Revises: 0003_phase3_rag_chat
Create Date: 2026-12-11
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0004_phase4_study_material"
down_revision: Union[str, Sequence[str], None] = "0003_phase3_rag_chat"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "summaries",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("subject_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("unit_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("document_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("material_type", sa.String(length=40), nullable=False),
        sa.Column("difficulty", sa.String(length=20), nullable=False, server_default="Medium"),
        sa.Column("answer_length", sa.String(length=20), nullable=False, server_default="medium"),
        sa.Column("content_markdown", sa.Text(), nullable=False),
        sa.Column("structured_payload", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("source_chunk_ids", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("sources", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["subject_id"], ["subjects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["unit_id"], ["units.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_summaries_user_id", "summaries", ["user_id"], unique=False)
    op.create_index("ix_summaries_subject_id", "summaries", ["subject_id"], unique=False)
    op.create_index("ix_summaries_unit_id", "summaries", ["unit_id"], unique=False)
    op.create_index("ix_summaries_document_id", "summaries", ["document_id"], unique=False)
    op.create_index("ix_summaries_user_subject", "summaries", ["user_id", "subject_id"], unique=False)

    op.create_table(
        "questions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("subject_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("unit_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("document_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("question_type", sa.String(length=30), nullable=False),
        sa.Column("difficulty", sa.String(length=20), nullable=False, server_default="Medium"),
        sa.Column("marks", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("topic", sa.String(length=150), nullable=False),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("options", sa.JSON(), nullable=True),
        sa.Column("correct_answer", sa.Text(), nullable=False),
        sa.Column("explanation", sa.Text(), nullable=False),
        sa.Column("source_chunk_ids", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("sources", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["document_id"], ["documents.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["subject_id"], ["subjects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["unit_id"], ["units.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_questions_user_id", "questions", ["user_id"], unique=False)
    op.create_index("ix_questions_subject_id", "questions", ["subject_id"], unique=False)
    op.create_index("ix_questions_unit_id", "questions", ["unit_id"], unique=False)
    op.create_index("ix_questions_document_id", "questions", ["document_id"], unique=False)
    op.create_index("ix_questions_user_subject", "questions", ["user_id", "subject_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_questions_user_subject", table_name="questions")
    op.drop_index("ix_questions_document_id", table_name="questions")
    op.drop_index("ix_questions_unit_id", table_name="questions")
    op.drop_index("ix_questions_subject_id", table_name="questions")
    op.drop_index("ix_questions_user_id", table_name="questions")
    op.drop_table("questions")

    op.drop_index("ix_summaries_user_subject", table_name="summaries")
    op.drop_index("ix_summaries_document_id", table_name="summaries")
    op.drop_index("ix_summaries_unit_id", table_name="summaries")
    op.drop_index("ix_summaries_subject_id", table_name="summaries")
    op.drop_index("ix_summaries_user_id", table_name="summaries")
    op.drop_table("summaries")
