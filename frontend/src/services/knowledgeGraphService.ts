import { api } from "@/services/api";
import type { KnowledgeGraphResponse } from "@/types/advancedAi";

export const knowledgeGraphService = {
  async generateGraph(subjectId: string, unitId?: string | null): Promise<KnowledgeGraphResponse> {
    const response = await api.post<KnowledgeGraphResponse>("/knowledge-graph/generate", {
      subject_id: subjectId,
      unit_id: unitId || null,
    });
    return response.data;
  },

  async getGraph(subjectId: string, unitId?: string | null): Promise<KnowledgeGraphResponse> {
    const params: Record<string, string> = { subject_id: subjectId };
    if (unitId) params.unit_id = unitId;
    const response = await api.get<KnowledgeGraphResponse>("/knowledge-graph", { params });
    return response.data;
  },

  async clearGraph(subjectId: string): Promise<void> {
    await api.delete("/knowledge-graph", { params: { subject_id: subjectId } });
  },
};
