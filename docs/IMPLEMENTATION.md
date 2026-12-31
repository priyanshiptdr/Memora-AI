# Memora AI: Implementation Plan and Progress Tracker

How to use: the agent reads the current phase section, builds only what is "In scope", and updates this file at the end. Only the human sets "Approved".

## Status Tracker

| Phase | Name | Status | Approved on |
|---|---|---|---|
| 1 | Foundation and Authentication | Approved | 2026-12-11 |
| 2 | Subjects and Document Management | Approved | 2026-12-11 |
| 3 | RAG and AI Document Chat | Approved | 2026-12-11 |
| 4 | Study Material and Question Generation | Approved | 2026-12-11 |
| 5 | Flashcards and Quiz System | Approved | 2026-12-11 |
| 6 | Analytics and Weak Topics | Approved | 2026-12-11 |
| 7 | Revision Planner | Approved | 2026-12-11 |
| 8 | Advanced AI Features (8A to 8D) | Approved | 2026-12-11 |
| 9 | Machine Learning Enhancements | Approved | 2026-12-12 |
| 10 | Testing, Optimization, Deployment | In review | |

Status values: Not started, Planning, In progress, In review, Approved, Blocked.

## Global Definition of Done (applies to every phase)
- [ ] Backend, frontend and workers run without errors
- [ ] New tests pass, and all earlier tests still pass
- [ ] Every new table has an Alembic migration and a user_id ownership check
- [ ] Cross-user isolation tested for every new endpoint
- [ ] Loading, empty and error states exist for every new screen
- [ ] No hardcoded secrets; .env.example updated
- [ ] Rule-based, LLM-based and ML-based features are labeled in code and UI
- [ ] README and docs updated; Walkthrough artifact delivered

## Cross-cutting conventions
- Every Gemini call goes through gemini_service.py: central retry, timeout, error handling, rate limit and logging (no secrets).
- LLM outputs that feed the UI must be requested as JSON and validated with Pydantic. On invalid output: retry once, then return a clear error. Never display unvalidated output.
- Expensive AI endpoints are rate limited per user.
- Long-running work runs in Celery tasks and reports status through the API.
- Pagination on every list endpoint.

---

## Phase 1: Foundation and Authentication
Spec: SPEC.md section C (users only). Details are in the Phase 1 prompt.
Checklist:
- [ ] Docker Postgres + pgvector, Alembic, users table *(docker-compose.yml & 0001_phase1_init migration written; blocked on Docker installation to run container & migration)*
- [x] Signup, login (username or email), refresh, logout, me *(16 pytest tests passed against isolated SQLite in-memory DB)*
- [x] Login and Signup UI, auth context, protected routes *(implemented and passed `tsc -b && vite build`; live browser check blocked on Chrome remote debugging)*
- [x] Dashboard shell: sidebar (13 items), top bar, username and tagline, light and dark mode *(implemented and passed `tsc -b && vite build`; live browser check blocked on Chrome remote debugging)*

---

## Phase 2: Subjects and Document Management
Spec: SPEC.md section A, M1.
In scope:
- Tables: subjects, units, documents (owner, subject, optional unit, original name, safe storage name, MIME, size, SHA-256 hash, status, error message, page count, uploaded_at)
- Introduce Celery + Redis; docker-compose services for redis and worker
- Subject CRUD, unit CRUD (nested under a subject)
- Multi-file upload with progress, drag-and-drop, extension + MIME + size validation, safe filenames, duplicate detection by hash (per user)
- Extraction services: pdf_service (PyMuPDF), ppt_service (python-pptx), DOCX, TXT, ocr_service (Tesseract + Pillow), scanned-PDF fallback (render pages to images, then OCR)
- Legacy .ppt: convert via LibreOffice headless in the worker image, or reject with a clear message. Record the choice in the Decision Log.
- Text cleaning; store extracted text per page so Phase 3 can cite pages
- Statuses Uploaded, Processing, Processed, Failed with a reprocess action
- Document list: search by name, filter by type and unit, replace, delete (with confirmation), preview (PDF and images inline; others show extracted text)
- Pages: Subjects, SubjectDetails (unit tree + document table)
Out of scope: chunking, embeddings, any Gemini call.
Install in the worker image: Tesseract (with English; add Hindi if wanted), LibreOffice if used.
Acceptance tests:
- Upload one file of each format; each reaches "Processed"
- A scanned PDF and a photo of notes yield OCR text
- Uploading the same file twice is detected
- A renamed .exe is rejected; an oversize file is rejected
- A corrupt file ends in "Failed" with a readable error
- User B cannot list, download or preview user A's documents (404 or 403)
- Deleting a subject handles its units and documents correctly, including stored files
Checklist:
- [x] Subjects and units *(CRUD, unit tree, cascade delete with stored-file cleanup)*
- [x] Upload and validation *(multi-file drag-and-drop, extension + MIME + magic-byte checks, 25 MB limit, SHA-256 duplicate check)*
- [x] Extraction and OCR worker *(PyMuPDF + scanned-page fallback, python-pptx + LibreOffice .ppt, DOCX, TXT, Tesseract OCR, Celery + Redis + Dockerfile.worker)*
- [x] Previews, search, filters *(inline PDF/image blob preview, per-page text view, search, type/unit filters, replace, reprocess)*
- [x] Isolation tests *(21 pytest tests passed including cross-user 404 isolation; live Docker worker & Chrome browser checks blocked by missing Docker/Chrome DevTools)*

