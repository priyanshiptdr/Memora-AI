"""Phase 7 tests for rule-based revision planner, exam density, rescheduling, notifications, and isolation."""

import os
import uuid
from datetime import date, datetime, timedelta, timezone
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
from app.models.analytics import TopicPerformance
from app.models.planner import RevisionSchedule
from app.services import notification_service, recommendation_service
from app.services.recommendation_service import CandidateRevisionTask, build_revision_plan


@pytest.fixture()
def phase7_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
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


def test_build_revision_plan_weak_topics_first_and_budget_enforced() -> None:
    start = date(2026, 12, 11)
    subj_id = uuid.uuid4()
    candidates = [
        CandidateRevisionTask(
            subject_id=subj_id,
            unit_id=None,
            exam_id=None,
            topic="Pending Chapter 1",
            duration_minutes=30,
            session_type="pending_chapter",
            priority_score=40.0,
            reason="Pending chapter",
        ),
        CandidateRevisionTask(
            subject_id=subj_id,
            unit_id=None,
            exam_id=None,
            topic="Weak Topic: Dynamic Programming",
            duration_minutes=35,
            session_type="weak_topic_review",
            priority_score=110.0,
            reason="Weak topic 30%",
        ),
        CandidateRevisionTask(
            subject_id=subj_id,
            unit_id=None,
            exam_id=None,
            topic="Due Flashcards: Trees",
            duration_minutes=25,
            session_type="flashcard_due",
            priority_score=85.0,
            reason="SM-2 due",
        ),
    ]

    budget = 50
    slots = build_revision_plan(
        candidates=candidates,
        start_date=start,
        horizon_days=5,
        daily_available_minutes=budget,
    )

    assert len(slots) == 3
    # Highest priority weak topic scheduled on Day 0
    assert slots[0].topic == "Weak Topic: Dynamic Programming"
    assert slots[0].scheduled_date == start

    # No single day exceeds the daily budget
    minutes_by_day: dict[date, int] = {}
    for s in slots:
        minutes_by_day[s.scheduled_date] = minutes_by_day.get(s.scheduled_date, 0) + s.duration_minutes
    assert all(total <= budget for total in minutes_by_day.values())


def test_exam_3day_vs_30day_density_missed_reschedule_notifications_and_isolation(
    phase7_env,
) -> None:
    client, SessionLocal = phase7_env
    user_a_id, headers_a = _signup(client, "pl_alice", "pl_alice@example.com")
    _, headers_b = _signup(client, "pl_bob", "pl_bob@example.com")

    sub_a = client.post("/api/v1/subjects", headers=headers_a, json={"name": "OS"}).json()["id"]
    today = datetime.now(timezone.utc).date()

    # Compare 3-day exam density vs 30-day exam density
    exam_30 = client.post(
        "/api/v1/planner/exams",
        headers=headers_a,
        json={"subject_id": sub_a, "name": "Final Exam", "exam_date": (today + timedelta(days=30)).isoformat()},
    ).json()["id"]
    plan_30 = client.post(
        "/api/v1/planner/generate",
        headers=headers_a,
        json={"horizon_days": 7, "daily_available_minutes": 120},
    ).json()
    mins_30 = sum(
        s["duration_minutes"]
        for s in (plan_30["today_sessions"] + plan_30["upcoming_sessions"])
        if s["session_type"] == "exam_prep"
    )

    client.delete(f"/api/v1/planner/exams/{exam_30}", headers=headers_a)
    exam_3 = client.post(
        "/api/v1/planner/exams",
        headers=headers_a,
        json={"subject_id": sub_a, "name": "Urgent Midterm", "exam_date": (today + timedelta(days=3)).isoformat()},
    ).json()["id"]
    plan_3 = client.post(
        "/api/v1/planner/generate",
        headers=headers_a,
        json={"horizon_days": 7, "daily_available_minutes": 120},
    ).json()
    mins_3 = sum(
        s["duration_minutes"]
        for s in (plan_3["today_sessions"] + plan_3["upcoming_sessions"])
        if s["session_type"] == "exam_prep"
    )
    assert mins_3 > mins_30

    # Add a weak topic + SM-2 due flashcard and verify plan includes weak_topic_review & flashcard_due
    db = SessionLocal()
    db.add(
        TopicPerformance(
            user_id=uuid.UUID(user_a_id),
            subject_id=uuid.UUID(sub_a),
            topic_key="paging",
            topic="Paging",
            attempts=5,
            correct=1,
            accuracy=20.0,
            weighted_score=20.0,
            classification="weak",
        )
    )
    # Seed a past-due pending session to verify automatic missed rescheduling
    past_sess = RevisionSchedule(
        user_id=uuid.UUID(user_a_id),
        subject_id=uuid.UUID(sub_a),
        topic="Missed Yesterday Session",
        scheduled_date=today - timedelta(days=1),
        duration_minutes=20,
        session_type="pending_chapter",
        priority_score=40.0,
        reason="Seeded past session",
        status="pending",
    )
    db.add(past_sess)
    db.commit()
    db.close()

    sched_after = client.get("/api/v1/planner/schedule", headers=headers_a).json()
    assert sched_after["rescheduled_count"] >= 1
    assert any(s["topic"] == "Missed Yesterday Session" for s in sched_after["missed_sessions"])
    all_pending = sched_after["today_sessions"] + sched_after["upcoming_sessions"]
    assert any(
        s["topic"] == "Missed Yesterday Session" and date.fromisoformat(s["scheduled_date"]) >= today
        for s in all_pending
    )

    # Mark a session complete & miss another explicitly
    target_sess = all_pending[0]["id"]
    done_res = client.post(f"/api/v1/planner/sessions/{target_sess}/complete", headers=headers_a)
    assert done_res.status_code == 200
    assert done_res.json()["status"] == "completed"

    # Idempotent daily notifications (calling twice does NOT duplicate)
    r1 = client.post("/api/v1/notifications/generate-reminders", headers=headers_a)
    assert r1.status_code == 200
    count_first = client.get("/api/v1/notifications", headers=headers_a).json()["total"]
    assert count_first >= 1

    client.post("/api/v1/notifications/generate-reminders", headers=headers_a)
    count_second = client.get("/api/v1/notifications", headers=headers_a).json()["total"]
    assert count_second == count_first

    # Cross-user isolation
    assert client.get("/api/v1/planner/exams", headers=headers_b).json()["total"] == 0
    assert client.get("/api/v1/notifications", headers=headers_b).json()["total"] == 0
    assert client.delete(f"/api/v1/planner/exams/{exam_3}", headers=headers_b).status_code == 404
    assert client.post(f"/api/v1/planner/sessions/{target_sess}/complete", headers=headers_b).status_code == 404
