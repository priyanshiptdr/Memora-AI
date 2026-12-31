# Memora AI — Simplified SM-2 Spaced Repetition (`docs/SPACED_REPETITION.md`)

Memora AI uses a simplified, rule-based **SuperMemo-2 (SM-2)** scheduling algorithm in [flashcard_service.py](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/backend/app/services/flashcard_service.py).

## Rating-to-Quality Mapping

| User Rating | SM-2 Quality ($q$) | Outcome |
| --- | --- | --- |
| **Hard** | `2` | Recall failed / reset: `repetitions = 0`, `interval_days = 1`, `status = "learning"` |
| **Medium** | `4` | Successful recall with effort: `repetitions += 1`, interval grows (`1 -> 6 -> round(prev * ease_factor)`) |
| **Easy** | `5` | Effortless recall: `repetitions += 1`, interval grows (`1 -> 6 -> round(prev * ease_factor)`), ease factor increases |

## Update Equations
1. **Ease Factor Update** (clamped to minimum `1.3`):
   $$EF' = \max\left(1.3,\; EF + \left(0.1 - (5 - q) \cdot (0.08 + (5 - q) \cdot 0.02)\right)\right)$$
2. **Interval Progression**:
   - If $q < 3$ (`Hard`): `repetitions = 0`, `interval_days = 1`.
   - Else (`Medium` or `Easy`):
     - `repetitions == 0` -> `interval_days = 1`
     - `repetitions == 1` -> `interval_days = 6`
     - `repetitions >= 2` -> `interval_days = max(1, round(prev_interval * EF'))`
     - `repetitions += 1`
3. **Due Date:** `due_date = now_utc + timedelta(days=interval_days)`.
4. **Mastery Promotion:** Cards remain `"learning"` on `Hard`; users can toggle `"mastered"` manually, and cards reaching `repetitions >= 3` with `interval_days >= 14` on `Easy` are automatically marked `"mastered"`.