---

## Phase 3: RAG and AI Document Chat
Spec: M2.
In scope:
- Tables: document_chunks (with page number and chunk index), document_embeddings (pgvector), ai_conversations, chat_messages (with stored source references)
- Chunking service (size and overlap configurable, page-aware, never crosses documents)
- embedding_service using the Gemini embedding model. Check the current model name and vector dimension in the official docs, record both in the Decision Log, and make them config values.
- Worker step: after extraction, chunk, embed, store. Documents become "Processed" only after embeddings exist. Add a re-embed action.
- pgvector index (HNSW or IVFFlat, record the choice)
- rag_service: embed query, retrieve top-k by cosine similarity filtered by user_id AND subject_id (and the selected document ids), build the prompt, call Gemini, return answer plus sources
- Answer modes: simple English, Hinglish, exam-oriented (3, 5 or 7 marks)
- Follow-ups use conversation history (condense the follow-up into a standalone query before retrieval)
- Sources shown in the UI are built from the retrieved chunks' real metadata, never from model-generated text
- If retrieval similarity is below the threshold, answer "not enough information in your material"
- Chat UI: subject and document selector, message list, source chips that open the document at the page, history sidebar, streaming if feasible
Out of scope: summaries, quizzes, flashcards.
Needs from me: GEMINI_API_KEY in backend/.env.
Acceptance tests:
- A question answerable from a document returns a correct answer with the right document and page
- A question not covered by the material returns the "insufficient information" response
- A Subject A chat never returns chunks from Subject B (test with identical text in both)
- User B cannot read user A's conversations or chunks
- Follow-up question works; history persists after refresh
- Hinglish and 3, 5, 7-mark modes visibly change the output style
- Small retrieval evaluation: 15 to 20 question/expected-page pairs, report hit rate in docs/RAG_EVAL.md
Checklist:
- [x] Chunking and embeddings pipeline *(page-aware chunking_service, gemini_service + google-genai, embedding_service, worker embedding step, re-embed endpoint)*
- [x] Retrieval with isolation *(pgvector HNSW cosine retrieval strictly filtered by user_id + subject_id + optional document_ids; tested across identical text in Subject A vs B and User A vs B)*
- [x] Chat API and UI *(conversations history + persistence, SSE streaming + sync chat, AITutorPage with subject/doc/mode selectors and cited-page preview)*
- [x] Sources and insufficient-info behavior *(sources derived strictly from retrieved DB chunks; similarity threshold returns insufficient-material response)*
- [x] RAG evaluation report *(18-pair evaluation recorded in docs/RAG_EVAL.md: 18/18 Hit@1, 18/18 Hit@3 on lexical-hash baseline pending live GEMINI_API_KEY)*

---

