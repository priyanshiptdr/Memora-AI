"""Phase 3 tests for chunking, Gemini embeddings, RAG isolation, chat modes, and history."""

import math
import os
import re
import uuid
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-at-least-32-characters-long")
os.environ.setdefault("APP_ENV", "test")

import fitz
import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.main import app
from app.services import gemini_service
from app.services.document_service import process_document
from app.tasks import document_tasks

_DIM = 768


def _semantic_test_embed(texts: list[str]) -> list[list[float]]:
    """Deterministic unit-test embedder mapping character/word tokens into a 768-d vector."""
    vectors: list[list[float]] = []
    for text in texts:
        vec = [0.0] * _DIM
        tokens = re.findall(r"[a-z0-9]+", text.lower())
        for tok in tokens:
            idx = sum(ord(ch) * (i + 1) for i, ch in enumerate(tok)) % _DIM
            vec[idx] += 1.0
        norm = math.sqrt(sum(v * v for v in vec)) or 1.0
        vectors.append([v / norm for v in vec])
    return vectors


@pytest.fixture()
def rag_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("RAG_SIMILARITY_THRESHOLD", "0.25")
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
    monkeypatch.setattr(document_tasks.reembed_document_task, "delay", fake_delay)

    # Clear in-memory rate limit state between tests
    gemini_service._user_request_windows.clear()

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, TestingSessionLocal
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    get_settings.cache_clear()


def _signup(client: TestClient, username: str, email: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/signup",
        json={"username": username, "email": email, "password": "StrongPassword!1"},
    )
    assert res.status_code == 201
    return {"Authorization": f"Bearer {res.json()['access_token']}"}


