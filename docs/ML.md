# Memora AI — Phase 9 ML Model Card (`docs/ML.md`)

## 1. Overview
Memora AI uses three lightweight, classical `scikit-learn` models (`backend/app/ml/`) to augment rule-based personalization without deep learning or external ML hosting:

1. **Performance Prediction (`GradientBoostingRegressor`):** Estimates a student's expected next quiz percentage (`0–100%`).
2. **Topic Mastery Prediction (`StandardScaler + LogisticRegression`):** Estimates probability that a student has sustained mastery (`>= 70%`) on a topic.
3. **Forgetting Risk Estimation (`RandomForestClassifier`):** Estimates recall failure risk (`0–100%`) across flashcards and topic intervals.

Every model is paired with an explicit rule-based cold-start fallback for brand-new users (zero study history) or un-trained environments.

---

## 2. Training Data & Provenance
- **Primary source:** Live PostgreSQL logs (`quiz_attempts`, `topic_performance`, `flashcards`, `study_sessions`) when total samples meet `ML_MIN_REAL_SAMPLES` (`default = 50`).
- **Bootstrap synthetic generator:** Because newly deployed student instances lack sufficient real history, `backend/app/ml/synthetic_data.py` generates deterministic student trajectories (`seed=42`, `120` simulated students per model).
- **Mandatory provenance labeling:** Every model summary and inference payload trained from generated data is explicitly tagged **`trained on synthetic data (real rows: attempts=..., topics=..., flashcards=... < min=50)`** and displayed prominently in the UI (`/ml-insights`). Synthetic benchmark numbers are never presented as real student outcomes.

---

## 3. Feature Engineering & Validation Split
- **Split strategy:** `GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=42)` grouped by student ID so held-out validation users never appear in training folds (preventing cross-session student leakage).
- **Model 1 features (`PERFORMANCE_FEATURES`):** `recent_avg_score`, `attempt_count`, `days_since_last_quiz`, `study_minutes_7d`, `flashcards_due_ratio`, `difficulty_code`.
- **Model 2 features (`MASTERY_FEATURES`):** `accuracy`, `weighted_score`, `attempts`, `trend_code` (`-1/0/+1`), `days_since_attempt`, `prerequisite_mastered_ratio` (from Phase 8A Knowledge Graph).
- **Model 3 features (`FORGETTING_FEATURES`):** `days_since_review`, `interval_days`, `overdue_ratio` (`days_since_review / interval_days`), `ease_factor`, `repetitions`, `topic_accuracy`, `lapse_ratio`.

---

## 4. Reproducible Validation Metrics & Baseline Comparison
Reproduced from `python -m app.ml.train` (`seed=42`, model version `1.0.0`, synthetic benchmark):

| Model | Estimator | Train / Val Split | ML Metrics | Rule-based Baseline | Baseline Metrics |
|---|---|---|---|---|---|
| **Performance Prediction** | `GradientBoostingRegressor` | `900 / 300` | `MAE = 3.8408`, `RMSE = 4.6658`, `R2 = 0.9482` | Rule-based recent average score | `MAE = 8.2811`, `RMSE = 10.2926`, `R2 = 0.748` |
| **Topic Mastery Prediction** | `StandardScaler + LogisticRegression` | `720 / 240` | `ROC-AUC = 0.9025`, `F1 = 0.8359`, `Accuracy = 0.825` | Rule threshold (`>= 70%` & `>= 3` attempts) | `ROC-AUC = 0.885`, `F1 = 0.6602`, `Accuracy = 0.7083` |
| **Forgetting Risk Estimation** | `RandomForestClassifier` | `900 / 300` | `ROC-AUC = 0.8248`, `F1 = 0.7667`, `Accuracy = 0.72` | Rule-based SM-2 overdue & low-ease heuristic | `ROC-AUC = 0.7845`, `F1 = 0.7616`, `Accuracy = 0.71` |

---

## 5. Explainability & Integration Policy
- **Feature explainability:** Every prediction returns the top 4 contributing features alongside the user's current input values and model weights/Gini importances.
- **Cold-start fallback:** New users with no quiz, topic, or flashcard logs receive `is_cold_start = True` and are served strictly by deterministic heuristics labeled **`Rule-based fallback (cold start)`**. No prediction is labeled **`ML prediction`** unless a persisted trained artifact actually ran on non-empty user features.
- **Revision Planner & Adaptive Learning Path:** Both consume ML topic mastery & forgetting-risk probabilities strictly as optional priority/ordering signals (`ml_service.get_topic_signal_maps`) while keeping daily time budgets, SM-2 intervals, and prerequisite unlock rules deterministic.

---

## 6. Limitations & Ethical Notes
- **Synthetic distributional bias:** While realistic exponential decay, prerequisite coupling, and practice effects are modeled, synthetic data cannot capture external factors (sleep, exam stress, instructor grading variance).
- **Non-punitive advisory use:** All scores, probabilities, and risk labels are study-planning aids for the individual learner only—never official academic grades or high-stakes assessments.
- **Privacy & user isolation:** Feature extraction queries filter strictly by the authenticated `user_id` (and owned `subject_id` where specified); users never access cross-user predictions or model signals.
