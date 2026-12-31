import type { BankQuestion, MaterialSourceRef } from "@/types/studyMaterial";

// === 8A: AI Knowledge Graph ===
export type RelationType = "prerequisite_of" | "related_to" | "part_of";

export interface KnowledgeNode {
  id: string;
  subject_id: string;
  unit_id: string | null;
  normalized_name: string;
  name: string;
  description: string;
  chunk_count: number;
  is_thin_coverage: boolean;
  is_disconnected: boolean;
  source_chunk_ids: string[];
  sources: MaterialSourceRef[];
}

export interface KnowledgeEdge {
  id: string;
  source_node_id: string;
  target_node_id: string;
  source_name: string;
  target_name: string;
  relation_type: RelationType;
  description: string;
}

export interface GraphAnalysisSummary {
  node_count: number;
  edge_count: number;
  disconnected_node_ids: string[];
  thin_coverage_node_ids: string[];
  has_prerequisite_cycles: boolean;
  prerequisite_cycles: string[][];
  prerequisite_order: string[];
}

export interface KnowledgeGraphResponse {
  subject_id: string;
  subject_name: string;
  unit_id: string | null;
  methodology_label: string;
  nodes: KnowledgeNode[];
  edges: KnowledgeEdge[];
  analysis: GraphAnalysisSummary;
}

// === 8B: Adaptive Learning Path ===
export type LearningStepStatus = "locked" | "recommended" | "in_progress" | "mastered";
export type AdaptiveDifficulty = "easy" | "medium" | "hard";

export interface LearningResourceRef {
  document_id: string;
  document_name: string;
  page_number: number;
  chunk_id?: string | null;
  snippet: string;
}

export interface LearningPathStep {
  id: string;
  subject_id: string;
  unit_id: string | null;
  topic_key: string;
  topic_name: string;
  step_order: number;
  status: LearningStepStatus;
  mastery_score: number;
  attempts: number;
  prerequisite_topics: string[];
  is_unlocked: boolean;
  recommended_difficulty: AdaptiveDifficulty;
  why_explanation: string;
  resources: LearningResourceRef[];
  updated_at: string;
  ml_mastery_probability?: number | null;
  ml_forgetting_risk?: number | null;
  prediction_label?: "ML prediction" | "Rule-based";
}

export interface LearningPathResponse {
  subject_id: string;
  subject_name: string;
  unit_id: string | null;
  mastery_threshold: number;
  methodology_label: string;
  ml_signals_active?: boolean;
  next_recommended_topic?: string | null;
  next_recommended_reason?: string | null;
  total_topics: number;
  mastered_count: number;
  unlocked_count: number;
  locked_count: number;
  steps: LearningPathStep[];
}

// === 8C: AI Answer Evaluator ===
export type SubmissionType = "typed" | "handwritten";

export interface RubricCriterion {
  name: string;
  max_marks: number;
  description: string;
}

export interface OCRPreviewResponse {
  filename: string;
  extracted_text: string;
}

export interface CriterionScoreItem {
  criterion: string;
  marks_awarded: number;
  max_marks: number;
  feedback: string;
}

export interface AnswerEvaluation {
  id: string;
  submission_id: string;
  total_marks_awarded: number;
  max_marks: number;
  percentage: number;
  ai_estimate_label: string;
  methodology_label: string;
  criterion_scores: CriterionScoreItem[];
  missing_points: string[];
  factual_issues: string[];
  suggestions: string[];
  model_answer: string;
  reasoning: string;
  sources: MaterialSourceRef[];
  created_at: string;
}

export interface AnswerSubmissionDetail {
  id: string;
  user_id: string;
  subject_id: string;
  unit_id: string | null;
  question_id: string | null;
  question_text: string;
  submission_type: SubmissionType;
  original_image_name: string | null;
  extracted_ocr_text: string | null;
  final_answer_text: string;
  max_marks: number;
  rubric_criteria: RubricCriterion[];
  created_at: string;
  evaluation: AnswerEvaluation | null;
}

export interface PaginatedAnswerSubmissions {
  items: AnswerSubmissionDetail[];
  total: number;
  page: number;
  page_size: number;
}

export interface EvaluateAnswerPayload {
  subject_id: string;
  unit_id?: string | null;
  question_id?: string | null;
  question_text: string;
  submission_type: SubmissionType;
  original_image_name?: string | null;
  extracted_ocr_text?: string | null;
  final_answer_text: string;
  rubric_criteria?: RubricCriterion[];
}

// === 8D: Smart Syllabus Gap Detector ===
export type CoverageStatus = "Covered" | "Partially covered" | "Missing";

export interface EvidenceChunkRef {
  document_id: string;
  document_name: string;
  page_number: number;
  chunk_id: string;
  similarity: number;
  snippet: string;
}

export interface SyllabusTopicItem {
  id: string;
  topic_order: number;
  topic_name: string;
  unit_label: string | null;
  keywords: string[];
  status: CoverageStatus;
  similarity_score: number;
  verification_method: string;
  verification_reason: string;
  evidence_chunks: EvidenceChunkRef[];
}

export interface SyllabusAnalysis {
  id: string;
  subject_id: string;
  subject_name: string;
  title: string;
  source_type: string;
  methodology_label: string;
  total_topics: number;
  covered_count: number;
  partially_covered_count: number;
  missing_count: number;
  coverage_percentage: number;
  topics: SyllabusTopicItem[];
  created_at: string;
}

export interface PaginatedSyllabusAnalyses {
  items: SyllabusAnalysis[];
  total: number;
  page: number;
  page_size: number;
}

export interface TopicExplainResponse {
  topic_id: string;
  topic_name: string;
  explanation: string;
  methodology_label: string;
  sources: EvidenceChunkRef[];
}

export interface GeneratedQuestionBatch {
  items: BankQuestion[];
}
