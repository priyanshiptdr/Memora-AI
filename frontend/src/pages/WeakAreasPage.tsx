import { useCallback, useEffect, useState } from "react";
import { AlertTriangle, Bot, HelpCircle, Loader2, Sparkles } from "lucide-react";

import { Alert } from "@/components/ui/alert";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { analyticsService } from "@/services/analyticsService";
import { extractApiErrorMessage } from "@/services/api";
import type {
  AnalyticsOverview,
  PracticeRecommendation,
  TopicPerformanceItem,
  WeakTopicExplanation,
} from "@/types/analytics";

export function WeakAreasPage() {
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const [activeActionId, setActiveActionId] = useState<string | null>(null);
  const [practiceResult, setPracticeResult] = useState<PracticeRecommendation | null>(null);
  const [explainResult, setExplainResult] = useState<WeakTopicExplanation | null>(null);
  const [revealed, setRevealed] = useState<Record<string, boolean>>({});

  const loadData = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const data = await analyticsService.getOverview();
      setOverview(data);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load weak topics."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadData();
  }, [loadData]);

  async function handlePractice(tp: TopicPerformanceItem) {
    setActiveActionId(`practice-${tp.id}`);
    setError(null);
    setExplainResult(null);
    try {
      const rec = await analyticsService.recommendPractice(tp.id, 3);
      setPracticeResult(rec);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Could not prepare practice questions."));
    } finally {
      setActiveActionId(null);
    }
  }

  async function handleExplain(tp: TopicPerformanceItem) {
    setActiveActionId(`explain-${tp.id}`);
    setError(null);
    setPracticeResult(null);
    try {
      const exp = await analyticsService.explainWeakTopic(tp.id);
      setExplainResult(exp);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Could not generate RAG explanation."));
    } finally {
      setActiveActionId(null);
    }
  }

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="rounded-2xl border border-border bg-card p-5 shadow-soft">
        <div className="flex flex-wrap items-center gap-2">
          <AlertTriangle className="h-5 w-5 text-warning" />
          <h1 className="text-xl font-bold tracking-tight">Weak Areas &amp; Recommendations</h1>
          <span className="rounded-full bg-warning/15 px-2.5 py-0.5 text-[11px] font-medium text-warning">
            Rule-based Detection
          </span>
        </div>
        <p className="mt-1 text-xs text-muted-foreground">
          {overview?.methodology_label ||
            "Topics below threshold are paired with targeted practice questions and grounded RAG explanations."}
        </p>
      </div>

      {error && <Alert variant="error" message={error} />}

      {loading ? (
        <div className="space-y-4">
          <Skeleton className="h-40 rounded-2xl" />
          <Skeleton className="h-40 rounded-2xl" />
        </div>
      ) : overview ? (
        <>
          {overview.weak_topics.length === 0 ? (
            <Card className="border-dashed py-10 text-center">
              <CardHeader className="items-center">
                <CardTitle>No Weak Topics Flagged</CardTitle>
                <CardDescription className="max-w-md">
                  Topics are flagged as weak when weighted accuracy drops below {overview.weak_threshold}% across at least {overview.min_attempts_required} attempts.
                </CardDescription>
              </CardHeader>
            </Card>
          ) : (
            <div className="grid gap-4 md:grid-cols-2">
              {overview.weak_topics.map((tp) => (
                <Card key={tp.id} className="border-destructive/20">
                  <CardHeader className="pb-3">
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <CardTitle className="text-base">{tp.topic}</CardTitle>
                        <CardDescription>{tp.subject_name}</CardDescription>
                      </div>
                      <span className="rounded-full bg-destructive/15 px-2.5 py-0.5 text-xs font-bold text-destructive">
                        {tp.weighted_score}% weighted
                      </span>
                    </div>
                  </CardHeader>
                  <CardContent className="space-y-3">
                    <p className="text-xs text-muted-foreground">
                      {tp.correct}/{tp.attempts} correct ({tp.accuracy}% raw accuracy) · Trend: {tp.trend}
                    </p>
                    <div className="flex flex-wrap gap-2">
                      <Button
                        type="button"
                        size="sm"
                        disabled={activeActionId !== null}
                        onClick={() => handlePractice(tp)}
                      >
                        {activeActionId === `practice-${tp.id}` ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <HelpCircle className="h-3.5 w-3.5" />
                        )}
                        Practice Questions
                      </Button>
                      <Button
                        type="button"
                        size="sm"
                        variant="outline"
                        disabled={activeActionId !== null}
                        onClick={() => handleExplain(tp)}
                      >
                        {activeActionId === `explain-${tp.id}` ? (
                          <Loader2 className="h-3.5 w-3.5 animate-spin" />
                        ) : (
                          <Bot className="h-3.5 w-3.5" />
                        )}
                        Explain via RAG
                      </Button>
                    </div>
                  </CardContent>
                </Card>
              ))}
            </div>
          )}

          {practiceResult && (
            <Card className="border-primary/30">
              <CardHeader>
                <div className="flex items-center gap-2">
                  <Sparkles className="h-4 w-4 text-primary" />
                  <CardTitle className="text-base">
                    Targeted Practice: {practiceResult.topic}
                  </CardTitle>
                </div>
                <CardDescription>
                  Source: {practiceResult.source === "question_bank" ? "Your Question Bank" : "Freshly Generated (LLM-based)"}
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                {practiceResult.questions.map((q) => (
                  <div key={q.id} className="rounded-xl border border-border p-3.5 space-y-2">
                    <p className="text-sm font-medium">{q.question_text}</p>
                    <button
                      type="button"
                      onClick={() =>
                        setRevealed((prev) => ({ ...prev, [q.id]: !prev[q.id] }))
                      }
                      className="text-xs font-semibold text-primary hover:underline"
                    >
                      {revealed[q.id] ? "Hide Answer" : "Reveal Answer"}
                    </button>
                    {revealed[q.id] && (
                      <div className="rounded-lg bg-success/10 p-2.5 text-xs">
                        <p className="font-semibold text-success">Answer: {q.correct_answer}</p>
                        <p className="mt-1 text-muted-foreground">{q.explanation}</p>
                      </div>
                    )}
                  </div>
                ))}
              </CardContent>
            </Card>
          )}

          {explainResult && (
            <Card className="border-primary/30">
              <CardHeader>
                <CardTitle className="text-base">
                  RAG Explanation: {explainResult.topic}
                </CardTitle>
                <CardDescription>{explainResult.methodology_label}</CardDescription>
              </CardHeader>
              <CardContent className="space-y-3">
                <pre className="whitespace-pre-wrap font-sans text-sm leading-relaxed">
                  {explainResult.explanation}
                </pre>
                {explainResult.sources.length > 0 && (
                  <div className="flex flex-wrap gap-1.5 border-t border-border pt-3 text-xs">
                    {explainResult.sources.map((src) => (
                      <span
                        key={src.chunk_id}
                        className="rounded-lg border border-border bg-muted/40 px-2.5 py-1"
                      >
                        {src.document_name} · p.{src.page_number}
                      </span>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          )}
        </>
      ) : null}
    </div>
  );
}
