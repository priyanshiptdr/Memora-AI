"""Phase 8 acceptance & cross-user isolation tests (8A Knowledge Graph, 8B Learning Path, 8C Answer Evaluator, 8D Syllabus Gap)."""

import io
import json
import os
import uuid
from pathlib import Path
from types import SimpleNamespace

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-at-least-32-characters-long")
os.environ.setdefault("APP_ENV", "test")

import pytest
from fastapi.testclient import TestClient
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.main import app
from app.models.analytics import TopicPerformance
from app.models.document import Document
from app.models.knowledge_graph import KnowledgeNode, KnowledgeRelationship
from app.models.rag import DocumentChunk, DocumentEmbedding
from app.models.subject import Subject
from app.schemas.knowledge_graph import KnowledgeGraphLLM
from app.schemas.syllabus import BorderlineCoverageLLM, SyllabusTopicsLLM
from app.services import embedding_service, gemini_service


@pytest.fixture()
def phase8_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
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

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        db = TestingSessionLocal()
        try:
            yield client, db
        finally:
            db.close()
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    get_settings.cache_clear()


def _signup(client: TestClient, username: str, email: str) -> tuple[dict[str, str], uuid.UUID]:
    resp = client.post(
        "/api/v1/auth/signup",
        json={"username": username, "email": email, "password": "Password123!"},
    )
    assert resp.status_code == 201, resp.text
    token = resp.json()["access_token"]
    headers = {"Authorization": f"Bearer {token}"}
    me = client.get("/api/v1/auth/me", headers=headers)
    assert me.status_code == 200
    return headers, uuid.UUID(me.json()["id"])


def _seed_subject_with_chunks(
    db: Session,
    *,
    user_id: uuid.UUID,
    subject_name: str,
    doc_name: str,
    chunk_texts: list[tuple[int, str, list[float]]],
) -> tuple[Subject, Document, list[DocumentChunk]]:
    subj = Subject(user_id=user_id, name=subject_name, description=f"{subject_name} notes")
    db.add(subj)
    db.flush()

    doc = Document(
        user_id=user_id,
        subject_id=subj.id,
        original_name=doc_name,
        safe_storage_name=f"{uuid.uuid4().hex}.pdf",
        file_type="pdf",
        mime_type="application/pdf",
        size_bytes=2048,
        sha256_hash=uuid.uuid4().hex + uuid.uuid4().hex,
        status="Processed",
        page_count=len(chunk_texts),
    )
    db.add(doc)
    db.flush()

    chunks: list[DocumentChunk] = []
    for idx, (page_no, content, vec) in enumerate(chunk_texts):
        chunk = DocumentChunk(
            document_id=doc.id,
            subject_id=subj.id,
            user_id=user_id,
            page_number=page_no,
            chunk_index=idx,
            content=content,
            token_estimate=len(content.split()),
        )
        db.add(chunk)
        db.flush()
        db.add(
            DocumentEmbedding(
                chunk_id=chunk.id,
                document_id=doc.id,
                subject_id=subj.id,
                user_id=user_id,
                model_name="gemini-embedding-001",
                embedding=vec,
            )
        )
        chunks.append(chunk)

    db.commit()
    return subj, doc, chunks


# =============================================================================
# 8A: AI Knowledge Graph
# =============================================================================