def _make_pdf(pages: list[str]) -> bytes:
    doc = fitz.open()
    for text in pages:
        page = doc.new_page()
        page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def test_missing_gemini_key_fails_honestly_and_reembed_succeeds_when_configured(
    rag_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = rag_env
    monkeypatch.setenv("GEMINI_API_KEY", "")
    get_settings.cache_clear()

    headers = _signup(client, "honest_user", "honest@example.com")
    sub_id = client.post("/api/v1/subjects", headers=headers, json={"name": "Networks"}).json()["id"]

    # Upload without GEMINI_API_KEY -> text extracted, but status is Failed because embeddings did not run
    up = client.post(
        f"/api/v1/subjects/{sub_id}/documents/upload",
        headers=headers,
        files=[("files", ("tcp.txt", b"TCP uses a three-way handshake SYN SYN-ACK ACK.", "text/plain"))],
    )
    assert up.status_code == 201
    doc = up.json()["uploaded"][0]
    assert doc["status"] == "Failed"
    assert "GEMINI_API_KEY" in (doc["error_message"] or "")

    # Chat without GEMINI_API_KEY returns 503
    chat_fail = client.post(
        "/api/v1/rag/chat",
        headers=headers,
        json={"subject_id": sub_id, "message": "What is TCP handshake?"},
    )
    assert chat_fail.status_code == 503

    # Configure embeddings and run re-embed -> transitions to Processed
    monkeypatch.setattr(gemini_service, "embed_texts", _semantic_test_embed)
    reembed_res = client.post(f"/api/v1/documents/{doc['id']}/re-embed", headers=headers)
    assert reembed_res.status_code == 200
    assert reembed_res.json()["status"] == "Processed"


def test_rag_citation_insufficient_info_subject_isolation_modes_and_followup(
    rag_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, _ = rag_env
    monkeypatch.setattr(gemini_service, "embed_texts", _semantic_test_embed)

    observed_modes: list[str] = []

    def fake_generate_text(prompt: str, *, system_instruction=None, user_id=None, temperature=0.2):
        if "rewrite the follow-up" in prompt.lower():
            return "Explain binary search tree lookup complexity and AVL balancing"
        mode_hint = system_instruction or ""
        observed_modes.append(mode_hint)
        if "hinglish" in mode_hint.lower():
            return "Hinglish explanation: Binary Search Tree me average lookup O(log n) hota hai [Source 1]."
        if "5-mark" in mode_hint.lower():
            return "Definition: A Binary Search Tree maintains ordered keys.\nCore Explanation: Average lookup is O(log n)."
        return "Simple English: Binary Search Tree average lookup time complexity is O(log n) [Source 1]."

    monkeypatch.setattr(gemini_service, "generate_text", fake_generate_text)

    headers_a = _signup(client, "alice_rag", "alice_rag@example.com")
    headers_b = _signup(client, "bob_rag", "bob_rag@example.com")

    sub_a = client.post("/api/v1/subjects", headers=headers_a, json={"name": "DSA"}).json()["id"]
    sub_b = client.post("/api/v1/subjects", headers=headers_a, json={"name": "Biology"}).json()["id"]

    pdf_a = _make_pdf([
        "Page 1: Introduction to linked lists and arrays.",
        "Page 2: Binary Search Tree lookup has average complexity O(log n) and uses AVL rotations.",
    ])
    shared_text = b"Photosynthesis converts sunlight into chemical energy in chloroplasts."

    up_a = client.post(
        f"/api/v1/subjects/{sub_a}/documents/upload",
        headers=headers_a,
        files=[("files", ("dsa_notes.pdf", pdf_a, "application/pdf"))],
    )
    assert up_a.status_code == 201
    doc_a_id = up_a.json()["uploaded"][0]["id"]

    # Identical text uploaded to Subject B only
    up_b = client.post(
        f"/api/v1/subjects/{sub_b}/documents/upload",
        headers=headers_a,
        files=[("files", ("bio.txt", shared_text, "text/plain"))],
    )
    assert up_b.status_code == 201

    # 1. Answerable question returns grounded answer + real page 2 source
    q1 = client.post(
        "/api/v1/rag/chat",
        headers=headers_a,
        json={
            "subject_id": sub_a,
            "message": "What is binary search tree lookup complexity?",
            "answer_mode": "simple_english",
            "document_ids": [doc_a_id],
        },
    )
    assert q1.status_code == 200
    d1 = q1.json()
    conv_id = d1["conversation"]["id"]
    assert d1["assistant_message"]["insufficient_info"] is False
    assert len(d1["assistant_message"]["sources"]) >= 1
    assert d1["assistant_message"]["sources"][0]["document_name"] == "dsa_notes.pdf"
    assert d1["assistant_message"]["sources"][0]["page_number"] == 2

    # 2. Subject A chat MUST NOT retrieve Subject B's photosynthesis text
    q_cross_subject = client.post(
        "/api/v1/rag/chat",
        headers=headers_a,
        json={
            "subject_id": sub_a,
            "message": "How does photosynthesis work in chloroplasts?",
            "answer_mode": "simple_english",
        },
    )
    assert q_cross_subject.status_code == 200
    assert q_cross_subject.json()["assistant_message"]["insufficient_info"] is True
    assert q_cross_subject.json()["assistant_message"]["sources"] == []

    # 3. Follow-up in Hinglish mode persists in conversation history
    q2 = client.post(
        "/api/v1/rag/chat",
        headers=headers_a,
        json={
            "subject_id": sub_a,
            "conversation_id": conv_id,
            "message": "Explain that in Hinglish please",
            "answer_mode": "hinglish",
        },
    )
    assert q2.status_code == 200
    assert "Hinglish explanation" in q2.json()["assistant_message"]["content"]

    # 4. Exam 5-mark mode visibly changes output style
    q3 = client.post(
        "/api/v1/rag/chat",
        headers=headers_a,
        json={
            "subject_id": sub_a,
            "conversation_id": conv_id,
            "message": "Give a 5 mark exam answer on binary search tree lookup",
            "answer_mode": "exam_5_marks",
        },
    )
    assert q3.status_code == 200
    assert "Definition:" in q3.json()["assistant_message"]["content"]

    # 5. History persists for User A
    history_res = client.get(f"/api/v1/rag/conversations/{conv_id}", headers=headers_a)
    assert history_res.status_code == 200
    assert len(history_res.json()["messages"]) == 6

    # 6. Cross-user isolation: User B cannot read, chat in, or delete User A's conversation
    assert client.get("/api/v1/rag/conversations", headers=headers_b).json()["total"] == 0
    assert client.get(f"/api/v1/rag/conversations/{conv_id}", headers=headers_b).status_code == 404
    assert client.delete(f"/api/v1/rag/conversations/{conv_id}", headers=headers_b).status_code == 404
    assert (
        client.post(
            "/api/v1/rag/chat",
            headers=headers_b,
            json={"subject_id": sub_a, "message": "Steal chunks"},
        ).status_code
        == 404
    )
