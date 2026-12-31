export type RevisionSessionType =
  | "weak_topic_review"
  | "flashcard_due"
  | "exam_prep"
  | "pending_chapter";

export type RevisionSessionStatus = "pending" | "completed" | "missed" | "rescheduled";

export interface StudyPreference {
  daily_available_minutes: number;
  updated_at: string;
}

export interface ExamItem {
  id: string;
  user_id: string;
  subject_id: string;
  subject_name: string;
  name: string;
  exam_date: string;
  days_remaining: number;
  notes: string | null;
  created_at: string;
}

export interface PaginatedExams {
  items: ExamItem[];
  total: number;
  page: number;
  page_size: number;
}

export interface RevisionSession {
  id: string;
  user_id: string;
  subject_id: string;
  subject_name: string;
  unit_id: string | null;
  exam_id: string | null;
  topic: string;
  scheduled_date: string;
  duration_minutes: number;
  session_type: RevisionSessionType;
  priority_score: number;
  reason: string;
  status: RevisionSessionStatus;
  completed_at: string | null;
  prediction_label?: "ML prediction" | "Rule-based";
}

export interface PlannerSchedule {
  methodology_label: string;
  ml_enhanced?: boolean;
  daily_available_minutes: number;
  today_date: string;
  today_sessions: RevisionSession[];
  upcoming_sessions: RevisionSession[];
  completed_sessions: RevisionSession[];
  missed_sessions: RevisionSession[];
  rescheduled_count: number;
}

export interface AppNotification {
  id: string;
  title: string;
  message: string;
  notification_type: string;
  is_read: boolean;
  link_path: string | null;
  created_at: string;
}

export interface PaginatedNotifications {
  items: AppNotification[];
  total: number;
  unread_count: number;
  page: number;
  page_size: number;
}
