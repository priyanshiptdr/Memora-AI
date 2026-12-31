"""Create Phase 6 topic_performance and study_sessions tables.

Revision ID: 0006_phase6_analytics
Revises: 0005_phase5_flashcards_quizzes
Create Date: 2026-12-11
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0006_phase6_analytics"
down_revision: Union[str, Sequence[str], None] = "0005_phase5_flashcards_quizzes"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "topic_performance",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("subject_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("topic_key", sa.String(length=150), nullable=False),
        sa.Column("topic", sa.String(length=150), nullable=False),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("correct", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("accuracy", sa.Float(), nullable=False, server_default="0"),
        sa.Column("weighted_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("initial_accuracy", sa.Float(), nullable=True),
        sa.Column("previous_accuracy", sa.Float(), nullable=True),
        sa.Column("trend", sa.String(length=20), nullable=False, server_default="stable"),
        sa.Column("classification", sa.String(length=24), nullable=False, server_default="insufficient_data"),
        sa.Column("last_attempted", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["subject_id"], ["subjects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "subject_id", "topic_key", name="uq_topic_perf_user_sub_topic"),
    )
    op.create_index("ix_topic_perf_user_id", "topic_performance", ["user_id"], unique=False)
    op.create_index("ix_topic_perf_subject_id", "topic_performance", ["subject_id"], unique=False)
    op.create_index(
        "ix_topic_perf_user_classification", "topic_performance", ["user_id", "classification"], unique=False
    )

    op.create_table(
        "study_sessions",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("subject_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("activity_type", sa.String(length=30), nullable=False),
        sa.Column("topic_key", sa.String(length=150), nullable=True),
        sa.Column("attempts_delta", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("correct_delta", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("duration_seconds", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("metadata_json", sa.JSON(), nullable=False, server_default=sa.text("'{}'::json")),
        sa.Column("occurred_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["subject_id"], ["subjects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_study_sessions_user_id", "study_sessions", ["user_id"], unique=False)
    op.create_index("ix_study_sessions_subject_id", "study_sessions", ["subject_id"], unique=False)
    op.create_index("ix_study_sessions_occurred_at", "study_sessions", ["occurred_at"], unique=False)
    op.create_index(
        "ix_study_sessions_user_occurred", "study_sessions", ["user_id", "occurred_at"], unique=False
    )


def downgrade() -> None:
    op.drop_index("ix_study_sessions_user_occurred", table_name="study_sessions")
    op.drop_index("ix_study_sessions_occurred_at", table_name="study_sessions")
    op.drop_index("ix_study_sessions_subject_id", table_name="study_sessions")
    op.drop_index("ix_study_sessions_user_id", table_name="study_sessions")
    op.drop_table("study_sessions")

    op.drop_index("ix_topic_perf_user_classification", table_name="topic_performance")
    op.drop_index("ix_topic_perf_subject_id", table_name="topic_performance")
    op.drop_index("ix_topic_perf_user_id", table_name="topic_performance")
    op.drop_table("topic_performance")
