# Memora AI — System Architecture

## 1. High-Level Architecture

Memora AI uses a strict **service-layer separation**:
- **Presentation Layer (`frontend/src/pages/`, `frontend/src/components/`):** React 18 + TypeScript + Vite SPA styled with Tailwind CSS and shadcn/ui, lazy-loaded per route (`React.lazy` + `Suspense`) and split into vendor chunks (`react-vendor`, `charts-vendor`, `flow-vendor`, `ui-vendor`). Presentation components never make raw HTTP calls; all API traffic flows through `frontend/src/services/`.
- **API Transport & Auth Layer (`backend/app/api/routes/`):** Thin FastAPI routers validating inputs via Pydantic v2 schemas, injecting authenticated `User` context (`Depends(get_current_user)`), and delegating 100% of business logic to `backend/app/services/`.
- **Domain Service Layer (`backend/app/services/`):** Enforces mandatory `user_id` ownership filtering across every DB query and storage path, wraps Gemini API calls inside centralized `gemini_service.py` (retry, timeout, rate limiting, strict Pydantic JSON validation), and exposes deterministic rule-based engines (SM-2, analytics, scheduler, learning path).
- **Async Background Pipeline (`backend/app/tasks/`, Celery + Redis):** Handles multi-format text extraction (`PyMuPDF`, `python-pptx`, LibreOffice `.ppt`, `python-docx`, TXT, `Tesseract OCR`), chunking, `gemini-embedding-001` vector indexing, and Celery Beat daily revision reminder notifications.
- **ML Inference & Training (`backend/app/ml/`):** Local `scikit-learn` pipelines (`GradientBoostingRegressor`, `LogisticRegression`, `RandomForestClassifier`) with student-grouped evaluation, mtime-cached `.joblib` inference, and strict cold-start rule-based fallback.

```mermaid
flowchart LR
  User["Student Browser (React 18 SPA)"] -->|HTTPS JSON + JWT| Nginx["Nginx / Vite Dev"]
  Nginx -->|/api/v1/*| FastAPI["FastAPI Backend"]
  FastAPI -->|SQLAlchemy 2.x| PG["PostgreSQL 16 + pgvector"]
  FastAPI -->|Tasks| Redis["Redis 7 Broker"]
  Redis --> Worker["Celery Worker (PyMuPDF, Tesseract, LibreOffice)"]
  Beat["Celery Beat"] -->|Daily Reminders| Redis
  Worker -->|Embeddings & Text| PG
  FastAPI -->|Centralized Retry & Rate Limit| Gemini["Google Gemini API (2.5 Flash + embedding-001)"]
  FastAPI -->|Local In-Process Inference| SK["scikit-learn .joblib Artifacts"]
```

## 2. AI Honesty & Methodology Tagging
- **Rule-based features:** SM-2 flashcard intervals, rule-based weak/strong topic classification (`analytics_service.py`), revision planner time-budget allocation (`recommendation_service.py`), prerequisite unlock engine (`learning_path_service.py`), objective quiz scoring (`quiz_service.py`), and cold-start ML fallbacks.
- **LLM-based / Grounded RAG:** Document chat, 11 study material generators, strict-validated question generation, Knowledge Graph concept extraction, Answer Evaluator (`"AI estimate"`), and Syllabus Gap borderline synonym verification. Citations come strictly from stored `DocumentChunk` / `Document` metadata.
- **ML-based features:** Next quiz score prediction, topic mastery probability, and forgetting-risk estimation (`ml_service.py`), labeled `"ML prediction"` only when trained `.joblib` artifacts score non-cold-start user features.