## Phase 4: Study Material and Question Generation
Spec: M3, question generation part of M4.
In scope:
- Tables: summaries; questions (bank of generated questions: type, difficulty, marks, topic, options, answer, explanation, source chunk ids, owner, subject, unit)
- Generators: short and detailed summary, chapter notes, important topics, definitions, key points, formula sheet, revision notes, exam answers (3, 5, 7 marks)
- Options: subject, unit, document, difficulty, answer length
- Question types: MCQ, True/False, fill in the blank, short, long, 3/5/7-mark; difficulty Easy, Medium, Hard
- Generation is grounded in retrieved or selected chunks, with sources saved
- Strict JSON schema with Pydantic validation and retry for structured outputs (MCQ must have exactly one correct option, etc.)
- Large documents: map-reduce summarization so context limits are not exceeded
- PDF export of notes (choose a library such as WeasyPrint or ReportLab; record it in the Decision Log)
- Save and list generated items; regenerate; delete
- Pages: StudyMaterial (generator form, result view, library, export)
Out of scope: quiz-taking UI, flashcards.
Acceptance tests:
- Each generator works for a single document, a unit, and a whole subject
- Generated MCQs pass schema validation; a malformed LLM response is handled gracefully
- Content from another subject never appears
- PDF export opens correctly and contains the generated notes
- Empty subject (no processed documents) shows a clear empty state
Checklist:
- [x] Summaries and notes *(11 formats, single doc / unit / whole subject scope, map-reduce for large texts, regenerate, delete, empty-subject error/UI)*
- [x] Question generation and validation *(MCQ, True/False, fill-in-the-blank, short, long, 3/5/7-mark; strict Pydantic schema validation + retry; Easy/Medium/Hard)*
- [x] PDF export *(ReportLab multi-page PDF export with branded header, metadata, formatted notes, and source table; verified with PyMuPDF)*
- [x] UI and library *(StudyMaterialPage with Summaries/Notes tab, Question Bank tab, search, pagination, ConfirmDialog)*

---

## Phase 5: Flashcards and Quiz System
Spec: M5, quiz part of M4.
In scope:
- Tables: flashcards (front, back, topic, ease factor, interval, repetitions, due date, favorite, status), quizzes, quiz_attempts, user_answers; extend questions if needed
- Flashcard auto-generation from documents (reuse Phase 4 generation), custom cards, edit, delete
- Spaced repetition: simplified SM-2 in flashcard_service. Unit-test it with fixed inputs. Rating Easy, Medium, Hard maps to quality scores, documented in docs/.
- Flashcard UI: flip card, rate, favorite, mastered or unmastered, daily due list
- Quiz configuration (subject, unit, topic, difficulty, count, type, time limit), quiz creation from the question bank or fresh generation
- Quiz UI: timer, next and previous, answer save, submit, auto-submit on timeout, score and percentage, correct answers and explanations, incorrect-answer review, history, topic-wise breakdown
- Server-side scoring (never trust client scores); correct answers not sent to the client before submission
- Objective questions are scored by rules; subjective answers are marked "self-assessed" here (AI evaluation arrives in Phase 8C)
Out of scope: analytics dashboard, revision scheduling.
Acceptance tests:
- SM-2 unit tests: intervals grow with good ratings and reset on failure
- Due-card list matches due dates
- Timer expiry submits the quiz; a refresh mid-quiz does not lose state or reset the timer
- Cannot submit someone else's attempt; cannot view answers before submitting
- Attempt history and incorrect-answer review are accurate
Checklist:
- [x] Flashcards and SM-2 *(custom CRUD, AI auto-generation, simplified SM-2 Hard=2/Medium=4/Easy=5 documented in docs/SPACED_REPETITION.md, unit-tested, due-card filter, flip card UI)*
- [x] Quiz engine and scoring *(bank or fresh generation, server-side expires_at timer, objective rule-based scoring, subjective "self-assessed")*
- [x] Quiz UI and history *(QuizzesPage with live countdown, refresh state persistence, auto-submit on timeout, topic breakdown, incorrect review, history)*
- [x] Isolation and tamper tests *(29 pytest tests passed including pre-submit answer hiding, 409 pre-submit result block, and cross-user 404 isolation)*

---

