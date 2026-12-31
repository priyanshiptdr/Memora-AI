export type MaterialType =
  | "short_summary"
  | "detailed_summary"
  | "chapter_notes"
  | "important_topics"
  | "definitions"
  | "key_points"
  | "formula_sheet"
  | "revision_notes"
  | "exam_3_marks"
  | "exam_5_marks"
  | "exam_7_marks";

export type DifficultyLevel = "Easy" | "Medium" | "Hard";
export type AnswerLength = "short" | "medium" | "detailed";

export type QuestionType =
  | "mcq"
  | "true_false"
  | "fill_blank"
  | "short"
  | "long"
  | "exam_3_marks"
  | "exam_5_marks"
  | "exam_7_marks";

export interface MaterialSourceRef {
  document_id: string;
  document_name: string;
  page_number: number;
  chunk_id: string;
  excerpt: string;
}

export interface StudySummary {
  id: string;
  user_id: string;
  subject_id: string;
  unit_id: string | null;
  document_id: string | null;
  title: string;
  material_type: MaterialType;
  difficulty: DifficultyLevel;
  answer_length: AnswerLength;
  content_markdown: string;
  structured_payload: {
    key_highlights?: string[];
    map_reduce_used?: boolean;
  };
  source_chunk_ids: string[];
  sources: MaterialSourceRef[];
  created_at: string;
  updated_at: string;
}

export interface PaginatedSummaries {
  items: StudySummary[];
  total: number;
  page: number;
  page_size: number;
}

export interface SummaryGeneratePayload {
  subject_id: string;
  unit_id?: string | null;
  document_id?: string | null;
  material_type: MaterialType;
  difficulty: DifficultyLevel;
  answer_length: AnswerLength;
  focus_topic?: string | null;
}

export interface BankQuestion {
  id: string;
  user_id: string;
  subject_id: string;
  unit_id: string | null;
  document_id: string | null;
  question_type: QuestionType;
  difficulty: DifficultyLevel;
  marks: number;
  topic: string;
  question_text: string;
  options: string[] | null;
  correct_answer: string;
  explanation: string;
  source_chunk_ids: string[];
  sources: MaterialSourceRef[];
  created_at: string;
  updated_at: string;
}

export interface PaginatedQuestions {
  items: BankQuestion[];
  total: number;
  page: number;
  page_size: number;
}

export interface QuestionGeneratePayload {
  subject_id: string;
  unit_id?: string | null;
  document_id?: string | null;
  question_type: QuestionType;
  difficulty: DifficultyLevel;
  count: number;
  focus_topic?: string | null;
}
