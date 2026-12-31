import { useCallback, useEffect, useState } from "react";
import {
  Activity,
  AlertCircle,
  BrainCircuit,
  Cpu,
  Flame,
  Info,
  Loader2,
  RefreshCw,
  ShieldCheck,
  TrendingUp,
} from "lucide-react";

import { Button } from "@/components/ui/button";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { mlService } from "@/services/mlService";
import { subjectService } from "@/services/subjectService";
import { extractApiErrorMessage } from "@/services/api";
import type { MLInsightsResponse, RiskBand } from "@/types/ml";
import type { Subject } from "@/types/subject";

export function MLInsightsPage() {
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [selectedSubjectId, setSelectedSubjectId] = useState("");
  const [insights, setInsights] = useState<MLInsightsResponse | null>(null);

  const [loading, setLoading] = useState(true);
  const [training, setTraining] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const loadInsights = useCallback(async (subjectId: string) => {
    setLoading(true);
    setError(null);
    try {
      const res = await mlService.getInsights(subjectId || undefined);
      setInsights(res);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    (async () => {
      try {
        const subRes = await subjectService.listSubjects({ page: 1, page_size: 50 });
        setSubjects(subRes.items);
      } catch {
        // Non-blocking if user has no subjects yet
      }
      await loadInsights("");
    })();
  }, [loadInsights]);

  const handleSubjectChange = (subId: string) => {
    setSelectedSubjectId(subId);
    void loadInsights(subId);
  };

  const handleTrainModels = async () => {
    setTraining(true);
    setError(null);
    try {
      await mlService.trainModels(42);
      await loadInsights(selectedSubjectId);
    } catch (err) {
      setError(extractApiErrorMessage(err));
    } finally {
      setTraining(false);
    }
  };

  const riskBadgeClass = (band: RiskBand) => {
    if (band === "High") {
      return "bg-red-100 text-red-800 dark:bg-red-950 dark:text-red-300";
    }
    if (band === "Medium") {
      return "bg-amber-100 text-amber-800 dark:bg-amber-950 dark:text-amber-300";
    }
    return "bg-emerald-100 text-emerald-800 dark:bg-emerald-950 dark:text-emerald-300";
  };

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-col gap-3 sm:flex-row sm:items-center sm:justify-between">
        <div>
          <h1 className="flex items-center gap-2 text-2xl font-bold tracking-tight">
            <BrainCircuit className="h-6 w-6 text-primary" />
            ML Performance & Retention Insights
          </h1>
          <p className="text-sm text-muted-foreground">
            Scikit-learn models for next quiz performance, topic mastery probability, and forgetting risk with rule-based cold-start fallback.
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <select
            aria-label="Filter ML insights by subject"
            value={selectedSubjectId}
            onChange={(e) => handleSubjectChange(e.target.value)}
            className="h-9 rounded-lg border border-input bg-background px-3 text-sm"
          >
            <option value="">All Subjects</option>
            {subjects.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>

          <Button onClick={handleTrainModels} disabled={training}>
            {training ? (
              <Loader2 className="mr-2 h-4 w-4 animate-spin" />
            ) : (
              <RefreshCw className="mr-2 h-4 w-4" />
            )}
            {insights?.models_ready ? "Retrain Scikit-Learn Models" : "Train ML Models"}
          </Button>
        </div>
      </div>

      {error && (
        <div className="flex items-start gap-2 rounded-xl border border-red-300 bg-red-50 p-4 text-sm text-red-700 dark:border-red-900 dark:bg-red-950/40 dark:text-red-300">
          <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" />
          <span>{error}</span>
        </div>
      )}

      {/* Honest Data Provenance & Cold-Start Notice */}
      {insights && (
        <div className="flex flex-col gap-2 rounded-xl border border-indigo-200 bg-indigo-50/70 p-4 text-xs text-indigo-900 dark:border-indigo-900 dark:bg-indigo-950/30 dark:text-indigo-200 sm:flex-row sm:items-center sm:justify-between">
          <div className="flex items-start gap-2">
            <Info className="mt-0.5 h-4 w-4 shrink-0 text-indigo-600 dark:text-indigo-400" />
            <div>
              <strong>Data Provenance: </strong>
              {insights.data_provenance
                ? insights.data_provenance
                : "Models not trained yet — running strictly on Rule-based fallback."}
              {insights.model_version && <span> · Model v{insights.model_version}</span>}
            </div>
          </div>
          <span
            className={`inline-flex w-fit items-center rounded-full px-2.5 py-0.5 font-semibold ${
              insights.performance.used_ml
                ? "bg-violet-100 text-violet-800 dark:bg-violet-950 dark:text-violet-300"
                : "bg-slate-200 text-slate-700 dark:bg-slate-800 dark:text-slate-300"
            }`}
          >
            {insights.performance.prediction_label}
          </span>
        </div>
      )}

      {loading ? (
        <div className="grid gap-6 lg:grid-cols-2">
          <div className="h-56 animate-pulse rounded-xl bg-muted" />
          <div className="h-56 animate-pulse rounded-xl bg-muted" />
        </div>
      ) : !insights ? null : (
        <>
          {/* 1. Performance Prediction + Feature Importance */}
          <div className="grid gap-6 lg:grid-cols-2">
            <Card>
              <CardHeader>
                <div className="flex items-center justify-between gap-2">
                  <CardTitle className="flex items-center gap-2 text-lg">
                    <TrendingUp className="h-5 w-5 text-primary" />
                    Next Quiz Score Prediction
                  </CardTitle>
                  <span className="rounded-full border border-primary/30 bg-primary/10 px-2.5 py-0.5 text-[11px] font-semibold text-primary">
                    {insights.performance.prediction_label}
                  </span>
                </div>
                <CardDescription>
                  Predicted expected quiz percentage compared against the rule-based moving average baseline.
                </CardDescription>
              </CardHeader>
              <CardContent className="space-y-4">
                <div className="grid grid-cols-2 gap-4">
                  <div className="rounded-xl border border-border p-4">
                    <div className="text-xs text-muted-foreground">
                      {insights.performance.used_ml ? "ML prediction" : "Rule-based fallback"}
                    </div>
                    <div className="mt-1 text-3xl font-bold text-primary">
                      {insights.performance.predicted_score.toFixed(1)}%
                    </div>
                  </div>
                  <div className="rounded-xl border border-border p-4">
                    <div className="text-xs text-muted-foreground">Rule-based Baseline</div>
                    <div className="mt-1 text-3xl font-bold text-foreground">
                      {insights.performance.baseline_score.toFixed(1)}%
                    </div>
                  </div>
                </div>
                <p className="text-xs text-muted-foreground">{insights.performance.reasoning}</p>
              </CardContent>
            </Card>

            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-lg">
                  <Cpu className="h-5 w-5 text-primary" />
                  Explainability · Top Contributing Features
                </CardTitle>
                <CardDescription>
                  Model feature weights and current input values driving your prediction.
                </CardDescription>
              </CardHeader>
              <CardContent>
                {insights.performance.top_features.length === 0 ? (
                  <p className="text-sm text-muted-foreground">
                    Feature importances appear once models are trained and you complete at least one quiz or flashcard review.
                  </p>
                ) : (
                  <div className="space-y-3">
                    {insights.performance.top_features.map((feat) => (
                      <div key={feat.feature} className="space-y-1">
                        <div className="flex items-center justify-between text-xs">
                          <span className="font-medium">{feat.feature}</span>
                          <span className="text-muted-foreground">
                            value: {feat.value} · weight: {(feat.importance * 100).toFixed(1)}%
                          </span>
                        </div>
                        <div className="h-2 w-full overflow-hidden rounded-full bg-muted">
                          <div
                            className="h-full rounded-full bg-gradient-to-r from-primary to-violet-500"
                            style={{ width: `${Math.min(100, Math.max(8, feat.importance * 100))}%` }}
                          />
                        </div>
                      </div>
                    ))}
                  </div>
                )}
              </CardContent>
            </Card>
          </div>

          {/* 2. Topic Mastery Predictions */}
          <Card>
            <CardHeader>
              <div className="flex flex-wrap items-center justify-between gap-2">
                <div>
                  <CardTitle className="flex items-center gap-2 text-lg">
                    <ShieldCheck className="h-5 w-5 text-primary" />
                    Topic Mastery Predictions
                  </CardTitle>
                  <CardDescription>
                    Estimated probability of sustained topic mastery (&ge;70%) using accuracy, trend, and prerequisites.
                  </CardDescription>
                </div>
              </div>
            </CardHeader>
            <CardContent>
              {insights.topic_mastery.length === 0 ? (
                <p className="py-6 text-center text-sm text-muted-foreground">
                  No topic attempt records yet. Complete a quiz or flashcard session to see ML topic mastery predictions (currently using cold-start fallback).
                </p>
              ) : (
                <div className="grid gap-3 md:grid-cols-2">
                  {insights.topic_mastery.map((tm) => (
                    <div
                      key={`${tm.subject_id}-${tm.topic_key}`}
                      className="rounded-xl border border-border p-4 space-y-2"
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-sm">{tm.topic_name}</span>
                        <span className="rounded-full bg-primary/10 px-2.5 py-0.5 text-[11px] font-semibold text-primary">
                          {tm.prediction_label}
                        </span>
                      </div>
                      <div className="flex items-center justify-between text-xs text-muted-foreground">
                        <span>Accuracy: {tm.current_accuracy.toFixed(0)}% ({tm.attempts} attempts)</span>
                        <strong className="text-foreground">
                          {(tm.mastery_probability * 100).toFixed(0)}% mastery prob
                        </strong>
                      </div>
                      <p className="text-xs text-muted-foreground">{tm.recommended_action}</p>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          {/* 3. Forgetting Risk Estimation */}
          <Card>
            <CardHeader>
              <CardTitle className="flex items-center gap-2 text-lg">
                <Flame className="h-5 w-5 text-amber-600" />
                Forgetting Risk Estimator
              </CardTitle>
              <CardDescription>
                RandomForest retention risk across flashcards and topics (fed into Revision Planner & Learning Path priority ordering).
              </CardDescription>
            </CardHeader>
            <CardContent>
              {insights.forgetting_risks.length === 0 ? (
                <p className="py-6 text-center text-sm text-muted-foreground">
                  No flashcard or topic review intervals logged yet. Add flashcards or complete a quiz to compute forgetting risk.
                </p>
              ) : (
                <div className="space-y-2.5">
                  {insights.forgetting_risks.slice(0, 12).map((item) => (
                    <div
                      key={`${item.item_type}-${item.item_id}`}
                      className="flex flex-col gap-2 rounded-xl border border-border p-3.5 sm:flex-row sm:items-center sm:justify-between"
                    >
                      <div>
                        <div className="flex flex-wrap items-center gap-2">
                          <span className="text-sm font-semibold">{item.label}</span>
                          <span className="rounded bg-muted px-2 py-0.5 text-[10px] uppercase">
                            {item.item_type}
                          </span>
                          <span
                            className={`rounded-full px-2 py-0.5 text-[11px] font-semibold ${riskBadgeClass(
                              item.risk_band
                            )}`}
                          >
                            {item.risk_band} Risk ({(item.forgetting_probability * 100).toFixed(0)}%)
                          </span>
                          <span className="rounded-full border border-primary/20 bg-primary/5 px-2 py-0.5 text-[10px] font-medium text-primary">
                            {item.prediction_label}
                          </span>
                        </div>
                        <div className="mt-1 text-xs text-muted-foreground">
                          {item.days_since_review.toFixed(1)} days since last review · interval {item.interval_days.toFixed(0)}d
                        </div>
                      </div>
                    </div>
                  ))}
                </div>
              )}
            </CardContent>
          </Card>

          {/* 4. Model Validation Metrics vs Baselines */}
          {insights.model_summaries.length > 0 && (
            <Card>
              <CardHeader>
                <CardTitle className="flex items-center gap-2 text-lg">
                  <Activity className="h-5 w-5 text-primary" />
                  Validation Metrics & Baseline Comparison
                </CardTitle>
                <CardDescription>
                  Held-out user-grouped evaluation recorded with model artifacts ({insights.data_provenance}).
                </CardDescription>
              </CardHeader>
              <CardContent className="grid gap-4 md:grid-cols-3">
                {insights.model_summaries.map((m) => (
                  <div key={m.model_name} className="rounded-xl border border-border p-4 space-y-2 text-xs">
                    <div className="font-bold text-sm">{m.model_name}</div>
                    <div className="text-muted-foreground">
                      {m.estimator} · train {m.train_samples} / val {m.val_samples}
                    </div>
                    <div className="rounded-lg bg-muted/50 p-2 space-y-1">
                      <div className="font-semibold text-primary">ML Metrics</div>
                      {Object.entries(m.metrics).map(([k, v]) => (
                        <div key={k} className="flex justify-between">
                          <span className="uppercase">{k}</span>
                          <strong>{v}</strong>
                        </div>
                      ))}
                    </div>
                    <div className="rounded-lg border border-border p-2 space-y-1">
                      <div className="font-semibold text-muted-foreground">{m.baseline_name}</div>
                      {Object.entries(m.baseline_metrics).map(([k, v]) => (
                        <div key={k} className="flex justify-between">
                          <span className="uppercase">{k}</span>
                          <span>{v}</span>
                        </div>
                      ))}
                    </div>
                  </div>
                ))}
              </CardContent>
            </Card>
          )}
        </>
      )}
    </div>
  );
}
