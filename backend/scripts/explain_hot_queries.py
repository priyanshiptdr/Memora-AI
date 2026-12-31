"""Inspect EXPLAIN QUERY PLAN for hot Memora AI multi-tenant queries."""

import os
import sys
import uuid
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("JWT_SECRET_KEY", "explain-only-secret-key-at-least-32-characters")

from sqlalchemy import create_engine, text

from app.core.database import Base
import app.models  # noqa: F401


def main() -> None:
    engine = create_engine("sqlite+pysqlite:///:memory:", future=True)
    Base.metadata.create_all(bind=engine)

    ddl = [
        "CREATE INDEX IF NOT EXISTS ix_documents_user_sub_status ON documents (user_id, subject_id, status)",
        "CREATE INDEX IF NOT EXISTS ix_doc_chunks_user_sub_doc ON document_chunks (user_id, subject_id, document_id)",
        "CREATE INDEX IF NOT EXISTS ix_quiz_attempts_user_status_sub ON quiz_attempts (user_id, status, submitted_at)",
        "CREATE INDEX IF NOT EXISTS ix_rev_sched_user_status_date ON revision_schedule (user_id, status, scheduled_date)",
    ]

    uid = str(uuid.uuid4())
    sid = str(uuid.uuid4())

    hot_queries = [
        (
            "Processed documents per user & subject",
            "SELECT id, original_name FROM documents WHERE user_id = :u AND subject_id = :s AND status = 'Processed'",
            {"u": uid, "s": sid},
        ),
        (
            "Scoped chunks for RAG/StudyMaterial/KnowledgeGraph",
            "SELECT id, page_number FROM document_chunks WHERE user_id = :u AND subject_id = :s",
            {"u": uid, "s": sid},
        ),
        (
            "Revision schedule daily & missed lookup",
            "SELECT id, topic FROM revision_schedule WHERE user_id = :u AND status = 'pending' AND scheduled_date >= '2026-01-01'",
            {"u": uid},
        ),
        (
            "Submitted quiz attempts for ML performance features",
            "SELECT id, percentage FROM quiz_attempts WHERE user_id = :u AND status IN ('submitted', 'timed_out') ORDER BY submitted_at DESC",
            {"u": uid},
        ),
    ]

    with engine.begin() as conn:
        for stmt in ddl:
            conn.execute(text(stmt))
        for label, sql, params in hot_queries:
            plan = conn.execute(text(f"EXPLAIN QUERY PLAN {sql}"), params).fetchall()
            print(f"[{label}]")
            for row in plan:
                print("  ", tuple(row))


if __name__ == "__main__":
    main()
