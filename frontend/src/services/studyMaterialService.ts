import { api } from "@/services/api";
import type {
  PaginatedSummaries,
  StudySummary,
  SummaryGeneratePayload,
} from "@/types/studyMaterial";

export const studyMaterialService = {
  async generate(payload: SummaryGeneratePayload): Promise<StudySummary> {
    const response = await api.post<StudySummary>("/study-materials/generate", payload, {
      timeout: 90000,
    });
    return response.data;
  },

  async list(params?: {
    subject_id?: string;
    unit_id?: string;
    document_id?: string;
    material_type?: string;
    search?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedSummaries> {
    const response = await api.get<PaginatedSummaries>("/study-materials", { params });
    return response.data;
  },

  async regenerate(summaryId: string): Promise<StudySummary> {
    const response = await api.post<StudySummary>(
      `/study-materials/${summaryId}/regenerate`,
      {},
      { timeout: 90000 }
    );
    return response.data;
  },

  async exportPdf(summaryId: string, title: string): Promise<void> {
    const response = await api.get<Blob>(`/study-materials/${summaryId}/export/pdf`, {
      responseType: "blob",
    });
    const url = URL.createObjectURL(response.data);
    const link = document.createElement("a");
    link.href = url;
    const safeName = title.replace(/[^a-z0-9-_]+/gi, "_").slice(0, 60) || "study_notes";
    link.download = `${safeName}.pdf`;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },

  async delete(summaryId: string): Promise<void> {
    await api.delete(`/study-materials/${summaryId}`);
  },
};
