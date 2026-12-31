import { useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertTriangle,
  ArrowRight,
  BookOpen,
  CheckCircle2,
  ClipboardCheck,
  Layers,
  Sparkles,
} from "lucide-react";

import { AnalyticsCharts } from "@/components/analytics/AnalyticsCharts";
import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { useAuth } from "@/context/AuthContext";
import { analyticsService } from "@/services/analyticsService";
import { extractApiErrorMessage } from "@/services/api";
import { plannerService } from "@/services/plannerService";
import type { AnalyticsOverview } from "@/types/analytics";
import type { ExamItem, PlannerSchedule } from "@/types/planner";
import { APP_TAGLINE } from "@/utils/constants";
import { formatShortDate } from "@/utils/format";

export function DashboardPage() {
  const { user, isLoading: authLoading } = useAuth();
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [schedule, setSchedule] = useState<PlannerSchedule | null>(null);
  const [exams, setExams] = useState<ExamItem[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    if (!user) return;
    let active = true;
    async function load() {
      setLoading(true);
      setError(null);
      try {
        const [data, sched, exRes] = await Promise.all([
          analyticsService.getOverview(),
          plannerService.getSchedule(),
          plannerService.listExams({ page: 1, page_size: 5 }),
        ]);
        if (active) {
          setOverview(data);
          setSchedule(sched);
          setExams(exRes.items);
        }
      } catch (err) {
        if (active) setError(extractApiErrorMessage(err, "Failed to load dashboard analytics."));
      } finally {
        if (active) setLoading(false);
      }
    }
    load();
    return () => {
      active = false;
    };
  }, [user]);

  if (authLoading || !user || loading) {
    return (
      <div className="mx-auto max-w-6xl space-y-6">
        <Skeleton className="h-32 w-full rounded-2xl" />
        <div className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
          <Skeleton className="h-32 rounded-2xl" />
          <Skeleton className="h-32 rounded-2xl" />
          <Skeleton className="h-32 rounded-2xl" />
          <Skeleton className="h-32 rounded-2xl" />
        </div>
        <div className="grid gap-4 lg:grid-cols-2">
          <Skeleton className="h-72 rounded-2xl" />
          <Skeleton className="h-72 rounded-2xl" />
        </div>
      </div>
    );
  }

  const totals = overview?.totals;

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      {/* Welcome Banner */}
      <section className="relative overflow-hidden rounded-2xl border border-border bg-gradient-to-br from-primary/10 via-card to-secondary/10 p-6 shadow-soft sm:p-8">
        <div className="relative z-10 flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
          <div className="space-y-1.5">
            <div className="inline-flex items-center gap-1.5 rounded-full border border-primary/20 bg-primary/10 px-3 py-1 text-xs font-medium text-primary">
              <Sparkles className="h-3.5 w-3.5" />
              <span>Rule-Based Learning Analytics Active</span>
            </div>
            <h1 className="text-2xl font-bold tracking-tight text-foreground sm:text-3xl">
              Welcome back, {user.username}!
            </h1>
            <p className="text-sm font-medium text-primary sm:text-base">{APP_TAGLINE}</p>
          </div>

          <div className="rounded-xl border border-border bg-card/80 px-4 py-3 text-xs text-muted-foreground backdrop-blur-sm">
            <p className="font-semibold text-foreground">Signed in as</p>
            <p className="mt-0.5">{user.email}</p>
          </div>
        </div>
      </section>

      {error && <Alert variant="error" message={error} />}

      {/* Live Stat Cards */}
      <section aria-label="Learning overview stats" className="grid gap-4 sm:grid-cols-2 xl:grid-cols-4">
        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Subjects &amp; Docs
            </CardTitle>
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-primary/10 text-primary">
              <BookOpen className="h-4 w-4" />
            </div>
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{totals?.subjects_count ?? 0}</div>
            <p className="mt-1 text-xs text-muted-foreground">
              {totals?.processed_documents_count ?? 0} of {totals?.documents_count ?? 0} docs processed
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Average Quiz Score
            </CardTitle>
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-secondary/10 text-secondary">
              <ClipboardCheck className="h-4 w-4" />
            </div>
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">
              {totals && totals.quizzes_taken > 0 ? `${totals.average_quiz_score}%` : "—"}
            </div>
            <p className="mt-1 text-xs text-muted-foreground">
              {totals?.quizzes_taken ?? 0} quiz attempt(s) completed
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Flashcards Mastered
            </CardTitle>
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-success/10 text-success">
              <Layers className="h-4 w-4" />
            </div>
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">
              {totals?.flashcards_mastered ?? 0} / {totals?.flashcards_total ?? 0}
            </div>
            <p className="mt-1 text-xs text-muted-foreground">
              {totals?.flashcards_due ?? 0} card(s) due for review
            </p>
          </CardContent>
        </Card>

        <Card>
          <CardHeader className="flex flex-row items-center justify-between space-y-0 pb-2">
            <CardTitle className="text-sm font-medium text-muted-foreground">
              Weak Topics
            </CardTitle>
            <div className="flex h-9 w-9 items-center justify-center rounded-xl bg-warning/10 text-warning">
              <AlertTriangle className="h-4 w-4" />
            </div>
          </CardHeader>
          <CardContent>
            <div className="text-2xl font-bold">{overview?.weak_topics.length ?? 0}</div>
            <p className="mt-1 text-xs text-muted-foreground">
              Rule-based (&lt;{overview?.weak_threshold ?? 60}% accuracy)
            </p>
          </CardContent>
        </Card>
      </section>

      {/* New User Empty State or Real Charts */}
      {totals && totals.subjects_count === 0 ? (
        <Card className="border-dashed py-10 text-center">
          <CardHeader className="items-center">
            <CardTitle>Start your learning journey</CardTitle>
            <CardDescription className="max-w-md">
              Create your first subject, upload notes, and complete a quiz or flashcard review to see real analytics and weak-topic insights here.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <Button asChild>
              <Link to="/subjects">Create First Subject</Link>
            </Button>
          </CardContent>
        </Card>
      ) : (
        overview && (
          <>
            <AnalyticsCharts
              weeklyActivity={overview.weekly_activity}
              progressOverTime={overview.progress_over_time}
              subjectPerformance={overview.subject_performance}
            />

            <div className="grid gap-4 lg:grid-cols-2">
              <Card>
                <CardHeader className="flex flex-row items-center justify-between">
                  <div>
                    <CardTitle className="text-base">Weak Topics</CardTitle>
                    <CardDescription>Topics below {overview.weak_threshold}% weighted accuracy</CardDescription>
                  </div>
                  <Link to="/weak-areas" className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline">
                    Practice <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </CardHeader>
                <CardContent className="space-y-2">
                  {overview.weak_topics.length === 0 ? (
                    <p className="text-xs text-muted-foreground">
                      No weak topics flagged yet (requires at least {overview.min_attempts_required} attempts per topic).
                    </p>
                  ) : (
                    overview.weak_topics.slice(0, 5).map((tp) => (
                      <div key={tp.id} className="flex items-center justify-between rounded-xl border border-destructive/20 bg-destructive/5 px-3.5 py-2.5 text-sm">
                        <div>
                          <p className="font-semibold">{tp.topic}</p>
                          <p className="text-xs text-muted-foreground">{tp.subject_name}</p>
                        </div>
                        <span className="font-bold text-destructive">{tp.weighted_score}%</span>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="flex flex-row items-center justify-between">
                  <div>
                    <CardTitle className="text-base">Strong Topics</CardTitle>
                    <CardDescription>Topics at or above {overview.strong_threshold}% weighted accuracy</CardDescription>
                  </div>
                  <Link to="/analytics" className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline">
                    Full Report <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </CardHeader>
                <CardContent className="space-y-2">
                  {overview.strong_topics.length === 0 ? (
                    <p className="text-xs text-muted-foreground">
                      Keep practicing! Topics with &ge;{overview.strong_threshold}% accuracy across {overview.min_attempts_required}+ attempts appear here.
                    </p>
                  ) : (
                    overview.strong_topics.slice(0, 5).map((tp) => (
                      <div key={tp.id} className="flex items-center justify-between rounded-xl border border-success/20 bg-success/5 px-3.5 py-2.5 text-sm">
                        <div className="flex items-center gap-2">
                          <CheckCircle2 className="h-4 w-4 text-success" />
                          <div>
                            <p className="font-semibold">{tp.topic}</p>
                            <p className="text-xs text-muted-foreground">{tp.subject_name}</p>
                          </div>
                        </div>
                        <span className="font-bold text-success">{tp.weighted_score}%</span>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>
            </div>

            <div className="grid gap-4 lg:grid-cols-2">
              <Card>
                <CardHeader className="flex flex-row items-center justify-between">
                  <div>
                    <CardTitle className="text-base">Today&apos;s Revision</CardTitle>
                    <CardDescription>
                      Rule-based schedule within your {schedule?.daily_available_minutes ?? 90}m daily budget
                    </CardDescription>
                  </div>
                  <Link to="/study-planner" className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline">
                    Planner <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </CardHeader>
                <CardContent className="space-y-2">
                  {!schedule || schedule.today_sessions.length === 0 ? (
                    <p className="text-xs text-muted-foreground">
                      No revision sessions scheduled for today. Open the Study Planner to generate your plan.
                    </p>
                  ) : (
                    schedule.today_sessions.slice(0, 4).map((sess) => (
                      <div key={sess.id} className="flex items-center justify-between rounded-xl border border-border px-3.5 py-2.5 text-sm">
                        <div className="min-w-0">
                          <p className="truncate font-semibold">{sess.topic}</p>
                          <p className="text-xs text-muted-foreground">{sess.subject_name}</p>
                        </div>
                        <span className="shrink-0 text-xs font-medium text-primary">
                          {sess.duration_minutes}m
                        </span>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>

              <Card>
                <CardHeader className="flex flex-row items-center justify-between">
                  <div>
                    <CardTitle className="text-base">Upcoming Exams</CardTitle>
                    <CardDescription>Deadlines shaping your daily study density</CardDescription>
                  </div>
                  <Link to="/study-planner" className="inline-flex items-center gap-1 text-xs font-semibold text-primary hover:underline">
                    Manage <ArrowRight className="h-3.5 w-3.5" />
                  </Link>
                </CardHeader>
                <CardContent className="space-y-2">
                  {exams.length === 0 ? (
                    <p className="text-xs text-muted-foreground">
                      No upcoming exams added yet. Add exam dates in the Study Planner.
                    </p>
                  ) : (
                    exams.slice(0, 4).map((ex) => (
                      <div key={ex.id} className="flex items-center justify-between rounded-xl border border-border px-3.5 py-2.5 text-sm">
                        <div className="min-w-0">
                          <p className="truncate font-semibold">{ex.name}</p>
                          <p className="text-xs text-muted-foreground">
                            {ex.subject_name} · {formatShortDate(ex.exam_date)}
                          </p>
                        </div>
                        <span className="shrink-0 rounded-full bg-warning/15 px-2.5 py-0.5 text-xs font-semibold text-warning">
                          {ex.days_remaining >= 0 ? `${ex.days_remaining}d` : "Past"}
                        </span>
                      </div>
                    ))
                  )}
                </CardContent>
              </Card>
            </div>
          </>
        )
      )}
    </div>
  );
}
