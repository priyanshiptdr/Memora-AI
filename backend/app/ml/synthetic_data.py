"""Deterministic, documented synthetic student log generator for Phase 9 cold-boot training."""

from dataclasses import dataclass

import numpy as np

SYNTHETIC_PROVENANCE_LABEL = "trained on synthetic data"
REAL_PROVENANCE_LABEL = "trained on real student logs"

PERFORMANCE_FEATURES = [
    "recent_avg_score",
    "attempt_count",
    "days_since_last_quiz",
    "study_minutes_7d",
    "flashcards_due_ratio",
    "difficulty_code",
]

MASTERY_FEATURES = [
    "accuracy",
    "weighted_score",
    "attempts",
    "trend_code",
    "days_since_attempt",
    "prerequisite_mastered_ratio",
]

FORGETTING_FEATURES = [
    "days_since_review",
    "interval_days",
    "overdue_ratio",
    "ease_factor",
    "repetitions",
    "topic_accuracy",
    "lapse_ratio",
]


@dataclass(frozen=True)
class DatasetBundle:
    X: np.ndarray
    y: np.ndarray
    groups: np.ndarray  # user / synthetic-student IDs for leak-free GroupShuffleSplit
    feature_names: list[str]
    provenance: str
    real_sample_count: int
    synthetic_sample_count: int


def generate_synthetic_performance_dataset(
    *,
    n_students: int = 120,
    samples_per_student: int = 10,
    seed: int = 42,
) -> DatasetBundle:
    """Generate deterministic temporal student quiz-score trajectories with latent student ability & habits."""
    rng = np.random.default_rng(seed)
    rows: list[list[float]] = []
    targets: list[float] = []
    groups: list[str] = []

    for s_idx in range(n_students):
        base_ability = rng.uniform(35.0, 92.0)
        consistency = rng.uniform(0.2, 1.0)
        for step in range(samples_per_student):
            recent_avg = float(np.clip(base_ability + rng.normal(0.0, 8.0), 10.0, 100.0))
            attempt_count = float(step + 1 + rng.integers(0, 6))
            days_since = float(np.clip(rng.exponential(3.5 / consistency), 0.0, 30.0))
            study_mins = float(np.clip(rng.normal(150.0 * consistency, 60.0), 0.0, 600.0))
            due_ratio = float(np.clip(1.0 - 0.65 * consistency + rng.normal(0.0, 0.15), 0.0, 1.0))
            difficulty_code = float(rng.choice([0.0, 1.0, 2.0], p=[0.25, 0.5, 0.25]))

            # Latent true score captures non-linear spacing decay, active study minutes, and difficulty penalty
            retention_penalty = 1.45 * np.sqrt(days_since) + 12.0 * due_ratio
            study_boost = 0.045 * min(study_mins, 300.0) + 0.85 * np.log1p(attempt_count)
            diff_penalty = {0.0: -4.0, 1.0: 0.0, 2.0: 7.5}[difficulty_code]
            next_score = float(
                np.clip(
                    0.78 * recent_avg
                    + 0.22 * base_ability
                    + study_boost
                    - retention_penalty
                    - diff_penalty
                    + rng.normal(0.0, 4.0),
                    0.0,
                    100.0,
                )
            )
            rows.append(
                [recent_avg, attempt_count, days_since, study_mins, due_ratio, difficulty_code]
            )
            targets.append(round(next_score, 2))
            groups.append(f"syn_student_{s_idx}")

    return DatasetBundle(
        X=np.asarray(rows, dtype=np.float64),
        y=np.asarray(targets, dtype=np.float64),
        groups=np.asarray(groups),
        feature_names=list(PERFORMANCE_FEATURES),
        provenance=SYNTHETIC_PROVENANCE_LABEL,
        real_sample_count=0,
        synthetic_sample_count=len(targets),
    )


