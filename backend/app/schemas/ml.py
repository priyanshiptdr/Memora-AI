"""Pydantic v2 schemas for Phase 9 scikit-learn ML training, metrics, explainability, and inference."""

import uuid
from typing import Literal

from pydantic import BaseModel, Field

PredictionSourceLabel = Literal["ML prediction", "Rule-based fallback (cold start)"]
RiskBand = Literal["Low", "Medium", "High"]


class FeatureContribution(BaseModel):
    feature: str
    value: float
    importance: float
    direction: Literal["positive", "negative", "neutral"] = "neutral"


class ModelEvalSummary(BaseModel):
    model_name: str
    estimator: str
    model_version: str
    data_provenance: str
    train_samples: int
    val_samples: int
    metrics: dict[str, float]
    baseline_name: str
    baseline_metrics: dict[str, float]
    feature_importances: list[FeatureContribution]


class MLStatusResponse(BaseModel):
    models_ready: bool
    model_version: str | None = None
    trained_at: str | None = None
    data_provenance: str | None = None
    models: list[ModelEvalSummary] = Field(default_factory=list)


class PerformancePredictionResult(BaseModel):
    predicted_score: float
    baseline_score: float
    prediction_label: PredictionSourceLabel
    used_ml: bool
    data_provenance: str | None = None
    reasoning: str
    top_features: list[FeatureContribution] = Field(default_factory=list)


class TopicMasteryPredictionItem(BaseModel):
    subject_id: uuid.UUID
    topic_key: str
    topic_name: str
    current_accuracy: float
    attempts: int
    mastery_probability: float
    predicted_mastered: bool
    baseline_mastered: bool
    prediction_label: PredictionSourceLabel
    used_ml: bool
    recommended_action: str
    top_features: list[FeatureContribution] = Field(default_factory=list)


class ForgettingRiskItem(BaseModel):
    item_id: str
    item_type: Literal["flashcard", "topic"]
    label: str
    subject_id: uuid.UUID
    forgetting_probability: float
    risk_band: RiskBand
    days_since_review: float
    interval_days: float
    prediction_label: PredictionSourceLabel
    used_ml: bool
    top_features: list[FeatureContribution] = Field(default_factory=list)


class MLInsightsResponse(BaseModel):
    subject_id: uuid.UUID | None = None
    models_ready: bool
    model_version: str | None = None
    data_provenance: str | None = None
    is_cold_start: bool
    performance: PerformancePredictionResult
    topic_mastery: list[TopicMasteryPredictionItem]
    forgetting_risks: list[ForgettingRiskItem]
    model_summaries: list[ModelEvalSummary] = Field(default_factory=list)
