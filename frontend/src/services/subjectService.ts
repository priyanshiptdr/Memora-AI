import { api } from "@/services/api";
import type {
  PaginatedSubjects,
  PaginatedUnits,
  Subject,
  SubjectCreatePayload,
  SubjectUpdatePayload,
  Unit,
  UnitCreatePayload,
  UnitUpdatePayload,
} from "@/types/subject";

export const subjectService = {
  async listSubjects(params?: {
    search?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedSubjects> {
    const response = await api.get<PaginatedSubjects>("/subjects", { params });
    return response.data;
  },

  async getSubject(subjectId: string): Promise<Subject> {
    const response = await api.get<Subject>(`/subjects/${subjectId}`);
    return response.data;
  },

  async createSubject(payload: SubjectCreatePayload): Promise<Subject> {
    const response = await api.post<Subject>("/subjects", payload);
    return response.data;
  },

  async updateSubject(subjectId: string, payload: SubjectUpdatePayload): Promise<Subject> {
    const response = await api.patch<Subject>(`/subjects/${subjectId}`, payload);
    return response.data;
  },

  async deleteSubject(subjectId: string): Promise<void> {
    await api.delete(`/subjects/${subjectId}`);
  },

  async listUnits(
    subjectId: string,
    params?: { page?: number; page_size?: number }
  ): Promise<PaginatedUnits> {
    const response = await api.get<PaginatedUnits>(`/subjects/${subjectId}/units`, { params });
    return response.data;
  },

  async createUnit(subjectId: string, payload: UnitCreatePayload): Promise<Unit> {
    const response = await api.post<Unit>(`/subjects/${subjectId}/units`, payload);
    return response.data;
  },

  async updateUnit(
    subjectId: string,
    unitId: string,
    payload: UnitUpdatePayload
  ): Promise<Unit> {
    const response = await api.patch<Unit>(
      `/subjects/${subjectId}/units/${unitId}`,
      payload
    );
    return response.data;
  },

  async deleteUnit(subjectId: string, unitId: string): Promise<void> {
    await api.delete(`/subjects/${subjectId}/units/${unitId}`);
  },
};
