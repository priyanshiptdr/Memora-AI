"""Phase 2 tests for subjects, units, upload validation, extraction, OCR fallback, and cross-user isolation."""

import io
import os
import uuid
from pathlib import Path

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-at-least-32-characters-long")
os.environ.setdefault("APP_ENV", "test")

import fitz
import pytest
from docx import Document as DocxDocument
from fastapi.testclient import TestClient
from PIL import Image
from pptx import Presentation
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.config import get_settings
from app.core.database import Base, get_db
from app.main import app
from app.services import gemini_service
from app.services.document_service import process_document
from app.tasks import document_tasks


@pytest.fixture()
def test_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    """Provide isolated SQLite DB, temp upload directory, and eager in-process Celery dispatch."""
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)

    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("MAX_UPLOAD_SIZE_MB", "1")
    get_settings.cache_clear()

    engine = create_engine(
        "sqlite+pysqlite:///:memory:",
        connect_args={"check_same_thread": False},
        poolclass=StaticPool,
        future=True,
    )
    TestingSessionLocal = sessionmaker(
        bind=engine,
        autoflush=False,
        autocommit=False,
        expire_on_commit=False,
    )
    Base.metadata.create_all(bind=engine)

    def override_get_db():
        db: Session = TestingSessionLocal()
        try:
            yield db
        finally:
            db.close()

    # Run document processing eagerly against the test session instead of requiring a live Redis broker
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

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as client:
        yield client, upload_dir, TestingSessionLocal
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    get_settings.cache_clear()


def _signup_and_headers(client: TestClient, username: str, email: str) -> dict[str, str]:
    res = client.post(
        "/api/v1/auth/signup",
        json={"username": username, "email": email, "password": "StrongPassword!1"},
    )
    assert res.status_code == 201
    token = res.json()["access_token"]
    return {"Authorization": f"Bearer {token}"}


def _make_pdf_bytes(text_pages: list[str]) -> bytes:
    doc = fitz.open()
    for text in text_pages:
        page = doc.new_page()
        if text:
            page.insert_text((72, 72), text)
    data = doc.tobytes()
    doc.close()
    return data


def _make_pptx_bytes() -> bytes:
    prs = Presentation()
    slide1 = prs.slides.add_slide(prs.slide_layouts[1])
    slide1.shapes.title.text = "Slide One Title"
    slide1.placeholders[1].text = "Binary Search Trees"
    slide1.notes_slide.notes_text_frame.text = "Remember O(log n) average lookup"

    slide2 = prs.slides.add_slide(prs.slide_layouts[1])
    slide2.shapes.title.text = "Slide Two Title"
    slide2.placeholders[1].text = "AVL Rotations"

    buf = io.BytesIO()
    prs.save(buf)
    return buf.getvalue()


def _make_docx_bytes() -> bytes:
    doc = DocxDocument()
    doc.add_paragraph("Chapter 1: Operating Systems")
    doc.add_page_break()
    doc.add_paragraph("Chapter 2: Process Scheduling")
    buf = io.BytesIO()
    doc.save(buf)
    return buf.getvalue()


def _make_png_bytes() -> bytes:
    img = Image.new("RGB", (120, 60), color="white")
    buf = io.BytesIO()
    img.save(buf, format="PNG")
    return buf.getvalue()


def _make_jpeg_bytes() -> bytes:
    img = Image.new("RGB", (120, 60), color="white")
    buf = io.BytesIO()
    img.save(buf, format="JPEG")
    return buf.getvalue()


