import { api } from "@/services/api";
import type {
  BankQuestion,
  PaginatedQuestions,
  QuestionGeneratePayload,
} from "@/types/studyMaterial";

export const questionService = {
  async generate(payload: QuestionGeneratePayload): Promise<BankQuestion[]> {
    const response = await api.post<{ items: BankQuestion[] }>("/questions/generate", payload, {
      timeout: 90000,
    });
    return response.data.items;
  },

  async list(params?: {
    subject_id?: string;
    unit_id?: string;
    document_id?: string;
    question_type?: string;
    difficulty?: string;
    search?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedQuestions> {
    const response = await api.get<PaginatedQuestions>("/questions", { params });
    return response.data;
  },

  async regenerate(questionId: string): Promise<BankQuestion> {
    const response = await api.post<BankQuestion>(
      `/questions/${questionId}/regenerate`,
      {},
      { timeout: 90000 }
    );
    return response.data;
  },

  async delete(questionId: string): Promise<void> {
    await api.delete(`/questions/${questionId}`);
  },
};