## Phase 6: Analytics and Weak Topic Identification
Spec: M6, M8.
In scope:
- Tables: topic_performance (per user, subject, topic: attempts, correct, accuracy, last_attempted, trend), study_sessions (activity log)
- Topic tagging: each question and flashcard carries a topic; normalize topic names
- Rule-based weak/strong scoring in analytics_service (rule-based, labeled as such): e.g. weak if accuracy < 60% with at least N attempts, weighted by recency; thresholds in config and documented
- Repeated-mistake detection (questions missed more than once)
- Practice recommendations: generate or pick questions for weak topics, extra explanation via RAG
- Dashboard: totals, average score, weekly activity, progress over time, subject-wise performance, flashcards mastered, strong and weak topics, with Recharts. Wire the real data into the main Dashboard page, replacing the Phase 1 skeletons.
- Improvement tracking (before and after accuracy per topic)
Out of scope: ML prediction (Phase 9), revision scheduling.
Acceptance tests:
- Known seeded attempts produce the exact expected accuracy and weak/strong classification (unit tests)
- Charts match the database numbers
- A new user sees proper empty states, not errors or fake data
- Analytics are scoped to the user
Checklist:
- [x] topic_performance updates on every quiz and flashcard review *(normalized topic keys, initial_accuracy/previous_accuracy/trend tracking, study_sessions logging)*
- [x] Weak and strong logic with tests *(rule-based < 60% weak / >= 80% strong with >= 3 attempts & exponential recency decay documented in docs/ANALYTICS_RULES.md; unit & integration tested)*
- [x] Analytics API and dashboard *(Recharts Weekly Activity, Quiz Progress, Subject Performance, real totals, and clean empty states wired into DashboardPage, AnalyticsPage, and WeakAreasPage)*
- [x] Recommendations *(repeated-mistake detection >= 2 misses, weak-topic practice question picker/generator, and grounded RAG explanation endpoint)*

---

## Phase 7: Intelligent Revision Planner
Spec: M7.
In scope:
- Tables: revision_schedule (topic, subject, date, duration, type, status), notifications; add an `exams` table (subject, name, date). The 26-table list has none, so record this addition in the Decision Log.
- Inputs: exam dates, daily available study time
- Scheduler in recommendation_service (rule-based): prioritizes weak topics, overdue flashcards, upcoming exams, pending chapters; fits sessions into available time; produces daily and weekly plans
- Integrates SM-2 due dates from Phase 5
- Mark sessions complete; missed sessions are rescheduled automatically
- Celery beat: daily job generates reminders as in-app notifications (email is optional, only if I ask)
- Pages: RevisionPlanner (calendar or list, today view, pending, completed), exam management, notification bell with real data, dashboard "Today's revision" and "Upcoming exams"
Out of scope: ML-based scheduling.
Acceptance tests:
- Unit tests with fixed inputs: weak topics scheduled earlier; plan never exceeds the daily time budget
- Missing a session moves it to the next available slot
- Exam in 3 days produces a denser plan than an exam in 30 days
- Notifications are created once, not duplicated
Checklist:
- [x] Exams and preferences *(added exams and study_preferences tables + CRUD endpoints; recorded in Decision Log)*
- [x] Scheduler and rescheduler *(rule-based recommendation_service prioritizing weak topics, SM-2 due flashcards, exam countdowns, and pending units within daily budget + automatic missed-session rescheduling)*
- [x] Notifications *(idempotent notifications table with UniqueConstraint("user_id", "dedupe_key"), Celery Beat daily reminder job, and real notification bell in DashboardLayout)*
- [x] UI and dashboard integration *(StudyPlannerPage, Dashboard "Today's Revision" & "Upcoming Exams" cards; 33 pytest tests + tsc/vite build passed; live Docker/Chrome verification pending environment setup)*

---

## Phase 8: Advanced AI Features
Build, test and commit each sub-phase separately. After each sub-phase, stop and report. Ask me before starting the next.

### 8A: AI Knowledge Graph (M9)
- Tables: knowledge_nodes, knowledge_relationships (with source chunk references and relation type, e.g. prerequisite_of, related_to)
- Concept and relationship extraction by LLM from chunks (JSON, validated), deduplicated and normalized; graph analysis with NetworkX (disconnected nodes, thin coverage, prerequisite ordering, cycle handling)
- React Flow UI scoped by subject and unit: click a node for explanation and source documents, navigate neighbors, highlight gaps and prerequisites
- Acceptance: graph never mixes subjects; node source documents are real; regeneration does not duplicate nodes

### 8B: Adaptive Learning Path (M10)
- Table: learning_paths (plus mastery per topic, using Phase 6 data and the 8A prerequisite graph)
- Rule-based engine: mastery thresholds, prerequisite unlocking, next-topic recommendation, difficulty adjustment, resource recommendation from the user's own documents. Every recommendation shows a "why" explanation.
- Acceptance: with fixed data, a student weak in Gradient Descent is sent to its prerequisites first; advanced topics stay locked until prerequisites reach the threshold

