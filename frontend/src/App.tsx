import { Suspense, lazy } from "react";
import { BrowserRouter, Navigate, Route, Routes } from "react-router-dom";

import { ProtectedRoute } from "@/components/auth/ProtectedRoute";
import { PublicOnlyRoute } from "@/components/auth/PublicOnlyRoute";
import { DashboardLayout } from "@/components/layout/DashboardLayout";
import { Skeleton } from "@/components/ui/skeleton";
import { AuthProvider } from "@/context/AuthContext";
import { ThemeProvider } from "@/context/ThemeContext";
import { ComingSoonPage } from "@/pages/ComingSoonPage";
import { LoginPage } from "@/pages/LoginPage";
import { SignupPage } from "@/pages/SignupPage";
import { NAV_ITEMS } from "@/utils/constants";

const DashboardPage = lazy(() =>
  import("@/pages/DashboardPage").then((m) => ({ default: m.DashboardPage }))
);
const SubjectsPage = lazy(() =>
  import("@/pages/SubjectsPage").then((m) => ({ default: m.SubjectsPage }))
);
const SubjectDetailsPage = lazy(() =>
  import("@/pages/SubjectDetailsPage").then((m) => ({ default: m.SubjectDetailsPage }))
);
const DocumentsPage = lazy(() =>
  import("@/pages/DocumentsPage").then((m) => ({ default: m.DocumentsPage }))
);
const AITutorPage = lazy(() =>
  import("@/pages/AITutorPage").then((m) => ({ default: m.AITutorPage }))
);
const StudyMaterialPage = lazy(() =>
  import("@/pages/StudyMaterialPage").then((m) => ({ default: m.StudyMaterialPage }))
);
const FlashcardsPage = lazy(() =>
  import("@/pages/FlashcardsPage").then((m) => ({ default: m.FlashcardsPage }))
);
const QuizzesPage = lazy(() =>
  import("@/pages/QuizzesPage").then((m) => ({ default: m.QuizzesPage }))
);
const WeakAreasPage = lazy(() =>
  import("@/pages/WeakAreasPage").then((m) => ({ default: m.WeakAreasPage }))
);
const AnalyticsPage = lazy(() =>
  import("@/pages/AnalyticsPage").then((m) => ({ default: m.AnalyticsPage }))
);
const MLInsightsPage = lazy(() =>
  import("@/pages/MLInsightsPage").then((m) => ({ default: m.MLInsightsPage }))
);
const StudyPlannerPage = lazy(() =>
  import("@/pages/StudyPlannerPage").then((m) => ({ default: m.StudyPlannerPage }))
);
const KnowledgeGraphPage = lazy(() =>
  import("@/pages/KnowledgeGraphPage").then((m) => ({ default: m.KnowledgeGraphPage }))
);
const LearningPathPage = lazy(() =>
  import("@/pages/LearningPathPage").then((m) => ({ default: m.LearningPathPage }))
);
const AnswerEvaluatorPage = lazy(() =>
  import("@/pages/AnswerEvaluatorPage").then((m) => ({ default: m.AnswerEvaluatorPage }))
);
const SyllabusGapPage = lazy(() =>
  import("@/pages/SyllabusGapPage").then((m) => ({ default: m.SyllabusGapPage }))
);

function RouteLoadingFallback() {
  return (
    <div className="mx-auto max-w-6xl space-y-4 py-4">
      <Skeleton className="h-16 w-full rounded-2xl" />
      <div className="grid gap-4 sm:grid-cols-2 lg:grid-cols-3">
        <Skeleton className="h-44 rounded-2xl" />
        <Skeleton className="h-44 rounded-2xl" />
        <Skeleton className="h-44 rounded-2xl" />
      </div>
    </div>
  );
}

export function App() {
  const comingSoonItems = NAV_ITEMS.filter((item) => !item.implemented);

  return (
    <ThemeProvider>
      <AuthProvider>
        <BrowserRouter>
          <Suspense fallback={<RouteLoadingFallback />}>
            <Routes>
              <Route element={<PublicOnlyRoute />}>
                <Route path="/login" element={<LoginPage />} />
                <Route path="/signup" element={<SignupPage />} />
              </Route>

              <Route element={<ProtectedRoute />}>
                <Route element={<DashboardLayout />}>
                  <Route path="/dashboard" element={<DashboardPage />} />
                  <Route path="/subjects" element={<SubjectsPage />} />
                  <Route path="/subjects/:subjectId" element={<SubjectDetailsPage />} />
                  <Route path="/documents" element={<DocumentsPage />} />
                  <Route path="/tutor" element={<AITutorPage />} />
                  <Route path="/study-material" element={<StudyMaterialPage />} />
                  <Route path="/notes" element={<Navigate to="/study-material" replace />} />
                  <Route path="/flashcards" element={<FlashcardsPage />} />
                  <Route path="/quizzes" element={<QuizzesPage />} />
                  <Route path="/weak-areas" element={<WeakAreasPage />} />
                  <Route path="/analytics" element={<AnalyticsPage />} />
                  <Route path="/ml-insights" element={<MLInsightsPage />} />
                  <Route path="/study-planner" element={<StudyPlannerPage />} />
                  <Route path="/revision-planner" element={<Navigate to="/study-planner" replace />} />
                  <Route path="/knowledge-graph" element={<KnowledgeGraphPage />} />
                  <Route path="/learning-path" element={<LearningPathPage />} />
                  <Route path="/answer-evaluator" element={<AnswerEvaluatorPage />} />
                  <Route path="/syllabus-gap" element={<SyllabusGapPage />} />
                  {comingSoonItems.map((item) => (
                    <Route
                      key={item.id}
                      path={item.path}
                      element={<ComingSoonPage item={item} />}
                    />
                  ))}
                </Route>
              </Route>

              <Route path="/" element={<Navigate to="/dashboard" replace />} />
              <Route path="*" element={<Navigate to="/dashboard" replace />} />
            </Routes>
          </Suspense>
        </BrowserRouter>
      </AuthProvider>
    </ThemeProvider>
  );
}

export default App;
