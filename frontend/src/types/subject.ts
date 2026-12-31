export interface Subject {
  id: string;
  user_id: string;
  name: string;
  code: string | null;
  description: string | null;
  color: string;
  unit_count: number;
  document_count: number;
  created_at: string;
  updated_at: string;
}

export interface SubjectCreatePayload {
  name: string;
  code?: string | null;
  description?: string | null;
  color?: string;
}

export interface SubjectUpdatePayload {
  name?: string;
  code?: string | null;
  description?: string | null;
  color?: string;
}

export interface PaginatedSubjects {
  items: Subject[];
  total: number;
  page: number;
  page_size: number;
}

export interface Unit {
  id: string;
  user_id: string;
  subject_id: string;
  name: string;
  description: string | null;
  order_index: number;
  document_count: number;
  created_at: string;
  updated_at: string;
}

export interface UnitCreatePayload {
  name: string;
  description?: string | null;
  order_index?: number;
}

export interface UnitUpdatePayload {
  name?: string;
  description?: string | null;
  order_index?: number;
}

export interface PaginatedUnits {
  items: Unit[];
  total: number;
  page: number;
  page_size: number;
}