def generate_synthetic_mastery_dataset(
    *,
    n_students: int = 120,
    topics_per_student: int = 8,
    seed: int = 42,
) -> DatasetBundle:
    """Generate deterministic topic mastery logs (binary: next-checkpoint mastery >= 70%)."""
    rng = np.random.default_rng(seed + 1)
    rows: list[list[float]] = []
    targets: list[int] = []
    groups: list[str] = []

    for s_idx in range(n_students):
        for _ in range(topics_per_student):
            accuracy = float(rng.uniform(20.0, 98.0))
            trend_code = float(rng.choice([-1.0, 0.0, 1.0], p=[0.25, 0.40, 0.35]))
            weighted_score = float(
                np.clip(accuracy + trend_code * rng.uniform(2.0, 10.0) + rng.normal(0.0, 3.0), 0.0, 100.0)
            )
            attempts = float(rng.integers(1, 16))
            days_since = float(np.clip(rng.exponential(4.5), 0.0, 35.0))
            prereq_ratio = float(np.clip(rng.beta(2.5, 1.8), 0.0, 1.0))

            logit = (
                0.085 * (weighted_score - 67.0)
                + 0.75 * trend_code
                + 0.14 * np.log1p(attempts) * 3.0
                + 1.35 * (prereq_ratio - 0.5)
                - 0.06 * days_since
            )
            prob = 1.0 / (1.0 + np.exp(-logit))
            label = int(rng.random() < prob)
            rows.append(
                [accuracy, weighted_score, attempts, trend_code, days_since, prereq_ratio]
            )
            targets.append(label)
            groups.append(f"syn_student_{s_idx}")

    return DatasetBundle(
        X=np.asarray(rows, dtype=np.float64),
        y=np.asarray(targets, dtype=np.int64),
        groups=np.asarray(groups),
        feature_names=list(MASTERY_FEATURES),
        provenance=SYNTHETIC_PROVENANCE_LABEL,
        real_sample_count=0,
        synthetic_sample_count=len(targets),
    )


def generate_synthetic_forgetting_dataset(
    *,
    n_students: int = 120,
    cards_per_student: int = 10,
    seed: int = 42,
) -> DatasetBundle:
    """Generate deterministic spaced-repetition forgetting-risk logs (1 = high risk of recall failure)."""
    rng = np.random.default_rng(seed + 2)
    rows: list[list[float]] = []
    targets: list[int] = []
    groups: list[str] = []

    for s_idx in range(n_students):
        for _ in range(cards_per_student):
            repetitions = float(rng.integers(0, 8))
            interval_days = float(np.clip(rng.choice([1, 2, 4, 6, 12, 21, 30]), 1, 60))
            days_since = float(np.clip(rng.uniform(0.0, interval_days * 2.2), 0.0, 60.0))
            ease_factor = float(np.clip(rng.normal(2.35, 0.35), 1.3, 3.0))
            topic_accuracy = float(np.clip(rng.uniform(25.0, 98.0), 0.0, 100.0))
            lapse_ratio = float(np.clip(rng.beta(1.4, 3.5), 0.0, 1.0))

            overdue_ratio = days_since / max(interval_days, 1.0)
            logit = (
                2.1 * (overdue_ratio - 0.95)
                - 1.45 * (ease_factor - 2.3)
                - 0.35 * np.log1p(repetitions)
                - 0.032 * (topic_accuracy - 65.0)
                + 2.0 * lapse_ratio
            )
            prob = 1.0 / (1.0 + np.exp(-logit))
            label = int(rng.random() < prob)
            rows.append(
                [days_since, interval_days, overdue_ratio, ease_factor, repetitions, topic_accuracy, lapse_ratio]
            )
            targets.append(label)
            groups.append(f"syn_student_{s_idx}")

    return DatasetBundle(
        X=np.asarray(rows, dtype=np.float64),
        y=np.asarray(targets, dtype=np.int64),
        groups=np.asarray(groups),
        feature_names=list(FORGETTING_FEATURES),
        provenance=SYNTHETIC_PROVENANCE_LABEL,
        real_sample_count=0,
        synthetic_sample_count=len(targets),
    )
