# Memora AI — Rule-Based Analytics & Weak Topic Scoring (`docs/ANALYTICS_RULES.md`)

All Phase 6 analytics and weak-topic classifications are **rule-based** (no ML prediction models; ML enhancements arrive in Phase 9).

## 1. Topic Normalization
Every question and flashcard topic is normalized to a canonical `topic_key` (`lowercase`, collapsed whitespace, stripped outer punctuation) alongside a clean display title (`topic`). For example, `" binary  search "` and `"Binary Search"` map to the same `topic_key = "binary search"` in `topic_performance`.

## 2. Configurable Thresholds (`backend/app/core/config.py`)
| Config Key | Default | Meaning |
| --- | --- | --- |
| `WEAK_TOPIC_MIN_ATTEMPTS` | `3` | Minimum recorded attempts required before classifying a topic |
| `WEAK_TOPIC_ACCURACY_THRESHOLD` | `60.0` | Topics with `weighted_score < 60%` (and `>= 3` attempts) are classified **weak** |
| `STRONG_TOPIC_ACCURACY_THRESHOLD` | `80.0` | Topics with `weighted_score >= 80%` (and `>= 3` attempts) are classified **strong** |
| `TOPIC_RECENCY_DECAY_DAYS` | `14.0` | Recency decay window controlling how fast older performance fades |

## 3. Accuracy, Recency Weighting & Classification
1. **Raw Accuracy:** $\text{accuracy} = \frac{\text{correct}}{\text{attempts}} \times 100$
2. **Recency-Weighted Score:** On each new event with batch accuracy $r \in [0, 100]$:
   - $\Delta t$ = days elapsed since `last_attempted`
   - $\text{decay} = \exp(-\Delta t / \text{TOPIC\_RECENCY\_DECAY\_DAYS})$
   - Effective weight of prior history: $w_{\text{prior}} = 0.65 \cdot \text{decay}$, new event weight: $w_{\text{new}} = 1 - w_{\text{prior}}$
   - $\text{weighted\_score}' = w_{\text{prior}} \cdot \text{weighted\_score} + w_{\text{new}} \cdot r$
3. **Classification:**
   - `attempts < WEAK_TOPIC_MIN_ATTEMPTS` → `insufficient_data`
   - `weighted_score < 60.0` → `weak`
   - `weighted_score >= 80.0` → `strong`
   - `60.0 <= weighted_score < 80.0` → `moderate`
4. **Improvement Tracking:** Stores `initial_accuracy` (first recorded event), `previous_accuracy` (before latest event), `improvement_delta = accuracy - initial_accuracy`, and `trend` (`improving`, `declining`, `stable`).

## 4. Repeated-Mistake Detection
Any question answered incorrectly (`is_correct == False`) **2 or more times** across the user's quiz attempts is surfaced as a repeated mistake for targeted review.
