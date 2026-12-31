import { api } from "@/services/api";
import type {
  GeneratedQuestionBatch,
  PaginatedSyllabusAnalyses,
  SyllabusAnalysis,
  TopicExplainResponse,
} from "@/types/advancedAi";

export const syllabusService = {
  async analyzeText(payload: {
    subject_id: string;
    title: string;
    syllabus_text: string;
  }): Promise<SyllabusAnalysis> {
    const response = await api.post<SyllabusAnalysis>("/syllabus/analyze-text", payload);
    return response.data;
  },

  async analyzeUpload(
    subjectId: string,
    file: File,
    title?: string
  ): Promise<SyllabusAnalysis> {
    const formData = new FormData();
    formData.append("subject_id", subjectId);
    if (title?.trim()) formData.append("title", title.trim());
    formData.append("file", file);
    const response = await api.post<SyllabusAnalysis>("/syllabus/analyze-upload", formData, {
      headers: { "Content-Type": "multipart/form-data" },
    });
    return response.data;
  },

  async listAnalyses(params?: {
    subject_id?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedSyllabusAnalyses> {
    const response = await api.get<PaginatedSyllabusAnalyses>("/syllabus", { params });
    return response.data;
  },

  async getAnalysis(syllabusId: string): Promise<SyllabusAnalysis> {
    const response = await api.get<SyllabusAnalysis>(`/syllabus/${syllabusId}`);
    return response.data;
  },

  async rescan(syllabusId: string): Promise<SyllabusAnalysis> {
    const response = await api.post<SyllabusAnalysis>(`/syllabus/${syllabusId}/reanalyze`);
    return response.data;
  },

  async deleteAnalysis(syllabusId: string): Promise<void> {
    await api.delete(`/syllabus/${syllabusId}`);
  },

  async explainTopic(topicId: string): Promise<TopicExplainResponse> {
    const response = await api.post<TopicExplainResponse>(`/syllabus/topics/${topicId}/explain`);
    return response.data;
  },

  async generateTopicQuestions(topicId: string, count = 3): Promise<GeneratedQuestionBatch> {
    const response = await api.post<GeneratedQuestionBatch>(
      `/syllabus/topics/${topicId}/generate-questions`,
      null,
      { params: { count } }
    );
    return response.data;
  },
};
