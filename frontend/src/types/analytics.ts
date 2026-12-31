import type { SourceReference } from "@/types/rag";
import type { BankQuestion } from "@/types/studyMaterial";

export type TopicClassification = "weak" | "moderate" | "strong" | "insufficient_data";
export type TopicTrend = "improving" | "declining" | "stable";

export interface DashboardTotals {
  subjects_count: number;
  documents_count: number;
  processed_documents_count: number;
  flashcards_total: number;
  flashcards_mastered: number;
  flashcards_due: number;
  quizzes_taken: number;
  average_quiz_score: number;
}

export interface WeeklyActivityPoint {
  date: string;
  label: string;
  sessions: number;
  attempts: number;
  correct: number;
}

export interface ProgressPoint {
  date: string;
  quiz_title: string;
  percentage: number;
}

export interface SubjectPerformanceItem {
  subject_id: string;
  subject_name: string;
  color: string;
  attempts: number;
  correct: number;
  accuracy: number;
  flashcards_mastered: number;
}

export interface TopicPerformanceItem {
  id: string;
  subject_id: string;
  subject_name: string;
  topic_key: string;
  topic: string;
  attempts: number;
  correct: number;
  accuracy: number;
  weighted_score: number;
  initial_accuracy: number | null;
  previous_accuracy: number | null;
  improvement_delta: number;
  trend: TopicTrend;
  classification: TopicClassification;
  last_attempted: string | null;
}

export interface RepeatedMistakeItem {
  question_id: string;
  subject_id: string;
  subject_name: string;
  topic: string;
  question_text: string;
  question_type: string;
  miss_count: number;
  last_missed_at: string;
}

export interface AnalyticsOverview {
  methodology_label: string;
  weak_threshold: number;
  strong_threshold: number;
  min_attempts_required: number;
  totals: DashboardTotals;
  weekly_activity: WeeklyActivityPoint[];
  progress_over_time: ProgressPoint[];
  subject_performance: SubjectPerformanceItem[];
  weak_topics: TopicPerformanceItem[];
  strong_topics: TopicPerformanceItem[];
  all_topics: TopicPerformanceItem[];
  repeated_mistakes: RepeatedMistakeItem[];
}

export interface PaginatedTopicPerformance {
  items: TopicPerformanceItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface PracticeRecommendation {
  topic: string;
  source: "question_bank" | "generated";
  questions: BankQuestion[];
}

export interface WeakTopicExplanation {
  topic: string;
  subject_id: string;
  explanation: string;
  insufficient_info: boolean;
  sources: SourceReference[];
  methodology_label: string;
}
