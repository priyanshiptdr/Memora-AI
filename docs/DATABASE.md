# Memora AI — Database Schema & Performance Guide

## 1. Migration History (Alembic `0001` – `0012`)
1. `0001_phase1_init`: Enable `vector` extension; create `users`, `refresh_tokens`.
2. `0002_phase2_subjects_docs`: Create `subjects`, `units`, `documents`, `document_pages`.
3. `0003_phase3_rag_chat`: Create `document_chunks`, `document_embeddings` (`vector(768)` + HNSW cosine index), `ai_conversations`, `chat_messages`.
4. `0004_phase4_study_material`: Create `summaries`, `questions`.
5. `0005_phase5_flashcards_quizzes`: Create `flashcards`, `quizzes`, `quiz_attempts`, `user_answers`.
6. `0006_phase6_analytics`: Create `topic_performance`, `study_sessions`.
7. `0007_phase7_planner`: Create `exams`, `study_preferences`, `revision_schedule`, `notifications`.
8. `0008_phase8a_knowledge_graph`: Create `knowledge_nodes`, `knowledge_relationships`.
9. `0009_phase8b_learning_paths`: Create `learning_paths`.
10. `0010_phase8c_answer_evaluator`: Create `answer_submissions`, `answer_evaluations`.
11. `0011_phase8d_syllabus_gap`: Create `syllabus_documents`, `syllabus_topics`, `topic_coverage`.
12. `0012_phase10_perf_indexes`: Add composite indexes `ix_documents_user_sub_status`, `ix_doc_chunks_user_sub_doc`, `ix_quiz_attempts_user_status_sub`, `ix_rev_sched_user_status_date`.

## 2. Entity-Relationship Overview

```mermaid
erDiagram
  users ||--o{ subjects : owns
  users ||--o{ refresh_tokens : issues
  subjects ||--o{ units : contains
  subjects ||--o{ documents : stores
  documents ||--o{ document_pages : extracts
  documents ||--o{ document_chunks : chunks
  document_chunks ||--|| document_embeddings : embeds
  subjects ||--o{ ai_conversations : scopes
  ai_conversations ||--o{ chat_messages : logs
  subjects ||--o{ summaries : generates
  subjects ||--o{ questions : banks
  subjects ||--o{ flashcards : decks
  subjects ||--o{ quizzes : configures
  quizzes ||--o{ quiz_attempts : records
  quiz_attempts ||--o{ user_answers : stores
  subjects ||--o{ topic_performance : aggregates
  subjects ||--o{ study_sessions : logs
  subjects ||--o{ exams : schedules
  users ||--|| study_preferences : configures
  subjects ||--o{ revision_schedule : plans
  users ||--o{ notifications : notifies
  subjects ||--o{ knowledge_nodes : maps
  knowledge_nodes ||--o{ knowledge_relationships : links
  subjects ||--o{ learning_paths : orders
  subjects ||--o{ answer_submissions : collects
  answer_submissions ||--|| answer_evaluations : grades
  subjects ||--o{ syllabus_documents : scans
  syllabus_documents ||--o{ syllabus_topics : extracts
  syllabus_topics ||--|| topic_coverage : classifies
```

## 3. Hot Query Index Verification (`EXPLAIN`)
Verified via [explain_hot_queries.py](file:///c:/Users/priya/OneDrive/Desktop/Memora%20AI/backend/scripts/explain_hot_queries.py):
- `documents (user_id, subject_id, status)` -> uses `SEARCH documents USING INDEX ix_documents_user_sub_status`
- `document_chunks (user_id, subject_id)` -> uses `SEARCH document_chunks USING INDEX ix_document_chunks_user_subject`
- `revision_schedule (user_id, status, scheduled_date)` -> uses `SEARCH revision_schedule USING INDEX ix_rev_sched_user_status_date`
- `quiz_attempts (user_id, status, submitted_at)` -> uses `SEARCH quiz_attempts USING INDEX ix_quiz_attempts_user_status_sub`
- Eager loading (`selectinload`) added on `SyllabusTopic.coverage` and `AnswerSubmission.evaluation` to eliminate N+1 child selects.
