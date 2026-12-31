"""Phase 8B: Adaptive learning paths table."""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0009_phase8b_learning_paths"
down_revision: str | None = "0008_phase8a_knowledge_graph"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.create_table(
        "learning_paths",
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
        sa.Column("topic_key", sa.String(length=150), nullable=False),
        sa.Column("topic_name", sa.String(length=160), nullable=False),
        sa.Column("step_order", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="recommended"),
        sa.Column("mastery_score", sa.Float(), nullable=False, server_default="0"),
        sa.Column("attempts", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("prerequisite_topics", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column("is_unlocked", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("recommended_difficulty", sa.String(length=16), nullable=False, server_default="easy"),
        sa.Column("why_explanation", sa.Text(), nullable=False),
        sa.Column("resources", sa.JSON(), nullable=False, server_default="[]"),
        sa.Column(
            "created_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.Column(
            "updated_at",
            sa.DateTime(timezone=True),
            nullable=False,
            server_default=sa.func.now(),
        ),
        sa.UniqueConstraint("user_id", "subject_id", "topic_key", name="uq_lp_user_sub_topic"),
    )
    op.create_index("ix_learning_paths_user_id", "learning_paths", ["user_id"])
    op.create_index("ix_learning_paths_subject_id", "learning_paths", ["subject_id"])
    op.create_index("ix_learning_paths_unit_id", "learning_paths", ["unit_id"])


def downgrade() -> None:
    op.drop_index("ix_learning_paths_unit_id", table_name="learning_paths")
    op.drop_index("ix_learning_paths_subject_id", table_name="learning_paths")
    op.drop_index("ix_learning_paths_user_id", table_name="learning_paths")
    op.drop_table("learning_paths")
