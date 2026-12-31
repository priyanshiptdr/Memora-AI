"""Phase 6 tests for rule-based analytics, weak/strong classification, repeated mistakes, and isolation."""

import math
import os
import re
import uuid
from datetime import datetime, timedelta, timezone
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-at-least-32-characters-long")
os.environ.setdefault("APP_ENV", "test")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.main import app
from app.models.study_material import Question
from app.services import analytics_service, gemini_service
from app.services.document_service import process_document
from app.tasks import document_tasks

_DIM = 768


def _test_embed(texts: list[str]) -> list[list[float]]:
    vectors: list[list[float]] = []
    for text in texts:
        vec = [0.0] * _DIM
        for tok in re.findall(r"[a-z0-9]+", text.lower()):
            idx = sum(ord(c) * (i + 1) for i, c in enumerate(tok)) % _DIM
            vec[idx] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        vectors.append([v / norm for v in vec])
    return vectors


@pytest.fixture()
def phase6_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("RAG_SIMILARITY_THRESHOLD", "0.2")
    get_settings.cache_clear()

    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    TestingSessionLocal = sessionmaker(
        bind=engine, autoflush=False, autocommit=False, expire_on_commit=False
    )
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db: Session = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    def fake_delay(doc_id: str, user_id: str):
        db = TestingSessionLocal()
        try:
            process_document(db, uuid.UUID(doc_id), uuid.UUID(user_id))
        finally:
            db.close()

    monkeypatch.setattr(document_tasks.process_document_task, "delay", fake_delay)
    monkeypatch.setattr(gemini_service, "embed_texts", _test_embed)
    gemini_service._user_request_windows.clear()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, TestingSessionLocal
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    get_settings.cache_clear()


def _signup(client: TestClient, username: str, email: str) -> tuple[str, dict[str, str]]:
    res = client.post(
        "/api/v1/auth/signup",
        json={"username": username, "email": email, "password": "StrongPassword!1"},
    )
    assert res.status_code == 201
    data = res.json()
    return data["user"]["id"], {"Authorization": f"Bearer {data['access_token']}"}


def test_rule_based_topic_classification_and_improvement_unit() -> None:
    t0 = datetime(2026, 12, 1, 10, 0, tzinfo=timezone.utc)
    t1 = t0 + timedelta(days=7)

    # Normalization groups casing/whitespace identically
    assert analytics_service.normalize_topic_name("  binary   trees ")[0] == "binary trees"
    assert analytics_service.normalize_topic_name("Binary Trees")[0] == "binary trees"

    # 2 attempts (< 3 min attempts) -> insufficient_data
    m_small = analytics_service.compute_updated_topic_metrics(
        prev_attempts=0,
        prev_correct=0,
        prev_accuracy=0.0,
        prev_weighted_score=0.0,
        prev_initial_accuracy=None,
        last_attempted=None,
        attempts_delta=2,
        correct_delta=0,
        occurred_at=t0,
    )
    assert m_small["accuracy"] == 0.0
    assert m_small["classification"] == "insufficient_data"

    # 4 attempts, 1 correct -> 25% -> weak
    m_weak = analytics_service.compute_updated_topic_metrics(
        prev_attempts=0,
        prev_correct=0,
        prev_accuracy=0.0,
        prev_weighted_score=0.0,
        prev_initial_accuracy=None,
        last_attempted=None,
        attempts_delta=4,
        correct_delta=1,
        occurred_at=t0,
    )
    assert m_weak["accuracy"] == 25.0
    assert m_weak["weighted_score"] == 25.0
    assert m_weak["classification"] == "weak"

    # 4 attempts, 4 correct -> 100% -> strong
    m_strong = analytics_service.compute_updated_topic_metrics(
        prev_attempts=0,
        prev_correct=0,
        prev_accuracy=0.0,
        prev_weighted_score=0.0,
        prev_initial_accuracy=None,
        last_attempted=None,
        attempts_delta=4,
        correct_delta=4,
        occurred_at=t0,
    )
    assert m_strong["accuracy"] == 100.0
    assert m_strong["classification"] == "strong"

    # Improvement tracking after 7 days: 4 more correct (5/8 = 62.5% raw, weighted rises above 60%)
    m_improved = analytics_service.compute_updated_topic_metrics(
        prev_attempts=4,
        prev_correct=1,
        prev_accuracy=25.0,
        prev_weighted_score=25.0,
        prev_initial_accuracy=25.0,
        last_attempted=t0,
        attempts_delta=4,
        correct_delta=4,
        occurred_at=t1,
    )
    assert m_improved["accuracy"] == 62.5
    assert m_improved["initial_accuracy"] == 25.0
    assert m_improved["trend"] == "improving"
    assert float(m_improved["weighted_score"]) > 60.0  # type: ignore[arg-type]


