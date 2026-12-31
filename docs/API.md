# Memora AI — API Reference (`/api/v1`)

All endpoints except `/health`, `/auth/signup`, `/auth/login`, and `/auth/refresh` require `Authorization: Bearer <access_token>` and filter records strictly by the authenticated `user_id`.

| Domain | Endpoints | Notes |
|---|---|---|
| **Health** | `GET /health` | DB connectivity probe (`200 ok` / `503 degraded`) |
| **Auth** | `POST /auth/signup`, `POST /auth/login`, `POST /auth/refresh`, `POST /auth/logout`, `GET /auth/me` | Argon2id password hashing + JWT access/refresh rotation & revocation |
| **Subjects & Units** | `GET/POST /subjects`, `GET/PATCH/DELETE /subjects/{id}`, `GET/POST /subjects/{id}/units`, `PATCH/DELETE /subjects/{id}/units/{unit_id}` | Paginated lists; cascade file cleanup on delete |
| **Documents** | `POST /documents/upload`, `GET /documents`, `GET /documents/{id}`, `GET /documents/{id}/pages`, `GET /documents/{id}/file`, `POST /documents/{id}/replace`, `POST /documents/{id}/reprocess`, `POST /documents/{id}/reembed`, `DELETE /documents/{id}` | Magic-byte + MIME + extension + 25 MB + SHA-256 duplicate checks |
| **RAG Chat** | `GET/DELETE /rag/conversations`, `GET /rag/conversations/{id}`, `POST /rag/chat`, `POST /rag/chat/stream` | Subject/doc-scoped retrieval, SSE streaming, real source refs |
| **Study Materials** | `POST /study-materials/summaries/generate`, `GET/DELETE /study-materials/summaries`, `GET /study-materials/summaries/{id}/export-pdf`, `POST /questions/generate`, `GET/DELETE /questions` | Map-reduce summaries, ReportLab PDF export, strict JSON question schemas |
| **Flashcards & Quizzes** | `POST/GET/PATCH/DELETE /flashcards`, `POST /flashcards/generate`, `POST /flashcards/{id}/review`, `POST/GET/DELETE /quizzes`, `POST /quizzes/{id}/start`, `POST /quizzes/attempts/{id}/answer`, `POST /quizzes/attempts/{id}/submit`, `GET /quizzes/attempts/{id}` | SM-2 spaced repetition + anti-tamper server quiz timer & scoring |
| **Analytics** | `GET /analytics/overview`, `GET /analytics/topics`, `POST /analytics/recommend-practice`, `POST /analytics/explain-weak-topic` | Rule-based weak/strong scoring & repeated mistakes |
| **Planner & Notifications** | `GET/PUT /planner/preferences`, `GET/POST/DELETE /planner/exams`, `POST /planner/generate`, `GET /planner/schedule`, `POST /planner/sessions/{id}/complete`, `POST /planner/sessions/{id}/miss`, `GET /notifications`, `POST /notifications/{id}/read`, `POST /notifications/read-all` | Budget-bounded planner, auto-rescheduling, optional ML priority boost |
| **Knowledge Graph (8A)** | `POST /knowledge-graph/generate`, `GET /knowledge-graph`, `DELETE /knowledge-graph` | Deduplicated concept graph + NetworkX cycle/isolate analysis |
| **Learning Path (8B)** | `POST /learning-path/generate`, `GET /learning-path` | Prerequisite unlocking (`>= 70%`) + optional ML ordering signals |
| **Answer Evaluator (8C)** | `GET /evaluator/default-rubric`, `POST /evaluator/ocr`, `POST /evaluator/evaluate`, `GET/DELETE /evaluator/submissions` | OCR preview + rubric-bounded strict AI estimates |
| **Syllabus Gap (8D)** | `POST /syllabus/analyze-text`, `POST /syllabus/analyze-upload`, `GET/DELETE /syllabus`, `POST /syllabus/{id}/reanalyze`, `POST /syllabus/topics/{id}/explain`, `POST /syllabus/topics/{id}/generate-questions` | Cosine similarity + borderline LLM synonym verification |
| **ML Predictions (Phase 9)** | `GET /ml/status`, `POST /ml/train`, `GET /ml/insights` | Scikit-learn inference + feature explainability + cold-start fallback |
