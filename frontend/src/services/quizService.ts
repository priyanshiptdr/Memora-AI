import { api } from "@/services/api";
import type {
  PaginatedAttemptHistory,
  PaginatedQuizzes,
  Quiz,
  QuizAttemptResult,
  QuizAttemptState,
} from "@/types/flashcardQuiz";

export const quizService = {
  async listQuizzes(params?: {
    subject_id?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedQuizzes> {
    const response = await api.get<PaginatedQuizzes>("/quizzes", { params });
    return response.data;
  },

  async createQuiz(payload: {
    subject_id: string;
    unit_id?: string | null;
    title?: string | null;
    topic_filter?: string | null;
    difficulty?: "Easy" | "Medium" | "Hard" | null;
    question_type?: string | null;
    count: number;
    time_limit_minutes?: number | null;
    source_mode: "bank" | "generate_fresh";
  }): Promise<Quiz> {
    const response = await api.post<Quiz>("/quizzes", payload, { timeout: 90000 });
    return response.data;
  },

  async startAttempt(quizId: string): Promise<QuizAttemptState> {
    const response = await api.post<QuizAttemptState>(`/quizzes/${quizId}/start`);
    return response.data;
  },

  async getAttemptState(attemptId: string): Promise<QuizAttemptState> {
    const response = await api.get<QuizAttemptState>(`/quizzes/attempts/${attemptId}`);
    return response.data;
  },

  async saveAnswer(
    attemptId: string,
    payload: {
      question_id: string;
      selected_answer: string | null;
      current_question_index?: number;
    }
  ): Promise<QuizAttemptState> {
    const response = await api.put<QuizAttemptState>(
      `/quizzes/attempts/${attemptId}/answer`,
      payload
    );
    return response.data;
  },

  async submitAttempt(attemptId: string): Promise<QuizAttemptResult> {
    const response = await api.post<QuizAttemptResult>(
      `/quizzes/attempts/${attemptId}/submit`
    );
    return response.data;
  },

  async getAttemptResult(attemptId: string): Promise<QuizAttemptResult> {
    const response = await api.get<QuizAttemptResult>(
      `/quizzes/attempts/${attemptId}/result`
    );
    return response.data;
  },

  async listHistory(params?: {
    subject_id?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedAttemptHistory> {
    const response = await api.get<PaginatedAttemptHistory>("/quizzes/attempts/history", {
      params,
    });
    return response.data;
  },
};
