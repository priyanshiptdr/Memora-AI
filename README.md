# Memora AI

> **"Learn Smarter. Remember Better. Achieve More."**

An AI-powered personalized learning platform built with React 18 + TypeScript + Tailwind CSS, FastAPI + SQLAlchemy 2.x + Alembic, PostgreSQL 16 + pgvector, Celery + Redis, and the Google Gemini API.

## Implemented Phases
- **Phase 1 — Foundation & Authentication:** JWT access + refresh tokens (rotation & revocation), Argon2 password hashing, explicit CORS, redacted logging, Login/Signup pages, AuthContext, ProtectedRoutes, and 13-item responsive Dashboard shell with light/dark mode.
- **Phase 2 — Subjects & Document Management:** Subject & Unit CRUD, multi-file drag-and-drop upload with magic-byte + MIME + size + SHA-256 duplicate validation, Celery + Redis extraction/OCR pipeline (`PyMuPDF`, `python-pptx`, LibreOffice `.ppt`, `python-docx`, TXT, Tesseract OCR), search/filters, replace/reprocess/delete, and inline preview.
- **Phase 3 — RAG & AI Document Chat:** Page-aware chunking, L2-normalized `gemini-embedding-001` (`768` dims) with `pgvector` HNSW cosine index, grounded RAG chat (`/rag/chat` & `/rag/chat/stream` SSE) strictly scoped by `user_id` + `subject_id` + document filter, follow-up query condensation, 5 answer modes, and clickable page-level source chips.
- **Phase 4 — Study Material & Question Generation:** 11 study material formats with map-reduce summarization for large docs, ReportLab PDF export, and strict Pydantic-validated Question Bank generation (`MCQ`, `True/False`, `Fill Blank`, `Short`, `Long`, `3/5/7-mark`).
- **Phase 5 — Flashcards & Quiz System:** Simplified SM-2 flashcards ([SPACED_REPETITION.md](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/docs/SPACED_REPETITION.md)) and server-timed practice quizzes with anti-tamper answer hiding, rule-based objective scoring, and `"self-assessed"` subjective marking.
- **Phase 6 — Analytics & Weak Topics:** `topic_performance` and `study_sessions` hooks, rule-based weak/strong classification ([ANALYTICS_RULES.md](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/docs/ANALYTICS_RULES.md)), repeated-mistake detection, targeted practice & RAG explanations, and Recharts dashboards.
- **Phase 7 — Intelligent Revision Planner:** `exams`, `study_preferences`, `revision_schedule`, and idempotent `notifications`, rule-based scheduler prioritizing weak topics, SM-2 due flashcards, upcoming exam urgency, and pending chapters within daily time budgets, automatic missed-session rescheduling, Celery Beat daily reminders, real notification bell, and `StudyPlannerPage`.
- **Phase 8 — Advanced AI Features (8A–8D):**
  - **8A AI Knowledge Graph:** LLM concept/relationship extraction with deduplication, `NetworkX` cycle/isolate/prerequisite analysis, and `@xyflow/react` subject/unit concept explorer (`KnowledgeGraphPage`).
  - **8B Adaptive Learning Path:** Rule-based `NetworkX` + Phase 6 `topic_performance` prerequisite unlock engine (`>= 70%`), weak-in-advanced prerequisite prioritization, difficulty adaptation, real document resources, and `"why"` explanations (`LearningPathPage`).
  - **8C AI Answer Evaluator:** Typed + Tesseract OCR handwritten upload with editable review before submission, configurable 7-mark rubric, strict Pydantic criterion-bounds validation, RAG grounding, and explicit `"AI estimate"` labels (`AnswerEvaluatorPage`).
  - **8D Smart Syllabus Gap Detector:** File/text syllabus extraction, embedding similarity + borderline LLM synonym verification (`Covered`, `Partially covered`, `Missing`), real evidence chunks, and missing-topic explanation/MCQ actions (`SyllabusGapPage`).
- **Phase 9 — Machine Learning Enhancements:** Classical `scikit-learn` models (`GradientBoostingRegressor` performance predictor, `LogisticRegression` topic mastery classifier, `RandomForestClassifier` forgetting-risk estimator) with reproducible training (`python -m app.ml.train`), explicit `"trained on synthetic data"` provenance when real logs are below threshold, strict cold-start rule-based fallback, feature explainability, Revision Planner & Learning Path integration, `MLInsightsPage`, and model card ([ML.md](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/docs/ML.md)).
- **Phase 10 — Testing, Optimization & Deployment:** Cross-router 401/CORS/log-redaction security tests, Vitest + RTL component tests, Playwright E2E spec, composite DB indexes (`0012_phase10_perf_indexes`) + `EXPLAIN` script + `selectinload` N+1 fixes, React route code-splitting + vendor chunking, production Dockerfiles + full `docker-compose.yml` + GitHub Actions CI ([ci.yml](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/.github/workflows/ci.yml)).

## Documentation
- [Architecture](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/docs/ARCHITECTURE.md)
- [Database Schema & ER Diagram](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/docs/DATABASE.md)
- [API Reference](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/docs/API.md)
- [ML Model Card](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/docs/ML.md)
- [Deployment Guide](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/docs/DEPLOYMENT.md)
- [User Guide & Limitations](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/docs/USER_GUIDE.md)
- [RAG Evaluation](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/docs/RAG_EVAL.md) · [Analytics Rules](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/docs/ANALYTICS_RULES.md) · [Spaced Repetition](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/docs/SPACED_REPETITION.md)

## Prerequisites
- Python 3.11+ (tested on 3.12)
- Node.js 20+ LTS & npm
- Docker & Docker Compose (`pgvector/pgvector:pg16`, `redis:7-alpine`, Celery worker + beat)
- Google `GEMINI_API_KEY` (for embeddings, AI Tutor chat, and AI generation)

## Quick Start

### 1. Environment Variables
```bash
cp .env.example .env
```
Update `POSTGRES_PASSWORD`, `DATABASE_URL`, `JWT_SECRET_KEY`, and `GEMINI_API_KEY` in `.env` (or `backend/.env`).

### 2. Start PostgreSQL (`pgvector`), Redis & Celery Worker
```bash
docker compose up -d --build
```

### 3. Backend Setup & Migrations
```bash
cd backend
python -m venv .venv
# Windows PowerShell:
.venv\Scripts\Activate.ps1
pip install -r requirements.txt
alembic upgrade head
uvicorn app.main:app --reload --port 8000
```

### 4. Frontend Setup
```bash
cd frontend
npm install
npm run dev
```
Open `http://localhost:5173`.
