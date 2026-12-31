import { api } from "@/services/api";
import type {
  AnalyticsOverview,
  PaginatedTopicPerformance,
  PracticeRecommendation,
  WeakTopicExplanation,
} from "@/types/analytics";

export const analyticsService = {
  async getOverview(subjectId?: string): Promise<AnalyticsOverview> {
    const response = await api.get<AnalyticsOverview>("/analytics/overview", {
      params: subjectId ? { subject_id: subjectId } : undefined,
    });
    return response.data;
  },

  async listTopics(params?: {
    subject_id?: string;
    classification?: string;
    search?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedTopicPerformance> {
    const response = await api.get<PaginatedTopicPerformance>("/analytics/topics", { params });
    return response.data;
  },

  async recommendPractice(
    topicPerfId: string,
    count = 3
  ): Promise<PracticeRecommendation> {
    const response = await api.post<PracticeRecommendation>(
      `/analytics/weak-topics/${topicPerfId}/practice`,
      { count, generate_if_needed: true },
      { timeout: 90000 }
    );
    return response.data;
  },

  async explainWeakTopic(topicPerfId: string): Promise<WeakTopicExplanation> {
    const response = await api.post<WeakTopicExplanation>(
      `/analytics/weak-topics/${topicPerfId}/explain`,
      {},
      { timeout: 90000 }
    );
    return response.data;
  },
};
