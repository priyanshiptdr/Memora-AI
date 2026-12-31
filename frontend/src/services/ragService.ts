import { api } from "@/services/api";
import { authService } from "@/services/authService";
import { tokenStorage } from "@/services/tokenStorage";
import type {
  AIConversationDetail,
  ChatRequestPayload,
  ChatTurnResponse,
  PaginatedConversations,
  SourceReference,
} from "@/types/rag";

const API_BASE_URL =
  import.meta.env.VITE_API_BASE_URL?.trim() || "http://localhost:8000/api/v1";

export interface StreamCallbacks {
  onMetadata?: (payload: {
    conversation_id: string;
    insufficient_info: boolean;
    sources: SourceReference[];
  }) => void;
  onDelta?: (text: string) => void;
  onDone?: (payload: ChatTurnResponse) => void;
}

export const ragService = {
  async listConversations(params?: {
    subject_id?: string;
    page?: number;
    page_size?: number;
  }): Promise<PaginatedConversations> {
    const response = await api.get<PaginatedConversations>("/rag/conversations", { params });
    return response.data;
  },

  async getConversation(conversationId: string): Promise<AIConversationDetail> {
    const response = await api.get<AIConversationDetail>(
      `/rag/conversations/${conversationId}`
    );
    return response.data;
  },

  async deleteConversation(conversationId: string): Promise<void> {
    await api.delete(`/rag/conversations/${conversationId}`);
  },

  async chat(payload: ChatRequestPayload): Promise<ChatTurnResponse> {
    const response = await api.post<ChatTurnResponse>("/rag/chat", payload, {
      timeout: 60000,
    });
    return response.data;
  },

  async streamChat(
    payload: ChatRequestPayload,
    callbacks: StreamCallbacks
  ): Promise<void> {
    const executeFetch = async (token: string | null) =>
      fetch(`${API_BASE_URL}/rag/chat/stream`, {
        method: "POST",
        headers: {
          "Content-Type": "application/json",
          ...(token ? { Authorization: `Bearer ${token}` } : {}),
        },
        body: JSON.stringify(payload),
      });

    let response = await executeFetch(tokenStorage.getAccessToken());
    if (response.status === 401) {
      const refreshToken = tokenStorage.getRefreshToken();
      if (refreshToken) {
        const refreshed = await authService.refresh(refreshToken);
        tokenStorage.setTokens(refreshed.access_token, refreshed.refresh_token);
        response = await executeFetch(refreshed.access_token);
      }
    }

    if (!response.ok || !response.body) {
      let message = "Unable to stream AI response.";
      try {
        const errJson = await response.json();
        message = errJson?.error?.message || errJson?.detail || message;
      } catch {
        // Ignore parse error on non-JSON failure
      }
      throw new Error(message);
    }

    const reader = response.body.getReader();
    const decoder = new TextDecoder("utf-8");
    let buffer = "";

    while (true) {
      const { value, done } = await reader.read();
      if (done) break;
      buffer += decoder.decode(value, { stream: true });

      const rawEvents = buffer.split("\n\n");
      buffer = rawEvents.pop() ?? "";

      for (const rawEvent of rawEvents) {
        const lines = rawEvent.split("\n");
        let eventType = "message";
        const dataLines: string[] = [];

        for (const line of lines) {
          if (line.startsWith("event:")) {
            eventType = line.slice(6).trim();
          } else if (line.startsWith("data:")) {
            dataLines.push(line.slice(5).trim());
          }
        }

        if (dataLines.length === 0) continue;
        const parsed = JSON.parse(dataLines.join("\n"));

        if (eventType === "metadata") {
          callbacks.onMetadata?.(parsed);
        } else if (eventType === "delta") {
          callbacks.onDelta?.(parsed.text ?? "");
        } else if (eventType === "done") {
          callbacks.onDone?.(parsed);
        } else if (eventType === "error") {
          throw new Error(parsed.message || "Streaming error.");
        }
      }
    }
  },
};
