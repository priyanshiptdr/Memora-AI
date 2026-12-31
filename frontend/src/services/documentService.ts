import { api } from "@/services/api";
import type {
  DocumentPagesResponse,
  MultiUploadResult,
  PaginatedDocuments,
  StudyDocument,
} from "@/types/document";

export const documentService = {
  async listDocuments(params?: {
    subject_id?: string;
    unit_id?: string;
    file_type?: string;
    status?: string;
    search?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedDocuments> {
    const response = await api.get<PaginatedDocuments>("/documents", { params });
    return response.data;
  },

  async uploadDocuments(
    subjectId: string,
    files: File[],
    unitId?: string | null,
    onProgress?: (percent: number) => void
  ): Promise<MultiUploadResult> {
    const formData = new FormData();
    files.forEach((file) => formData.append("files", file));
    if (unitId) {
      formData.append("unit_id", unitId);
    }

    const response = await api.post<MultiUploadResult>(
      `/subjects/${subjectId}/documents/upload`,
      formData,
      {
        headers: { "Content-Type": "multipart/form-data" },
        timeout: 120000,
        onUploadProgress: (event) => {
          if (onProgress && event.total) {
            onProgress(Math.round((event.loaded * 100) / event.total));
          }
        },
      }
    );
    return response.data;
  },

  async getDocument(documentId: string): Promise<StudyDocument> {
    const response = await api.get<StudyDocument>(`/documents/${documentId}`);
    return response.data;
  },

  async getDocumentPages(documentId: string): Promise<DocumentPagesResponse> {
    const response = await api.get<DocumentPagesResponse>(`/documents/${documentId}/pages`);
    return response.data;
  },

  async fetchPreviewBlobUrl(documentId: string): Promise<string> {
    const response = await api.get<Blob>(`/documents/${documentId}/preview`, {
      responseType: "blob",
    });
    return URL.createObjectURL(response.data);
  },

  async downloadDocument(documentId: string, filename: string): Promise<void> {
    const response = await api.get<Blob>(`/documents/${documentId}/download`, {
      responseType: "blob",
    });
    const url = URL.createObjectURL(response.data);
    const link = document.createElement("a");
    link.href = url;
    link.download = filename;
    document.body.appendChild(link);
    link.click();
    link.remove();
    URL.revokeObjectURL(url);
  },

  async replaceDocument(documentId: string, file: File): Promise<StudyDocument> {
    const formData = new FormData();
    formData.append("file", file);
    const response = await api.put<StudyDocument>(`/documents/${documentId}/replace`, formData, {
      headers: { "Content-Type": "multipart/form-data" },
      timeout: 120000,
    });
    return response.data;
  },

  async reprocessDocument(documentId: string): Promise<StudyDocument> {
    const response = await api.post<StudyDocument>(`/documents/${documentId}/reprocess`);
    return response.data;
  },

  async reembedDocument(documentId: string): Promise<StudyDocument> {
    const response = await api.post<StudyDocument>(`/documents/${documentId}/re-embed`);
    return response.data;
  },

  async deleteDocument(documentId: string): Promise<void> {
    await api.delete(`/documents/${documentId}`);
  },
};
