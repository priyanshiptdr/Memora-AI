import { api } from "@/services/api";
import type {
  ExamItem,
  PaginatedExams,
  PlannerSchedule,
  RevisionSession,
  StudyPreference,
} from "@/types/planner";

export const plannerService = {
  async getPreferences(): Promise<StudyPreference> {
    const response = await api.get<StudyPreference>("/planner/preferences");
    return response.data;
  },

  async updatePreferences(dailyAvailableMinutes: number): Promise<StudyPreference> {
    const response = await api.put<StudyPreference>("/planner/preferences", {
      daily_available_minutes: dailyAvailableMinutes,
    });
    return response.data;
  },

  async listExams(params?: {
    subject_id?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedExams> {
    const response = await api.get<PaginatedExams>("/planner/exams", { params });
    return response.data;
  },

  async createExam(payload: {
    subject_id: string;
    name: string;
    exam_date: string;
    notes?: string | null;
  }): Promise<ExamItem> {
    const response = await api.post<ExamItem>("/planner/exams", payload);
    return response.data;
  },

  async deleteExam(examId: string): Promise<void> {
    await api.delete(`/planner/exams/${examId}`);
  },

  async generatePlan(payload?: {
    horizon_days?: number;
    daily_available_minutes?: number;
  }): Promise<PlannerSchedule> {
    const response = await api.post<PlannerSchedule>("/planner/generate", payload || {});
    return response.data;
  },

  async getSchedule(): Promise<PlannerSchedule> {
    const response = await api.get<PlannerSchedule>("/planner/schedule");
    return response.data;
  },

  async completeSession(sessionId: string): Promise<RevisionSession> {
    const response = await api.post<RevisionSession>(
      `/planner/sessions/${sessionId}/complete`
    );
    return response.data;
  },

  async missSession(sessionId: string): Promise<RevisionSession> {
    const response = await api.post<RevisionSession>(
      `/planner/sessions/${sessionId}/miss`
    );
    return response.data;
  },
};