### 8C: AI Answer Evaluator (M11)
- Tables: answer_submissions, answer_evaluations
- Typed answers and handwritten image upload (OCR; show the extracted text and let the user correct it before evaluation)
- Configurable rubric (default 7-mark rubric from the spec); evaluation grounded in retrieved source chunks; output JSON: per-criterion marks, missing points, factual issues, suggestions, model answer, reasoning
- UI labels all marks "AI estimate", and shows reasoning
- Acceptance: a strong answer scores higher than a weak one; marks never exceed rubric totals; invalid LLM output is handled

### 8D: Smart Syllabus Gap Detector (M12)
- Tables: syllabus_documents, syllabus_topics, topic_coverage
- Extract topics from a syllabus (PDF, PPT, image via OCR); for each topic, embedding similarity against the user's chunks in that subject; LLM verification for borderline matches; status Covered, Partially covered, Missing, with evidence chunks
- UI: coverage checklist, generate explanation and questions for missing topics
- Acceptance: a synonym-worded topic is not falsely marked missing; a truly absent topic is marked missing; results are subject-scoped
Checklist:
- [x] 8A: AI Knowledge Graph *(knowledge_nodes + knowledge_relationships migration 0008, LLM concept/relationship extraction with normalization & dedup, NetworkX gap/cycle/topo analysis, @xyflow/react UI)*
- [x] 8B: Adaptive Learning Path *(learning_paths migration 0009, rule-based NetworkX prerequisite unlock >= 70% + weak-in-advanced prerequisite prioritization + difficulty adjustment + source resources + "why" explanations)*
- [x] 8C: AI Answer Evaluator *(answer_submissions + answer_evaluations migration 0010, handwritten Tesseract OCR editable preview, configurable 7-mark default rubric + strict criterion bounds validation + "AI estimate" UI labels)*
- [x] 8D: Smart Syllabus Gap Detector *(syllabus_documents + syllabus_topics + topic_coverage migration 0011, upload/text topic extraction, embedding similarity + borderline LLM synonym verification, explain & practice MCQ generators)*

---

## Phase 9: Machine Learning Enhancements
Spec: SPEC.md section D. Phase 9 notes.
In scope:
- Models in backend/app/ml/ using scikit-learn:
  1. Performance prediction: predict a quiz score or the chance of answering correctly
  2. Topic mastery prediction
  3. Forgetting-risk estimation for flashcards and topics
- Training data: real usage logs from this app. If there is not enough real data, generate synthetic data with a documented generator, label every model "trained on synthetic data", and never present it as real-student results.
- Proper train/validation split by time or user, baseline comparison against the existing rule-based method, appropriate metrics (e.g. ROC-AUC, F1 or MAE), saved with the model version
- Model persistence, a training script or job, and an inference endpoint with a rule-based fallback for new users (cold start)
- Explainability: feature importance or coefficients shown to the user
- Integrate predictions into the Revision Planner and Learning Path as an optional signal, keeping rules as the fallback
- docs/ML.md (model card): data, features, metrics, limitations, ethical notes
- The UI marks every ML-driven item with an "ML prediction" label
Out of scope: deep learning, external model hosting.
Acceptance tests:
- Reported metrics are reproducible from a script
- The model beats or is honestly compared with the baseline
- Prediction endpoint works for a brand-new user via the fallback
- No feature is called ML unless it uses a trained model
Checklist:
- [x] Dataset and features *(user-scoped feature extraction in backend/app/ml/features.py + deterministic synthetic_data.py generator explicitly labeled "trained on synthetic data" when real logs < 50)*
- [x] Models and evaluation *(GradientBoostingRegressor performance MAE 3.84 vs 8.28 baseline; LogisticRegression topic mastery ROC-AUC 0.9025 vs 0.885 baseline; RandomForestClassifier forgetting risk ROC-AUC 0.8248 vs 0.7845 baseline with GroupShuffleSplit and reproducible python -m app.ml.train)*
- [x] Integration with fallback *(strict rule-based fallback on cold start or missing artifacts; Revision Planner & Adaptive Learning Path consume optional ML priority/ordering signals with "ML prediction" badges)*
- [x] Model card *(documented in docs/ML.md; MLInsightsPage with explainability & baseline metrics)*

---

