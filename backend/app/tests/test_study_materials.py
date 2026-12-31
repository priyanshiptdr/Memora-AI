"""Phase 4 tests for study material generation, map-reduce, MCQ validation, PDF export, and isolation."""

import os
import uuid
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-at-least-32-characters-long")
os.environ.setdefault("APP_ENV", "test")

import fitz
import pytest
from fastapi.testclient import TestClient
from pydantic import ValidationError
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.main import app
from app.schemas.study_material import (
    GeneratedStudyMaterialLLM,
    MapChunkSummaryLLM,
)
from app.services import gemini_service
from app.services.document_service import process_document
from app.tasks import document_tasks


@pytest.fixture()
def phase4_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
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
        yield client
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


def test_generators_across_doc_unit_subject_mapreduce_and_pdf_export(
    phase4_env: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = phase4_env
    headers_a = _signup(client, "alice_sm", "alice_sm@example.com")
    headers_b = _signup(client, "bob_sm", "bob_sm@example.com")

    sub_a = client.post("/api/v1/subjects", headers=headers_a, json={"name": "DBMS"}).json()["id"]
    sub_b = client.post("/api/v1/subjects", headers=headers_a, json={"name": "Chemistry"}).json()["id"]

    # Empty subject returns 422 cleanly
    empty_res = client.post(
        "/api/v1/study-materials/generate",
        headers=headers_a,
        json={"subject_id": sub_a, "material_type": "short_summary"},
    )
    assert empty_res.status_code == 422

    unit_1 = client.post(
        f"/api/v1/subjects/{sub_a}/units", headers=headers_a, json={"name": "Unit 1"}
    ).json()["id"]

    doc_1 = client.post(
        f"/api/v1/subjects/{sub_a}/documents/upload",
        headers=headers_a,
        data={"unit_id": unit_1},
        files=[("files", ("normalization.txt", b"BCNF eliminates transitive and partial dependencies in relational schemas.", "text/plain"))],
    ).json()["uploaded"][0]["id"]

    client.post(
        f"/api/v1/subjects/{sub_b}/documents/upload",
        headers=headers_a,
        files=[("files", ("chem.txt", b"Covalent bonds share electron pairs between atoms.", "text/plain"))],
    )

    observed_prompts: list[str] = []

    def fake_json_validated(prompt: str, schema_cls, *, system_instruction=None, user_id=None):
        observed_prompts.append(prompt)
        if schema_cls is MapChunkSummaryLLM:
            return MapChunkSummaryLLM(key_points=["BCNF ensures every determinant is a candidate key."])
        if schema_cls is GeneratedStudyMaterialLLM:
            return GeneratedStudyMaterialLLM(
                title="BCNF Normalization Notes",
                content_markdown="# BCNF Overview\n- Every determinant must be a candidate key.\n- Prevents update anomalies.",
                key_highlights=["Eliminates redundancy"],
            )
        return schema_cls.model_validate(
            {
                "questions": [
                    {
                        "topic": "Normalization",
                        "question_text": "Which normal form requires every determinant to be a candidate key?",
                        "options": ["1NF", "2NF", "3NF", "BCNF"],
                        "correct_answer": "BCNF",
                        "explanation": "BCNF strengthens 3NF by requiring every non-trivial FD determinant to be a superkey.",
                        "marks": 1,
                    }
                ]
            }
        )

    monkeypatch.setattr(gemini_service, "generate_json_validated", fake_json_validated)

    # 1. Single document scope
    s_doc = client.post(
        "/api/v1/study-materials/generate",
        headers=headers_a,
        json={"subject_id": sub_a, "document_id": doc_1, "material_type": "chapter_notes"},
    )
    assert s_doc.status_code == 201
    summary_id = s_doc.json()["id"]
    assert "Covalent bonds" not in observed_prompts[-1]

    # 2. Unit scope
    s_unit = client.post(
        "/api/v1/study-materials/generate",
        headers=headers_a,
        json={"subject_id": sub_a, "unit_id": unit_1, "material_type": "formula_sheet"},
    )
    assert s_unit.status_code == 201

    # 3. Whole subject scope + Map-Reduce path triggered (upload >4000 chars of material)
    large_text = ("BCNF requires every determinant to be a candidate key in relational schemas. " * 70).encode()
    client.post(
        f"/api/v1/subjects/{sub_a}/documents/upload",
        headers=headers_a,
        files=[("files", ("large_bcnf.txt", large_text, "text/plain"))],
    )
    monkeypatch.setenv("MAP_REDUCE_CHAR_THRESHOLD", "4000")
    monkeypatch.setenv("MAP_REDUCE_BATCH_CHARS", "2500")
    get_settings.cache_clear()
    s_subj = client.post(
        "/api/v1/study-materials/generate",
        headers=headers_a,
        json={"subject_id": sub_a, "material_type": "revision_notes"},
    )
    assert s_subj.status_code == 201
    assert s_subj.json()["structured_payload"]["map_reduce_used"] is True

    # 4. PDF Export opens with PyMuPDF and contains generated text
    pdf_res = client.get(f"/api/v1/study-materials/{summary_id}/export/pdf", headers=headers_a)
    assert pdf_res.status_code == 200
    assert pdf_res.headers["content-type"].startswith("application/pdf")
    assert pdf_res.content.startswith(b"%PDF-")

    pdf_doc = fitz.open(stream=pdf_res.content, filetype="pdf")
    extracted_pdf_text = "\n".join(page.get_text("text") for page in pdf_doc)
    pdf_doc.close()
    assert "BCNF Normalization Notes" in extracted_pdf_text
    assert "candidate key" in extracted_pdf_text

    # 5. Regenerate & Question Bank generation
    regen = client.post(f"/api/v1/study-materials/{summary_id}/regenerate", headers=headers_a)
    assert regen.status_code == 200

    q_res = client.post(
        "/api/v1/questions/generate",
        headers=headers_a,
        json={"subject_id": sub_a, "question_type": "mcq", "difficulty": "Medium", "count": 1},
    )
    assert q_res.status_code == 201
    q_id = q_res.json()["items"][0]["id"]

    # 6. Cross-user isolation
    assert client.get("/api/v1/study-materials", headers=headers_b).json()["total"] == 0
    assert client.get(f"/api/v1/study-materials/{summary_id}", headers=headers_b).status_code == 404
    assert client.get(f"/api/v1/study-materials/{summary_id}/export/pdf", headers=headers_b).status_code == 404
    assert client.delete(f"/api/v1/study-materials/{summary_id}", headers=headers_b).status_code == 404
    assert client.delete(f"/api/v1/questions/{q_id}", headers=headers_b).status_code == 404


def test_mcq_schema_validation_rejects_malformed_llm_response(
    phase4_env: TestClient, monkeypatch: pytest.MonkeyPatch
) -> None:
    client = phase4_env
    headers = _signup(client, "mcq_guard", "mcq_guard@example.com")
    sub_id = client.post("/api/v1/subjects", headers=headers, json={"name": "OS"}).json()["id"]
    client.post(
        f"/api/v1/subjects/{sub_id}/documents/upload",
        headers=headers,
        files=[("files", ("os.txt", b"Deadlock requires mutual exclusion, hold and wait, no preemption, circular wait.", "text/plain"))],
    )

    def fake_bad_json(_prompt: str, schema_cls, **_kwargs):
        # Attempt to validate invalid MCQ (only 2 options + mismatched answer)
        try:
            return schema_cls.model_validate(
                {
                    "questions": [
                        {
                            "topic": "Deadlocks",
                            "question_text": "Which is not a Coffman condition?",
                            "options": ["A", "B"],
                            "correct_answer": "Z",
                            "explanation": "Invalid output from LLM.",
                            "marks": 1,
                        }
                    ]
                }
            )
        except ValidationError as exc:
            raise gemini_service.GeminiServiceError(f"AI returned invalid structured output: {exc}")

    monkeypatch.setattr(gemini_service, "generate_json_validated", fake_bad_json)

    res = client.post(
        "/api/v1/questions/generate",
        headers=headers,
        json={"subject_id": sub_id, "question_type": "mcq", "count": 1},
    )
    assert res.status_code == 502
    assert client.get("/api/v1/questions", headers=headers).json()["total"] == 0
