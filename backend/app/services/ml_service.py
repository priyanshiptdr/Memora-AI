"""Phase 9 ML inference, cold-start rule-based fallback, explainability, and planner/path signals."""

import json
import uuid
from dataclasses import dataclass
from pathlib import Path

import joblib
import numpy as np
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ml.features import extract_user_features
from app.ml.synthetic_data import FORGETTING_FEATURES, MASTERY_FEATURES, PERFORMANCE_FEATURES
from app.ml.train import train_all_models
from app.schemas.ml import (
    FeatureContribution,
    ForgettingRiskItem,
    MLInsightsResponse,
    MLStatusResponse,
    ModelEvalSummary,
    PerformancePredictionResult,
    RiskBand,
    TopicMasteryPredictionItem,
)
from app.services.subject_service import get_owned_subject


@dataclass
class _LoadedModels:
    metadata: dict
    performance_model: object
    mastery_model: object
    forgetting_model: object


_MODEL_CACHE: dict[tuple[str, int], _LoadedModels] = {}


def _load_artifacts(model_dir: Path | None = None) -> _LoadedModels | None:
    artifact_dir = (model_dir or get_settings().resolved_ml_dir).resolve()
    meta_path = artifact_dir / "metadata.json"
    perf_path = artifact_dir / "performance_model.joblib"
    mast_path = artifact_dir / "mastery_model.joblib"
    forg_path = artifact_dir / "forgetting_model.joblib"

    if not all(p.exists() for p in (meta_path, perf_path, mast_path, forg_path)):
        return None

    try:
        mtime_ns = meta_path.stat().st_mtime_ns
        cache_key = (str(artifact_dir), mtime_ns)
        cached = _MODEL_CACHE.get(cache_key)
        if cached is not None:
            return cached

        metadata = json.loads(meta_path.read_text(encoding="utf-8"))
        loaded = _LoadedModels(
            metadata=metadata,
            performance_model=joblib.load(perf_path),
            mastery_model=joblib.load(mast_path),
            forgetting_model=joblib.load(forg_path),
        )
        _MODEL_CACHE.clear()
        _MODEL_CACHE[cache_key] = loaded
        return loaded
    except Exception:
        return None


def _risk_band(prob: float) -> RiskBand:
    if prob >= 0.65:
        return "High"
    if prob >= 0.35:
        return "Medium"
    return "Low"


def _build_top_features(
    names: list[str],
    values: list[float],
    meta_importances: list[dict],
) -> list[FeatureContribution]:
    imp_lookup = {item["feature"]: item for item in meta_importances}
    contribs: list[FeatureContribution] = []
    for name, val in zip(names, values):
        info = imp_lookup.get(name, {})
        contribs.append(
            FeatureContribution(
                feature=name,
                value=round(float(val), 3),
                importance=float(info.get("importance", 0.0)),
                direction=info.get("direction", "neutral"),
            )
        )
    contribs.sort(key=lambda c: c.importance, reverse=True)
    return contribs[:4]


def get_ml_status(model_dir: Path | None = None) -> MLStatusResponse:
    """Return current persisted model metadata & metrics without fabricating metrics."""
    loaded = _load_artifacts(model_dir)
    if loaded is None:
        return MLStatusResponse(models_ready=False)

    summaries = [ModelEvalSummary.model_validate(m) for m in loaded.metadata.get("models", [])]
    return MLStatusResponse(
        models_ready=True,
        model_version=loaded.metadata.get("model_version"),
        trained_at=loaded.metadata.get("trained_at"),
        data_provenance=loaded.metadata.get("data_provenance"),
        models=summaries,
    )


def trigger_training(db: Session, *, model_dir: Path | None = None, seed: int = 42) -> MLStatusResponse:
    """Run reproducible training script programmatically and persist artifacts."""
    train_all_models(db=db, output_dir=model_dir, seed=seed)
    return get_ml_status(model_dir)