def test_subjects_and_units_crud_and_cascade_file_cleanup(test_env) -> None:
    client, upload_dir, _ = test_env
    headers = _signup_and_headers(client, "alice", "alice@example.com")

    sub_res = client.post(
        "/api/v1/subjects",
        headers=headers,
        json={"name": "Algorithms", "code": "CS301", "description": "Core DSA"},
    )
    assert sub_res.status_code == 201
    subject_id = sub_res.json()["id"]

    unit_res = client.post(
        f"/api/v1/subjects/{subject_id}/units",
        headers=headers,
        json={"name": "Unit 1: Graphs", "order_index": 1},
    )
    assert unit_res.status_code == 201
    unit_id = unit_res.json()["id"]

    # Upload a TXT doc into the unit
    upload_res = client.post(
        f"/api/v1/subjects/{subject_id}/documents/upload",
        headers=headers,
        data={"unit_id": unit_id},
        files=[("files", ("notes.txt", b"Dijkstra shortest path algorithm\n", "text/plain"))],
    )
    assert upload_res.status_code == 201
    doc_id = upload_res.json()["uploaded"][0]["id"]

    # Verify stored file exists on disk
    stored_files = list(upload_dir.rglob("*.txt"))
    assert len(stored_files) == 1

    # Delete unit leaves document intact inside subject as unassigned
    del_unit = client.delete(f"/api/v1/subjects/{subject_id}/units/{unit_id}", headers=headers)
    assert del_unit.status_code == 200
    doc_after_unit_del = client.get(f"/api/v1/documents/{doc_id}", headers=headers)
    assert doc_after_unit_del.status_code == 200
    assert doc_after_unit_del.json()["unit_id"] is None

    # Delete subject removes document AND stored file on disk
    del_sub = client.delete(f"/api/v1/subjects/{subject_id}", headers=headers)
    assert del_sub.status_code == 200
    assert list(upload_dir.rglob("*.txt")) == []
    assert client.get(f"/api/v1/documents/{doc_id}", headers=headers).status_code == 404


def test_multiformat_extraction_search_filters_replace_and_preview(test_env) -> None:
    client, _, _ = test_env
    headers = _signup_and_headers(client, "bob_study", "bob@example.com")

    sub_id = client.post("/api/v1/subjects", headers=headers, json={"name": "Systems"}).json()["id"]
    unit_id = client.post(
        f"/api/v1/subjects/{sub_id}/units", headers=headers, json={"name": "Module 1"}
    ).json()["id"]

    pdf_bytes = _make_pdf_bytes(["PDF Page 1: Virtual Memory", "PDF Page 2: Paging Tables"])
    pptx_bytes = _make_pptx_bytes()
    docx_bytes = _make_docx_bytes()
    txt_bytes = b"Plain text study note-\nbreak cleaned."

    upload_res = client.post(
        f"/api/v1/subjects/{sub_id}/documents/upload",
        headers=headers,
        data={"unit_id": unit_id},
        files=[
            ("files", ("lecture.pdf", pdf_bytes, "application/pdf")),
            (
                "files",
                (
                    "slides.pptx",
                    pptx_bytes,
                    "application/vnd.openxmlformats-officedocument.presentationml.presentation",
                ),
            ),
            (
                "files",
                (
                    "handout.docx",
                    docx_bytes,
                    "application/vnd.openxmlformats-officedocument.wordprocessingml.document",
                ),
            ),
            ("files", ("summary.txt", txt_bytes, "text/plain")),
        ],
    )
    assert upload_res.status_code == 201
    body = upload_res.json()
    assert len(body["uploaded"]) == 4
    assert body["errors"] == []

    by_name = {item["original_name"]: item for item in body["uploaded"]}
    assert by_name["lecture.pdf"]["status"] == "Processed"
    assert by_name["lecture.pdf"]["page_count"] == 2
    assert by_name["slides.pptx"]["status"] == "Processed"
    assert by_name["slides.pptx"]["page_count"] == 2
    assert by_name["handout.docx"]["status"] == "Processed"
    assert by_name["handout.docx"]["page_count"] == 2
    assert by_name["summary.txt"]["status"] == "Processed"

    # Verify extracted page citations for PDF and PPTX
    pdf_pages = client.get(f"/api/v1/documents/{by_name['lecture.pdf']['id']}/pages", headers=headers).json()
    assert "Virtual Memory" in pdf_pages["pages"][0]["text_content"]
    assert "Paging Tables" in pdf_pages["pages"][1]["text_content"]

    pptx_pages = client.get(f"/api/v1/documents/{by_name['slides.pptx']['id']}/pages", headers=headers).json()
    assert "Speaker notes: Remember O(log n)" in pptx_pages["pages"][0]["text_content"]

    # Preview & search & type filter
    preview_res = client.get(f"/api/v1/documents/{by_name['lecture.pdf']['id']}/preview", headers=headers)
    assert preview_res.status_code == 200
    assert preview_res.headers["content-type"].startswith("application/pdf")

    filtered = client.get(
        "/api/v1/documents",
        headers=headers,
        params={"subject_id": sub_id, "file_type": "pptx", "search": "slides"},
    ).json()
    assert filtered["total"] == 1
    assert filtered["items"][0]["original_name"] == "slides.pptx"

    # Replace TXT document
    replaced = client.put(
        f"/api/v1/documents/{by_name['summary.txt']['id']}/replace",
        headers=headers,
        files={"file": ("summary_v2.txt", b"Updated summary content", "text/plain")},
    )
    assert replaced.status_code == 200
    assert replaced.json()["original_name"] == "summary_v2.txt"
    assert replaced.json()["status"] == "Processed"