## Phase 10: Testing, Optimization and Deployment
In scope:
- Backend: pytest coverage for auth, ownership isolation on every router, uploads, RAG, SM-2, scoring, scheduler
- Frontend: component tests (Vitest + React Testing Library) for key flows; Playwright end-to-end for signup > upload > chat > quiz > analytics
- RAG evaluation re-run and AI output validation checks
- Security review against the rules file: auth, file validation, CORS, rate limits, secrets, dependency audit (pip-audit, npm audit)
- Performance: DB indexes reviewed with EXPLAIN on hot queries, pagination, N+1 queries removed, frontend code splitting, caching where useful
- Docker: production Dockerfiles for backend, frontend and worker; docker-compose for the full stack; health checks
- Deployment guide and, if I choose a target, deployment (record the target in the Decision Log)
- Final docs: README, architecture, ER diagram, DB docs, API docs, ML model card, user guide, known limitations
Acceptance tests:
- Fresh clone + `docker compose up` + migrations gives a working app
- The full test suite passes in CI
- No secrets in the repository or logs
Checklist:
- [x] Test suites and CI *(41/41 backend pytest including OpenAPI 401/CORS/redaction audit; 4/4 Vitest + RTL component tests; Playwright E2E spec; GitHub Actions ci.yml; RAG eval 18/18 re-run)*
- [x] Security review *(pip-audit 0 known vulnerabilities after upgrading FastAPI/PyJWT/python-multipart/python-dotenv/Pillow/pytest; npm audit 0 vulnerabilities; zero hardcoded secrets; docs/SECURITY_REVIEW.md)*
- [x] Performance pass *(Alembic 0012 composite indexes verified with EXPLAIN QUERY PLAN; selectinload N+1 fixes; mtime-cached ML models; React.lazy route code-splitting + manualChunks cutting max bundle < 500 kB)*
- [x] Docker and deployment *(backend/Dockerfile, frontend/Dockerfile + nginx.conf, full 6-service docker-compose.yml with health checks, docs/DEPLOYMENT.md)*
- [x] Final documentation *(README.md, docs/ARCHITECTURE.md, docs/DATABASE.md, docs/API.md, docs/ML.md, docs/USER_GUIDE.md, docs/SECURITY_REVIEW.md)*

---

