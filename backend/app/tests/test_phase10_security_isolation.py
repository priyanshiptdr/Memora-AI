"""Phase 10 security, router authentication audit, CORS, log redaction, and cross-router isolation tests."""

import logging
import os
import re
import uuid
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
from app.core.logging import SensitiveDataFilter
from app.main import app


@pytest.fixture()
def phase10_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    upload_dir = tmp_path / "uploads"
    upload_dir.mkdir(parents=True, exist_ok=True)
    monkeypatch.setenv("UPLOAD_DIR", str(upload_dir))
    monkeypatch.setenv("ML_MODEL_DIR", str(tmp_path / "ml_artifacts"))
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
        yield client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)
    get_settings.cache_clear()


def test_every_authenticated_router_rejects_missing_token(phase10_env: TestClient) -> None:
    """Every non-public API route discovered via OpenAPI schema must reject unauthenticated calls (401)."""
    public_paths = {
        "/api/v1/health",
        "/api/v1/auth/signup",
        "/api/v1/auth/login",
        "/api/v1/auth/refresh",
        "/api/v1/auth/logout",
    }
    dummy_uuid = str(uuid.uuid4())
    checked = 0
    schema = app.openapi()

    for raw_path, operations in schema.get("paths", {}).items():
        if not raw_path.startswith("/api/v1") or raw_path in public_paths:
            continue

        resolved_path = re.sub(r"\{[^}]+\}", dummy_uuid, raw_path)
        for method in sorted(operations.keys()):
            if method.lower() not in {"get", "post", "put", "patch", "delete"}:
                continue
            resp = phase10_env.request(method.upper(), resolved_path)
            assert resp.status_code == 401, (
                f"Route {method.upper()} {raw_path} returned {resp.status_code} instead of 401 without auth"
            )
            checked += 1

    assert checked >= 55  # Ensures comprehensive coverage across all 10 phases


def test_cors_blocks_unlisted_origins_and_logging_redacts_secrets(phase10_env: TestClient) -> None:
    # Unlisted malicious origin must never receive Access-Control-Allow-Origin
    resp = phase10_env.options(
        "/api/v1/health",
        headers={
            "Origin": "https://evil-attacker.example",
            "Access-Control-Request-Method": "GET",
        },
    )
    assert resp.headers.get("access-control-allow-origin") != "https://evil-attacker.example"
    assert resp.headers.get("access-control-allow-origin") != "*"

    # Log filter must redact bearer tokens, Gemini keys, and passwords
    filt = SensitiveDataFilter()
    record = logging.LogRecord(
        name="memora.security_test",
        level=logging.INFO,
        pathname=__file__,
        lineno=1,
        msg="Authorization: Bearer super.secret.jwt gemini_api_key=AIzaFakeSecret123 password=MySecretPass!",
        args=(),
        exc_info=None,
    )
    assert filt.filter(record) is True
    assert "super.secret.jwt" not in record.msg
    assert "AIzaFakeSecret123" not in record.msg
    assert "MySecretPass!" not in record.msg
    assert "[REDACTED]" in record.msg
