import { api } from "@/services/api";
import type { LearningPathResponse } from "@/types/advancedAi";

export const learningPathService = {
  async generatePath(
    subjectId: string,
    unitId?: string | null,
    masteryThreshold = 70
  ): Promise<LearningPathResponse> {
    const response = await api.post<LearningPathResponse>("/learning-path/generate", {
      subject_id: subjectId,
      unit_id: unitId || null,
      mastery_threshold: masteryThreshold,
    });
    return response.data;
  },

  async getPath(subjectId: string, unitId?: string | null): Promise<LearningPathResponse> {
    const params: Record<string, string> = { subject_id: subjectId };
    if (unitId) params.unit_id = unitId;
    const response = await api.get<LearningPathResponse>("/learning-path", { params });
    return response.data;
  },
};
