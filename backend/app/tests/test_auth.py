"""Phase 1 authentication API tests."""

import os

os.environ.setdefault("DATABASE_URL", "sqlite+pysqlite:///:memory:")
os.environ.setdefault("JWT_SECRET_KEY", "test-only-secret-key-at-least-32-characters-long")
os.environ.setdefault("APP_ENV", "test")

import pytest
from fastapi.testclient import TestClient
from sqlalchemy import create_engine
from sqlalchemy.orm import Session, sessionmaker
from sqlalchemy.pool import StaticPool

from app.core.database import Base, get_db
from app.main import app


@pytest.fixture()
def client():
    """Provide a TestClient backed by an isolated in-memory SQLite database."""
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

    app.dependency_overrides[get_db] = override_get_db
    with TestClient(app) as test_client:
        yield test_client
    app.dependency_overrides.clear()
    Base.metadata.drop_all(bind=engine)


def _create_user(
    client: TestClient,
    *,
    username: str = "priya_learner",
    email: str = "Priya@Example.com",
    password: str = "StrongPassword!1",
):
    return client.post(
        "/api/v1/auth/signup",
        json={"username": username, "email": email, "password": password},
    )


def test_signup_success(client: TestClient) -> None:
    res = _create_user(client)
    assert res.status_code == 201
    data = res.json()
    assert data["user"]["username"] == "priya_learner"
    assert data["user"]["email"] == "priya@example.com"
    assert "password_hash" not in data["user"]
    assert data["access_token"]
    assert data["refresh_token"]
    assert data["token_type"] == "bearer"


def test_login_by_username(client: TestClient) -> None:
    _create_user(client)
    res = client.post(
        "/api/v1/auth/login",
        json={"identifier": "priya_learner", "password": "StrongPassword!1", "remember_me": True},
    )
    assert res.status_code == 200
    data = res.json()
    assert data["user"]["username"] == "priya_learner"
    assert data["access_token"]
    assert data["refresh_token"]


def test_login_by_email(client: TestClient) -> None:
    _create_user(client)
    res = client.post(
        "/api/v1/auth/login",
        json={"identifier": "PRIYA@example.com", "password": "StrongPassword!1"},
    )
    assert res.status_code == 200
    assert res.json()["user"]["email"] == "priya@example.com"


def test_login_wrong_password(client: TestClient) -> None:
    _create_user(client)
    res = client.post(
        "/api/v1/auth/login",
        json={"identifier": "priya_learner", "password": "WrongPassword!1"},
    )
    assert res.status_code == 401


def test_signup_duplicate_email(client: TestClient) -> None:
    assert _create_user(client).status_code == 201
    res = _create_user(client, username="another_user", email="PRIYA@example.com")
    assert res.status_code == 409


def test_signup_duplicate_username(client: TestClient) -> None:
    assert _create_user(client).status_code == 201
    res = _create_user(client, username="PRIYA_LEARNER", email="other@example.com")
    assert res.status_code == 409


@pytest.mark.parametrize(
    "weak_password",
    [
        "Sh!1a",          # too short
        "abc",            # too short & missing rules
        "lowercaseonly!1",# no uppercase
        "UPPERCASEONLY!1",# no lowercase
        "NoDigitsHere!",  # no digit
        "NoSpecialChar1", # no special char
        "Has Space!1A",   # space disallowed
    ],
)
def test_signup_weak_password(client: TestClient, weak_password: str) -> None:
    res = _create_user(
        client,
        username="weak_tester",
        email="weak@example.com",
        password=weak_password,
    )
    assert res.status_code == 422


def test_protected_route_without_token(client: TestClient) -> None:
    res = client.get("/api/v1/auth/me")
    assert res.status_code == 401


def test_auth_me_with_valid_token(client: TestClient) -> None:
    signup_data = _create_user(client).json()
    res = client.get(
        "/api/v1/auth/me",
        headers={"Authorization": f"Bearer {signup_data['access_token']}"},
    )
    assert res.status_code == 200
    body = res.json()
    assert body["username"] == "priya_learner"
    assert body["email"] == "priya@example.com"
    assert "password_hash" not in body


def test_token_refresh_and_logout_revocation(client: TestClient) -> None:
    signup_data = _create_user(client).json()
    refresh_token = signup_data["refresh_token"]

    # Refresh rotates token
    refresh_res = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": refresh_token},
    )
    assert refresh_res.status_code == 200
    rotated = refresh_res.json()
    assert rotated["access_token"]
    assert rotated["refresh_token"] != refresh_token

    # Logout revokes current refresh token
    logout_res = client.post(
        "/api/v1/auth/logout",
        json={"refresh_token": rotated["refresh_token"]},
    )
    assert logout_res.status_code == 200

    # Refresh with revoked token fails
    reused_res = client.post(
        "/api/v1/auth/refresh",
        json={"refresh_token": rotated["refresh_token"]},
    )
    assert reused_res.status_code == 401
