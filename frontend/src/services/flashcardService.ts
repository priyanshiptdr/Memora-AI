import { api } from "@/services/api";
import type {
  Flashcard,
  FlashcardRating,
  FlashcardStatus,
  PaginatedFlashcards,
} from "@/types/flashcardQuiz";

export const flashcardService = {
  async list(params?: {
    subject_id?: string;
    due_only?: boolean;
    favorites_only?: boolean;
    status?: FlashcardStatus;
    search?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedFlashcards> {
    const response = await api.get<PaginatedFlashcards>("/flashcards", { params });
    return response.data;
  },

  async create(payload: {
    subject_id: string;
    unit_id?: string | null;
    front: string;
    back: string;
    topic: string;
  }): Promise<Flashcard> {
    const response = await api.post<Flashcard>("/flashcards", payload);
    return response.data;
  },

  async generate(payload: {
    subject_id: string;
    unit_id?: string | null;
    document_id?: string | null;
    count: number;
    focus_topic?: string | null;
  }): Promise<Flashcard[]> {
    const response = await api.post<Flashcard[]>("/flashcards/generate", payload, {
      timeout: 90000,
    });
    return response.data;
  },

  async update(
    cardId: string,
    payload: {
      front?: string;
      back?: string;
      topic?: string;
      is_favorite?: boolean;
      status?: FlashcardStatus;
    }
  ): Promise<Flashcard> {
    const response = await api.patch<Flashcard>(`/flashcards/${cardId}`, payload);
    return response.data;
  },

  async review(cardId: string, rating: FlashcardRating): Promise<Flashcard> {
    const response = await api.post<Flashcard>(`/flashcards/${cardId}/review`, { rating });
    return response.data;
  },

  async delete(cardId: string): Promise<void> {
    await api.delete(`/flashcards/${cardId}`);
  },
};
