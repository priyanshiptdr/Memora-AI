import { api } from "@/services/api";
import type {
  AnswerSubmissionDetail,
  EvaluateAnswerPayload,
  OCRPreviewResponse,
  PaginatedAnswerSubmissions,
  RubricCriterion,
} from "@/types/advancedAi";

export const evaluatorService = {
  async getDefaultRubric(): Promise<RubricCriterion[]> {
    const response = await api.get<RubricCriterion[]>("/evaluator/default-rubric");
    return response.data;
  },

  async extractHandwritingOcr(file: File): Promise<OCRPreviewResponse> {
    const formData = new FormData();
    formData.append("file", file);
    const response = await api.post<OCRPreviewResponse>("/evaluator/ocr", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return response.data;
  },

  async evaluateAnswer(payload: EvaluateAnswerPayload): Promise<AnswerSubmissionDetail> {
    const response = await api.post<AnswerSubmissionDetail>("/evaluator/evaluate", payload);
    return response.data;
  },

  async listSubmissions(params?: {
    subject_id?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedAnswerSubmissions> {
    const response = await api.get<PaginatedAnswerSubmissions>("/evaluator/submissions", { params });
    return response.data;
  },

  async getSubmission(submissionId: string): Promise<AnswerSubmissionDetail> {
    const response = await api.get<AnswerSubmissionDetail>(`/evaluator/submissions/${submissionId}`);
    return response.data;
  },

  async deleteSubmission(submissionId: string): Promise<void> {
    await api.delete(`/evaluator/submissions/${submissionId}`);
  },
};
