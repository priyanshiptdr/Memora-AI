import { useCallback, useEffect, useState } from "react";
import { Link } from "react-router-dom";
import { BarChart3, BrainCircuit, TrendingDown, TrendingUp } from "lucide-react";

import { AnalyticsCharts } from "@/components/analytics/AnalyticsCharts";
import { Alert } from "@/components/ui/alert";
import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import { Skeleton } from "@/components/ui/skeleton";
import { analyticsService } from "@/services/analyticsService";
import { extractApiErrorMessage } from "@/services/api";
import { subjectService } from "@/services/subjectService";
import type { AnalyticsOverview } from "@/types/analytics";
import type { Subject } from "@/types/subject";
import { formatShortDate } from "@/utils/format";

export function AnalyticsPage() {
  const [subjects, setSubjects] = useState<Subject[]>([]);
  const [subjectId, setSubjectId] = useState("");
  const [overview, setOverview] = useState<AnalyticsOverview | null>(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState<string | null>(null);

  const loadAnalytics = useCallback(async (selectedSubj: string) => {
    setLoading(true);
    setError(null);
    try {
      const [ov, subs] = await Promise.all([
        analyticsService.getOverview(selectedSubj || undefined),
        subjectService.listSubjects({ page: 1, page_size: 100 }),
      ]);
      setOverview(ov);
      setSubjects(subs.items);
    } catch (err) {
      setError(extractApiErrorMessage(err, "Failed to load analytics."));
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    loadAnalytics(subjectId);
  }, [loadAnalytics, subjectId]);

  return (
    <div className="mx-auto max-w-6xl space-y-6">
      <div className="flex flex-col gap-3 rounded-2xl border border-border bg-card p-5 shadow-soft sm:flex-row sm:items-center sm:justify-between">
        <div>
          <div className="flex flex-wrap items-center gap-2">
            <BarChart3 className="h-5 w-5 text-primary" />
            <h1 className="text-xl font-bold tracking-tight">Learning Analytics</h1>
            <span className="rounded-full bg-primary/10 px-2.5 py-0.5 text-[11px] font-medium text-primary">
              Rule-based
            </span>
          </div>
          <p className="mt-1 text-xs text-muted-foreground">
            {overview?.methodology_label ||
              "Rule-based topic accuracy, recency weighting, and improvement tracking."}
          </p>
        </div>

        <div className="flex flex-wrap items-center gap-2">
          <Link
            to="/ml-insights"
            className="inline-flex h-9 items-center gap-1.5 rounded-lg border border-primary/30 bg-primary/10 px-3 text-xs font-semibold text-primary hover:bg-primary/15"
          >
            <BrainCircuit className="h-4 w-4" />
            ML Predictions
          </Link>
          <select
            aria-label="Filter analytics by subject"
            value={subjectId}
            onChange={(e) => setSubjectId(e.target.value)}
            className="h-9 rounded-lg border border-input bg-background px-3 text-sm"
          >
            <option value="">All Subjects</option>
            {subjects.map((s) => (
              <option key={s.id} value={s.id}>
                {s.name}
              </option>
            ))}
          </select>
        </div>
      </div>

      {error && <Alert variant="error" message={error} />}

      {loading ? (
        <div className="space-y-4">
          <Skeleton className="h-72 rounded-2xl" />
          <Skeleton className="h-64 rounded-2xl" />
        </div>
      ) : overview ? (
        <>
          <AnalyticsCharts
            weeklyActivity={overview.weekly_activity}
            progressOverTime={overview.progress_over_time}
            subjectPerformance={overview.subject_performance}
          />

          {/* Topic Improvement Tracking Table */}
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Topic Performance &amp; Improvement Tracking</CardTitle>
              <CardDescription>
                Before-and-after accuracy, recency-weighted score, and rule-based classification
              </CardDescription>
            </CardHeader>
            <CardContent>
              {overview.all_topics.length === 0 ? (
                <p className="py-6 text-center text-xs text-muted-foreground">
                  No topic metrics recorded yet. Complete a quiz or flashcard review to populate this table.
                </p>
              ) : (
                <div className="overflow-x-auto">
                  <table className="w-full text-left text-sm">
                    <thead className="border-b border-border text-xs text-muted-foreground">
                      <tr>
                        <th className="py-2.5 pr-4">Topic</th>
                        <th className="py-2.5 pr-4">Subject</th>
                        <th className="py-2.5 pr-4">Attempts</th>
                        <th className="py-2.5 pr-4">Initial → Current</th>
                        <th className="py-2.5 pr-4">Weighted</th>
                        <th className="py-2.5 pr-4">Trend</th>
                        <th className="py-2.5">Status</th>
                      </tr>
                    </thead>
                    <tbody className="divide-y divide-border text-xs">
                      {overview.all_topics.map((tp) => (
                        <tr key={tp.id}>
                          <td className="py-3 pr-4 font-semibold">{tp.topic}</td>
                          <td className="py-3 pr-4 text-muted-foreground">{tp.subject_name}</td>
                          <td className="py-3 pr-4">
                            {tp.correct}/{tp.attempts}
                          </td>
                          <td className="py-3 pr-4">
                            {tp.initial_accuracy ?? tp.accuracy}% →{" "}
                            <span className="font-semibold">{tp.accuracy}%</span>{" "}
                            <span
                              className={
                                tp.improvement_delta > 0
                                  ? "text-success"
                                  : tp.improvement_delta < 0
                                  ? "text-destructive"
                                  : "text-muted-foreground"
                              }
                            >
                              ({tp.improvement_delta >= 0 ? "+" : ""}
                              {tp.improvement_delta}%)
                            </span>
                          </td>
                          <td className="py-3 pr-4 font-medium">{tp.weighted_score}%</td>
                          <td className="py-3 pr-4">
                            <span className="inline-flex items-center gap-1 capitalize">
                              {tp.trend === "improving" && (
                                <TrendingUp className="h-3.5 w-3.5 text-success" />
                              )}
                              {tp.trend === "declining" && (
                                <TrendingDown className="h-3.5 w-3.5 text-destructive" />
                              )}
                              {tp.trend}
                            </span>
                          </td>
                          <td className="py-3">
                            <span
                              className={`rounded-full px-2.5 py-0.5 font-medium capitalize ${
                                tp.classification === "weak"
                                  ? "bg-destructive/15 text-destructive"
                                  : tp.classification === "strong"
                                  ? "bg-success/15 text-success"
                                  : tp.classification === "moderate"
                                  ? "bg-warning/15 text-warning"
                                  : "bg-muted text-muted-foreground"
                              }`}
                            >
                              {tp.classification.replace("_", " ")}
                            </span>
                          </td>
                        </tr>
                      ))}
                    </tbody>
                  </table>
                </div>
              )}
            </CardContent>
          </Card>

          {/* Repeated Mistakes */}
          <Card>
            <CardHeader>
              <CardTitle className="text-base">Repeated Mistakes</CardTitle>
              <CardDescription>
                Questions answered incorrectly more than once across quiz attempts
              </CardDescription>
            </CardHeader>
            <CardContent className="space-y-2.5">
              {overview.repeated_mistakes.length === 0 ? (
                <p className="text-xs text-muted-foreground">
                  No repeated mistakes detected yet.
                </p>
              ) : (
                overview.repeated_mistakes.map((rm) => (
                  <div
                    key={rm.question_id}
                    className="flex flex-col justify-between gap-2 rounded-xl border border-border p-3.5 sm:flex-row sm:items-center"
                  >
                    <div className="space-y-1">
                      <div className="flex flex-wrap items-center gap-2 text-xs">
                        <span className="font-semibold text-primary">{rm.topic}</span>
                        <span className="text-muted-foreground">{rm.subject_name}</span>
                      </div>
                      <p className="text-sm font-medium">{rm.question_text}</p>
                    </div>
                    <div className="shrink-0 text-right text-xs">
                      <span className="rounded-full bg-destructive/15 px-2.5 py-0.5 font-semibold text-destructive">
                        Missed {rm.miss_count}x
                      </span>
                      <p className="mt-1 text-muted-foreground">
                        {formatShortDate(rm.last_missed_at)}
                      </p>
                    </div>
                  </div>
                ))
              )}
            </CardContent>
          </Card>
        </>
      ) : null}
    </div>
  );
}
