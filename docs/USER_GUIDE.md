# Memora AI — Student User Guide & Known Limitations

> **"Learn Smarter. Remember Better. Achieve More."**

## 1. Getting Started
1. Sign up on `/signup` with a username, email, and strong password (min 8 chars with uppercase, lowercase, digit, and special character).
2. Create a **Subject** (e.g. *Machine Learning*) and optional **Units** inside **Subjects**.
3. Upload course materials (**PDF, PPT/PPTX, DOCX, TXT, or handwritten images**) under **Documents** or directly inside a Subject. Wait for status **`Processed`**.

## 2. Core Study Workflows
- **AI Tutor (`/tutor`):** Select a Subject (and optional documents) and choose your preferred mode (`Simple English`, `Hinglish`, `3-Mark`, `5-Mark`, or `7-Mark`). Answers cite real source document pages; if the topic isn't in your notes, the tutor states that explicitly.
- **Study Material (`/study-material`):** Generate structured summaries, definitions, formula sheets, revision notes, or Practice Questions, and export notes to PDF.
- **Flashcards (`/flashcards`):** Review daily due cards with SM-2 ratings (`Hard`, `Medium`, `Easy`) or auto-generate flashcards from your subject documents.
- **Quizzes (`/quizzes`):** Take timed quizzes with server-side countdown persistence, objective auto-scoring, `"self-assessed"` subjective review, and topic breakdowns.
- **Analytics & Weak Areas (`/analytics`, `/weak-areas`):** Inspect rule-based accuracy charts, repeated mistakes, and practice recommendations.
- **Intelligent Revision Planner (`/study-planner`):** Add upcoming exams and daily study time budgets; generate schedules and mark sessions complete or missed (auto-rescheduled).
- **Advanced AI Hub (`/knowledge-graph`, `/learning-path`, `/answer-evaluator`, `/syllabus-gap`):**
  - Explore interactive Knowledge Graphs with NetworkX cycle/gap diagnostics.
  - Follow prerequisite-gated Adaptive Learning Paths with `"why"` explanations.
  - Evaluate typed or OCR-extracted handwritten answers (`"AI estimate"` rubric scores).
  - Detect Syllabus Gaps across your subject notes and generate study guides/MCQs for missing topics.
- **ML Insights (`/ml-insights`):** View predicted quiz scores, topic mastery probabilities, forgetting risk estimates, and feature importances (`Rule-based fallback` on cold start; `"ML prediction"` once study logs and trained models exist).

## 3. Known Limitations
- Legacy `.ppt` conversion and scanned-PDF/image OCR require Docker worker (`libreoffice-impress` + `tesseract-ocr`).
- Live AI Tutor chat, RAG embeddings, material generation, Knowledge Graph extraction, Answer Evaluation, and Syllabus Gap LLM checks require a valid backend `GEMINI_API_KEY`.
- Phase 9 ML models ship bootstrapped on synthetic trajectories (`"trained on synthetic data"`) until real user history meets `ML_MIN_REAL_SAMPLES=50`.
- Live PostgreSQL (`pgvector`), Docker Compose startup, and live Playwright/Chrome end-to-end execution require Docker Desktop and browser binaries installed on the host.
