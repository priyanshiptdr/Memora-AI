import { FormEvent, useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  BookOpen,
  CalendarClock,
  CheckCircle2,
  Clock,
  Loader2,
  Plus,
  RotateCw,
  Sparkles,
  Trash2,
} from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { extractApiErrorMessage } from "@/services/api";
import { notificationService } from "@/services/notificationService";
import { plannerService } from "@/services/plannerService";
import { subjectService } from "@/services/subjectService";
import type { ExamItem, PlannerSchedule, RevisionSession } from "@/types/planner";
import type { Subject } from "@/types/subject";
import { formatShortDate } from "@/utils/format";

type PlanTab = "today" | "upcoming" | "completed" | "missed";

export function StudyPlannerPage() {
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [exams, setExams] = useState<ExamItem[]>([]);
  const [schedule, setSchedule] = useState<PlannerSchedule | null>(null);
  const [dailyMinutes, setDailyMinutes] = useState(90);
  const [horizonDays, setHorizonDays] = useState(7);
  const [activeTab, setActiveTab] = useState<PlanTab>("today");

  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [notice, setNotice] = useState<string | null>(null);

  // Add exam form
  const [examSubjectId, setExamSubjectId] = useState("");
  const [examName, setExamName] = useState("");
  const [examDate, setExamDate] = useState("");
  const [addingExam, setAddingExam] = useState(false);
  const [deleteExamTarget, setDeleteExamTarget] = useState<ExamItem | null>(null);
  const [deletingExam, setDeletingExam] = useState(false);

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [subRes, exRes, schedRes] = await Promise.all([
        subjectService.listSubjects({ page: 1, page_size: 100 }),
        plannerService.listExams({ page: 1, page_size: 50 }),
        plannerService.getSchedule(),
      ]);
      setSubjects(subRes.items);
      if (subRes.items.length > 0) {
        setExamSubjectId((prev) => prev || subRes.items[0].id);
      }
      setExams(exRes.items);
      setSchedule(schedRes);
      setDailyMinutes(schedRes.daily_available_minutes);
      if (schedRes.rescheduled_count > 0) {
        setNotice(
          `${schedRes.rescheduled_count} missed past session(s) were automatically rescheduled to the next available slot.`
        );
      }
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load study planner."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  async function handleGeneratePlan(event?: FormEvent) {
    event?.preventDefault();
    setGenerating(true);
    setError(null);
    setNotice(null);
    try {
      const updated = await plannerService.generatePlan({
        horizon_days: horizonDays,
        daily_available_minutes: dailyMinutes,
      });
      setSchedule(updated);
      await notificationService.generateReminders().catch(() => {});
      setNotice("Generated rule-based revision plan within your daily study budget.");
    } catch (err) {
      setError(extractApiErrorMessage(err, "Could not generate revision plan."));
    } finally {
      setGenerating(false);
    }
  }

  async function handleAddExam(event: FormEvent) {
    event.preventDefault();
    if (!examSubjectId || !examName.trim() || !examDate) return;
    setAddingExam(true);
    setError(null);
    try {
      await plannerService.createExam({
        subject_id: examSubjectId,
        name: examName.trim(),
        exam_date: examDate,
      });
      setExamName("");
      setExamDate("");
      await loadAll();
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to add exam."));
    } finally {
      setAddingExam(false);
    }
  }

  async function handleDeleteExam() {
    if (!deleteExamTarget) return;
    setDeletingExam(true);
    try {
      await plannerService.deleteExam(deleteExamTarget.id);
      setDeleteExamTarget(null);
      await loadAll();
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to delete exam."));
    } finally {
      setDeletingExam(false);
    }
  }

  async function handleComplete(session: RevisionSession) {
    setError(null);
    try {
      await plannerService.completeSession(session.id);
      const updated = await plannerService.getSchedule();
      setSchedule(updated);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to mark session complete."));
    }
  }

  async function handleMiss(session: RevisionSession) {
    setError(null);
    try {
      const moved = await plannerService.missSession(session.id);
      const updated = await plannerService.getSchedule();
      setSchedule(updated);
      setNotice(
        `Session "${session.topic}" moved to the next available slot (${moved.scheduled_date}).`
      );
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to reschedule session."));
    }
  }

  if (loading) {
    return (
      <div className="mx-auto max-w-6xl space-y-4">
        <Skeleton className="h-20 rounded-2xl" />
        <Skeleton className="h-80 rounded-2xl" />
      </div>
    );
  }

  if (subjects.length === 0) {
    return (
      <div className="mx-auto max-w-2xl py-10">
        <Card className="p-8 text-center">
          <BookOpen className="mx-auto mb-3 h-10 w-10 text-primary" />
          <h1 className="text-xl font-bold">Create a Subject First</h1>
          <p className="mt-2 text-sm text-muted-foreground">
            Create at least one subject and add exam dates or study materials to generate a revision schedule.
          </p>
          <div className="mt-5">
            <Button asChild>
              <Link to="/subjects">Go to Subjects</Link>
            </Button>
          </div>
        </Card>
      </div>
    );
  }

  const sessionsForTab: RevisionSession[] = schedule
    ? activeTab === "today"
      ? schedule.today_sessions
      : activeTab === "upcoming"
      ? schedule.upcoming_sessions
      : activeTab === "completed"
      ? schedule.completed_sessions
      : schedule.missed_sessions
    : [];

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      {/* Header */}
      <div className="flex flex-col gap-4 rounded-2xl border border-border bg-card p-5 shadow-soft lg:flex-row lg:items-center lg:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <CalendarClock className="h-5 w-5 text-primary" />
            <h1 className="text-xl font-bold tracking-tight">Intelligent Revision Planner</h1>
            <span className="rounded-full bg-primary/10 px-2.5 py-0.5 text-[11px] font-medium text-primary">
              Rule-based
            </span>
            {schedule?.ml_enhanced && (
              <Link
                to="/ml-insights"
                className="rounded-full bg-violet-100 px-2.5 py-0.5 text-[11px] font-semibold text-violet-800 hover:opacity-80 dark:bg-violet-950 dark:text-violet-300"
              >
                ML prediction active
              </Link>
            )}
            <Link
              to="/ml-insights"
              className="rounded-full border border-border px-2.5 py-0.5 text-[11px] font-medium text-muted-foreground hover:text-foreground"
            >
              View ML Insights &rarr;
            </Link>
          </div>
          <p className="mt-1 text-xs text-muted-foreground">
            {schedule?.methodology_label ||
              "Rule-based scheduler prioritizing weak topics, SM-2 due flashcards, upcoming exams, and pending chapters."}
          </p>
        </div>

        <form onSubmit={handleGeneratePlan} className="flex flex-wrap items-end gap-2.5">
          <div className="space-y-1">
            <Label htmlFor="daily-mins" className="text-xs">
              Daily Time (min)
            </Label>
            <Input
              id="daily-mins"
              type="number"
              min={15}
              max={720}
              value={dailyMinutes}
              onChange={(e) =>
                setDailyMinutes(Math.min(720, Math.max(15, Number(e.target.value) || 15)))
              }
              className="h-9 w-28"
            />
          </div>
          <div className="space-y-1">
            <Label htmlFor="horizon-days" className="text-xs">
              Horizon
            </Label>
            <select
              id="horizon-days"
              value={horizonDays}
              onChange={(e) => setHorizonDays(Number(e.target.value))}
              className="h-9 rounded-lg border border-input bg-background px-2.5 text-sm"
            >
              <option value={1}>Today (1 day)</option>
              <option value={7}>Weekly (7 days)</option>
              <option value={14}>2 Weeks (14 days)</option>
            </select>
          </div>
          <Button type="submit" disabled={generating}>
            {generating ? (
              <>
                <Loader2 className="h-4 w-4 animate-spin" />
                Building...
              </>
            ) : (
              <>
                <Sparkles className="h-4 w-4" />
                Generate Plan
              </>
            )}
          </Button>
        </form>
      </div>

      {error && <Alert variant="error" message={error} />}
      {notice && <Alert variant="info" message={notice} />}

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Left: Exam Management */}
        <Card className="h-fit lg:col-span-4">
          <CardHeader>
            <CardTitle className="text-base">Upcoming Exams ({exams.length})</CardTitle>
            <CardDescription>
              Closer exam dates automatically increase daily revision priority.
            </CardDescription>
          </CardHeader>
          <CardContent className="space-y-4">
            <form onSubmit={handleAddExam} className="space-y-2.5 rounded-xl border border-border bg-muted/20 p-3">
              <div className="space-y-1">
                <Label htmlFor="ex-sub" className="text-xs">
                  Subject
                </Label>
                <select
                  id="ex-sub"
                  value={examSubjectId}
                  onChange={(e) => setExamSubjectId(e.target.value)}
                  className="h-9 w-full rounded-lg border border-input bg-card px-2.5 text-sm"
                >
                  {subjects.map((s) => (
                    <option key={s.id} value={s.id}>
                      {s.name}
                    </option>
                  ))}
                </select>
              </div>
              <div className="space-y-1">
                <Label htmlFor="ex-name" className="text-xs">
                  Exam Name
                </Label>
                <Input
                  id="ex-name"
                  placeholder="e.g. DSA Midterm"
                  value={examName}
                  onChange={(e) => setExamName(e.target.value)}
                  className="h-9"
                />
              </div>
              <div className="space-y-1">
                <Label htmlFor="ex-date" className="text-xs">
                  Exam Date
                </Label>
                <Input
                  id="ex-date"
                  type="date"
                  value={examDate}
                  onChange={(e) => setExamDate(e.target.value)}
                  className="h-9"
                />
              </div>
              <Button type="submit" size="sm" className="w-full" disabled={addingExam}>
                {addingExam ? <Loader2 className="h-3.5 w-3.5 animate-spin" /> : <Plus className="h-3.5 w-3.5" />}
                Add Exam
              </Button>
            </form>

            {exams.length === 0 ? (
              <p className="text-center text-xs text-muted-foreground">No exams scheduled yet.</p>
            ) : (
              <div className="space-y-2">
                {exams.map((ex) => (
                  <div
                    key={ex.id}
                    className="flex items-center justify-between rounded-xl border border-border p-3 text-xs"
                  >
                    <div className="min-w-0">
                      <p className="truncate font-semibold">{ex.name}</p>
                      <p className="text-muted-foreground">
                        {ex.subject_name} · {formatShortDate(ex.exam_date)} (
                        {ex.days_remaining >= 0 ? `${ex.days_remaining}d left` : "Past"})
                      </p>
                    </div>
                    <button
                      type="button"
                      onClick={() => setDeleteExamTarget(ex)}
                      aria-label={`Delete ${ex.name}`}
                      className="rounded p-1 text-destructive hover:bg-destructive/10"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </div>
                ))}
              </div>
            )}
          </CardContent>
        </Card>

        {/* Right: Schedule Tabs */}
        <div className="space-y-4 lg:col-span-8">
          <div className="flex flex-wrap gap-1.5 rounded-xl border border-border bg-card p-1 text-xs font-medium">
            {(
              [
                { id: "today", label: `Today (${schedule?.today_sessions.length ?? 0})` },
                { id: "upcoming", label: `Pending / Weekly (${schedule?.upcoming_sessions.length ?? 0})` },
                { id: "completed", label: `Completed (${schedule?.completed_sessions.length ?? 0})` },
                { id: "missed", label: `Missed (${schedule?.missed_sessions.length ?? 0})` },
              ] as const
            ).map((t) => (
              <button
                key={t.id}
                type="button"
                onClick={() => setActiveTab(t.id)}
                className={`rounded-lg px-3 py-1.5 transition-colors ${
                  activeTab === t.id
                    ? "bg-primary text-primary-foreground"
                    : "text-muted-foreground hover:text-foreground"
                }`}
              >
                {t.label}
              </button>
            ))}
          </div>

          {sessionsForTab.length === 0 ? (
            <Card className="border-dashed py-12 text-center">
              <CardHeader className="items-center">
                <CalendarClock className="h-10 w-10 text-muted-foreground" />
                <CardTitle className="text-base">No sessions in this view</CardTitle>
                <CardDescription>
                  Click &quot;Generate Plan&quot; above to build a prioritized schedule from your weak topics, due flashcards, exams, and units.
                </CardDescription>
              </CardHeader>
            </Card>
          ) : (
            <div className="space-y-2.5">
              {sessionsForTab.map((sess) => (
                <Card key={sess.id}>
                  <CardContent className="flex flex-col justify-between gap-3 pt-4 sm:flex-row sm:items-center">
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <span className="rounded-md bg-primary/10 px-2 py-0.5 font-semibold text-primary">
                          {sess.subject_name}
                        </span>
                        <span className="rounded-md bg-muted px-2 py-0.5 capitalize">
                          {sess.session_type.replace(/_/g, " ")}
                        </span>
                        {sess.prediction_label === "ML prediction" && (
                          <span className="rounded-full bg-violet-100 px-2 py-0.5 font-semibold text-violet-800 dark:bg-violet-950 dark:text-violet-300">
                            ML prediction
                          </span>
                        )}
                        <span className="inline-flex items-center gap-1 text-muted-foreground">
                          <Clock className="h-3 w-3" />
                          {sess.duration_minutes} min · {sess.scheduled_date}
                        </span>
                      </div>
                      <p className="text-sm font-semibold">{sess.topic}</p>
                      <p className="text-xs text-muted-foreground">{sess.reason}</p>
                    </div>

                    {sess.status === "pending" && (
                      <div className="flex shrink-0 items-center gap-1.5">
                        <Button
                          type="button"
                          size="sm"
                          onClick={() => handleComplete(sess)}
                        >
                          <CheckCircle2 className="h-3.5 w-3.5" />
                          Complete
                        </Button>
                        <Button
                          type="button"
                          size="sm"
                          variant="outline"
                          onClick={() => handleMiss(sess)}
                        >
                          <RotateCw className="h-3.5 w-3.5" />
                          Missed
                        </Button>
                      </div>
                    )}
                  </CardContent>
                </Card>
              ))}
            </div>
          )}
        </div>
      </div>

      <ConfirmDialog
        open={Boolean(deleteExamTarget)}
        onOpenChange={(open) => !open && setDeleteExamTarget(null)}
        title="Delete Exam?"
        description={`Remove exam "${deleteExamTarget?.name}" from your planner?`}
        confirmLabel="Delete"
        loading={deletingExam}
        onConfirm={handleDeleteExam}
      />
    </div>
  );
}
