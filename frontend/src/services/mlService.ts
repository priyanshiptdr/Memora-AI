import { api } from "@/services/api";
import type { MLInsightsResponse, MLStatusResponse } from "@/types/ml";

export const mlService = {
  async getStatus(): Promise<MLStatusResponse> {
    const response = await api.get<MLStatusResponse>("/ml/status");
    return response.data;
  },

  async trainModels(seed = 42): Promise<MLStatusResponse> {
    const response = await api.post<MLStatusResponse>("/ml/train", null, {
      params: { seed },
    });
    return response.data;
  },

  async getInsights(subjectId?: string): Promise<MLInsightsResponse> {
    const params: Record<string, string> = {};
    if (subjectId) params.subject_id = subjectId;
    const response = await api.get<MLInsightsResponse>("/ml/insights", { params });
    return response.data;
  },
};
