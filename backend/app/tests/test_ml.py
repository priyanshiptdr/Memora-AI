"""Phase 9 ML tests: reproducibility, baseline comparison, cold-start fallback, planner/path integration, and isolation."""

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
from app.ml.train import train_all_models
from app.models.analytics import StudySession, TopicPerformance
from app.models.flashcard_quiz import Flashcard, Quiz, QuizAttempt
from app.models.knowledge_graph import KnowledgeNode
from app.models.subject import Subject


@pytest.fixture()
def phase9_env(tmp_path: Path, monkeypatch: pytest.MonkeyPatch):
    ml_dir = tmp_path / "ml_artifacts"
    monkeypatch.setenv("ML_MODEL_DIR", str(ml_dir))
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
            yield client, db, ml_dir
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


def test_ml_training_reproducibility_and_baseline_metrics(tmp_path: Path) -> None:
    dir_a = tmp_path / "run_a"
    dir_b = tmp_path / "run_b"

    meta_a = train_all_models(output_dir=dir_a, seed=42)
    meta_b = train_all_models(output_dir=dir_b, seed=42)

    assert "trained on synthetic data" in meta_a["data_provenance"]
    assert len(meta_a["models"]) == 3
    for mod_a, mod_b in zip(meta_a["models"], meta_b["models"]):
        assert mod_a["metrics"] == mod_b["metrics"]
        assert mod_a["baseline_metrics"] == mod_b["baseline_metrics"]
        assert mod_a["train_samples"] > 0 and mod_a["val_samples"] > 0
        assert len(mod_a["feature_importances"]) > 0

    # Performance MAE must beat simple moving average baseline
    perf_m = meta_a["models"][0]
    assert perf_m["metrics"]["mae"] < perf_m["baseline_metrics"]["mae"]
    # Mastery ROC-AUC must beat/match rule threshold baseline
    mast_m = meta_a["models"][1]
    assert mast_m["metrics"]["roc_auc"] >= mast_m["baseline_metrics"]["roc_auc"]