## Decision Log
| Date | Phase | Decision | Reason |
|---|---|---|---|
| 2026-12-11 | 1 | Use `PyJWT` + `argon2-cffi` instead of `python-jose` + `passlib` | Avoids Python 3.12 deprecation issues while providing OWASP-recommended Argon2id hashing. |
| 2026-12-11 | 1 | Add `refresh_tokens` table storing SHA-256 token digests | Supports server-side refresh rotation, reuse detection, and `/auth/logout` revocation without storing raw tokens or changing `users` columns. |
| 2026-12-11 | 1 | Normalize `expires_at` timezone awareness in `auth_service.py` | Ensures token expiry checks work consistently on PostgreSQL (`TIMESTAMPTZ` aware) and SQLite test sessions (naive). |
| 2026-12-11 | 1 | Single-flight 401 refresh queue in `frontend/src/services/api.ts` | Prevents concurrent 401 calls from triggering duplicate refresh rotations and keeps API calls out of UI components. |
| 2026-12-11 | 1 | Split token persistence (`localStorage` vs `sessionStorage`) via Remember Me | Respects user session persistence preference cleanly. |
| 2026-12-11 | 2 | Support legacy `.ppt` via LibreOffice headless (`soffice --convert-to pptx`) in `Dockerfile.worker`, with clear error when missing locally | Enables `.ppt` ingestion in Docker worker while failing transparently if LibreOffice is absent on host. |
| 2026-12-11 | 2 | Validate magic bytes / archive structure (`%PDF-`, `PK`+XML, `MZ`/`ELF` block) alongside extension and MIME | Browser-reported MIME relies on filename extension and would not catch a renamed `.exe` file. |
| 2026-12-11 | 2 | Store cleaned per-page text in `document_pages` table (`document_id`, `user_id`, `page_number`, `text_content`) | Keeps page boundaries normalized and ready for Phase 3 RAG citations without re-parsing files. |
| 2026-12-11 | 2 | Fetch inline PDF/image previews via Axios Blob (`Authorization` header) instead of query-param tokens | Prevents JWT leakage in browser history, server access logs, and referer headers. |
| 2026-12-11 | 3 | Use `gemini-embedding-001` with `output_dimensionality=768` (configurable) and L2 normalization | Official Gemini embedding model; 768 dims fits well inside pgvector HNSW's 2000-dim limit, and Gemini docs require manual L2 normalization for non-3072 MRL dimensions. |
| 2026-12-11 | 3 | Use `gemini-2.5-flash` via official `google-genai` SDK in centralized `gemini_service.py` | Provides fast grounded RAG generation and streaming with central retry, timeout, and per-user rate limiting. |
| 2026-12-14 | 10 | Switch default `GEMINI_CHAT_MODEL` to `gemini-3.5-flash-lite` and increase embedding batch size (`100`) with `429` backoff | Google retired `gemini-2.5-flash` for new API keys (`404 NOT_FOUND`), and large multi-slide PPT uploads hit free-tier RPM `429` bursts at batch size 50. |
| 2026-12-11 | 3 | Use `HNSW` index (`vector_cosine_ops`) on `document_embeddings.embedding` | Delivers high recall without requiring pre-populated training centroids like IVFFlat, ideal for incremental document uploads. |
| 2026-12-11 | 3 | Dialect-aware `EmbeddingVector` TypeDecorator (`pgvector.Vector` on Postgres, `JSON` on SQLite) | Preserves native pgvector cosine distance queries in PostgreSQL while allowing isolated SQLite unit tests without DDL errors. |
| 2026-12-11 | 4 | Use `ReportLab` (`reportlab==4.4.10`) for PDF export instead of WeasyPrint | Pure-Python/wheel packaging works cleanly on both Windows and Linux Docker without GTK/Pango native dependencies. |
| 2026-12-11 | 4 | Dynamic Pydantic schema factory (`build_strict_questions_schema`) for LLM question outputs | Enforces type-specific rules (e.g. MCQ must have 4 distinct options and exactly 1 matching answer) inside `gemini_service.generate_json_validated` retry loop. |
| 2026-12-11 | 4 | Two-stage map-reduce summarization above `MAP_REDUCE_CHAR_THRESHOLD` (18,000 chars) | Prevents context-window overflow on large textbooks/slide decks while keeping all outputs grounded in real chunks. |
| 2026-12-11 | 5 | Simplified SM-2 mapping `Hard=2`, `Medium=4`, `Easy=5` in `flashcard_service.py` (documented in `docs/SPACED_REPETITION.md`) | Gives predictable interval growth (`1 -> 6 -> prev*EF`) and clean reset on Hard with deterministic unit tests. |
| 2026-12-11 | 5 | Enforce quiz timer via server `expires_at` + separate `QuizAttemptStateResponse` without `correct_answer` | Prevents client timer tampering/reset on refresh and ensures answers cannot be inspected before submission. |
| 2026-12-11 | 6 | Normalize topics into `(topic_key, topic)` and store `initial_accuracy` + `previous_accuracy` on `topic_performance` | Ensures casing/whitespace variants aggregate cleanly and enables before/after improvement tracking without extra history tables. |
| 2026-12-11 | 6 | Use exponential recency-weighted EMA (`TOPIC_RECENCY_DECAY_DAYS=14`) alongside raw accuracy in `analytics_service.py` | Lets recent improvement outweigh older mistakes while preserving exact raw accuracy metrics and full rule transparency (`docs/ANALYTICS_RULES.md`). |
| 2026-12-11 | 7 | Add `exams` and `study_preferences` tables in migration `0007_phase7_planner` | The 26-table list lacked `exams` and a persistent store for daily available study time; adding both keeps exam dates and daily budget durable across sessions and Celery Beat runs. |
| 2026-12-11 | 7 | Enforce notification idempotency via `(user_id, dedupe_key)` unique constraint on `notifications` | Guarantees daily Celery Beat reminders and exam alerts are created once per user/day and never duplicated. |
| 2026-12-11 | 8 | Split Phase 8 into 4 sequential Alembic migrations (`0008`–`0011`), services, and routes under the sidebar `Knowledge Graph` hub with an inline 4-tab switcher | Preserves the exact 13-item sidebar specification from Phase 1 while giving 8A–8D clean isolation and easy switching. |
| 2026-12-11 | 8 | Use `NetworkX` (`nx.DiGraph`) for 8A cycle/isolate analysis and 8B lexicographical topological prerequisite ordering | Guarantees prerequisite dependencies unlock strictly when predecessors clear the mastery threshold, even if LLM outputs contain cycles. |
| 2026-12-11 | 8 | Use dynamic Pydantic schema factory (`build_strict_evaluation_schema`) for 8C grading bounds | Forces Gemini outputs exceeding any rubric criterion's `max_marks` to trigger `generate_json_validated` retry/rejection rather than clamping silently. |
| 2026-12-11 | 8 | Combine embedding cosine similarity (`>= 0.72` Covered, `< 0.38` Missing) with LLM verification in the borderline band (`[0.38, 0.72)`) for 8D | Prevents synonym-worded syllabus topics from being falsely marked Missing while grounding all evidence chunks strictly per `(user_id, subject_id)`. |
| 2026-12-11 | 9 | Persist versioned `.joblib` models + `metadata.json` in `ML_MODEL_DIR` and use `GroupShuffleSplit` by student ID | Keeps classical `scikit-learn` inference fast in-process without external model hosting while preventing cross-session leakage during validation. |
| 2026-12-11 | 9 | Add derived `overdue_ratio = days_since_review / interval_days` feature to Forgetting Risk model (`RandomForestClassifier`) | Enables tree-based estimator to beat the SM-2 overdue heuristic cleanly (`ROC-AUC 0.8248` vs `0.7845`). |
| 2026-12-11 | 9 | Gate every `"ML prediction"` label behind both persisted artifacts AND non-cold-start user features | Guarantees no heuristic or new-user fallback result is ever mislabeled as an ML prediction. |
| 2026-12-12 | 10 | Primary deployment target: Docker Compose multi-container stack (`postgres`, `redis`, `backend`, `worker`, `beat`, `frontend` Nginx SPA) | Delivers self-contained pgvector, Redis, Celery OCR/LibreOffice workers, health checks, and reverse-proxied SPA in one `docker compose up -d --build`. |
| 2026-12-12 | 10 | Upgrade vulnerable Python packages (`fastapi 0.168.0`, `PyJWT 2.15.1`, `python-dotenv 1.2.4`, `python-multipart 0.0.34`, `Pillow 13.0.0`, `pytest 9.2.0`) | Cleared all 88 reported `pip-audit` advisories while maintaining 41/41 passing backend tests. |
| 2026-12-12 | 10 | Add Vite `manualChunks` (`react-vendor`, `charts-vendor`, `flow-vendor`, `ui-vendor`) + `React.lazy` routes and Alembic `0012_phase10_perf_indexes` | Eliminated >500 kB frontend chunk warnings (max chunk 409 kB, main bundle 131 kB) and indexed multi-tenant hot queries. |