def test_scanned_pdf_and_image_ocr_fallback(test_env, monkeypatch: pytest.MonkeyPatch) -> None:
    client, _, _ = test_env
    headers = _signup_and_headers(client, "ocr_user", "ocr@example.com")
    sub_id = client.post("/api/v1/subjects", headers=headers, json={"name": "Physics"}).json()["id"]

    # Simulate OCR output when Tesseract binary is invoked on scanned PDF / image
    monkeypatch.setattr(
        "app.services.ocr_service.pytesseract.image_to_string",
        lambda _img: "Newton Second Law F equals ma",
    )

    scanned_pdf = _make_pdf_bytes([""])  # blank selectable text triggers 200 DPI pixmap -> OCR
    photo_png = _make_png_bytes()
    photo_jpg = _make_jpeg_bytes()

    res = client.post(
        f"/api/v1/subjects/{sub_id}/documents/upload",
        headers=headers,
        files=[
            ("files", ("scanned.pdf", scanned_pdf, "application/pdf")),
            ("files", ("whiteboard.png", photo_png, "image/png")),
            ("files", ("notebook.jpg", photo_jpg, "image/jpeg")),
        ],
    )
    assert res.status_code == 201
    uploaded = {d["original_name"]: d for d in res.json()["uploaded"]}
    assert uploaded["scanned.pdf"]["status"] == "Processed"
    assert uploaded["whiteboard.png"]["status"] == "Processed"
    assert uploaded["notebook.jpg"]["status"] == "Processed"

    ocr_pages = client.get(f"/api/v1/documents/{uploaded['scanned.pdf']['id']}/pages", headers=headers).json()
    assert "Newton Second Law" in ocr_pages["pages"][0]["text_content"]


def test_upload_security_rejects_renamed_exe_oversize_duplicate_and_corrupt_fails(test_env) -> None:
    client, _, _ = test_env
    headers = _signup_and_headers(client, "sec_user", "sec@example.com")
    sub_id = client.post("/api/v1/subjects", headers=headers, json={"name": "Security"}).json()["id"]

    # 1. Renamed .exe disguised as .pdf
    exe_res = client.post(
        f"/api/v1/subjects/{sub_id}/documents/upload",
        headers=headers,
        files=[("files", ("evil.pdf", b"MZ\x90\x00\x03\x00\x00\x00fake_pe", "application/pdf"))],
    )
    assert exe_res.status_code == 422

    # 2. Oversize file (> 1 MB configured in test_env)
    oversize = b"%PDF-1.4\n" + (b"A" * (1024 * 1024 + 100))
    big_res = client.post(
        f"/api/v1/subjects/{sub_id}/documents/upload",
        headers=headers,
        files=[("files", ("huge.pdf", oversize, "application/pdf"))],
    )
    assert big_res.status_code == 422

    # 3. Duplicate file by SHA-256 hash
    sample = b"Unique study material content for hashing test"
    first_up = client.post(
        f"/api/v1/subjects/{sub_id}/documents/upload",
        headers=headers,
        files=[("files", ("first.txt", sample, "text/plain"))],
    )
    assert first_up.status_code == 201

    dup_up = client.post(
        f"/api/v1/subjects/{sub_id}/documents/upload",
        headers=headers,
        files=[("files", ("second_copy.txt", sample, "text/plain"))],
    )
    assert dup_up.status_code == 409

    # 4. Corrupt PDF passes header check -> ends in "Failed" with readable error
    corrupt_pdf = b"%PDF-1.4\n%%corrupted_stream_without_xref"
    corrupt_res = client.post(
        f"/api/v1/subjects/{sub_id}/documents/upload",
        headers=headers,
        files=[("files", ("corrupt.pdf", corrupt_pdf, "application/pdf"))],
    )
    assert corrupt_res.status_code == 201
    corrupt_doc = corrupt_res.json()["uploaded"][0]
    assert corrupt_doc["status"] == "Failed"
    assert corrupt_doc["error_message"]


