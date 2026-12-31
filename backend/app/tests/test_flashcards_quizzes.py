"""Phase 5 tests for SM-2 spaced repetition, flashcard due lists, quiz timer, anti-tamper, and scoring."""

import os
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
from app.models.flashcard_quiz import QuizAttempt
from app.models.study_material import Question
from app.schemas.flashcard_quiz import GeneratedFlashcardsBatchLLM
from app.services import gemini_service
from app.services.document_service import process_document
from app.services.flashcard_service import compute_sm2_next
from app.tasks import document_tasks


@pytest.fixture()
def phase5_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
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
    monkeypatch.setattr(
        gemini_service,
        "embed_texts",
        lambda texts: [[1.0 if i == 0 else 0.0 for i in range(768)] for _ in texts],
    )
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


def test_sm2_unit_fixed_inputs_grow_and_reset() -> None:
    fixed_now = datetime(2026, 12, 11, 10, 0, tzinfo=timezone.utc)

    # First Medium review (reps 0 -> 1, interval 1)
    r1 = compute_sm2_next(
        ease_factor=2.5, interval_days=0, repetitions=0, rating="Medium", now=fixed_now
    )
    assert r1.repetitions == 1
    assert r1.interval_days == 1
    assert r1.due_date == fixed_now + timedelta(days=1)

    # Second Medium review (reps 1 -> 2, interval 6)
    r2 = compute_sm2_next(
        ease_factor=r1.ease_factor,
        interval_days=r1.interval_days,
        repetitions=r1.repetitions,
        rating="Medium",
        now=fixed_now,
    )
    assert r2.repetitions == 2
    assert r2.interval_days == 6

    # Third Easy review (reps 2 -> 3, interval grows ~ 6 * EF)
    r3 = compute_sm2_next(
        ease_factor=r2.ease_factor,
        interval_days=r2.interval_days,
        repetitions=r2.repetitions,
        rating="Easy",
        now=fixed_now,
    )
    assert r3.repetitions == 3
    assert r3.interval_days >= 15
    assert r3.status == "mastered"

    # Hard review resets repetitions to 0 and interval to 1 day
    r_fail = compute_sm2_next(
        ease_factor=r3.ease_factor,
        interval_days=r3.interval_days,
        repetitions=r3.repetitions,
        rating="Hard",
        now=fixed_now,
    )
    assert r_fail.repetitions == 0
    assert r_fail.interval_days == 1
    assert r_fail.status == "learning"
    assert r_fail.ease_factor >= 1.3