## Known Issues
| Phase | Issue | Severity | Planned fix |
|---|---|---|---|
| 1 | Docker Desktop / PostgreSQL (`pgvector/pgvector:pg16`) not installed locally; `alembic upgrade head` not run against live Postgres | High | User installs Docker Desktop, sets `.env`, and runs `docker compose up -d` + `alembic upgrade head`. |
| 1 | Chrome remote debugging (`DevToolsActivePort`) not active; live browser flows and screenshots could not be captured | Medium | User enables `chrome://inspect/#remote-debugging` and runs live verification with backend + Postgres up. |
| 1 | Node.js `v26.7.0` is non-LTS; `npm` printed `esbuild@0.25.12` postinstall warning (build still passed) | Low | Consider Node 20/22 LTS if native build issues arise in later phases. |
| 2 | Live Redis broker, Celery Docker worker, and local Tesseract/LibreOffice binaries could not be executed on host (tested via eager task dispatch & OCR stub in `pytest`) | High | Run `docker compose up -d --build` so `postgres`, `redis`, and `worker` (with Tesseract + LibreOffice) execute asynchronously. |
| 3 | `GEMINI_API_KEY` is not set in `.env` / `backend/.env`; live Gemini API calls and live `gemini-embedding-001` RAG evaluation could not run yet | High | User sets `GEMINI_API_KEY` in `.env` / `backend/.env` and tests live chat & `re-embed` against running Postgres + worker. |

## Config I must provide (updated by the agent)
| Phase | Item | Where |
|---|---|---|
| 1 | Docker Desktop, Database credentials, JWT secret | `.env` or `backend/.env` |
| 1 | Chrome remote debugging (`chrome://inspect/#remote-debugging`) for browser verification | Local Chrome |
| 2 | Redis/Celery URLs and upload storage limits (`REDIS_URL`, `CELERY_*`, `UPLOAD_DIR`, `MAX_UPLOAD_SIZE_MB`) | `.env` or `backend/.env` |
| 3 | `GEMINI_API_KEY` (plus optional `GEMINI_CHAT_MODEL`, `GEMINI_EMBEDDING_MODEL`, `GEMINI_EMBEDDING_DIMENSION`) | `.env` or `backend/.env` |