def test_cross_user_isolation_for_subjects_units_and_documents(test_env) -> None:
    client, _, _ = test_env
    headers_a = _signup_and_headers(client, "user_a", "a@example.com")
    headers_b = _signup_and_headers(client, "user_b", "b@example.com")

    sub_a = client.post("/api/v1/subjects", headers=headers_a, json={"name": "Private A"}).json()["id"]
    unit_a = client.post(
        f"/api/v1/subjects/{sub_a}/units", headers=headers_a, json={"name": "Unit A"}
    ).json()["id"]
    doc_a = client.post(
        f"/api/v1/subjects/{sub_a}/documents/upload",
        headers=headers_a,
        files=[("files", ("secret_a.txt", b"User A confidential notes", "text/plain"))],
    ).json()["uploaded"][0]["id"]

    # User B cannot see User A's subjects or documents in listings
    assert client.get("/api/v1/subjects", headers=headers_b).json()["total"] == 0
    assert client.get("/api/v1/documents", headers=headers_b).json()["total"] == 0

    # User B gets 404 on every direct access to User A's resources
    assert client.get(f"/api/v1/subjects/{sub_a}", headers=headers_b).status_code == 404
    assert client.patch(f"/api/v1/subjects/{sub_a}", headers=headers_b, json={"name": "Hack"}).status_code == 404
    assert client.delete(f"/api/v1/subjects/{sub_a}", headers=headers_b).status_code == 404
    assert client.get(f"/api/v1/subjects/{sub_a}/units", headers=headers_b).status_code == 404
    assert client.patch(
        f"/api/v1/subjects/{sub_a}/units/{unit_a}", headers=headers_b, json={"name": "Hack"}
    ).status_code == 404
    assert client.post(
        f"/api/v1/subjects/{sub_a}/documents/upload",
        headers=headers_b,
        files=[("files", ("b.txt", b"hi", "text/plain"))],
    ).status_code == 404
    assert client.get(f"/api/v1/documents/{doc_a}", headers=headers_b).status_code == 404
    assert client.get(f"/api/v1/documents/{doc_a}/pages", headers=headers_b).status_code == 404
    assert client.get(f"/api/v1/documents/{doc_a}/preview", headers=headers_b).status_code == 404
    assert client.get(f"/api/v1/documents/{doc_a}/download", headers=headers_b).status_code == 404
    assert client.post(f"/api/v1/documents/{doc_a}/reprocess", headers=headers_b).status_code == 404
    assert client.delete(f"/api/v1/documents/{doc_a}", headers=headers_b).status_code == 404


def test_alembic_migrations_have_single_head() -> None:
    from alembic.config import Config
    from alembic.script import ScriptDirectory

    backend_dir = Path(__file__).resolve().parents[2]
    cfg = Config(str(backend_dir / "alembic.ini"))
    cfg.set_main_option("script_location", str(backend_dir / "alembic"))
    script = ScriptDirectory.from_config(cfg)
    heads = script.get_heads()
    assert heads == ["0012_phase10_perf_indexes"]