def test_8a_knowledge_graph_scoping_dedup_cycle_and_isolation(
    phase8_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, db_session = phase8_env
    headers_a, user_a_id = _signup(client, "kg_alice", "kg_alice@example.com")
    headers_b, _ = _signup(client, "kg_bob", "kg_bob@example.com")

    vec = [1.0, 0.0, 0.0, 0.0]
    subj_a, doc_a, _ = _seed_subject_with_chunks(
        db_session,
        user_id=user_a_id,
        subject_name="Machine Learning",
        doc_name="ml_basics.pdf",
        chunk_texts=[
            (1, "Derivatives measure rate of change and form the basis of Gradient Descent.", vec),
            (2, "Gradient Descent minimizes a loss function iteratively.", vec),
        ],
    )
    subj_b_same_user, _, _ = _seed_subject_with_chunks(
        db_session,
        user_id=user_a_id,
        subject_name="Operating Systems",
        doc_name="os_notes.pdf",
        chunk_texts=[(1, "Semaphores and mutexes coordinate concurrent processes.", [0.0, 1.0, 0.0, 0.0])],
    )

    monkeypatch.setattr(gemini_service, "check_user_ai_rate_limit", lambda uid: None)

    def fake_generate_json(prompt: str, response_schema, **kwargs):
        if "Operating Systems" in prompt:
            return KnowledgeGraphLLM.model_validate(
                {
                    "concepts": [{"name": "Semaphore", "description": "Synchronization primitive."}],
                    "relationships": [],
                }
            )
        return KnowledgeGraphLLM.model_validate(
            {
                "concepts": [
                    {"name": "Derivatives", "description": "Rate of change of a function."},
                    {"name": "derivatives", "description": "Duplicate casing should dedupe."},
                    {"name": "Gradient Descent", "description": "Iterative optimization algorithm."},
                    {"name": "Loss Function", "description": "Measures prediction error."},
                ],
                "relationships": [
                    {
                        "source_concept": "Derivatives",
                        "target_concept": "Gradient Descent",
                        "relation_type": "prerequisite_of",
                        "description": "Gradient descent computes partial derivatives.",
                    },
                    {
                        "source_concept": "Gradient Descent",
                        "target_concept": "Derivatives",
                        "relation_type": "prerequisite_of",
                        "description": "Intentional cycle edge to test NetworkX cycle detection.",
                    },
                ],
            }
        )

    monkeypatch.setattr(gemini_service, "generate_json_validated", fake_generate_json)

    # Generate ML graph twice -> must NOT duplicate nodes or leak OS concepts
    r1 = client.post("/api/v1/knowledge-graph/generate", json={"subject_id": str(subj_a.id)}, headers=headers_a)
    assert r1.status_code == 200, r1.text
    r2 = client.post("/api/v1/knowledge-graph/generate", json={"subject_id": str(subj_a.id)}, headers=headers_a)
    assert r2.status_code == 200, r2.text

    data = r2.json()
    node_names = [n["name"] for n in data["nodes"]]
    assert len(node_names) == 3  # Derivatives deduped, Gradient Descent, Loss Function
    assert "Semaphore" not in node_names
    assert data["analysis"]["has_prerequisite_cycles"] is True
    assert len(data["analysis"]["disconnected_node_ids"]) == 1  # Loss Function is isolated

    # Real sources come strictly from ml_basics.pdf
    for node in data["nodes"]:
        for src in node["sources"]:
            assert src["document_name"] == "ml_basics.pdf"
            assert src["document_id"] == str(doc_a.id)

    # Generate OS graph separately -> never contains ML concepts
    r_os = client.post(
        "/api/v1/knowledge-graph/generate",
        json={"subject_id": str(subj_b_same_user.id)},
        headers=headers_a,
    )
    assert r_os.status_code == 200
    assert [n["name"] for n in r_os.json()["nodes"]] == ["Semaphore"]

    # Cross-user isolation: User B cannot read or generate User A's graph
    r_iso = client.get(f"/api/v1/knowledge-graph?subject_id={subj_a.id}", headers=headers_b)
    assert r_iso.status_code == 404


# =============================================================================
# 8B: Adaptive Learning Path
# =============================================================================

def test_8b_adaptive_learning_path_prerequisites_locking_and_unlocking(
    phase8_env,
) -> None:
    client, db_session = phase8_env
    headers_a, user_a_id = _signup(client, "lp_alice", "lp_alice@example.com")
    headers_b, _ = _signup(client, "lp_bob", "lp_bob@example.com")

    subj, _, chunks = _seed_subject_with_chunks(
        db_session,
        user_id=user_a_id,
        subject_name="Optimization",
        doc_name="opt_notes.pdf",
        chunk_texts=[
            (1, "Derivatives define slope.", [1.0, 0.0, 0.0, 0.0]),
            (2, "Gradient Descent uses derivatives to step downhill.", [0.8, 0.2, 0.0, 0.0]),
            (3, "Adam Optimizer adapts per-parameter learning rates.", [0.6, 0.4, 0.0, 0.0]),
        ],
    )

    n_deriv = KnowledgeNode(
        user_id=user_a_id,
        subject_id=subj.id,
        normalized_name="derivatives",
        name="Derivatives",
        description="Slope & calculus basics.",
        source_chunk_ids=[str(chunks[0].id)],
        chunk_count=1,
    )
    n_gd = KnowledgeNode(
        user_id=user_a_id,
        subject_id=subj.id,
        normalized_name="gradient descent",
        name="Gradient Descent",
        description="First-order optimization.",
        source_chunk_ids=[str(chunks[1].id)],
        chunk_count=1,
    )
    n_adam = KnowledgeNode(
        user_id=user_a_id,
        subject_id=subj.id,
        normalized_name="adam optimizer",
        name="Adam Optimizer",
        description="Adaptive momentum optimizer.",
        source_chunk_ids=[str(chunks[2].id)],
        chunk_count=1,
    )
    db_session.add_all([n_deriv, n_gd, n_adam])
    db_session.flush()

    db_session.add_all(
        [
            KnowledgeRelationship(
                user_id=user_a_id,
                subject_id=subj.id,
                source_node_id=n_deriv.id,
                target_node_id=n_gd.id,
                relation_type="prerequisite_of",
                description="Need derivatives before gradient descent.",
            ),
            KnowledgeRelationship(
                user_id=user_a_id,
                subject_id=subj.id,
                source_node_id=n_gd.id,
                target_node_id=n_adam.id,
                relation_type="prerequisite_of",
                description="Need gradient descent before Adam.",
            ),
        ]
    )

    # Student is weak in Gradient Descent (30%) AND weak in Derivatives (40%)
    db_session.add_all(
        [
            TopicPerformance(
                user_id=user_a_id,
                subject_id=subj.id,
                topic_key="derivatives",
                topic="Derivatives",
                attempts=3,
                correct=1,
                accuracy=40.0,
                weighted_score=40.0,
                classification="weak",
            ),
            TopicPerformance(
                user_id=user_a_id,
                subject_id=subj.id,
                topic_key="gradient descent",
                topic="Gradient Descent",
                attempts=4,
                correct=1,
                accuracy=30.0,
                weighted_score=30.0,
                classification="weak",
            ),
        ]
    )
    db_session.commit()

    resp = client.post("/api/v1/learning-path/generate", json={"subject_id": str(subj.id)}, headers=headers_a)
    assert resp.status_code == 200, resp.text
    body = resp.json()

    # Must send student to Derivatives FIRST, while Gradient Descent & Adam stay locked
    assert body["next_recommended_topic"] == "Derivatives"
    steps = {s["topic_name"]: s for s in body["steps"]}
    assert steps["Derivatives"]["is_unlocked"] is True
    assert steps["Derivatives"]["status"] == "recommended"
    assert steps["Derivatives"]["recommended_difficulty"] == "easy"
    assert steps["Derivatives"]["resources"][0]["document_name"] == "opt_notes.pdf"

    assert steps["Gradient Descent"]["is_unlocked"] is False
    assert steps["Gradient Descent"]["status"] == "locked"
    assert "Derivatives" in steps["Gradient Descent"]["why_explanation"]

    assert steps["Adam Optimizer"]["is_unlocked"] is False
    assert steps["Adam Optimizer"]["status"] == "locked"

    # Now student masters Derivatives (>= 70%) -> Gradient Descent unlocks automatically!
    deriv_perf = db_session.query(TopicPerformance).filter_by(topic_key="derivatives").one()
    deriv_perf.accuracy = 85.0
    deriv_perf.weighted_score = 85.0
    db_session.commit()

    resp2 = client.post("/api/v1/learning-path/generate", json={"subject_id": str(subj.id)}, headers=headers_a)
    assert resp2.status_code == 200
    steps2 = {s["topic_name"]: s for s in resp2.json()["steps"]}
    assert steps2["Derivatives"]["status"] == "mastered"
    assert steps2["Derivatives"]["recommended_difficulty"] == "hard"
    assert steps2["Gradient Descent"]["is_unlocked"] is True
    assert resp2.json()["next_recommended_topic"] == "Gradient Descent"
    assert steps2["Adam Optimizer"]["is_unlocked"] is False  # Still locked until Gradient Descent >= 70%

    # Cross-user isolation
    iso = client.get(f"/api/v1/learning-path?subject_id={subj.id}", headers=headers_b)
    assert iso.status_code == 404


# =============================================================================
# 8C: AI Answer Evaluator (Typed + Handwritten OCR + Bounds Enforcement)
# =============================================================================

def test_8c_answer_evaluator_ocr_scoring_bounds_and_isolation(
    phase8_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, db_session = phase8_env
    headers_a, user_a_id = _signup(client, "eval_alice", "eval_alice@example.com")
    headers_b, _ = _signup(client, "eval_bob", "eval_bob@example.com")

    subj, _, _ = _seed_subject_with_chunks(
        db_session,
        user_id=user_a_id,
        subject_name="Database Systems",
        doc_name="db_normalization.pdf",
        chunk_texts=[
            (
                4,
                "Third Normal Form (3NF) removes transitive dependencies so non-key attributes depend only on candidate keys.",
                [1.0, 0.0, 0.0, 0.0],
            )
        ],
    )

    # Handwritten image OCR preview endpoint (mock pytesseract to test without host Tesseract binary)
    from app.services import ocr_service

    monkeypatch.setattr(
        ocr_service.pytesseract,
        "image_to_string",
        lambda img: "3NF eliminates transitive dependency on non-prime keys.",
    )
    buf = io.BytesIO()
    Image.new("RGB", (60, 20), color=(255, 255, 255)).save(buf, format="PNG")
    ocr_resp = client.post(
        "/api/v1/evaluator/ocr",
        files={"file": ("handwriting.png", buf.getvalue(), "image/png")},
        headers=headers_a,
    )
    assert ocr_resp.status_code == 200, ocr_resp.text
    assert "3NF eliminates transitive dependency" in ocr_resp.json()["extracted_text"]

    # Mock Gemini client so REAL generate_json_validated() runs retry-once + Pydantic bounds enforcement
    monkeypatch.setattr(gemini_service, "check_user_ai_rate_limit", lambda uid: None)
    monkeypatch.setattr(embedding_service, "embed_query", lambda q: [1.0, 0.0, 0.0, 0.0])

    class _FakeModels:
        def __init__(self) -> None:
            self.invalid_calls = 0

        def generate_content(self, *, model: str, contents: str, config):
            if "COMPLETE_STRONG_ANSWER" in contents:
                payload = {
                    "criterion_scores": [
                        {"criterion": "Definition & Introduction", "marks_awarded": 1.0, "max_marks": 1.0, "feedback": "Exact definition."},
                        {"criterion": "Core Concept & Accuracy", "marks_awarded": 3.0, "max_marks": 3.0, "feedback": "Covers transitive dependency."},
                        {"criterion": "Examples, Steps or Diagram/Formula", "marks_awarded": 1.5, "max_marks": 2.0, "feedback": "Clear example."},
                        {"criterion": "Structure & Conclusion", "marks_awarded": 1.0, "max_marks": 1.0, "feedback": "Well structured."},
                    ],
                    "missing_points": ["Minor lossless join proof omitted."],
                    "factual_issues": [],
                    "suggestions": ["Include a 2-table decomposition example."],
                    "model_answer": "A relation is in 3NF if it is in 2NF and has no transitive dependencies...",
                    "reasoning": "AI estimate gives 6.5/7 because definition, core rule, and clarity match notes.",
                }
                return SimpleNamespace(text=json.dumps(payload))
            if "INVALID_OVER_LIMIT" in contents:
                self.invalid_calls += 1
                bad = {
                    "criterion_scores": [
                        {"criterion": "Definition & Introduction", "marks_awarded": 9.0, "max_marks": 1.0, "feedback": "Over limit"},
                        {"criterion": "Core Concept & Accuracy", "marks_awarded": 1.0, "max_marks": 3.0, "feedback": "Ok"},
                        {"criterion": "Examples, Steps or Diagram/Formula", "marks_awarded": 1.0, "max_marks": 2.0, "feedback": "Ok"},
                        {"criterion": "Structure & Conclusion", "marks_awarded": 1.0, "max_marks": 1.0, "feedback": "Ok"},
                    ],
                    "missing_points": [],
                    "factual_issues": [],
                    "suggestions": [],
                    "model_answer": "Ideal 3NF model answer here.",
                    "reasoning": "Should fail strict validation.",
                }
                return SimpleNamespace(text=json.dumps(bad))
            payload_weak = {
                "criterion_scores": [
                    {"criterion": "Definition & Introduction", "marks_awarded": 0.5, "max_marks": 1.0, "feedback": "Vague definition."},
                    {"criterion": "Core Concept & Accuracy", "marks_awarded": 1.0, "max_marks": 3.0, "feedback": "Missed transitive dependency."},
                    {"criterion": "Examples, Steps or Diagram/Formula", "marks_awarded": 0.0, "max_marks": 2.0, "feedback": "No example provided."},
                    {"criterion": "Structure & Conclusion", "marks_awarded": 0.5, "max_marks": 1.0, "feedback": "Too brief."},
                ],
                "missing_points": ["Mention 2NF prerequisite", "Explain transitive dependency removal"],
                "factual_issues": [],
                "suggestions": ["Review db_normalization.pdf page 4."],
                "model_answer": "A relation is in 3NF if it is in 2NF and has no transitive dependencies...",
                "reasoning": "AI estimate gives 2/7 due to missing core rule and examples.",
            }
            return SimpleNamespace(text=json.dumps(payload_weak))

    fake_models = _FakeModels()
    monkeypatch.setattr(gemini_service, "_get_client", lambda: SimpleNamespace(models=fake_models))

    strong_r = client.post(
        "/api/v1/evaluator/evaluate",
        json={
            "subject_id": str(subj.id),
            "question_text": "Explain Third Normal Form (3NF).",
            "submission_type": "handwritten",
            "original_image_name": "handwriting.png",
            "extracted_ocr_text": "3NF eliminates transitive dependency",
            "final_answer_text": "COMPLETE_STRONG_ANSWER: 3NF requires 2NF and eliminates transitive dependencies.",
        },
        headers=headers_a,
    )
    assert strong_r.status_code == 201, strong_r.text
    strong_ev = strong_r.json()["evaluation"]
    assert strong_ev["total_marks_awarded"] == 6.5
    assert strong_ev["max_marks"] == 7
    assert "AI estimate" in strong_ev["ai_estimate_label"]
    assert strong_ev["sources"][0]["document_name"] == "db_normalization.pdf"

    weak_r = client.post(
        "/api/v1/evaluator/evaluate",
        json={
            "subject_id": str(subj.id),
            "question_text": "Explain Third Normal Form (3NF).",
            "submission_type": "typed",
            "final_answer_text": "3NF organizes tables.",
        },
        headers=headers_a,
    )
    assert weak_r.status_code == 201, weak_r.text
    weak_ev = weak_r.json()["evaluation"]
    assert weak_ev["total_marks_awarded"] == 2.0
    assert strong_ev["total_marks_awarded"] > weak_ev["total_marks_awarded"]

    # Invalid over-limit LLM output triggers retry once (2 calls) then returns clear 502 error!
    bad_r = client.post(
        "/api/v1/evaluator/evaluate",
        json={
            "subject_id": str(subj.id),
            "question_text": "Explain Third Normal Form (3NF).",
            "final_answer_text": "INVALID_OVER_LIMIT test",
        },
        headers=headers_a,
    )
    assert bad_r.status_code == 502
    assert fake_models.invalid_calls == 2

    # Cross-user isolation
    sub_id = strong_r.json()["id"]
    assert client.get(f"/api/v1/evaluator/submissions/{sub_id}", headers=headers_b).status_code == 404
    assert client.delete(f"/api/v1/evaluator/submissions/{sub_id}", headers=headers_b).status_code == 404


# =============================================================================
# 8D: Smart Syllabus Gap Detector
# =============================================================================

def test_8d_syllabus_gap_synonym_borderline_missing_and_isolation(
    phase8_env, monkeypatch: pytest.MonkeyPatch
) -> None:
    client, db_session = phase8_env
    headers_a, user_a_id = _signup(client, "syl_alice", "syl_alice@example.com")
    headers_b, _ = _signup(client, "syl_bob", "syl_bob@example.com")

    # Note mentions "Steepest Descent Method" (synonym for Gradient Descent) and exact "Backpropagation"
    # Note does NOT mention "Reinforcement Learning"
    subj_a, _, _ = _seed_subject_with_chunks(
        db_session,
        user_id=user_a_id,
        subject_name="Deep Learning",
        doc_name="dl_ch1.pdf",
        chunk_texts=[
            (1, "Backpropagation computes gradients layer by layer through the chain rule.", [1.0, 0.0, 0.0, 0.0]),
            (2, "The Steepest Descent Method updates weights along the negative gradient.", [0.0, 0.85, 0.52, 0.0]),
        ],
    )
    subj_other, _, _ = _seed_subject_with_chunks(
        db_session,
        user_id=user_a_id,
        subject_name="RL Elective",
        doc_name="rl_notes.pdf",
        chunk_texts=[(1, "Reinforcement Learning uses Markov Decision Processes.", [0.0, 0.0, 0.0, 1.0])],
    )

    monkeypatch.setattr(gemini_service, "check_user_ai_rate_limit", lambda uid: None)

    def exact_embed_texts(texts: list[str]) -> list[list[float]]:
        vecs: list[list[float]] = []
        for t in texts:
            if "Backpropagation" in t:
                vecs.append([1.0, 0.0, 0.0, 0.0])
            elif "Gradient Descent" in t:
                vecs.append([0.0, 0.58, 0.0, 0.81])  # dot with [0,0.85,0.52,0]=0.493 -> borderline!
            else:
                vecs.append([0.0, 0.0, 0.0, 1.0])  # sim=0.0 with Deep Learning chunks!
        return vecs

    monkeypatch.setattr(embedding_service, "embed_texts", exact_embed_texts)

    def fake_syllabus_llm(prompt: str, response_schema, **kwargs):
        if response_schema is SyllabusTopicsLLM:
            return SyllabusTopicsLLM.model_validate(
                {
                    "topics": [
                        {"topic_name": "Backpropagation", "unit_label": "Unit 1", "keywords": ["chain rule"]},
                        {
                            "topic_name": "Gradient Descent Optimization",
                            "unit_label": "Unit 1",
                            "keywords": ["steepest descent", "negative gradient"],
                        },
                        {
                            "topic_name": "Reinforcement Learning",
                            "unit_label": "Unit 3",
                            "keywords": ["MDP", "policy gradient"],
                        },
                    ]
                }
            )
        if response_schema is BorderlineCoverageLLM:
            return BorderlineCoverageLLM.model_validate(
                {
                    "status": "Covered",
                    "reason": "Synonym verified: notes cover 'Steepest Descent Method', which corresponds to Gradient Descent Optimization.",
                }
            )
        return response_schema.model_validate(
            {
                "questions": [
                    {
                        "question_text": "What defines a Markov Decision Process in Reinforcement Learning?",
                        "options": ["States, Actions, Rewards, Transitions", "Layers only", "Tokens", "SQL Joins"],
                        "correct_answer": "States, Actions, Rewards, Transitions",
                        "explanation": "An MDP models sequential decision making.",
                        "topic": "Reinforcement Learning",
                        "marks": 1,
                    }
                ]
            }
        )

    monkeypatch.setattr(gemini_service, "generate_json_validated", fake_syllabus_llm)
    monkeypatch.setattr(gemini_service, "generate_text", lambda prompt, **kw: "Foundational RL overview.")

    resp = client.post(
        "/api/v1/syllabus/analyze-text",
        json={
            "subject_id": str(subj_a.id),
            "title": "DL Semester Syllabus",
            "syllabus_text": "Unit 1: Backpropagation, Gradient Descent Optimization. Unit 3: Reinforcement Learning.",
        },
        headers=headers_a,
    )
    assert resp.status_code == 201, resp.text
    body = resp.json()
    assert body["total_topics"] == 3
    by_name = {t["topic_name"]: t for t in body["topics"]}

    assert by_name["Backpropagation"]["status"] == "Covered"
    # Synonym-worded topic verified via borderline LLM check -> NOT falsely marked Missing!
    assert by_name["Gradient Descent Optimization"]["status"] == "Covered"
    assert by_name["Gradient Descent Optimization"]["verification_method"] == "embedding_plus_llm_verification"
    # Absent from Deep Learning even though RL Elective exists! (strict subject scoping)
    assert by_name["Reinforcement Learning"]["status"] == "Missing"
    assert all(e["document_name"] != "rl_notes.pdf" for t in body["topics"] for e in t["evidence_chunks"])

    # Missing topic action endpoints: explain + generate practice question
    rl_id = by_name["Reinforcement Learning"]["id"]
    exp_r = client.post(f"/api/v1/syllabus/topics/{rl_id}/explain", headers=headers_a)
    assert exp_r.status_code == 200
    assert "Foundational RL overview" in exp_r.json()["explanation"]

    q_r = client.post(f"/api/v1/syllabus/topics/{rl_id}/generate-questions?count=1", headers=headers_a)
    assert q_r.status_code == 200
    assert len(q_r.json()["items"]) == 1

    # Cross-user isolation
    syl_id = body["id"]
    assert client.get(f"/api/v1/syllabus/{syl_id}", headers=headers_b).status_code == 404
    assert client.post(f"/api/v1/syllabus/topics/{rl_id}/explain", headers=headers_b).status_code == 404
    assert client.delete(f"/api/v1/syllabus/{syl_id}", headers=headers_b).status_code == 404
    assert subj_other.id != subj_a.id
