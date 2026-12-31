"""Phase 8C: Answer submissions and AI evaluations tables."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010_phase8c_answer_evaluator"
down_revision: str | None = "0009_phase8b_learning_paths"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "answer_submissions",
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
        sa.Column(
            "unit_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("units.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column(
            "question_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("questions.id", ondelete="SET NULL"),
            nullable=True,
        ),
        sa.Column("question_text", sa.Text(), nullable=False),
        sa.Column("submission_type", sa.String(length=24), nullable=False, server_default="typed"),
        sa.Column("original_image_name", sa.String(length=255), nullable=True),
        sa.Column("extracted_ocr_text", sa.Text(), nullable=True),
        sa.Column("final_answer_text", sa.Text(), nullable=False),
        sa.Column("max_marks", sa.Integer(), nullable=False, server_default="7"),
        sa.Column("rubric_criteria", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_answer_submissions_user_id", "answer_submissions", ["user_id"])
    op.create_index("ix_answer_submissions_subject_id", "answer_submissions", ["subject_id"])

    op.create_table(
        "answer_evaluations",
        sa.Column("id", sa.Uuid(as_uuid=True), primary_key=True, nullable=False),
        sa.Column(
            "submission_id",
            sa.Uuid(as_uuid=True),
            sa.ForeignKey("answer_submissions.id", ondelete="CASCADE"),
            nullable=False,
            unique=True,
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
        sa.Column("total_marks_awarded", sa.Float(), nullable=False),
        sa.Column("max_marks", sa.Integer(), nullable=False),
        sa.Column("percentage", sa.Float(), nullable=False),
        sa.Column(
            "ai_estimate_label",
            sa.String(length=120),
            nullable=False,
            server_default="AI estimate (not an official grade)",
        ),
        sa.Column("criterion_scores", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("missing_points", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("factual_issues", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("suggestions", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("model_answer", sa.Text(), nullable=False),
        sa.Column("reasoning", sa.Text(), nullable=False),
        sa.Column("sources", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
    )
    op.create_index("ix_answer_evaluations_user_id", "answer_evaluations", ["user_id"])
    op.create_index("ix_answer_evaluations_subject_id", "answer_evaluations", ["subject_id"])


def downgrade() -> None:
    op.drop_index("ix_answer_evaluations_subject_id", table_name="answer_evaluations")
    op.drop_index("ix_answer_evaluations_user_id", table_name="answer_evaluations")
    op.drop_table("answer_evaluations")
    op.drop_index("ix_answer_submissions_subject_id", table_name="answer_submissions")
    op.drop_index("ix_answer_submissions_user_id", table_name="answer_submissions")
    op.drop_table("answer_submissions")
