import { FormEvent, useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  BookOpen,
  CheckCircle2,
  ClipboardCheck,
  Clock,
  History,
  Loader2,
  Play,
  Plus,
  XCircle,
} from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { ConfirmDialog } from "@/components/ui/confirm-dialog";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Skeleton } from "@/components/ui/skeleton";
import { extractApiErrorMessage } from "@/services/api";
import { quizService } from "@/services/quizService";
import { subjectService } from "@/services/subjectService";
import type {
  Quiz,
  QuizAttemptResult,
  QuizAttemptState,
  QuizAttemptSummary,
} from "@/types/flashcardQuiz";
import type { Subject } from "@/types/subject";
import { formatShortDate } from "@/utils/format";

const ACTIVE_ATTEMPT_KEY = "memora_active_quiz_attempt_id";

function formatClock(totalSeconds: number | null): string {
  if (totalSeconds === null) return "Untimed";
  const mins = Math.floor(totalSeconds / 60);
  const secs = totalSeconds % 60;
  return `${String(mins).padStart(2, "0")}:${String(secs).padStart(2, "0")}`;
}

export function QuizzesPage() {
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [selectedSubjectId, setSelectedSubjectId] = useState("");
  const [quizzes, setQuizzes] = useState<Quiz[]>([]);
  const [history, setHistory] = useState<QuizAttemptSummary[]>([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  // Builder state
  const [title, setTitle] = useState("");
  const [topicFilter, setTopicFilter] = useState("");
  const [difficulty, setDifficulty] = useState<"" | "Easy" | "Medium" | "Hard">("");
  const [questionType, setQuestionType] = useState("");
  const [count, setCount] = useState(5);
  const [timeLimitMinutes, setTimeLimitMinutes] = useState(10);
  const [sourceMode, setSourceMode] = useState<"bank" | "generate_fresh">("bank");
  const [creating, setCreating] = useState(false);

  // Runner & Result state
  const [attempt, setAttempt] = useState<QuizAttemptState | null>(null);
  const [secondsLeft, setSecondsLeft] = useState<number | null>(null);
  const [result, setResult] = useState<QuizAttemptResult | null>(null);
  const [reviewFilter, setReviewFilter] = useState<"all" | "incorrect">("all");
  const [submitConfirmOpen, setSubmitConfirmOpen] = useState(false);
  const [submitting, setSubmitting] = useState(false);

  const loadQuizzesAndHistory = useCallback(async (subjectId: string) => {
    try {
      const [qRes, hRes] = await Promise.all([
        quizService.listQuizzes({ subject_id: subjectId || undefined, page: 1, page_size: 20 }),
        quizService.listHistory({ subject_id: subjectId || undefined, page: 1, page_size: 20 }),
      ]);
      setQuizzes(qRes.items);
      setHistory(hRes.items);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load quizzes."));
    }
  }, []);

  useEffect(() => {
    let active = true;
    async function init() {
      setLoading(true);
      try {
        const subRes = await subjectService.listSubjects({ page: 1, page_size: 100 });
        if (!active) return;
        setSubjects(subRes.items);
        if (subRes.items.length > 0) {
          const firstId = subRes.items[0].id;
          setSelectedSubjectId(firstId);
          await loadQuizzesAndHistory(firstId);
        }

        // Restore in-progress attempt on refresh without resetting timer
        const storedAttemptId = window.sessionStorage.getItem(ACTIVE_ATTEMPT_KEY);
        if (storedAttemptId) {
          try {
            const state = await quizService.getAttemptState(storedAttemptId);
            if (!active) return;
            if (state.status === "in_progress") {
              setAttempt(state);
              setSecondsLeft(state.remaining_seconds);
            } else {
              window.sessionStorage.removeItem(ACTIVE_ATTEMPT_KEY);
              const res = await quizService.getAttemptResult(storedAttemptId);
              if (active) setResult(res);
            }
          } catch {
            window.sessionStorage.removeItem(ACTIVE_ATTEMPT_KEY);
          }
        }
      } catch (err) {
        if (active) setError(extractApiErrorMessage(err, "Failed to initialize quizzes."));
      } finally {
        if (active) setLoading(false);
      }
    }
    init();
    return () => {
      active = false;
    };
  }, [loadQuizzesAndHistory]);

  const handleSubmitAttempt = useCallback(
    async (attemptId: string) => {
      setSubmitting(true);
      setError(null);
      try {
        const scored = await quizService.submitAttempt(attemptId);
        window.sessionStorage.removeItem(ACTIVE_ATTEMPT_KEY);
        setAttempt(null);
        setSecondsLeft(null);
        setResult(scored);
        setSubmitConfirmOpen(false);
        await loadQuizzesAndHistory(selectedSubjectId);
      } catch (err) {
        setError(extractApiErrorMessage(err, "Failed to submit quiz."));
      } finally {
        setSubmitting(false);
      }
    },
    [loadQuizzesAndHistory, selectedSubjectId]
  );

  // Countdown tick synced to server remaining_seconds; auto-submits on timeout
  useEffect(() => {
    if (!attempt || attempt.status !== "in_progress" || secondsLeft === null) return;
    if (secondsLeft <= 0) {
      handleSubmitAttempt(attempt.attempt_id);
      return;
    }
    const timer = setInterval(() => {
      setSecondsLeft((prev) => (prev !== null ? Math.max(0, prev - 1) : null));
    }, 1000);
    return () => clearInterval(timer);
  }, [attempt, secondsLeft, handleSubmitAttempt]);

  async function handleCreateQuiz(event: FormEvent) {
    event.preventDefault();
    if (!selectedSubjectId) return;
    setCreating(true);
    setError(null);
    try {
      const quiz = await quizService.createQuiz({
        subject_id: selectedSubjectId,
        title: title.trim() || null,
        topic_filter: topicFilter.trim() || null,
        difficulty: difficulty || null,
        question_type: questionType || null,
        count,
        time_limit_minutes: timeLimitMinutes > 0 ? timeLimitMinutes : null,
        source_mode: sourceMode,
      });
      await loadQuizzesAndHistory(selectedSubjectId);
      const started = await quizService.startAttempt(quiz.id);
      window.sessionStorage.setItem(ACTIVE_ATTEMPT_KEY, started.attempt_id);
      setResult(null);
      setAttempt(started);
      setSecondsLeft(started.remaining_seconds);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Could not create quiz."));
    } finally {
      setCreating(false);
    }
  }

  async function handleStartQuiz(quizId: string) {
    setError(null);
    try {
      const started = await quizService.startAttempt(quizId);
      window.sessionStorage.setItem(ACTIVE_ATTEMPT_KEY, started.attempt_id);
      setResult(null);
      setAttempt(started);
      setSecondsLeft(started.remaining_seconds);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to start quiz."));
    }
  }

  async function handleSaveAnswer(questionId: string, answer: string, index: number) {
    if (!attempt) return;
    setAttempt((prev) =>
      prev
        ? {
            ...prev,
            current_question_index: index,
            saved_answers: { ...prev.saved_answers, [questionId]: answer },
          }
        : null
    );
    try {
      const updated = await quizService.saveAnswer(attempt.attempt_id, {
        question_id: questionId,
        selected_answer: answer,
        current_question_index: index,
      });
      setSecondsLeft(updated.remaining_seconds);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Could not save answer."));
    }
  }

  async function handleViewResult(attemptId: string) {
    setError(null);
    try {
      const res = await quizService.getAttemptResult(attemptId);
      setAttempt(null);
      setResult(res);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Could not load attempt result."));
    }
  }

  if (loading) {
    return (
      <div className="mx-auto max-w-6xl space-y-4">
        <Skeleton className="h-16 w-full rounded-2xl" />
        <Skeleton className="h-80 w-full rounded-2xl" />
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
            Create a subject and generate questions before starting practice quizzes.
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

  // Active Quiz Runner View
  if (attempt) {
    const currentQ = attempt.questions[attempt.current_question_index] ?? attempt.questions[0];
    const currentAnswer = currentQ ? attempt.saved_answers[currentQ.id] ?? "" : "";

    return (
      <div className="mx-auto max-w-4xl space-y-5">
        <div className="flex flex-wrap items-center justify-between gap-3 rounded-2xl border border-border bg-card p-4 shadow-soft">
          <div>
            <h1 className="text-lg font-bold">{attempt.quiz_title}</h1>
            <p className="text-xs text-muted-foreground">
              Question {attempt.current_question_index + 1} of {attempt.questions.length} · Server-enforced timer
            </p>
          </div>
          <div className="flex items-center gap-3">
            <span
              className={`inline-flex items-center gap-1.5 rounded-xl border px-3 py-1.5 text-sm font-semibold ${
                secondsLeft !== null && secondsLeft <= 60
                  ? "border-destructive bg-destructive/10 text-destructive"
                  : "border-border bg-background"
              }`}
            >
              <Clock className="h-4 w-4" />
              {formatClock(secondsLeft)}
            </span>
            <Button type="button" onClick={() => setSubmitConfirmOpen(true)}>
              Submit Quiz
            </Button>
          </div>
        </div>

        {error && <Alert variant="error" message={error} />}

        {/* Question Index Pills */}
        <div className="flex flex-wrap gap-1.5">
          {attempt.questions.map((q, idx) => {
            const answered = Boolean(attempt.saved_answers[q.id]?.trim());
            const active = idx === attempt.current_question_index;
            return (
              <button
                key={q.id}
                type="button"
                onClick={() =>
                  setAttempt((prev) => (prev ? { ...prev, current_question_index: idx } : null))
                }
                className={`h-8 w-8 rounded-lg text-xs font-semibold transition-colors ${
                  active
                    ? "bg-primary text-primary-foreground"
                    : answered
                    ? "bg-success/15 text-success border border-success/40"
                    : "border border-border bg-card text-muted-foreground"
                }`}
              >
                {idx + 1}
              </button>
            );
          })}
        </div>

        {currentQ && (
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2 text-xs">
                <span className="rounded-full bg-primary/10 px-2.5 py-0.5 font-semibold text-primary">
                  {currentQ.question_type.replace(/_/g, " ").toUpperCase()}
                </span>
                <span className="rounded-full bg-muted px-2.5 py-0.5">{currentQ.difficulty}</span>
                <span className="rounded-full bg-muted px-2.5 py-0.5">{currentQ.marks} mark(s)</span>
                <span className="text-muted-foreground">{currentQ.topic}</span>
              </div>
              <CardTitle className="pt-2 text-base leading-relaxed">
                {currentQ.question_text}
              </CardTitle>
            </CardHeader>

            <CardContent className="space-y-4">
              {currentQ.options && currentQ.options.length > 0 ? (
                <div className="space-y-2">
                  {currentQ.options.map((opt, idx) => {
                    const selected = currentAnswer === opt;
                    return (
                      <button
                        key={idx}
                        type="button"
                        onClick={() =>
                          handleSaveAnswer(currentQ.id, opt, attempt.current_question_index)
                        }
                        className={`flex w-full items-center gap-3 rounded-xl border px-4 py-3 text-left text-sm transition-colors ${
                          selected
                            ? "border-primary bg-primary/10 font-medium text-primary"
                            : "border-border bg-background/60 hover:bg-muted/60"
                        }`}
                      >
                        <span className="font-semibold">{String.fromCharCode(65 + idx)}.</span>
                        <span>{opt}</span>
                      </button>
                    );
                  })}
                </div>
              ) : (
                <textarea
                  rows={4}
                  placeholder="Type your answer here (auto-saved)..."
                  value={currentAnswer}
                  onChange={(e) => {
                    const val = e.target.value;
                    setAttempt((prev) =>
                      prev
                        ? {
                            ...prev,
                            saved_answers: { ...prev.saved_answers, [currentQ.id]: val },
                          }
                        : null
                    );
                  }}
                  onBlur={(e) =>
                    handleSaveAnswer(
                      currentQ.id,
                      e.target.value,
                      attempt.current_question_index
                    )
                  }
                  className="w-full rounded-xl border border-input bg-background px-3.5 py-2.5 text-sm"
                />
              )}

              <div className="flex justify-between pt-2">
                <Button
                  type="button"
                  variant="outline"
                  disabled={attempt.current_question_index <= 0}
                  onClick={() =>
                    setAttempt((prev) =>
                      prev
                        ? { ...prev, current_question_index: prev.current_question_index - 1 }
                        : null
                    )
                  }
                >
                  Previous
                </Button>
                <Button
                  type="button"
                  variant="outline"
                  disabled={attempt.current_question_index >= attempt.questions.length - 1}
                  onClick={() =>
                    setAttempt((prev) =>
                      prev
                        ? { ...prev, current_question_index: prev.current_question_index + 1 }
                        : null
                    )
                  }
                >
                  Next
                </Button>
              </div>
            </CardContent>
          </Card>
        )}

        <ConfirmDialog
          open={submitConfirmOpen}
          onOpenChange={setSubmitConfirmOpen}
          title="Submit Quiz?"
          description="Once submitted, your objective answers are scored on the server and solutions will be revealed."
          confirmLabel="Submit Quiz"
          loading={submitting}
          onConfirm={() => handleSubmitAttempt(attempt.attempt_id)}
        />
      </div>
    );
  }

  // Results & Review View
  if (result) {
    const displayedItems =
      reviewFilter === "incorrect" ? result.incorrect_items : result.items;

    return (
      <div className="mx-auto max-w-5xl space-y-6">
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="text-2xl font-bold tracking-tight">{result.quiz_title} — Results</h1>
            <p className="text-xs text-muted-foreground">
              Status: {result.status} · Objective questions scored by rules
              {result.subjective_count > 0
                ? ` · ${result.subjective_count} subjective item(s) marked "self-assessed" (AI evaluation arrives in Phase 8C)`
                : ""}
            </p>
          </div>
          <Button type="button" variant="outline" onClick={() => setResult(null)}>
            Back to Quizzes
          </Button>
        </div>

        {/* Score Cards */}
        <div className="grid gap-4 sm:grid-cols-3">
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>Objective Score</CardDescription>
              <CardTitle className="text-2xl">
                {result.score} / {result.max_score}
              </CardTitle>
            </CardHeader>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>Objective Accuracy</CardDescription>
              <CardTitle className="text-2xl text-primary">{result.percentage}%</CardTitle>
            </CardHeader>
          </Card>
          <Card>
            <CardHeader className="pb-2">
              <CardDescription>Correct Objective</CardDescription>
              <CardTitle className="text-2xl text-success">
                {result.objective_correct} / {result.objective_count}
              </CardTitle>
            </CardHeader>
          </Card>
        </div>

        {/* Topic Breakdown */}
        {result.topic_breakdown.length > 0 && (
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Topic-Wise Breakdown</CardTitle>
            </CardHeader>
            <CardContent className="space-y-2">
              {result.topic_breakdown.map((tb) => (
                <div
                  key={tb.topic}
                  className="flex items-center justify-between rounded-xl border border-border px-4 py-2.5 text-sm"
                >
                  <span className="font-medium">{tb.topic}</span>
                  <span className="text-xs text-muted-foreground">
                    {tb.objective_total > 0
                      ? `${tb.correct}/${tb.objective_total} objective (${tb.accuracy}%)`
                      : `${tb.total} self-assessed`}
                  </span>
                </div>
              ))}
            </CardContent>
          </Card>
        )}

        {/* Answer Review */}
        <div className="flex items-center justify-between">
          <h2 className="text-lg font-semibold">Answer Review</h2>
          <div className="flex rounded-lg border border-border bg-card p-1 text-xs">
            <button
              type="button"
              onClick={() => setReviewFilter("all")}
              className={`rounded-md px-3 py-1 font-medium ${
                reviewFilter === "all" ? "bg-primary text-primary-foreground" : "text-muted-foreground"
              }`}
            >
              All ({result.items.length})
            </button>
            <button
              type="button"
              onClick={() => setReviewFilter("incorrect")}
              className={`rounded-md px-3 py-1 font-medium ${
                reviewFilter === "incorrect"
                  ? "bg-destructive text-destructive-foreground"
                  : "text-muted-foreground"
              }`}
            >
              Incorrect Only ({result.incorrect_items.length})
            </button>
          </div>
        </div>

        <div className="space-y-3">
          {displayedItems.map((item, idx) => (
            <Card key={`${item.question_id}-${idx}`}>
              <CardContent className="space-y-2.5 pt-5">
                <div className="flex items-center justify-between gap-2 text-xs">
                  <span className="font-semibold text-primary">{item.topic}</span>
                  {item.scoring_mode === "self_assessed" ? (
                    <span className="rounded-full bg-warning/15 px-2.5 py-0.5 font-medium text-warning">
                      Self-assessed
                    </span>
                  ) : item.is_correct ? (
                    <span className="inline-flex items-center gap-1 rounded-full bg-success/15 px-2.5 py-0.5 font-medium text-success">
                      <CheckCircle2 className="h-3.5 w-3.5" />
                      Correct
                    </span>
                  ) : (
                    <span className="inline-flex items-center gap-1 rounded-full bg-destructive/15 px-2.5 py-0.5 font-medium text-destructive">
                      <XCircle className="h-3.5 w-3.5" />
                      Incorrect
                    </span>
                  )}
                </div>

                <p className="text-sm font-medium">{item.question_text}</p>
                <div className="grid gap-2 text-xs sm:grid-cols-2">
                  <div className="rounded-lg border border-border bg-muted/30 p-2.5">
                    <span className="font-semibold text-muted-foreground">Your Answer: </span>
                    <span>{item.selected_answer || "(No answer)"}</span>
                  </div>
                  <div className="rounded-lg border border-success/30 bg-success/5 p-2.5">
                    <span className="font-semibold text-success">Correct / Model Answer: </span>
                    <span>{item.correct_answer}</span>
                  </div>
                </div>
                <p className="text-xs text-muted-foreground">{item.explanation}</p>
              </CardContent>
            </Card>
          ))}
        </div>
      </div>
    );
  }

  // Default Setup & History View
  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-col gap-3 rounded-2xl border border-border bg-card p-5 shadow-soft sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-xl font-bold tracking-tight">Practice Quizzes</h1>
          <p className="mt-1 text-xs text-muted-foreground">
            Server-timed quizzes scored on the backend with anti-tamper answer protection and topic breakdowns.
          </p>
        </div>
        <select
          aria-label="Select subject"
          value={selectedSubjectId}
          onChange={(e) => {
            setSelectedSubjectId(e.target.value);
            loadQuizzesAndHistory(e.target.value);
          }}
          className="h-9 rounded-lg border border-input bg-background px-3 text-sm"
        >
          {subjects.map((s) => (
            <option key={s.id} value={s.id}>
              {s.name}
            </option>
          ))}
        </select>
      </div>

      {error && <Alert variant="error" message={error} />}

      <div className="grid gap-6 lg:grid-cols-12">
        {/* Quiz Builder */}
        <Card className="h-fit lg:col-span-5">
          <CardHeader>
            <CardTitle className="text-base">Configure New Quiz</CardTitle>
            <CardDescription>
              Use your saved Phase 4 Question Bank or generate fresh questions.
            </CardDescription>
          </CardHeader>
          <CardContent>
            <form onSubmit={handleCreateQuiz} className="space-y-3.5">
              <div className="space-y-1">
                <Label htmlFor="qz-title">Quiz Title (optional)</Label>
                <Input
                  id="qz-title"
                  placeholder="e.g. Midterm DSA Practice"
                  value={title}
                  onChange={(e) => setTitle(e.target.value)}
                />
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <Label htmlFor="qz-src">Source</Label>
                  <select
                    id="qz-src"
                    value={sourceMode}
                    onChange={(e) => setSourceMode(e.target.value as "bank" | "generate_fresh")}
                    className="h-10 w-full rounded-lg border border-input bg-card px-2.5 text-sm"
                  >
                    <option value="bank">Question Bank</option>
                    <option value="generate_fresh">Generate Fresh (AI)</option>
                  </select>
                </div>
                <div className="space-y-1">
                  <Label htmlFor="qz-diff">Difficulty</Label>
                  <select
                    id="qz-diff"
                    value={difficulty}
                    onChange={(e) => setDifficulty(e.target.value as "" | "Easy" | "Medium" | "Hard")}
                    className="h-10 w-full rounded-lg border border-input bg-card px-2.5 text-sm"
                  >
                    <option value="">Any</option>
                    <option value="Easy">Easy</option>
                    <option value="Medium">Medium</option>
                    <option value="Hard">Hard</option>
                  </select>
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <Label htmlFor="qz-type">Type</Label>
                  <select
                    id="qz-type"
                    value={questionType}
                    onChange={(e) => setQuestionType(e.target.value)}
                    className="h-10 w-full rounded-lg border border-input bg-card px-2.5 text-sm"
                  >
                    <option value="">Mixed / Any</option>
                    <option value="mcq">MCQ</option>
                    <option value="true_false">True / False</option>
                    <option value="fill_blank">Fill Blank</option>
                    <option value="short">Short (Self-assessed)</option>
                  </select>
                </div>
                <div className="space-y-1">
                  <Label htmlFor="qz-topic">Topic (optional)</Label>
                  <Input
                    id="qz-topic"
                    placeholder="e.g. Trees"
                    value={topicFilter}
                    onChange={(e) => setTopicFilter(e.target.value)}
                  />
                </div>
              </div>

              <div className="grid grid-cols-2 gap-3">
                <div className="space-y-1">
                  <Label htmlFor="qz-count">Questions</Label>
                  <Input
                    id="qz-count"
                    type="number"
                    min={1}
                    max={30}
                    value={count}
                    onChange={(e) => setCount(Math.min(30, Math.max(1, Number(e.target.value) || 1)))}
                  />
                </div>
                <div className="space-y-1">
                  <Label htmlFor="qz-time">Time Limit (min)</Label>
                  <Input
                    id="qz-time"
                    type="number"
                    min={0}
                    max={180}
                    value={timeLimitMinutes}
                    onChange={(e) =>
                      setTimeLimitMinutes(Math.min(180, Math.max(0, Number(e.target.value) || 0)))
                    }
                  />
                </div>
              </div>

              <Button type="submit" className="w-full" disabled={creating}>
                {creating ? (
                  <>
                    <Loader2 className="h-4 w-4 animate-spin" />
                    Preparing Quiz...
                  </>
                ) : (
                  <>
                    <Plus className="h-4 w-4" />
                    Create &amp; Start Quiz
                  </>
                )}
              </Button>
            </form>
          </CardContent>
        </Card>

        {/* Quizzes & Attempt History */}
        <div className="space-y-6 lg:col-span-7">
          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <ClipboardCheck className="h-4 w-4 text-primary" />
                <CardTitle className="text-base">Saved Quizzes ({quizzes.length})</CardTitle>
              </div>
            </CardHeader>
            <CardContent className="space-y-2.5">
              {quizzes.length === 0 ? (
                <p className="py-4 text-center text-xs text-muted-foreground">
                  No quizzes created yet for this subject.
                </p>
              ) : (
                quizzes.map((q) => (
                  <div
                    key={q.id}
                    className="flex items-center justify-between gap-3 rounded-xl border border-border p-3.5"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold">{q.title}</p>
                      <p className="text-xs text-muted-foreground">
                        {q.question_count} questions · {q.total_marks} marks ·{" "}
                        {q.time_limit_seconds ? `${Math.round(q.time_limit_seconds / 60)} min` : "Untimed"}
                      </p>
                    </div>
                    <Button type="button" size="sm" onClick={() => handleStartQuiz(q.id)}>
                      <Play className="h-3.5 w-3.5" />
                      Start
                    </Button>
                  </div>
                ))
              )}
            </CardContent>
          </Card>

          <Card>
            <CardHeader>
              <div className="flex items-center gap-2">
                <History className="h-4 w-4 text-primary" />
                <CardTitle className="text-base">Attempt History ({history.length})</CardTitle>
              </div>
            </CardHeader>
            <CardContent className="space-y-2.5">
              {history.length === 0 ? (
                <p className="py-4 text-center text-xs text-muted-foreground">
                  No quiz attempts recorded yet.
                </p>
              ) : (
                history.map((att) => (
                  <div
                    key={att.attempt_id}
                    className="flex items-center justify-between gap-3 rounded-xl border border-border p-3.5"
                  >
                    <div className="min-w-0">
                      <p className="truncate text-sm font-semibold">{att.quiz_title}</p>
                      <p className="text-xs text-muted-foreground">
                        {att.status} · {att.score}/{att.max_score} ({att.percentage}%) ·{" "}
                        {formatShortDate(att.started_at)}
                      </p>
                    </div>
                    {att.status === "in_progress" ? (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => handleStartQuiz(att.quiz_id)}
                      >
                        Resume
                      </Button>
                    ) : (
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        onClick={() => handleViewResult(att.attempt_id)}
                      >
                        Review
                      </Button>
                    )}
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </div>
      </div>
    </div>
  );
}
