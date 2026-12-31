export type AnswerMode =
  | "simple_english"
  | "hinglish"
  | "exam_3_marks"
  | "exam_5_marks"
  | "exam_7_marks";

export interface SourceReference {
  document_id: string;
  document_name: string;
  page_number: number;
  chunk_id: string;
  chunk_index: number;
  similarity: number;
  excerpt: string;
}

export interface ChatMessage {
  id: string;
  conversation_id: string;
  role: "user" | "assistant";
  content: string;
  answer_mode: AnswerMode | null;
  insufficient_info: boolean;
  sources: SourceReference[];
  created_at: string;
}

export interface AIConversation {
  id: string;
  user_id: string;
  subject_id: string;
  title: string;
  answer_mode: AnswerMode;
  selected_document_ids: string[];
  created_at: string;
  updated_at: string;
}

export interface AIConversationDetail {
  conversation: AIConversation;
  messages: ChatMessage[];
}

export interface PaginatedConversations {
  items: AIConversation[];
  total: number;
  page: number;
  page_size: number;
}

export interface ChatTurnResponse {
  conversation: AIConversation;
  user_message: ChatMessage;
  assistant_message: ChatMessage;
}

export interface ChatRequestPayload {
  subject_id: string;
  message: string;
  answer_mode: AnswerMode;
  conversation_id?: string | null;
  document_ids?: string[];
}