def test_analytics_hooks_repeated_mistakes_recommendations_empty_state_and_isolation(
    phase6_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, SessionLocal = phase6_env
    user_a_id, headers_a = _signup(client, "an_alice", "an_alice@example.com")
    _, headers_b = _signup(client, "an_bob", "an_bob@example.com")

    # 1. Brand-new user sees clean empty state (no fake numbers or errors)
    empty_ov = client.get("/api/v1/analytics/overview", headers=headers_b)
    assert empty_ov.status_code == 200
    empty_data = empty_ov.json()
    assert empty_data["totals"]["subjects_count"] == 0
    assert empty_data["totals"]["quizzes_taken"] == 0
    assert empty_data["weak_topics"] == []
    assert empty_data["repeated_mistakes"] == []

    # 2. Seed subject, processed doc, 3 weak-topic MCQs + 3 strong-topic MCQs
    sub_id = client.post("/api/v1/subjects", headers=headers_a, json={"name": "Algorithms"}).json()["id"]
    client.post(
        f"/api/v1/subjects/{sub_id}/documents/upload",
        headers=headers_a,
        files=[("files", ("graphs.txt", b"Dijkstra algorithm computes shortest paths on weighted graphs with non-negative edges.", "text/plain"))],
    )

    db = SessionLocal()
    weak_qs = [
        Question(
            user_id=uuid.UUID(user_a_id),
            subject_id=uuid.UUID(sub_id),
            question_type="mcq",
            difficulty="Medium",
            marks=1,
            topic="Dijkstra Shortest Path",
            question_text=f"Dijkstra question {i}?",
            options=["A", "B", "C", "D"],
            correct_answer="A",
            explanation="Option A is correct.",
        )
        for i in range(3)
    ]
    strong_qs = [
        Question(
            user_id=uuid.UUID(user_a_id),
            subject_id=uuid.UUID(sub_id),
            question_type="mcq",
            difficulty="Easy",
            marks=1,
            topic="Binary Search",
            question_text=f"Binary Search question {i}?",
            options=["A", "B", "C", "D"],
            correct_answer="A",
            explanation="Option A is correct.",
        )
        for i in range(3)
    ]
    db.add_all(weak_qs + strong_qs)
    db.commit()
    weak_ids = [str(q.id) for q in weak_qs]
    strong_ids = [str(q.id) for q in strong_qs]
    db.close()

    # Take quiz 1: miss all 3 Dijkstra (0/3 = 0% -> weak), pass all 3 Binary Search (3/3 = 100% -> strong)
    quiz1_id = client.post(
        "/api/v1/quizzes",
        headers=headers_a,
        json={"subject_id": sub_id, "title": "Quiz 1", "count": 6, "source_mode": "bank"},
    ).json()["id"]
    att1 = client.post(f"/api/v1/quizzes/{quiz1_id}/start", headers=headers_a).json()["attempt_id"]
    for qid in weak_ids:
        client.put(
            f"/api/v1/quizzes/attempts/{att1}/answer",
            headers=headers_a,
            json={"question_id": qid, "selected_answer": "B"},
        )
    for qid in strong_ids:
        client.put(
            f"/api/v1/quizzes/attempts/{att1}/answer",
            headers=headers_a,
            json={"question_id": qid, "selected_answer": "A"},
        )
    client.post(f"/api/v1/quizzes/attempts/{att1}/submit", headers=headers_a)

    # Take quiz 2 on same quiz: miss weak_ids[0] a second time -> repeated mistake, while passing strong_ids!
    att2 = client.post(f"/api/v1/quizzes/{quiz1_id}/start", headers=headers_a).json()["attempt_id"]
    client.put(
        f"/api/v1/quizzes/attempts/{att2}/answer",
        headers=headers_a,
        json={"question_id": weak_ids[0], "selected_answer": "C"},
    )
    for qid in strong_ids:
        client.put(
            f"/api/v1/quizzes/attempts/{att2}/answer",
            headers=headers_a,
            json={"question_id": qid, "selected_answer": "A"},
        )
    client.post(f"/api/v1/quizzes/attempts/{att2}/submit", headers=headers_a)

    # Flashcard review also updates topic_performance & study_sessions
    fc_id = client.post(
        "/api/v1/flashcards",
        headers=headers_a,
        json={"subject_id": sub_id, "front": "What is Dijkstra?", "back": "Shortest path", "topic": "  dijkstra shortest path "},
    ).json()["id"]
    client.post(f"/api/v1/flashcards/{fc_id}/review", headers=headers_a, json={"rating": "Hard"})

    ov = client.get("/api/v1/analytics/overview", headers=headers_a).json()
    assert ov["totals"]["quizzes_taken"] == 2
    assert len(ov["weak_topics"]) == 1
    weak_tp = ov["weak_topics"][0]
    assert weak_tp["topic_key"] == "dijkstra shortest path"
    assert weak_tp["classification"] == "weak"
    assert len(ov["strong_topics"]) == 1
    assert ov["strong_topics"][0]["topic_key"] == "binary search"
    assert len(ov["repeated_mistakes"]) >= 1
    assert any(rm["miss_count"] >= 2 for rm in ov["repeated_mistakes"])
    assert sum(d["attempts"] for d in ov["weekly_activity"]) > 0
    assert len(ov["progress_over_time"]) == 2

    # Practice & RAG explain endpoints for weak topic
    prac = client.post(
        f"/api/v1/analytics/weak-topics/{weak_tp['id']}/practice",
        headers=headers_a,
        json={"count": 2},
    )
    assert prac.status_code == 200
    assert len(prac.json()["questions"]) == 2

    monkeypatch.setattr(
        gemini_service,
        "generate_text",
        lambda *_args, **_kwargs: "Dijkstra uses greedy relaxation for non-negative edge weights [Source 1].",
    )
    exp = client.post(
        f"/api/v1/analytics/weak-topics/{weak_tp['id']}/explain",
        headers=headers_a,
    )
    assert exp.status_code == 200
    assert exp.json()["insufficient_info"] is False
    assert len(exp.json()["sources"]) >= 1

    # Cross-user isolation: User B still sees 0 topics and gets 404 on User A's weak topic actions
    assert client.get("/api/v1/analytics/topics", headers=headers_b).json()["total"] == 0
    assert (
        client.post(
            f"/api/v1/analytics/weak-topics/{weak_tp['id']}/practice",
            headers=headers_b,
            json={"count": 2},
        ).status_code
        == 404
    )
    assert (
        client.post(
            f"/api/v1/analytics/weak-topics/{weak_tp['id']}/explain",
            headers=headers_b,
        ).status_code
        == 404
    )