def test_ml_cold_start_fallback_untrained_and_trained_isolation(phase9_env) -> None:
    client, db_session, _ = phase9_env
    headers_a, user_a_id = _signup(client, "ml_alice", "ml_alice@example.com")
    headers_b, _ = _signup(client, "ml_bob", "ml_bob@example.com")

    # 1) Before any training AND before any user data: must NEVER call anything ML prediction
    r_untrained = client.get("/api/v1/ml/insights", headers=headers_a)
    assert r_untrained.status_code == 200, r_untrained.text
    body0 = r_untrained.json()
    assert body0["models_ready"] is False
    assert body0["is_cold_start"] is True
    assert body0["performance"]["used_ml"] is False
    assert body0["performance"]["prediction_label"] == "Rule-based fallback (cold start)"

    # 2) Train models via API -> brand-new user with ZERO logs STILL falls back to rule-based!
    r_train = client.post("/api/v1/ml/train?seed=42", headers=headers_a)
    assert r_train.status_code == 200, r_train.text
    assert r_train.json()["models_ready"] is True
    assert "trained on synthetic data" in (r_train.json()["data_provenance"] or "")

    r_cold = client.get("/api/v1/ml/insights", headers=headers_a)
    assert r_cold.status_code == 200
    body_cold = r_cold.json()
    assert body_cold["models_ready"] is True
    assert body_cold["is_cold_start"] is True
    assert body_cold["performance"]["used_ml"] is False
    assert body_cold["performance"]["prediction_label"] == "Rule-based fallback (cold start)"

    # 3) Seed real study logs for User A -> ML prediction becomes active with feature importances & planner/path integration
    subj = Subject(user_id=user_a_id, name="Algorithms", description="DSA")
    db_session.add(subj)
    db_session.flush()

    now = datetime.now(timezone.utc)
    quiz = Quiz(user_id=user_a_id, subject_id=subj.id, title="DP Quiz", difficulty="Medium", time_limit_seconds=600)
    db_session.add(quiz)
    db_session.flush()
    db_session.add(
        QuizAttempt(
            quiz_id=quiz.id,
            user_id=user_a_id,
            status="submitted",
            score=4.0,
            max_score=10.0,
            percentage=40.0,
            started_at=now - timedelta(days=3),
            expires_at=now - timedelta(days=3) + timedelta(minutes=10),
            submitted_at=now - timedelta(days=3),
        )
    )
    db_session.add(
        StudySession(
            user_id=user_a_id,
            subject_id=subj.id,
            activity_type="quiz",
            topic_key="dynamic programming",
            attempts_delta=10,
            correct_delta=4,
            duration_seconds=2700,
        )
    )
    db_session.add(
        TopicPerformance(
            user_id=user_a_id,
            subject_id=subj.id,
            topic_key="dynamic programming",
            topic="Dynamic Programming",
            attempts=5,
            correct=2,
            accuracy=40.0,
            weighted_score=40.0,
            trend="declining",
            classification="weak",
            last_attempted=now - timedelta(days=6),
        )
    )
    db_session.add(
        Flashcard(
            user_id=user_a_id,
            subject_id=subj.id,
            topic="Dynamic Programming",
            front="What is optimal substructure?",
            back="Optimal solution contains optimal solutions to subproblems.",
            ease_factor=1.8,
            interval_days=1,
            repetitions=1,
            due_date=now - timedelta(days=3),
            updated_at=now - timedelta(days=5),
            status="learning",
        )
    )
    db_session.add(
        KnowledgeNode(
            user_id=user_a_id,
            subject_id=subj.id,
            normalized_name="dynamic programming",
            name="Dynamic Programming",
            description="DP memoization & tabulation.",
            chunk_count=1,
        )
    )
    db_session.commit()

    r_active = client.get(f"/api/v1/ml/insights?subject_id={subj.id}", headers=headers_a)
    assert r_active.status_code == 200, r_active.text
    active = r_active.json()
    assert active["is_cold_start"] is False
    assert active["performance"]["used_ml"] is True
    assert active["performance"]["prediction_label"] == "ML prediction"
    assert len(active["performance"]["top_features"]) > 0
    assert active["topic_mastery"][0]["prediction_label"] == "ML prediction"
    assert active["forgetting_risks"][0]["prediction_label"] == "ML prediction"

    # Revision Planner integrates ML priority signal cleanly
    r_plan = client.post("/api/v1/planner/generate", json={"horizon_days": 7, "use_ml_priorities": True}, headers=headers_a)
    assert r_plan.status_code == 200, r_plan.text
    assert r_plan.json()["ml_enhanced"] is True
    ml_sessions = [s for s in r_plan.json()["today_sessions"] + r_plan.json()["upcoming_sessions"] if s["prediction_label"] == "ML prediction"]
    assert len(ml_sessions) >= 1

    # Adaptive Learning Path integrates ML mastery & forgetting risk signals cleanly
    r_lp = client.post("/api/v1/learning-path/generate", json={"subject_id": str(subj.id), "use_ml_signals": True}, headers=headers_a)
    assert r_lp.status_code == 200, r_lp.text
    assert r_lp.json()["ml_signals_active"] is True
    assert r_lp.json()["steps"][0]["prediction_label"] == "ML prediction"
    assert r_lp.json()["steps"][0]["ml_forgetting_risk"] is not None

    # Cross-user isolation: User B cannot query User A's subject ML insights and stays on cold-start!
    assert client.get(f"/api/v1/ml/insights?subject_id={subj.id}", headers=headers_b).status_code == 404
    r_bob = client.get("/api/v1/ml/insights", headers=headers_b)
    assert r_bob.status_code == 200
    assert r_bob.json()["is_cold_start"] is True
    assert r_bob.json()["topic_mastery"] == []
