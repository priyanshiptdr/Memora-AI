import { api } from "@/services/api";
import type { AppNotification, PaginatedNotifications } from "@/types/planner";

export const notificationService = {
  async list(params?: { page?: number; page_size?: number }): Promise<PaginatedNotifications> {
    const response = await api.get<PaginatedNotifications>("/notifications", { params });
    return response.data;
  },

  async markRead(notificationId: string): Promise<AppNotification> {
    const response = await api.patch<AppNotification>(
      `/notifications/${notificationId}/read`
    );
    return response.data;
  },

  async markAllRead(): Promise<void> {
    await api.post("/notifications/read-all");
  },

  async generateReminders(): Promise<void> {
    await api.post("/notifications/generate-reminders");
  },
};
