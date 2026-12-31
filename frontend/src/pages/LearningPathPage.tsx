import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import {
  AlertCircle,
  CheckCircle2,
  Compass,
  FileText,
  Loader2,
  Lock,
  RefreshCw,
  Sparkles,
  Unlock,
} from "lucide-react";

import { AdvancedAiTabs } from "@/components/advanced-ai/AdvancedAiTabs";
import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { extractApiErrorMessage } from "@/services/api";
import { learningPathService } from "@/services/learningPathService";
import { subjectService } from "@/services/subjectService";
import type { LearningPathResponse } from "@/types/advancedAi";
import type { Subject } from "@/types/subject";

export function LearningPathPage() {
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [selectedSubjectId, setSelectedSubjectId] = useState("");
  const [threshold, setThreshold] = useState(70);
  const [pathData, setPathData] = useState<LearningPathResponse | null>(null);

  const [loading, setLoading] = useState(true);
  const [generating, setGenerating] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    (async () => {
      setLoading(true);
      try {
        const res = await subjectService.listSubjects({ page: 1, page_size: 50 });
        setSubjects(res.items);
        if (res.items.length > 0) {
          setSelectedSubjectId(res.items[0].id);
        }
      } catch (err) {
        setError(extractApiErrorMessage(err));
      } finally {
        setLoading(false);
      }
    })();
  }, []);

  const loadPath = useCallback(async (subjectId: string) => {
    if (!subjectId) return;
    setLoading(true);
    setError(null);
    try {
      const res = await learningPathService.getPath(subjectId);
      setPathData(res);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    if (selectedSubjectId) {
      void loadPath(selectedSubjectId);
    }
  }, [selectedSubjectId, loadPath]);

  const handleGenerate = async () => {
    if (!selectedSubjectId) return;
    setGenerating(true);
    setError(null);
    try {
      const res = await learningPathService.generatePath(selectedSubjectId, null, threshold);
      setPathData(res);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setGenerating(false);
    }
  };

  const badgeForStatus = (status: string) => {
    switch (status) {
      case "mastered":
        return "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300";
      case "recommended":
        return "bg-indigo-100 text-indigo-800 dark:bg-indigo-950 dark:text-indigo-300";
      case "in_progress":
        return "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300";
      default:
        return "bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-300";
    }
  };

  return (
    <div className="space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="text-2xl font-bold tracking-tight">Adaptive Learning Path</h1>
          <p className="text-sm text-muted-foreground">
            Prerequisite-ordered study sequence combining Knowledge Graph edges with quiz mastery.
          </p>
        </div>
        {pathData && (
          <span className="inline-flex items-center rounded-full border border-primary/20 bg-primary/10 px-3 py-1 text-xs font-medium text-primary">
            {pathData.methodology_label}
          </span>
        )}
      </div>

      <AdvancedAiTabs />

      <Card>
        <CardContent className="flex flex-col gap-4 pt-6 sm:flex-row sm:items-end">
          <div className="flex-1 space-y-1.5">
            <label className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              Subject
            </label>
            <select
              value={selectedSubjectId}
              onChange={(e) => setSelectedSubjectId(e.target.value)}
              className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm"
            >
              {subjects.map((s) => (
                <option key={s.id} value={s.id}>
                  {s.name}
                </option>
              ))}
            </select>
          </div>

          <div className="w-full space-y-1.5 sm:w-48">
            <label className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              Unlock threshold (%)
            </label>
            <input
              type="number"
              min={40}
              max={95}
              value={threshold}
              onChange={(e) => setThreshold(Number(e.target.value) || 70)}
              className="w-full rounded-lg border border-input bg-background px-3 py-2 text-sm"
            />
          </div>

          <Button onClick={handleGenerate} disabled={!selectedSubjectId || generating}>
            {generating ? (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            ) : (
              <RefreshCw className="mr-2 h-4 w-4" />
            )}
            Compute Adaptive Path
          </Button>
        </CardContent>
      </Card>

      {error && (
        <div className="flex items-start gap-2 rounded-xl border border-red-300 bg-red-50 p-4 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {loading ? (
        <div className="space-y-3">
          <div className="h-24 animate-pulse rounded-xl bg-muted" />
          <div className="h-32 animate-pulse rounded-xl bg-muted" />
          <div className="h-32 animate-pulse rounded-xl bg-muted" />
        </div>
      ) : !pathData || pathData.steps.length === 0 ? (
        <Card>
          <CardContent className="flex flex-col items-center justify-center py-14 text-center">
            <Compass className="mb-3 h-10 w-10 text-muted-foreground" />
            <h3 className="text-base font-semibold">No Learning Path Built Yet</h3>
            <p className="mt-1 max-w-md text-sm text-muted-foreground">
              Generate a Knowledge Graph or complete quizzes in this subject first, then click
              Compute Adaptive Path to unlock prerequisite-guided steps.
            </p>
          </CardContent>
        </Card>
      ) : (
        <div className="space-y-6">
          {pathData.next_recommended_topic && (
            <Card className="border-primary/40 bg-gradient-to-r from-indigo-50/70 to-violet-50/70 dark:from-indigo-950/30 dark:to-violet-950/20">
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-lg">
                  <Sparkles className="h-5 w-5 text-primary" />
                  Recommended Next Focus: {pathData.next_recommended_topic}
                </CardTitle>
                <CardDescription className="text-foreground/80">
                  {pathData.next_recommended_reason}
                </CardDescription>
              </CardHeader>
            </Card>
          )}

          <div className="grid grid-cols-2 gap-3 sm:grid-cols-4">
            <Card>
              <CardContent className="pt-4">
                <div className="text-xs text-muted-foreground">Total Topics</div>
                <div className="text-xl font-bold">{pathData.total_topics}</div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-4">
                <div className="text-xs text-muted-foreground">Mastered (&ge;{pathData.mastery_threshold}%)</div>
                <div className="text-xl font-bold text-emerald-600">{pathData.mastered_count}</div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-4">
                <div className="text-xs text-muted-foreground">Unlocked</div>
                <div className="text-xl font-bold text-indigo-600">{pathData.unlocked_count}</div>
              </CardContent>
            </Card>
            <Card>
              <CardContent className="pt-4">
                <div className="text-xs text-muted-foreground">Locked by Prerequisites</div>
                <div className="text-xl font-bold text-slate-600">{pathData.locked_count}</div>
              </CardContent>
            </Card>
          </div>

          <div className="space-y-4">
            {pathData.steps.map((step) => (
              <Card
                key={step.id}
                className={!step.is_unlocked ? "opacity-80" : undefined}
              >
                <CardContent className="flex flex-col gap-4 pt-6 sm:flex-row sm:items-start sm:justify-between">
                  <div className="space-y-2">
                    <div className="flex flex-wrap items-center gap-2">
                      <span className="inline-flex h-6 w-6 items-center justify-center rounded-full bg-muted text-xs font-bold">
                        {step.step_order}
                      </span>
                      <h3 className="text-base font-semibold">{step.topic_name}</h3>
                      <span
                        className={`rounded-full px-2.5 py-0.5 text-xs font-medium capitalize ${badgeForStatus(
                          step.status
                        )}`}
                      >
                        {step.status.replace("_", " ")}
                      </span>
                      <span className="rounded-full border border-border px-2 py-0.5 text-[11px] font-medium capitalize text-muted-foreground">
                        Difficulty: {step.recommended_difficulty}
                      </span>
                      <span className="inline-flex items-center gap-1 text-xs text-muted-foreground">
                        {step.is_unlocked ? (
                          step.status === "mastered" ? (
                            <CheckCircle2 className="h-3.5 w-3.5 text-emerald-600" />
                          ) : (
                            <Unlock className="h-3.5 w-3.5 text-indigo-600" />
                          )
                        ) : (
                          <Lock className="h-3.5 w-3.5 text-amber-600" />
                        )}
                        {step.is_unlocked ? "Unlocked" : "Locked"}
                      </span>
                    </div>

                    <p className="text-sm text-muted-foreground">
                      <strong className="text-foreground">Why: </strong>
                      {step.why_explanation}
                    </p>

                    {step.prediction_label === "ML prediction" && (
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <Link
                          to="/ml-insights"
                          className="rounded-full bg-violet-100 px-2.5 py-0.5 font-semibold text-violet-800 hover:opacity-80 dark:bg-violet-950 dark:text-violet-300"
                        >
                          ML prediction
                        </Link>
                        {step.ml_mastery_probability !== null &&
                          step.ml_mastery_probability !== undefined && (
                            <span className="text-muted-foreground">
                              Mastery prob: {(step.ml_mastery_probability * 100).toFixed(0)}%
                            </span>
                          )}
                        {step.ml_forgetting_risk !== null &&
                          step.ml_forgetting_risk !== undefined && (
                            <span className="text-muted-foreground">
                              Forgetting risk: {(step.ml_forgetting_risk * 100).toFixed(0)}%
                            </span>
                          )}
                      </div>
                    )}

                    {step.prerequisite_topics.length > 0 && (
                      <div className="text-xs text-muted-foreground">
                        Prerequisites: {step.prerequisite_topics.join(", ")}
                      </div>
                    )}

                    {step.resources.length > 0 && (
                      <div className="flex flex-wrap gap-2 pt-1">
                        {step.resources.map((res, idx) => (
                          <span
                            key={`${res.document_id}-${res.page_number}-${idx}`}
                            className="inline-flex items-center gap-1.5 rounded-lg border border-border bg-muted/40 px-2.5 py-1 text-xs"
                          >
                            <FileText className="h-3.5 w-3.5 text-primary" />
                            {res.document_name} · p.{res.page_number}
                          </span>
                        ))}
                      </div>
                    )}
                  </div>

                  <div className="shrink-0 text-left sm:text-right">
                    <div className="text-xs text-muted-foreground">Mastery</div>
                    <div className="text-lg font-bold">{step.mastery_score.toFixed(0)}%</div>
                    <div className="text-[11px] text-muted-foreground">
                      {step.attempts} attempt(s)
                    </div>
                  </div>
                </CardContent>
              </Card>
            ))}
          </div>
        </div>
      )}
    </div>
  );
}
