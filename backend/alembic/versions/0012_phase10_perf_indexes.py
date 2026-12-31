"""Phase 10: Composite performance indexes for hot multi-tenant queries."""

from collections.abc import Sequence

from alembic import op

revision: str = "0012_phase10_perf_indexes"
down_revision: str | None = "0011_phase8d_syllabus_gap"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_index(
        "ix_documents_user_sub_status",
        "documents",
        ["user_id", "subject_id", "status"],
    )
    op.create_index(
        "ix_doc_chunks_user_sub_doc",
        "document_chunks",
        ["user_id", "subject_id", "document_id"],
    )
    op.create_index(
        "ix_quiz_attempts_user_status_sub",
        "quiz_attempts",
        ["user_id", "status", "submitted_at"],
    )
    op.create_index(
        "ix_rev_sched_user_status_date",
        "revision_schedule",
        ["user_id", "status", "scheduled_date"],
    )


def downgrade() -> None:
    op.drop_index("ix_rev_sched_user_status_date", table_name="revision_schedule")
    op.drop_index("ix_quiz_attempts_user_status_sub", table_name="quiz_attempts")
    op.drop_index("ix_doc_chunks_user_sub_doc", table_name="document_chunks")
    op.drop_index("ix_documents_user_sub_status", table_name="documents")