def test_flashcards_due_list_autogen_and_isolation(
    phase5_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = phase5_env
    _, headers_a = _signup(client, "fc_alice", "fc_alice@example.com")
    _, headers_b = _signup(client, "fc_bob", "fc_bob@example.com")

    sub_a = client.post("/api/v1/subjects", headers=headers_a, json={"name": "CN"}).json()["id"]
    client.post(
        f"/api/v1/subjects/{sub_a}/documents/upload",
        headers=headers_a,
        files=[("files", ("cn.txt", b"ARP resolves IPv4 addresses to MAC hardware addresses.", "text/plain"))],
    )

    monkeypatch.setattr(
        gemini_service,
        "generate_json_validated",
        lambda *_args, **_kwargs: GeneratedFlashcardsBatchLLM(
            flashcards=[
                {"front": "What does ARP resolve?", "back": "IPv4 addresses to MAC addresses", "topic": "Link Layer"}
            ]
        ),
    )

    gen_res = client.post(
        "/api/v1/flashcards/generate",
        headers=headers_a,
        json={"subject_id": sub_a, "count": 1},
    )
    assert gen_res.status_code == 201
    card_id = gen_res.json()[0]["id"]

    # Newly created card is due immediately
    due_before = client.get(
        "/api/v1/flashcards", headers=headers_a, params={"subject_id": sub_a, "due_only": True}
    ).json()
    assert due_before["due_count"] == 1
    assert due_before["total"] == 1

    # Reviewing Easy schedules it 1 day in the future -> no longer due today
    rev = client.post(
        f"/api/v1/flashcards/{card_id}/review",
        headers=headers_a,
        json={"rating": "Easy"},
    )
    assert rev.status_code == 200
    due_after = client.get(
        "/api/v1/flashcards", headers=headers_a, params={"subject_id": sub_a, "due_only": True}
    ).json()
    assert due_after["due_count"] == 0
    assert due_after["total"] == 0

    # Isolation
    assert client.patch(f"/api/v1/flashcards/{card_id}", headers=headers_b, json={"is_favorite": True}).status_code == 404
    assert client.delete(f"/api/v1/flashcards/{card_id}", headers=headers_b).status_code == 404


def test_quiz_timer_refresh_persistence_antitamper_scoring_and_isolation(phase5_env) -> None:
    client, SessionLocal = phase5_env
    user_a_id, headers_a = _signup(client, "qz_alice", "qz_alice@example.com")
    _, headers_b = _signup(client, "qz_bob", "qz_bob@example.com")

    sub_a = client.post("/api/v1/subjects", headers=headers_a, json={"name": "DSA Quiz"}).json()["id"]

    # Seed 3 bank questions (2 objective + 1 subjective) owned by User A
    db = SessionLocal()
    q1 = Question(
        user_id=uuid.UUID(user_a_id),
        subject_id=uuid.UUID(sub_a),
        question_type="mcq",
        difficulty="Medium",
        marks=1,
        topic="Trees",
        question_text="What is the max height balance diff in an AVL tree?",
        options=["0", "1", "2", "log n"],
        correct_answer="1",
        explanation="AVL balance factor is in {-1, 0, 1}.",
    )
    q2 = Question(
        user_id=uuid.UUID(user_a_id),
        subject_id=uuid.UUID(sub_a),
        question_type="true_false",
        difficulty="Easy",
        marks=1,
        topic="Graphs",
        question_text="BFS uses a queue.",
        options=["True", "False"],
        correct_answer="True",
        explanation="BFS explores level-by-level via FIFO queue.",
    )
    q3 = Question(
        user_id=uuid.UUID(user_a_id),
        subject_id=uuid.UUID(sub_a),
        question_type="short",
        difficulty="Medium",
        marks=2,
        topic="Graphs",
        question_text="Explain Dijkstra's relaxation step.",
        options=None,
        correct_answer="Update dist[v] if dist[u] + w(u,v) < dist[v].",
        explanation="Greedy relaxation on non-negative edges.",
    )
    db.add_all([q1, q2, q3])
    db.commit()
    q1_id, q2_id, q3_id = str(q1.id), str(q2.id), str(q3.id)
    db.close()

    quiz_res = client.post(
        "/api/v1/quizzes",
        headers=headers_a,
        json={
            "subject_id": sub_a,
            "title": "Midterm Check",
            "count": 3,
            "time_limit_minutes": 10,
            "source_mode": "bank",
        },
    )
    assert quiz_res.status_code == 201
    quiz_id = quiz_res.json()["id"]

    start_res = client.post(f"/api/v1/quizzes/{quiz_id}/start", headers=headers_a)
    assert start_res.status_code == 200
    state = start_res.json()
    attempt_id = state["attempt_id"]

    # Anti-tamper: correct_answer and explanation are NOT sent before submission
    for q_item in state["questions"]:
        assert "correct_answer" not in q_item
        assert "explanation" not in q_item

    # Anti-tamper: cannot view results before submitting
    assert client.get(f"/api/v1/quizzes/attempts/{attempt_id}/result", headers=headers_a).status_code == 409

    # Save 1 right objective answer, 1 wrong objective answer, and 1 subjective answer
    client.put(
        f"/api/v1/quizzes/attempts/{attempt_id}/answer",
        headers=headers_a,
        json={"question_id": q1_id, "selected_answer": "1", "current_question_index": 1},
    )
    client.put(
        f"/api/v1/quizzes/attempts/{attempt_id}/answer",
        headers=headers_a,
        json={"question_id": q2_id, "selected_answer": "False", "current_question_index": 2},
    )
    client.put(
        f"/api/v1/quizzes/attempts/{attempt_id}/answer",
        headers=headers_a,
        json={"question_id": q3_id, "selected_answer": "Relax edge weights.", "current_question_index": 2},
    )

    # Simulate refresh mid-quiz: state and saved answers persist, timer is not reset
    refreshed = client.get(f"/api/v1/quizzes/attempts/{attempt_id}", headers=headers_a).json()
    assert refreshed["saved_answers"][q1_id] == "1"
    assert refreshed["current_question_index"] == 2
    assert refreshed["expires_at"] == state["expires_at"]

    # Cross-user isolation: User B cannot read, save, or submit User A's attempt
    assert client.get(f"/api/v1/quizzes/attempts/{attempt_id}", headers=headers_b).status_code == 404
    assert (
        client.put(
            f"/api/v1/quizzes/attempts/{attempt_id}/answer",
            headers=headers_b,
            json={"question_id": q1_id, "selected_answer": "0"},
        ).status_code
        == 404
    )
    assert client.post(f"/api/v1/quizzes/attempts/{attempt_id}/submit", headers=headers_b).status_code == 404

    # Submit and verify server-side scoring + self-assessed subjective + incorrect review + topic breakdown
    submit_res = client.post(f"/api/v1/quizzes/attempts/{attempt_id}/submit", headers=headers_a)
    assert submit_res.status_code == 200
    result = submit_res.json()
    assert result["status"] == "submitted"
    assert result["score"] == 1.0
    assert result["max_score"] == 2.0
    assert result["percentage"] == 50.0
    assert result["objective_correct"] == 1
    assert result["subjective_count"] == 1
    assert len(result["incorrect_items"]) == 1
    assert result["incorrect_items"][0]["question_id"] == q2_id

    subj_review = next(item for item in result["items"] if item["question_id"] == q3_id)
    assert subj_review["scoring_mode"] == "self_assessed"

    # History contains attempt
    hist = client.get("/api/v1/quizzes/attempts/history", headers=headers_a).json()
    assert hist["total"] == 1
    assert hist["items"][0]["attempt_id"] == attempt_id

    # Timer expiry test on a second attempt
    start2 = client.post(f"/api/v1/quizzes/{quiz_id}/start", headers=headers_a).json()
    attempt2_id = start2["attempt_id"]
    db = SessionLocal()
    att2 = db.get(QuizAttempt, uuid.UUID(attempt2_id))
    att2.expires_at = datetime.now(timezone.utc) - timedelta(seconds=5)
    db.commit()
    db.close()

    expired_state = client.get(f"/api/v1/quizzes/attempts/{attempt2_id}", headers=headers_a).json()
    assert expired_state["status"] == "timed_out"
