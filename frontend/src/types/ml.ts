export type PredictionSourceLabel = "ML prediction" | "Rule-based fallback (cold start)";
export type RiskBand = "Low" | "Medium" | "High";

export interface FeatureContribution {
  feature: string;
  value: number;
  importance: number;
  direction: "positive" | "negative" | "neutral";
}

export interface ModelEvalSummary {
  model_name: string;
  estimator: string;
  model_version: string;
  data_provenance: string;
  train_samples: number;
  val_samples: number;
  metrics: Record<string, number>;
  baseline_name: string;
  baseline_metrics: Record<string, number>;
  feature_importances: FeatureContribution[];
}

export interface MLStatusResponse {
  models_ready: boolean;
  model_version?: string | null;
  trained_at?: string | null;
  data_provenance?: string | null;
  models: ModelEvalSummary[];
}

export interface PerformancePredictionResult {
  predicted_score: number;
  baseline_score: number;
  prediction_label: PredictionSourceLabel;
  used_ml: boolean;
  data_provenance?: string | null;
  reasoning: string;
  top_features: FeatureContribution[];
}

export interface TopicMasteryPredictionItem {
  subject_id: string;
  topic_key: string;
  topic_name: string;
  current_accuracy: number;
  attempts: number;
  mastery_probability: number;
  predicted_mastered: boolean;
  baseline_mastered: boolean;
  prediction_label: PredictionSourceLabel;
  used_ml: boolean;
  recommended_action: string;
  top_features: FeatureContribution[];
}

export interface ForgettingRiskItem {
  item_id: string;
  item_type: "flashcard" | "topic";
  label: string;
  subject_id: string;
  forgetting_probability: number;
  risk_band: RiskBand;
  days_since_review: number;
  interval_days: number;
  prediction_label: PredictionSourceLabel;
  used_ml: boolean;
  top_features: FeatureContribution[];
}

export interface MLInsightsResponse {
  subject_id?: string | null;
  models_ready: boolean;
  model_version?: string | null;
  data_provenance?: string | null;
  is_cold_start: boolean;
  performance: PerformancePredictionResult;
  topic_mastery: TopicMasteryPredictionItem[];
  forgetting_risks: ForgettingRiskItem[];
  model_summaries: ModelEvalSummary[];
}