def get_user_ml_insights(
    db: Session,
    *,
    user_id: uuid.UUID,
    subject_id: uuid.UUID | None = None,
    model_dir: Path | None = None,
) -> MLInsightsResponse:
    """Compute ML predictions with explainability, or strict rule-based fallback on cold start / missing artifacts."""
    if subject_id is not None:
        get_owned_subject(db, user_id, subject_id)

    feats = extract_user_features(db, user_id=user_id, subject_id=subject_id)
    loaded = _load_artifacts(model_dir)

    models_ready = loaded is not None
    summaries = (
        [ModelEvalSummary.model_validate(m) for m in loaded.metadata.get("models", [])]
        if loaded
        else []
    )
    meta_by_name = {m.model_name: m for m in summaries}

    # --- 1) Performance Prediction ---
    baseline_perf = round(feats.recent_avg_score, 2)
    use_ml_perf = models_ready and not feats.is_cold_start_performance
    if use_ml_perf and loaded is not None:
        raw_pred = float(
            loaded.performance_model.predict(np.asarray([feats.performance_vector], dtype=np.float64))[0]
        )
        pred_score = round(min(100.0, max(0.0, raw_pred)), 2)
        perf_meta = meta_by_name.get("Performance Prediction")
        top_f = _build_top_features(
            PERFORMANCE_FEATURES,
            feats.performance_vector,
            [i.model_dump() for i in perf_meta.feature_importances] if perf_meta else [],
        )
        perf_result = PerformancePredictionResult(
            predicted_score=pred_score,
            baseline_score=baseline_perf,
            prediction_label="ML prediction",
            used_ml=True,
            data_provenance=loaded.metadata.get("data_provenance"),
            reasoning=(
                f"GradientBoostingRegressor estimates {pred_score:.1f}% vs {baseline_perf:.1f}% recent average "
                f"from {feats.quiz_attempt_count} quiz attempt(s) and {feats.study_minutes_7d:.0f}m weekly study."
            ),
            top_features=top_f,
        )
    else:
        perf_result = PerformancePredictionResult(
            predicted_score=baseline_perf,
            baseline_score=baseline_perf,
            prediction_label="Rule-based fallback (cold start)",
            used_ml=False,
            data_provenance=loaded.metadata.get("data_provenance") if loaded else None,
            reasoning=(
                "Cold start or untrained model: using rule-based default baseline until quiz/topic logs exist."
            ),
            top_features=[],
        )

    # --- 2) Topic Mastery Prediction ---
    use_ml_mastery = models_ready and not feats.is_cold_start_mastery
    mastery_meta = meta_by_name.get("Topic Mastery Prediction")
    mastery_imp_dicts = [i.model_dump() for i in mastery_meta.feature_importances] if mastery_meta else []
    mastery_items: list[TopicMasteryPredictionItem] = []

    if feats.topic_rows:
        X_m = np.asarray([t.vector for t in feats.topic_rows], dtype=np.float64)
        probs = (
            loaded.mastery_model.predict_proba(X_m)[:, 1]
            if use_ml_mastery and loaded is not None
            else [min(1.0, max(0.0, t.weighted_score / 100.0)) for t in feats.topic_rows]
        )
        for tf, prob_val in zip(feats.topic_rows, probs):
            prob = round(float(prob_val), 4)
            pred_mastered = prob >= 0.5
            base_mastered = tf.weighted_score >= 70.0 and tf.attempts >= 3
            if prob < 0.45:
                action = "Prioritize focused revision & foundational practice"
            elif prob < 0.70:
                action = "Schedule mixed practice quiz to cross mastery threshold"
            else:
                action = "Maintain with spaced review"

            mastery_items.append(
                TopicMasteryPredictionItem(
                    subject_id=tf.subject_id,
                    topic_key=tf.topic_key,
                    topic_name=tf.topic_name,
                    current_accuracy=round(tf.accuracy, 2),
                    attempts=tf.attempts,
                    mastery_probability=prob,
                    predicted_mastered=pred_mastered,
                    baseline_mastered=base_mastered,
                    prediction_label=(
                        "ML prediction" if use_ml_mastery else "Rule-based fallback (cold start)"
                    ),
                    used_ml=use_ml_mastery,
                    recommended_action=action,
                    top_features=(
                        _build_top_features(MASTERY_FEATURES, tf.vector, mastery_imp_dicts)
                        if use_ml_mastery
                        else []
                    ),
                )
            )

    # --- 3) Forgetting Risk Estimation ---
    use_ml_forget = models_ready and not feats.is_cold_start_forgetting
    forget_meta = meta_by_name.get("Forgetting Risk Estimation")
    forget_imp_dicts = [i.model_dump() for i in forget_meta.feature_importances] if forget_meta else []
    forgetting_items: list[ForgettingRiskItem] = []

    if feats.forgetting_rows:
        X_f = np.asarray([f.vector for f in feats.forgetting_rows], dtype=np.float64)
        probs = (
            loaded.forgetting_model.predict_proba(X_f)[:, 1]
            if use_ml_forget and loaded is not None
            else [
                min(1.0, max(0.05, (f.days_since_review / max(f.interval_days, 1.0)) * 0.5))
                for f in feats.forgetting_rows
            ]
        )
        for ff, prob_val in zip(feats.forgetting_rows, probs):
            prob = round(float(prob_val), 4)
            forgetting_items.append(
                ForgettingRiskItem(
                    item_id=ff.item_id,
                    item_type=ff.item_type,  # type: ignore[arg-type]
                    label=ff.label,
                    subject_id=ff.subject_id,
                    forgetting_probability=prob,
                    risk_band=_risk_band(prob),
                    days_since_review=ff.days_since_review,
                    interval_days=ff.interval_days,
                    prediction_label=(
                        "ML prediction" if use_ml_forget else "Rule-based fallback (cold start)"
                    ),
                    used_ml=use_ml_forget,
                    top_features=(
                        _build_top_features(FORGETTING_FEATURES, ff.vector, forget_imp_dicts)
                        if use_ml_forget
                        else []
                    ),
                )
            )
        forgetting_items.sort(key=lambda item: item.forgetting_probability, reverse=True)

    return MLInsightsResponse(
        subject_id=subject_id,
        models_ready=models_ready,
        model_version=loaded.metadata.get("model_version") if loaded else None,
        data_provenance=loaded.metadata.get("data_provenance") if loaded else None,
        is_cold_start=(feats.is_cold_start_performance and feats.is_cold_start_mastery and feats.is_cold_start_forgetting),
        performance=perf_result,
        topic_mastery=mastery_items,
        forgetting_risks=forgetting_items[:30],
        model_summaries=summaries,
    )


def get_topic_signal_maps(
    db: Session,
    *,
    user_id: uuid.UUID,
    subject_id: uuid.UUID | None = None,
    model_dir: Path | None = None,
) -> tuple[bool, dict[tuple[uuid.UUID, str], float], dict[tuple[uuid.UUID, str], float]]:
    """Return (ml_active, mastery_prob_by_sub_key, forgetting_risk_by_sub_key) with safe fallback."""
    insights = get_user_ml_insights(db, user_id=user_id, subject_id=subject_id, model_dir=model_dir)
    if not insights.models_ready or insights.is_cold_start:
        return (False, {}, {})

    mastery_map: dict[tuple[uuid.UUID, str], float] = {
        (item.subject_id, item.topic_key): item.mastery_probability
        for item in insights.topic_mastery
        if item.used_ml
    }
    forget_map: dict[tuple[uuid.UUID, str], float] = {
        (item.subject_id, item.item_id): item.forgetting_probability
        for item in insights.forgetting_risks
        if item.item_type == "topic" and item.used_ml
    }
    ml_active = bool(mastery_map or forget_map)
    return (ml_active, mastery_map, forget_map)
