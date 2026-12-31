"""Create Phase 8A knowledge_nodes and knowledge_relationships tables.

Revision ID: 0008_phase8a_knowledge_graph
Revises: 0007_phase7_planner
Create Date: 2026-12-11
"""

from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa

revision: str = "0008_phase8a_knowledge_graph"
down_revision: Union[str, Sequence[str], None] = "0007_phase7_planner"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "knowledge_nodes",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("subject_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("unit_id", sa.Uuid(as_uuid=True), nullable=True),
        sa.Column("normalized_name", sa.String(length=160), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("source_chunk_ids", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("sources", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("chunk_count", sa.Integer(), nullable=False, server_default="1"),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["subject_id"], ["subjects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["unit_id"], ["units.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint("user_id", "subject_id", "normalized_name", name="uq_kn_user_sub_norm"),
    )
    op.create_index("ix_knowledge_nodes_user_id", "knowledge_nodes", ["user_id"], unique=False)
    op.create_index("ix_knowledge_nodes_subject_id", "knowledge_nodes", ["subject_id"], unique=False)
    op.create_index("ix_knowledge_nodes_unit_id", "knowledge_nodes", ["unit_id"], unique=False)

    op.create_table(
        "knowledge_relationships",
        sa.Column("id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("user_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("subject_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("source_node_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("target_node_id", sa.Uuid(as_uuid=True), nullable=False),
        sa.Column("relation_type", sa.String(length=40), nullable=False),
        sa.Column("description", sa.Text(), nullable=False, server_default=""),
        sa.Column("source_chunk_ids", sa.JSON(), nullable=False, server_default=sa.text("'[]'::json")),
        sa.Column("created_at", sa.DateTime(timezone=True), server_default=sa.text("now()"), nullable=False),
        sa.ForeignKeyConstraint(["source_node_id"], ["knowledge_nodes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["subject_id"], ["subjects.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["target_node_id"], ["knowledge_nodes.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "user_id",
            "subject_id",
            "source_node_id",
            "target_node_id",
            "relation_type",
            name="uq_kr_user_sub_src_tgt_type",
        ),
    )
    op.create_index("ix_knowledge_relationships_user_id", "knowledge_relationships", ["user_id"], unique=False)
    op.create_index("ix_knowledge_relationships_subject_id", "knowledge_relationships", ["subject_id"], unique=False)
    op.create_index("ix_knowledge_relationships_source_node_id", "knowledge_relationships", ["source_node_id"], unique=False)
    op.create_index("ix_knowledge_relationships_target_node_id", "knowledge_relationships", ["target_node_id"], unique=False)


def downgrade() -> None:
    op.drop_index("ix_knowledge_relationships_target_node_id", table_name="knowledge_relationships")
    op.drop_index("ix_knowledge_relationships_source_node_id", table_name="knowledge_relationships")
    op.drop_index("ix_knowledge_relationships_subject_id", table_name="knowledge_relationships")
    op.drop_index("ix_knowledge_relationships_user_id", table_name="knowledge_relationships")
    op.drop_table("knowledge_relationships")

    op.drop_index("ix_knowledge_nodes_unit_id", table_name="knowledge_nodes")
    op.drop_index("ix_knowledge_nodes_subject_id", table_name="knowledge_nodes")
    op.drop_index("ix_knowledge_nodes_user_id", table_name="knowledge_nodes")
    op.drop_table("knowledge_nodes")
