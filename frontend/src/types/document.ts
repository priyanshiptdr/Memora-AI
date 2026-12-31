export type DocumentStatus = "Uploaded" | "Processing" | "Processed" | "Failed";

export interface StudyDocument {
  id: string;
  user_id: string;
  subject_id: string;
  unit_id: string | null;
  original_name: string;
  mime_type: string;
  file_type: string;
  size_bytes: number;
  sha256_hash: string;
  status: DocumentStatus;
  error_message: string | null;
  page_count: number;
  uploaded_at: string;
  updated_at: string;
}

export interface PaginatedDocuments {
  items: StudyDocument[];
  total: number;
  page: number;
  page_size: number;
}

export interface DocumentPageItem {
  page_number: number;
  text_content: string;
}

export interface DocumentPagesResponse {
  document_id: string;
  original_name: string;
  file_type: string;
  status: DocumentStatus;
  page_count: number;
  pages: DocumentPageItem[];
}

export interface UploadFileError {
  filename: string;
  code: string;
  message: string;
}

export interface MultiUploadResult {
  uploaded: StudyDocument[];
  errors: UploadFileError[];
}
