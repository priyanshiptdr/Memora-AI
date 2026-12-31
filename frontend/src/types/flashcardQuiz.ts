export type FlashcardRating = "Hard" | "Medium" | "Easy";
export type FlashcardStatus = "learning" | "mastered";

export interface Flashcard {
  id: string;
  user_id: string;
  subject_id: string;
  unit_id: string | null;
  document_id: string | null;
  front: string;
  back: string;
  topic: string;
  ease_factor: number;
  interval_days: number;
  repetitions: number;
  due_date: string;
  is_favorite: boolean;
  status: FlashcardStatus;
  created_at: string;
  updated_at: string;
}

export interface PaginatedFlashcards {
  items: Flashcard[];
  total: number;
  due_count: number;
  page: number;
  page_size: number;
}

export interface Quiz {
  id: string;
  user_id: string;
  subject_id: string;
  unit_id: string | null;
  title: string;
  topic_filter: string | null;
  difficulty: string | null;
  question_type: string | null;
  time_limit_seconds: number | null;
  question_count: number;
  total_marks: number;
  created_at: string;
}

export interface PaginatedQuizzes {
  items: Quiz[];
  total: number;
  page: number;
  page_size: number;
}

export interface QuizQuestionPrompt {
  id: string;
  question_type: string;
  difficulty: string;
  marks: number;
  topic: string;
  question_text: string;
  options: string[] | null;
}

export interface QuizAttemptState {
  attempt_id: string;
  quiz_id: string;
  quiz_title: string;
  status: "in_progress" | "submitted" | "timed_out";
  started_at: string;
  expires_at: string | null;
  remaining_seconds: number | null;
  current_question_index: number;
  questions: QuizQuestionPrompt[];
  saved_answers: Record<string, string>;
}

export interface QuizQuestionReviewItem {
  question_id: string;
  question_type: string;
  difficulty: string;
  marks: number;
  topic: string;
  question_text: string;
  options: string[] | null;
  selected_answer: string | null;
  correct_answer: string;
  explanation: string;
  is_correct: boolean | null;
  scoring_mode: "rule_based" | "self_assessed";
  marks_awarded: number;
}

export interface TopicBreakdownItem {
  topic: string;
  total: number;
  objective_total: number;
  correct: number;
  accuracy: number;
}

export interface QuizAttemptResult {
  attempt_id: string;
  quiz_id: string;
  quiz_title: string;
  status: "submitted" | "timed_out";
  started_at: string;
  submitted_at: string;
  score: number;
  max_score: number;
  percentage: number;
  objective_count: number;
  objective_correct: number;
  subjective_count: number;
  items: QuizQuestionReviewItem[];
  incorrect_items: QuizQuestionReviewItem[];
  topic_breakdown: TopicBreakdownItem[];
}

export interface QuizAttemptSummary {
  attempt_id: string;
  quiz_id: string;
  quiz_title: string;
  subject_id: string;
  status: "in_progress" | "submitted" | "timed_out";
  started_at: string;
  submitted_at: string | null;
  score: number;
  max_score: number;
  percentage: number;
}

export interface PaginatedAttemptHistory {
  items: QuizAttemptSummary[];
  total: number;
  page: number;
  page_size: number;
}
