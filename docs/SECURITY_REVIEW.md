# Memora AI — Phase 10 Security Review (`docs/SECURITY_REVIEW.md`)

## 1. Automated Dependency & Vulnerability Audits
- **Backend (`pip-audit -r requirements.txt`):** **`No known vulnerabilities found`** after remediating pinned advisories in `fastapi` (`0.168.0` / `starlette`), `PyJWT` (`2.15.1`), `python-dotenv` (`1.2.4`), `python-multipart` (`0.0.34`), `Pillow` (`13.0.0`), and `pytest` (`9.2.0`).
- **Frontend (`npm audit`):** **`found 0 vulnerabilities`** across `411` audited npm packages.

## 2. Authentication, Ownership Isolation & Secrets
- **Route protection audit ([test_phase10_security_isolation.py](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/backend/app/tests/test_phase10_security_isolation.py)):** Verified dynamically via `app.openapi()` that every non-public `/api/v1/*` endpoint rejects unauthenticated requests with `401 Unauthorized`.
- **Cross-user isolation:** Every service layer query (`subjects`, `units`, `documents`, `rag`, `study_materials`, `questions`, `flashcards`, `quizzes`, `analytics`, `planner`, `notifications`, `knowledge_graph`, `learning_paths`, `answer_eval`, `syllabus`, `ml`) filters strictly by authenticated `user_id` (+ `subject_id` where scoped) and returns `404` on foreign resources.
- **CORS:** Explicit `CORS_ORIGINS` list with `Wildcard '*'` forbidden by Pydantic validator when `allow_credentials=True`; tested against unlisted origin (`https://evil-attacker.example`).
- **Secrets & Logging:** Static regex scan confirmed zero hardcoded API keys or private keys in `backend/app/`, `frontend/src/`, or `.env.example`. `SensitiveDataFilter` in [logging.py](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/backend/app/core/logging.py) scrubs Bearer tokens, `GEMINI_API_KEY`, `DATABASE_URL`, and password strings from logs.
- **Upload Security:** [file_validation.py](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/backend/app/utils/file_validation.py) enforces allowlisted extensions + MIME types + magic bytes / executable signature blocking + 25 MB size limit + UUID storage names + path traversal prevention (`Path.is_relative_to`).
- **AI Rate Limiting & Output Validation:** Per-user Gemini rate limiting (`AI_RATE_LIMIT_PER_MINUTE=20`) and strict Pydantic schema validation with retry-once before rejection on all structured LLM outputs.
