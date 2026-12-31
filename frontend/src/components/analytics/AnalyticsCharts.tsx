import {
  Area,
  AreaChart,
  Bar,
  BarChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from "recharts";

import { Card, CardContent, CardDescription, CardHeader, CardTitle } from "@/components/ui/card";
import type {
  ProgressPoint,
  SubjectPerformanceItem,
  WeeklyActivityPoint,
} from "@/types/analytics";

interface AnalyticsChartsProps {
  weeklyActivity: WeeklyActivityPoint[];
  progressOverTime: ProgressPoint[];
  subjectPerformance: SubjectPerformanceItem[];
}

export function AnalyticsCharts({
  weeklyActivity,
  progressOverTime,
  subjectPerformance,
}: AnalyticsChartsProps) {
  const hasWeeklyData = weeklyActivity.some((d) => d.attempts > 0 || d.sessions > 0);
  const hasProgressData = progressOverTime.length > 0;
  const hasSubjectData = subjectPerformance.some((s) => s.attempts > 0);

  return (
    <div className="grid gap-4 lg:grid-cols-2">
      {/* Weekly Activity */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Weekly Study Activity</CardTitle>
          <CardDescription>Attempts and correct answers over the last 7 days</CardDescription>
        </CardHeader>
        <CardContent className="h-64">
          {!hasWeeklyData ? (
            <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-border bg-muted/20 p-6 text-center text-xs text-muted-foreground">
              No quiz or flashcard sessions logged in the past 7 days yet.
            </div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={weeklyActivity}>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                <XAxis dataKey="label" tick={{ fontSize: 12 }} stroke="hsl(var(--muted-foreground))" />
                <YAxis allowDecimals={false} tick={{ fontSize: 12 }} stroke="hsl(var(--muted-foreground))" />
                <Tooltip />
                <Bar dataKey="attempts" name="Attempts" fill="#6366F1" radius={[6, 6, 0, 0]} />
                <Bar dataKey="correct" name="Correct" fill="#16A34A" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </CardContent>
      </Card>

      {/* Progress Over Time */}
      <Card>
        <CardHeader>
          <CardTitle className="text-base">Quiz Progress Over Time</CardTitle>
          <CardDescription>Objective score percentages across recent attempts</CardDescription>
        </CardHeader>
        <CardContent className="h-64">
          {!hasProgressData ? (
            <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-border bg-muted/20 p-6 text-center text-xs text-muted-foreground">
              Complete a practice quiz to track your score progression over time.
            </div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <AreaChart data={progressOverTime}>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                <XAxis dataKey="date" tick={{ fontSize: 11 }} stroke="hsl(var(--muted-foreground))" />
                <YAxis domain={[0, 100]} tick={{ fontSize: 12 }} stroke="hsl(var(--muted-foreground))" />
                <Tooltip />
                <Area
                  type="monotone"
                  dataKey="percentage"
                  name="Score %"
                  stroke="#8B5CF6"
                  fill="#8B5CF6"
                  fillOpacity={0.2}
                />
              </AreaChart>
            </ResponsiveContainer>
          )}
        </CardContent>
      </Card>

      {/* Subject-wise Performance */}
      <Card className="lg:col-span-2">
        <CardHeader>
          <CardTitle className="text-base">Subject-Wise Performance</CardTitle>
          <CardDescription>Accuracy percentage across your subjects</CardDescription>
        </CardHeader>
        <CardContent className="h-64">
          {!hasSubjectData ? (
            <div className="flex h-full items-center justify-center rounded-xl border border-dashed border-border bg-muted/20 p-6 text-center text-xs text-muted-foreground">
              Subject accuracy bars will populate after your first quiz or flashcard review.
            </div>
          ) : (
            <ResponsiveContainer width="100%" height="100%">
              <BarChart data={subjectPerformance}>
                <CartesianGrid strokeDasharray="3 3" stroke="hsl(var(--border))" />
                <XAxis dataKey="subject_name" tick={{ fontSize: 12 }} stroke="hsl(var(--muted-foreground))" />
                <YAxis domain={[0, 100]} tick={{ fontSize: 12 }} stroke="hsl(var(--muted-foreground))" />
                <Tooltip />
                <Bar dataKey="accuracy" name="Accuracy %" fill="#6366F1" radius={[6, 6, 0, 0]} />
              </BarChart>
            </ResponsiveContainer>
          )}
        </CardContent>
      </Card>
    </div>
  );
}
