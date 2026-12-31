# Memora AI — Deployment & Operations Guide

## 1. Local / Self-Hosted Docker Compose Stack (Primary Target)
The full stack is defined in [docker-compose.yml](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/docker-compose.yml):
- **`postgres`** (`pgvector/pgvector:pg16`): Relational + 768-dim HNSW vector store.
- **`redis`** (`redis:7-alpine`): Celery broker and result backend.
- **`backend`** ([Dockerfile](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/backend/Dockerfile)): Runs `alembic upgrade head` automatically on startup, then serves FastAPI on port `8000` with HTTP `/api/v1/health` probe.
- **`worker`** ([Dockerfile.worker](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/backend/Dockerfile.worker)): Celery extraction/OCR/embedding worker with `tesseract-ocr` (English + Hindi) and `libreoffice-impress` headless.
- **`beat`**: Celery Beat scheduler triggering daily revision notification reminders.
- **`frontend`** ([Dockerfile](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/frontend/Dockerfile)): Multi-stage Vite build served by `nginx:1.27-alpine` on port `3000`, reverse-proxying `/api/` to `backend:8000`.

### Fresh Clone Quick Start
1. Copy `.env.example` to `.env` and populate strong secrets (`POSTGRES_PASSWORD`, `JWT_SECRET_KEY`, and `GEMINI_API_KEY`).
2. Start all services and run migrations automatically:
   ```bash
   docker compose up -d --build
   ```
3. Verify health checks:
   ```bash
   docker compose ps
   curl http://localhost:8000/api/v1/health
   ```
4. Train initial Phase 9 ML models inside the backend container (synthetic bootstrap until real logs >= 50):
   ```bash
   docker compose exec backend python -m app.ml.train
   ```
5. Open `http://localhost:3000`.

## 2. Cloud Deployment Notes (Render / Railway / VPS)
- Deploy `backend` & `worker` from `backend/Dockerfile` / `backend/Dockerfile.worker` against managed PostgreSQL with `pgvector` enabled and managed Redis.
- Set `CORS_ORIGINS` strictly to your deployed frontend origin (never `*` with credentials).
- Persist `/app/storage/uploads` and `/app/ml_artifacts` on durable volumes (or mount object storage).
