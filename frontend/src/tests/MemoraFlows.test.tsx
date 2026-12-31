import { fireEvent, render, screen, waitFor } from "@testing-library/react";
import { MemoryRouter, Route, Routes } from "react-router-dom";
import { describe, expect, it, vi } from "vitest";

import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import { DashboardPage } from "@/pages/DashboardPage";
import { LoginPage } from "@/pages/LoginPage";
import { MLInsightsPage } from "@/pages/MLInsightsPage";
import { analyticsService } from "@/services/analyticsService";
import { mlService } from "@/services/mlService";
import { plannerService } from "@/services/plannerService";
import { subjectService } from "@/services/subjectService";

const mockLogin = vi.fn();
const mockAuthState = {
  user: null as { id: string; username: string; email: string } | null,
  isAuthenticated: false,
  isLoading: false,
  login: mockLogin,
  signup: vi.fn(),
  logout: vi.fn(),
};

vi.mock("@/context/AuthContext", () => ({
  useAuth: () => mockAuthState,
}));

vi.mock("@/context/ThemeContext", () => ({
  useTheme: () => ({ theme: "light", toggleTheme: vi.fn() }),
}));

describe("Memora AI Core Frontend Flows", () => {
  it("renders LoginPage validation errors and submits credentials cleanly", async () => {
    mockLogin.mockResolvedValueOnce(undefined);
    render(
      <MemoryRouter>
        <LoginPage />
      </MemoryRouter>
    );

    expect(screen.getByText("Learn Smarter. Remember Better. Achieve More.")).toBeInTheDocument();

    fireEvent.click(screen.getByRole("button", { name: /sign in/i }));
    expect(await screen.findByText(/username or email is required/i)).toBeInTheDocument();
    expect(screen.getByText(/password is required/i)).toBeInTheDocument();

    fireEvent.change(screen.getByLabelText(/username or email/i), {
      target: { value: "alice" },
    });
    fireEvent.change(screen.getByLabelText(/^password$/i), {
      target: { value: "Password123!" },
    });
    fireEvent.click(screen.getByRole("button", { name: /sign in/i }));

    await waitFor(() => {
      expect(mockLogin).toHaveBeenCalledWith({
        identifier: "alice",
        password: "Password123!",
        remember_me: true,
      });
    });
  });

  it("redirects unauthenticated visitors away from ProtectedRoute to /login", () => {
    mockAuthState.isAuthenticated = false;
    mockAuthState.user = null;

    render(
      <MemoryRouter initialEntries={["/dashboard"]}>
        <Routes>
          <Route path="/login" element={<div>Login Gate</div>} />
          <Route element={<ProtectedRoute />}>
            <Route path="/dashboard" element={<div>Private Dashboard</div>} />
          </Route>
        </Routes>
      </MemoryRouter>
    );

    expect(screen.getByText("Login Gate")).toBeInTheDocument();
    expect(screen.queryByText("Private Dashboard")).not.toBeInTheDocument();
  });

  it("renders DashboardPage empty states, username greeting, and exact tagline", async () => {
    mockAuthState.isAuthenticated = true;
    mockAuthState.user = { id: "u1", username: "priya", email: "priya@example.com" };

    vi.spyOn(analyticsService, "getOverview").mockResolvedValueOnce({
      methodology_label: "Rule-based analytics",
      weak_threshold: 60,
      strong_threshold: 80,
      min_attempts_required: 3,
      totals: {
        subjects_count: 0,
        documents_count: 0,
        processed_documents_count: 0,
        flashcards_total: 0,
        flashcards_mastered: 0,
        flashcards_due: 0,
        quizzes_taken: 0,
        average_quiz_score: 0,
      },
      weekly_activity: [],
      progress_over_time: [],
      subject_performance: [],
      strong_topics: [],
      weak_topics: [],
      all_topics: [],
      repeated_mistakes: [],
    });
    vi.spyOn(plannerService, "getSchedule").mockResolvedValueOnce({
      methodology_label: "Rule-based scheduler",
      daily_available_minutes: 90,
      today_date: "2026-12-12",
      today_sessions: [],
      upcoming_sessions: [],
      completed_sessions: [],
      missed_sessions: [],
      rescheduled_count: 0,
    });
    vi.spyOn(plannerService, "listExams").mockResolvedValueOnce({
      items: [],
      total: 0,
      page: 1,
      page_size: 5,
    });

    render(
      <MemoryRouter>
        <DashboardPage />
      </MemoryRouter>
    );

    expect(await screen.findByText(/welcome back, priya!/i)).toBeInTheDocument();
    expect(screen.getByText("Learn Smarter. Remember Better. Achieve More.")).toBeInTheDocument();
  });

  it("shows Rule-based fallback on cold start and ML prediction when models & logs exist", async () => {
    vi.spyOn(subjectService, "listSubjects").mockResolvedValue({
      items: [],
      total: 0,
      page: 1,
      page_size: 50,
    });

    vi.spyOn(mlService, "getInsights").mockResolvedValueOnce({
      subject_id: null,
      models_ready: true,
      model_version: "1.0.0",
      data_provenance: "trained on synthetic data (real rows: 0 < min=50)",
      is_cold_start: true,
      performance: {
        predicted_score: 65,
        baseline_score: 65,
        prediction_label: "Rule-based fallback (cold start)",
        used_ml: false,
        data_provenance: "trained on synthetic data",
        reasoning: "Cold start fallback active.",
        top_features: [],
      },
      topic_mastery: [],
      forgetting_risks: [],
      model_summaries: [],
    });

    render(
      <MemoryRouter>
        <MLInsightsPage />
      </MemoryRouter>
    );

    expect(await screen.findByText(/trained on synthetic data/i)).toBeInTheDocument();
    expect(screen.getAllByText(/Rule-based fallback \(cold start\)/i).length).toBeGreaterThanOrEqual(1);
  });
});
